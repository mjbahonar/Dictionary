"""Small text helpers shared with the source app (app/lexin_scraper.py)."""
import hashlib
import re
import unicodedata


def normalize_headword(text):
    return ' '.join(unicodedata.normalize('NFC', text).replace('|', '').split()).casefold()


def audio_filename(word, provider, language='en'):
    """The name the source app gives a recording: <provider>_<language>_<word>_<hash>.mp3."""
    stem = re.sub(r'[^\w-]', '_', str(word), flags=re.UNICODE).strip('_')[:80] or 'word'
    digest = hashlib.sha256(str(word).encode('utf-8')).hexdigest()[:10]
    return f'{provider}_{language}_{stem}_{digest}.mp3'
