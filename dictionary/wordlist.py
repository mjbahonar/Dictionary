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
    """{word in lower case: its row or line} of the words already in the list ({} for none or no file),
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
                        words.setdefault(value.strip().casefold(), number)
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
                words.setdefault(cell.strip().casefold(), number)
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
