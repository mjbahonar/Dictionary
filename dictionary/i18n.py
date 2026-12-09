"""Interface text: English here, Persian in strings_fa.py. Missing Persian keys fall back to English."""

DEFAULT_LANGUAGE = 'en'

STRINGS = {
    'en': {
        '_meta': {'name': 'English', 'dir': 'ltr', 'flag': 'us'},
        'app.title': 'Dictionary',
        'app.subtitle': 'Offline',
        'app.databases': 'Databases folder',
        'app.audio': 'Recordings folder',
        'tab.dictionary': 'Dictionary',
        'tab.dictionary.desc': 'Look a word up in the saved dictionaries. Everything comes from the databases; nothing is looked up online.',
        'dict.title': 'Look up a word',
        'dict.placeholder': 'Type a word, e.g. book or never',
        'dict.search': 'Look up',
        'dict.help': 'Words are answered from the saved dictionaries only (Lexin, Fastdic, Cambridge, Oxford …). A word that was never saved is not looked up. Type a word to find headwords, idioms and examples, or Persian to find the words that mean it.',
        'dict.search_in': 'Dictionary to search',
        'dict.all_dictionaries': 'All dictionaries',
        'dict.saved_dictionaries': 'Saved in the chosen databases',
        'dict.searching': 'Looking up "{word}"…',
        'dict.saved': 'Saved',
        'dict.nothing': 'No saved dictionary has "{word}".',
        'dict.look_up': 'Look up {word}',
        'dict.also_form': 'Also a form of',
        'dict.play': 'Play the pronunciation',
        'dict.copy': 'Copy the word',
        'dict.copied': 'Copied',
        'dict.recent': 'Recent',
        'dict.clear_recent': 'Clear',
        'dict.welcome_title': 'Look up any word',
        'dict.searching_meanings': 'Searching the saved meanings for "{word}"…',
        'dict.meanings_title': 'Words whose meaning has "{word}"',
        'dict.meanings_hint': 'Searched in the meanings, idioms and examples saved in the chosen dictionary and databases.',
        'dict.no_hits': 'Nothing saved has "{word}".',
        'dict.found_inside': 'Found inside saved entries',
        'dict.not_headword': '"{word}" is not a headword, but the saved entries below have it.',
        'dict.toc': 'On this page',
        'dict.toc_elsewhere': 'Also appears in',
        'dict.toc_top': 'Back to top',
        'dict.also_in': 'Also appears in {count} other places in the saved entries',
        'dict.show_more': 'Show {count} more',
        'dict.more_hits': '{count} more not listed: type more words to narrow the search.',
        'dict.open_card': 'Open the whole entry',
        'dict.back_to_results': '← Back to the results',
        'dict.from_database': 'Database: {name}',
        'dict.no_index': 'No search index in {names} yet, so only headwords are searched there. The index is built by Anki Card Generator.',
        'dict.no_databases': 'No databases (*.sqlite3) in {folder}. Set "databases" in settings.toml.',
        'dict.section.head': 'Headwords containing it',
        'dict.section.main': 'Words whose main meaning has it',
        'dict.section.meaning': 'Words whose other meanings have it',
        'dict.section.phrase': 'Idioms and phrases with it',
        'dict.section.example': 'Examples with it',
        'dict.database_toggle': 'Include or leave out this database',
        'dict.search_databases': 'Search in',
        'dict.all_lexin': 'Lexin in every language',
        'option.english': 'English',
        'option.persian': 'Persian',
        'option.ukrainian': 'Ukrainian',
        'source.lexin': 'Lexin',
        'source.bokmalsordboka': 'Bokmålsordboka',
        'source.nynorskordboka': 'Nynorskordboka',
        'source.google_translate': 'Google Translate',
        'source.dict_com': 'Dict.com',
        'source.images': 'Images',
        'source.fastdic': 'Fastdic',
        'source.faraazin': 'Faraazin',
        'source.b_amooz': 'B-Amooz',
        'source.dictionary_com': 'Dictionary.com',
        'source.thesaurus': 'Thesaurus.com',
        'source.google_dictionary': 'Google Dictionary',
        'source.cambridge': 'Cambridge',
        'source.oxford': 'Oxford',
        'dict.clear': 'Clear',
        'theme.label': 'Theme',
        'theme.modern': 'Modern',
        'theme.paper': 'Paper',
        'theme.forest': 'Forest',
        'theme.isfahan': 'Isfahan',
        'theme.bold': 'Bold',
        'theme.persia': 'Iran',
        'theme.norway': 'Norway',
        'settings.open': 'Settings',
        'settings.title': 'Settings',
        'settings.desc': 'Saved in {file}. Only this file is written; the databases are only read.',
        'settings.databases': 'Databases folder',
        'settings.databases_help': 'Every *.sqlite3 in it is read; *.before-* backups are skipped.',
        'settings.audio': 'Recordings folder',
        'settings.audio_help': "Each database's recordings are in a subfolder named after it, e.g. Audio/dictionaries-English.",
        'settings.accent': 'English recording',
        'settings.browse': 'Browse…',
        'settings.save': 'Save',
        'settings.cancel': 'Close',
        'settings.saved': 'Saved.',
        'settings.found': 'Databases found: {names}',
        'settings.none': 'No databases found in this folder.',
        'error.network': 'The dictionary server is not responding. Is its window still open?',
        'error.token': 'Open the page with the link printed by: python main.py',
        'language.label': 'Interface language',
    },
}

from dictionary.strings_fa import FA  # noqa: E402

STRINGS['fa'] = FA


def strings(language=None):
    """English merged with the requested language, so untranslated keys still show text."""
    merged = dict(STRINGS[DEFAULT_LANGUAGE])
    if language and language in STRINGS and language != DEFAULT_LANGUAGE:
        merged.update(STRINGS[language])
    return merged


def languages():
    return [{'code': code, 'name': data['_meta']['name'], 'dir': data['_meta']['dir'],
             'flag': data['_meta'].get('flag', '')} for code, data in STRINGS.items()]
