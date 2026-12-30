"""Settings > Download: databases, recordings and theme fonts from an address the user gives, and the packages.

The only part of the program that goes online, and only when the user presses Download. A file that is already
there is never replaced. A download is written as *.partial and gets its name when it is whole and checked."""
from pathlib import Path, PurePosixPath
import os
import re
import shutil
import sqlite3
import threading
from urllib.error import URLError
from urllib.parse import quote, unquote, urlsplit, urlunsplit
from urllib.request import Request, urlopen
import zipfile
from contextlib import closing

from dictionary import packages
from dictionary.store import database_uri

CHUNK = 1 << 20
SOUNDS = ('.mp3', '.ogg', '.wav', '.m4a')
FONT_STARTS = (b'\x00\x01\x00\x00', b'true', b'OTTO')


class Stopped(Exception):
    pass


def addresses(text):
    """The http(s) addresses in text (one a line, or with spaces between them)."""
    found = str(text or '').split()
    for address in found:
        parts = urlsplit(address)
        if parts.scheme not in ('http', 'https') or not parts.hostname:
            raise ValueError(f'Not an http(s) address: {address[:200]}')
    return found


def plain_address(address):
    """The address with only the letters a request may have: a Persian or Norwegian name in it is encoded."""
    parts = urlsplit(address)
    host = parts.netloc if parts.netloc.isascii() else parts.netloc.encode('idna').decode('ascii')
    return urlunsplit((parts.scheme, host, quote(parts.path, safe="/%:@!$&'()*+,;=~"), quote(parts.query, safe="/%:@!$&'()*+,;=~?"), ''))


def file_name(address, disposition=''):
    """A plain file name for a download: the one the server gives, else the address's last part."""
    given = re.search(r"filename\*=(?:UTF-8|utf-8)''([^;]+)", disposition) or re.search(r'filename="?([^";]+)', disposition)
    name = unquote(given[1]) if given else unquote(urlsplit(address).path)
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', re.split(r'[\\/]', name.strip())[-1]).strip(' .')
    return name[-150:] or 'download'


class Downloads:
    """One job at a time, in a thread; state() is what the page shows."""

    def __init__(self, font_names=()):
        self.font_names = {name.lower(): name for name in font_names}
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread = None
        self._state = {'kind': '', 'running': False, 'file': '', 'done': 0, 'total': 0, 'saved': [], 'skipped': [], 'error': ''}

    def state(self):
        with self._lock:
            return {**self._state, 'saved': self._state['saved'][:50], 'skipped': self._state['skipped'][:50],
                    'saved_count': len(self._state['saved']), 'skipped_count': len(self._state['skipped'])}

    def _set(self, **values):
        with self._lock:
            self._state.update(values)

    def _keep(self, key, name):
        with self._lock:
            self._state[key].append(name)

    def stop(self):
        self._stop.set()

    def wait(self, seconds=None):
        if self._thread:
            self._thread.join(seconds)

    def start(self, kind, work):
        """Run work() as the job kind; ValueError when another one is running."""
        with self._lock:
            if self._state['running']:
                raise ValueError('Another download is running: wait for it or stop it')
            self._stop.clear()
            self._state = {'kind': kind, 'running': True, 'file': '', 'done': 0, 'total': 0, 'saved': [], 'skipped': [], 'error': ''}

        def run():
            error = ''
            try:
                work()
            except Stopped:
                error = 'Stopped'
            except URLError as exc:
                error = f'Not downloaded: {exc.reason if not hasattr(exc, "code") else f"{exc.code} {exc.reason}"}'
            except Exception as exc:  # Shown on the page; the server goes on.
                error = str(exc) or type(exc).__name__
            self._set(running=False, error=error)
        self._thread = threading.Thread(target=run, daemon=True)
        self._thread.start()

    def packages(self, folder=''):
        def work():
            problem = packages.install(folder)
            if problem:
                raise ValueError(problem)
        self.start('packages', work)

    def files(self, kind, text, folder):
        found = addresses(text)
        if not found:
            raise ValueError('Type the address to download from')
        folder = Path(folder)

        def work():
            folder.mkdir(parents=True, exist_ok=True)
            for address in found:
                self._fetch(kind, address, folder)
            if not self._state['saved'] and not self._state['skipped']:
                raise ValueError('Nothing for this folder in the download')
        self.start(kind, work)

    # ------------------------------------------------------------------------------------------------
    def _copy(self, source, partial, start=b''):
        with partial.open('wb') as out:
            data = start or source.read(CHUNK)
            while data:
                if self._stop.is_set():
                    raise Stopped
                out.write(data)
                with self._lock:
                    self._state['done'] += len(data)
                data = source.read(CHUNK)

    def _fetch(self, kind, address, folder):
        address = plain_address(address)
        with urlopen(Request(address, headers={'User-Agent': 'Dictionary'}), timeout=30) as answer:
            if urlsplit(answer.geturl()).scheme not in ('http', 'https'):
                raise ValueError('The address leads somewhere else')
            name = file_name(answer.geturl() if answer.geturl() != address and not Path(urlsplit(address).path).suffix else address,
                             answer.headers.get('Content-Disposition') or '')
            size = int(answer.headers.get('Content-Length') or 0)
            start = answer.read(CHUNK)
            packed = start[:4] == b'PK\x03\x04'
            if not packed:  # A page about the file (a share link) is found out now, not after gigabytes.
                name = self._single(kind, name, start)
                if (folder / name).exists():
                    return self._keep('skipped', name)
            if size and shutil.disk_usage(folder).free < size * (2 if packed else 1):
                raise ValueError(f'Not enough free space in {folder}')
            self._set(file=name, done=0, total=size)
            partial = folder / (name + '.partial')
            try:
                self._copy(answer, partial, start)
                if size and partial.stat().st_size != size:
                    raise ValueError(f'{name} did not come whole: download it again')
                if packed:
                    self._unpack(kind, partial, folder, Path(name).stem)
                else:
                    self._check(kind, partial)
                    self._place(partial, folder / name, name)
            finally:
                partial.unlink(missing_ok=True)

    def _single(self, kind, name, start):
        if kind == 'databases' and start.startswith(b'SQLite format 3\x00'):
            return name if name.lower().endswith('.sqlite3') else Path(name).stem + '.sqlite3'
        if kind == 'fonts' and start.startswith(FONT_STARTS) and name.lower() in self.font_names:
            return self.font_names[name.lower()]
        wanted = {'databases': 'a .sqlite3 database or a .zip of them', 'audio': 'a .zip of recordings',
                  'fonts': 'one of the theme fonts by its name or a .zip of them'}[kind]
        raise ValueError(f'{name} is not {wanted}. The address must lead to the file itself, not to a page about it')

    def _check(self, kind, path):
        if kind != 'databases':
            return
        try:
            with closing(sqlite3.connect(database_uri(path) + '?immutable=1', uri=True)) as db:
                db.execute('SELECT count(*) FROM sqlite_master').fetchone()
        except sqlite3.DatabaseError as exc:
            raise ValueError(f'The database is damaged: {exc}') from exc

    def _place(self, partial, target, label):
        """Give a whole file its name, unless something got that name meanwhile."""
        if target.exists():
            self._keep('skipped', label)
        else:
            os.rename(partial, target)
            self._keep('saved', label)

    def _target(self, kind, name, archive):
        """Where a file of a .zip goes, below the folder; None for one that is not wanted. Only its last one or
        two names are used, so nothing lands outside the folder."""
        parts = [p for p in PurePosixPath(name.replace('\\', '/')).parts if p not in ('/', '..', '.')]
        if not parts or name.endswith('/') or any(re.search(r'[<>:"|?*\x00-\x1f]', p) for p in parts[-2:]):
            return None
        last = parts[-1]
        if last.startswith('.'):
            return None
        if kind == 'databases':
            return last if last.lower().endswith('.sqlite3') else None
        if kind == 'fonts':
            return self.font_names.get(last.lower())
        return f'{parts[-2] if len(parts) > 1 else archive}/{last}' if last.lower().endswith(SOUNDS) else None

    def _unpack(self, kind, path, folder, archive):
        try:
            with zipfile.ZipFile(path) as pack:
                wanted = [(item, target) for item in pack.infolist() if (target := self._target(kind, item.filename, archive))]
                total = sum(item.file_size for item, target in wanted if not (folder / target).exists())
                if shutil.disk_usage(folder).free < total:
                    raise ValueError(f'Not enough free space in {folder}')
                self._set(done=0, total=total)
                for item, target in wanted:
                    place = folder / target
                    if place.exists():
                        self._keep('skipped', target)
                        continue
                    place.parent.mkdir(exist_ok=True)
                    self._set(file=target)
                    partial = place.with_name(place.name + '.partial')
                    try:
                        with pack.open(item) as source:
                            self._copy(source, partial)
                        self._check(kind, partial)
                        self._place(partial, place, target)
                    finally:
                        partial.unlink(missing_ok=True)
        except zipfile.BadZipFile as exc:
            raise ValueError(f'The .zip is damaged: {exc}') from exc
