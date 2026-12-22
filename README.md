# Whose Hands

A daily guessing game for historic recordings. Every day you hear a random moment from a piano roll or a 78 record made between 1900 and 1925, and you guess who's performing, the piece and the year. A Practice tab gives you as many extra puzzles as you like, a Score tab shows a few bars of sheet music to name, and a Library tab lists every recording, searchable, with downloads.

Play it at https://whosehands.github.io

## How a round works

- You guess the performers, the piece and the year together, in one form. The clip starts at 2 seconds. Right answers keep it as it is; each miss plays more (up to 24 seconds) and earns a hint. You choose whether each hint is about the performer, the piece or the year.
- The sooner you get each answer, the more it's worth: performers up to 5, piece up to 3, year up to 2 (within 2 years counts; a wrong year tells you "earlier" or "later").
- Naming only the right composer earns 1 point for the piece, but not after you've opened the hint that names the composer.
- Every puzzle plays a random part of the piece, so a recording can come back later with a different section.
- The year counts as solved only when it's exact. Every year guess earns points by how close it is (half a point less per year off) and how early it came; the best guess counts. There's no earlier/later hint.
- Clues work like quiz bowl: each kind (performer, piece, year) starts with obscure, specific facts and gets more obvious. They're all about music: teachers, pupils, conservatories, where people lived and worked, relatives and partners who were musicians themselves (or married a composer), premieres, librettists, what else happened in music that year. Clues about what you already know are skipped.
- Pieces that belong to a published set (Chopin's Études, Op. 10; Brahms's Intermezzi, Op. 117): name the set first, then pick which piece from a second list. The right set alone is worth 2 points.
- After a round you can download the whole recording. Rolls are rendered in the browser on the same piano as the game (320 kbps MP3 or 24-bit WAV), or as the original MIDI.

## Guess the Score

A few bars of a score; name the piece. Each miss shows more of the score and a clue (no sound). Scores are engraved in the browser with [Verovio](https://www.verovio.org) (LGPL-3.0, `vendor/verovio-*`).

- Chopin: his first editions, encoded by The Fryderyk Chopin Institute ([humdrum-chopin-first-editions](https://github.com/pl-wnifc/humdrum-chopin-first-editions)), CC BY 4.0.
- Mozart and Haydn piano sonatas: encoded by Craig Stuart Sapp ([mozart-piano-sonatas](https://github.com/craigsapp/mozart-piano-sonatas), [haydn-piano-sonatas](https://github.com/craigsapp/haydn-piano-sonatas)), CC BY-NC-SA 4.0.
- The [Distant Listening Corpus](https://github.com/DCMLab) of the Digital and Cognitive Musicology Lab, EPFL (Beethoven sonatas and quartets, Bach, Corelli, Debussy, Grieg, Liszt, Schumann, Schubert, Tchaikovsky, Dvořák, Bartók, Ravel and more), CC BY-NC-SA 4.0.
- [OpenScore Lieder](https://github.com/OpenScore/Lieder) and [OpenScore String Quartets](https://github.com/OpenScore/StringQuartets), CC0.

Only works that are public domain in the US and the EU: composers who died by 1930, or works dated 1930 or earlier by composers who died by 1955. IMSLP isn't used: its files are mostly scanned PDFs (pictures of pages, not notes the site can cut into bars), and whether each scan is public domain depends on the country.

`tools/build_scores.py` picks one edition per piece, converts the MuseScore files to MusicXML with MuseScore 3, removes titles and credits (so the file doesn't give the answer away; lyrics stay) and writes `scores/` and `data/scores.json`.

## Where the music comes from

- **Piano rolls:** MIDI files from the [Stanford University Piano Roll Archive (SUPRA)](https://supra.stanford.edu), by Zhengshan Shi and Craig Stuart Sapp, licensed [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/). The files in `midi/` are unchanged copies and keep that license. Only rolls published in 1925 or earlier are used.
- **Records:** the [Library of Congress National Jukebox](https://www.loc.gov/collections/national-jukebox/), recordings that are in the US public domain; and about 50 pre-1926 recordings on [Wikimedia Commons](https://commons.wikimedia.org) (public domain), picked and checked by hand in `data/commons-picks.json` (Edison, Columbia, Gramophone, Brunswick and others: Chaliapin, Patti, Moreschi, Ponselle, Grieg at the piano, Holst conducting The Planets). `tools/fetch_commons.py` lists candidates monthly; `tools/select_commons.py` skips any that duplicate a Library of Congress record. And French cylinders and discs from [Phonobase](https://www.phonobase.org) (Rhône-Alpes Laboratory for Historical Research, CC BY-NC-ND 4.0), found through [Europeana](https://www.europeana.eu): `tools/fetch_europeana.py` lists them monthly (it needs the `EUROPEANA_KEY` repository secret) and checks that each audio file plays; `tools/select_europeana.py` keeps classical music only and skips duplicates. Audio is played straight from Phonobase, unchanged, with credit and the license on every record. The National Library of Finland's recordings (public domain) are listed too, but its site blocks automated checks, so they are only added once a check gets through. And early classical 78s from the [Internet Archive](https://archive.org/details/georgeblood) (public domain in the US: recorded before 1926), only discs the Archive digitized itself from the original 78s (the Great 78 Project and its older opera transfers), never uploaded CD or LP reissues: `tools/fetch_ia.py` lists them monthly, finds each side's MP3 and looks up performers' lifespans on Wikidata; `tools/select_ia.py` keeps classical music only, drops sides whose date can't be right for the performer (or, for 1924–25, that aren't marked as acoustic recordings), and skips duplicates. `tools/fix_ia_titles.py` (needs `pip install wordfreq`) splits the run-together titles of the older uploads into words, in `data/ia-titles.json`; fix any bad split there by hand. `data/ia-names.json` fixes performer spellings.
- **Piece names:** composers' work lists from [Wikidata](https://www.wikidata.org) (CC0).
- **Piano sound:** Salamander Grand Piano V3 by Alexander Holm, licensed [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/): rebuilt from the 24-bit originals by `tools/build_piano.py` with 13 loudness layers, corrected tuning, timing and evenness, plus string resonance, key-release and pedal sounds (`piano/`, see `piano/README.md`). Played by `piano.js` with Web Audio, which fetches only the notes a clip needs.
- **Clues:** facts from [Wikidata](https://www.wikidata.org) (CC0), fetched monthly by `tools/fetch_clues.py`; `tools/build_clues.py` turns them into clues.
- **Code libraries:** [@tonejs/midi](https://github.com/Tonejs/Midi) (MIT), [lamejs](https://github.com/zhuker/lamejs) MP3 encoder (LGPL-3.0), [Verovio](https://www.verovio.org) (LGPL-3.0), all in `vendor/`.

This is a free, non-commercial fan project. Visits are counted with GoatCounter, which uses no cookies and stores no personal data.

## How the data is kept up to date

GitHub Actions in `.github/workflows/` download the source listings into `sources/` once a month. `data/catalog.json` lists every recording with its performers, piece, year and source. The `schedule` array sets which recording plays on which day, starting from `epoch`; new recordings are only ever added after today's position, so past days never change.

See what changed on the site's [What's new](https://whosehands.github.io/#changelog) page (`data/changelog.json`).

`tools/check_catalog.py` looks for duplicate answers (the same piece in two languages, a set next to its own pieces, near-identical titles). Fix them in `data/same-piece.json` (`{"name to drop": "name to keep"}`), `data/label-fixes.json` or `data/overrides.json`.

Found a wrong answer? [Open an issue](https://github.com/whosehands/whosehands.github.io/issues/new).
