"""The Dictionary page: a small HTTP server on 127.0.0.1 and a browser page.

Only reads: the databases (see store), the recordings in the audio folders, and the files of this app.
Nothing is looked up online and nothing is written. The page talks to the server with a random
per-session token, and requests from other hosts or origins are refused.
"""
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import secrets
import sqlite3
from urllib.parse import parse_qs, unquote
import webbrowser

from dictionary import __version__, i18n, store
from dictionary.cards.restyle import ENGLISH, SOURCE_SPECS

ROOT = Path(__file__).resolve().parent.parent
STATIC = Path(__file__).with_name('static')
STATIC_FILES = {'index.html': 'text/html', 'app.css': 'text/css', 'app.js': 'text/javascript'}
FONT_FILES = ('Vazirmatn.ttf', 'Vazirmatn-Bold.ttf')
CARD_CSS = ROOT / 'Styles' / 'cards.css'
MEDIA_TYPES = {'.mp3': 'audio/mpeg', '.ogg': 'audio/ogg', '.wav': 'audio/wav', '.m4a': 'audio/mp4'}


def lookup_text(text):
    """The word to look up: spaces tidied, a final "!" or "." dropped (not an abbreviation's dots)."""
    written = ' '.join(str(text).split())
    word = written.rstrip('!.').strip()
    kept = written.rstrip('!').strip()
    if '.' in kept.rsplit(' ', 1)[-1].rstrip('.'):
        word = kept
    return word or written


def search_sources(dictionary):
    """The page's dictionary choice as a list of sources: None for every (English) dictionary."""
    choice = str(dictionary or 'all')
    if choice == 'all':
        return None
    if choice not in ENGLISH:
        raise ValueError('Unknown dictionary')
    return [choice]


class DictionaryApp:
    def __init__(self, settings):
        self.settings = settings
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

    def css(self):
        return CARD_CSS.read_text(encoding='utf-8') if CARD_CSS.is_file() else ''

    # Answers --------------------------------------------------------------------------------------
    def state(self, language):
        return {'strings': i18n.strings(language), 'languages': i18n.languages(), 'app_version': __version__,
                'databases_folder': str(self.settings.databases), 'audio_folder': str(self.settings.audio)}

    def dictionary(self, word, dictionary=None, names=None):
        """One card per dictionary (the newest saved in a chosen database) and the headword's recording."""
        text = ' '.join(str(word).split())
        if not text or len(text) > 200:
            raise ValueError('Type a word to look up')
        sources = search_sources(dictionary)
        lookup = lookup_text(text)
        result = {'word': text, 'lookup': lookup, 'sources': [], 'suggestions': [], 'audio': '', 'audio_db': ''}
        chosen = self.chosen(names)
        best = {}
        for order, path in enumerate(chosen):
            for card in store.saved_cards(path, lookup, sources):
                rank = (card['saved_at'], -order)
                if card['source'] not in best or rank > best[card['source']][0]:
                    best[card['source']] = (rank, card, path)
        for _, card, path in sorted(best.values(), key=lambda item: -item[0][1]):  # In database order.
            spec = SOURCE_SPECS[card['source']]
            result['sources'].append({'name': card['source'], 'title': spec.title, 'rtl': spec.rtl, 'status': 'ok',
                                      'html': card['html'], 'message': '', 'cached': True, 'offline': False,
                                      'translation': '', 'db': path.stem})
            if not result['audio'] and card['sound'] and (self.audio_dir(path) / card['sound']).is_file():
                result['audio'], result['audio_db'] = card['sound'], path.stem
        if not result['audio']:
            for path in chosen:
                sound = store.find_sound(self.audio_dir(path), lookup, self.settings.english_accent)
                if sound:
                    result['audio'], result['audio_db'] = sound, path.stem
                    break
        result['css'] = self.css()
        return result

    def choices(self, names=None):
        """The dictionary picker: the English dictionaries saved in the chosen databases."""
        saved = set()
        for path in self.chosen(names):
            saved.update(store.dictionaries(path))
        return [{'id': s, 'source': s, 'translation': '', 'enabled': False, 'saved': True, 'online': False}
                for s in ENGLISH if s in saved]

    def search(self, query, names=None, dictionary=None):
        query = str(query or '').strip()[:200]
        paths = self.chosen(names)
        result = (store.search(paths, query, sources=search_sources(dictionary)) if query
                  else {'query': '', 'sections': [], 'headword_only': []})
        result['status'] = store.status(self.databases())
        return result

    def card(self, name, ref):
        path = self.database(name)
        found = store.card(path, ref)
        if found is None:
            return None
        found['css'] = self.css()
        found['db'] = name
        if found['audio'] and not (self.audio_dir(path) / found['audio']).is_file():
            found['audio'] = ''
        if not found['audio']:
            found['audio'] = store.find_sound(self.audio_dir(path), found.get('word', ''), self.settings.english_accent)
        return found

    def media(self, name, database):
        """(bytes, type) of a recording in a database's audio folder: a plain file name with a sound
        extension only (never a path)."""
        kind = MEDIA_TYPES.get(Path(name).suffix.lower())
        if not kind or not name or name != Path(name).name or name.startswith('.') or '\\' in name or '/' in name:
            return None
        folder = self.audio_dir(self.database(database))
        path = folder / name
        if path.is_file() and path.resolve().parent == folder.resolve():
            return path.read_bytes(), kind
        return None


def make_handler(app, port_holder):
    class Handler(BaseHTTPRequestHandler):
        server_version = 'Dictionary'

        def log_message(self, *args):
            pass

        def _send(self, status, body, content_type='application/json'):
            data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode('utf-8')
            self.send_response(status)
            self.send_header('Content-Type', content_type + ('; charset=utf-8' if content_type.startswith(('text/', 'application/json')) else ''))
            self.send_header('Content-Length', str(len(data)))
            self.send_header('Cache-Control', 'max-age=86400' if content_type in ('font/ttf', 'audio/mpeg') else 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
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
            return self._allowed_host() and secrets.compare_digest(self.headers.get('X-Token', ''), app.token)

        def do_GET(self):
            if not self._allowed_host():
                return self._send(HTTPStatus.FORBIDDEN, {'error': 'Forbidden host'})
            route, _, query = self.path.partition('?')
            params = {key: values[0] for key, values in parse_qs(query).items()}
            if route.startswith('/fonts/'):
                name = route[len('/fonts/'):]
                path = ROOT / 'fonts' / name
                if name not in FONT_FILES or not path.is_file():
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
                return self._send(HTTPStatus.OK, (STATIC / name).read_bytes(), STATIC_FILES[name])
            if not self._authorized():
                return self._send(HTTPStatus.FORBIDDEN, {'error': 'Missing or wrong session token'})
            try:
                if route == '/api/state':
                    return self._send(HTTPStatus.OK, app.state(params.get('lang')))
                if route == '/api/search':
                    names = params.get('dbs')
                    return self._send(HTTPStatus.OK, app.search(
                        params.get('q', ''), None if names is None else [n for n in names.split('|') if n], params.get('dict')))
                if route == '/api/search/status':
                    return self._send(HTTPStatus.OK, {'status': store.status(app.databases())})
                if route == '/api/search/card':
                    found = app.card(params.get('db', ''), params.get('ref', ''))
                    return self._send(HTTPStatus.OK if found else HTTPStatus.NOT_FOUND, found or {'error': 'Not found'})
            except (OSError, ValueError, sqlite3.Error) as exc:
                return self._send(HTTPStatus.BAD_REQUEST, {'error': str(exc)})
            return self._send(HTTPStatus.NOT_FOUND, {'error': 'Not found'})

        def do_POST(self):
            length = int(self.headers.get('Content-Length') or 0)
            raw = self.rfile.read(length) if 0 < length <= 100_000 else b''
            if not self._authorized():
                return self._send(HTTPStatus.FORBIDDEN, {'error': 'Missing or wrong session token'})
            try:
                if length > 100_000:
                    raise ValueError('Request too large')
                body = json.loads(raw or b'{}')
                names = body.get('databases')
                names = names if isinstance(names, list) else None
                if self.path == '/api/dictionary':
                    return self._send(HTTPStatus.OK, app.dictionary(str(body.get('word') or ''), body.get('dictionary'), names))
                if self.path == '/api/dictionary/choices':
                    return self._send(HTTPStatus.OK, {'choices': app.choices(names)})
            except (OSError, ValueError, sqlite3.Error) as exc:
                return self._send(HTTPStatus.BAD_REQUEST, {'error': str(exc)})
            return self._send(HTTPStatus.NOT_FOUND, {'error': 'Not found'})

    return Handler


def create_server(settings, port=None):
    app = DictionaryApp(settings)
    port = settings.port if port is None else port
    holder = {'port': port}
    server = ThreadingHTTPServer(('127.0.0.1', port), make_handler(app, holder))
    holder['port'] = server.server_address[1]
    server.daemon_threads = True
    return server, app


def serve(settings, open_browser=None):
    server, app = create_server(settings)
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
