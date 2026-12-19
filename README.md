# Kanji readings

A phone-friendly web app for practising Japanese kanji **readings** (no English meanings).

- **Study:** a real sentence appears without furigana. Tap any word you can't read, check, and move on. A spaced-repetition schedule tracks every kanji reading; readings you haven't met yet are underlined in green.
- **Read:** read longer texts and books with the furigana hidden. Tap words you can't read; put a bookmark where you stop and everything before it counts as read.
- **Sync:** optional, through a secret gist on your own GitHub account (Settings → Sync across devices).

Your progress and any books you import stay in your browser (and your gist, if you turn on sync). Book text is never stored in this repository.

## Running it

It's a static site: `index.html` plus the `data/` folder. On GitHub: Settings → Pages → Deploy from a branch → `main` / root.

## Data and credits

- Words, readings and kanji data: [JMdict](https://www.edrdg.org/wiki/index.php/JMdict-EDICT_Dictionary_Project) and KANJIDIC2 by the Electronic Dictionary Research and Development Group, used under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/); frequency ranking via [@langle/ja](https://www.npmjs.com/package/@langle/ja).
- Furigana alignment: [JmdictFurigana](https://github.com/Doublevil/JmdictFurigana), via [japanese-language-data](https://github.com/jkindrix/japanese-language-data).
- Example sentences: the Tanaka Corpus from the [Tatoeba Project](https://tatoeba.org/), [CC BY 2.0 FR](https://creativecommons.org/licenses/by/2.0/fr/), cleaned by [tanaka-corpus-plus](https://github.com/marmooo/tanaka-corpus-plus).

The files in `data/` are derived from those sources and keep their licenses (CC BY-SA 4.0 / CC BY 2.0 FR).

## Tools

`tools/` holds the scripts that build `data/` (`build_data.py`, `jlib.py`) and turn a Japanese text into a reading file for the Read section (`make_reader.py`). They expect the source datasets above checked out locally.

`tools/mokuro_manga.py VOLUME.mokuro out.json "Title"` turns [mokuro](https://github.com/kha-white/mokuro) OCR output for a manga volume into a manga file with readings for every speech bubble. In the app: Read → Manga → Load manga, picking that file together with the volume's page images. Images and text stay on the device.

`tools/tag_names.py book.json [out.json] [+名前] [-単語]` marks person names in a book or manga file (`"n":1` on the token). The app underlines names in yellow and never asks their readings. New files from `make_reader.py` and `mokuro_manga.py` are tagged automatically; `+X` / `-X` force a word to be, or not be, a name. In the app, long-press a word to do the same.
