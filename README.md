<p align="center">
  <img src="docs/social-preview.png" alt="Dictionary: every word you saved, offline, instant and private" width="100%">
</p>

<h1 align="center">Dictionary</h1>

<p align="center">
  <b>A fast, private, offline dictionary app that runs on your own computer.</b><br>
  Look up every word you saved, with audio, inflection tables, full-text search and 14 themes.<br>
  No account, no tracking, no internet needed.
</p>

<p align="center">
  <a href="https://github.com/mjbahonar/Dictionary/releases/latest"><img alt="Latest release" src="https://img.shields.io/github/v/release/mjbahonar/Dictionary?color=10b981"></a>
  <img alt="Python 3.11+" src="https://img.shields.io/badge/python-3.11%2B-0f766e">
  <img alt="Works offline" src="https://img.shields.io/badge/works-offline-065f46">
  <a href="LICENSE"><img alt="MIT License" src="https://img.shields.io/badge/license-MIT-f59e0b"></a>
</p>

---

**Dictionary** is a local web app for looking words up in dictionaries saved on your computer. It reads the
SQLite databases built by [Anki Card Generator](https://github.com/mjbahonar/Anki-Card-Generator):
Lexin (in each of its languages), Oxford, Cambridge, Fastdic and more. It shows every saved entry as a clean,
readable card. Everything happens on your machine: nothing is sent online, and the databases are only read,
never changed.

## Contents

- [Features](#features)
- [Quick start](#quick-start)
- [Configuration](#configuration)
- [Themes](#themes)
- [Privacy and safety](#privacy-and-safety)
- [Requests and shared decks](#requests-and-shared-decks)
- [Running the tests](#running-the-tests)
- [License and credits](#license-and-credits)

## Features

### Look up
- **One card per dictionary.** Each card shows the newest saved copy of the word in a modern card design,
  with the headword's recording and a play button for every form in an inflection table.
- **Full-text search** across everything you saved: headwords, idioms, phrases, examples and meanings.
  Search in a translation language (for example Persian) to find the words that mean it.
- **A contents list** on wide screens jumps to each dictionary and part of speech.
- **Pick your sources.** Choose which databases are read and which dictionary is shown, or show them all.

### Understand word forms
- **Says which form a word is.** An inflected form gets a sentence, in English or Persian, such as:
  *gleder is the plural indefinite form of glede (flertall ubestemt form)*.
- **Lists everything a word can be.** *lyst* is a noun itself, the neuter of *lys* and the past
  participle of *å lyse*. Click a line to go to that entry, and click ↑ to come back.
- **Splits compound words** that no dictionary has into the words they are made of
  (*sykkelveien → sykkel + vei*). Click a part to look it up.
- **Finds words by their other spellings** (*hjemme / heime*).

### Keep track of words
- **Word list.** Add any word with one click or a right-click. The word goes to the end of an
  `.xlsx`, `.csv` or `.txt` file you choose, ready for making flashcards.
- **Word list page.** See every word in a table, newest on top, with the date added, its source, whether it is in Anki,
  how often you looked it up, and a note. Sort, filter, edit in bulk, delete or restore words, and export
  to Excel, CSV or TXT.
- **History.** Every lookup is kept, newest first, with counts and dates. It survives restarts.
- **Right-click any word** on the page to look it up, add it to the list or copy it.

### Make it yours
- **English and Persian interface**, right-to-left where needed.
- **14 themes**, light and dark. The theme and language you pick are kept for the next start.
- **Works on a phone, too.** On a narrow screen the side rail becomes a bottom bar.

## Quick start

You need Python 3.11 or newer and one or more databases made by Anki Card Generator. The first start installs
the packages in `requirements.txt` by itself.

```bash
git clone https://github.com/mjbahonar/Dictionary.git
cd Dictionary
python main.py
```

The page opens in your browser. While there is no database yet it opens with **Settings**, where you choose
your folders or download into them. Keep the terminal window open while you use it, and press **Ctrl+C** to
stop. On Windows you can also double-click `GUI.bat`.

**Start menu, desktop and taskbar (Windows).** Under **Settings > Start and icon**, tick where you want the
**Dictionary** icon; untick it to take the icon away. (`Add to Start menu.bat` does the same for the Start menu and
this folder.) To keep it on the taskbar, find Dictionary
in the Start menu, right-click it and choose **Pin to taskbar**. The console window starts minimized; close it
to close the dictionary. If you move the folder, untick
and tick it again.

| Option | What it does |
| --- | --- |
| `--settings other.toml` | Use another settings file |
| `--port 8765` | Serve the page on this port |
| `--no-browser` | Do not open the browser at start |

## Configuration

Everything can be set on the page under **Settings**. For each thing the program uses you can either point to
what you already have (**Browse…** opens your computer's own folder dialog) or download it:

| What | Folder you have | Download |
| --- | --- | --- |
| Dictionary databases | `databases` | From your own link to a `.sqlite3` file or a `.zip` of them |
| Recordings | `audio` | From your own link to a `.zip` with a folder for each database |
| Theme fonts | `fonts` | From your own link to a font file or a `.zip` |
| Python packages | `packages` (`.whl` files) | From the internet, with **Install** or at the first start |

The links must lead to the file itself. The program has no links of its own, because the dictionaries and some
fonts belong to their publishers. A file you already have is never replaced.

 The settings are saved to `settings.toml` next to `main.py`. The file is made on your
computer and is not part of the repository; until then, the folders `Cache` and `Audio` next to it are used:

| Key | What it is |
| --- | --- |
| `databases` | The folder of dictionary databases. Every `*.sqlite3` file in it is read; `*.before-*` backups are skipped. |
| `audio` | The folder of recordings: `<audio>/<database name without .sqlite3>`. |
| `english_accent` | Which recording plays first: `us` or `uk`. |
| `port` | The port of the local page (`0` picks any free port). |
| `open_browser` | Whether to open the page at start. |
| `word_list` | The file that **Add to list** writes to (`.xlsx`, `.csv` or `.txt`; empty for none). |
| `databases_url`, `audio_url`, `fonts_url` | The download links, `http` or `https`; several with a space between them. |
| `fonts` | The folder of extra theme fonts (empty: `fonts/` next to `main.py`). |
| `packages` | A folder of downloaded Python packages to install from without internet (empty: download them). |

Relative paths start from the folder of the settings file. If a recording is not in the audio folder, it
is played from the database itself. A database packed with its recordings (Anki Card Generator's
`--pack-audio`) is therefore enough on its own: copy the `.sqlite3` files to another computer and
everything still plays.

The only files the app writes are `settings.toml`, `history.json`, `wordlist.json`, `page.json` (theme and
language), `spellings.json` (second spellings found in Lexin, so that the next start is quick), the word list file you choose, and what you download into your folders.

## Themes

| Theme | Look |
| --- | --- |
| **Modern** | Clean and neutral; follows your system's light or dark mode |
| **Calm** | Soft greys with one sage green; flat and easy on the eyes |
| **Paper** | A printed dictionary |
| **Forest** | Deep green, always dark |
| **Bold** | Black outlines and bright yellow |
| **Retro** | An amber terminal |
| **Lord of the Rings** | A night sky with gold light and drifting embers |
| **Old Newspaper** | A 19th-century broadsheet on aged newsprint |
| **Monsters, Inc.** | Blue fur, hazard stripes and a closet door that lights up while audio plays |
| **Notebook** | Ballpoint on lined paper, with highlighter and sticky notes |
| **Ubuntu**, **Windows XP**, **macOS**, **iOS** | The look of each system |

Every theme uses the same layout: a narrow rail, a settings panel with folding sections, and the work area.
Some themes can use extra display fonts if you put them in `fonts/`
(or in the folder chosen in Settings). Those fonts are for personal use only,
so they are not included. Persian text uses [Vazirmatn](https://github.com/rastikerdar/vazirmatn), which is
included.

## Privacy and safety

- **Offline.** Words that were never saved are not looked up online, and there are no analytics. The program goes
  online only to install missing packages at the start, or when you press **Download** or **Install**.
- **Read-only.** Every database is opened with `?mode=ro` and `PRAGMA query_only`, using short queries and
  closing each connection after the request. Anki Card Generator can keep writing to the same files while
  you browse.
- **Local only.** The page is served on `127.0.0.1` and protected by a random token for each session.
- **Graceful when busy.** A database that is being written to is skipped for that search, and the page
  says so. A database without a search index is searched by headword only.

## Requests and shared decks

- **Want another language or dictionary?** [Open an issue](https://github.com/mjbahonar/Dictionary/issues/new) with the language or the dictionary's address.
- **Made an Anki deck with [Anki Card Generator](https://github.com/mjbahonar/Anki-Card-Generator)?** If you
  would like to share it, [open an issue there](https://github.com/mjbahonar/Anki-Card-Generator/issues/new) with the
  deck, and we can add it to the ready-made decks.

## Running the tests

```bash
python -m unittest
```

The tests build small databases in a temporary folder and never touch your real ones.

## License and credits

Released under the [MIT License](LICENSE).

The card code and styles come from [Anki Card Generator](https://github.com/mjbahonar/Anki-Card-Generator)
(MIT). The Vazirmatn font is under the SIL Open Font License (`fonts/OFL-Vazirmatn.txt`). The dictionary
content belongs to its publishers and is not included in this repository.
