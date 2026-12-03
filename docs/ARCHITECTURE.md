# Architecture: how the modules communicate

![Architecture](images/architecture.png)

*The Prakrit stem lexicon shown under "data" is stored in `src/brahmi_transcript/data/`. The vocabulary and the names are
in `data/`.*

## Layers

```
 ┌──────────────────────────────────────────────────────────────────────────────────────┐
 │ Launch:  deployment/Run Brahmi Transcript.bat → src/BrahmiApp.pyw → desktop.app.main() │
 ├──────────────────────────────────────────────────────────────────────────────────────┤
 │ UI shell: src/desktop/app.py, src/desktop/ui_kit.py                                          │
 │   builds the Translate window (brahmi_transcript.app) and the Word Lookup window      │
 │   (dhamma_lipi.app), keeps both hidden and re-parents their inputs and result cards  │
 │   into one window; adds the rail, History, Favorites, Examples, Help, Settings, theme│
 ├───────────────────────────────────────────┬──────────────────────────────────────────┤
 │ Translate engine  src/brahmi_transcript/      │ Word Lookup engine  src/dhamma_lipi/         │
 │  pipeline.translate_text / translate_image│  vocab.py      list loading + lookup keys│
 │  script.py     Brahmi ↔ IAST ↔ Devanagari │  word_ocr.py   photo → word (WordOCR)    │
 │  phonetic.py, typing.py  Latin-key typing │  respond.py    one result structure      │
 │  languages.py  language detection         │  photo_route.py word-photo route that     │
 │  prakrit.py    word analysis (stems)      │                Translate → Image reuses  │
 │  translate.py  gloss items                │  app.py        Word Lookup panel         │
 │  compose.py    English + Marathi sentences│                                          │
 │  learned_ocr5.py  page OCR of photos      │                                          │
 │  app.py        Translate panel            │                                          │
 ├───────────────────────────────────────────┴──────────────────────────────────────────┤
 │ Network code  src/recognition/  (sys.path entries are set in the app's paths.py,         │
 │   learned_ocr.py, learned_ocr5.py, word_ocr.py, and by the recognition modules)      │
 │   glyph_detector/detector.py (+ sources.py)   U-Net text/glyph detector              │
 │   glyph_detector/factor_model.py  shared factor tables (used by all recognisers)     │
 │   page_ocr/recognizer5.py      page glyph recogniser + ensemble                      │
 │   inscription_ocr/recognizer6.py, clusters.py  conjunct member (FactorNet6), labels  │
 │   word_ocr_training/recognizer7.py, labels7.py   word recogniser (FactorNet7)        │
 │   glyph_baseline/recognizer.py, common.py; photo_preprocessing/photo_pipeline.py     │
 │                                shared crop checks + preprocessing, imported by all   │
 ├──────────────────────────────────────────────────────────────────────────────────────┤
 │ Files  models/…/selected/selected.json → models/…/*.pt;  data/*.csv;                 │
 │        src/brahmi_transcript/data/*.tsv|csv;  %LOCALAPPDATA%\BrahmiTranscript (settings) │
 └──────────────────────────────────────────────────────────────────────────────────────┘
```

## How the parts call each other

- **All calls are ordinary Python calls inside one process.** There is no server, no network access and no API key.
- **The UI never computes results itself.**
  - Each panel sends work to a background worker (a Qt thread pool job).
  - Workers call `brahmi_transcript.pipeline.translate_text()` / `translate_image()`, or the Word Lookup functions in
    `dhamma_lipi.respond`.
  - Every run gets an id. A result is shown only if it belongs to the newest run and the input has not changed since.
    This stops a slow, out-of-date result from overwriting a newer one.
- **Results are plain dictionaries.**
  - The Translate result holds `reading`, `kind`, `english`, `marathi`, `notes` and `words`. Diagnostic fields, such
    as `coverage`, sit at the top level. Image-mode results also carry `diagnostics`: the OCR lines, counts and
    timings.
  - The Word Lookup result holds `status`, `message`, `items`, `english`, `marathi` and `diagnostics`.
  - Raw OCR, alternatives and scores appear only in the Diagnostics view and the saved log.
- **The two engines share code in a few places.**
  - Word Lookup uses `brahmi_transcript.script` for script conversion and `brahmi_transcript.learned_ocr5` to find
    text in a photo.
  - Translate uses `dhamma_lipi.vocab` for the names list, and `dhamma_lipi.photo_route` to give one-word photos
    the Word Lookup result.
- **Each engine loads its models once, on first use, and then reuses them.**
  - Translate's page OCR and Word Lookup's `WordOCR` keep separate instances. When a Translate photo takes the
    word-photo route, the page models and the FactorNet7 word recogniser are in memory twice.
  - The configuration files are read by `learned_ocr5.py` (`models/inscription_ocr/selected/selected.json`, plus
    `models/word_ocr/selected/selected.json` for its second-opinion recogniser) and by `word_ocr.py`
    (`models/word_ocr/selected/selected.json`).
  - Weight paths inside them are relative to the project root.
- **CUDA fallback.** In the Word Lookup reader (`WordOCR.read`, which also serves the word-photo route), a CUDA error
  makes the reader move to the CPU and repeat the read. The Translate page OCR has no such fallback; a CUDA error
  there is reported as an error.

## How the packages are imported

- **By name, with `src/` on `sys.path`.** The three application packages, `src/desktop/`, `src/brahmi_transcript/`
  and `src/dhamma_lipi/`, are imported by name: `src/BrahmiApp.pyw` adds its own folder (`src/`), and the tests and
  tools add `ROOT / 'src'`.
- **Repository root.** Each module finds the repository root itself (`Path(__file__).resolve().parents[2]`), and
  reads `models/` and `data/` from there.
- **No import changes.** Keeping the packages side by side in `src/` means the imports stay `import desktop`,
  `import brahmi_transcript` and `import dhamma_lipi`.
- The research code is grouped one level down in `src/recognition/`, because the app uses only a few of its files. Those
  runtime files are listed in `src/recognition/README.md`. Do not prune that folder without checking that list.
