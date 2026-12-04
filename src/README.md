# src/: application source code

| Path | Purpose |
|---|---|
| `BrahmiApp.pyw` | Entry point. `deployment\Run Brahmi Transcript.bat` starts it, and it calls `desktop.app.main()`. |
| `desktop/` | The window: navigation rail, Translate and Word Lookup panels, Examples, History, Favorites, Help, Settings, light and dark themes. Key files: `app.py` and `ui_kit.py`. Background images and their licence are in `assets/`. |
| `brahmi_transcript/` | **Translate** engine. `pipeline.py` is the entry point (`translate_text`, `translate_image`). Supporting modules: `script.py` (Brahmi ↔ IAST ↔ Devanagari), `phonetic.py` and `typing.py` (Latin-key typing), `languages.py`, `prakrit.py` (word analysis), `translate.py`, `compose.py` (English and Marathi sentences), `learned_ocr5.py` (photo reader), `paths.py` (repository paths). The translator's lexicon is in `data/`. |
| `dhamma_lipi/` | **Word Lookup** engine. `vocab.py` searches the 3,000-word list. `word_ocr.py` reads word photos. `respond.py` builds the result cards. `photo_route.py` sends one-word photos from Translate to this reader. |
| `recognition/` | Network code, plus the training and evaluation scripts of the recognisers. The app imports only a few runtime files from here; `recognition/README.md` lists them. |
| `tools/brahmi_cli.py` | Command-line translator: `text "<text>"` or `image <photo>`. |

## Older engines

- **`learned_ocr.py` and `page_ocr.py`.** These are older photo engines (`BRAHMI_ENGINE=phase4` and `phase3`). Their
  models are not in this repository, so those engines cannot run here. `page_ocr.py` is still imported for shared
  helpers.
- **`translate_p4.py`.** An older translator, kept for reference.

How the modules work together: `../docs/ARCHITECTURE.md` and `../docs/WORKFLOWS.md`.
