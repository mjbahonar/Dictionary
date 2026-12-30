"""Dictionary: an offline, read-only dictionary over the saved databases of Anki Card Generator.

    python main.py                     opens the page in the browser
    python main.py --settings other.toml --port 8765 --no-browser
"""
import argparse
from pathlib import Path
import sys

from dictionary import packages, settings as settings_module


def main(argv=None):
    parser = argparse.ArgumentParser(description='Offline dictionary (read-only).')
    parser.add_argument('--settings', default=str(Path(__file__).with_name('settings.toml')),
                        help='settings file (default: settings.toml next to main.py)')
    parser.add_argument('--port', type=int, help='port of the local page (default: from the settings)')
    parser.add_argument('--no-browser', action='store_true', help='do not open the browser')
    args = parser.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):  # Into a file: a folder's Persian name must not stop the start.
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(errors='replace')
    settings = settings_module.load(args.settings)
    if not packages.ensure(settings.packages):  # The first start installs what requirements.txt lists.
        return 1
    from dictionary.server import serve  # Only now: it needs those packages.
    if args.port is not None:
        settings = settings_module.Settings(**{**settings.__dict__, 'port': args.port})
    if not settings.databases.is_dir():  # Still starts: the folders can be chosen on the page (Settings).
        print(f'The databases folder does not exist: {settings.databases}', file=sys.stderr)
    open_browser = False if args.no_browser else None
    try:
        return serve(settings, open_browser=open_browser, settings_path=args.settings)
    except OSError as exc:  # The port is taken, most often: another copy is running.
        if not settings.port:
            print(f'Could not start: {exc}', file=sys.stderr)
            return 1
        print(f'Port {settings.port} is taken ({exc}): is the dictionary already open? Starting on another port.', file=sys.stderr)
    try:
        return serve(settings_module.Settings(**{**settings.__dict__, 'port': 0}), open_browser=open_browser,
                     settings_path=args.settings)
    except OSError as exc:
        print(f'Could not start: {exc}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
