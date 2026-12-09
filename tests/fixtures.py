"""Small databases in the source app's layout, made in a temp folder for the tests (never the real ones)."""
import json
import sqlite3
from pathlib import Path

from dictionary.cards.card_parts import CARD_MARK, FASTDIC_MARK
from dictionary.cards.text import audio_filename

ROWS = 4096
SCHEMA = '''
CREATE TABLE results (key TEXT PRIMARY KEY, source TEXT NOT NULL, word TEXT NOT NULL, content TEXT NOT NULL,
    sound TEXT NOT NULL, documents TEXT NOT NULL, saved_at TEXT NOT NULL DEFAULT '');
CREATE TABLE source_forms (source TEXT NOT NULL, form TEXT NOT NULL, key TEXT NOT NULL, headword TEXT NOT NULL,
    PRIMARY KEY (source, form, key));
CREATE TABLE entries (id TEXT PRIMARY KEY, source TEXT NOT NULL, variant TEXT NOT NULL, headword TEXT NOT NULL,
    headword_key TEXT NOT NULL, lexin_id TEXT NOT NULL, html BLOB NOT NULL, raw BLOB NOT NULL);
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


OXFORD_PAGE = '''<div class="entry"><div class="top-container"><div class="webtop">
<h1 class="headword">book</h1><span class="pos">noun</span>
<div class="phonetics"><div class="phons_br"><span class="phon">/bʊk/</span></div></div></div></div>
<ol class="senses_multiple"><li class="sense" cefr="a1"><span class="def">a set of printed pages fastened together</span>
<ul class="examples"><li><span class="x">a book about cats</span></li></ul></li></ol></div>'''


def make_database(path, rows, index=True, forms=()):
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
        ('oxford', 'book', '<div class="gt-container"><p>old design</p></div>', '', [{'html': OXFORD_PAGE}],
         '2026-01-01 09:00:00', [('main', 'book', 'a set of printed pages fastened together')]),
        ('lexin', 'bok', '<div>bok</div>', '', [], '2026-01-01 09:00:00', [('main', 'bok', 'book')]),
        ('fastdic', 'run', fastdic_card('run', 'دویدن'), '', [], '2026-01-01 09:00:00', [('main', 'run', 'دویدن')]),
    ], forms=[('fastdic', 'ran', 'run', 'run')])
    make_database(cache / 'Old.sqlite3', [
        ('fastdic', 'book', fastdic_card('book', 'کتاب قدیمی'), '', [], '2025-01-01 10:00:00', None),
        ('cambridge', 'bookshelf', '<div class="gt-container"><p>shelf</p></div>', '', [], '2025-01-01 10:00:00', None),
    ], index=False)
    (cache / 'English.before-search-index.sqlite3').write_bytes((cache / 'English.sqlite3').read_bytes())
    audio = Path(root) / 'Audio' / 'English'
    audio.mkdir(parents=True)
    (audio / audio_filename('book', 'fastdic_us', 'en')).write_bytes(b'ID3us')
    (audio / audio_filename('book', 'fastdic_uk', 'en')).write_bytes(b'ID3uk')
    (audio / audio_filename('notebook', 'google_tts', 'en')).write_bytes(b'ID3tts')
    return cache, Path(root) / 'Audio'
