"""Read-only access to the source app's dictionary databases (search, saved cards, recordings).

Search and card logic come from the source app's app/search_index.py and app/dictionary_cache.py. Every
database is opened with ``?mode=ro`` and ``PRAGMA query_only``, in autocommit mode (no transaction is
ever held open), and closed again before the function returns: the source app keeps writing to these
files (rollback journal), and a long read would make it wait. Nothing here writes, builds an index or
goes online. A database without a search index (search_docs ...) is searched by headword only.
"""
from contextlib import ExitStack, contextmanager
from functools import lru_cache
from concurrent.futures import ThreadPoolExecutor
import json
import re
import sqlite3
import threading
import unicodedata
from pathlib import Path

from dictionary.cards import lexin
from dictionary.settings import put_in_place
from dictionary.cards.recordings import add_play_buttons
from dictionary.cards.restyle import SOURCE_SPECS, restyle_card
from dictionary.cards.text import audio_filename, normalize_headword

ROWS = 4096  # Rows one indexed document may have: its rowids are doc id * ROWS ... (search_index.ROWS).
SECTIONS = ('head', 'main', 'meaning', 'phrase', 'example')  # Shown in this order.
MARK_START, MARK_END = '\x02', '\x03'  # Around a match in a returned text.
TIMEOUT = 2  # Seconds to wait for the source app to finish a write; then that database is skipped (busy).
PERSIAN_SOURCES = ('fastdic', 'faraazin', 'b_amooz')  # Their meanings are Persian (search_refs.language 'fa').


# ------------------------------------------------------------------------------------- connection
def database_uri(path):
    """The file: address SQLite opens. A network folder (\\\\server\\share, also behind a drive letter) needs its
    server in the path: as the address's host, where as_uri() puts it, SQLite does not take it."""
    uri = Path(path).resolve().as_uri()
    return uri if uri.startswith('file:///') else 'file:////' + uri[len('file://'):]


@contextmanager
def read_only(path):
    """A read-only connection to a database, closed on leaving. autocommit (isolation_level=None): each
    SELECT takes its shared lock only while it runs."""
    uri = database_uri(path) + '?mode=ro'
    db = sqlite3.connect(uri, uri=True, timeout=TIMEOUT, isolation_level=None, check_same_thread=False)
    try:
        db.execute('PRAGMA query_only = 1')  # Per connection; the file is not changed.
        yield db
    finally:
        db.close()


def is_busy(error):
    """Whether a database error means another program (Anki Card Generator) is writing to the file."""
    return isinstance(error, sqlite3.OperationalError) and ('locked' in str(error) or 'busy' in str(error))


def databases(folder):
    """The databases in folder: every *.sqlite3 except *.before-* backups, by name."""
    folder = Path(folder)
    if not folder.is_dir():
        return []
    return [p.resolve() for p in sorted(folder.glob('*.sqlite3'), key=lambda p: p.name.lower())
            if '.before-' not in p.name and p.is_file()]


def audio_dir(audio_root, database):
    """A database's recordings: <audio folder>/<database file name without extension>."""
    return Path(audio_root) / Path(database).stem


def each(ask, paths, unreadable):
    """[ask(path)] for each database, all at the same time; None for one that is busy, and for one that cannot be
    read (damaged, half copied, or not a dictionary at all), whose name is put in the list unreadable."""
    def answer(path):
        try:
            return ask(path)
        except sqlite3.DatabaseError as exc:
            if not is_busy(exc):
                unreadable.append(Path(path).stem)
            return None
    if len(paths) < 2:
        return [answer(path) for path in paths]
    with ThreadPoolExecutor(max_workers=min(8, len(paths))) as pool:
        return list(pool.map(answer, paths))


# ------------------------------------------------------------------------------------------- text
PERSIAN_LETTERS = str.maketrans({'ي': 'ی', 'ى': 'ی', 'ك': 'ک', 'ۀ': 'ه', '‌': ' ', '‍': '',
                                 '‎': '', '‏': '', 'ـ': '', '\xa0': ' '})
ARABIC_MARKS = re.compile('[ً-ٰٟ]')
WORD = re.compile(r'\w+', re.UNICODE)
ITEMS = re.compile(r'[،,;؛/()]')


def normalize(text):
    """The text as the source app indexes and searches it (search_index.normalize)."""
    text = unicodedata.normalize('NFC', str(text or '')).translate(PERSIAN_LETTERS)
    text = ARABIC_MARKS.sub('', text).replace('هء', 'ه')
    return re.sub(r'\s+', ' ', text).strip()


def words(text):
    return WORD.findall(normalize(text).lower())


def has_persian(text):
    return bool(re.search('[؀-ۿ]', str(text or '')))


def _plain(text):
    return text.replace(MARK_START, '').replace(MARK_END, '')


def _phrase(tokens, prefix=False):
    return '"' + ' '.join(tokens) + '"' + ('*' if prefix else '')


INDEX_VERSION = '2'  # search_index.VERSION: the rowid layout (doc id * ROWS + row) and search_refs columns.


def has_index(db):
    """Whether the database has a search index this app can read (an older one is treated as none)."""
    tables = {name for name, in db.execute("SELECT name FROM sqlite_master WHERE type = 'table' "
                                            "AND name IN ('search_docs', 'search_refs', 'search_info')")}
    if not {'search_docs', 'search_refs'} <= tables:
        return False
    if 'search_info' not in tables:
        return True
    row = db.execute("SELECT value FROM search_info WHERE name = 'version'").fetchone()
    return row is None or str(row[0]) == INDEX_VERSION


def _wants(wanted, source, translation=''):
    """wanted: None (every dictionary) or [(source, language code or None)]."""
    language = lexin.LEXIN_TRANSLATIONS.get(translation, translation)
    return wanted is None or (source, None) in wanted or (source, language) in wanted


# ----------------------------------------------------------------------------------------- search
def word_forms(db, token):
    """Other forms of a word saved in this database: Lexin's inflection index and the forms Fastdic and
    Oxford pages list (search_index.word_forms)."""
    forms = set()
    for first, second in (('SELECT entry_id FROM entry_forms WHERE form = ? LIMIT 5',
                           'SELECT form FROM entry_forms WHERE entry_id = ? LIMIT 40'),
                          ('SELECT key FROM source_forms WHERE form = ? LIMIT 10',
                           'SELECT form FROM source_forms WHERE key = ? LIMIT 40')):
        try:
            for ident in [i for i, in db.execute(first, (token,))][:5]:
                forms.update(f for f, in db.execute(second, (ident,)))
        except sqlite3.Error:
            pass
    found = set()
    for form in forms:
        found.update(w for w in words(form) if w)
    return sorted(f for f in found if f != token and ' ' not in f and len(words(f)) == 1)[:8]


def _queries(db, tokens):
    """[(match quality, FTS query)]: the exact words, other forms of them, a word as the start of longer
    words and all the words anywhere in one row (search_index._queries)."""
    queries = [('exact', _phrase(tokens))]
    if len(tokens) > 1:
        options = [[token] + word_forms(db, token) for token in tokens]
        combos = [[]]
        for choice in options:
            combos = [combo + [form] for combo in combos for form in choice][:30]
        others = [_phrase(c) for c in combos if c != tokens]
        if others:
            queries.append(('form', ' OR '.join(others)))
        queries.append(('near', ' AND '.join(f'"{t}"' for t in tokens)))
    elif len(tokens[0]) >= 3:
        queries.append(('prefix', _phrase(tokens, prefix=True)))
    return queries


def _closeness(field, tokens):
    """0 the whole text is the words, 1 one item of a list, 2 the start of the text or an item, 3 elsewhere."""
    plain = normalize(field).lower()
    text = ' '.join(WORD.findall(plain))
    wanted = ' '.join(tokens)
    if text == wanted:
        return 0
    if wanted not in text:
        return 3
    items = [' '.join(WORD.findall(item)) for item in ITEMS.split(plain)]
    if wanted in items:
        return 1
    if text.startswith(wanted) or any(item.startswith(wanted) for item in items):
        return 2
    return 3


MATCH_ORDER = {'exact': 0, 'form': 1, 'prefix': 2, 'near': 3}


def _order(row):
    return MATCH_ORDER[row['match']], row['closeness'], row['size']


def _mark(text, tokens):
    """text with MARK_START / MARK_END around the searched words (the headword search without an index)."""
    pattern = re.compile(r'(?<!\w)(' + '|'.join(re.escape(t) for t in sorted(tokens, key=len, reverse=True)) + r')',
                         re.IGNORECASE)
    return pattern.sub(lambda m: MARK_START + m.group(0) + MARK_END, text)


def _like(text):
    return text.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_') + '%'


def _headword_rows(db, tokens, sources, limit):
    """Search without an index: saved results (and Lexin entries) whose word is the searched words or
    starts with them."""
    wanted = ' '.join(tokens)
    found = []

    def add(ref, source, language, word):
        if not _wants(sources, source, language):
            return
        exact = ' '.join(words(word)) == wanted
        found.append({'ref': ref, 'source': source, 'language': language, 'head': _mark(word, tokens),
                      'text': _mark(word, tokens), 'meaning': '', 'match': 'exact' if exact else 'prefix',
                      'closeness': 0 if exact else 2, 'size': len(word)})

    for key, source, word in db.execute(
            "SELECT key, source, word FROM results WHERE source != 'lexin' AND content != '' "
            "AND (word = ? COLLATE NOCASE OR word LIKE ? ESCAPE '\\') LIMIT ?", (wanted, _like(wanted), limit * 4)):
        add('r:' + key, source, 'fa' if source in PERSIAN_SOURCES else '', word)
    try:
        for ident, variant, headword in db.execute(
                "SELECT id, variant, headword FROM entries WHERE headword_key = ? OR headword_key LIKE ? ESCAPE '\\' "
                'LIMIT ?', (normalize_headword(wanted), _like(normalize_headword(wanted)), limit * 4)):
            add('e:' + ident, 'lexin', lexin.LEXIN_TRANSLATIONS.get(lexin.translation(variant), ''), headword)
    except sqlite3.Error:
        pass
    return found


def search_database(path, query, limit=50, scan=4000, sources=None):
    """Hits in one database: ({section: [row]}, {section: count}, indexed). A row: {ref, source, language,
    head, text, meaning, match, closeness, size}, text and meaning with MARK_START / MARK_END around the
    matched words. sources: only these [(source, language or None)], e.g. [('lexin', 'en')]; None for
    every dictionary."""
    tokens = words(query)
    sections, counts = {s: [] for s in SECTIONS}, {s: 0 for s in SECTIONS}
    if not tokens or not Path(path).is_file() or sources == []:
        return sections, counts, True
    where, values = '', []
    if sources:
        where = ' AND (' + ' OR '.join('(r.source = ?' + (' AND r.language = ?)' if language else ')')
                                      for _, language in sources) + ')'
        values = [value for source, language in sources for value in ((source, language) if language else (source,))]
    with read_only(path) as db:
        if not has_index(db):
            rows = _headword_rows(db, tokens, sources, limit)
            counts['head'] = len(rows)
            sections['head'] = sorted(rows, key=_order)[:limit]
            return sections, counts, False
        seen = set()
        for quality, expression in _queries(db, tokens):
            rows = db.execute(
                'SELECT d.rowid, d.kind, d.head, highlight(search_docs, 0, ?, ?), highlight(search_docs, 1, ?, ?), '
                'r.ref, r.source, r.language FROM search_docs d JOIN search_refs r ON r.id = d.rowid / ? '
                'WHERE search_docs MATCH ?' + where + ' ORDER BY rank LIMIT ?',
                (MARK_START, MARK_END, MARK_START, MARK_END, ROWS, expression, *values, scan)).fetchall()
            for rowid, kind, head, text, meaning, ref, source, language in rows:
                if rowid in seen:
                    continue
                seen.add(rowid)
                section = 'head' if kind == 'main' and MARK_START in text else kind
                if section not in counts:
                    continue
                counts[section] += 1
                field = text if MARK_START in text else meaning
                sections[section].append({'ref': ref, 'source': source, 'language': language, 'head': head,
                                          'text': text, 'meaning': meaning, 'match': quality,
                                          'closeness': _closeness(_plain(field), tokens), 'size': len(field)})
    for section in SECTIONS:
        sections[section] = sorted(sections[section], key=_order)[:limit]
    return sections, counts, True


def search(paths, query, limit=50, sources=None):
    """Search every database in paths. Rows the same in several databases (a copy such as Template) are
    shown once. Returns {'query', 'persian', 'sections': [{'id', 'total', 'rows'}], 'headword_only': [db]};
    each row also has 'db', the database's file name without extension."""
    merged, totals, seen, plain, busy = {s: [] for s in SECTIONS}, {s: 0 for s in SECTIONS}, set(), [], []
    unreadable = []
    for path, answer in zip(paths, each(lambda path: search_database(path, query, limit, sources=sources), paths, unreadable)):
        if answer is None:  # Being written to (locked) for too long: the others are still searched.
            if Path(path).stem not in unreadable:
                busy.append(Path(path).stem)
            continue
        sections, counts, indexed = answer
        if not indexed:
            plain.append(Path(path).stem)
        for section in SECTIONS:
            for row in sections[section]:
                key = (row['source'], row['language'], _plain(row['head']).lower(), _plain(row['text']).lower(),
                       _plain(row['meaning']).lower())
                if key in seen:
                    counts[section] -= 1
                    continue
                seen.add(key)
                merged[section].append(dict(row, db=Path(path).stem))
            totals[section] += max(0, counts[section])
    result = []
    for section in SECTIONS:
        rows = sorted(merged[section], key=_order)[:limit]
        if rows:
            result.append({'id': section, 'total': max(totals[section], len(rows)), 'rows': rows})
    return {'query': query, 'persian': has_persian(query), 'sections': result, 'headword_only': plain, 'busy': busy,
            'unreadable': unreadable}


# -------------------------------------------------------------------------------------- compounds
COMPOUND_MIN = 3  # Shortest part: shorter ones ("en", "is") would split almost any word.


def compound_parts(paths, word):
    """A Norwegian compound that no dictionary has, split into words that Lexin has: [{'form', 'word',
    'link'}], form as written in the compound, word its headword (veien -> vei), link the letter joining it
    to the part before ('s' in arbeidsdag, 'e' in barnehage, '' if none). Fewest parts first, then the most
    even. Also a part ending in a double consonant whose next part starts with that letter (buss + stopp,
    written busstopp). [] when the word is known as it is or no split is found."""
    tokens = words(word)
    if len(tokens) != 1 or len(tokens[0]) < 2 * COMPOUND_MIN or not tokens[0].isalpha():
        return []
    text = tokens[0]
    with ExitStack() as stack:
        dbs = []
        for path in paths:
            try:
                db = stack.enter_context(read_only(path))
                if db.execute('SELECT 1 FROM entry_forms LIMIT 1').fetchone():
                    dbs.append(db)
            except sqlite3.Error:  # No Lexin tables, or being written to: the others still answer.
                continue
        if not dbs:
            return []
        cache = {}

        def headword(form):
            if form not in cache:
                cache[form] = None
                for db in dbs:
                    try:
                        row = db.execute('SELECT e.headword FROM entry_forms f JOIN entries e ON e.id = f.entry_id '
                                         'WHERE f.form = ? ORDER BY e.headword = ? DESC, '
                                         'substr(?, 1, length(e.headword)) = e.headword DESC, length(e.headword) LIMIT 1',
                                         (form, form, form)).fetchone()
                    except sqlite3.Error:
                        continue
                    if row:
                        cache[form] = row[0]
                        break
            return cache[form]

        kinds = {}

        def is_noun(word):
            """Whether one of word's Lexin entries is a noun (substantiv)."""
            if word not in kinds:
                kinds[word] = False
                for db in dbs:
                    try:
                        rows = db.execute('SELECT e.html FROM entry_forms f JOIN entries e ON e.id = f.entry_id '
                                          'WHERE f.form = ? AND e.headword = ? LIMIT 8', (word, word)).fetchall()
                    except sqlite3.Error:
                        continue
                    for blob, in rows:
                        try:
                            kind = ORDKLASSE.search(lexin.unpack(blob))
                        except Exception:
                            continue
                        if kind and 'substantiv' in kind.group(1):
                            kinds[word] = True
                            break
                    if kinds[word] or rows:
                        break
            return kinds[word]

        if headword(text):
            return []
        most = 3 if len(text) < 14 else 4

        @lru_cache(maxsize=None)
        def best(start, left):
            """The best split of text[start:] into at most `left` parts: (score, parts) or None."""
            found = None
            for end in range(len(text), start + COMPOUND_MIN - 1, -1):
                form = text[start:end]
                word = headword(form)
                if not word:
                    continue
                if end == len(text):
                    tails = [((0, 0, 0, 0), [])]
                elif left > 1:
                    tails = []
                    nexts = [(end, '')]
                    if text[end] in 'se':
                        nexts.append((end + 1, text[end]))
                    if end - start >= 2 and text[end - 1] == text[end - 2] and text[end - 1] not in 'aeiouyæøå':
                        nexts.append((end - 1, ''))
                    for following, link in nexts:
                        rest = best(following, left - 1) if len(text) - following >= COMPOUND_MIN else None
                        if rest:
                            tails.append((rest[0], [dict(rest[1][0], link=link)] + rest[1][1:]))
                else:
                    continue
                for (count, odd, even, links), parts in tails:
                    # A part before the last that is not a noun, or not in its dictionary form, counts against a
                    # split: jul + e + grøt (Christmas porridge), not jule + grøt (jule: to beat); jul + e + nisse,
                    # not julen + isse. pike + skole stays: pike is a noun itself.
                    odd_here = bool(parts) and (form != word or not is_noun(word))
                    score = (count + 1, odd + odd_here, even - len(form) ** 2, links + bool(parts and parts[0]['link']))
                    if found is None or score < found[0]:
                        found = (score, [{'form': form, 'word': word, 'link': ''}] + parts)
            return found

        full = best(0, most)
        # A name or a word no dictionary has in front (Vetrlid-s-allmenningen): only the rest known. Used when
        # no full split is found, or when it has fewer parts than a full split with a short one (bergen + s +
        # bane, not berg + ens + bane).
        result = None
        for end in range(COMPOUND_MIN, len(text) - COMPOUND_MIN - 1):
            nexts = [(end, '')] + ([(end + 1, text[end])] if text[end] in 'se' else [])
            for following, link in nexts:
                rest = best(following, most - 1) if len(text) - following >= COMPOUND_MIN + 1 else None
                if rest:
                    count, parts = rest[0][0], rest[1]
                    option = ((count, end), [{'form': text[:end], 'word': '', 'link': '', 'unknown': True},
                                             dict(parts[0], link=link)] + parts[1:])
                    if not result or option[0] < result[0]:
                        result = option
        if full and (not result or not (len(result[1]) < len(full[1]) and len(result[1][0]['form']) >= 4
                                        and any(len(p['form']) <= COMPOUND_MIN for p in full[1]))):
            result = full
        if not result or len(result[1]) < 2:
            return []
        parts = result[1]
        for part in parts:
            if part['word']:
                part.update(_meanings(dbs, part['word']))
    return parts


ORDKLASSE = re.compile(r'ordklasse</span></dt><dd[^>]*>(.*?)</dd>', re.S)
TRANSLATED = re.compile(r'<dd[^>]*\blang="(?!nb"|nn")[^"]+"[^>]*>.*?<b>(.*?)</b>', re.S)


def _meanings(dbs, word):
    """{'meanings': {'en': 'towel', 'fa': ...}, 'pos': 'substantiv'}: the first translation of each of the
    word's Lexin entries (at most two meanings per language) and its word class."""
    meanings, pos = {}, ''
    for db in dbs:
        try:
            rows = db.execute('SELECT e.variant, e.html FROM entry_forms f JOIN entries e ON e.id = f.entry_id '
                              'WHERE f.form = ? AND e.headword = ? LIMIT 12', (word, word)).fetchall()
        except sqlite3.Error:
            continue
        for variant, blob in rows:
            try:
                markup = lexin.unpack(blob)
            except Exception:  # A damaged entry: the others still answer.
                continue
            language = lexin.LEXIN_TRANSLATIONS.get(lexin.translation(variant), '')
            found = TRANSLATED.search(markup)
            meaning = lexin.visible_text(found.group(1)) if found else ''
            listed = meanings.setdefault(language, [])
            if meaning and meaning not in listed and len(listed) < 2:
                listed.append(meaning)
            if not pos:
                kind = ORDKLASSE.search(markup)
                pos = lexin.visible_text(kind.group(1)).split(' ')[0] if kind else ''
        if meanings:
            break
    return {'meanings': {language: ', '.join(m) for language, m in meanings.items() if m and language}, 'pos': pos}


# ------------------------------------------------------------------------------------------ cards
def restyled(source, key, content, documents):
    """A saved card in today's design, rebuilt from its saved pages (never saved); the card as saved when it
    cannot be rebuilt. Kept in memory: rebuilding a rich card takes a few tenths of a second."""
    if isinstance(documents, str):
        return _restyled(source, key, content, documents)
    return _restyle(source, key, content, documents)


@lru_cache(maxsize=96)
def _restyled(source, key, content, documents):
    return _restyle(source, key, content, documents)


def _restyle(source, key, content, documents):
    try:
        pages = json.loads(documents) if isinstance(documents, str) else documents
        return restyle_card(source, key, content, pages) or content
    except Exception:
        return content


def _sound(tag):
    """'book.mp3' from '[sound:book.mp3]'."""
    match = re.fullmatch(r'\[sound:([^\]]+)\]', str(tag or '').strip())
    return match.group(1) if match else ''


def card(path, ref, audio_folder=None, elsewhere=()):
    """The saved card of a search hit: {'html', 'word', 'audio', 'source', 'translation'}, or None.
    audio_folder: the database's audio folder, for the play buttons of UK / US pronunciations."""
    kind, _, ident = str(ref).partition(':')
    with read_only(path) as db:
        if kind == 'e':
            row = db.execute('SELECT source, variant, headword, html FROM entries WHERE id = ?', (ident,)).fetchone()
            if not row:
                return None
            sound = db.execute("SELECT r.sound FROM result_entries x JOIN results r ON r.key = x.key "
                               "WHERE x.entry_id = ? AND r.sound != '' LIMIT 1", (ident,)).fetchone()
            source, variant, headword, blob = row
            return {'html': lexin.clean_entry(lexin.unpack(blob)), 'word': headword, 'audio': _sound(sound[0]) if sound else '',
                    'source': source, 'translation': lexin.translation(variant)}
        if kind != 'r':
            return None
        row = db.execute('SELECT source, word, content, sound, documents FROM results WHERE key = ?', (ident,)).fetchone()
    if not row or not row[2]:
        return None
    source, word, content, sound, documents = row
    recordings = {}
    html = add_play_buttons(source, restyled(source, ident, content, documents), documents, word, audio_folder,
                            archived(path, elsewhere), recordings)
    return {'html': html, 'word': word, 'audio': _sound(sound), 'source': source, 'translation': '',
            'recordings': recordings}


def archived(path, elsewhere=()):
    """archived(name): the first bytes of a recording kept in the database at path (its sound_files, else
    the files archived with the saved pages), or None. Read-only; a short query per name. elsewhere: the other
    databases [(path, audio folder)]: a card saved in one database (Lexin's keeps a few Fastdic pages) plays
    the recording another one keeps (in its audio folder or its sound_files): the name is the same file."""
    def head(name):
        found = archived_head(path, name)
        for other, folder in elsewhere:
            if found is not None:
                break
            found = elsewhere_head(other, folder, name)
        return found
    return head


def elsewhere_head(path, folder, name):
    """The first bytes of a recording in another database's audio folder or sound_files (its primary key
    only: never a scan), or None."""
    if folder and (Path(folder) / name).is_file():
        with open(Path(folder) / name, 'rb') as file:
            return file.read(4)
    head = _media(path, name, 'substr(a.data, 1, 4)', MEDIA_QUERIES[:1])
    return bytes(head) if head is not None else None


def packed_media(path, name):
    """The bytes of a recording packed in a database's sound_files, or None."""
    data = _media(path, name, 'a.data', MEDIA_QUERIES[:1])
    return bytes(data) if data is not None else None


# Where a database keeps recordings, looked up by file name, in this order: sound_files (the audio folder's
# recordings packed into the database: filename is its primary key; older databases do not have the
# table), the files archived with the saved pages (Oxford, Cambridge ...), Lexin's table sounds.
MEDIA_QUERIES = (
    'SELECT {what} FROM sound_files m JOIN assets a ON a.digest = m.digest WHERE m.filename = ? LIMIT 1',
    "SELECT {what} FROM result_media m JOIN assets a ON a.digest = m.digest WHERE m.filename = ? AND m.kind = 'archive' LIMIT 1",
    'SELECT {what} FROM entry_media m JOIN assets a ON a.digest = m.digest WHERE m.filename = ? LIMIT 1',
)


def _media(path, name, what, queries=MEDIA_QUERIES):
    """The first row any query finds for name, or None. A table the database does not have is skipped."""
    try:
        with read_only(path) as db:
            for query in queries:
                try:
                    row = db.execute(query.format(what=what), (name,)).fetchone()
                except sqlite3.OperationalError:
                    continue  # No such table (an older database).
                if row and row[0] is not None:
                    return row[0]
    except sqlite3.Error:
        return None
    return None


def archived_head(path, name):
    head = _media(path, name, 'substr(a.data, 1, 4)', MEDIA_QUERIES[:2])
    return bytes(head) if head is not None else None


def packed_sounds(path, names):
    """The names among names that the database keeps in sound_files (by its primary key; set() when it has
    no such table)."""
    names = list(dict.fromkeys(n for n in names if n))
    if not names:
        return set()
    try:
        with read_only(path) as db:
            return {n for n, in db.execute(f'SELECT filename FROM sound_files WHERE filename IN '
                                           f'({",".join("?" * len(names))})', names)}
    except sqlite3.Error:  # No such table, or busy.
        return set()


def _indexed_dictionaries(db):
    """dictionaries() from the small tables of the search index: reading every saved page for its source took
    up to 40 seconds on a disk. None when they do not tell (no index, or one that is not kept up to date)."""
    if not has_index(db) or not db.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'search_queue'").fetchone():
        return None
    waiting = [ref for ref, in db.execute('SELECT ref FROM search_queue LIMIT 5001')]  # Saved, not yet indexed.
    if len(waiting) > 5000:
        return None
    translations = {code: name for name, code in lexin.LEXIN_TRANSLATIONS.items()}
    found = set()
    for source, language, entry in db.execute("SELECT DISTINCT source, language, ref LIKE 'e:%' FROM search_refs"):
        if entry and language not in translations:
            return None
        if entry or source != 'lexin':
            found.add(('lexin', translations[language]) if entry else (source, ''))
    for ref in waiting:
        if ref.startswith('r:'):
            row = db.execute('SELECT source FROM results WHERE key = ?', (ref[2:],)).fetchone()
            if row and row[0] != 'lexin':
                found.add((row[0], ''))
        else:
            row = db.execute('SELECT variant FROM entries WHERE id = ?', (ref[2:],)).fetchone()
            if row:
                found.add(('lexin', lexin.translation(row[0])))
    return sorted(found)


def dictionaries(path):
    """The dictionaries saved in a database: [(source, translation)], Lexin once per translation language
    ('english', 'persian' ...) and '' for the others (search_index.dictionaries); None when it cannot be
    read now (busy)."""
    try:
        with read_only(path) as db:
            indexed = _indexed_dictionaries(db)
            if indexed is not None:
                return indexed
            found = [(s, '') for s, in db.execute('SELECT DISTINCT source FROM results') if s != 'lexin']
            try:
                variants = {v for v, in db.execute('SELECT DISTINCT variant FROM entries')}
            except sqlite3.Error:
                variants = set()
    except sqlite3.Error:
        return None
    return found + sorted({('lexin', lexin.translation(v)) for v in variants})


def _one_per_meaning(rows):
    """(id, headword, html blob) rows, newest first -> one entry per meaning, the copy with table audio
    preferred (dictionary_cache._one_per_meaning)."""
    chosen = {}
    for entry_id, headword, blob in rows:
        try:
            html = lexin.unpack(blob)
        except Exception:  # A damaged entry: the others still answer.
            continue
        identity = lexin.visible_text(html)
        if identity in chosen and ('<audio' not in html or '<audio' in chosen[identity]['html']):
            continue
        chosen[identity] = {'id': entry_id, 'headword': headword, 'html': html}
    return sorted(chosen.values(), key=lambda e: (normalize_headword(e['headword']), e['id']))


LEXIN_COLUMNS = 'e.id, e.variant, e.headword, e.html, e.saved_at'


SPELLING_FORMS = 8  # An entry with more forms than this is inflected: its other spellings are among its forms.


class Spellings:
    """The second spellings of Lexin entries that a database does not list. Lexin has "heime / hjemme" as one
    entry, saved with the headword "heime"; a word that is not inflected has no forms either, so "hjemme" is
    written only inside the entry. Finding them means reading every entry (many seconds for a full Lexin), so
    they are kept in memory and, after keep_in(), in a file for the next start. When a database has changed,
    the known ones answer at once while its new entries are read in the background."""

    def __init__(self):
        self.file = None
        self._known = {}  # Database path -> {'stamp': [mtime, size], 'last': rowid read to, 'words': {spelling: [entry ids]}}
        self._reading = {}  # Database path -> a lock: one reader each.
        self._lock = threading.Lock()

    def keep_in(self, file):
        self.file = Path(file)
        try:
            data = json.loads(self.file.read_text(encoding='utf-8'))
            for path, known in data['databases'].items():
                if isinstance(known['words'], dict) and isinstance(known['last'], int):
                    self._known.setdefault(path, known)
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            pass  # None yet, or damaged: read again.

    def find(self, path, word, wait=True):
        """Ids of the entries that give word as another spelling; None when not read yet (wait=False)."""
        path = str(path)
        try:
            stat = Path(path).stat()
            stamp = [stat.st_mtime_ns, stat.st_size]
            known = self._known.get(path)
            if known is None:
                if not wait:
                    if not self._is_read_now(path):
                        threading.Thread(target=self._read, args=(path, stamp), daemon=True).start()
                    return None
                known = self._read(path, stamp)
            elif known['stamp'] != stamp and not self._is_read_now(path):
                threading.Thread(target=self._read, args=(path, stamp), daemon=True).start()
            return known['words'].get(normalize_headword(word), [])
        except (OSError, sqlite3.Error):
            return []

    def _is_read_now(self, path):
        reading = self._reading.get(path)
        return bool(reading and reading.locked())

    def _read(self, path, stamp):
        with self._lock:
            reading = self._reading.setdefault(path, threading.Lock())
        with reading:
            known = self._known.get(path)
            if known and known['stamp'] == stamp:  # Read by another request meanwhile.
                return known
            try:
                known = self._read_entries(path, stamp, known)
            except sqlite3.Error:  # Busy, or no Lexin tables: tried again at the next look-up.
                return known or {'words': {}}
            with self._lock:
                self._known[path] = known
            self._save()
            return known

    def _read_entries(self, path, stamp, known):
        with read_only(path) as db:
            newest = db.execute('SELECT MAX(rowid) FROM entries').fetchone()[0] or 0
            if not known or newest < known['last']:  # A rebuilt file: from the start.
                known = {'last': 0, 'words': {}}
            found = {spelling: list(ids) for spelling, ids in known['words'].items()}
            last = known['last']
            while True:
                rows = db.execute('SELECT rowid, id, headword_key, html FROM entries WHERE rowid > ? ORDER BY rowid LIMIT 500',
                                  (last,)).fetchall()
                if not rows:
                    break
                forms = {}
                for ident, form in db.execute(f'SELECT entry_id, form FROM entry_forms WHERE entry_id IN '
                                              f'({",".join("?" * len(rows))})', [r[1] for r in rows]):
                    forms.setdefault(ident, set()).add(form)
                for last, ident, key, blob in rows:
                    if not 0 < len(forms.get(ident, ())) <= SPELLING_FORMS:
                        continue
                    try:
                        written = lexin.spellings(lexin.unpack(blob))
                    except Exception:  # A damaged entry.
                        continue
                    for spelling in {normalize_headword(s) for s in written} - forms[ident] - {key, ''}:
                        if ident not in found.setdefault(spelling, []):
                            found[spelling].append(ident)
        return {'stamp': stamp, 'last': last, 'words': found}

    def _save(self):
        if not self.file:
            return
        with self._lock:
            partial = self.file.with_name(self.file.name + '.saving')
            try:
                kept = {path: known for path, known in self._known.items() if Path(path).is_file()}
                partial.write_text(json.dumps({'version': 1, 'databases': kept}, ensure_ascii=False), encoding='utf-8')
                put_in_place(partial, self.file)
            except OSError:
                pass  # Not kept: read again at the next start.


SPELLINGS = Spellings()


def lexin_entries(db, word, indexed, spelled=()):
    """(own, bases): the Lexin entries [(id, variant, headword, html, saved_at)] whose headword is the word,
    and those of the words it is a form of. entries has no index on headword_key (and this app never makes
    one), so with a search index the word's entries are found through it (milliseconds, not a scan of the
    whole table), plus any entries still waiting to be indexed. spelled: ids from SPELLINGS, shown as
    the word's own."""
    key = normalize_headword(word)
    if indexed:
        ids = {ref[2:] for ref, in db.execute(
            "SELECT r.ref FROM search_docs d JOIN search_refs r ON r.id = d.rowid / ? WHERE search_docs MATCH ? "
            "AND d.kind = 'main' AND r.ref LIKE 'e:%' LIMIT 500", (ROWS, 'text : ' + _phrase(words(word))))}
        try:
            ids.update(ref[2:] for ref, in db.execute("SELECT ref FROM search_queue WHERE ref LIKE 'e:%' LIMIT 5000"))
        except sqlite3.Error:
            pass
        own = []
        ids = sorted(ids)
        for start in range(0, len(ids), 500):
            chunk = ids[start:start + 500]
            own += db.execute(f'SELECT {LEXIN_COLUMNS} FROM entries e WHERE e.id IN ({",".join("?" * len(chunk))}) '
                              'AND e.headword_key = ?', (*chunk, key)).fetchall()
    else:
        own = db.execute(f'SELECT {LEXIN_COLUMNS} FROM entries e WHERE e.headword_key = ?', (key,)).fetchall()
    if spelled:
        own += db.execute(f'SELECT {LEXIN_COLUMNS} FROM entries e WHERE e.id IN ({",".join("?" * len(spelled))})', list(spelled)).fetchall()
    bases = db.execute(f'SELECT {LEXIN_COLUMNS} FROM entry_forms f JOIN entries e ON e.id = f.entry_id '
                       'WHERE f.form = ? AND e.headword_key != ?', (key, key)).fetchall()
    newest = lambda rows: sorted(rows, key=lambda r: r[4] or '', reverse=True)
    return newest(own), newest(bases)


def lexin_answer(db, word, variant, entries=None):
    """A Lexin card from the saved entries: the word's own entries, then those of the words it is a form
    of, each meaning once (dictionary_cache.offline_answer, without restoring any file). entries: (own,
    bases) from lexin_entries; read here (a scan) when not given."""
    if entries is None:
        entries = lexin_entries(db, word, False)
    own = _one_per_meaning([(r[0], r[2], r[3]) for r in entries[0] if r[1] == variant])
    bases = _one_per_meaning([(r[0], r[2], r[3]) for r in entries[1] if r[1] == variant])
    shown, parts = '', []
    for entry in own + bases:
        html = lexin.clean_entry(entry['html'])
        text = lexin.visible_text(html)
        if text in shown:
            continue
        shown += ' ' + text
        parts.append(html if entry in own else lexin.form_note(word, entry['headword']) + html)
    return lexin.merge_form_notes(''.join(parts))


def saved_cards(path, word, wanted=None, audio_folder=None, elsewhere=()):
    """The cards one database has saved for a word: [{'source', 'translation', 'html', 'sound', 'saved_at'}]
    (search_index.saved_cards). Lexin: the saved entries of the word and of the words it is a form of, one
    card per translation language. Other dictionaries: the saved result whose headword is the word (through
    the search index, or by its saved word without one), else the results whose page lists it as a form
    (ran -> run). wanted: None for every dictionary, or [(source, language code or None)]. audio_folder: the
    database's audio folder, for the play buttons of UK / US pronunciations."""
    path = Path(path)
    tokens = words(word)
    if not tokens or not path.is_file():
        return []
    found = []
    lexin_wanted = wanted is None or any(source == 'lexin' for source, _ in wanted)
    spelled = SPELLINGS.find(path, word, wait=False) if lexin_wanted else []
    with read_only(path) as db:
        keys = {}
        indexed = has_index(db)
        if indexed:
            for ref, source, head in db.execute(
                    "SELECT r.ref, r.source, d.head FROM search_docs d JOIN search_refs r ON r.id = d.rowid / ? "
                    "WHERE search_docs MATCH ? AND d.kind = 'main' LIMIT 300", (ROWS, 'text : ' + _phrase(tokens))):
                if ref.startswith('r:') and words(head) == tokens and _wants(wanted, source):
                    keys.setdefault(source, []).append(ref[2:])
        else:
            for key, source in db.execute(
                    "SELECT key, source FROM results WHERE source != 'lexin' AND content != '' "
                    'AND word = ? COLLATE NOCASE LIMIT 50', (' '.join(tokens),)):
                if _wants(wanted, source):
                    keys.setdefault(source, []).append(key)
        try:
            for source, key in db.execute('SELECT source, key FROM source_forms WHERE form = ? LIMIT 20', (' '.join(tokens),)):
                if source not in keys and _wants(wanted, source):
                    keys.setdefault('~' + source, []).append(key)  # A form: only when the word has no page itself.
        except sqlite3.Error:
            pass
        rows_by_group = {}
        for group, refs in keys.items():
            rows_by_group[group] = db.execute(
                f"SELECT key, word, content, sound, documents, saved_at FROM results WHERE key IN "
                f"({','.join('?' * len(refs))}) AND content != '' ORDER BY saved_at DESC", refs).fetchall()
        lexin_cards = []
        try:
            entries = lexin_entries(db, word, indexed, spelled or ())
            if spelled is None and not any(entries):  # Still being read, and this word may need it: waited for.
                spelled = SPELLINGS.find(path, word)
                entries = lexin_entries(db, word, indexed, spelled) if spelled else entries
            variants = {r[1] for rows in entries for r in rows}
            own_ids = [r[0] for r in entries[0]][:200]
            sound = db.execute(
                f"SELECT r.sound FROM result_entries x JOIN results r ON r.key = x.key WHERE x.entry_id IN "
                f"({','.join('?' * len(own_ids))}) AND r.sound != '' "
                'ORDER BY r.word = ? COLLATE NOCASE DESC LIMIT 1', (*own_ids, ' '.join(tokens))).fetchone() if own_ids else None
            for variant in sorted(variants, key=lambda v: (v.count('-'), v)):  # English (no suffix) first.
                translation = lexin.translation(variant)
                if not _wants(wanted, 'lexin', translation):
                    continue
                html = lexin_answer(db, word, variant, entries)
                if html:
                    lexin_cards.append({'source': 'lexin', 'translation': translation, 'html': html,
                                        'sound': _sound(sound[0]) if sound else '', 'saved_at': ''})
        except sqlite3.Error as exc:  # No Lexin tables.
            if is_busy(exc):  # Said so, not shown as a word Lexin does not have.
                raise
    for group, rows in rows_by_group.items():  # Rebuilt after the connection is closed.
        source, form = group.lstrip('~'), group.startswith('~')
        seen = set()
        for key, saved_word, content, sound, documents, saved_at in rows:
            if saved_word.lower() in seen or (not form and seen):
                continue  # One card per word: the newest version.
            seen.add(saved_word.lower())
            recordings = {}  # {accent: file}: the word's UK / US recordings on the card.
            html = add_play_buttons(source, restyled(source, key, content, documents), documents, word,
                                    audio_folder, archived(path, elsewhere), recordings)
            found.append({'source': source, 'translation': '', 'html': html, 'recordings': recordings,
                          'sound': _sound(sound), 'saved_at': saved_at or ''})
            if len(seen) >= 3:
                break
    return found + lexin_cards


def status(paths):
    """[{'db', 'ready'}]: ready when the database has a search index."""
    found = []
    for path in paths:
        try:
            with read_only(path) as db:
                found.append({'db': Path(path).stem, 'ready': has_index(db)})
        except sqlite3.Error:
            found.append({'db': Path(path).stem, 'ready': False})
    return found


def has_saved_media(path, name):
    """Whether a recording is kept inside the database (without reading it)."""
    return _media(path, name, '1') is not None


def saved_media(path, name):
    """A recording kept inside the database (assets), when it is not in the audio folder: from sound_files,
    the files archived with the saved pages, or Lexin's table sounds (MEDIA_QUERIES)."""
    data = _media(path, name, 'a.data')
    return bytes(data) if data is not None else None


# ----------------------------------------------------------------------------------------- sounds
# Headword recordings are named by audio_filename(word, provider, language); the first found is played.
# lexin_table: Lexin's recording of a form in an inflection table (gleder), before any text-to-speech.
SOUND_PROVIDERS = ('lexin', 'lexin_table', 'fastdic_{accent}', 'fastdic_us', 'fastdic_uk', 'google_tts', 'google')
SOUND_LANGUAGES = ('no', 'en', 'nb', 'nn')


def find_sound(folder, word, accent='us', database=None):
    """The file name of a recording of word in folder (a database's audio folder), else packed in the
    database's sound_files, or ''. Only names are tried; the folder is not listed, the table not scanned."""
    if not word or not (folder or database):
        return ''
    names = [audio_filename(spoken, provider, language)
             for spoken in dict.fromkeys((word, word.lower()))
             for provider in dict.fromkeys(p.format(accent=accent) for p in SOUND_PROVIDERS)
             for language in SOUND_LANGUAGES]
    # The order of names decides, wherever a recording is kept: a packed Lexin one before Google's in the folder.
    found = next((i for i, name in enumerate(names) if folder and (Path(folder) / name).is_file()), len(names))
    packed = packed_sounds(database, names[:found]) if database and found else set()
    return next((name for name in names[:found] if name in packed), names[found] if found < len(names) else '')
