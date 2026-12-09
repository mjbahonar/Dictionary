"""Saved cards in today's design, rebuilt from the pages saved with them: Fastdic (dict-fd4), Cambridge
(dict-cam2) and Oxford (dict-ox2). Copied from the source app's app/sources.py (clean_html, block,
render_fastdic, fastdic_extras, restyle_card) without anything that goes online. Nothing is saved."""
from dataclasses import dataclass
import html
import json
import re

from bs4 import BeautifulSoup


@dataclass(frozen=True)
class SourceSpec:
    title: str
    languages: tuple = ()
    rtl: bool = False


# The source app's dictionaries (app/sources.py SOURCE_SPECS). ENGLISH: the ones this app shows.
SOURCE_SPECS = {
    'lexin': SourceSpec('Lexin · Norwegian–English', ('no', 'nb', 'nn')),
    'google_translate': SourceSpec('Google Translate'),
    'dict_com': SourceSpec('Dict.com', ('no', 'nb', 'en')),
    'fastdic': SourceSpec('Fastdic', ('en',), True),
    'faraazin': SourceSpec('Faraazin', ('en',), True),
    'b_amooz': SourceSpec('B-Amooz', ('en',), True),
    'dictionary_com': SourceSpec('Dictionary.com', ('en',)),
    'thesaurus': SourceSpec('Thesaurus.com', ('en',)),
    'google_dictionary': SourceSpec('Google Dictionary', ('en',)),
    'cambridge': SourceSpec('Cambridge Dictionary', ('en',)),
    'images': SourceSpec('Images'),
    'oxford': SourceSpec("Oxford Learner's Dictionary", ('en',)),
    'bokmalsordboka': SourceSpec('Bokmålsordboka', ('no', 'nb', 'nn')),
    'nynorskordboka': SourceSpec('Nynorskordboka', ('no', 'nb', 'nn')),
}
ENGLISH = tuple(name for name, spec in SOURCE_SPECS.items() if spec.languages == ('en',))


def clean_html(markup, extra_tags=(), extra_attributes=()):
    soup = BeautifulSoup(str(markup), 'html.parser')
    for tag in soup.select('script, style, iframe, svg, button, input, form, link, audio, mtab, .ex-tooltip'):
        tag.decompose()
    allowed = {'div', 'span', 'p', 'br', 'hr', 'b', 'strong', 'em', 'i', 'ul', 'ol', 'li',
               'dl', 'dt', 'dd', 'table', 'caption', 'thead', 'tbody', 'tr', 'td', 'th', 'h2', 'h3', 'h4', 'sup', 'sub', 'img', 'a'} | set(extra_tags)
    for tag in list(soup.find_all(True)):
        if tag.name == 'sense':
            tag.name = 'div'
            tag['class'] = ['dc-sense']
        if tag.name not in allowed:
            tag.unwrap()
            continue
        tag.attrs = {k: v for k, v in tag.attrs.items()
                     if k in {'class', 'lang', 'colspan', 'rowspan', 'src', 'alt', 'dir', 'href', *extra_attributes}}
        if tag.name == 'a' and not str(tag.get('href', '')).startswith(('https://', 'http://')):
            tag.unwrap()
            continue
        if re.search(r'url\s*\(|expression|@import|javascript:', str(tag.get('style', '')), re.I):
            tag.attrs.pop('style')  # Inline styles may set colors/fonts, never load resources.
        if tag.get('dir') not in ('ltr', 'rtl', 'auto'):
            tag.attrs.pop('dir', None)
        if tag.name == 'img':
            src = tag.get('src', '')
            if not src or '/' in src or '\\' in src or ':' in src:
                tag.decompose()
    return str(soup)


def block(name, content, rtl=None):
    content = clean_html(content)
    parsed = BeautifulSoup(content, 'html.parser')
    if not parsed.get_text(strip=True) and not parsed.find('img'):
        raise ValueError('No usable dictionary content received')
    direction = SOURCE_SPECS[name].rtl if rtl is None else rtl
    return (f'<div class="gt-container source-container" dir="{"rtl" if direction else "ltr"}">'
            f'<div class="gt-title">{html.escape(SOURCE_SPECS[name].title)}</div>'
            f'<hr class="gt-separator"><div class="source-content">{content}</div></div>')


def render_fastdic(soup, limit):
    """A Fastdic page as a card: headword, US/UK pronunciation and the word's other forms (ran, runs,
    plural, comparative ...), then the meanings grouped by part of speech, each group in its colour,
    with grammar, CEFR and subject tags and up to limit examples (English, then Persian)."""
    from collections import OrderedDict
    from dictionary.cards import card_parts as cp
    root = soup.select_one('section.results__container') or soup
    pieces = []
    header = root.select_one('header.results__header')
    if header:
        title = header.select_one('h1')
        accents = {'us': 'US', 'uk': 'UK'}
        sounds = []
        for span in header.select('.results__header--audios span.audio'):
            ipa = ' '.join(str(t) for t in span.find_all(string=True, recursive=False)).strip()
            sounds.append((accents.get(span.get('data-type'), span.get('data-type', '')), f'/{ipa}/' if ipa else ''))
        extra = [(item.select_one('p').get_text(' ', strip=True).rstrip(':') if item.select_one('p') else '',
                  item.select_one('strong').get_text(' ', strip=True) if item.select_one('strong') else '')
                 for item in header.select('.results__extra-item')]
        pieces.append('<div class="dict-head">'
                      + (f'<div class="dict-hw" dir="ltr">{cp.esc(title.get_text(" ", strip=True).lower())}</div>' if title else '')
                      + cp.phonetics(sounds) + cp.forms(extra) + '</div>')
    groups = OrderedDict()
    for meaning in root.select('.meaning'):
        definition = meaning.find('p', recursive=False)
        if not definition:
            continue
        labels = [span.get_text(' ', strip=True) for span in definition.find_all('span')]
        for span in definition.find_all('span'):
            span.extract()
        text = definition.get_text(' ', strip=True)
        if not text:
            continue
        parts = meaning.select('.pos .p')
        main = next((p for p in parts if cp.pos_class(p.get_text()) != 'pos-other'), parts[0] if parts else None)
        english = main.get_text(' ', strip=True).split(' - ')[0].strip() if main else ''
        persian = cp.POS_FA.get(english.lower()) or (main.get('data-tooltip', '').strip() if main else '') or 'دیگر'
        items = []
        for part in parts:
            words = part.get_text(' ', strip=True)
            if ' - ' in words:
                items.append((words.split(' - ', 1)[1], 'sub'))
            elif part is not main:
                items.append((words, 'sub'))
        countable = meaning.select_one('.pos .countable-uncountable')
        items += [(countable.get_text(' ', strip=True) if countable else '', 'sub')]
        register = meaning.select_one('.pos .formal-informal')  # formal, informal
        items += [(register.get_text(' ', strip=True) if register else '', 'label')]
        items += [(label, 'label ' + cp.PERSIAN) for label in labels]  # Subject labels are Persian (شیمی).
        cefr = meaning.select_one('.pos .cefr')
        items.append((cefr.get_text(' ', strip=True) if cefr else '', 'cefr'))
        examples = []
        for sentence in meaning.select('.result__sentences')[:limit]:
            lines = sentence.select('.sentence p')
            if lines:
                examples.append(cp.example(lines[0].get_text(' ', strip=True),
                                           lines[1].get_text(' ', strip=True) if len(lines) > 1 else ''))
        group = groups.setdefault(english.lower(), {'english': english, 'persian': persian, 'senses': []})
        note = meaning.select_one('.meaning-description')  # "British spelling: annexe"
        note = (f'<div class="dict-note {cp.PERSIAN}" dir="rtl">{cp.esc(note.get_text(" ", strip=True))}</div>'
                if note and note.get_text(strip=True) else '')
        group['senses'].append('<div class="dict-sense">' + cp.tags(items)
                               + f'<div class="dict-def {cp.PERSIAN}">{cp.esc(text)}</div>' + note + ''.join(examples) + '</div>')
    if not groups:
        raise ValueError('Fastdic definitions not found')
    extras = fastdic_extras(root)
    for group in groups.values():
        pieces.append(f'<div class="dict-group {cp.pos_class(group["english"])}">'
                      + f'<div class="dict-pos">{cp.pos_pill(group["english"], group["persian"])}</div>'
                      + ''.join(group['senses']) + '</div>')
    pieces.extend(cp.extra(part, extras[part]) for part, _ in cp.FASTDIC_PARTS if part in extras)
    return f'<div class="{cp.CARD_MARK} {cp.FASTDIC_MARK} dict-fastdic">' + ''.join(pieces) + '</div>'


def fastdic_extras(root):
    """Fastdic's other parts, {part: html} (card_parts.FASTDIC_PARTS): word family, English meanings (each
    meaning in English with its synonyms and antonyms), collocations, phrasal verbs and idioms."""
    from dictionary.cards import card_parts as cp
    rows = []
    for item in root.select('#synonyms-antonyms .result__synonyms_antonyms'):
        definition = item.select_one('.definition')
        pos = definition.select_one('.pos') if definition else None
        english = pos.get_text(' ', strip=True) if pos else ''
        if pos:
            pos.extract()
        meaning = definition.get_text(' ', strip=True) if definition else ''
        lists = []
        for block in item.select('.synonyms_antonyms'):
            kind = 'ant' if 'synonyms_antonyms--antonyms' in (block.get('class') or []) else 'syn'
            label = block.select_one('.synonyms_antonyms--title')
            words = [w.get_text(' ', strip=True) for w in block.select('.synonyms_antonyms--content > span')]
            lists.append(cp.chips(label.get_text(' ', strip=True).rstrip(':') if label else
                                  ('Antonyms' if kind == 'ant' else 'Synonyms'), words[:cp.SYNONYMS_SHOWN], kind))
        if meaning or any(lists):
            rows.append(f'<div class="dict-syn-row {cp.pos_class(english)}" dir="ltr">'
                        + (f'<div class="dict-syn-head"><span class="dict-num">{len(rows) + 1}</span>'
                           + (f'<span class="dict-tag dict-sub">{cp.esc(english)}</span> ' if english else '')
                           + f'<span class="dict-syn-def">{cp.esc(meaning)}</span></div>' if meaning or english else '')
                        + ''.join(lists) + '</div>')
    title = root.select_one('header.results__header h1')
    current = title.get_text(' ', strip=True) if title else ''
    families = []
    for item in root.select('#word-family .result__word-family'):
        pos = item.select_one('.pos')
        families.append(cp.family(pos.get_text(' ', strip=True).split(' - ')[0] if pos else '',
                                  [w.get_text(' ', strip=True) for w in item.select('a, strong')], current))
    parts = {'word_family': ''.join(families), 'english': ''.join(rows)}
    for part, section in (('collocations', 'collocations'), ('phrasal_verbs', 'phrasal-verbs'), ('idioms', 'idioms')):
        parts[part] = ''.join(cp.phrase(p.select_one('.english').get_text(' ', strip=True),
                                        [m.get_text(' ', strip=True) for m in p.select('.persian')])
                              for p in root.select(f'#{section} .results__english-idioms') if p.select_one('.english'))
    return parts


RESTYLED_SOURCES = ('fastdic', 'oxford', 'cambridge')
LEADING_NOTES = re.compile(r'<div class="lexin-form-note">.*?</div>', re.S)


def restyle_card(source, key, content, documents):
    """A saved Fastdic, Oxford or Cambridge result in today's card design, rebuilt from the pages saved with it
    (no lookup; a Cambridge card saved without its page is restyled from its own meanings). content unchanged when it already has the design or is not found; None when it cannot
    be rebuilt from its pages (the old card is then kept, or a lookup made for an offline answer)."""
    from dictionary.cards.card_parts import CARD_MARK, FASTDIC_MARK
    if source == 'cambridge':
        from dictionary.cards.cambridge_card import MARK, render_cambridge, render_saved
        if not content or MARK in content:
            return content
        try:
            limit = json.loads(key)[3].get('examples_per_definition', 3)
        except (ValueError, IndexError, TypeError, AttributeError):
            limit = 3
        page = next((d['html'] for d in documents or [] if isinstance(d, dict) and 'entry-body' in d.get('html', '')), None)
        try:
            card = render_cambridge(BeautifulSoup(page, 'html.parser'), limit) if page else render_saved(content)
        except Exception:
            card = None
        return block(source, card) if card else content
    if (source not in RESTYLED_SOURCES or not content
            or CARD_MARK in content and not (source == 'oxford' and ('dict-pos-fa' in content or 'dict-ox2' not in content))
            and not (source == 'fastdic' and FASTDIC_MARK not in content)):
        return content  # Rebuilt: an Oxford card with a Persian label (before 5.18.0) or without idioms (5.21.0), a Fastdic card without
        # English meanings at the top, collocations, idioms and marked Persian (before 5.20.0).
    if any(isinstance(d, dict) and d.get('offline_forms') for d in documents or []):
        return None  # Built from saved words: built again from their rebuilt results.
    try:
        limit = json.loads(key)[3].get('examples_per_definition', 3)
    except (ValueError, IndexError, TypeError, AttributeError):
        limit = 3
    notes = ''.join(LEADING_NOTES.findall(content))
    pages = [d['html'] for d in documents or [] if isinstance(d, dict) and d.get('html')]
    try:
        if source == 'fastdic':
            page = next((p for p in pages if 'results__container' in p), None)
            return block(source, notes + render_fastdic(BeautifulSoup(page, 'html.parser'), limit)) if page else None
        from dictionary.cards.oxford_card import main_senses, render_entry, entry_forms
        pieces = []
        for page in pages:
            soup = BeautifulSoup(page, 'html.parser')
            entry = soup.select_one('.entry')
            if not entry or not any(s.select_one(':scope > .def, :scope > .sensetop .def') for s in main_senses(entry)):
                continue  # "went": only "past tense of go".
            rendered = '<div class="oxford-entry">' + render_entry('', soup, limit, entry_forms(entry)[0]) + '</div>'
            if rendered not in pieces:
                pieces.append(rendered)
        return block(source, notes + ''.join(pieces)) if pieces else None
    except Exception:
        return None
