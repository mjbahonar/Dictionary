"""Settings > Download, packages and icon: against a small server on this computer, in a temp folder."""
from contextlib import closing, redirect_stderr, redirect_stdout
from functools import partial
from http.client import HTTPConnection
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import io
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import threading
import unittest
from unittest import mock
import zipfile

import main
from dictionary import downloads, packages, shortcut, store, wordlist
from dictionary.server import DictionaryApp, create_server, static_version
from dictionary.settings import Settings, load, save
from tests.fixtures import make_database, standard_folder


class Files(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


class DownloadTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.site = self.root / 'site'
        self.site.mkdir()
        self.cache, _ = standard_folder(self.site)
        server = ThreadingHTTPServer(('127.0.0.1', 0), partial(Files, directory=str(self.site)))
        server.handle_error = lambda *args: None  # A stopped download closes the connection.
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.url = f'http://127.0.0.1:{server.server_address[1]}/'
        self.home = self.root / 'home'
        self.home.mkdir()
        self.app = DictionaryApp(load(self.home / 'settings.toml'), self.home / 'settings.toml')

    def get(self, kind, address):
        self.app.save_settings({**{k: str(v) for k, v in self.app.settings_state().items() if k in ('databases', 'audio')},
                                kind + '_url': address})
        self.app.download(kind)
        self.app.downloads.wait(20)
        return self.app.downloads.state()

    def left(self):
        return [p.name for p in self.home.rglob('*') if p.name.endswith(('.partial', '-shm', '-wal'))]

    def test_a_database_is_downloaded_and_found(self):
        address = self.url + self.cache.relative_to(self.site).as_posix() + '/English.sqlite3'
        job = self.get('databases', address)
        self.assertEqual((job['saved'], job['error'], self.left()), (['English.sqlite3'], '', []))
        self.assertTrue(self.app.dictionary('book')['sources'])
        self.assertEqual(load(self.home / 'settings.toml').databases_url, address)
        target = self.home / 'Cache' / 'English.sqlite3'
        target.write_bytes(b'mine')  # Never replaced.
        self.assertEqual(self.get('databases', address)['skipped'], ['English.sqlite3'])
        self.assertEqual(target.read_bytes(), b'mine')

    def test_a_page_or_a_missing_file_is_refused(self):
        (self.site / 'share.sqlite3').write_text('<html>Download</html>')
        self.assertIn('not a .sqlite3', self.get('databases', self.url + 'share.sqlite3')['error'])
        self.assertIn('404', self.get('databases', self.url + 'none.sqlite3')['error'])
        self.assertEqual(list((self.home / 'Cache').iterdir()), [])
        for address in ('file:///C:/Windows/win.ini', 'C:/x.sqlite3', 'ftp://a/b'):
            with self.assertRaises(ValueError):
                self.get('databases', address)

    def test_zips_stay_in_their_folder(self):
        with zipfile.ZipFile(self.site / 'all.zip', 'w') as pack:
            pack.write(self.cache / 'Old.sqlite3', '../../Old.sqlite3')
            pack.writestr('../evil.py', 'x')
            pack.writestr('Audio/English/book.mp3', b'ID3')
            pack.writestr('../../Audio/English/run.mp3', b'ID3')
            pack.writestr('fonts/aniron.TTF', b'\0\1\0\0')
            pack.writestr('fonts/other.ttf', b'\0\1\0\0')
        address = self.url + 'all.zip'
        self.assertEqual(self.get('databases', address)['saved'], ['Old.sqlite3'])
        self.assertEqual(self.get('audio', address)['saved'], ['English/book.mp3', 'English/run.mp3'])
        fonts = self.home / 'myfonts'
        fonts.mkdir()
        self.app.save_settings({'databases': str(self.app.settings.databases), 'audio': str(self.app.settings.audio), 'fonts': str(fonts)})
        self.assertEqual(self.get('fonts', address)['saved'], ['Aniron.ttf'])
        self.assertEqual(self.app.font('Aniron.ttf'), fonts / 'Aniron.ttf')
        self.assertTrue(self.app.font('Vazirmatn.ttf'))  # The program's own is still found.
        self.assertEqual(sorted(p.name for p in self.root.rglob('*') if p.is_file() and self.site not in p.parents),
                         ['Aniron.ttf', 'Old.sqlite3', 'book.mp3', 'run.mp3', 'settings.toml'])

    def test_stopped_and_cut_short_leave_nothing(self):
        big = self.site / 'big.sqlite3'
        with closing(sqlite3.connect(big)) as db:
            db.execute('CREATE TABLE t (a)')
            db.execute('INSERT INTO t VALUES (zeroblob(3000000))')
            db.commit()
        with mock.patch.object(downloads.shutil, 'disk_usage', return_value=mock.Mock(free=10)):
            self.assertIn('free space', self.get('databases', self.url + 'big.sqlite3')['error'])
        copy = downloads.Downloads._copy

        def stop_first(job, *args):
            job.stop()
            copy(job, *args)
        with mock.patch.object(downloads.Downloads, '_copy', stop_first):
            self.assertEqual(self.get('databases', self.url + 'big.sqlite3')['error'], 'Stopped')
        self.assertEqual(list((self.home / 'Cache').iterdir()), [])

    def test_settings_of_the_page(self):
        folders = {'databases': str(self.home / 'Cache'), 'audio': str(self.home / 'Audio')}
        state = self.app.save_settings({**folders, 'port': '8801', 'open_browser': False, 'audio_url': ' https://a.b/x.zip \n https://a.b/y.zip'})
        kept = load(self.home / 'settings.toml')
        self.assertEqual((kept.port, kept.open_browser, kept.audio_url), (8801, False, 'https://a.b/x.zip https://a.b/y.zip'))
        self.assertEqual((state['port'], self.app.settings.port), (8801, 8765))  # Used from the next start on.
        self.app.save_settings(folders)  # What is not sent stays.
        self.assertEqual(load(self.home / 'settings.toml'), kept)
        for wrong in ({'port': '99999'}, {'port': '-1'}, {'fonts': 'nowhere'}, {'packages': str(self.home / 'none')}):
            with self.assertRaises(ValueError):
                self.app.save_settings({**folders, **wrong})


class PackagesTest(unittest.TestCase):
    def test_what_is_installed(self):
        rows = {row['name']: row for row in packages.status()}
        self.assertEqual(sorted(rows), ['beautifulsoup4', 'openpyxl'])
        self.assertTrue(rows['beautifulsoup4']['ok'])
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'r.txt'
            path.write_text('# note\nno-such-package-here>=1  # x\nbeautifulsoup4>=999\n')
            self.assertEqual([(r['installed'] == '', r['ok']) for r in packages.status(path)], [(True, False), (False, False)])

    def test_the_first_start_installs_what_is_missing(self):
        quiet = lambda: (redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()))
        with mock.patch.object(packages, 'install', return_value='') as install:
            self.assertTrue(packages.ensure())
            install.assert_not_called()
            out, err = quiet()
            with out, err, mock.patch.object(packages, 'missing', return_value=['openpyxl']):
                install.return_value = 'no internet'
                self.assertTrue(packages.ensure('D:/wheels'))  # Only for Excel lists: starts without it.
                install.assert_called_once_with('D:/wheels', quiet=False)
                with mock.patch.object(packages, 'NEEDED', {'beautifulsoup4': 'no_such_module_here'}):
                    self.assertFalse(packages.ensure())
                    self.assertEqual(main.main(['--settings', 'none.toml', '--no-browser']), 1)

    def test_a_folder_of_packages_is_used_without_internet(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(packages.subprocess, 'run') as run:
            run.return_value = mock.Mock(returncode=1, stderr='Looking\nERROR: No matching distribution\n')
            self.assertEqual(packages.install(folder), 'ERROR: No matching distribution')
            self.assertEqual(run.call_args[0][0][-3:], ['--no-index', '--find-links', folder])
            self.assertIn('Not a folder', packages.install(folder + '/none'))


class SpellingsTest(unittest.TestCase):
    def test_kept_for_the_next_start_and_only_new_entries_are_read(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'L.sqlite3'
            with closing(sqlite3.connect(path)) as db:
                db.execute('CREATE TABLE entries (id TEXT PRIMARY KEY, headword_key TEXT, html TEXT)')
                db.execute('CREATE TABLE entry_forms (form TEXT, entry_id TEXT)')
                db.execute("INSERT INTO entries VALUES ('a', 'heime', 'hjemme')")
                db.execute("INSERT INTO entry_forms VALUES ('heime', 'a')")
                db.commit()
            read = []

            def unpack(blob):
                read.append(blob)
                return blob
            with mock.patch.object(store.lexin, 'unpack', unpack), mock.patch.object(store.lexin, 'spellings', str.split):
                first = store.Spellings()
                first.keep_in(Path(folder) / 'spellings.json')
                self.assertEqual(first.find(path, 'Hjemme'), ['a'])
                self.assertEqual(first.find(path, 'heime'), [])
                again = store.Spellings()
                again.keep_in(Path(folder) / 'spellings.json')
                self.assertEqual(again.find(path, 'hjemme', wait=False), ['a'])
                self.assertEqual(read, ['hjemme'])
                with closing(sqlite3.connect(path)) as db:
                    db.execute("INSERT INTO entries VALUES ('b', 'no', 'naa')")
                    db.execute("INSERT INTO entry_forms VALUES ('no', 'b')")
                    db.commit()
                known = again._read(str(path), ['changed'])
                self.assertEqual(known['words'], {'hjemme': ['a'], 'naa': ['b']})
                self.assertEqual(read, ['hjemme', 'naa'])

    def test_a_database_without_lexin_and_a_damaged_file(self):
        with tempfile.TemporaryDirectory() as folder:
            kept = Path(folder) / 'spellings.json'
            kept.write_text('{"databases": [1]}')
            path = Path(folder) / 'x.sqlite3'
            with closing(sqlite3.connect(path)) as db:
                db.execute('CREATE TABLE t (a)')
            spellings = store.Spellings()
            spellings.keep_in(kept)
            self.assertEqual(spellings.find(path, 'hus'), [])


class DictionariesTest(unittest.TestCase):
    def test_the_index_tells_the_same_as_every_page(self):
        with tempfile.TemporaryDirectory() as folder:
            index = [('main', 'book', '')]
            path = make_database(Path(folder) / 'A.sqlite3', [('oxford', 'book', '', '', [], '2026-01-01', index)],
                                 entries=[('e1', 'bokmal-persian', 'bok', '<b>bok</b>', (), ())])
            with closing(sqlite3.connect(path)) as db:  # Saved, but not in the index yet.
                db.execute("INSERT INTO results VALUES ('k', 'fastdic', 'run', '', '', '[]', '2026-01-01')")
                db.execute("INSERT INTO entries SELECT 'e2', source, 'bokmal', headword, headword_key, lexin_id, html, raw, saved_at FROM entries")
                db.executemany('INSERT INTO search_queue VALUES (?)', [('r:k',), ('e:e2',), ('r:gone',)])
                db.commit()
            quick = store.dictionaries(path)
            with mock.patch.object(store, '_indexed_dictionaries', return_value=None):
                self.assertEqual(set(store.dictionaries(path)), set(quick))
            self.assertEqual(quick, [('fastdic', ''), ('lexin', 'english'), ('lexin', 'persian'), ('oxford', '')])
            plain = make_database(Path(folder) / 'B.sqlite3', [('oxford', 'book', '', '', [], '2026-01-01', index)], index=False)
            self.assertEqual(store.dictionaries(plain), [('oxford', '')])


class ReviewTest(unittest.TestCase):
    """Paths found broken when the whole program was read again (after 1.6.1)."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()

    def test_settings_file_of_other_programs_and_an_emoji_folder(self):
        file = self.root / 'settings.toml'
        file.write_bytes('databases = "C:/X"'.encode('utf-8-sig'))
        self.assertEqual(load(file).databases, Path('C:/X') if sys.platform == 'win32' else load(file).databases)
        self.assertNotEqual(load(file).databases.name, 'Cache')
        file.write_bytes('databases = "C:/B\xf8ker"'.encode('cp1252'))
        with redirect_stderr(io.StringIO()):
            self.assertEqual(load(file).databases.name, 'Cache')  # Not readable: starts with the defaults.
        folder = self.root / 'کتاب 📚'
        save(file, Settings(databases=folder, audio=folder))
        self.assertEqual(load(file).databases, folder)

    def test_a_word_whose_way_back_fails_is_still_kept(self):
        words, records = self.root / 'w.csv', self.root / 'wordlist.json'
        words.write_text('hus\nbil\n', encoding='utf-8')
        wordlist.change(records, str(words), ['hus', 'bil'], {'deleted': True})
        real = wordlist._replace

        def closed(path, data):
            if path == words:
                raise wordlist.ListError('open in Excel')
            real(path, data)
        with mock.patch.object(wordlist, '_replace', closed), self.assertRaises(wordlist.ListError):
            wordlist.change(records, str(words), ['hus'], {'deleted': False})
        rows = {r['word']: bool(r['deleted']) for r in wordlist.list_table(records, str(words))['rows']}
        self.assertEqual(rows, {'hus': True, 'bil': True})
        wordlist.change(records, str(words), ['hus', 'bil'], {'deleted': False})
        self.assertEqual(wordlist.list_words(words), {'hus': 1, 'bil': 2})
        self.assertFalse(any(r['deleted'] for r in wordlist.list_table(records, str(words))['rows']))

    def test_history_closed_for_a_moment_is_not_taken_for_empty(self):
        file = self.root / 'history.json'
        for word in ('hus', 'bil'):
            wordlist.remember(file, word)
        real, asked = Path.read_text, []

        def read_text(path, *args, **kwargs):
            asked.append(path)
            if len(asked) == 1:
                raise PermissionError(13, 'in use')
            return real(path, *args, **kwargs)
        with mock.patch.object(Path, 'read_text', read_text):
            wordlist.remember(file, 'ny')
        self.assertEqual([w['word'] for w in wordlist.read_history(file)], ['ny', 'bil', 'hus'])

    def test_spaces_in_the_list_and_text_that_excel_would_count(self):
        words = self.root / 'w.txt'
        words.write_text('set  up\n', encoding='utf-8')
        self.assertEqual(wordlist.add_word(words, 'set up'), {'added': False, 'row': 1, 'file': 'w.txt'})
        import openpyxl
        row = {'word': 'a', 'row': 1, 'added': '', 'source': '', 'anki': False, 'looked': 0, 'note': '=see\x0b b', 'deleted': ''}
        data = wordlist.export({'file': 'w.xlsx', 'rows': [row]}, None, 'xlsx')[0]
        cell = openpyxl.load_workbook(io.BytesIO(data)).active['G2']
        self.assertEqual((cell.value, cell.data_type), ('=see b', 's'))

    def test_one_bad_file_does_not_stop_the_others(self):
        cache, audio = standard_folder(self.root)
        with closing(sqlite3.connect(cache / 'other.sqlite3')) as db:
            db.execute('CREATE TABLE t (a)')
        (cache / 'half.sqlite3').write_bytes(b'garbage' * 999)
        app = DictionaryApp(Settings(databases=cache, audio=audio))
        answer, hits = app.dictionary('book'), app.search('book')
        self.assertTrue(answer['sources'] and hits['sections'])
        self.assertEqual((sorted(answer['unreadable']), answer['busy']), (['half', 'other'], []))
        self.assertEqual((sorted(hits['unreadable']), hits['busy']), (['half', 'other'], []))

    def test_a_damaged_entry_and_a_locked_one(self):
        path = make_database(self.root / 'A.sqlite3', [], entries=[
            ('e1', 'bokmal', 'bok', '<b>bok</b>', ('bok',), ()), ('e2', 'bokmal', 'hus', '<b>hus</b>', ('hus',), ())])
        with closing(sqlite3.connect(path)) as db:
            db.execute("UPDATE entries SET html = x'00' WHERE id = 'e2'")
            db.commit()
        self.assertEqual([len(store.saved_cards(path, word)) for word in ('hus', 'bok', 'ukjent')], [0, 1, 0])
        with mock.patch.object(store, 'lexin_entries', side_effect=sqlite3.OperationalError('database is locked')):
            answer = DictionaryApp(Settings(databases=self.root, audio=self.root)).dictionary('bok')
        self.assertEqual(answer['busy'], ['A'])

    def test_addresses(self):
        self.assertEqual(downloads.plain_address('https://x.no/کتاب 1.zip?a=ø%20b#c'),
                         'https://x.no/%DA%A9%D8%AA%D8%A7%D8%A8%201.zip?a=%C3%B8%20b')
        with mock.patch.object(Path, 'resolve', lambda path: path), mock.patch.object(Path, 'as_uri', return_value='file://server/share/A.sqlite3'):
            self.assertEqual(store.database_uri('x'), 'file:////server/share/A.sqlite3')


class PortTest(unittest.TestCase):
    def test_a_second_copy_does_not_share_the_port(self):
        with tempfile.TemporaryDirectory() as folder:
            settings = Settings(databases=Path(folder), audio=Path(folder))
            first, _ = create_server(settings, 0)
            self.addCleanup(first.server_close)
            with self.assertRaises(OSError):
                create_server(settings, first.server_address[1])


class LongListTest(unittest.TestCase):
    def test_a_long_request_and_a_kept_script(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        (root / 'words.txt').write_text('hus\nset  up\n', encoding='utf-8')
        self.assertEqual(wordlist.list_words(root / 'words.txt'), {'hus': 1, 'set up': 2})
        cache, audio = standard_folder(root)
        server, app = create_server(Settings(databases=cache, audio=audio, word_list=str(root / 'words.txt')), 0, root / 'settings.toml')
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)

        def ask(method, path, body=None, token=app.token):
            link = HTTPConnection('127.0.0.1', server.server_address[1], timeout=20)
            link.request(method, path, body, {'X-Token': token})
            answer = link.getresponse()
            found = answer.status, answer.read(), answer.headers.get('Cache-Control')
            link.close()
            return found
        words = json.dumps({'format': 'txt', 'words': ['hus'] + [f'ord{n}' for n in range(20000)]})
        self.assertGreater(len(words), 100_000)
        self.assertEqual(ask('POST', '/api/list/export', words)[:2], (200, b'hus\r\n'))
        self.assertEqual(ask('GET', '/api/history', token='\xe5')[0], 403)  # Not ASCII: refused, not a crash.
        self.assertIn('31536000', ask('GET', f'/static/app.js?v={static_version()}')[2])
        self.assertEqual(ask('GET', '/static/app.js?v=old')[2], 'no-store')


@unittest.skipUnless(sys.platform == 'win32', 'Windows shortcuts')
class ShortcutTest(unittest.TestCase):
    def test_made_and_taken_away(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(shortcut, 'folder', return_value=Path(folder)):
            self.assertEqual(shortcut.change('start', True), {'start': True, 'desktop': True})
            self.assertEqual(shortcut.change('start', False), {'start': False, 'desktop': False})
            with self.assertRaises(ValueError):
                shortcut.change('elsewhere', True)


if __name__ == '__main__':
    unittest.main()
