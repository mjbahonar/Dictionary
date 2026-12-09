"""Dictionary: an offline English dictionary over the saved databases of Anki Card Generator.

    python main.py                     opens the page in the browser
    python main.py --settings other.toml --port 8765 --no-browser
"""
import argparse
from pathlib import Path
import sys

from dictionary import settings as settings_module
from dictionary.server import serve


def main(argv=None):
    parser = argparse.ArgumentParser(description='Offline English dictionary (read-only).')
    parser.add_argument('--settings', default=str(Path(__file__).with_name('settings.toml')),
                        help='settings file (default: settings.toml next to main.py)')
    parser.add_argument('--port', type=int, help='port of the local page (default: from the settings)')
    parser.add_argument('--no-browser', action='store_true', help='do not open the browser')
    args = parser.parse_args(argv)
    settings = settings_module.load(args.settings)
    if args.port is not None:
        settings = settings_module.Settings(**{**settings.__dict__, 'port': args.port})
    if not settings.databases.is_dir():  # Still starts: the folders can be chosen on the page (Settings).
        print(f'The databases folder does not exist: {settings.databases}', file=sys.stderr)
    return serve(settings, open_browser=False if args.no_browser else None, settings_path=args.settings)


if __name__ == '__main__':
    sys.exit(main())
