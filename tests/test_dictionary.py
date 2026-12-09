"""Tests on small databases made in a temp folder. Run: python -m unittest"""
import hashlib
import http.client
import json
from pathlib import Path
import sqlite3
import tempfile
import threading
import unittest

from dictionary import store
from dictionary.cards.restyle import restyle_card
from dictionary.cards.text import audio_filename
from dictionary.server import DictionaryApp, create_server
from dictionary.settings import Settings, load
from tests.fixtures import OXFORD_PAGE, standard_folder


def digest(folder):
    """Name, size and SHA-256 of every file in a folder: to show nothing was written."""
    return {p.name: (p.stat().st_size, hashlib.sha256(p.read_bytes()).hexdigest())
            for p in sorted(Path(folder).iterdir()) if p.is_file()}


class Base(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.cache, self.audio = standard_folder(self.temp.name)
        self.english = self.cache / 'English.sqlite3'
        self.old = self.cache / 'Old.sqlite3'
        self.app = DictionaryApp(Settings(databases=self.cache, audio=self.audio))

    def tearDown(self):
        self.temp.cleanup()


class ReadOnlyTest(Base):
    def test_connection_cannot_write(self):
        with store.read_only(self.english) as db:
            with self.assertRaises(sqlite3.OperationalError):
                db.execute("INSERT INTO results VALUES ('k', 'fastdic', 'x', 'x', '', '[]', '')")
            with self.assertRaises(sqlite3.OperationalError):
                db.execute('CREATE TABLE extra (a)')

    def test_nothing_is_written(self):
        before = digest(self.cache)
        self.app.search('book')
        self.app.search('کتاب')
        self.app.dictionary('book')
        self.app.dictionary('ran')
        self.app.choices()
        self.app.card('English', 'r:' + json.dumps([1, 'oxford', 'book', {}]))
        store.status(self.app.databases())
        self.assertEqual(digest(self.cache), before)  # No journal, index or backup made; no byte changed.

    def test_connection_is_closed_after_each_call(self):
        self.app.search('book')
        self.app.dictionary('book')
        writer = sqlite3.connect(self.english, timeout=0)  # timeout 0: fails at once if a reader still holds a lock.
        try:
            writer.execute('BEGIN EXCLUSIVE')
            writer.execute('ROLLBACK')
        finally:
            writer.close()

    def test_reads_while_another_program_writes(self):
        writer = sqlite3.connect(self.english, timeout=0, isolation_level=None)
        try:
            writer.execute('BEGIN IMMEDIATE')  # The source app in the middle of saving a word.
            writer.execute("INSERT INTO results VALUES ('new', 'fastdic', 'new', 'x', '', '[]', '')")
            self.assertTrue(store.search([self.english], 'book')['sections'])
            writer.execute('COMMIT')  # Not blocked by the reader.
        finally:
            writer.close()

    def test_databases_skip_backups(self):
        self.assertEqual([p.name for p in store.databases(self.cache)], ['English.sqlite3', 'Old.sqlite3'])
        self.assertEqual(store.databases(Path(self.temp.name) / 'missing'), [])


class SearchTest(Base):
    def rows(self, result, section):
        return next((s['rows'] for s in result['sections'] if s['id'] == section), [])

    def test_headword_and_prefix(self):
        result = store.search([self.english], 'book')
        heads = [store._plain(r['head']) for r in self.rows(result, 'head')]
        self.assertEqual(heads[:2], ['book', 'book'])  # Fastdic and Oxford.
        self.assertNotIn('notebook', heads)  # A prefix match is the start of a word, not its end.
        self.assertEqual(result['headword_only'], [])
        self.assertEqual([store._plain(r['head']) for r in self.rows(store.search([self.english], 'note'), 'head')],
                         ['notebook'])

    def test_english_only(self):
        result = store.search([self.english], 'bok')  # Only Lexin has it.
        self.assertEqual(result['sections'], [])
        self.assertNotIn('lexin', {r['source'] for s in store.search([self.english], 'book')['sections'] for r in s['rows']})

    def test_persian_meaning_finds_english_word(self):
        result = store.search([self.english], 'كتاب')  # Arabic kaf: the same as Persian ک.
        main = self.rows(result, 'main')
        self.assertEqual([store._plain(r['head']) for r in main], ['book'])
        self.assertIn(store.MARK_START, main[0]['meaning'])
        examples = self.rows(result, 'example')
        self.assertEqual(store._plain(examples[0]['text']), 'a good book')

    def test_dictionary_filter(self):
        result = store.search([self.english], 'book', sources=['oxford'])
        self.assertEqual({r['source'] for s in result['sections'] for r in s['rows']}, {'oxford'})
        with self.assertRaises(ValueError):
            self.app.search('book', dictionary='lexin')

    def test_without_index_searches_headwords(self):
        result = store.search([self.english, self.old], 'book')
        self.assertEqual(result['headword_only'], ['Old'])
        old = [r for r in self.rows(result, 'head') if r['db'] == 'Old']
        self.assertEqual(sorted(store._plain(r['head']) for r in old), ['book', 'bookshelf'])
        self.assertEqual(store.search([self.old], 'کتاب')['sections'], [])  # Meanings need the index.

    def test_database_choice(self):
        result = self.app.search('bookshelf', names=['Old'])
        self.assertEqual({r['db'] for s in result['sections'] for r in s['rows']}, {'Old'})


class CardTest(Base):
    def test_newest_card_per_dictionary(self):
        result = self.app.dictionary('book')
        names = [(s['name'], s['db']) for s in result['sources']]
        self.assertEqual(names, [('fastdic', 'English'), ('oxford', 'English')])  # Not Old's older Fastdic card.
        self.assertIn('کتاب، دفتر', result['sources'][0]['html'])
        self.assertTrue(result['css'])

    def test_older_copy_is_used_when_only_it_is_chosen(self):
        result = self.app.dictionary('book', names=['Old'])
        self.assertEqual([(s['name'], s['db']) for s in result['sources']], [('fastdic', 'Old')])
        self.assertIn('کتاب قدیمی', result['sources'][0]['html'])

    def test_oxford_card_is_rebuilt_in_todays_design(self):
        result = self.app.dictionary('book', dictionary='oxford')
        html = result['sources'][0]['html']
        self.assertIn('dict-ox2', html)
        self.assertIn('a set of printed pages fastened together', html)
        self.assertNotIn('old design', html)

    def test_restyle_keeps_a_card_it_cannot_rebuild(self):
        self.assertEqual(restyle_card('oxford', 'k', '<p>x</p>', []), None)
        self.assertEqual(store.restyled('oxford', 'k', '<p>x</p>', '[]'), '<p>x</p>')
        self.assertIn('dict-ox2', store.restyled('oxford', 'k', '<p>x</p>', json.dumps([{'html': OXFORD_PAGE}])))

    def test_form_answers_with_the_base_word(self):
        result = self.app.dictionary('ran')
        self.assertEqual([s['name'] for s in result['sources']], ['fastdic'])
        self.assertIn('دویدن', result['sources'][0]['html'])

    def test_unknown_word_is_not_looked_up(self):
        result = self.app.dictionary('zzzz')
        self.assertEqual(result['sources'], [])
        self.assertEqual(result['audio'], '')

    def test_search_hit_card(self):
        hit = store.search([self.english], 'notebook')['sections'][0]['rows'][0]
        card = self.app.card(hit['db'], hit['ref'])
        self.assertEqual(card['word'], 'notebook')
        self.assertEqual(card['audio'], audio_filename('notebook', 'google_tts', 'en'))
        self.assertIsNone(self.app.card('English', 'e:1'))  # Lexin entries are not shown.

    def test_choices(self):
        self.assertEqual([c['id'] for c in self.app.choices()], ['fastdic', 'cambridge', 'oxford'])
        self.assertEqual([c['id'] for c in self.app.choices(['Old'])], ['fastdic', 'cambridge'])


class SoundTest(Base):
    def test_headword_sound_from_the_database_audio_folder(self):
        result = self.app.dictionary('book')
        self.assertEqual((result['audio'], result['audio_db']), (audio_filename('book', 'fastdic_us', 'en'), 'English'))

    def test_accent(self):
        folder = self.audio / 'English'
        self.assertEqual(store.find_sound(folder, 'book', 'uk'), audio_filename('book', 'fastdic_uk', 'en'))
        self.assertEqual(store.find_sound(folder, 'Book', 'us'), audio_filename('book', 'fastdic_us', 'en'))
        self.assertEqual(store.find_sound(folder, 'never'), '')
        self.assertEqual(store.find_sound(self.audio / 'Old', 'book'), '')  # Each database has its own folder.

    def test_media_only_from_audio_folders(self):
        name = audio_filename('book', 'fastdic_us', 'en')
        self.assertEqual(self.app.media(name, 'English'), (b'ID3us', 'audio/mpeg'))
        self.assertIsNone(self.app.media('../English/' + name, 'English'))
        self.assertIsNone(self.app.media('settings.toml', 'English'))
        with self.assertRaises(ValueError):
            self.app.media(name, '../Cache/English')


class ServerTest(Base):
    def setUp(self):
        super().setUp()
        self.server, self.app = create_server(Settings(databases=self.cache, audio=self.audio), port=0)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        super().tearDown()

    def request(self, method, path, body=None, token=True):
        connection = http.client.HTTPConnection('127.0.0.1', self.port, timeout=10)
        headers = {'Content-Type': 'application/json'}
        if token:
            headers['X-Token'] = self.app.token
        connection.request(method, path, body=json.dumps(body) if body is not None else None, headers=headers)
        response = connection.getresponse()
        data = response.read()
        connection.close()
        return response.status, data

    def test_pages_and_api(self):
        self.assertEqual(self.request('GET', '/', token=False)[0], 200)
        self.assertEqual(self.request('GET', '/api/search?q=book', token=False)[0], 403)
        status, data = self.request('GET', '/api/search?q=book')
        self.assertEqual(status, 200)
        self.assertTrue(json.loads(data)['sections'])
        status, data = self.request('POST', '/api/dictionary', {'word': 'book'})
        self.assertEqual([s['name'] for s in json.loads(data)['sources']], ['fastdic', 'oxford'])
        status, data = self.request('GET', '/media/' + audio_filename('book', 'fastdic_us', 'en') + '?db=English', token=False)
        self.assertEqual((status, data), (200, b'ID3us'))
        self.assertEqual(self.request('POST', '/api/lookup', {'word': 'x'})[0], 404)


class SettingsTest(unittest.TestCase):
    def test_defaults_and_relative_paths(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'settings.toml'
            self.assertEqual(load(path).databases, Path('C:/Anki-Card-Generator/Cache'))
            path.write_text('databases = "Cache"\naudio = "Audio"\nenglish_accent = "UK"\n', encoding='utf-8')
            settings = load(path)
            self.assertEqual(settings.databases, (Path(folder) / 'Cache').resolve())
            self.assertEqual(settings.english_accent, 'uk')


if __name__ == '__main__':
    unittest.main()
