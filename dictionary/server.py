"""The Dictionary page: a small HTTP server on 127.0.0.1 and a browser page.

Only reads the databases (see store), the recordings in the audio folders and the files of this app.
Nothing is looked up online; only Settings > Download goes online, when pressed (see downloads). The only
files written are the settings file; the search history, the word list's notes, the page's theme and language
and Lexin's second spellings next to it; and the word list chosen in Settings (see wordlist). The page talks
to the server with a random per-session token, and requests from other hosts or origins are refused.
"""
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from dataclasses import replace
import json
from pathlib import Path
import re
import secrets
import socket
import sqlite3
import sys
import threading
from urllib.parse import parse_qs, quote, unquote
import webbrowser

from dictionary import __version__, clipboard, i18n, settings as settings_file, store, wordlist
from dictionary import downloads, packages, shortcut
from dictionary.cards.lexin import LEXIN_TRANSLATIONS
from dictionary.cards.restyle import SOURCE_SPECS

ROOT = Path(__file__).resolve().parent.parent
STATIC = Path(__file__).with_name('static')
STATIC_FILES = {'index.html': 'text/html', 'app.css': 'text/css', 'app.js': 'text/javascript', 'theme.js': 'text/javascript'}
# The Lord of the Rings and Old Newspaper fonts are personal-use only: not in the repository (.gitignore); used when put in fonts/.
FONT_FILES = ('Vazirmatn.ttf', 'Vazirmatn-Bold.ttf', 'Aniron.ttf', 'Aniron-Bold.ttf', 'Middleearth.ttf',
              'Canterbury.ttf', 'VictorianText.ttf', 'VictorianInitials.ttf',
              'MashinTahrir.ttf', 'MashinTahrir-Bold.ttf', 'MashinTahrir-Italic.ttf', 'MashinTahrir-Old.ttf',
              'MonstersInc.ttf', 'IRDastNevis.ttf')
CARD_CSS = ROOT / 'Styles' / 'cards.css'
PAGE_NAME = re.compile(r'[a-z]{2,20}')  # A theme's or a language's name in page.json.
MAX_BODY = 5_000_000  # Bytes of a request: a long word list is changed or exported in one.
MEDIA_TYPES = {'.mp3': 'audio/mpeg', '.ogg': 'audio/ogg', '.wav': 'audio/wav', '.m4a': 'audio/mp4'}


def static_version():
    """A short hash of the page's script and style."""
    import hashlib
    return hashlib.sha256(b''.join((STATIC / n).read_bytes() for n in ('app.js', 'app.css', 'theme.js'))).hexdigest()[:10]


def lookup_text(text):
    """The word to look up: spaces tidied, a final "!" or "." dropped (not an abbreviation's dots)."""
    written = ' '.join(str(text).split())
    word = written.rstrip('!.').strip()
    kept = written.rstrip('!').strip()
    if '.' in kept.rsplit(' ', 1)[-1].rstrip('.'):
        word = kept
    return word or written


def search_sources(dictionary):
    """The page's dictionary choice ('all', 'lexin:all', 'lexin:persian', 'oxford' ...) as a source filter
    [(source, language code or None)]: None for every dictionary."""
    choice = str(dictionary or 'all')
    if choice == 'all':
        return None
    name, _, translation = choice.partition(':')
    if not re.fullmatch(r'[a-z_]{1,40}', name) or (translation and translation != 'all' and translation not in LEXIN_TRANSLATIONS):
        raise ValueError('Unknown dictionary')
    if name == 'lexin' and translation and translation != 'all':
        return [('lexin', LEXIN_TRANSLATIONS[translation])]
    return [(name, None)]


def choice_order(choice):
    """Dictionaries in the source app's order; Lexin's languages English, Persian, Ukrainian; others last."""
    names = list(SOURCE_SPECS)
    languages = list(LEXIN_TRANSLATIONS)
    return (names.index(choice[0]) if choice[0] in names else len(names), choice[0],
            languages.index(choice[1]) if choice[1] in languages else len(languages), choice[1])


class DictionaryApp:
    def __init__(self, settings, settings_path=None):
        self.settings = settings
        self.settings_path = Path(settings_path) if settings_path else None
        self._dictionaries = {}  # Database path -> (file stamp, dictionaries saved in it).
        self._page_lock = threading.Lock()
        self._browsing = threading.Lock()  # One folder dialog at a time.
        self.downloads = downloads.Downloads(FONT_FILES)
        self.token = secrets.token_urlsafe(24)

    # Databases ------------------------------------------------------------------------------------
    def databases(self):
        return store.databases(self.settings.databases)

    def chosen(self, names=None):
        """The databases named (None: all of them), in folder order."""
        paths = self.databases()
        return paths if names is None else [p for p in paths if p.stem in set(names)]

    def database(self, name):
        for path in self.databases():
            if path.stem == name:
                return path
        raise ValueError('Unknown database')

    def audio_dir(self, path):
        return store.audio_dir(self.settings.audio, path)

    def elsewhere(self, path):
        """The other databases [(path, audio folder)]: where a card's recording may be kept instead."""
        return [(p, self.audio_dir(p)) for p in self.databases() if p != Path(path)]

    def has_sound(self, path, name):
        """Whether a recording can be played: in the database's audio folder or kept in the database."""
        if not name or name != Path(name).name:
            return False
        return (self.audio_dir(path) / name).is_file() or store.has_saved_media(path, name)

    def css(self):
        return CARD_CSS.read_text(encoding='utf-8') if CARD_CSS.is_file() else ''

    # Answers --------------------------------------------------------------------------------------
    def state(self, language):
        return {'strings': i18n.strings(language), 'languages': i18n.languages(), 'app_version': __version__,
                'databases_folder': str(self.settings.databases), 'audio_folder': str(self.settings.audio),
                'settings': self.settings_state()}

    def dictionary(self, word, dictionary=None, names=None):
        """One card per dictionary (the newest saved in a chosen database) and the headword's recording."""
        text = ' '.join(str(word).split())
        if not text or len(text) > 200:
            raise ValueError('Type a word to look up')
        wanted = search_sources(dictionary)
        lookup = lookup_text(text)
        result = {'word': text, 'lookup': lookup, 'sources': [], 'suggestions': [], 'audio': '', 'audio_db': ''}
        chosen = self.chosen(names)
        best = {}  # One card per dictionary (each Lexin language apart): the newest saved in a chosen database.
        result['busy'], result['unreadable'] = [], []
        answers = store.each(lambda path: store.saved_cards(path, lookup, wanted, self.audio_dir(path), self.elsewhere(path)), chosen, result['unreadable'])
        for order, (path, cards) in enumerate(zip(chosen, answers)):
            if cards is None:  # Being written to, or damaged: answered from the other databases.
                if path.stem not in result['unreadable']:
                    result['busy'].append(path.stem)
                continue
            for card in cards:
                ident = (card['source'], card['translation'])
                rank = (card['saved_at'], -order)
                if ident not in best or rank > best[ident][0]:
                    best[ident] = (rank, card, path)
        for _, card, path in sorted(best.values(), key=lambda item: -item[0][1]):  # In database order.
            spec = SOURCE_SPECS.get(card['source'])
            result['sources'].append({'name': card['source'], 'title': spec.title if spec else card['source'],
                                      'rtl': bool(spec and spec.rtl), 'status': 'ok', 'html': card['html'],
                                      'message': '', 'cached': True, 'offline': False,
                                      'translation': card['translation'], 'db': path.stem})
            if not result['audio'] and card['sound'] and self.has_sound(path, card['sound']):
                result['audio'], result['audio_db'] = card['sound'], path.stem
        shown = [(card, path) for _, card, path in sorted(best.values(), key=lambda item: -item[0][1])]
        if not result['audio']:  # A recording on a card (Oxford, Cambridge ...) in the chosen English accent.
            result['audio'], result['audio_db'] = self.card_recording(shown, other=False)
        if not result['audio']:  # The headword recording saved in a chosen database's audio folder.
            for path in chosen:
                sound = store.find_sound(self.audio_dir(path), lookup, self.settings.english_accent, path)
                if sound:
                    result['audio'], result['audio_db'] = sound, path.stem
                    break
        if not result['audio']:  # A recording on a card in the other accent.
            result['audio'], result['audio_db'] = self.card_recording(shown)
        # Nothing saved for it: perhaps a Norwegian compound of words Lexin has (sykkelveien = sykkel + vei).
        result['parts'] = store.compound_parts(chosen, lookup) if not result['sources'] else []
        result['css'] = self.css()
        return result

    def choices(self, names=None):
        """The dictionary picker: every dictionary saved in the chosen databases, Lexin once per language."""
        saved = set()
        for path in self.chosen(names):
            info = path.stat()
            stamp = (info.st_mtime_ns, info.st_size)  # Read again only when the file changed.
            if self._dictionaries.get(str(path), (None,))[0] != stamp:
                found = store.dictionaries(path)
                if found is None:  # Busy now: not kept, read again next time.
                    continue
                self._dictionaries[str(path)] = (stamp, found)
            saved.update(self._dictionaries[str(path)][1])
        return [{'id': f'lexin:{translation}' if source == 'lexin' else source, 'source': source,
                 'translation': translation, 'saved': True} for source, translation in sorted(saved, key=choice_order)]

    @property
    def history_path(self):
        """history.json next to the settings file (None without one: nothing kept)."""
        return self.settings_path.with_name('history.json') if self.settings_path else None

    def history(self):
        return {'words': wordlist.read_history(self.history_path), 'kept': self.history_path is not None}

    @property
    def records_path(self):
        """wordlist.json next to the settings file: what the word list page keeps about each word."""
        return self.settings_path.with_name('wordlist.json') if self.settings_path else None

    @property
    def page_path(self):
        """page.json next to the settings file: the page's theme and language. Kept here and not only in the
        browser, which forgets them when the page opens on another port or in another browser."""
        return self.settings_path.with_name('page.json') if self.settings_path else None

    def page(self):
        """{'theme': name or '', 'lang': code or ''}; only plain names, as they are put in the page."""
        try:
            data = json.loads(self.page_path.read_text(encoding='utf-8')) if self.page_path else {}
        except (OSError, ValueError):
            data = {}
        data = data if isinstance(data, dict) else {}
        return {key: data[key] if PAGE_NAME.fullmatch(str(data.get(key) or '')) else '' for key in ('theme', 'lang')}

    def save_page(self, values):
        with self._page_lock:
            page = self.page()
            page.update({k: values[k] for k in page if PAGE_NAME.fullmatch(str(values.get(k) or ''))})
            if self.page_path and page != self.page():
                partial = self.page_path.with_name('page.json.saving')
                partial.write_text(json.dumps(page), encoding='utf-8')
                settings_file.put_in_place(partial, self.page_path)
        return page

    def add_to_list(self, word, source=None):
        found = wordlist.add_word(self.settings.word_list, word)
        if found.get('added'):
            wordlist.note_added(self.records_path, self.settings.word_list, word, source)
        return found

    def list_table(self):
        table = wordlist.list_table(self.records_path, self.settings.word_list, wordlist.read_history(self.history_path))
        table['kept'] = self.records_path is not None
        return table

    def change_list(self, words, values):
        allowed = {k: values[k] for k in ('anki', 'source', 'note', 'deleted', 'forget', 'default_source') if k in values}
        wordlist.change(self.records_path, self.settings.word_list, words, allowed)
        return self.list_table()

    def export_list(self, words, kind):
        return wordlist.export(self.list_table(), words, kind)

    def settings_state(self):
        on_file = settings_file.load(self.settings_path) if self.settings_path else self.settings  # Not a --port given at start.
        return {'databases': str(self.settings.databases), 'audio': str(self.settings.audio),
                'english_accent': self.settings.english_accent, 'file': str(self.settings_path or ''),
                'word_list': self.settings.word_list, 'port': on_file.port, 'open_browser': on_file.open_browser,
                **{key: getattr(self.settings, key) for key in ('databases_url', 'audio_url', 'fonts', 'fonts_url', 'packages')},
                'found': [p.name for p in self.databases()]}

    def save_settings(self, values):
        """Check and save the folders (settings.toml) and use them from now on."""
        databases = Path(str(values.get('databases') or '').strip()).expanduser()
        audio = Path(str(values.get('audio') or '').strip()).expanduser()
        if self.settings_path:  # The folders of a first start are made; any other has to be there.
            for folder, name in ((databases, 'Cache'), (audio, 'Audio')):
                if folder == self.settings_path.resolve().parent / name:
                    folder.mkdir(exist_ok=True)
        if not databases.is_absolute() or not databases.is_dir():
            raise ValueError(f'Not a folder: {databases}')
        if not audio.is_absolute() or not audio.is_dir():
            raise ValueError(f'Not a folder: {audio}')
        accent = values.get('english_accent', 'us')
        if accent not in ('us', 'uk'):
            raise ValueError('english_accent must be us or uk')
        word_list = wordlist.check_list(values.get('word_list'))
        if self.settings_path is None:
            raise ValueError('No settings file')
        changed = {'databases': databases, 'audio': audio, 'english_accent': accent, 'word_list': word_list}
        for key in ('fonts', 'packages'):
            if key in values:
                folder = Path(str(values[key] or '').strip()).expanduser()
                if str(values[key] or '').strip() and not (folder.is_absolute() and folder.is_dir()):
                    raise ValueError(f'Not a folder: {folder}')
                changed[key] = str(folder) if str(values[key] or '').strip() else ''
        for key in ('databases_url', 'audio_url', 'fonts_url'):
            if key in values:
                changed[key] = ' '.join(downloads.addresses(values[key]))
        on_file = settings_file.load(self.settings_path)  # Its port and open_browser, not a --port given at start.
        start = {}  # Used from the next start on.
        if 'port' in values:
            if not str(values['port']).isdecimal() or int(values['port']) > 65535:
                raise ValueError('The port is a number from 0 to 65535')
            start['port'] = int(values['port'])
        if 'open_browser' in values:
            start['open_browser'] = values['open_browser'] is True
        settings_file.save(self.settings_path, replace(on_file, **changed, **start))
        self.settings = replace(self.settings, **changed)
        return self.settings_state()

    # Settings > Download, packages, icon ---------------------------------------------------------------
    def fonts_dir(self):
        return Path(self.settings.fonts) if self.settings.fonts else ROOT / 'fonts'

    def font(self, name):
        """A font file by its name: in the chosen folder, else among the program's own."""
        for folder in (self.fonts_dir(), ROOT / 'fonts'):
            if name in FONT_FILES and (folder / name).is_file():
                return folder / name
        return None

    def setup_state(self):
        return {'packages': packages.status(), 'python': sys.version.split()[0], 'job': self.downloads.state(),
                'shortcut': shortcut.state(), 'found': [p.name for p in self.databases()],
                'fonts_missing': [name for name in FONT_FILES if not self.font(name)], 'fonts_folder': str(self.fonts_dir())}

    def download(self, kind):
        """Start downloading from the saved address into the saved folder ('packages': with pip)."""
        if kind == 'packages':
            self.downloads.packages(self.settings.packages)
        elif kind in ('databases', 'audio', 'fonts'):
            folder = {'databases': self.settings.databases, 'audio': self.settings.audio, 'fonts': self.fonts_dir()}[kind]
            self.downloads.files(kind, getattr(self.settings, kind + '_url'), folder)
        else:
            raise ValueError('Unknown download')
        return self.setup_state()

    def browse(self, current='', kind='folder'):
        """A native "Choose a folder" dialog on this computer (kind 'list': choose or name the word list's
        file); the chosen path or None."""
        try:
            import tkinter as tk
            from tkinter import filedialog
        except ImportError as exc:
            raise ValueError('No folder dialog on this computer (tkinter): type the folder instead') from exc
        if not self._browsing.acquire(blocking=False):
            raise ValueError('A folder dialog is already open')
        try:
            here = Path(current) if current else None
            start = here if here and here.is_dir() else here.parent if here and here.parent.is_dir() else Path.home()
            root = tk.Tk()
            try:
                root.withdraw()
                root.attributes('-topmost', True)
                if kind == 'list':
                    chosen = filedialog.asksaveasfilename(
                        parent=root, initialdir=str(start), initialfile=here.name if here and here.suffix else 'Words.xlsx',
                        confirmoverwrite=False, defaultextension='.xlsx',
                        filetypes=[('Excel', '*.xlsx'), ('CSV', '*.csv'), ('Text', '*.txt')])
                else:
                    chosen = filedialog.askdirectory(parent=root, initialdir=str(start), mustexist=True)
            finally:
                root.destroy()
        except tk.TclError as exc:
            raise ValueError(f'No folder dialog: {exc}') from exc
        finally:
            self._browsing.release()
        return str(Path(chosen)) if chosen else None

    def search(self, query, names=None, dictionary=None):
        query = str(query or '').strip()[:200]
        paths = self.chosen(names)
        result = (store.search(paths, query, sources=search_sources(dictionary)) if query
                  else {'query': '', 'sections': [], 'headword_only': []})
        result['status'] = store.status(self.databases())
        return result

    def card(self, name, ref):
        path = self.database(name)
        found = store.card(path, ref, self.audio_dir(path), self.elsewhere(path))
        if found is None:
            return None
        found['css'] = self.css()
        found['db'] = name
        if found['audio'] and not self.has_sound(path, found['audio']):
            found['audio'] = ''
        if not found['audio']:
            found['audio'] = self.card_recording([(found, path)], other=False)[0]
        if not found['audio']:
            found['audio'] = store.find_sound(self.audio_dir(path), found.get('word', ''), self.settings.english_accent, path)
        if not found['audio']:
            found['audio'] = self.card_recording([(found, path)])[0]
        return found

    def card_recording(self, cards, other=True):
        """(file, database name) of the first UK / US recording of the word on [(card, path)], in the chosen
        English accent when a card has it, else (other) the other one; ('', '') when none has one."""
        accent = self.settings.english_accent
        for choice in (accent, 'uk' if accent == 'us' else 'us')[:2 if other else 1]:
            for card, path in cards:
                name = (card.get('recordings') or {}).get(choice)
                if name:
                    return name, path.stem
        return '', ''

    def media(self, name, database):
        """(bytes, type) of a recording in a database's audio folder, else in the database: a plain file name
        with a sound extension only (never a path)."""
        kind = MEDIA_TYPES.get(Path(name).suffix.lower())
        if not kind or not name or name != Path(name).name or name.startswith('.') or '\\' in name or '/' in name:
            return None
        folder = self.audio_dir(self.database(database))
        path = folder / name
        if path.is_file() and path.resolve().parent == folder.resolve():
            return path.read_bytes(), kind
        # Else kept in the database itself: its sound_files (the audio folder packed in), the recordings
        # archived with the saved pages (Oxford, Cambridge ...), Lexin's table sounds. The old media/ folder
        # next to the databases is not read.
        data = store.saved_media(self.database(database), name)
        if data:
            return data, kind
        for other, folder in self.elsewhere(self.database(database)):  # A card saved in one database, its
            path = folder / name                                         # recording kept by another.
            if path.is_file() and path.resolve().parent == folder.resolve():
                return path.read_bytes(), kind
            data = store.packed_media(other, name)
            if data:
                return data, kind
        return None


def error_text(exc):
    if store.is_busy(exc):
        return 'The database is busy: Anki Card Generator is writing to it. Try again in a moment.'
    return str(exc)


def make_handler(app, port_holder):
    class Handler(BaseHTTPRequestHandler):
        server_version = 'Dictionary'

        def log_message(self, *args):
            pass

        def handle(self):
            try:
                super().handle()
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass  # The page went on before the answer came (a new search, a reload): nothing to answer.

        def _send(self, status, body, content_type='application/json', download=None, keep=0):
            data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode('utf-8')
            self.send_response(status)
            self.send_header('Content-Type', content_type + ('; charset=utf-8' if content_type.startswith(('text/', 'application/json')) else ''))
            self.send_header('Content-Length', str(len(data)))
            self.send_header('Cache-Control', f'max-age={keep}' if keep else 'max-age=86400' if content_type in ('font/ttf', 'audio/mpeg') else 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            if download:
                self.send_header('Content-Disposition', "attachment; filename*=UTF-8''" + quote(download))
            self.send_header('Content-Security-Policy',
                             "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:")
            self.end_headers()
            self.wfile.write(data)

        def _allowed_host(self):
            port = port_holder['port']
            hosts = {f'127.0.0.1:{port}', f'localhost:{port}'}
            origin = self.headers.get('Origin')
            return self.headers.get('Host', '') in hosts and (origin is None or origin in {'http://' + h for h in hosts})

        def _authorized(self):
            return self._allowed_host() and secrets.compare_digest(self.headers.get('X-Token', '').encode(), app.token.encode())

        def do_GET(self):
            if not self._allowed_host():
                return self._send(HTTPStatus.FORBIDDEN, {'error': 'Forbidden host'})
            route, _, query = self.path.partition('?')
            params = {key: values[0] for key, values in parse_qs(query).items()}
            if route.startswith('/fonts/'):
                name = route[len('/fonts/'):]
                path = app.font(name)
                if path is None:
                    return self._send(HTTPStatus.NOT_FOUND, {'error': 'Not found'})
                return self._send(HTTPStatus.OK, path.read_bytes(), 'font/ttf')
            if route.startswith('/media/'):  # Plain GET without the token: <audio> cannot send headers.
                try:
                    found = app.media(unquote(route[len('/media/'):]), params.get('db', ''))
                except ValueError:
                    found = None
                if found is None:
                    return self._send(HTTPStatus.NOT_FOUND, {'error': 'Not found'})
                return self._send(HTTPStatus.OK, *found)
            if route == '/' or route.startswith('/static/'):
                name = 'index.html' if route == '/' else route[len('/static/'):]
                if name not in STATIC_FILES:
                    return self._send(HTTPStatus.NOT_FOUND, {'error': 'Not found'})
                data = (STATIC / name).read_bytes()
                if name == 'index.html':  # A new script or style is fetched again, not taken from the cache.
                    data = data.replace(b'{version}', static_version().encode())
                    page = app.page()  # The theme is in the page itself: it is drawn in it from the start.
                    data = data.replace(b'data-theme="modern"', (
                        f'data-theme="modern" data-kept-theme="{page["theme"]}" data-kept-lang="{page["lang"]}"').encode(), 1)
                # A script or style asked for by its version never changes: kept by the browser.
                return self._send(HTTPStatus.OK, data, STATIC_FILES[name], keep=31536000 if params.get('v') == static_version() else 0)
            if not self._authorized():
                return self._send(HTTPStatus.FORBIDDEN, {'error': 'Missing or wrong session token'})
            try:
                if route == '/api/state':
                    return self._send(HTTPStatus.OK, app.state(params.get('lang')))
                if route == '/api/search':
                    names = params.get('dbs')
                    return self._send(HTTPStatus.OK, app.search(
                        params.get('q', ''), None if names is None else [n for n in names.split('|') if n], params.get('dict')))
                if route == '/api/settings':
                    return self._send(HTTPStatus.OK, app.settings_state())
                if route == '/api/setup':
                    return self._send(HTTPStatus.OK, app.setup_state())
                if route == '/api/history':
                    return self._send(HTTPStatus.OK, app.history())
                if route == '/api/list':
                    return self._send(HTTPStatus.OK, app.list_table())
                if route == '/api/list/words':  # The words already in the word list, to show them as added.
                    return self._send(HTTPStatus.OK, {'words': wordlist.list_words(app.settings.word_list)})
                if route == '/api/search/status':
                    return self._send(HTTPStatus.OK, {'status': store.status(app.databases())})
                if route == '/api/search/card':
                    found = app.card(params.get('db', ''), params.get('ref', ''))
                    return self._send(HTTPStatus.OK if found else HTTPStatus.NOT_FOUND, found or {'error': 'Not found'})
            except (OSError, ValueError, sqlite3.Error) as exc:
                return self._send(HTTPStatus.BAD_REQUEST, {'error': error_text(exc)})
            except Exception as exc:  # Always an answer the page can show, never a dropped connection.
                return self._send(HTTPStatus.INTERNAL_SERVER_ERROR, {'error': f'{type(exc).__name__}: {exc}'})
            return self._send(HTTPStatus.NOT_FOUND, {'error': 'Not found'})

        def do_POST(self):
            length = int(self.headers.get('Content-Length') or 0)
            raw = self.rfile.read(length) if 0 < length <= MAX_BODY else b''
            if not self._authorized():
                return self._send(HTTPStatus.FORBIDDEN, {'error': 'Missing or wrong session token'})
            try:
                if length > MAX_BODY:
                    raise ValueError('Request too large')
                body = json.loads(raw or b'{}')
                if not isinstance(body, dict):
                    raise ValueError('Expected a JSON object')
                names = body.get('databases')
                names = names if isinstance(names, list) else None
                if self.path == '/api/dictionary':
                    return self._send(HTTPStatus.OK, app.dictionary(str(body.get('word') or ''), body.get('dictionary'), names))
                if self.path == '/api/dictionary/choices':
                    return self._send(HTTPStatus.OK, {'choices': app.choices(names)})
                if self.path == '/api/settings':
                    return self._send(HTTPStatus.OK, app.save_settings(body))
                if self.path == '/api/setup/download':
                    return self._send(HTTPStatus.OK, app.download(str(body.get('kind') or '')))
                if self.path == '/api/setup/stop':
                    app.downloads.stop()
                    return self._send(HTTPStatus.OK, app.setup_state())
                if self.path == '/api/setup/shortcut':
                    shortcut.change(str(body.get('place') or ''), body.get('on') is True)
                    return self._send(HTTPStatus.OK, app.setup_state())
                if self.path == '/api/page':
                    return self._send(HTTPStatus.OK, app.save_page(body))
                if self.path == '/api/clipboard':  # The Paste button; only the start, never a whole copied document.
                    text = clipboard.read_text()
                    return self._send(HTTPStatus.OK, {'text': None if text is None else text.strip()[:200]})
                if self.path == '/api/browse':
                    return self._send(HTTPStatus.OK, {'path': app.browse(str(body.get('current') or ''), str(body.get('kind') or 'folder'))})
                if self.path == '/api/list/add':
                    return self._send(HTTPStatus.OK, app.add_to_list(body.get('word'), body.get('source')))
                if self.path == '/api/list/change':
                    return self._send(HTTPStatus.OK, app.change_list(body.get('words') or [], body.get('values') or {}))
                if self.path == '/api/list/export':
                    data, kind, name = app.export_list(body.get('words'), str(body.get('format') or 'csv'))
                    return self._send(HTTPStatus.OK, data, kind, name)
                if self.path == '/api/history/add':
                    wordlist.remember(app.history_path, body.get('word'))
                    return self._send(HTTPStatus.OK, {'ok': True})
                if self.path == '/api/history/remove':
                    wordlist.forget(app.history_path, str(body.get('word') or '') if not body.get('all') else None)
                    return self._send(HTTPStatus.OK, app.history())
            except (OSError, ValueError, sqlite3.Error) as exc:
                return self._send(HTTPStatus.BAD_REQUEST, {'error': error_text(exc)})
            except Exception as exc:
                return self._send(HTTPStatus.INTERNAL_SERVER_ERROR, {'error': f'{type(exc).__name__}: {exc}'})
            return self._send(HTTPStatus.NOT_FOUND, {'error': 'Not found'})

    return Handler


class Server(ThreadingHTTPServer):
    """One program to a port. On Windows "reuse address", Python's default, lets a second copy open on a port in
    use, and the page's requests then reach either of them."""
    daemon_threads = True
    allow_reuse_address = sys.platform != 'win32'

    def server_bind(self):
        if sys.platform == 'win32':
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def create_server(settings, port=None, settings_path=None):
    app = DictionaryApp(settings, settings_path)
    port = settings.port if port is None else port
    holder = {'port': port}
    server = Server(('127.0.0.1', port), make_handler(app, holder))
    holder['port'] = server.server_address[1]
    return server, app


def serve(settings, open_browser=None, settings_path=None):
    server, app = create_server(settings, settings_path=settings_path)
    if settings_path:
        store.SPELLINGS.keep_in(Path(settings_path).with_name('spellings.json'))
    for path in app.databases():  # Read ahead, so that the first look-up does not wait.
        store.SPELLINGS.find(path, '', wait=False)
    url = f'http://127.0.0.1:{server.server_address[1]}/#token={app.token}'
    print(f'Dictionary: {url}\nDatabases: {settings.databases}\nKeep this window open while you use the '
          'dictionary. Press Ctrl+C here to close it.', flush=True)
    if settings.open_browser if open_browser is None else open_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0
