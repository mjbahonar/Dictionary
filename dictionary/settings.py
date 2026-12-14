"""settings.toml: where the databases and their recordings are. Relative paths start from the folder of
the settings file."""
from dataclasses import dataclass
import json
import os
from pathlib import Path
import sys
import tomllib

DEFAULTS = {
    'databases': 'C:/Anki-Card-Generator/Cache',
    'audio': 'C:/Anki-Card-Generator/Audio',
    'english_accent': 'us',
    'port': 8765,
    'open_browser': True,
    'word_list': '',
}


@dataclass(frozen=True)
class Settings:
    databases: Path    # Folder whose *.sqlite3 files are searched (not *.before-* backups).
    audio: Path        # Folder with one subfolder of recordings per database, named after its file.
    english_accent: str = 'us'
    port: int = 8765   # The same port each time, so the browser keeps the page's theme and clipboard
                       # permission (a page on another port is another site to it); 0: any free port.
    open_browser: bool = True
    word_list: str = ''   # File the "Add to list" button adds words to (.xlsx, .csv, .txt); '' for none.


def load(path):
    """Settings from a TOML file; missing keys (or a missing file) use DEFAULTS."""
    path = Path(path)
    data = {}
    if path.is_file():
        try:
            with path.open('rb') as stream:
                data = tomllib.load(stream)
        except (OSError, tomllib.TOMLDecodeError) as exc:  # Still starts; the page can save a good file.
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
    return Settings(databases=resolve(values['databases']), audio=resolve(values['audio']),
                    english_accent=accent if accent in ('us', 'uk') else 'us',
                    port=port if 0 <= port <= 65535 else 0, open_browser=values['open_browser'] is not False,
                    word_list=str(resolve(values['word_list'])) if str(values['word_list'] or '').strip() else '')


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
# remembers the theme and the clipboard permission (Paste) per port. 0 = any free port each time.
port = {port}
open_browser = {open_browser}

# The word list: "Add to list" puts a word at its end (an .xlsx, .csv or .txt file; "" for none).
word_list = {word_list}
"""


def save(path, settings):
    """Write the settings file (only this file; nothing else is written)."""
    text = TEMPLATE.format(databases=json.dumps(Path(settings.databases).as_posix()),
                           audio=json.dumps(Path(settings.audio).as_posix()),
                           english_accent=json.dumps(settings.english_accent), port=int(settings.port),
                           open_browser='true' if settings.open_browser else 'false',
                           word_list=json.dumps(Path(settings.word_list).as_posix() if settings.word_list else ''))
    path = Path(path)
    partial = path.with_name(path.name + '.saving')  # Written whole, then put in place: never half a file.
    partial.write_text(text, encoding='utf-8', newline='\n')
    os.replace(partial, path)
