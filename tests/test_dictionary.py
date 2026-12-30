"""Tests on small databases made in a temp folder. Run: python -m unittest"""
import contextlib
import io
import hashlib
import http.client
import json
import re
from contextlib import closing
from pathlib import Path
import shutil
import sqlite3
import tempfile
import threading
import unittest
from unittest import mock
import urllib.request

from dictionary import clipboard, store, wordlist
from dictionary.cards.restyle import restyle_card
from dictionary.cards.text import audio_filename
from dictionary.server import DictionaryApp, create_server
from dictionary.settings import Settings, load, save
from tests.fixtures import ONLY_IN_FOLDER, OXFORD_ARCHIVED, OXFORD_PAGE, TABLE_SOUND, standard_folder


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
        self.app.dictionary('boka')
        self.app.card('English', 'e:' + 'a' * 64)
        self.app.media(TABLE_SOUND, 'English')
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

    def test_busy_database_is_skipped_not_an_error(self):
        writer = sqlite3.connect(self.old, timeout=0, isolation_level=None)  # A temp copy, never a real database.
        saved, store.TIMEOUT = store.TIMEOUT, 0.1
        try:
            writer.execute('BEGIN EXCLUSIVE')  # Anki Card Generator writing for a long time: no one can read.
            result = self.app.search('book')
            self.assertEqual(result['busy'], ['Old'])
            self.assertTrue(result['sections'])  # English still answers.
            answer = self.app.dictionary('book')
            self.assertEqual(answer['busy'], ['Old'])
            self.assertTrue(answer['sources'])
            self.assertEqual({c['id'] for c in self.app.choices()} >= {'fastdic', 'oxford'}, True)
            writer.execute('COMMIT')
            self.assertIn('cambridge', {c['id'] for c in self.app.choices()})  # Read again once it is free.
        finally:
            store.TIMEOUT = saved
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

    def test_lexin_in_each_language(self):
        rows = self.rows(store.search([self.english], 'bok'), 'head')
        self.assertEqual(sorted((r['source'], r['language']) for r in rows), [('lexin', 'en'), ('lexin', 'fa')])
        result = self.app.search('bok', dictionary='lexin:persian')
        self.assertEqual([(r['source'], r['language']) for s in result['sections'] for r in s['rows']], [('lexin', 'fa')])
        self.assertEqual(len(self.rows(self.app.search('bok', dictionary='lexin:all'), 'head')), 2)

    def test_persian_meaning_finds_english_word(self):
        result = store.search([self.english], 'كتاب')  # Arabic kaf: the same as Persian ک.
        main = self.rows(result, 'main')
        self.assertEqual(sorted(store._plain(r['head']) for r in main), ['bok', 'book'])
        self.assertIn(store.MARK_START, main[0]['meaning'])
        examples = self.rows(result, 'example')
        self.assertEqual(store._plain(examples[0]['text']), 'a good book')

    def test_dictionary_filter(self):
        result = store.search([self.english], 'book', sources=[('oxford', None)])
        self.assertEqual({r['source'] for s in result['sections'] for r in s['rows']}, {'oxford'})
        with self.assertRaises(ValueError):
            self.app.search('book', dictionary='lexin:klingon')

    def test_without_index_searches_headwords(self):
        result = store.search([self.english, self.old], 'book')
        self.assertEqual(result['headword_only'], ['Old'])
        old = [r for r in self.rows(result, 'head') if r['db'] == 'Old']
        self.assertEqual(sorted(store._plain(r['head']) for r in old), ['book', 'bookshelf'])
        self.assertEqual(store.search([self.old], 'bok')['sections'], [])
        self.assertEqual(store.search([self.old], 'کتاب')['sections'], [])  # Meanings need the index.

    def test_older_search_index_is_not_read(self):
        copy = Path(self.temp.name) / 'Copy'
        copy.mkdir()
        shutil.copy(self.english, copy / 'English.sqlite3')
        with sqlite3.connect(copy / 'English.sqlite3') as db:  # The copy only, never a real database.
            db.execute("UPDATE search_info SET value = '1' WHERE name = 'version'")
        db.close()
        result = store.search([copy / 'English.sqlite3'], 'book')
        self.assertEqual(result['headword_only'], ['English'])

    def test_database_choice(self):
        result = self.app.search('bookshelf', names=['Old'])
        self.assertEqual({r['db'] for s in result['sections'] for r in s['rows']}, {'Old'})


class CompoundTest(Base):
    def setUp(self):
        super().setUp()
        from tests.fixtures import lexin_entry, make_database
        words = {'sykkel': ['sykkel', 'sykkelen'], 'veg': ['veg', 'vei', 'veien'], 'barn': ['barn', 'barna'],
                 'hage': ['hage', 'hagen'], 'buss': ['buss'], 'stopp': ['stopp'], 'arbeid': ['arbeid'], 'dag': ['dag'],
                 'sommer': ['sommer'], 'ferie': ['ferie'], 'arbeidsklær': ['arbeidsklær']}
        entries = [(f'{i:064x}', 'bokmal', head, lexin_entry(head, 'english'), forms, []) for i, (head, forms) in enumerate(words.items(), 1)]
        kinds = {'jul': (['jul', 'julen'], 'substantiv'), 'jule': (['jule'], 'verb'), 'grøt': (['grøt', 'grøten'], 'substantiv'),
                 'nisse': (['nisse', 'nissen'], 'substantiv'), 'isse': (['isse', 'issen'], 'substantiv')}
        entries += [(f'{i:064x}', 'bokmal', head, lexin_entry(head, 'english') + '<span class="reg-text">ordklasse</span></dt>'
                     f'<dd class="nor-text"><span>{kind}</span></dd>', forms, [])
                    for i, (head, (forms, kind)) in enumerate(kinds.items(), 100)]
        self.norsk = make_database(self.cache / 'Norsk.sqlite3', [], entries=entries)

    def split(self, word):
        return [(p['link'], p['form'], p['word']) for p in store.compound_parts([self.english, self.norsk], word)]

    def test_split(self):
        self.assertEqual(self.split('sykkelveien'), [('', 'sykkel', 'sykkel'), ('', 'veien', 'veg')])
        self.assertEqual(self.split('barnehagen'), [('', 'barn', 'barn'), ('e', 'hagen', 'hage')])
        self.assertEqual(self.split('arbeidsdag'), [('', 'arbeid', 'arbeid'), ('s', 'dag', 'dag')])
        self.assertEqual(self.split('busstopp'), [('', 'buss', 'buss'), ('', 'stopp', 'stopp')])
        self.assertEqual(self.split('sommerferiedag'), [('', 'sommer', 'sommer'), ('', 'ferie', 'ferie'), ('', 'dag', 'dag')])

    def test_nouns_in_front(self):
        # jule is a verb (to beat): the noun jul with a linking e; julen is not a dictionary form.
        self.assertEqual(self.split('julegrøten'), [('', 'jul', 'jul'), ('e', 'grøten', 'grøt')])
        self.assertEqual(self.split('julenissen'), [('', 'jul', 'jul'), ('e', 'nissen', 'nisse')])

    def test_unknown_first_part(self):
        self.assertEqual(self.split('oslohagen'), [('', 'oslo', ''), ('', 'hagen', 'hage')])
        self.assertEqual(self.split('vetrlidsarbeid'), [('', 'vetrlid', ''), ('s', 'arbeid', 'arbeid')])
        parts = store.compound_parts([self.norsk], 'oslohagen')
        self.assertTrue(parts[0]['unknown'])
        self.assertEqual(parts[1]['meanings'], {'en': 'book'})  # The fixture's entries all say "book".

    def test_no_split(self):
        for word in ('arbeidsklær', 'sykkel', 'qwertyzz', 'sykkel vei', 'veg', ''):
            self.assertEqual(self.split(word), [], word)
        self.assertEqual(store.compound_parts([self.english], 'sykkelveien'), [])  # No Lexin forms there.

    def test_answer(self):
        before = digest(self.cache)
        result = self.app.dictionary('sykkelveien')
        self.assertEqual(result['sources'], [])
        self.assertEqual([p['word'] for p in result['parts']], ['sykkel', 'veg'])
        self.assertEqual(self.app.dictionary('bok')['parts'], [])
        self.assertEqual(digest(self.cache), before)


class RecordingTest(Base):
    """Play buttons next to UK / US pronunciations, from the audio folder or the archive; nothing is written."""
    PHONS = ('<div class="dict-head"><span class="dict-hw">{word}</span><div class="dict-phons">'
             '<span class="dict-phon"><b>UK</b> /x/</span><span class="dict-phon"><b>US</b> /y/</span></div></div>')

    def test_oxford_from_archive(self):
        before = digest(self.cache), digest(self.cache / 'media'), digest(self.audio / 'English')
        oxford = next(s for s in self.app.dictionary('book')['sources'] if s['name'] == 'oxford')
        self.assertIn(f'<button aria-label="Pronunciation (UK): book" class="lexin-form-play" type="button">▶</button>'
                      f'<audio class="lexin-form-audio" preload="none" src="{OXFORD_ARCHIVED}">', oxford['html'])
        self.assertEqual(oxford['html'].count('lexin-form-play'), 1)  # The page has no US recording.
        self.assertTrue(self.app.media(OXFORD_ARCHIVED, 'English')[0].startswith(b'ID3oxford-uk'))  # The database's copy.
        self.assertIsNone(self.app.media('../' + OXFORD_ARCHIVED, 'English'))
        self.assertIsNone(self.app.media(ONLY_IN_FOLDER, 'English'))  # The old media/ folder is not read.
        hit = self.app.search('book')['sections'][0]['rows']
        ref = next(r['ref'] for r in hit if r['source'] == 'oxford')
        self.assertIn(OXFORD_ARCHIVED, self.app.card('English', ref)['html'])  # A search hit's card too.
        self.assertEqual((digest(self.cache), digest(self.cache / 'media'), digest(self.audio / 'English')), before)

    def test_word_play_button(self):
        # US is chosen: Fastdic's US recording in the audio folder before Oxford's UK one on the card.
        self.assertEqual(self.app.dictionary('book', names=['English'])['audio'], audio_filename('book', 'fastdic_us', 'en'))
        for name in ('fastdic_us', 'fastdic_uk'):
            (self.audio / 'English' / audio_filename('book', name, 'en')).unlink()
        # Only the card has one (Oxford, UK, archived): the word's play button uses it.
        result = self.app.dictionary('book', names=['English'])
        self.assertEqual((result['audio'], result['audio_db']), (OXFORD_ARCHIVED, 'English'))
        ref = next(r['ref'] for r in self.app.search('book')['sections'][0]['rows'] if r['source'] == 'oxford')
        self.assertEqual(self.app.card('English', ref)['audio'], OXFORD_ARCHIVED)

    def test_packed_in_the_database(self):
        """Only the database copied (after --pack-audio): its sound_files play, without the audio folder."""
        import shutil
        from dictionary.cards.recordings import add_play_buttons
        with_folder = self.app.dictionary('book')['audio']
        self.assertTrue(with_folder)
        self.assertEqual(store.find_sound(None, 'book', 'us', self.english), '')  # No sound_files table yet.
        with closing(sqlite3.connect(self.english)) as db, db:
            db.execute('CREATE TABLE sound_files (filename TEXT PRIMARY KEY, digest TEXT NOT NULL, '
                       "saved_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)")
            for file in (self.audio / 'English').iterdir():
                db.execute('INSERT OR IGNORE INTO assets VALUES (?, ?)', ('p-' + file.name, file.read_bytes()))
                db.execute('INSERT INTO sound_files (filename, digest) VALUES (?, ?)', (file.name, 'p-' + file.name))
        shutil.rmtree(self.audio / 'English')
        before = digest(self.cache)
        result = self.app.dictionary('book')
        self.assertEqual(result['audio'], with_folder)  # The same recording as from the folder.
        self.assertTrue(self.app.media(result['audio'], 'English')[0].startswith(b'ID3'))
        self.assertEqual(self.app.media(audio_filename('book', 'fastdic_uk', 'en'), 'English')[0], b'ID3uk')
        self.assertEqual(store.find_sound(self.audio / 'English', 'notebook', 'us', self.english),
                         audio_filename('notebook', 'google_tts', 'en'))
        html = add_play_buttons('fastdic', self.PHONS.format(word='book'), [], 'book', self.audio / 'English',
                                store.archived(self.english))
        self.assertEqual(re.findall(r'src="([^"]+)"', html),
                         [audio_filename('book', 'fastdic_uk', 'en'), audio_filename('book', 'fastdic_us', 'en')])
        self.assertIsNone(self.app.media('missing.mp3', 'English'))
        self.assertEqual(digest(self.cache), before)  # Read only.

    def test_audio_folder(self):
        from dictionary.cards.recordings import add_play_buttons
        html = add_play_buttons('fastdic', self.PHONS.format(word='Book'), [], 'book', self.audio / 'English', None)
        self.assertEqual(re.findall(r'src="([^"]+)"', html),
                         [audio_filename('book', 'fastdic_uk', 'en'), audio_filename('book', 'fastdic_us', 'en')])

    def test_none(self):
        from dictionary.cards.recordings import add_play_buttons
        card = self.PHONS.format(word='book')
        other = OXFORD_PAGE.replace('wd="book"', 'wd="books"')  # A recording of another word is not used.
        unsafe = [{'url': '', 'html': OXFORD_PAGE, 'assets': {'https://www.oxfordlearnersdictionaries.com/media/english/uk_pron/'
                                                               'b/boo/book_/book__gb_1.mp3': '../' + OXFORD_ARCHIVED}}]
        folder_only = [{'url': '', 'html': OXFORD_PAGE, 'assets': {'https://www.oxfordlearnersdictionaries.com/media/english/uk_pron/'
                                                                    'b/boo/book_/book__gb_1.mp3': ONLY_IN_FOLDER}}]
        archived = store.archived(self.cache / 'English.sqlite3')
        for source, documents in (('cambridge', []), ('oxford', [{'html': other}]), ('oxford', unsafe), ('lexin', []),
                                  ('oxford', folder_only)):
            self.assertEqual(add_play_buttons(source, card, documents, 'book', self.audio / 'Empty', archived), card)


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
        self.assertIsNone(self.app.card('English', 'e:1'))

    def test_lexin_cards_one_per_language(self):
        result = self.app.dictionary('bok')
        self.assertEqual([(s['name'], s['translation']) for s in result['sources']], [('lexin', 'english'), ('lexin', 'persian')])
        self.assertIn('<b>book</b>', result['sources'][0]['html'])
        persian = self.app.dictionary('bok', dictionary='lexin:persian')['sources']
        self.assertEqual([s['translation'] for s in persian], ['persian'])

    def test_lexin_entry_waiting_to_be_indexed_is_found(self):
        copy = Path(self.temp.name) / 'Queued'
        copy.mkdir()
        shutil.copy(self.english, copy / 'English.sqlite3')
        with sqlite3.connect(copy / 'English.sqlite3') as db:  # The copy only, never a real database.
            number = db.execute("SELECT id FROM search_refs WHERE ref = ?", ('e:' + 'a' * 64,)).fetchone()[0]
            db.execute('DELETE FROM search_docs WHERE rowid = ?', (number * store.ROWS,))
            db.execute('INSERT INTO search_queue VALUES (?)', ('e:' + 'a' * 64,))
        db.close()
        cards = store.saved_cards(copy / 'English.sqlite3', 'bok')
        self.assertEqual(sorted(c['translation'] for c in cards if c['source'] == 'lexin'), ['english', 'persian'])

    def test_lexin_form_shows_its_base_word(self):
        html = self.app.dictionary('boka', dictionary='lexin:english')['sources'][0]['html']
        self.assertIn('<div class="lexin-form-note">boka → <b>bok</b></div>', html)

    def test_lexin_second_spelling_of_an_entry(self):
        from tests.fixtures import lexin_entry, make_database
        # Lexin writes "heime" and "hjemme" in one entry, saved as "heime"; it has no inflected forms.
        both = lexin_entry('heime', 'english') + '<span class="grunnform">hjemme</span>'
        with tempfile.TemporaryDirectory() as folder:
            for index in (True, False):
                path = make_database(Path(folder) / f'{index}.sqlite3', [], index=index,
                                     entries=[('c' * 64, 'bokmal', 'heime', both, ['heime'], [])])
                for word in ('Hjemme', 'heime'):
                    cards = store.saved_cards(path, word, [('lexin', 'en')])
                    self.assertEqual(len(cards), 1, (index, word))
                    self.assertNotIn('lexin-form-note', cards[0]['html'])  # Its own entry, not a form of it.
                self.assertEqual(store.saved_cards(path, 'hjem'), [])

    def test_lexin_search_hit_card(self):
        card = self.app.card('English', 'e:' + 'b' * 64)
        self.assertEqual((card['source'], card['translation'], card['word']), ('lexin', 'persian', 'bok'))

    def test_choices_come_from_the_databases(self):
        self.assertEqual([c['id'] for c in self.app.choices()],
                         ['lexin:english', 'lexin:persian', 'fastdic', 'cambridge', 'oxford'])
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

    def test_lexin_table_recording_before_google(self):
        from unittest import mock
        folder = self.audio / 'English'
        google, table, own = (audio_filename('gleder', p, 'no') for p in ('google_tts', 'lexin_table', 'lexin'))
        (folder / google).write_bytes(b'ID3g')
        self.assertEqual(store.find_sound(folder, 'gleder'), google)
        with mock.patch.object(store, 'packed_sounds', return_value={table}):  # Only in the database: still first.
            self.assertEqual(store.find_sound(folder, 'gleder', database=self.english), table)
        (folder / table).write_bytes(b'ID3t')
        self.assertEqual(store.find_sound(folder, 'gleder'), table)
        (folder / own).write_bytes(b'ID3l')
        self.assertEqual(store.find_sound(folder, 'gleder'), own)

    def test_media_only_from_audio_folders(self):
        name = audio_filename('book', 'fastdic_us', 'en')
        self.assertEqual(self.app.media(name, 'English'), (b'ID3us', 'audio/mpeg'))
        self.assertIsNone(self.app.media('../English/' + name, 'English'))
        self.assertIsNone(self.app.media('settings.toml', 'English'))
        with self.assertRaises(ValueError):
            self.app.media(name, '../Cache/English')

    def test_sound_kept_only_in_the_database_is_played(self):
        self.assertTrue(self.app.has_sound(self.english, TABLE_SOUND))
        self.assertFalse(self.app.has_sound(self.english, 'missing.mp3'))
        self.assertFalse(self.app.has_sound(self.english, '../' + TABLE_SOUND))

    def test_table_sound_kept_in_the_database(self):
        self.assertEqual(self.app.media(TABLE_SOUND, 'English'), (b'ID3table', 'audio/mpeg'))
        self.assertFalse((self.audio / 'English' / TABLE_SOUND).exists())  # Served, not written out.


class PageTest(Base):
    def test_theme_and_language_stay_for_the_next_start(self):
        path = Path(self.temp.name) / 'settings.toml'
        settings = Settings(databases=self.cache, audio=self.audio)
        DictionaryApp(settings, path).save_page({'theme': 'calm', 'lang': 'fa'})
        DictionaryApp(settings, path).save_page({'theme': 'paper"><script>'})  # Not a name: nothing changes.
        self.assertEqual(DictionaryApp(settings, path).page(), {'theme': 'calm', 'lang': 'fa'})
        server, _ = create_server(settings, port=0, settings_path=path)  # Another port: the page has the theme.
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            html = urllib.request.urlopen(f'http://127.0.0.1:{server.server_address[1]}/').read().decode()
        finally:
            server.shutdown()
            server.server_close()
        self.assertIn('data-kept-theme="calm" data-kept-lang="fa"', html)
        path.with_name('page.json').write_text('[broken', encoding='utf-8')
        self.assertEqual(DictionaryApp(settings, path).page(), {'theme': '', 'lang': ''})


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

    def test_static_files_and_theme(self):
        status, page = self.request('GET', '/', token=False)
        self.assertNotIn(b'{version}', page)
        self.assertIn(b'/static/theme.js?v=', page)
        self.assertEqual(self.request('GET', '/static/theme.js', token=False)[0], 200)
        self.assertEqual(self.request('GET', '/static/../settings.toml', token=False)[0], 404)

    def test_bad_requests_get_an_answer(self):
        status, data = self.request('POST', '/api/dictionary', ['book'])
        self.assertEqual(status, 400)
        self.assertIn('error', json.loads(data))
        self.app.dictionary = lambda *args: 1 / 0  # Any unexpected error: still a JSON answer.
        status, data = self.request('POST', '/api/dictionary', {'word': 'book'})
        self.assertEqual((status, 'ZeroDivisionError' in json.loads(data)['error']), (500, True))

    def test_paste_reads_the_clipboard_for_the_page_only(self):
        with mock.patch.object(clipboard, 'read_text', return_value='  puss\r\nhus ' + 'x' * 500) as read:
            self.assertEqual(self.request('POST', '/api/clipboard', {}, token=False)[0], 403)
            read.assert_not_called()
            status, data = self.request('POST', '/api/clipboard', {})
        text = (data if isinstance(data, dict) else json.loads(data))['text']
        self.assertEqual((status, text[:9], len(text)), (200, 'puss\r\nhus', 200))
        with mock.patch.object(clipboard.sys, 'platform', 'linux'):  # There the browser is asked instead.
            self.assertIsNone(clipboard.read_text())


class SettingsTest(unittest.TestCase):
    def test_defaults_and_relative_paths(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'settings.toml'
            self.assertEqual(load(path).databases, (Path(folder) / 'Cache').resolve())
            path.write_text('databases = "Cache"\naudio = "Audio"\nenglish_accent = "UK"\n', encoding='utf-8')
            settings = load(path)
            self.assertEqual(settings.databases, (Path(folder) / 'Cache').resolve())
            self.assertEqual(settings.english_accent, 'uk')

    def test_broken_file_still_starts(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'settings.toml'
            path.write_text('databases = "unclosed\nport = "x"\n', encoding='utf-8')
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(load(path).port, 8765)
            path.write_text('port = "x"\nopen_browser = false\n', encoding='utf-8')
            self.assertEqual((load(path).port, load(path).open_browser), (0, False))

    def test_saved_from_the_page(self):
        with tempfile.TemporaryDirectory() as folder:
            cache, audio = standard_folder(folder)
            path = Path(folder) / 'settings.toml'
            app = DictionaryApp(Settings(databases=Path(folder), audio=Path(folder), port=8765), path)  # --port 8765
            self.assertEqual(app.databases(), [])
            state = app.save_settings({'databases': str(cache), 'audio': str(audio), 'english_accent': 'uk'})
            self.assertEqual(state['found'], ['English.sqlite3', 'Old.sqlite3'])
            self.assertEqual(load(path).databases, cache)
            self.assertEqual(load(path).english_accent, 'uk')
            self.assertEqual(load(path).port, 8765)  # A port given at start is not saved.
            with self.assertRaises(ValueError):
                app.save_settings({'databases': str(Path(folder) / 'missing'), 'audio': str(audio)})
            save(path, load(path))
            self.assertEqual(load(path).databases, app.settings.databases)
            self.assertEqual(sorted(p.name for p in Path(folder).iterdir() if p.is_file()), ['settings.toml'])


class WordListTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.folder = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def test_list_page(self):
        """The word list page: dates and sources kept apart, deleting takes the line out of the file and keeps
        the record, putting back adds it at the end, export in three kinds."""
        words = self.folder / 'daily.txt'
        words.write_bytes('andre\r\nhybelen\r\nstå\r\n'.encode('utf-8'))
        kept = self.folder / 'wordlist.json'
        wordlist.change(kept, str(words), [], {'default_source': 'Book A'})
        wordlist.add_word(str(words), 'bok')
        wordlist.note_added(kept, str(words), 'bok')
        wordlist.change(kept, str(words), ['hybelen', 'bok'], {'anki': True})
        wordlist.change(kept, str(words), ['STÅ'], {'deleted': True})
        self.assertEqual(words.read_bytes(), b'andre\r\nhybelen\r\nbok\r\n')
        rows = {r['word']: r for r in wordlist.list_table(kept, str(words), [{'word': 'bok', 'count': 2}])['rows']}
        self.assertEqual((rows['bok']['source'], rows['bok']['anki'], rows['bok']['looked'], rows['bok']['row']), ('Book A', True, 2, 3))
        self.assertTrue(rows['bok']['added'])
        self.assertTrue(rows['stå']['deleted'] and rows['stå']['row'] is None)
        self.assertFalse(rows['andre']['anki'] or rows['andre']['added'])
        wordlist.change(kept, str(words), ['stå'], {'deleted': False})
        self.assertTrue(words.read_bytes().endswith('bok\r\nstå\r\n'.encode('utf-8')))
        table = wordlist.list_table(kept, str(words))
        self.assertFalse(any(r['deleted'] for r in table['rows']))
        data, kind, name = wordlist.export(table, ['bok'], 'csv')
        self.assertEqual(name, 'daily.csv')
        self.assertIn('bok,3,', data.decode('utf-8-sig'))
        self.assertEqual(wordlist.export(table, None, 'txt')[0].decode().split(), ['andre', 'hybelen', 'bok', 'stå'])
        self.assertTrue(wordlist.export(table, None, 'xlsx')[0].startswith(b'PK'))

    def test_excel(self):
        import openpyxl
        path = self.folder / 'Words.xlsx'
        book = openpyxl.Workbook()
        book.active.append(['Word', 'Meaning'])
        book.active.append(['book', 'bok'])
        book.save(path)
        self.assertEqual(wordlist.add_word(str(path), 'julegrøten'), {'added': True, 'row': 3, 'file': 'Words.xlsx'})
        self.assertEqual(wordlist.add_word(str(path), 'Book')['added'], False)  # Already there (letter case aside).
        self.assertEqual(wordlist.add_word(str(path), '  always ')['row'], 4)
        rows = list(openpyxl.load_workbook(path).active.iter_rows(values_only=True))
        self.assertEqual(rows, [('Word', 'Meaning'), ('book', 'bok'), ('julegrøten', None), ('always', None)])
        new = self.folder / 'New.xlsx'  # Made on the first word.
        self.assertEqual(wordlist.add_word(str(new), 'bok')['row'], 1)
        self.assertEqual([p.name for p in sorted(self.folder.iterdir())], ['New.xlsx', 'Words.xlsx'])

    def test_text_and_csv(self):
        text = self.folder / 'words.txt'
        text.write_text('book\nalways', encoding='utf-8')  # No newline at the end.
        wordlist.add_word(str(text), 'kitab')
        self.assertEqual(text.read_text(encoding='utf-8'), 'book\nalways\nkitab\n')
        self.assertFalse(wordlist.add_word(str(text), 'ALWAYS')['added'])
        table = self.folder / 'words.csv'
        wordlist.add_word(str(table), 'a, b')
        wordlist.add_word(str(table), 'کتاب')
        self.assertFalse(wordlist.add_word(str(table), 'a, b')['added'])
        self.assertEqual(table.read_bytes(), '\ufeff"a, b"\r\nکتاب\r\n'.encode('utf-8'))
        # Checked before adding: the words already there, with their rows (read only).
        self.assertEqual(wordlist.add_word(str(text), 'Always')['row'], 2)
        self.assertEqual(wordlist.list_words(str(text)), {'book': 1, 'always': 2, 'kitab': 3})
        self.assertEqual(wordlist.list_words(str(table)), {'a, b': 1, 'کتاب': 2})
        self.assertEqual(wordlist.list_words(str(self.folder / 'none.txt')), {})

    def test_excel_words(self):
        book = self.folder / 'words.xlsx'
        wordlist.add_word(str(book), 'book')
        wordlist.add_word(str(book), 'Reserve')
        self.assertEqual(wordlist.list_words(str(book)), {'book': 1, 'reserve': 2})
        self.assertEqual(wordlist.add_word(str(book), 'RESERVE'), {'added': False, 'row': 2, 'file': 'words.xlsx'})

    def test_checks(self):
        with self.assertRaises(ValueError):
            wordlist.add_word('', 'book')  # No list chosen.
        with self.assertRaises(ValueError):
            wordlist.check_list(str(self.folder / 'words.doc'))
        with self.assertRaises(ValueError):
            wordlist.check_list(str(self.folder / 'missing' / 'words.txt'))
        with self.assertRaises(ValueError):
            wordlist.check_list('words.txt')
        self.assertEqual(wordlist.check_list(' '), '')
        self.assertEqual(wordlist.check_list(str(self.folder / 'w.xlsx')), str(self.folder / 'w.xlsx'))

    def test_settings_and_history(self):
        cache, audio = standard_folder(self.temp.name)
        path = self.folder / 'settings.toml'
        app = DictionaryApp(Settings(databases=cache, audio=audio), path)
        listed = self.folder / 'Words.txt'
        app.save_settings({'databases': str(cache), 'audio': str(audio), 'word_list': str(listed)})
        self.assertEqual(load(path).word_list, str(listed))
        self.assertEqual(app.add_to_list('book')['added'], True)
        self.assertEqual(listed.read_text(encoding='utf-8'), 'book\n')
        wordlist.remember(app.history_path, 'book')
        wordlist.remember(app.history_path, 'always')
        wordlist.remember(app.history_path, 'book')
        words = app.history()['words']
        self.assertEqual([(w['word'], w['count']) for w in words], [('book', 2), ('always', 1)])
        wordlist.forget(app.history_path, 'always')
        self.assertEqual([w['word'] for w in app.history()['words']], ['book'])
        # Kept after the app is closed: a new app reads the same history.
        self.assertEqual([w['word'] for w in DictionaryApp(load(path), path).history()['words']], ['book'])
        wordlist.forget(app.history_path)
        self.assertEqual(app.history()['words'], [])
        app.save_settings({'databases': str(cache), 'audio': str(audio), 'word_list': ''})
        self.assertEqual(load(path).word_list, '')
        with self.assertRaises(ValueError):
            app.add_to_list('book')


if __name__ == '__main__':
    unittest.main()
