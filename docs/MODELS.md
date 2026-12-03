# Models: what is used, where it is, what it does

This page explains **what each network does and where its code is**. The file inventory is in
[`models/README.md`](../models/README.md): the four weight files (about 17 MB), their sizes and SHA-1 checksums, and
the two selection files that choose them.

**To change a model, edit its selection file, not the code.** The second-opinion recogniser in Translate → Image is
on by default and can be switched off with `BRAHMI_SECOND_OPINION=0`.

## Active networks

| Weights | Network | Code (class) | What it does |
|---|---|---|---|
| `models/page_ocr/detector_p5a/last.pt` (3.4 MB) | U-Net-style detector, 838,514 parameters | `src/recognition/glyph_detector/detector.py` (`Detector`) | Predicts glyph-core and text-line maps, used to find text, letter size and lines in a full photo |
| `models/page_ocr/recognizer_p5a/best.pt` (4.8 MB) | factorised glyph recogniser ("FactorNet5") | `src/recognition/page_ocr/recognizer5.py` (`Recognizer5`, `EnsembleRecognizer`) | Glyph crop → consonant × vowel sign × anusvara, plus a glyph/not-glyph head; calibrated per head |
| `models/inscription_ocr/recognizer_p6b_conj/best.pt` (4.8 MB) | same family with a conjunct head ("FactorNet6") | `src/recognition/inscription_ocr/recognizer6.py` (`FactorNet6`), loaded through `recognizer5.py` (`EnsembleRecognizer`); label tables in `src/recognition/inscription_ocr/clusters.py` | Second ensemble member; adds subjoined consonants (conjuncts) |
| `models/word_ocr/recognizer_p7a/best.pt` (4.8 MB) | FactorNet7, 1,194,742 parameters | `src/recognition/word_ocr_training/recognizer7.py` (`FactorNet7`), labels in `labels7.py` | Word reader: per-glyph probabilities for consonant, subjoined consonant, vowel sign and modifier; used with vocabulary alignment. Also the second-opinion recogniser in Translate → Image. |

## How they were trained and selected (short)

- **Training data:**
  - a cleaned handwriting dataset (`Brahmi_cleaned`, 170 classes, leakage-checked splits; not in this repository);
  - synthetic renders in Noto Sans Brahmi and Segoe UI Historic (generated datasets, not in this repository);
  - glyph crops from real inscriptions at development sites.
- **Selection rules:**
  - candidates and thresholds were chosen on **development data only**;
  - the choice was written into `selected.json` **before** the test sets were run;
  - test results were then recorded in the development reports.
- **Not in this repository:**
  - rejected candidates (a ResNet-18 recogniser, `recognizer_p6_small`, `recognizer_p7b`, the `page_ocr/round_*`
    folders);
  - the models of the older engines (`BRAHMI_ENGINE=phase3|phase4|phase5`).

  They stay in the team's development folder. Only the default engine (phase6) and the Word Lookup reader can run
  here.
- **Where the details are:**
  - per-phase training commands and selection tables: `reports/development/README_PHASE4.md` to `reports/development/README_PHASE7.md`;
  - the code for each recogniser: `src/recognition/README.md`.

## Where the model code lives

The app adds these folders to Python's import path at start-up:

| Added in | Folders |
|---|---|
| `src/brahmi_transcript/paths.py` | `src/recognition/glyph_baseline`, `src/recognition/photo_preprocessing` |
| `src/brahmi_transcript/learned_ocr5.py` | `src/recognition/glyph_detector`, `src/recognition/page_ocr` |
| `src/dhamma_lipi/word_ocr.py` | the four `src/recognition/*` folders it needs |
| `src/brahmi_transcript/learned_ocr.py` | `src/recognition/glyph_detector` (phase4 engine only) |

The recognition modules also add their sibling folders themselves (`recognizer5.py`, `factor_model.py`,
`recognizer6.py`, `recognizer7.py`, `clusters.py`, `detector.py`). In this repository every module takes the
**repository root** as `ROOT` and finds code under `ROOT / 'src'`. If you move folders, update all of the following:

- the four app files above;
- the `ROOT / 'src' / 'recognition' / …` lines inside `src/recognition/`;
- the selection files.

The notes on the selection files (an out-of-date status line, and historical `freeze*.json` records) are in
[`models/README.md`](../models/README.md).
