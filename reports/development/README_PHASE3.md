# Brahmi Transcript — Phase 3 handoff (Windows desktop app)

Everything below was built and run on this machine: Windows 11, an RTX 2050, and `.venv`. Inference runs on the CPU.

**Status in one line:**
- **The app runs and Text mode works.** Translations are correct and grounded in the input.
- **Image mode runs end to end from a full photo**, with no region drawing.
- **The OCR is too weak to recover meaningful text from real stone photos.** The held-out Nigali Sagar photo produced no translation, and the failing step is identified below.

## Launch
```powershell
.\.venv\Scripts\pythonw.exe -I BrahmiTranscript.pyw
```
Use `python.exe` instead of `pythonw.exe` to get a console with error output. The window opens in about 1.2–1.9 s (measured).

One-time install. This adds PySide6 to the existing venv, and is already done here:
```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-phase3.txt --extra-index-url https://download.pytorch.org/whl/cu126
```
Command line, using the same inference code as the app:
```powershell
.\.venv\Scripts\python.exe -I -X utf8 brahmi_cli.py text "𑀅𑀁𑀢𑀺𑀬𑀓𑁄 𑀬𑁄𑀦 𑀭𑀸𑀚𑀸"
```
```powershell
.\.venv\Scripts\python.exe -I -X utf8 brahmi_cli.py image photos\nigali_sagar_commons\Nigali_Sagar_Ashokan_inscription.jpg
```
UI self-test: drives the real window and writes screenshots and JSON:
```powershell
.\.venv\Scripts\python.exe -I -X utf8 tests\ui_selftest.py --out results\phase3\ui_test
```
OCR and translation scoring against published readings, run after the fact:
```powershell
.\.venv\Scripts\python.exe -I -X utf8 tests\eval_ocr.py --photo photos\nigali_sagar_commons\Nigali_Sagar_Ashokan_inscription.jpg --ref nigali_sagar --out results\phase3\nigali_sagar_ocr
```
```powershell
.\.venv\Scripts\python.exe -I -X utf8 tests\eval_translation.py
```

**Translation setup:** none needed. Translation is offline: no service, API key or network access. No translation service is used, so there are no live calls to verify.

**Model and data paths:**
- **Recogniser:** `models/glyph_baseline/` (the Phase 1/2 baseline SmallCNN, checkpoint SHA-256 `4afc5bc2…307a`, unchanged).
- **Character map:** `mapping/folder_character_map.csv`.
- **Lexicon:** `brahmi_transcript/data/ashokan_lexicon.csv`.
- **Per-run diagnostics:** `%LOCALAPPDATA%\BrahmiTranscript\runs\…`

## What was built (main files)

| File | Role |
|---|---|
| `BrahmiTranscript.pyw` | launcher |
| `brahmi_transcript/app.py` | PySide6 UI: Text and Image tabs, background worker, stale-result protection, states |
| `brahmi_transcript/page_ocr.py` | full-photo CV: EXIF orientation → scale search → 0/90/180/270 orientation → carved-stroke mask → line chaining (handles curved lines) → glyph grouping → CNN → decoding with gaps and uncertainty |
| `brahmi_transcript/script.py` | Unicode Brahmi ↔ IAST, akshara segmentation, tolerant matching keys |
| `brahmi_transcript/translate.py` + `data/ashokan_lexicon.csv` | offline Ashokan Prakrit → English and Marathi translator, with a source-language check |
| `brahmi_transcript/pipeline.py`, `brahmi_cli.py` | one shared inference path for the UI and the CLI |
| `brahmi_transcript/assets/logo.svg/.ico/.png` | original logo (indigo carved stroke on a stone tablet), used in the header, window and taskbar |
| `mapping/folder_character_map.csv`, `tools/build_folder_map.py`, `mapping/review_sheets/folders_*.png` | proposed character for all 167 folders, with evidence, confidence and review status |
| `recognition/glyph_baseline/recognizer.py` | added `predict_many()` (batched, same gate). Single-crop behaviour is unchanged. |
| `tests/` | reference passages, OCR, translation and UI evaluation scripts, dev variants |
| `photos/nigali_sagar_commons/` | second real photo with `SOURCE.md` (author David Lowry, CC BY 2.0, SHA-1 matches Commons) |

Existing CLIs still work. These were rechecked in `logs/phase3_cli_regression.log`:
- `recognition/glyph_baseline/predict.py` gives the same output.
- The blank-crop regression still scores 627/628.
- `recognition/photo_preprocessing/photo_pipeline.py` reproduces `results/lumbini_line1/predictions.csv` byte-for-byte.

## Character mapping (`mapping/folder_character_map.csv`)
- **Coverage:** every training folder now has a proposed reading, a confidence and evidence:

  | Confidence | Folders |
  |---|---|
  | high | 72 |
  | medium | 49 |
  | low | 45 |
  | unknown | 1 (folder 146) |

  - **High** means a complete, consistent vowel block; 11 of these were also seen on the Lumbini photo.
  - **Low** covers ṅa, jha, ña, ṭa, ṭha, ḍa and ṇa, whose block identity is uncertain.
- **Evidence:** visual comparison with Segoe UI Historic glyphs (`mapping/review_sheets/folders_*.png`) and the dataset's vowel-block order.
- **Review status:** all entries are **PROPOSED, pending review by a qualified Brahmi reader**. The table is consistent with the Phase 1 line-1 proposals (checked in the script).
- **Characters with no class:** bhi, ba (so bu and be), ra, kha, ḍha (so ḍhi), thu, and independent u and o.
  - Decoding marks such glyphs as uncertain or a gap and never fills them in.
  - The "bhi" case still decodes to bhaṃ (folder 123), flagged.
- **Decoding:**
  - Low-confidence mappings and recogniser scores below 0.30 are flagged `uncertain`.
  - An unreadable crop or folder 146 becomes a gap.
  - Recogniser confidence alone is never treated as proof.

## Translation
- **Engine:** an offline lexicon-and-rule translator (100 entries: royal formulae, names, numbers, verbs and particles), producing English and Marathi.
  - The reading is segmented by dynamic programming over aksharas, with tolerant keys for vowel length, retroflex/dental, sibilants, r/l, anusvāra and geminates.
  - Numbers combine with "…vasābhisitena", giving "having been consecrated N years".
  - Enclitic *ca* is moved in front of the word it joins, and English genitives follow their noun.
- **Source-language check:**
  - **Text mode:** text is translated only if at least 50% of its aksharas fall in known words of two or more aksharas. Otherwise the app says the text is not recognised as Ashokan Prakrit. Tested on Brahmi letters that are not Ashokan Prakrit: the error state appears.
  - **Image mode:** the bar is 20%. Below that, the matched words are translated with a warning, and every unmatched stretch shows as `[unread: N signs]`.
  - **Short words in Image mode:** only words of three or more aksharas are used. Short words such as *me*, *dāna* and *pāṇa* were found to match OCR noise and produce invented meaning ("by me", "gift", "living beings") during development, so they are excluded.
  - **No gap filling:** illegible signs are never filled in.
- **OCR alternatives:** a lexicon word may use the recogniser's 2nd or 3rd choice for at most one in three aksharas. It is then flagged "(?)". The engine never invents a glyph.
- **Marathi:** draft glosses written by Claude, **pending review**.
- **Limitation:** the lexicon was written knowing the vocabulary of the three reference passages, so the Text-mode scores below show the engine works on these passages, not that it generalises. Unknown words appear as `[untranslated: …]`.

### Text mode results (input: the published Unicode Brahmi; `results/phase3/translation_eval.json`, `ui_test`)

| Passage | Lexicon coverage | Meaning units from the published English | Marathi key terms | Terms not in the published English |
|---|---|---|---|---|
| Nigali Sagar edict (4 lines; beyond the Lumbini example) | 97% | **12/12** | 5/5 | none |
| Girnar Rock Edict II phrase "Aṃtiyako Yona Rājā" | 100% | **3/3** | 3/3 | none |
| Lumbini edict (all 5 lines) | 93% | **12/13**; the "horse(?)" unit is missed because the Brahmi spells *vigadhabhi* | 4/4 | none |

Nigali Sagar output: "By King Devānaṃpiya Piyadasi, Beloved of the Gods, having been consecrated fourteen years, the stupa of the Buddha Konākamana was enlarged for the second time and having been consecrated twenty years, came in person and worshipped and a stone pillar was set up." The two passages give different translations, as checked in the UI test.

## Image mode results (full photo, no region drawn)

| Photo | Role | Lines found / reference | Signs read / reference | Syllable error (tolerant / exact) | Translation |
|---|---|---|---|---|---|
| **Nigali Sagar** (Commons, David Lowry, CC BY 2.0) | **held-out**: first run with frozen code | 2 / 4 | 29 / 70 | 0.84 / 0.87 | **none**: 0% of the reading matches known words; the UI shows the error and the raw reading |
| Lumbini (Commons) | development photo (Phase 2 tuned on its line 1) | 5 / 5 | 102 / 90 | 0.90 / 0.91 | partial: "[unread: 14 signs] twenty [unread: 85 signs]." / "[14 अक्षरे वाचता आली नाहीत] वीस [85 अक्षरे वाचता आली नाहीत]।" (1/13 units, correct, nothing invented) |

**Exact failing step on the held-out photo: carved-stroke extraction.**
- `photo_pipeline.stroke_mask` (Phase 2, a black-hat threshold on a locally normalised image) finds almost none of the shallow, side-lit letters at their true size of about 55 px. Strong streaks on the pillar also raise the local noise.
- With no strokes, no lines chain at the true scale, so the scale search chose 117 px. It then read two lines of noise.
- See `results/phase3/nigali_sagar_ocr/` for the overlay, diagnostics and `eval.json`.
- No changes were made after this run, so the reported numbers are the first-run numbers.

**Development robustness:** Lumbini variants, `results/phase3/dev_variants_summary.txt`.

| Variant | Scale and orientation | Syllable error |
|---|---|---|
| 0.45× and 0.25× resolution | correct scale (118 and 65.5 px) | 0.81 and 0.80 |
| rotated 90° | detected as 270° | 0.91 |
| rotated 180° | detected as 180° | 0.83 |
| dark gradient | correct | 0.83 |

- **Negative inputs:** blank, noise and a non-image file each give a clear error.
- **What works:** scale and orientation handling.
- **What doesn't:** recognition of carved glyphs, which is roughly 10–20% correct.

## UI verification (`results/phase3/ui_test/`, `ui_selftest.json`)
- **Screenshots:**
  - `00_launched_via_launcher_screen.png`: the documented command, captured from the screen.
  - `01`: first launch.
  - `02`/`03`/`05`: Text results.
  - `04`: Text error.
  - `06`: a narrow 780×580 window.
  - `07`: the empty Image tab.
  - `08_image_result_lumbini` / `08_image_result_nigali_sagar`: the two Image results.
  - `09`: after a mid-run photo switch.
  - `10`: blank, noise and invalid-file errors.
  - `results/phase3/ui_test_scale150/`: Windows scaling at 150%.
  - Each screenshot has a `_screen.png` twin with the real title bar.
- **Fonts:** Segoe UI Historic renders the Brahmi and Nirmala UI renders the Marathi. Font matching was checked, as was the visual output.

| Check | Result |
|---|---|
| Text mode loads no image models | torch not imported after a Text run |
| Repeated Translate clicks (3 Text, 2 Image) | one run each |
| Edit text after a result | result cleared |
| Edit text during a run | stale result not shown |
| Switch photo during a run | the old photo's result is never shown; the final result is for the current photo |
| Blank image | "The image is blank…" |
| Noise image | "No inscription text lines could be isolated…" |
| Non-image `.jpg` | "could not be opened as an image", and Translate is disabled |
| Unsupported text | coverage error state |
| Image text found but not translatable | error panel plus raw reading |
| Keyboard | Ctrl+Enter translates (tested). Ctrl+O, Ctrl+1/2, Tab focus order and Enter on the drop area are implemented but were not exercised by the self-test |
| Window resizing and 150% scaling | result panels scroll; nothing is clipped |

**Measured times on this machine:**

| Step | Time |
|---|---|
| Window shown | 1.2–1.9 s |
| Text translation | 0.03 s |
| First image, including model load (Nigali Sagar, 1470×1102) | 13.8 s |
| Second image, model reused (Lumbini, 3217×3094) | 14.7 s; OCR breakdown: scale search 9.8 s, detect 2.1 s, orientation 0.7 s, recognise 1.5 s |

## Not done / pending
- **Image mode does not yet produce useful translations from real stone photos.**
  - The held-out photo fails at stroke extraction.
  - On the development photo, recognition gets roughly 1 sign in 5–10 right.
  - The most important next task is a carved-stroke detector and recogniser trained on real inscription crops, such as the 23 Lumbini line-1 boxes plus newly annotated Nigali Sagar crops. A synthetic clean-font CNN is not enough.
- **Expert review is pending** for the folder→character map, the lexicon glosses and the Marathi.
- **Not tested:** fully automatic mixed-layout photos, such as several inscriptions or non-text objects in one image, and rotations other than multiples of 90°.
