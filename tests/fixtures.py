"""Small databases in the source app's layout, made in a temp folder for the tests (never the real ones)."""
import json
import sqlite3
import zlib
from contextlib import closing
from pathlib import Path

from dictionary.cards.card_parts import CARD_MARK, FASTDIC_MARK
from dictionary.cards.text import audio_filename

ROWS = 4096
ONLY_IN_FOLDER = 'oxford_only_in_the_old_folder.mp3'  # In the old media/ folder only: never played.
TABLE_SOUND = 'lexin_table_no_boka_0123456789.mp3'  # Kept only inside the database (assets).
SCHEMA = '''
CREATE TABLE results (key TEXT PRIMARY KEY, source TEXT NOT NULL, word TEXT NOT NULL, content TEXT NOT NULL,
    sound TEXT NOT NULL, documents TEXT NOT NULL, saved_at TEXT NOT NULL DEFAULT '');
CREATE TABLE source_forms (source TEXT NOT NULL, form TEXT NOT NULL, key TEXT NOT NULL, headword TEXT NOT NULL,
    PRIMARY KEY (source, form, key));
CREATE TABLE entries (id TEXT PRIMARY KEY, source TEXT NOT NULL, variant TEXT NOT NULL, headword TEXT NOT NULL,
    headword_key TEXT NOT NULL, lexin_id TEXT NOT NULL, html BLOB NOT NULL, raw BLOB NOT NULL,
    saved_at TEXT NOT NULL DEFAULT '');
CREATE TABLE result_entries (key TEXT NOT NULL, entry_id TEXT NOT NULL, PRIMARY KEY (key, entry_id));
CREATE TABLE entry_forms (form TEXT NOT NULL, entry_id TEXT NOT NULL, PRIMARY KEY (form, entry_id));
CREATE TABLE assets (digest TEXT PRIMARY KEY, data BLOB NOT NULL);
CREATE TABLE entry_media (entry_id TEXT NOT NULL, filename TEXT NOT NULL, kind TEXT NOT NULL, digest TEXT NOT NULL,
    PRIMARY KEY (entry_id, filename, kind));
CREATE TABLE result_media (key TEXT NOT NULL, filename TEXT NOT NULL, kind TEXT NOT NULL, digest TEXT NOT NULL,
    PRIMARY KEY (key, filename, kind));
'''
INDEX = '''
CREATE VIRTUAL TABLE search_docs USING fts5(text, meaning, head UNINDEXED, kind UNINDEXED,
    tokenize = 'unicode61 remove_diacritics 0');
CREATE TABLE search_refs (id INTEGER PRIMARY KEY, ref TEXT NOT NULL UNIQUE, source TEXT NOT NULL, language TEXT NOT NULL);
CREATE TABLE search_queue (ref TEXT PRIMARY KEY);
CREATE TABLE search_info (name TEXT PRIMARY KEY, value TEXT NOT NULL);
INSERT INTO search_info VALUES ('version', '2');
'''


def key(source, word):
    return json.dumps([1, source, word, {}])


def fastdic_card(word, meaning, example='', example_fa=''):
    """A Fastdic card already in today's design (dict-fd4), so it is shown as saved."""
    ex = (f'<div class="dict-ex"><div class="dict-ex-en">{example}</div><div class="dict-ex-fa dict-fa">{example_fa}</div></div>'
          if example else '')
    return (f'<div class="gt-container source-container" dir="rtl"><div class="gt-title">Fastdic</div>'
            f'<hr class="gt-separator"><div class="source-content"><div class="{CARD_MARK} {FASTDIC_MARK} dict-fastdic">'
            f'<div class="dict-head"><div class="dict-hw" dir="ltr">{word}</div></div>'
            f'<div class="dict-group pos-noun"><div class="dict-pos"><span class="dict-pos-en">noun</span></div>'
            f'<div class="dict-sense"><div class="dict-def dict-fa">{meaning}</div>{ex}</div></div></div></div></div>')


OXFORD_UK_MP3 = 'https://www.oxfordlearnersdictionaries.com/media/english/uk_pron/b/boo/book_/book__gb_1.mp3'
OXFORD_ARCHIVED = 'e2af' + '0' * 60 + '.mp3'  # The archive's name for it (result_media in the database).
OXFORD_PAGE = '''<div class="entry"><div class="top-container"><div class="webtop">
<h1 class="headword">book</h1><span class="pos">noun</span>
<div class="phonetics"><div class="phons_br" wd="book"><div class="sound audio_play_button pron-uk" data-src-mp3="https://www.oxfordlearnersdictionaries.com/media/english/uk_pron/b/boo/book_/book__gb_1.mp3"></div><span class="phon">/bʊk/</span></div></div></div></div>
<ol class="senses_multiple"><li class="sense" cefr="a1"><span class="def">a set of printed pages fastened together</span>
<ul class="examples"><li><span class="x">a book about cats</span></li></ul></li></ol></div>'''


def lexin_entry(headword, translation, table_sound=''):
    """A saved Lexin entry's HTML (simplified): headword, translation and an inflection table."""
    language = {'english': 'en', 'persian': 'fa'}[translation]
    sound = f'<button class="lexin-form-play">▶</button><audio src="{table_sound}"></audio>' if table_sound else ''
    return (f'<div class="gt-container lexin-container"><dl><dt><span class="reg-text">oppslagsord</span></dt>'
            f'<dd lang="nb"><span class="grunnform">{headword}</span></dd><dd lang="{language}"><b>'
            f'{"book" if language == "en" else "کتاب"}</b></dd></dl><table><tr><td><div><span>boka</span>{sound}</div></td></tr></table></div>')


def make_database(path, rows, index=True, forms=(), entries=()):
    """A database at path with rows [(source, word, content, sound, documents, saved_at, index_rows)].
    index_rows: [(kind, text, meaning)] put into the search index (when index is True)."""
    path = Path(path)
    db = sqlite3.connect(path)
    try:
        db.executescript(SCHEMA + (INDEX if index else ''))
        for number, (source, word, content, sound, documents, saved_at, index_rows) in enumerate(rows, 1):
            k = key(source, word)
            db.execute('INSERT INTO results VALUES (?, ?, ?, ?, ?, ?, ?)',
                       (k, source, word, content, sound, json.dumps(documents), saved_at))
            if index and index_rows:
                db.execute('INSERT INTO search_refs VALUES (?, ?, ?, ?)', (number, 'r:' + k, source,
                                                                          'fa' if source == 'fastdic' else ''))
                head = next((text for kind, text, _ in index_rows if kind == 'main'), '')
                db.executemany('INSERT INTO search_docs (rowid, text, meaning, head, kind) VALUES (?, ?, ?, ?, ?)',
                               [(number * ROWS + i, text, meaning, head, kind) for i, (kind, text, meaning) in enumerate(index_rows)])
        for number, (ident, variant, headword, html, entry_forms, media) in enumerate(entries, len(rows) + 1):
            db.execute('INSERT INTO entries VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)',
                       (ident, 'lexin', variant, headword, headword.lower(), '1', zlib.compress(html.encode()),
                        zlib.compress(b''), '2026-01-01'))
            db.executemany('INSERT INTO entry_forms VALUES (?, ?)', [(f, ident) for f in entry_forms])
            for filename, data in media:
                db.execute('INSERT OR IGNORE INTO assets VALUES (?, ?)', ('d-' + filename, data))
                db.execute('INSERT INTO entry_media VALUES (?, ?, ?, ?)', (ident, filename, 'audio', 'd-' + filename))
            if index:
                language = 'fa' if variant.endswith('persian') else 'en'
                db.execute('INSERT INTO search_refs VALUES (?, ?, ?, ?)', (number, 'e:' + ident, 'lexin', language))
                db.execute('INSERT INTO search_docs (rowid, text, meaning, head, kind) VALUES (?, ?, ?, ?, ?)',
                           (number * ROWS, headword, 'book' if language == 'en' else 'کتاب', headword, 'main'))
        for source, form, word, headword in forms:
            db.execute('INSERT INTO source_forms VALUES (?, ?, ?, ?)', (source, form, key(source, word), headword))
        db.commit()
    finally:
        db.close()
    return path


def standard_folder(root):
    """Cache/ with two databases (English.sqlite3 with an index, Old.sqlite3 without) and a backup to skip;
    Audio/English with recordings of "book"."""
    cache = Path(root) / 'Cache'
    cache.mkdir()
    make_database(cache / 'English.sqlite3', [
        ('fastdic', 'book', fastdic_card('book', 'کتاب، دفتر', 'a good book', 'یک کتاب خوب'), '[sound:x.mp3]', [],
         '2026-01-02 10:00:00', [('main', 'book', 'کتاب، دفتر'), ('example', 'a good book', 'یک کتاب خوب')]),
        ('fastdic', 'notebook', fastdic_card('notebook', 'دفترچه'), '', [], '2026-01-01 10:00:00',
         [('main', 'notebook', 'دفترچه')]),
        ('oxford', 'book', '<div class="gt-container"><p>old design</p></div>', '', [{'url': 'https://www.oxfordlearnersdictionaries.com/definition/english/book', 'html': OXFORD_PAGE,
                                                                     'assets': {OXFORD_UK_MP3: OXFORD_ARCHIVED}}],
         '2026-01-01 09:00:00', [('main', 'book', 'a set of printed pages fastened together')]),
        ('lexin', 'bok', '<!--entry:' + 'a' * 64 + '-->', '[sound:lexin_no_bok.mp3]', [], '2026-01-01 09:00:00', None),  # Not indexed (as in the source app).
        ('fastdic', 'run', fastdic_card('run', 'دویدن'), '', [], '2026-01-01 09:00:00', [('main', 'run', 'دویدن')]),
    ], forms=[('fastdic', 'ran', 'run', 'run')], entries=[
        ('a' * 64, 'bokmal', 'bok', lexin_entry('bok', 'english', TABLE_SOUND), ['bok', 'boka'], [(TABLE_SOUND, b'ID3table')]),
        ('b' * 64, 'bokmal-persian', 'bok', lexin_entry('bok', 'persian'), ['bok', 'boka'], []),
    ])
    make_database(cache / 'Old.sqlite3', [
        ('fastdic', 'book', fastdic_card('book', 'کتاب قدیمی'), '', [], '2025-01-01 10:00:00', None),
        ('cambridge', 'bookshelf', '<div class="gt-container"><p>shelf</p></div>', '', [], '2025-01-01 10:00:00', None),
    ], index=False)
    with closing(sqlite3.connect(cache / 'English.sqlite3')) as db, db:  # Archived with the saved Oxford page.
        db.execute('INSERT INTO assets VALUES (?, ?)', ('d-oxford-uk', b'ID3oxford-uk' + bytes(200)))
        db.execute('INSERT INTO result_media VALUES (?, ?, ?, ?)', (key('oxford', 'book'), OXFORD_ARCHIVED, 'archive', 'd-oxford-uk'))
    # The old media/ folder next to the databases: never read (a file only there gets no button).
    (cache / 'media').mkdir()
    (cache / 'media' / OXFORD_ARCHIVED).write_bytes(b'ID3old-folder')
    (cache / 'media' / ONLY_IN_FOLDER).write_bytes(b'ID3old-folder')
    (cache / 'English.before-search-index.sqlite3').write_bytes((cache / 'English.sqlite3').read_bytes())
    audio = Path(root) / 'Audio' / 'English'
    audio.mkdir(parents=True)
    (audio / audio_filename('book', 'fastdic_us', 'en')).write_bytes(b'ID3us')
    (audio / audio_filename('book', 'fastdic_uk', 'en')).write_bytes(b'ID3uk')
    (audio / audio_filename('notebook', 'google_tts', 'en')).write_bytes(b'ID3tts')
    return cache, Path(root) / 'Audio'
