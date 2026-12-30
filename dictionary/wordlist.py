"""The word list (a file chosen in Settings: .xlsx, .csv or .txt) and the search history (history.json next
to the settings file). These and the settings file are the only files the app writes; the databases are
only read. Each file is written whole and then put in place, never left half written."""
import csv
from datetime import datetime
import io
import json
import os
from pathlib import Path
import threading

LIST_TYPES = ('.xlsx', '.csv', '.txt')
HISTORY_SIZE = 2000  # Words kept in the history, newest first.
_lock = threading.Lock()


class ListError(ValueError):
    pass


def _replace(path, data):
    """Write data (bytes) to path through a temporary file next to it."""
    partial = path.with_name(path.name + '.saving')
    partial.write_bytes(data)
    try:
        os.replace(partial, path)
    except PermissionError as exc:
        partial.unlink(missing_ok=True)
        raise ListError(f'{path.name} is open in another program (Excel?): close it and try again.') from exc


def check_list(value):
    """The word list's path from the settings page: '' (none), or an absolute .xlsx / .csv / .txt path in an
    existing folder (the file itself is made on the first word)."""
    text = str(value or '').strip()
    if not text:
        return ''
    path = Path(text).expanduser()
    if not path.is_absolute():
        raise ListError(f'Not a full path: {path}')
    if path.suffix.lower() not in LIST_TYPES:
        raise ListError('The word list must be an .xlsx, .csv or .txt file')
    if not path.parent.is_dir():
        raise ListError(f'No such folder: {path.parent}')
    if path.exists() and not path.is_file():
        raise ListError(f'Not a file: {path}')
    return str(path)


def _same(a, b):
    return a.strip().casefold() == b.strip().casefold()


_words_cache = {}


def list_words(path):
    """{word in lower case, as the page writes it: its row or line} of the words already in the list ({} for none or no file),
    so the page can show them as added. Only read; kept in memory until the file changes."""
    if not path:
        return {}
    path = Path(path)
    try:
        stat = path.stat()
    except OSError:
        return {}
    stamp = (str(path), stat.st_mtime_ns, stat.st_size)
    if _words_cache.get('stamp') == stamp:
        return _words_cache['words']
    words = {}
    kind = path.suffix.lower()
    if kind == '.xlsx':
        try:
            import openpyxl
            book = openpyxl.load_workbook(path, read_only=True)
            try:
                for number, (value,) in enumerate(book.worksheets[0].iter_rows(min_col=1, max_col=1, values_only=True), 1):
                    if isinstance(value, str) and value.strip():
                        words.setdefault(' '.join(value.lower().split()), number)
            finally:
                book.close()
        except Exception:
            return {}
    elif kind in ('.csv', '.txt'):
        try:
            text = path.read_bytes().decode('utf-8-sig')
        except (OSError, UnicodeDecodeError):
            return {}
        number = 0
        for line in text.splitlines():
            if not line.strip():
                continue
            number += 1
            cell = next(csv.reader([line]), [''])[0] if kind == '.csv' else line
            if cell.strip():
                words.setdefault(' '.join(cell.lower().split()), number)
    _words_cache.update(stamp=stamp, words=words)
    return words


def add_word(path, word):
    """Add word at the end of the list: a new last row (column A) of the first sheet of an .xlsx, a new line
    of a .csv or .txt. A word already in the list (any letter case) is not added again.
    {'added': bool, 'row': its row or line, 'file': name}."""
    word = ' '.join(str(word or '').split())[:200]
    if not word:
        raise ListError('No word')
    if not path:
        raise ListError('No word list: choose its file in Settings')
    path = Path(path)
    kind = path.suffix.lower()
    if kind not in LIST_TYPES:
        raise ListError('The word list must be an .xlsx, .csv or .txt file')
    with _lock:
        if kind == '.xlsx':
            return _add_xlsx(path, word)
        return _add_text(path, word, kind)


def _add_xlsx(path, word):
    try:
        import openpyxl
    except ImportError as exc:
        raise ListError('An Excel word list needs openpyxl (pip install openpyxl), or choose a .csv or .txt file') from exc
    if path.exists():
        try:
            book = openpyxl.load_workbook(path)
        except Exception as exc:
            raise ListError(f'{path.name} could not be read as an Excel file: {exc}') from exc
    else:
        book = openpyxl.Workbook()
    sheet = book.worksheets[0]
    last = 0
    for row in sheet.iter_rows():
        if any(cell.value not in (None, '') for cell in row):
            last = row[0].row
    for _row, (value,) in enumerate(sheet.iter_rows(min_col=1, max_col=1, max_row=last, values_only=True), 1):
        if isinstance(value, str) and _same(value, word):
            return {'added': False, 'row': _row, 'file': path.name}
    sheet.cell(row=last + 1, column=1, value=word)
    out = io.BytesIO()
    book.save(out)
    _replace(path, out.getvalue())
    return {'added': True, 'row': last + 1, 'file': path.name}


def _add_text(path, word, kind):
    raw = path.read_bytes() if path.exists() else b''
    bom = raw.startswith(b'\xef\xbb\xbf')
    try:
        text = raw.decode('utf-8-sig')
    except UnicodeDecodeError as exc:
        raise ListError(f'{path.name} is not UTF-8 text') from exc
    lines = text.splitlines()
    number = 0
    for line in lines:
        number += bool(line.strip())
        cell = next(csv.reader([line]), [''])[0] if kind == '.csv' and line else line
        if _same(cell, word):
            return {'added': False, 'row': number, 'file': path.name}
    newline = '\r\n' if '\r\n' in text or not text else '\n'
    if kind == '.csv':
        line = io.StringIO()
        csv.writer(line, lineterminator='').writerow([word])
        entry = line.getvalue()
    else:
        entry = word
    joined = text + ('' if not text or text.endswith(('\n', '\r')) else newline) + entry + newline
    # A new .csv starts with a BOM, so that Excel opens Persian and Norwegian letters right.
    data = (b'\xef\xbb\xbf' if bom or (not raw and kind == '.csv') else b'') + joined.encode('utf-8')
    _replace(path, data)
    return {'added': True, 'row': len([l for l in lines if l.strip()]) + 1, 'file': path.name}


# History -----------------------------------------------------------------------------------------------
def read_history(path):
    """[{word, count, first, last}] newest first; [] for no file or a damaged one."""
    if not path:
        return []
    try:
        data = json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return []
    items = data.get('words') if isinstance(data, dict) else None
    return [item for item in items or [] if isinstance(item, dict) and isinstance(item.get('word'), str)]


def _write_history(path, items):
    path = Path(path)
    body = json.dumps({'version': 1, 'words': items[:HISTORY_SIZE]}, ensure_ascii=False, indent=1)
    _replace(path, body.encode('utf-8'))


def remember(path, word, now=None):
    """Put word on top of the history (one entry a word: its count goes up)."""
    word = ' '.join(str(word or '').split())[:200]
    if not path or not word:
        return
    stamp = (now or datetime.now()).isoformat(timespec='seconds')
    with _lock:
        items = read_history(path)
        old = next((item for item in items if item['word'] == word), None)
        items = [item for item in items if item['word'] != word]
        items.insert(0, {'word': word, 'count': int((old or {}).get('count', 0)) + 1,
                         'first': (old or {}).get('first', stamp), 'last': stamp})
        _write_history(path, items)


def forget(path, word=None):
    """Remove one word from the history, or all of it (word None)."""
    if not path:
        return
    with _lock:
        items = [] if word is None else [item for item in read_history(path) if item['word'] != word]
        _write_history(path, items)


# The word list page ------------------------------------------------------------------------------------
# The list file stays as it is (one word a row or line: what Anki Card Generator reads). What the page
# keeps about each word (when it was added, its source, whether it is in Anki, a note, when it was deleted)
# is in wordlist.json next to the settings file, by list file and word. A deleted word leaves the file but
# keeps its record, so it can be put back.
FIELDS = ('source', 'anki', 'note')
EXPORT_TYPES = ('csv', 'xlsx', 'txt')


def _key(word):
    return ' '.join(str(word or '').split()).casefold()


def _now(now=None):
    return (now or datetime.now()).isoformat(timespec='seconds')


def read_records(path, word_list):
    """{'default_source': str, 'words': {key: record}} kept for word_list ({} parts when none)."""
    try:
        data = json.loads(Path(path).read_text(encoding='utf-8')) if path else {}
    except (OSError, ValueError):
        data = {}
    lists = data.get('lists') if isinstance(data, dict) else None
    mine = (lists or {}).get(str(word_list)) if isinstance(lists, dict) else None
    mine = mine if isinstance(mine, dict) else {}
    words = {k: v for k, v in (mine.get('words') or {}).items() if isinstance(v, dict) and isinstance(v.get('word'), str)}
    return {'default_source': str(mine.get('default_source') or ''), 'words': words}


def _write_records(path, word_list, records):
    try:
        data = json.loads(Path(path).read_text(encoding='utf-8'))
        assert isinstance(data, dict) and isinstance(data.get('lists'), dict)
    except (OSError, ValueError, AssertionError):
        data = {'version': 1, 'lists': {}}
    data['lists'][str(word_list)] = records
    _replace(Path(path), json.dumps(data, ensure_ascii=False, indent=1).encode('utf-8'))


def _file_words(word_list):
    """[(row, word)] of the list file, in its order (first spelling of a word only)."""
    if not word_list or not Path(word_list).is_file():
        return []
    path = Path(word_list)
    kind = path.suffix.lower()
    found = []
    if kind == '.xlsx':
        import openpyxl
        book = openpyxl.load_workbook(path, read_only=True)
        try:
            for number, (value,) in enumerate(book.worksheets[0].iter_rows(min_col=1, max_col=1, values_only=True), 1):
                if isinstance(value, str) and value.strip():
                    found.append((number, ' '.join(value.split())))
        finally:
            book.close()
    else:
        number = 0
        for line in path.read_bytes().decode('utf-8-sig').splitlines():
            if not line.strip():
                continue
            number += 1
            cell = next(csv.reader([line]), [''])[0] if kind == '.csv' else line
            if cell.strip():
                found.append((number, ' '.join(cell.split())))
    seen, rows = set(), []
    for number, word in found:
        if _key(word) not in seen:
            seen.add(_key(word))
            rows.append((number, word))
    return rows


def list_table(path, word_list, history=()):
    """The word list page: {'file', 'default_source', 'rows': [{word, row, added, source, anki, note,
    deleted, looked}]}: the file's words in its order, then the deleted ones (newest first). looked: how
    many times the word was looked up (the history)."""
    if not word_list:
        raise ListError('No word list: choose its file in Settings')
    records = read_records(path, word_list)
    looked = {_key(h.get('word')): int(h.get('count') or 0) for h in history if isinstance(h, dict)}
    rows, seen = [], set()
    for number, word in _file_words(word_list):
        key = _key(word)
        seen.add(key)
        rec = records['words'].get(key, {})
        rows.append({'word': word, 'row': number, 'added': rec.get('added', ''), 'source': rec.get('source', ''),
                     'anki': bool(rec.get('anki')), 'note': rec.get('note', ''), 'deleted': '',
                     'looked': looked.get(key, 0)})
    gone = [rec for key, rec in records['words'].items() if rec.get('deleted') and key not in seen]
    for rec in sorted(gone, key=lambda r: r.get('deleted', ''), reverse=True):
        rows.append({'word': rec['word'], 'row': None, 'added': rec.get('added', ''), 'source': rec.get('source', ''),
                     'anki': bool(rec.get('anki')), 'note': rec.get('note', ''), 'deleted': rec['deleted'],
                     'looked': looked.get(_key(rec['word']), 0)})
    return {'file': Path(word_list).name, 'default_source': records['default_source'], 'rows': rows}


def note_added(path, word_list, word, source=None, now=None):
    """Keep when word was added to the list (and its source: the one given, else the list's default)."""
    if not path or not word_list:
        return
    with _lock:
        records = read_records(path, word_list)
        rec = records['words'].get(_key(word)) or {'word': ' '.join(str(word).split())}
        if not rec.get('added') or rec.get('deleted'):
            rec['added'] = _now(now)
        rec.pop('deleted', None)
        if not rec.get('source'):
            rec['source'] = str(source or records['default_source'] or '')[:200]
        records['words'][_key(word)] = rec
        _write_records(path, word_list, records)


def _drop_from_file(word_list, keys):
    """Take the rows / lines whose word is one of keys out of the list file."""
    path = Path(word_list)
    if not path.is_file():
        return
    kind = path.suffix.lower()
    if kind == '.xlsx':
        import openpyxl
        book = openpyxl.load_workbook(path)
        sheet = book.worksheets[0]
        doomed = [cell.row for (cell,) in sheet.iter_rows(min_col=1, max_col=1)
                  if isinstance(cell.value, str) and _key(cell.value) in keys]
        for row in reversed(doomed):
            sheet.delete_rows(row)
        out = io.BytesIO()
        book.save(out)
        _replace(path, out.getvalue())
        return
    raw = path.read_bytes()
    bom = raw.startswith(b'\xef\xbb\xbf')
    text = raw.decode('utf-8-sig')
    newline = '\r\n' if '\r\n' in text else '\n'
    kept = []
    for line in text.splitlines():
        cell = (next(csv.reader([line]), [''])[0] if kind == '.csv' and line else line)
        if not (cell.strip() and _key(cell) in keys):
            kept.append(line)
    body = newline.join(kept) + (newline if kept else '')
    _replace(path, (b'\xef\xbb\xbf' if bom else b'') + body.encode('utf-8'))


def change(path, word_list, words, values, now=None):
    """Change many words at once. values: any of {'anki': bool, 'source': str, 'note': str} (kept in the
    records), {'deleted': True} (taken out of the file, kept as deleted), {'deleted': False} (put back at the
    end of the file), {'forget': True} (a deleted word's record removed for good), {'default_source': str}."""
    if not path:
        raise ListError('Not kept: the app was started without a settings file.')
    if not word_list:
        raise ListError('No word list: choose its file in Settings')
    words = [' '.join(str(w or '').split()) for w in words or [] if str(w or '').strip()][:20000]
    keys = {_key(w) for w in words}
    with _lock:
        records = read_records(path, word_list)
        if 'default_source' in values:
            records['default_source'] = str(values['default_source'] or '')[:200]
        spelled = {_key(w): w for _, w in _file_words(word_list)}  # As the file writes them.
        in_file = set(spelled)
        if values.get('deleted') is True:
            _drop_from_file(word_list, keys & in_file)
        for word in words:
            key = _key(word)
            rec = records['words'].get(key) or {'word': spelled.get(key, word)}
            if values.get('forget'):
                if rec.get('deleted') and key not in in_file:
                    records['words'].pop(key, None)
                continue
            for field in FIELDS:
                if field in values:
                    rec[field] = bool(values[field]) if field == 'anki' else str(values[field] or '')[:500]
            if values.get('deleted') is True and key in in_file:
                rec['deleted'] = _now(now)
            elif values.get('deleted') is False and rec.get('deleted'):
                rec.pop('deleted', None)
            records['words'][key] = rec
        _write_records(path, word_list, records)
    if values.get('deleted') is False:
        for word in words:
            if _key(word) not in in_file:
                add_word(word_list, records['words'].get(_key(word), {}).get('word', word))


def export(table, words=None, kind='csv'):
    """(bytes, content type, file name) of the rows of table (only words, when given) as kind."""
    if kind not in EXPORT_TYPES:
        raise ListError('Export as csv, xlsx or txt')
    wanted = None if words is None else {_key(w) for w in words}
    rows = [r for r in table['rows'] if wanted is None or _key(r['word']) in wanted]
    stem = Path(table['file']).stem or 'words'
    if kind == 'txt':
        return '\r\n'.join(r['word'] for r in rows).encode('utf-8') + b'\r\n', 'text/plain', stem + '.txt'
    head = ['Word', 'Row', 'Added', 'Source', 'In Anki', 'Looked up', 'Note', 'Deleted']
    body = [[r['word'], r['row'] or '', r['added'].replace('T', ' '), r['source'], 'yes' if r['anki'] else 'no',
             r['looked'], r['note'], r['deleted'].replace('T', ' ')] for r in rows]
    if kind == 'csv':
        out = io.StringIO()
        csv.writer(out, lineterminator='\r\n').writerows([head] + body)
        return b'\xef\xbb\xbf' + out.getvalue().encode('utf-8'), 'text/csv', stem + '.csv'
    try:
        import openpyxl
    except ImportError as exc:
        raise ListError('Excel export needs openpyxl (pip install openpyxl): export as CSV instead') from exc
    book = openpyxl.Workbook()
    sheet = book.active
    sheet.title = 'Words'
    for line in [head] + body:
        sheet.append(line)
    out = io.BytesIO()
    book.save(out)
    return out.getvalue(), 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', stem + '.xlsx'
