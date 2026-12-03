# Brahmi Transcript — Phase 6 (Windows desktop release)

Phase 6 built on Phase 5 (`README_PHASE5.md`, `results/phase5/tables.md`) and kept the same window (PySide6). Android was not started, because the desktop photo flow is not finished.

## Launch

```powershell
Set-Location D:\BRAHMNI_PROJECT; .\.venv\Scripts\pythonw.exe -I BrahmiTranscript.pyw
```

**Using the window**
- **Text tab:** paste or type Brahmi, Devanagari or IAST, then press Translate.
- **Type Brahmi:** tick **Type Brahmi with Latin keys** to type phonetic Latin keys; the box fills with editable Unicode Brahmi as you type. The Lexilogos-style key list is in the checkbox tooltip and under the box.
- **Language:** a menu lets you override the automatic language choice.
- **Image tab:** choose a photo, then press Translate.

## Verdict per requirement

| Requirement (Phase 6 spec) | Result | Status |
|---|---|---|
| Flow 1: live phonetic typing → editable Unicode Brahmi | Real keystrokes through Windows SendInput: 4/4 cases with box text exactly as expected and the text sent to translation equal to the box text (v2 build, same typing code as final). On the final build, 3/3 cases passed before a clipboard lock stopped the 4th; a later rerun was refused focus by Windows (details below). Qt-level key events on the final build: 2/2. 14/14 key→Brahmi conversions. | **Pass** (final-build OS rerun needs you, see below) |
| Flow 2: Brahmi → clean English and Marathi in source order | The exact regression is fixed in Brahmi and IAST: 0 merged names, 0 misplaced lines, 0 unsupported meanings (12/12 regression cases). Development passages: EN 50/52 meaning units, MR 17/17 terms. | **Pass** for the regression and the four development inscriptions. **Partial** beyond the lexicon: the held-out texts recover only 0.166 of meaning terms. |
| Flow 3: full photo → accurate reading → EN + MR, no boxes or choices | Fully automatic, with no boxes, line choice or glyph correction. No invented meaning on any photo. | **Not ready** |
| ≥ 90 % character accuracy on reserved clear images | Fresh set 2 (final OCR): 73.3 % (printed 69.2 %, rendered handwriting 100 %). Fresh set 1 (v1 build): 83.1 % (printed 79.7 %, rendered handwriting 100 %). | **Fail** for printed text. **Pass** only for rendered handwriting (11 images). |
| Real stone: per-photo line recall, extra lines, syllable/character error, meaning EN + MR | Fresh photos: lines found 18/20, extra lines 3, mean syllable error 0.79 on the 8 scorable photos. Meaning recovered: 0 EN / 0 MR on all 11. | **Reported, not ready** |
| Translations match cited meanings before the photo flow is called ready | Not met. The photo flow is **not** called ready. | — |
| Zero merged names / misplaced lines / unsupported meanings on regression inputs | 0 / 0 / 0 | **Pass** |
| Short text (two characters, one line) is never discarded | 𑀔𑀕 is read as *khaga*. The two-letter printed *rāma* photo is now found (Phase 5 found no text). | **Pass** |
| Scripts and languages separated, with an override and no universal-support claims | Support table below | **Done** |

## What changed (files)

**App and backend (`brahmi_transcript/`)**
- **`typing.py`** (new): `BrahmiEdit`, which composes Brahmi in place while you type. It handles long vowels, conjuncts, explicit virama (`&`), zero-width non-joiner (`x`), spaces, newlines, cursor moves, Backspace, undo and paste. Pasted Latin is converted; pasted Brahmi is kept as is.
- **`phonetic.py`** (new): the Lexilogos key scheme (from `sources/lexilogos/car_brah.js`) plus the Old Tamil letters ḻ ṟ ṉ ĕ ŏ.
- **`compose.py`** (new): the sentence composer.
  - Sentences follow source lines.
  - Clauses split at verbs, and case endings give roles.
  - Passives become active voice.
  - It handles negation, the optative of "be", articles, the royal formula, and Marathi postpositions and agreement.
  - Image mode never turns OCR guesses into names. A partly read OCR clause shows only its supported glosses, with "…" for unread parts.
- **`languages.py`** (new): detects the language (Ashokan Prakrit, Old Tamil, Sanskrit) and accepts your override. Old Tamil uses an experimental glossary (English only). Sanskrit is read but not translated.
- **`translate.py`**:
  - Line tracking. Unknown words merge only within one typed word.
  - No word is joined across a line end, except one attested word broken by an inscription line (Barabar *duva|dasa* = twelve).
  - Image-mode words count for meaning only when spelled as in the lexicon, optionally with an enclitic.
- **`prakrit.py`**: an exact-spelling preference and the -ā plural.
- **`pipeline.py`**: the engine order (phase6 > phase5 > ...) and the language parameter.
- **`learned_ocr5.py`**: the two-model ensemble and new scale-score weights.
- **`app.py`**:
  - New controls: the phonetic-typing checkbox, the language menu and the key help.
  - Ctrl+1 focuses the Brahmi box.
  - The text sent to translation is logged to `%LOCALAPPDATA%\BrahmiTranscript\last_text_input.json`.
  - New subtitle, and an Image-mode message when no translation is possible.
- **Data:** `data/verb_forms.tsv` (new, about 60 verb forms), `data/old_tamil_glossary.tsv` (new), and `data/prakrit_stems.tsv` (satta, sukhita, sabba/sabe, pāṇa, om, iyaṃ/ayaṃ).

**Recogniser and diagnosis**
- **`recognition/page_ocr/recognizer5.py`:** loads every architecture, adds the ensemble recogniser and decodes the conjunct (subjoined-consonant) head.
- **`recognition/inscription_ocr/`:** the diagnosis scripts (`diag_crops.py`, `diag_stats.py`, `phase6_ref.py`).
  - Data: real-crop harvesting (`harvest_real.py`) and rendered conjuncts (`clusters.py`, `synth_clusters.py`).
  - Recognisers: `recognizer6.py`, with relief augmentation, a ResNet-18 option and the subjoined-consonant head.
  - Model selection: `eval_val.py`, `select_pipeline.sh`.
  - Fresh clear test sets: `make_clear_test6.py`, `make_clear_test6b.py`.

**Tests and tools**
- **`tests/`:**
  - `regression_p6.json`, `eval_p6_text.py`, `eval_p6_tamil.py`, `eval_p6_image.py`;
  - `os_typing_test.py`, `ui_run_cases.py`, `ui_cases_*.json`;
  - `reference_p6_final.json`, `line_bands.json` (new bands for the fresh photos), `clear_p6/`, `clear_p6b/`.
- **`tools/`:** `freeze_p6.py`, `report_p6.py`, `summ_select_p6.py`.
- **Models:** `models/inscription_ocr/recognizer_p6_small`, `recognizer_p6_r18`, `recognizer_p6b_conj`, and `models/inscription_ocr/selected/` (`selected.json` and the freeze records `freeze_v1_C4.json`, `freeze.json` = v2, `freeze_v21.json`, `freeze_v22.json`).

## Before / after: the same inputs in the old and new app

Phase 5 app (`results/phase6/baseline/ui/`) against the final Phase 6 app (`results/phase6/after_baseline_cases/`). Both runs used the same case file, `tests/ui_cases_baseline.json`.

| Input | Phase 5 English card | Phase 6 English card |
|---|---|---|
| Regression, IAST or Brahmi: *sāi salpure / om salpure / rāhul / kiraṇ / rohan / sabe pāṇā na hantaviyā / sabe sattā sukhitā hontu* | ‹sāi› ‹salpureom› ‹salpurerāhulkiraṇrohansabe› but not should be killed ‹sabe› seven ‹sukhitā› let it be. | Sāi Salpure / Om Salpure / Rāhul / Kiraṇ / Rohan / No living being should be killed. / May all beings be happy. |
| (same, Marathi card) | ‹साइ› ‹सल्पुरेओम्› … परंतु नाही मारावे ‹सबे› सात ‹सुखिता› व्हावे। | साइ सल्पुरे / ॐ सल्पुरे / राहुल / किरण / रोहन / कोणत्याही प्राण्याला मारू नये। / सर्व प्राणी सुखी होवोत। |
| 𑀔𑀕 (two characters) | reading *khaga*, no translation | unchanged (correct) |
| Lumbini photo | ‹so?ye?nadi?ya?dasinaṃ› by the king twenty (just) ‹sābhisipe?› … will cause to be born … (raw OCR tokens and a wrong meaning in the main text) | … by the king twenty … / … and a stone pillar … (supported words only; the raw OCR is in the notes) |
| Sarnath full / close, Barabar photos | reading only | reading only (no false meaning) |
| Printed *rāma* photo | no text found | reading *rā?ma* (short text is kept) |
| Printed *kuṇāla*, *aśoka* photos | *kuna?ma?*, *aso?ka* | unchanged: *kuṇāla* is still misread |

## §1 Diagnosis (three-way, kept as regression inputs)

These are the Phase 5 baseline outputs, saved in `results/phase6/baseline/`.
- **Text regression:** the exact case merged names ("salpureom"), made "seven" out of *sattā*, and mixed raw tokens into the translation.
- **Photos:** Sarnath and Barabar gave readings with no usable meaning.

Each failing photo was tested three ways (`recognition/inscription_ocr/diag_crops.py`, `datasets/inscription_ocr/diag/stats.json`):

| Photo | 1. Full image: reference aksharas with an aligned detection box | 2. Verified glyph crops through the recogniser (top-1 tolerant / exact, top-3) | 3. Published reading straight through translation |
|---|---|---|---|
| Sarnath (full pillar) | 140/256 (0.55) | 0.63 / 0.51, top-3 0.80 | translated (Text mode) |
| Sarnath (close) | 37/133 (0.28) | 0.63 / 0.37, top-3 0.89 | translated |
| Barabar II | 24/37 (0.65) | 0.50 / 0.33, top-3 0.75 | translated, after the line-end fix: "…twelve years, gave this cave to the Ājīvikas in the Khalatika mountain." |
| Lumbini | 74/90 (0.82) | 0.72 / 0.61, top-3 0.81 | translated: 13/13 Lumbini units in Phase 6 |

**Conclusion:** losses come from both stages. Detection misses 18–72 % of the aksharas, and the recogniser's first choice on verified crops is right only 50–72 % of the time (tolerant). Translation of the published readings works. So the photo failure is an OCR problem, not a translation problem.

## §2 Photo OCR

### Why the 460 Phase 5 crops did not help
- **Self-confirming selection:** a crop was kept only when the old model already agreed with the alignment, so 78 % were already read correctly and taught little.
- **Narrow coverage:** three sites, with frequent aksharas over-represented.
- **Tiny validation set:** model selection was nearly random among close candidates.
- **Alignment labels on blurry crops were often wrong:**
  - Training sites: only 8 of 46 disagreeing labels were plausible when viewed.
  - Development photos (Sarnath close-up): 21 of 29 were plausible.
  - These checks were done by the build, not an expert (`datasets/inscription_ocr/real/verified_real.json`).

Phase 6 replaced them with crops whose labels are fixed by neighbouring aksharas in the alignment (`recognition/inscription_ocr/harvest_real.py`):
- **Training:** 275 harvested, **237 kept** after checking (`datasets/inscription_ocr/real/train/manifest_checked.csv`).
- **Development:** 145 harvested, **137 kept**, used only for validation (`datasets/inscription_ocr/real/dev/manifest_checked.csv`).

Each row keeps its source photo, alignment confidence and label status. "Agree" crops were not individually viewed.

### Training data by type (selected conjunct model `recognizer_p6b_conj`)

| Kind | Crops | Note |
|---|---|---|
| clean (Phase 4 glyph images) | 2,212 | from training splits only |
| rubbing / plate | 1,214 | |
| synthetic (rendered with degradation) | 4,840 | training font only |
| synthetic_print (rendered print, style-varied, conjuncts) | 8,860 | Noto Sans Brahmi; the test sets use Segoe UI Historic |
| photo_real (checked real stone crops) | 237 | training sites only |

Validation: clean 437, rubbing 43, photo_manual 20, photo_auto 31, photo_real 137. No crop, view or rubbing of a test inscription (Lumbini is the validation site; the `photos/final_p6` sites) entered training or tuning.

### Candidates compared on development data, then frozen

`tools/summ_select_p6.py`; character accuracy on clear sets; mean syllable error over 5 development photos.

| Candidate | clear_dev | clear_reg5 | stone_dev syllable error |
|---|---|---|---|
| C0 Phase 5 model, Phase 5 scoring | 0.982 | 0.885 (lines 0.967, 2 extra) | 0.606 |
| C1 Phase 5 model, new scale score | 0.982 | 0.879 (lines 1.0, 0 extra) | 0.606 |
| C2 p6_small | 0.973 | 0.873 | 0.581 |
| C3 p6_r18 (ImageNet ResNet-18) | 0.964 | 0.824 | 0.647 |
| C4 ensemble p5a + p6_small (**v1**) | 0.991 | 0.885 | 0.592 |
| **C5 ensemble p5a + p6b_conj (v2, final)** | 0.991 | 0.879 | **0.571** |
| C6 p6b_conj alone | 0.991 | 0.855 | 0.573 |

**How v1 and v2 were frozen and tested:**
- v1 (C4) was frozen first and tested on fresh clear set 1 (`tests/clear_p6`).
- Set 1 had then been examined, so the conjunct round (p6b) was compared on development data and frozen as **v2** (C5, `freeze.json` 22:41:51).
- v2 was tested on a **new** fresh set 2 (`tests/clear_p6b`, frozen 22:23:31 before p6b was trained) and on the fresh photos.
- The old engines (Phase 4, Phase 5) remain selectable and were run on the same sets.

### Reserved clear images

These are rendered (synthetic) images, not camera photos; per-image tables are in `results/phase6/tables.md`.

| Set | Engine | Char accuracy | Printed | Rendered handwriting | Lines found | Extra lines |
|---|---|---|---|---|---|---|
| Fresh set 2 (16 images) | Phase 4 | 0.067 | 0.154 | −0.5 | 1.0 | 405 |
| | Phase 5 | 0.705 | 0.659 | 1.0 | 1.0 | 3 |
| | **Phase 6 v2** | **0.733** | **0.692** | **1.0** | **1.0** | **0** |
| Fresh set 1 (19 images) | Phase 4 | 0.032 | | | | |
| | Phase 6 v1 | 0.831 | 0.797 | 1.0 | 1.0 | 0 |

**Printed errors on fresh set 2:**
- **Conjuncts in an unseen font lose their second consonant:** mitra→mita, putra→puta, iṃdra→iṃda, sattva→sata.
- **Rare conjuncts are unread:** lakṣmī, ujjvala.
- **Font-specific confusions:** ha→pha, ja→ṅa (hari→phari, jaya→ṅāya, lājā hevaṃ āhā→lāṅā phevaṃ āphā).

The conjunct head, trained on Noto renders, did not transfer to Segoe UI Historic. "Handwritten" here means lines composed from the handwritten-glyph dataset's test split, not camera photos of handwriting. No real handwritten photos with a verified reading were available.

### Real stone and metal photos

Per photo; final OCR (v2 = v2.2). The full table with Phase 4 and Phase 5 is in `results/phase6/tables.md`.

**Scoring rules:**
- Bands for the fresh photos were marked by eye after the freeze, from the visible text only.
- Syllable error is the akshara edit distance over the reference aksharas, tolerant / exact.
- Character error is the code-point edit distance on Brahmi Unicode.
- Meaning is content-term recall against the cited translation. The fresh references give no Marathi.

**Fresh set (`photos/final_p6`, 11 photos, 7 inscriptions, 5 varieties)**

| Photo | Variety | Lines found / ref | Extra lines | Syllable error tol / exact | Char error | EN meaning | MR meaning | Unsupported |
|---|---|---|---|---|---|---|---|---|
| gujarra_rock_01 | Ashokan | 1/1 | 0 | 0.94 / 1.00 | 0.92 | 0/14 | none | 0 |
| jambai_cave_01 | Tamil-Brahmi | 1/1 | 0 | 0.63 / 0.68 | 0.57 | 0/6 | none | 0 |
| jambai_cave_02 | Tamil-Brahmi | 1/1 | 0 | 0.79 / 0.89 | 0.62 | 0/6 | none | 0 |
| kondana_facade_01 | Satavahana-period | 1/1 | 1 | 0.60 / 0.80 | 0.74 | 0/3 | none | 0 |
| kondana_facade_02 | Satavahana-period | 1/1 | 0 | 0.47 / 0.67 | 0.57 | 0/3 | none | 0 |
| mathura_mat_statue_01 | Kushan | 1/1 | 0 | 0.94 / 0.94 | 0.86 | 0/5 | none | 0 |
| mathura_mat_statue_02 | Kushan (small in frame) | 0/1 | 0 | 1.00 / 1.00 (no text found) | 1.00 | 0/5 | none | 0 |
| mehrauli_pillar_01 | Gupta | 5/5 | 0 | n/a (partial: visible span unknown) | n/a | 0/78 | none | 0 |
| mehrauli_pillar_02 | Gupta | 6/6 | 0 | n/a (partial) | n/a | 0/78 | none | 0 |
| wsatrap_coin_01 | Western Kshatrapa | 1/1 (coarse band) | 0 | 0.93 / 0.93 | 0.93 | 0/6 | none | 0 |
| garuda_silver_coin_01 | Gupta | 0/1 (coarse band) | 2 | n/a (partial) | n/a | 0/4 | none | 0 |

- **Totals for Phase 6:** lines 18/20, extra lines 3; mean tolerant syllable error 0.79 on the 8 scorable photos.
- **Phase 5:** lines 19/20, 3 extra lines, error 0.81.
- **Phase 4:** lines 18/20, **419** extra lines.

Every photo ends in a reading only, or in the "no readable text" message (mathura_02). No meaning was recovered, and none was invented.

**Development photos (v2.2)**

| Photo | Lines | Extra | Syllable error | EN units | MR terms | Output |
|---|---|---|---|---|---|---|
| Lumbini | 5/5 | 0 | 0.37 / 0.42 | 2/13 | 1/4 | "… by the king twenty … / … and a stone pillar …" |
| Nigali Sagar | (no bands) | — | 0.47 / 0.56 | 0/12 | 0/5 | "… by the king and …" |
| Sarnath (full) | 7/8 | 1 | 0.64 / 0.70 | 0/18 | 0/4 | reading only |
| Sarnath (close) | 3/4 | 1 | 0.76 / 0.85 | 0/18 | 0/4 | reading only |
| Barabar II | 3/4 | 0 | 0.62 / 0.68 | 0/9 | 0/4 | reading only |

The Phase 5 reserved photos are now regression (8 photos): syllable error 0.56–2.67, no meaning recovered, no unsupported additions.

**Why stone fails, and the data that is missing:**
- Many more checked real crops per akshara, from many sites and lighting conditions. 237 is far too few.
- Expert-verified line and glyph positions for training sites.
- Real camera photos of printed and handwritten Brahmi with verified text.
- Detection of small text in a large scene (mathura_02).
- Circular coin legends (garuda coin).

## §3 Translation and layout (Text mode)

- **Regression** (`tests/regression_p6.json`; references with PTS dictionary citations in `sources/pts_dictionary/`): 12/12, with 0 merged names, 0 misplaced lines, 0 unsupported meanings.
  - The exact case appears above, in IAST and Brahmi.
  - Names stay intact and in order, in Roman and Devanagari, with a note listing them.
  - *sabe pāṇā na hantaviyā* → "No living being should be killed." / "कोणत्याही प्राण्याला मारू नये।": the negation is kept.
  - *sabe sattā sukhitā hontu* → "May all beings be happy." / "सर्व प्राणी सुखी होवोत।".
  - The suite has 6 cases, each in IAST and Brahmi: the names-and-sentences case above; a name in a sentence ("Mahiṃda had this Dhamma inscription written."); the royal formula ("King Piyadasi, Beloved of the Gods, says thus."); the Barabar reading on one line ("…twelve years…"); two characters (*khaga*, reading only); and an unfamiliar name (*kuṇāla*, reading only).
- **Development passages:**

| Passage | Typed Brahmi: EN units / MR terms | Published reading: EN units / MR terms | EN fluency (manual) | MR fluency (manual) |
|---|---|---|---|---|
| Lumbini | 12/13 / 4/4 | 13/13 / 4/4 | typed 2/3 (one merged unknown word, muddled second line); published 3/3 | 2/3 |
| Nigali Sagar | 12/12 / 5/5 | 9/12 / 4/5 | 2/3 (typed: "worshipped twenty …"; published: "King Piyadasi which …", the untranslated word *Thubedutyam*) | 2/3 |
| Barabar II | 9/9 / 4/4 | 9/9 / 4/4 | 3/3 | 3/3 |
| Sarnath | 17/18 / 4/4 | 17/18 / 4/4 | **1/3**: word-by-word, not fluent | **1/3** |
| **Total** | **50/52 / 17/17** | **48/52 / 16/17** | | |

  - The automatic fluency checks (`tests/eval_p6_text.py`: no raw tokens, no glosses in parentheses, no doubled words, sentence form, few placeholders) score 1.0. They are surface checks only; the manual grades above are mine (non-expert, 3 = natural).
  - "Units" are hand-written meaning units per passage (`tests/meaning_units.py`), matched in the English. "Terms" are key Marathi words.
- **Held-out Phase 5 texts** (32, now regression): content-term recall 0.166, with 113 *candidate* unsupported terms. These are surface mismatches against free translations, not checked by hand. Recall is low because most vocabulary of non-Ashokan inscriptions is not in the lexicon.
- **Layout:** the English and Marathi cards contain only the translation.
  - Readings, untranslated words, OCR guesses and uncertainty notes go in the reading card and the notes line.
  - No coverage percentage is shown, and none blocks a translation.
  - Unread parts appear as "…".

## §4 Varieties, languages and typing

**Support table**

Script variety and language are separate settings. "Supported" means tested here with cited references; nothing beyond this table is claimed.

| Script variety | Language | Typing (Latin keys) | Paste / reading | English | Marathi | Photo OCR |
|---|---|---|---|---|---|---|
| Ashokan Brahmi | Ashokan / Pali Prakrit | supported: 14/14 conversions; OS keystrokes 4/4 | supported | **supported** for lexicon vocabulary: development 50/52; held-out recall 0.17 | **supported** for lexicon vocabulary: 17/17 | **not ready**: syllable error 0.37–0.94 |
| Tamil-Brahmi | Old Tamil | supported: ḻ ṟ ṉ ĕ ŏ keys | supported | **experimental**: 10 cited texts, detection 9/10, term recall 0.10; output is mostly names | none | **not ready**: Jambai 0.63–0.79 |
| Later Brahmi (Satavahana, Kushan, W. Kshatrapa) | Prakrit | same keys | supported (same Unicode block) | Ashokan vocabulary only; Satavahana coin legend: 0/5 | none | **not ready**: 0.47–1.0 |
| Gupta Brahmi | Sanskrit | same keys | supported | **not translated**: Sanskrit is detected and the reading shown; no Sanskrit data is shipped | none | **not ready**: lines found 11/11 on the pillar, characters not scorable; coin legend missed |
| any | override | **Language** menu: automatic / Prakrit / Old Tamil / Sanskrit; tested 5/5 | | | | |

**Typing ("Type Brahmi")**
- **Keys:** follow the Lexilogos Brahmi and Tamil-Brahmi keyboards (`sources/lexilogos/car_brah.js`), listed in the tooltip and the help line under the box.
- **Tested in the real Windows app** with OS keystrokes (`tests/os_typing_test.py`):
  - the short name *rAhul&* → 𑀭𑀸𑀳𑀼𑀮𑁆;
  - Backspace editing *kir⌫⌫iraN* → 𑀓𑀺𑀭𑀡;
  - the multi-line passage *sabe pANA na hantaviyA⏎sabe sattA sukhitA hontu*;
  - the full 7-line regression.
- **Checks:** each case compares the box text (read back with Ctrl+A, Ctrl+C) with the expected Unicode, and the text actually sent to translation with the box text. Both matched in 4/4 cases (`results/phase6/os_typing_v2pre/`).
- **Pasting:** Unicode Brahmi paste is unchanged. Pasted Latin is converted when typing mode is on.

## §5 Verification in the real Windows app

**Live app, final build**
- `tests/ui_run_cases.py` with `tests/ui_cases_phase6_final.json`: 28 cases, with every card's text and a screenshot (`results/phase6/ui_final/`).
- The cases cover:
  - typing: a short name and a multi-line passage;
  - pasting: the regression in Brahmi and IAST, two characters, an unfamiliar name, a name in a sentence, the 100+ character Lumbini passage, Barabar, Tamil-Brahmi letters;
  - photos: 4 rendered clear images, 3 development stone photos and all 11 fresh photos.
- **Timing:** Text-mode translations take 0.03–0.08 s (the first one after start-up, 0.4 s). Photos take 1–20 s (GPU).

**Screenshots** (`results/phase6/screenshots/`)
- **Typing:** `typing_1/2` (OS keystrokes, v2 build); `typing_3/4` (final build).
- **Direct entry:** `direct_1_regression_brahmi`, `direct_2_lumbini_passage`, `direct_3_barabar_twelve_years`.
- **Photos:** `photo_1_printed_names`, `photo_2_rendered_handwriting`, `photo_3_stone_lumbini_partial`, `photo_4_fresh_kondana`, `photo_5_fresh_no_text_found`.

**OS keystroke test on the final build**
- **Run 1:** the box text and the sent text matched for cases 1–3. Case 4 stopped because another program held the clipboard.
- **Run 2:** Windows refused to bring the app to the front (another window was active), so the test typed nothing.
- The test now never forces focus. It retries clipboard reads and always restores the clipboard and closes the window.
- The typing code is byte-identical to the v2 run that passed 4/4. To rerun it while not using the PC:

```powershell
Set-Location D:\BRAHMNI_PROJECT; .\.venv\Scripts\python.exe -I -X utf8 tests\os_typing_test.py --out results\phase6\os_typing
```

## Reproducible failures

1. **Printed conjuncts in an unseen font** lose the subjoined consonant:

   ```powershell
   Set-Location D:\BRAHMNI_PROJECT; .\.venv\Scripts\python.exe -I -X utf8 tests\eval_p6_image.py --set clear_test6b --engines phase6 --out tmp\repro_clear6b
   ```

   See `q_mitra`, `q_putra`, `q_sattva`, `q_lakshmi`, `q_ujjvala`.
   - **Stage:** recognition.
   - **Missing:** real or varied-font conjunct samples.
2. **ha→pha and ja→ṅa** in Segoe UI Historic: `q_hari`, `q_jaya`, `q_passage`. Same command.
3. **Stone photos are misread at the syllable level.** Run `tests\eval_p6_image.py --set stone_final6 --engines phase6 --out tmp\repro_final6`. Tolerant syllable error is 0.47–1.0.
   - **Stage:** detection and recognition.
   - **Missing:** checked real crops, expert line and glyph positions.
4. **Small text in a large scene** is not found: `photos/final_p6/mathura_mat_statue/mathura_mat_statue_02.jpg` → "There is no readable Brahmi text to translate."
5. **Circular coin legend missed:** `garuda_silver_coin_01.jpg`. Two detections fall outside the reverse face.
6. **Sarnath Text-mode translation is word-by-word.** Paste the Sarnath reading from `tests/reference_passages.json`.
   - **Stage:** composer.
   - **Missing:** clause-level grammar for long edicts.
7. **Text outside the lexicon translates poorly:** held-out recall 0.166 (`tests\eval_p6_text.py`).
8. **Old Tamil output** is mostly capitalised names (`tests\eval_p6_tamil.py`).
9. **Caps Lock on:** the key scheme is case-sensitive (A = ā, T = ṭ), so typing with Caps Lock on gives wrong letters. The app does not warn. (The OS test now compensates; it does not change your Caps Lock state.)

## Process notes and disclosures

- **Fixes made after the fresh tests (v2 → v2.2, `models/inscription_ocr/selected/freeze_v22.json`).** No detector, recogniser, OCR parameter or scoring change was made, so the OCR output and every character or syllable figure above is from the frozen v2 build. Only `translate.py` and `compose.py` changed:
  - **Text mode:**
    - The Barabar line-break number (*duva|dasa*: "ten … two" → "twelve").
    - "set up the and a stone pillar" → "set up a stone pillar".
  - **Image mode, precision:**
    - Only lexicon-attested spellings count for meaning. This removed "Twenty will be born" at Lumbini and "from the path also" at Sarnath, both seen on development photos.
    - A pronoun and enclitic misread from inside a longer word (Nigali "by that") is no longer used.
    - An OCR line of unknown words no longer becomes a name. This was prompted by the output "Lāṅāphevaṃāphā" on the reserved set `clear_p6b/q_passage`; the OCR figures for that set are unaffected.
  - Every affected evaluation was re-run (`*_v22` folders).
- **Fluency checker change:** v2.2 ends a line that finishes with an unread part as "…" instead of "….". The sentence-form check now accepts "…" as final punctuation.
- **Clear sets:** set 1 was examined after the v1 test, so v2 was judged on the fresh set 2. Candidates C4–C6 were also scored on set 1 (equal: 0.831); C5 was chosen on development stone error.
- **Jambai:** it is in both the Old Tamil text evaluation and the fresh photo set. The Old Tamil detection rule (consonant-final words + glossary) was written after Jambai was misdetected in the text evaluation, so Jambai's language detection is not a blind result. (The photo OCR for Jambai never gave text good enough for detection.)
- **Line bands:** bands for the fresh photos were marked by me, a non-expert, after the freeze.
  - mehrauli_pillar_01 shows 5 distinguishable rows; the reference lists 6.
  - Each coin's band is the whole reverse face.
  - The pillar photos and the Gupta coin show an undetermined part of each line, so their character errors are not computed.
  - The Jambai reference is a simplified Latin rendering, normalised only aa→ā, ii→ī, uu→ū.
- **Your clipboard was overwritten twice by the OS typing test and not restored.**
  - The first time was in an earlier run this session, before the save/restore code existed.
  - The second time was today's interrupted final-build run, which left the test's Brahmi text on the clipboard.
  - If Windows clipboard history (Win+V) is on, the earlier content may still be there.
  - The test now restores the clipboard in all cases.
- **Leftover app window:** the interrupted run also left an app window open, which I closed. No other window received keystrokes; the test checks the foreground window before every key.
- **Fresh photos:**
  - 7 inscriptions, below the target of 8. No licensed camera photo of modern printed or handwritten Brahmi with a published reading was found.
  - The Gujarra reference is a term gloss, not a sentence translation.
  - The coin references are catalogue type legends, which a specimen may show incompletely.
  - Sources, licences and authors are in each `photos/final_p6/*/meta.json`.
- **Disk:**
  - Drive C: has about 1.8 GB free, which caused one training crash (p6_small at epoch 12; best.pt kept) and GPU/CPU memory fallbacks. Temporary files were kept on D:.
  - Two leftover download caches can be deleted:
    - `<session scratchpad>\cache` (7 MB)
    - `D:\tmp_brahmi_p6_cache` (0.4 MB)

## Outstanding expert-review items

1. **Real crop labels:** the 237 training and 137 development crops (`datasets/inscription_ocr/real/*/manifest_checked.csv`) are alignment-derived. The accepted "disagree" labels were checked only by a non-expert.
2. **New lexicon entries and glosses:** `data/verb_forms.tsv` (about 60 forms) and the `prakrit_stems.tsv` additions (satta, sukhita, sabba/sabe, pāṇa, om, iyaṃ/ayaṃ). Also the regression references for the two sentences.
3. **Marathi phrasing**, for example "लुम्मिनी गाव करमुक्त केवळ आठवा हिस्सा देणारे केले", "लिहविला / लिहवला", and the postposition and agreement rules in `compose.py`. A native speaker should review them.
4. **Old Tamil:** the glossary (`data/old_tamil_glossary.tsv`) and the detection rule.
5. **Fresh-photo references:**
   - the visible span on the pillar and coin photos;
   - the 5 vs 6 rows on mehrauli_pillar_01;
   - the Jambai transliteration;
   - Kondana's 1880 reading (*Kanvasa* vs *Kanha*).
6. **Sanskrit translation:** whether to add it for Gupta-era inscriptions, which needs a Sanskrit lexicon and grammar.
7. **Printed-font robustness:** a decision on training with several Brahmi fonts (licensing) and on collecting real photos of printed and handwritten Brahmi.

## Where results are

- **Tables:** `results/phase6/tables.md` (generated by `tools/report_p6.py`).
- **Image evaluations:** `results/phase6/clear_test6b`, `clear_test6`, `stone_final6`, `stone_final6_v22`, `stone_dev_v22`, `stone_reg5_v22`.
- **Text evaluations:** `text_eval_v22`, `tamil_eval_v22`.
- **App runs:** `ui_final`, `after_baseline_cases`, `baseline/`.
- **Typing:** `os_typing_v2pre`.
- **Model selection:** `select/C0…C6`.
- **Logs:** `logs/phase6_*.log`.
