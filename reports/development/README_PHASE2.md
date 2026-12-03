# Ashokan Brahmi OCR — Phase 2 handoff (real photo → line → glyph crops → CNN)

Everything below was run on this machine (RTX 2050, `.venv`). Lumbini line 1 is a **development example**: it was
used to build and tune the segmentation, so its counts are not an unbiased accuracy estimate. "Agrees with proposal"
means the predicted folder equals the Phase 1 *proposed* folder for that position, and those mappings are still
pending review. The 534-image test split was not read.

## Commands (PowerShell, from D:\BRAHMNI_PROJECT)
One-time: add OpenCV to the existing venv (already done here):
```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-phase2.txt --extra-index-url https://download.pytorch.org/whl/cu126
```
Blank-crop regression checks (synthetic cases + all 628 validation crops):
```powershell
.\.venv\Scripts\python.exe -I recognition\photo_preprocessing\regression_blank_crop.py
```
Photo → line → crops → predictions (one command; `--line-box` is optional, and is the manual line region):
```powershell
.\.venv\Scripts\python.exe -I recognition\photo_preprocessing\photo_pipeline.py --photo "photos\lumbini_commons\Lumbini_inscription_(complete).jpg" --line-box 130 200 3120 620 --out results\lumbini_line1_new
```
Compare a run with the manual positions (after the pipeline, never inside it):
```powershell
.\.venv\Scripts\python.exe -I recognition\photo_preprocessing\compare_line.py --run results\lumbini_line1_new
```
Class-weighted training run, and the comparison with the baseline:
```powershell
.\.venv\Scripts\python.exe -I recognition\glyph_baseline\train.py --class-weights balanced --out models\weighted_glyphs
```
```powershell
.\.venv\Scripts\python.exe -I recognition\photo_preprocessing\compare_imbalance.py
```
Single crop (now with the readability gate):
```powershell
.\.venv\Scripts\python.exe -I recognition\glyph_baseline\predict.py --image data\Brahmi_cleaned\validation\97\train_11.jpg
```
`photo_pipeline.py` refuses to write into a non-empty folder, so every run gets a new results folder (default `results\<photo>_<timestamp>`).

## 1. Blank-crop fix
- **Cause:** `preprocess_pil()` autocontrasts. A uniform crop has max == min, so it became all zeros, then after inversion all "ink", and the CNN gave it a class. Before the fix, solid white, solid black and solid grey were all predicted as folder 20 (score 0.767).
- **Fix:** `recognition/glyph_baseline/recognizer.py`.
  - `assess_crop()` inspects the raw grey crop before autocontrast.
  - **unreadable / uniform:** raw max − min ≤ 2.
  - **unreadable / no_signal:** fewer than max(6 px, 0.3 % of the area) deviate from the median by more than max(6, 5σ). σ is noise estimated from neighbouring-pixel differences.
  - **low_contrast:** p99 − p1 < 40. These crops are kept and flagged, not rejected, so faint strokes still reach the model.
- **Shared gate:** `Recognizer.predict_pil()` applies the gate. `predict.py` and the photo pipeline both use it.
- **Unchanged:** accepted crops use the unchanged Phase 1 preprocessing, and the checkpoint is unchanged (SHA-256 `4afc5bc2…307a` before and after).
- **First attempt rejected 3 real glyphs:** it estimated noise with a global MAD, and that rejected 3 real, ink-heavy validation glyphs (folder 96). Replacing it with the difference-based noise estimate fixed this.

**Results** (`models/baseline_validation/regression_blank_crop.json`; test images in `regression_cases/`):

| Case | Old (no gate) | New |
|---|---|---|
| solid white / solid black / solid grey / white JPEG | folder 20 (0.767) | unreadable (uniform) |
| white with one 2×2 speck | folder 115 (0.619) | unreadable (no_signal) |
| faint glyph 97, contrast 30 / 15 / 10 (JPEG) | 97 | low_contrast, accepted, 97 (1.000) |
| validation, all 628 crops | 627 correct | **0 rejected**, 0 flagged, **627/628 correct** (only error: 165→162, as in Phase 1) |

## 2. Photo and line region
- **Photo:** `photos/lumbini_commons/Lumbini_inscription_(complete).jpg`, obtained through the Commons file page and API. It is 3,217×3,094 px, and its SHA-1 `7d17ee75…f0d5` matches the SHA-1 Commons reports.
- **Source record:** `photos/lumbini_commons/SOURCE.md`.
  - **Authors:** Photo Dharma (Penang) and Charlie Phillips (London), extracted by Commons user Pataliputra!.
  - **Licence:** CC BY 2.0.
  - **Attribution line:** for reuse.
  - **In results:** every results folder gets a copy as `PHOTO_SOURCE.md`.
- **Line 1 region (MANUAL):** x 130–3120, y 200–620 in full-resolution pixels, chosen by eye from the photo. It is saved in `run.json` and drawn in `results/lumbini_line1/line_region_overlay.jpg`.
- **Manual reference positions:** `mapping/lumbini_line1_manual_boxes.csv`, 23 boxes marked by eye.
  - **20 clear.**
  - **3 faint or worn, alignment "uncertain":** 4 pi, 7 pi and 8 ya.
  - **Review:** not checked by a qualified reader.

## 3. Pipeline (`recognition/photo_preprocessing/photo_pipeline.py`) — automatic inside the line box
1. Local mean/std normalisation removes the lighting gradient along the pillar.
2. Black-hat filtering (41 px) extracts the dark carved grooves.
3. Hysteresis threshold: strong 2.6σ, weak 2.0σ.
4. Connected components; the text band is detected from the row profile.
5. Stroke fragments are grouped by x-overlap. Small marks (dots, vowel ticks) attach to a glyph if they are vertically within 0.2 × glyph height and at least 120 px in area.
6. Unattached marks of at least 150 px inside the band stay as their own flagged candidate. They are never read as a glyph.
7. Candidates are ordered left to right.
8. Every candidate is recognised by the saved Phase 1 checkpoint in two forms:
   - **mask:** its own extracted strokes, dark on white. This is the primary input.
   - **raw:** the grey photo crop of the same box, kept for comparison.

The number of boxes is never forced, and the published text is never used for prediction.

**Outputs** (`results/lumbini_line1/`):
- **Numbered box overlay:** `boxes_overlay.png`, with the stroke mask underneath.
- **Predictions:** `predictions.csv`. Columns: position, box, segmentation flags, readability, predicted folder, top-3 folders and scores, proposed reading, mapping status, raw-crop prediction.
- **Crops:** `crops/mask/` and `crops/raw/`.
- **Contact sheet:** `contact_sheet.png`.
- **Run record:** `run.json`, holding parameters, hashes and diagnostics.

**Result:** 31 automatic boxes, 0 unreadable. 9 of them are isolated small marks, reported as "UNKNOWN – isolated small mark". A rerun reproduced `predictions.csv` byte-for-byte. Running without `--line-box` on an image pre-cropped to the line gave the same predictions.

## 4. Where the errors are (`compare_line.py` → `comparison.csv`, `comparison_summary.json`, `comparison_overlay.png`)
**Segmentation against the 23 manual positions:**

| Outcome | Count | Positions |
|---|---|---|
| ok (one box, IoU ≥ 0.5) | 18 | 1–3, 5, 6, 9, 10, 12–20, 22, 23 |
| split | 3 | 8 ya (stem and bowl separate), 11 na (glyph plus a pit fragment), 21 si (lower stroke broken off) |
| partial | 1 | 4 pi: only one faint stroke found (IoU 0.08) |
| missed | 1 | 7 pi: worn and glary; only 4 small fragments |
| merged | 0 | — |
| extra boxes outside every manual position | 2 | pits above the line between na and lā |

Some flagged boxes are oversized because stone pits attached to them: 11 na is box 15, which reaches y = 200. 12 lā is flagged as wide, which is correct for that glyph.

**Recognition** (baseline checkpoint; 22 positions have a proposed folder, and bhi has none):

| Input | Agrees with proposed folder |
|---|---|
| Automatic mask crops | **12 of 21** positions that have a box and a folder; 15 of 21 have the proposed folder somewhere in the top 3 |
| On the 17 positions with ok segmentation and a folder | 12 of 17 |
| Manual box, same stroke mask | **13 of 22** (all 13 among the 19 clear positions with a folder) |
| Manual box, raw grey photo crop | **0 of 22**: predictions collapse onto folders 23, 90 and 158 |

- **Agreeing positions:** de 97, vā 148, naṃ 114, da 91, ji 43, na 106 (×2), vī 150, sa 153, ti 81, va 147, sā 154.
  - The anusvāra dot of naṃ was attached and the glyph was read as 114.
  - Several agreeing scores are low (sā 0.14, da 0.29, ti 0.32, sa 0.41).
- **Segmentation error (manual crop agrees, automatic does not):**
  - 5 ye: 158 automatic against 135 manual.
  - 10 si: 102 against 155. The proposed folder is ranked 2nd in the automatic top 3.
- **Crop sensitivity the other way:** 9 da agrees automatically (91) but the manual crop gives 94.
- **Recognition or domain-gap error (both crops disagree):**
  - 6 na → 6
  - 11 na → 40 / 9
  - 12 lā → 144 / 140, both in the la block
  - 21 si → 117
  - 22 te → 120; the proposed 84 is 3rd
  - 4 pi and 8 ya, which are faint
- **Missed glyph:** 7 pi.
- **Unsupported bhi (position 20):** segmented correctly and predicted 123, which is bhaṃ in the current proposals. That is a wrong answer by construction, because no bhi class exists. The pipeline cannot report "not in the class set".
- **Takeaway:** feeding raw photo crops to the CNN does not work. Stroke extraction is what makes recognition possible.

## 5. Class-imbalance comparison (`models/baseline_validation/imbalance_comparison.md`)
- **Weighted run:** `models/weighted_glyphs/`, using w_c = N_train / (C · n_c) with N_train = 3,066 and C = 167. The weights run from 0.734 to 9.180 and come from train counts only.
- **Held the same as Phase 1:** split, SmallCNN, seed 42, augmentation, 40 epochs, batch, learning rate and schedule.
- **Baseline path unchanged:** a rerun of the modified `train.py` without weights reproduced the baseline checkpoint byte-for-byte.

| Run | Best epoch | Val macro-F1 (162 classes) | Val accuracy | Val loss |
|---|---|---|---|---|
| baseline (plain CE) | 24 | 0.9981 | 0.9984 (627/628) | 0.0169 |
| class-weighted CE | 30 | 0.9981 | 0.9984 (627/628) | 0.0175 |

- **Low-sample classes:** 15 classes have 10 or fewer training images (2–10 each). 14 are scored, with 23 validation images; class 159 has no validation images. F1 is 1.000 for both runs on all 14. No class's validation F1 differs between the runs.
- **Selected: baseline.** Macro-F1 is tied, so the Phase 1 rule picks the lower validation loss.
- **Photo crops (information only, not used for selection):** the weighted model agrees with the proposal on 13 of 21 automatic crops and 12 of 22 manual mask crops; the baseline scores 12 and 13. That is no meaningful difference.
- **Interpretation:** validation is saturated, so it cannot separate the two losses. The real-photo errors are not a class-frequency problem.

## Verdict
- **Automatic on the real photo:**
  - Illumination flattening and carved-stroke extraction work.
  - Glyph boxes in reading order: 18 of 23 positions are segmented cleanly.
  - Small marks are kept, and the naṃ dot is attached correctly.
  - The readability gate works.
  - Recognition of clearly carved, well-segmented glyphs: 12 of 17 agree with the proposed folders.
- **Needed manual help:**
  - Choosing the line region.
  - Marking the 23 reference positions.
  - Every parameter, which was tuned on this same line.
  - The worn left part (4 pi, 7 pi, 8 ya), which segmentation cannot recover.
  - Pits next to glyphs, which cannot be told apart from dots by size.
- **Ready for the desktop app:**
  - `Recognizer` (gated single-crop prediction).
  - The `photo_pipeline.py` command and its output folder: overlay, crops and CSV with explicit UNKNOWN and UNREADABLE rows.
  - Both are usable for a "suggest, then human confirms" workflow.
- **Not ready:**
  - Automatic line finding.
  - Any claim of reading accuracy on other photos, which is untested.
  - Characters outside the class set, such as bhi.
  - Reviewed folder→character mappings.

**Pending / not done in Phase 2:**
- Review of the manual boxes and folder mappings by a qualified reader.
- A second, held-out inscription photo for an honest test.
- An out-of-set or low-confidence "unknown" decision for the classifier.
- Training data from real stone.
