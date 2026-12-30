"""settings.toml: where the databases and their recordings are. Relative paths start from the folder of
the settings file."""
from dataclasses import dataclass
import json
import os
from pathlib import Path
import sys
import time
import tomllib

DEFAULTS = {
    'databases': 'Cache',
    'audio': 'Audio',
    'english_accent': 'us',
    'port': 8765,
    'open_browser': True,
    'word_list': '',
    'databases_url': '',
    'audio_url': '',
    'fonts': '',
    'fonts_url': '',
    'packages': '',
}


@dataclass(frozen=True)
class Settings:
    databases: Path    # Folder whose *.sqlite3 files are searched (not *.before-* backups).
    audio: Path        # Folder with one subfolder of recordings per database, named after its file.
    english_accent: str = 'us'
    port: int = 8765   # The same port each time, so the browser keeps the page's clipboard
                       # permission (a page on another port is another site to it); 0: any free port.
    open_browser: bool = True
    word_list: str = ''   # File the "Add to list" button adds words to (.xlsx, .csv, .txt); '' for none.
    databases_url: str = ''  # Addresses the page's Download buttons fetch from (nothing is fetched by itself).
    audio_url: str = ''
    fonts: str = ''       # Folder of extra theme fonts; '' for fonts/ next to main.py.
    fonts_url: str = ''
    packages: str = ''    # Folder of downloaded Python packages (.whl) to install from; '' for the internet.


def load(path):
    """Settings from a TOML file; missing keys (or a missing file) use DEFAULTS."""
    path = Path(path)
    data = {}
    if path.is_file():
        try:
            data = tomllib.loads(path.read_text(encoding='utf-8-sig'))  # Notepad may put a BOM first.
        except (OSError, ValueError) as exc:  # Still starts; the page can save a good file.
            print(f'Settings file not read ({exc}); using the defaults.', file=sys.stderr)
    values = {**DEFAULTS, **{k: v for k, v in data.items() if k in DEFAULTS}}

    def resolve(value):
        folder = Path(str(value)).expanduser()
        return folder if folder.is_absolute() else (path.parent / folder).resolve()

    accent = str(values['english_accent']).lower()
    try:
        port = int(values['port'])
    except (TypeError, ValueError):
        port = 0
    def optional(key):
        return str(resolve(values[key])) if str(values[key] or '').strip() else ''

    return Settings(databases=resolve(values['databases']), audio=resolve(values['audio']),
                    english_accent=accent if accent in ('us', 'uk') else 'us',
                    port=port if 0 <= port <= 65535 else 0, open_browser=values['open_browser'] is not False,
                    word_list=optional('word_list'), fonts=optional('fonts'), packages=optional('packages'),
                    **{key: ' '.join(str(values[key] or '').split()) for key in ('databases_url', 'audio_url', 'fonts_url')})


TEMPLATE = """# Dictionary settings (also changed on the page: Settings). Relative paths start from this file's folder.

# Folder of the dictionary databases: every *.sqlite3 in it is read (never written);
# *.before-* backups are skipped.
databases = {databases}

# Folder of the recordings: each database's are in <audio>/<database file name without .sqlite3>,
# e.g. Audio/dictionaries-English.
audio = {audio}

# Which Fastdic recording to play first: "us" or "uk".
english_accent = {english_accent}

# Port of the local page and whether to open it in the browser at start. Keep the same port: the browser
# remembers the clipboard permission (Paste) per port. 0 = any free port each time.
port = {port}
open_browser = {open_browser}

# The word list: "Add to list" puts a word at its end (an .xlsx, .csv or .txt file; "" for none).
word_list = {word_list}

# Addresses for Settings > Download (http or https, several with a space between them). Nothing is downloaded
# by itself. databases_url: a .sqlite3 file or a .zip of them; audio_url: a .zip of the recordings' folders;
# fonts_url: a theme font or a .zip of them.
databases_url = {databases_url}
audio_url = {audio_url}
fonts_url = {fonts_url}

# Folder of the extra theme fonts ("" for fonts/ next to main.py).
fonts = {fonts}

# Folder of downloaded Python packages (.whl) to install from, without internet ("" to download them).
packages = {packages}
"""


def put_in_place(partial, path):
    """Give a file written whole its name. Windows refuses that while another request or program has the old one
    open, most often for a few milliseconds: tried again for a second."""
    for wait in (0.01, 0.02, 0.05, 0.1, 0.2, 0.3, 0.3, None):
        try:
            return os.replace(partial, path)
        except PermissionError:
            if wait is None:
                Path(partial).unlink(missing_ok=True)
                raise
            time.sleep(wait)


def _toml(text):
    """text as a TOML string. Letters as they are: JSON's escapes of an emoji are not allowed in TOML."""
    return json.dumps(text, ensure_ascii=False).replace('\x7f', '\\u007f')


def save(path, settings):
    """Write the settings file (only this file; nothing else is written)."""
    text = TEMPLATE.format(databases=_toml(Path(settings.databases).as_posix()),
                           audio=_toml(Path(settings.audio).as_posix()),
                           english_accent=_toml(settings.english_accent), port=int(settings.port),
                           open_browser='true' if settings.open_browser else 'false',
                           word_list=_toml(Path(settings.word_list).as_posix() if settings.word_list else ''),
                           **{key: _toml(Path(value).as_posix() if value else '')
                              for key, value in (('fonts', settings.fonts), ('packages', settings.packages))},
                           **{key: _toml(getattr(settings, key)) for key in ('databases_url', 'audio_url', 'fonts_url')})
    path = Path(path)
    partial = path.with_name(path.name + '.saving')  # Written whole, then put in place: never half a file.
    partial.write_text(text, encoding='utf-8', newline='\n')
    put_in_place(partial, path)
