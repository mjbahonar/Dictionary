# Dictionary: offline Norwegian and English dictionary

An offline dictionary for Norwegian and English (Lexin, Oxford, Cambridge, Fastdic) that reads the databases saved by [Anki Card Generator](https://github.com/mjbahonar/Anki-Card-Generator)
(Meaning-Ankidroid). It is that app's Dictionary page on its own: every dictionary saved in the databases
(Lexin in each of its languages, Fastdic, Cambridge, Oxford …) is shown, as listed in the databases.

It only reads the databases. A word that was never saved is not looked up: nothing goes online, and no
search index or backup is made. The only files it writes are its settings file, the search history
(`history.json` next to it) and the word list you choose (see below).

## Start

```
pip install -r requirements.txt
python main.py
```

The page opens in the browser. Keep the window open while you use it; Ctrl+C closes it.
Options: `--settings other.toml`, `--port 8765`, `--no-browser`.

## Settings (`settings.toml`)

The folders can also be chosen on the page: **Settings**, with **Browse…** for the computer's own folder
dialog. Saving writes only `settings.toml`.

| Key | Default | What it is |
| --- | --- | --- |
| `databases` | `C:/Anki-Card-Generator/Cache` | Folder whose `*.sqlite3` files are read; `*.before-*` backups are skipped |
| `audio` | `C:/Anki-Card-Generator/Audio` | Recordings: each database's are in `<audio>/<database file name without .sqlite3>` |
| `english_accent` | `us` | Which Fastdic recording is played first (`us` or `uk`) |
| `port` | `0` | Port of the local page (0: any free one) |
| `open_browser` | `true` | Open the page at start |
| `word_list` | `""` | The word list: **Add to list** puts a word at its end (`.xlsx`, `.csv` or `.txt`; empty for none) |

Relative paths start from the settings file's folder. Anki's `collection.media` is never used. A recording
that is not in the audio folder (Oxford's and Cambridge's UK / US, Lexin's table sounds) is read from the
database itself, where the source app keeps the files archived with each saved page; the old `media/` folder
next to the databases is not read.

Recordings can also be kept inside each database (its `sound_files` table, filled by Meaning-Ankidroid's
`python main.py --pack-audio` and by its later runs). A recording is played from the audio folder when it is
there, else from the database. So once `--pack-audio` has run, copying only the `.sqlite3` files (to another
computer or a phone) is enough: the play buttons and the word's recording work without `Audio/<database>`.
A database without that table still works, from the audio folder.

## What the page does

- Type a word: one card per dictionary (each Lexin language apart), the newest copy saved in the chosen
  databases, in today's card design (Fastdic, Cambridge and Oxford cards are rebuilt from the pages saved
  with them, Lexin cards from the saved entries, without saving anything), and the headword's recording.
  Lexin's table sounds are played from the audio folder or, when missing there, from the database itself.
- Full-text search in everything saved: headwords, idioms and phrases, examples and meanings. Type
  Persian (کتاب) to find the words that mean it. Hits are grouped, with Show more, and open the
  whole entry with the matching line marked; Back returns to the results.
- Database chips choose which databases are read; the picker, filled from the databases, chooses one
  dictionary (or Lexin in every language).
- On a wide window a contents list on the left jumps to each dictionary and part of speech.
- **Add to list** (the + next to the word, or right-click any word): the word goes at the end of the word
  list chosen in Settings: a new row in column A of an Excel file's first sheet (needs `openpyxl`), or a new
  line of a `.csv` or `.txt` file. The file is made if it is missing; a word already in it is not added
  again. Excel must not have the file open at that moment.
- Right-click any word on the page (in a card, a search hit, the history …), or a selection: **Look up**,
  **Add to list** or **Copy** it. Shift + right-click gives the browser's own menu.
- **History**: every word looked up, newest first, with how often and when; filter it, look a word up
  again, add it to the list, remove it. Kept in `history.json` next to the settings file, so closing the
  window or the app does not lose it.
- **Word list** page: every word of the list file in a table: when it was added (automatic), its source
  (type one for new words, e.g. the book you are reading), whether it is in Anki, how often it was looked
  up, a note, and deleted words. Pick rows with their boxes (Shift + click: a range) and mark them in Anki
  or not, set their source, delete them (taken out of the file, kept on the page to be put back) or remove
  them for good. Sort by any column, filter, export the picked or shown rows as Excel, CSV or TXT. The
  list file stays one word a line; the rest is kept in `wordlist.json` next to the settings file.
- A Norwegian compound that no dictionary has is split into the words it is made of, which Lexin has
  (sykkelveien → sykkel + vei, barnehagen → barn + e + hage, busstopp → buss + stopp); click a word to
  look it up.
- A Norwegian word looked up in another form than its own says which form it is, in English or Persian:
  "gleder is the plural indefinite form of glede (flertall ubestemt form)".
- English and Persian interface, and fourteen themes (in the settings panel; the theme and the language are kept in `page.json` next to the settings file, so the next
  start has them): **Modern** follows
  the computer's light or dark mode; **Calm** soft greys with one sage green and muted word-class colours, flat, light or dark
  as the computer is set; **Paper** a printed dictionary; **Forest** deep green, always dark;
  **Bold** black borders and yellow; **Retro** an amber monitor (always dark); **Lord of the Rings** a dark night with gold light, drifting
  embers and a glowing gold ring (with the fonts Aniron and Middleearth when they are put in `fonts/`:
  they are for personal use only, so they are not in the repository);
  **Old Newspaper** a broadsheet of the 1800s on aged newsprint, light or dark as the computer is set
  (with Canterbury, VictorianText and Victorian Initials when put in `fonts/`, and Persian in Mashin Tahrir,
  personal-use too); **Monsters, Inc.** a cheerful monster factory: blue fur, a blinking green eye, hazard
  stripes, a closet door whose lamp lights while a recording plays, light or dark (English words in the
  Monsters Inc font when put in `fonts/`, Persian in Vazirmatn); **Notebook** a spiral notebook on a wooden
  desk, written in ballpoint: lined paper, a red margin line, red boxes and circles drawn by hand, a yellow
  highlighter, sticky notes; white paper by day, a dark notebook in white gel pen at night (English in Windows'
  own Ink Free and Segoe Print, Persian in IR Dast Nevis when put in `fonts/`); and four in the style of other systems: **Ubuntu** (aubergine and orange; light or dark, as the computer is set), **Windows XP** (blue title bars,
  beige windows), **macOS** (windows with three coloured buttons; light or dark, as the computer is set) and
  **iOS** (grouped white cells on system grey, a large title, capsule buttons; light or dark, as the computer
  is set). Persian text is shown in Vazirmatn, except where a theme above names another font. All
  have the same layout: a narrow rail of buttons, a settings panel whose sections fold, and the work area; on a
  phone the rail is a bar at the bottom and the panel slides in.

A database without a search index (made by Anki Card Generator) is searched by headword only, and the page
says so.
A database that Anki Card Generator is writing to for more than two seconds is skipped for that search,
and the page says so; the other databases still answer.

## Safe next to Anki Card Generator

Anki Card Generator keeps writing to these files while it runs. Every database is opened with
`?mode=ro` and `PRAGMA query_only`, in autocommit mode, with short queries, and closed at the end of each
request, so its writes never wait for long.

## Tests

```
python -m unittest
```

The tests build small databases in a temp folder; they never open the real ones.

## Credits

Card code and styles come from Anki Card Generator (MIT). Vazirmatn font: SIL Open Font License
(`fonts/OFL-Vazirmatn.txt`).
