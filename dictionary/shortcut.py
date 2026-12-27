"""The "Dictionary" shortcut with the program's icon in the Start menu and on the desktop (Windows)."""
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / 'add-shortcut.ps1'
PLACES = {'start': 2, 'desktop': 0x10}  # Windows' numbers of the folders: CSIDL_PROGRAMS, CSIDL_DESKTOPDIRECTORY.


def available():
    return sys.platform == 'win32'


def folder(place):
    import ctypes
    path = ctypes.create_unicode_buffer(260)
    if ctypes.windll.shell32.SHGetFolderPathW(None, PLACES[place], None, 0, path):
        raise OSError(f'Windows did not tell where the folder is: {place}')
    return Path(path.value)


def state():
    """{'start': bool, 'desktop': bool}; None where there are no shortcuts (not Windows)."""
    if not available():
        return None
    return {place: (folder(place) / 'Dictionary.lnk').is_file() for place in PLACES}


def change(place, on):
    """Make the shortcut, or take it away (only one that starts this program)."""
    if not available():
        raise ValueError('Shortcuts are made on Windows only')
    if place not in PLACES:
        raise ValueError('Unknown place')
    done = subprocess.run(['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', str(SCRIPT), '-Folder', str(folder(place)),
                           '-Python', sys.executable] + ([] if on else ['-Remove']), capture_output=True, text=True,
                          errors='replace', timeout=60, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    if done.returncode:
        raise ValueError('The shortcut was not changed: ' + ' '.join(done.stderr.split())[:300])
    return state()
