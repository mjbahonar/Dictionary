"""The Python packages in requirements.txt: which are installed, and installing the missing ones with pip.

Used by main.py before anything else is imported, so only the standard library here."""
import importlib
from importlib import metadata
import importlib.util
import os
from pathlib import Path
import re
import site
import subprocess
import sys

REQUIREMENTS = Path(__file__).resolve().parent.parent / 'requirements.txt'
NEEDED = {'beautifulsoup4': 'bs4'}  # Without these the program cannot start; the others are for one feature.


def _numbers(version):
    return tuple(int(n) for n in re.findall(r'\d+', version)[:3])


def status(path=REQUIREMENTS):
    """[{name, wanted, installed ('' when missing), ok, needed}] for each line of requirements.txt."""
    rows = []
    for line in Path(path).read_text(encoding='utf-8').splitlines():
        found = re.match(r'\s*([A-Za-z0-9._-]+)\s*(?:>=\s*([0-9.]+))?', line.split('#')[0])
        if not found:
            continue
        name, wanted = found[1], found[2] or ''
        try:
            installed = metadata.version(name)
        except metadata.PackageNotFoundError:
            installed = ''
        rows.append({'name': name, 'wanted': wanted, 'installed': installed, 'needed': name in NEEDED,
                     'ok': bool(installed) and _numbers(installed) >= _numbers(wanted)})
    return rows


def missing():
    return [row['name'] for row in status() if not row['ok']]


def install(folder='', quiet=True):
    """Install requirements.txt with pip, from the internet or from a folder of downloaded packages (.whl).
    '' when it worked, else what went wrong."""
    if importlib.util.find_spec('pip') is None:
        return 'pip is not installed for this Python (python -m ensurepip, or in Termux: pkg install python-pip)'
    command = [sys.executable, '-m', 'pip', 'install', '--disable-pip-version-check', '--no-input',
               '--timeout', '15', '--retries', '1', '-r', str(REQUIREMENTS)]
    if folder:
        if not Path(folder).is_dir():
            return f'Not a folder: {folder}'
        command += ['--no-index', '--find-links', str(folder)]
    try:
        done = subprocess.run(command, capture_output=quiet, text=True, encoding='utf-8', errors='replace', timeout=900,
                              env={**os.environ, 'PYTHONIOENCODING': 'utf-8'})
    except (OSError, subprocess.TimeoutExpired) as exc:
        return f'pip did not finish: {exc}'
    user = site.getusersitepackages()  # pip may have just made this folder: used from now on, without a restart.
    if site.ENABLE_USER_SITE and Path(user).is_dir() and user not in sys.path:
        site.addsitedir(user)
    importlib.invalidate_caches()
    if done.returncode:
        lines = [line for line in (done.stderr or '').splitlines() if line.strip()]
        errors = [line for line in lines if line.lower().startswith('error')]
        return (errors or lines or [f'pip ended with code {done.returncode}'])[-1][:400]
    return ''


def ensure(folder=''):
    """At the start: install what is missing. False when the program cannot start without it."""
    names = missing()
    if not names:
        return True
    print(f'Installing what the dictionary needs: {", ".join(names)} ...', flush=True)
    problem = install(folder, quiet=False)
    absent = [name for name, module in NEEDED.items() if importlib.util.find_spec(module) is None]
    if absent:
        print(f'Could not install {", ".join(absent)}{": " + problem if problem else ""}\nConnect to the internet and start '
              f'again, or run: "{sys.executable}" -m pip install -r "{REQUIREMENTS}"', file=sys.stderr)
        return False
    if problem:
        print(f'Not everything was installed ({problem}). The dictionary starts; Settings can try again.', file=sys.stderr)
    return True
