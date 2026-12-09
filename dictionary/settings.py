"""settings.toml: where the databases and their recordings are. Relative paths start from the folder of
the settings file."""
from dataclasses import dataclass
from pathlib import Path
import tomllib

DEFAULTS = {
    'databases': 'C:/Anki-Card-Generator/Cache',
    'audio': 'C:/Anki-Card-Generator/Audio',
    'english_accent': 'us',
    'port': 0,
    'open_browser': True,
}


@dataclass(frozen=True)
class Settings:
    databases: Path    # Folder whose *.sqlite3 files are searched (not *.before-* backups).
    audio: Path        # Folder with one subfolder of recordings per database, named after its file.
    english_accent: str = 'us'
    port: int = 0      # 0: any free port.
    open_browser: bool = True


def load(path):
    """Settings from a TOML file; missing keys (or a missing file) use DEFAULTS."""
    path = Path(path)
    data = {}
    if path.is_file():
        with path.open('rb') as stream:
            data = tomllib.load(stream)
    values = {**DEFAULTS, **{k: v for k, v in data.items() if k in DEFAULTS}}

    def resolve(value):
        folder = Path(str(value)).expanduser()
        return folder if folder.is_absolute() else (path.parent / folder).resolve()

    accent = str(values['english_accent']).lower()
    return Settings(databases=resolve(values['databases']), audio=resolve(values['audio']),
                    english_accent=accent if accent in ('us', 'uk') else 'us',
                    port=int(values['port']), open_browser=bool(values['open_browser']))
