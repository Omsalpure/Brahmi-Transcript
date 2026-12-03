# models/: trained weights and selection files used by the app

This folder holds exactly the files the desktop app loads for **Word Lookup → Photo** and **Translate → Image**. They
are unmodified copies of the trained originals: the SHA-1 checksums below match the project's model record. No
retraining was done. Historical and rejected checkpoints are not included.

## How the app finds them

Two selection files name the weights; the weight paths inside them are relative to the repository root.

| Selection file | Read by | Contents |
|---|---|---|
| `inscription_ocr/selected/selected.json` | `src/brahmi_transcript/learned_ocr5.py` (Translate → Image, and text finding inside Word Lookup) | detector, two-member recogniser ensemble, line/glyph parameters, selection record |
| `word_ocr/selected/selected.json` | `src/dhamma_lipi/word_ocr.py` (Word Lookup → Photo, and the one-word photo route in Translate); also the second-opinion recogniser in `learned_ocr5.py` | word recogniser path, page-engine folder, the four decision thresholds (tuned on development images only), tuning record |

The other `freeze*.json` and `selected_*.json` files in the `selected/` folders are records of earlier frozen
selections, kept for traceability. They are not loaded.

- **`freeze*.json`** files use the file paths of the development folder.
- **`selected_*.json`** files use `models/…` paths. However, `selected_v1_C4.json` names
  `models/inscription_ocr/recognizer_p6_small/best.pt`, a rejected checkpoint that is not included here.

## Weights (required)

| File | Network | Used by | Size (bytes) | SHA-1 |
|---|---|---|---|---|
| `page_ocr/detector_p5a/last.pt` | U-Net-style text/glyph detector | both photo workflows (text finding) | 3,391,431 | `78293d39230a7442aaee3d67478afc30039bc4ba` |
| `page_ocr/recognizer_p5a/best.pt` | factorised glyph recogniser (ensemble member 1) | Translate → Image | 4,763,201 | `fc001bbe13fb5c82b7d3da7bc402b49b03b12f94` |
| `inscription_ocr/recognizer_p6b_conj/best.pt` | glyph recogniser with conjunct head (ensemble member 2) | Translate → Image | 4,799,797 | `07d6f232320dd148fd1a71f7435329f993c48ccd` |
| `word_ocr/recognizer_p7a/best.pt` | FactorNet7 word recogniser | Word Lookup → Photo, Translate word photos, second opinion | 4,804,725 | `aef3f16ed6582d3e66f0fc86e74e8c835ee97090` |

- **Total:** 17,759,154 bytes, about 17 MB. The largest file is 4.8 MB, well under GitHub's 100 MB file limit, so Git
  LFS is not needed.
- **Training records:** each weight folder also holds its `history.json`. The three recogniser folders also hold their
  `config.json`; the detector folder `page_ocr/detector_p5a/` has none.

What each network does, and where its code is: [`docs/MODELS.md`](../docs/MODELS.md).

## Selection files

| File | Size | SHA-1 |
|---|---|---|
| `word_ocr/selected/selected.json` | 673 | `55a48e74ba85aed40310858281919cdf0982310f` |
| `inscription_ocr/selected/selected.json` | 2,898 | `ee151459b69e9de5eb37b4a66feb955035a2ddda` |

**Known stale text.** The `status` text inside `word_ocr/selected/selected.json` still says "thresholds pending dev
tuning". It is out of date. The file's own `thresholds` block holds the tuned values, its `tuning` block records the
development run they were tuned on, and `reports/development/README_PHASE7.md` confirms them. The file is kept byte-identical to the frozen original on purpose.

## Licence note

These weights were trained in this project, partly on a handwritten Brahmi dataset (`Brahmi_cleaned`) whose
redistribution licence is **unknown**. They were also trained on renders of the Noto Sans Brahmi font (SIL OFL 1.1)
and the Windows Segoe UI Historic font. See `references/README.md` before sharing the weights outside the college.
