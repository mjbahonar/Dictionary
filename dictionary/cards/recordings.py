"""Play buttons next to the UK / US pronunciations of Oxford, Cambridge and Fastdic cards.

The saved pages name each recording, and the database itself usually keeps the MP3 among the files
archived with the page (result_media, kind 'archive', joined to assets; the page's assets map {address:
file}). A recording is played from the database's audio folder when the source app saved it there (the
headword recording's name: oxford_uk_en_<word>_<hash>.mp3), else from the database. The old media/ folder
next to the databases is never read. Nothing is downloaded and nothing is written:
a recording that is in neither place gets no button. Only recordings of the word itself are used:
Oxford's wd attribute, Cambridge's headword of the part-of-speech header, Fastdic's own page.
"""
import json
from functools import lru_cache
from pathlib import Path
from urllib.parse import urljoin

from dictionary.cards.text import audio_filename, normalize_headword

SOURCES = ('oxford', 'cambridge', 'fastdic')
OXFORD_ACCENTS = {'us': 'phons_n_am', 'uk': 'phons_br'}


def _oxford(soup, word, accent):
    for block in soup.select(f'div.{OXFORD_ACCENTS[accent]}[wd]'):
        if normalize_headword(block['wd']) == word:
            sound = block.select_one('[data-src-mp3]')
            if sound and sound['data-src-mp3']:
                return sound['data-src-mp3']
    return ''


def _cambridge(soup, word, accent):
    for header in soup.select('.pos-header'):
        headword = header.select_one('.hw')
        if not headword or normalize_headword(headword.get_text(' ', strip=True)) != word:
            continue
        source = header.select_one(f'.{accent}.dpron-i source[type="audio/mpeg"][src]')
        if source and source['src']:
            return source['src']
    return ''


def _fastdic(soup, word, accent):
    """Fastdic's page is the word's own page: its headword recordings (not the example sentences')."""
    for span in soup.select(f'span.audio.js-audio[data-type="{accent}"][data-src]'):
        if not span.get('data-sentence'):
            return f'https://cdn.fastdic.com/c-en-audios/{accent}/mp3/{span["data-src"]}.mp3'
    return ''


FINDERS = {'oxford': _oxford, 'cambridge': _cambridge, 'fastdic': _fastdic}


def archived_recording(source, pages, word, accent):
    """The archive's file name of word's recording in accent named by the saved pages [(page, soup)], or ''."""
    wanted = normalize_headword(word)
    for page, soup in pages:
        found = FINDERS[source](soup, wanted, accent)
        if found:
            address = urljoin(str(page.get('url') or ''), found)
            assets = page.get('assets') or {}
            name = assets.get(address) or assets.get(found) or ''
            if name:
                return name
    return ''


@lru_cache(maxsize=8)
def _pages(documents):
    """The saved pages of a card, parsed: [(page, soup)]."""
    from bs4 import BeautifulSoup
    try:
        saved = json.loads(documents)
    except ValueError:
        return []
    return [(p, BeautifulSoup(p['html'], 'html.parser')) for p in saved or () if isinstance(p, dict) and p.get('html')]


@lru_cache(maxsize=1024)
def _archived(source, documents, word, accent):
    """archived_recording, kept in memory: reading the saved pages takes tenths of a second."""
    return archived_recording(source, _pages(documents), word, accent)


def is_mp3(head):
    """Whether the first bytes of a file are an MP3's (an ID3 tag or an MPEG frame)."""
    head = bytes(head or b'')
    return head.startswith(b'ID3') or (len(head) >= 2 and head[0] == 255 and head[1] & 224 == 224)


def plain_name(name):
    return bool(name) and name == Path(name).name and not name.startswith('.') and '/' not in name and '\\' not in name


def add_play_buttons(source, html, documents, word, audio_folder, archived, found=None):
    """html (an Oxford, Cambridge or Fastdic card) with a play button after each UK / US pronunciation whose
    recording is in audio_folder or kept in the database: archived(name) gives the first bytes of a
    recording packed in its sound_files or archived with the saved pages (or None), and is never asked for anything but a plain file name. The button and its <audio> are the ones Lexin's
    inflection tables use (lexin-form-play), so the page plays them alike. word: the word looked up, so
    its recordings keep the headword recording's name (a card may show it in other letter case). found: a
    dict that gets {accent: file name} of the first recordings of the word itself, for its play button."""
    if source not in SOURCES or 'dict-phon' not in (html or '') or audio_folder is None:
        return html
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html, 'html.parser')
    changed = False
    for head in soup.select('.dict-head'):
        headword = head.select_one('.dict-hw')
        if headword is None:
            continue
        shown = headword.get_text(' ', strip=True)
        name_word = word if word and normalize_headword(word) == normalize_headword(shown) else shown
        for phon in head.select('.dict-phon'):
            label = phon.find('b')
            accent = label.get_text(strip=True).lower() if label else ''
            if accent not in ('uk', 'us') or phon.select_one('.lexin-form-play'):
                continue
            name = audio_filename(name_word, f'{source}_{accent}', 'en')
            if not ((Path(audio_folder) / name).is_file() or (archived is not None and is_mp3(archived(name)))):
                name = _archived(source, documents if isinstance(documents, str) else json.dumps(documents),
                                 name_word, accent)
                if not (plain_name(name) and archived is not None and is_mp3(archived(name))):
                    continue
            button = soup.new_tag('button', type='button')
            button['class'] = ['lexin-form-play']
            button['aria-label'] = f'Pronunciation ({accent.upper()}): {shown}'
            button.string = '▶'
            audio = soup.new_tag('audio', preload='none', src=name)
            audio['class'] = ['lexin-form-audio']
            if found is not None and normalize_headword(shown) == normalize_headword(word or shown):
                found.setdefault(accent, name)
            phon.append(button)
            phon.append(audio)
            changed = True
    return str(soup) if changed else html
