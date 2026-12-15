"""Lexin entries as saved by the source app (app/lexin_scraper.py, app/dictionary_cache.py): zlib-packed
entry HTML, search marks to drop, and the "gikk → gå" note above an entry found through a form."""
import html
import re
import zlib

LEXIN_TRANSLATIONS = {'english': 'en', 'persian': 'fa', 'ukrainian': 'uk'}  # Lexin's languages: search index codes.
TAG = re.compile(r'<[^>]+>')
SEARCH_MARK = re.compile(r'<span class="(?:highlight|vFact[^"]*)">((?:(?!<span\b|</span>).)*)</span>', re.S)
ROW_MARK = re.compile(r'class="([^"]*\bg-row-\d+[^"]*)"')
BASE_FORM = re.compile(r'<span class="grunnform">(.*?)</span>', re.S)
FORM_NOTE = re.compile(r'<div class="lexin-form-note">.*?<b>(.*?)</b></div>', re.S)


def unpack(blob):
    return zlib.decompress(blob).decode('utf-8')


def translation(variant):
    """'english' for bokmal / nynorsk, 'persian' for bokmal-persian ..."""
    return variant.partition('-')[2] or 'english'


def visible_text(markup):
    """The text a card shows, with spacing normalized: entries with the same text are one meaning."""
    return ' '.join(html.unescape(TAG.sub(' ', markup)).split())


def _drop_row_marks(match):
    kept = [name for name in match.group(1).split() if not re.fullmatch(r'g-row-\d+', name)]
    return f'class="{" ".join(kept)}"'


def clean_entry(entry_html):
    """The entry without Lexin's search marks."""
    previous = None
    while previous != entry_html:
        previous, entry_html = entry_html, SEARCH_MARK.sub(r'\1', entry_html)
    return ROW_MARK.sub(_drop_row_marks, entry_html)


def spellings(entry_html):
    """The word as the entry itself writes it, each spelling it gives: "heime" and "hjemme" in one entry."""
    return [visible_text(match) for match in BASE_FORM.findall(entry_html)]


def form_note(word, base):
    """Short line above an entry found through an inflected form, e.g. "gikk → gå"."""
    return ('<div class="lexin-form-note">' + html.escape(str(word)) + ' → <b>' + html.escape(base)
            + '</b></div>')


def merge_form_notes(content):
    """One "var → være" line per base word, its entries under it."""
    parts = FORM_NOTE.split(content or '')
    if len(parts) < 5:
        return content
    groups = {}
    for i in range(1, len(parts), 2):
        groups.setdefault(html.unescape(parts[i]).strip().casefold(), []).append(i)
    if all(len(indices) == 1 for indices in groups.values()):
        return content
    notes = [match.group(0) for match in FORM_NOTE.finditer(content)]
    out = [parts[0]]
    for indices in groups.values():
        out.append(notes[(indices[0] - 1) // 2])
        out.extend(parts[i + 1] for i in indices)
    return ''.join(out)
