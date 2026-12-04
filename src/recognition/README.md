# recognition/: network code, training and evaluation of the recognisers

This folder holds the research code behind the photo readers. Each subfolder is one stage of the project. The
subfolder names describe the task. Phase numbers in the file names (`recognizer5.py`, `recognizer7.py`, …) are kept,
because the saved results and reports refer to them.

## Runtime files: do not delete or rename

The desktop app imports the files marked in bold in the table below. It puts these folders on `sys.path` in four
places: `src/brahmi_transcript/paths.py`, `src/brahmi_transcript/learned_ocr.py`, `src/brahmi_transcript/learned_ocr5.py` and
`src/dhamma_lipi/word_ocr.py`.

The runtime modules also add sibling folders themselves, in `recognizer5.py`, `factor_model.py`, `recognizer6.py`,
`recognizer7.py`, `clusters.py` and `detector.py`. For example, `inscription_ocr/` is put on the path by
`recognizer5.py` when it loads the Phase 6 ensemble member.

Everything not in bold is used only to train, evaluate or rebuild datasets.

| Folder | Stage (report) | Runtime files (current engines) | Other contents |
|---|---|---|---|
| `glyph_baseline/` | single-glyph CNN on the handwriting set (`reports/development/README_PHASE1.md`) | **`recognizer.py`**, **`common.py`**: crop checks and preprocessing shared by every engine. `brahmi_transcript/page_ocr.py` imports `Recognizer`, `Recognizer5` calls `assess_crop`, and `factor_model.py` imports `preprocess_pil` | `train.py`, `predict.py` |
| `photo_preprocessing/` | carved-stroke mask and line pipeline for photos (`README_PHASE2.md`) | **`photo_pipeline.py`**: imported at load time by `brahmi_transcript/page_ocr.py`, which the active reader `learned_ocr5.py` also imports | comparison and regression scripts |
| `glyph_detector/` | learned text/glyph detector and factorised recogniser (`README_PHASE4.md`) | **`detector.py`**, **`sources.py`** (imported by `detector.py`), **`factor_model.py`** (factor tables shared by all recognisers) | data alignment, synthetic pages, manifests, evaluation |
| `page_ocr/` | full-page OCR on clear and stone images (`README_PHASE5.md`) | **`recognizer5.py`** (`Recognizer5`, `EnsembleRecognizer`) | detector training (`detector5.py`), synthetic data, real-crop harvesting, test-set builders |
| `inscription_ocr/` | conjunct head, ensemble, language-aware reading (`README_PHASE6.md`) | **`recognizer6.py`** (`FactorNet6`, the selected `p6b_conj` ensemble member), **`clusters.py`** | diagnosis scripts, real-crop harvesting, test-set builders |
| `word_ocr_training/` | word recogniser + 3,000-word vocabulary (`README_PHASE7.md`) | **`recognizer7.py`** (`FactorNet7`), **`labels7.py`** | vocabulary build and validation, test-image builders, `eval_word_images.py`, `tune_thresholds.py`, `cpu_gpu_check.py` |

## Where weights and data live

| Folder | Weights | Training data |
|---|---|---|
| `glyph_baseline/` | `models/glyph_baseline/` | `data/Brahmi_cleaned/` |
| `photo_preprocessing/` | none | none in `datasets/` |
| `glyph_detector/` | `models/glyph_detector/` | `datasets/glyph_detector/`, `data/Brahmi_cleaned/` |
| `page_ocr/` | `models/page_ocr/` | `datasets/page_ocr/`, `data/Brahmi_cleaned/` |
| `inscription_ocr/` | `models/inscription_ocr/` | `datasets/inscription_ocr/`, `data/Brahmi_cleaned/` |
| `word_ocr_training/` | `models/word_ocr/` | `datasets/word_ocr/`, `data/Brahmi_cleaned/` |

## Running the scripts

Every script finds the repository root itself (`Path(__file__).resolve().parents[3]`) and imports code from `src/`, so
you can run it from any folder. For example (this one needs the test-image sets, which are not in this repository):

```powershell
.\.venv\Scripts\python.exe -I -X utf8 src\recognition\word_ocr_training\eval_word_images.py --set print --out test_runs\my_run
```

## In this repository

- **Weights.** Only the four weight files the app needs are in `models/` (see `models/README.md`). The other
  `models/...` folders named above are not included.
- **Training data.** `data/Brahmi_cleaned/`, `datasets/` and the generated test-image sets are not included.
- **What runs here.** The runtime files work as they are. The training, dataset-building and benchmark scripts are kept
  as source code for reference, and need those datasets to run.
- **Path changes.** When the code was copied into the college repository, each module's `ROOT` became the repository
  root (`parents[3]`), and code paths gained `src/`. No logic was changed.
