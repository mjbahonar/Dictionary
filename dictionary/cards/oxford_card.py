"""Oxford Learner's Dictionary cards, rebuilt from the Oxford pages saved with a result (copied from the
source app's app/oxford_scraper.py without anything that goes online)."""
import re

from dictionary.cards.text import normalize_headword


def _text(node):
    return node.get_text(' ', strip=True) if node else ''


def entry_forms(entry):
    """(headword, forms) of an Oxford entry: the headword plus the verb forms, plural, comparative and
    superlative its header lists (run: ran, runs, running; child: children), and plurals given in its own
    senses (mouse: mice); not those of idioms or phrasal verbs. Forms are normalized."""
    if not entry:
        return '', set()
    top = entry.select_one(':scope > .top-container .webtop') or entry  # Header; a bare entry is its own.
    headword = _text(top.select_one('.headword'))
    forms = {headword}
    for cell in top.select('.verb_forms_table td.verb_form'):
        prefix = _text(cell.select_one('.vf_prefix'))
        value = _text(cell)
        value = value[len(prefix):] if prefix and value.startswith(prefix) else value
        forms.update(re.split(r'[,/]', value))
    forms.update(_text(form) for form in top.select('.inflections .inflected_form'))
    if top is not entry:  # Nouns may give the plural per meaning (mouse: plural mice; computer mouse: mice or mouses).
        for sense in main_senses(entry):
            forms.update(_text(form) for form in sense.select('.inflections .inflected_form'))
    return headword, {normalize_headword(form) for form in forms if normalize_headword(form)}


def main_senses(entry):
    """The entry's own senses, without idiom, phrasal verb and box senses."""
    return [s for s in entry.select('li.sense') if not s.find_parent(class_=['idioms', 'phrasal_verb', 'unbox'])]


VERB_FORMS = {'thirdps': 'he / she / it', 'past': 'past simple', 'pastpart': 'past participle', 'prespart': '-ing form'}


def _prose(node):
    """Text of a sentence without the spaces get_text puts before punctuation ("a candle ." -> "a candle.")."""
    return re.sub(r'\s+([.,!?;:)])', r'\1', re.sub(r'([(])\s+', r'\1', _text(node)))


def _level(node):
    """'A1' from Oxford 3000/5000 symbols such as <span class="ox3ksym_a1">, '' without one."""
    symbol = node.select_one('[class*="ksym_"]') if node else None
    match = re.search(r'ox[35]ksym_([abc][12])', ' '.join(symbol.get('class', []))) if symbol else None
    return match.group(1).upper() if match else ''


def _forms(top):
    """[(label, form)]: verb forms (past simple: ran) or inflections (comparative: lighter)."""
    found = []
    for row in top.select('.verb_forms_table tr.verb_form'):
        label = VERB_FORMS.get(row.get('form'))
        cell = row.select_one('td.verb_form')
        if not label or not cell:
            continue
        prefix = _text(cell.select_one('.vf_prefix'))
        value = _text(cell)
        found.append((label, value[len(prefix):].strip() if prefix and value.startswith(prefix) else value))
    for box in top.select('.inflections'):
        label = ''
        for node in box.children:
            if getattr(node, 'get', None) and 'inflected_form' in node.get('class', []):
                found.append((label.strip(' (),') or 'form', _text(node)))
                label = ''
            else:
                label += node.get_text(' ') if hasattr(node, 'get_text') else str(node)
    return found


def render_entry(word, soup, limit, headword=None):
    """One Oxford entry as a card: headword, part of speech (in its colour), level, UK/US pronunciation
    and verb forms or inflections, then the numbered senses under Oxford's sense-group headings, with
    grammar, labels and up to limit examples. Idioms, phrasal verbs and boxes are left out."""
    from dictionary.cards import card_parts as cp
    entry = soup.select_one('.entry')
    title = entry.select_one('.headword') if entry else None
    if not title or normalize_headword(title.get_text(' ', strip=True)) != normalize_headword(headword or word):
        raise ValueError('No exact Oxford headword')
    top = entry.select_one('.webtop') or entry
    pos = _text(top.select_one('.pos'))
    sounds = [(accent, _text(top.select_one(f':scope > .phonetics .{name} .phon')))
              for accent, name in (('UK', 'phons_br'), ('US', 'phons_n_am'))]
    level = _level(top.select_one(':scope > .symbols'))
    head_tags = [(level, 'cefr')] + [(_text(x), 'label') for x in top.select(':scope > .labels, :scope > .grammar')]
    pieces = ['<div class="dict-head"><div class="dict-hw-line">'
              f'<span class="dict-hw" dir="ltr">{cp.esc(title.get_text(" ", strip=True))}</span>'
              + (cp.pos_pill(pos, with_persian=False) if pos else '') + cp.tags(head_tags) + '</div>'
              + cp.phonetics(sounds) + cp.forms(_forms(top), label_dir='ltr') + '</div>']
    seen, heading, number = set(), None, 0
    # Main senses only: exclude idiom/related-entry definitions and site panels.
    for sense in entry.select('.sense'):
        if sense.find_parent(class_=['idioms', 'phrasal_verb', 'unbox']):
            continue
        definition = sense.select_one(':scope > .def, :scope > .sensetop .def')
        if not definition:
            continue
        text = definition.get_text(' ', strip=True)
        if not text or text in seen:
            continue
        seen.add(text)
        group = sense.find_parent(class_='shcut-g')
        title_node = group.select_one(':scope > .shcut') if group else None
        if title_node and title_node is not heading:
            heading = title_node
            pieces.append(f'<div class="dict-shcut">{cp.esc(_text(title_node))}</div>')
        number += 1
        items = [(sense.get('cefr', '').upper(), 'cefr')]
        for selector, kind in ((':scope > .grammar, :scope > .sensetop > .grammar', 'sub'),
                               (':scope > .labels, :scope > .sensetop > .labels', 'label'),
                               (':scope > .variants', 'sub'), (':scope > .cf', 'sub')):
            items += [(_prose(node), kind) for node in sense.select(selector)]
        examples = sense.find(class_='examples', recursive=False)
        lines = []
        for item in (examples.find_all('li', recursive=False) if examples else [])[:limit]:
            sentence = item.select_one('.x')
            if sentence:
                pattern = _text(item.select_one(':scope > .cf'))
                lines.append(cp.example(_prose(sentence), pattern=pattern))
        pieces.append(f'<div class="dict-sense"><span class="dict-num">{number}</span>' + cp.tags(items)
                      + f'<div class="dict-def">{cp.esc(_prose(definition))}</div>' + ''.join(lines) + '</div>')
    if not seen:
        raise ValueError('Oxford definitions not found (site may have changed)')
    pieces.append(_entry_extras(entry, limit))
    return f'<div class="{cp.CARD_MARK} {MARK} dict-oxford dict-group {cp.pos_class(pos)}">' + ''.join(pieces) + '</div>'


MARK = 'dict-ox2'  # Oxford cards with the entry's idioms and phrasal verbs (5.21.0).


def _entry_extras(entry, limit):
    """The entry's idioms (each with its meanings, labels and examples) and the phrasal verbs it links to,
    as parts after the meanings (card_parts.extra)."""
    from dictionary.cards import card_parts as cp
    rows = []
    for group in entry.select('.idioms .idm-g'):
        phrase = _text(group.select_one('.idm'))
        for sense in group.select('.sense'):
            definition = sense.select_one('.def')
            if not phrase or not definition:
                continue
            items = [(_prose(node), 'label') for node in sense.select(':scope > .labels, :scope > .sensetop > .labels')]
            examples = sense.find(class_='examples', recursive=False)
            lines = [cp.example(_prose(item.select_one('.x'))) for item in
                     (examples.find_all('li', recursive=False) if examples else [])[:min(limit, 2)] if item.select_one('.x')]
            rows.append('<div class="dict-sense">' + f'<b class="dict-cam-phrase">{cp.esc(phrase)}</b>' + cp.tags(items)
                        + f'<div class="dict-def">{cp.esc(_prose(definition))}</div>' + ''.join(lines) + '</div>')
    verbs = list(dict.fromkeys(_text(node) for node in entry.select('.phrasal_verb_links .xh') if _text(node)))
    chips = ''.join(f'<span class="dict-chip dict-syn">{cp.esc(v)}</span>' for v in verbs)
    return (cp.extra('idioms', ''.join(rows), 'Idioms')
            + (cp.extra('phrasal_verbs', f'<div class="dict-chips" dir="ltr">{chips}</div>', 'Phrasal verbs') if chips else ''))
