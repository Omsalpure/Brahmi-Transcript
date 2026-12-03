# Ashokan Brahmi OCR — Phase 1 (days 1–2) handoff

Phase 1 had two deliverables. **(1)** A baseline that predicts a *dataset folder ID* from one character crop: done and measured. **(2)** A traceable start on identifying the real characters in one inscription line: Lumbini pillar line 1 is documented, with folder proposals pending review.
Phase 1 does not include full-photo segmentation, a UI, or English/Marathi output.

## Commands (PowerShell, from D:\BRAHMNI_PROJECT)

One-time environment setup. Already done on this machine in `.venv`, using the CUDA 12.6 wheels:
```powershell
python -m venv .venv
```
```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-phase1.txt --extra-index-url https://download.pytorch.org/whl/cu126
```

Train. On the first run this also extracts `Brahmi_cleaned.zip` into `data\`. It takes about 2.5 minutes on the RTX 2050:
```powershell
.\.venv\Scripts\python.exe -I recognition\glyph_baseline\train.py
```
Data checks and the preprocessing preview only, without training:
```powershell
.\.venv\Scripts\python.exe -I recognition\glyph_baseline\train.py --inspect-only
```
Predict one crop. This loads only the saved artifacts:
```powershell
.\.venv\Scripts\python.exe -I recognition\glyph_baseline\predict.py --image data\Brahmi_cleaned\validation\97\train_11.jpg
```

## Data used
- **Source:** `Brahmi_cleaned.zip`. It is unchanged (SHA-256 `040b87f9…3ffe`) and is extracted read-only to `data\Brahmi_cleaned\`. Split assignments are exactly as in the ZIP; nothing was re-cleaned or re-split.
- **Counts:** verified against the archive by `train.py` on every run. It stops if they differ.

  | Split | Images | Classes | Train classes absent |
  |---|---|---|---|
  | train | 3,066 | 167 | — |
  | validation | 628 | 162 | 29, 35, 65, 67, 159 |
  | test | 534 | 163 | 31, 77, 132, 140 |

  No validation or test class is missing from train. `Text/` and `review/` are never listed by the loaders.
- **Test split:** counted, never loaded. It is reserved for final evaluation.
- **File names:** a crop name such as `train/97/test_26.jpg` keeps its *original* archive split as a prefix. The folder it sits in is its current split.

## Model and training (seed 42)
- **Class index:** `models/glyph_baseline/class_index.json`. It is built only from the train folder IDs, sorted numerically (167 IDs). The predictor checks it against the checkpoint.
- **Preprocessing:** `models/glyph_baseline/preprocess.json`, shared by training and inference.
  1. Grayscale, then autocontrast, then invert (ink is high).
  2. Scale the longer side to 56 px with BOX (area) resampling, keeping the aspect ratio.
  3. Centre on a 64×64 zero canvas.
  4. Normalise with mean 0.5 and std 0.5.
- **Preprocessing check:** `preprocess_check.json` and `preprocess_preview.png` (original | preprocessed). Out of 3,066 crops, 0 are empty, 0 have a faint peak and 0 have ink touching the border. Thin circles, anusvāra dots and the ā/e ticks at glyph edges survive.
- **Augmentation:** random scale 0.90–1.03 and a shift of at most about 2 px only. No rotation, flip or shear.
- **Model:** SmallCNN, 4 double-conv blocks (32→256 channels) plus global average pooling, 1,215,559 parameters.
- **Training:** plain cross-entropy (no class weights, no label smoothing), AdamW with lr 2e-3 and weight decay 5e-4, OneCycle schedule, 40 epochs, batch 64.
- **Checkpoint selection:** best validation macro-F1 over the classes that have validation support.
- **Reproducibility:** a second full run gave an identical `history.csv` and a byte-identical `best_model.pt` (SHA-256 `4afc5bc2…307a`).

## Measured validation results (best epoch 24 of 40)
| Metric | Value |
|---|---|
| Macro-F1 (162 classes with validation support) | **0.9981** |
| Accuracy | **0.9984** (627 / 628) |
| Top-3 accuracy | 1.0000 |
| Classes with zero validation support (not scored) | 29, 35, 65, 67, 159 |
| Errors | 1: folder 165 predicted as 162 |

**How to read this.** These are clean, digitally drawn glyph crops. The dataset audit found that many classes are stroke-weight or aspect variants of a single design. It also found 859 same-class train/validation/test pairs that remain fairly similar below the duplicate thresholds. The score therefore shows the model separates the 167 *dataset* classes. It says **nothing yet** about inscription photographs. Each class has only about 3–6 validation images, so per-class scores are coarse.

## Fresh-process prediction (actual output)
```
image:              data\Brahmi_cleaned\validation\97\train_11.jpg
checkpoint:         D:\BRAHMNI_PROJECT\models\glyph_baseline\best_model.pt (epoch 24, val macro-F1 0.9981)
expected folder ID: 97
  top1: folder   97  score 0.9997  <- matches expected
  top2: folder   98  score 0.0001
  top3: folder   91  score 0.0001
```

## Artifact paths (relative to D:\BRAHMNI_PROJECT)
- **Checkpoint:** `models/glyph_baseline/best_model.pt`
- **Class index:** `models/glyph_baseline/class_index.json`
- **Preprocessing:** `models/glyph_baseline/preprocess.json`
- **Training history:** `models/glyph_baseline/history.csv`
- **Config, seed and versions:** `models/glyph_baseline/config.json`
- **Per-class training counts:** `models/glyph_baseline/train_class_counts.csv`
- **Validation report (per class, confusions):** `models/glyph_baseline/val_report.json`
- **Mapping work:**
  - `mapping/lumbini_line1_reference.md`
  - `mapping/lumbini_line1_mapping.csv`
  - `mapping/review_sheets/`
- **Code:**
  - `recognition/glyph_baseline/common.py`, `recognition/glyph_baseline/train.py`, `recognition/glyph_baseline/predict.py`
  - helpers in `tools/`

## Reference line status
**Lumbini (Rummindei) pillar, line 1.** Published reading: *Devānaṃpiyena Piyadasina lājina vīsati-vasābhisitena* (Hultzsch 1925, via Wikipedia).
- **Photo:** Wikimedia Commons "Lumbini inscription (complete).jpg", CC BY 2.0. It shows all 5 lines, and its layout matches the published text.
- **Glyph alignment:** glyph-by-glyph boxes have not been made yet.
- **Folder proposals:**
  - 17 of the 18 distinct syllables have a proposed dataset folder. These are visual proposals and all are **pending expert review**.
  - **bhi has no folder.** Folders 122 and 123 hold only bha and bhaṃ.
- **Meaning:**
  - The English meaning is from the published translation that Wikipedia attributes to Paranavitana. The primary source still needs checking.
  - The Marathi is a draft, **pending review**.

## Single most important Phase 2 task
Build a small **real-photo evaluation set from Lumbini line 1**:
1. Download the CC BY photo with its attribution.
2. Draw the 23 glyph boxes.
3. Have the proposed labels reviewed.
4. Run `predict.py` on those crops.

Validation is already near its ceiling on clean crops. The open question is whether the model reads carved stone at all, and only this measurement answers it. It also checks the folder→character proposals and shows which classes, such as bhi, need real examples. The planned class-imbalance experiment should be judged on this set, not only on validation.
