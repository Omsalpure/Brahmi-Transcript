# Brahmi Transcript 8.2 — Windows desktop handoff

**Build ac9d3d793f76** (SHA-1 over the code, vocabulary and model-selection files; shown in About and recorded in every
UI run). Android work has not started and waits for your review.

| Area | Verdict |
|---|---|
| Design match with your reference | **Matches closely**, with the differences listed in section 5 |
| Demo set, Word Lookup → Photo | **50 / 50** (all UI checks passed) |
| Demo set, Translate → Image | **50 / 50** (all UI checks passed) |
| Your Sai Salpure screenshot | **Pass in both workflows**: "Sai Salpure" and "साई सालपुरे" |
| General Text Translate checks | **Pass** (section 3) |
| Real inscription photos | **Not ready**: readings only; at most a partial gloss (Lumbini); no inscription is translated as a whole |
| Independent web word images (not in the demo) | **Not ready**: 0 of 26 correct, 25 rejected with a message, 1 wrong word |

The 50/50 scores apply to the curated demo set only (`demo/word50/SELECTION.md`: images were kept after a screening
read). They are not a measure of photo accuracy in general.

## 1. Launch

PowerShell, from the project folder:

```powershell
cd D:\BRAHMNI_PROJECT
.\.venv\Scripts\pythonw.exe -I BrahmiApp.pyw
```

Command Prompt:

```bat
cd /d D:\BRAHMNI_PROJECT
.venv\Scripts\pythonw.exe -I BrahmiApp.pyw
```

Both commands start the same launcher; the launcher case of the smoke test ran it on this build. The launcher showed the window with the build identifier in about 2 s
(smoke case `ui_launcher_process`). The window opens maximized on screens narrower than 1,600 px. When restored, it fits
the work area: checked on this machine at 1920×1020 physical pixels and 125 % scaling with the same window code (the repeat capture at the end of the final chain failed to save its image)
(`results/phase8b/final/launched_window_*.png`).

- Vocabulary: `data/dhamma_lipi_words.csv` (3,000 entries, unchanged).
- Verified additions: `data/dhamma_lipi_words_supplement.csv` (6 entries).
- Names list: `data/dhamma_lipi_names.csv` (5 names).
- Demo pack: `demo/word50/` (`images/`, `words.csv`, `manifest.csv`, `SELECTION.md`, `expected.json`).

## 2. Translate → Image now gives the Word Lookup result

**Where the two workflows split.** Translate read every photo with the general page reader (Phase 6 recogniser plus a
second reader) and then the Prakrit phrase translator. That path never consults the 3,000-word list, and it refuses
to build meaning on uncertain signs. So the tree photo read "jhāḍa" with empty English and Marathi cards, while Word
Lookup's word reader (FactorNet7 plus alignment against the list) returned "tree, plant" / "झाड".

**The fix** (`dhamma_lipi/photo_route.py`, called from the Translate photo worker in `brahmi_transcript/app.py`):

- Translate still reads every photo with the general page reader first.
- When that page holds one short line (at most 14 signs), or when no text was found, the shared Word Lookup reader
  also runs. It is the same instance and the same decision rules (`WordOCR.read` and `respond.photo_response`), with
  the dev-tuned thresholds in `models/word_ocr/selected/selected.json`.
- Its result is used only when every word is confirmed as a list word or a listed name, on one line, with at most
  three words.
- An ambiguous, unreadable, out-of-list or multi-line result leaves the general Translate result unchanged. A
  recognised fragment is therefore never shown as the translation of an inscription, and the 3,000-word list never
  limits general translation.
- Source language:
  - *Auto Detect* uses every list entry.
  - *Ashokan / Pali Prakrit* accepts only attested Ashokan words and listed names.
  - *Later Prakrit*, *Old Tamil* and *Sanskrit* never use the list, because it holds Marathi and Ashokan words only.
- The cards show:
  - Reading: the Brahmi word, its Roman reading and its Devanagari reading, one per line.
  - English: "jhāḍ — tree, plant".
  - Marathi: "झाड".
  - For a name: "Sai Salpure — name" and "साई सालपुरे — नाव".
  - A note names the list entry or the name.
- Raw OCR, alternatives, scores, the word route's decision and timing are in Diagnostics.

Only the image pixels are used. Filenames, hashes and stored answers play no part.

The earlier desktop flags were reproduced on this build:

| Earlier flag | Now |
|---|---|
| Stale output when switching photos | **Pass.** A new photo clears the cards at once; the earlier result never appears (cases `lk_stale_switch_photo`, `tr_stale_switch_photo`). |
| Blurry image | **Pass.** Translate: "No Brahmi text was found in this image." Word Lookup: "not readable". No meaning is invented. |
| UI slowdown on the Lumbini photo | **Pass.** Largest UI pause 176 ms against the 250 ms limit. |

## 3. Results on this build

Runs used the real window: the input, button and card widgets of the app, driven by Qt key, mouse, clipboard and
drag-and-drop events. Photos were dropped onto the upload area and read with the visible button.

| Check | Result | Where |
|---|---|---|
| 50 demo images, Word Lookup → Photo (reading + English + Marathi) | **50 / 50**; runner incl. UI checks 50 / 50 | `demo/word50/REPORT.md`, `report.csv` |
| 50 demo images, Translate → Image (reading + English + Marathi) | **50 / 50**; runner incl. UI checks 50 / 50 | `demo/word50/REPORT_TRANSLATE.md`, `report_translate.csv` |
| Your Sai Salpure screenshot, Word Lookup | "Sai Salpure — name" / "साई सालपुरे — नाव" | smoke `reg_owner_name_screenshot_lookup` |
| Your Sai Salpure screenshot, Translate → Image | Reading 𑀲𑀸𑀈 𑀲𑀸𑀮𑀧𑀼𑀭𑁂 / Sāī Sālpure / साई सालपुरे; "Sai Salpure — name" / "साई सालपुरे — नाव" | smoke `reg_owner_name_screenshot_translate` |
| Tree photo, both workflows | "jhāḍ — tree, plant" / "झाड" | smoke `tree_money_09_*` |
| Money photo, both workflows | "paisā — paisa; money, wealth" / "पैसा" | smoke `tree_money_10_*` |
| Smoke test (typing, paste, Unicode, examples, languages, copy, clear, dialogs, shortcuts, photos, stale switching, launcher, shell controls) | **57 / 57** acceptance cases | `results/phase8b/final/smoke/ui_run.json` |
| Text cases at 150 % display scaling | **35 / 35** | `results/phase8b/final/smoke_text_scale150/` |
| Layout: 1600×860, 1280×820, maximized, 820×700, and 150 % at 1280×820 and 820×700 | no clipped text, hidden or overlapping control, or horizontal overflow (1600×860 on this build; the other sizes on build 065e426b1486, whose window code is identical — the only later change is in the OCR text finder) | `results/phase8b/final/ui_shots/*/shots.json` |
| Phase 6 text regression (names and sentences on separate lines, "beings" not "seven", no merged names) | 12 / 12 | `results/phase8b/text_eval/` |
| Latin-key typing sequences | 14 / 14 | same |
| Language routing (Prakrit / Old Tamil / Sanskrit / override) | 5 / 5 | same |
| Clear printed test images (character accuracy) | 0.935 and 0.867 (Phase 6: 0.831 and 0.733) | `results/phase8b/clear_test6*` |

The text checks in the smoke run cover:

- a two-character input (reading only);
- the multiline names and sentences, exact line by line: "Sai Salpure / May all beings be happy. / Om Salpure /
  No living being should be killed.";
- Latin-key typing of "sabe satta sukhita hontu", which gives "May all beings be happy.";
- an English sentence, refused with a message instead of being read as Prakrit;
- a long example passage;
- Devanagari and IAST input;
- manual languages;
- Copy of both cards;
- Clear All;
- History, Favorites, Examples, Settings, the theme button, Target Translation, a Key Features tile and the Latin-key
  toggle (case `ui_shell_controls`).

The 3,000-word benchmark is reported separately in `README_PHASE7.md`: printed words 2,810 / 3,000 (93.7 %), 3 false
matches in 356 negatives, 36 in 464 near misses. The Phase 8 re-run on this build's Word Lookup code gives the same totals: printed 2,810 / 3,000, 3 false matches in
356 negatives, 36 in 464 near misses, names 20 / 24. One printed image changed: `print_02067` (𑀉𑀤𑁆𑀕𑀫) is still wrong,
but now as "two possible words" instead of one wrong word. The full re-run is in `results/phase8/battery_*`. It exposed
a regression from the new padded retry: a blank paper image matched "are — hey", and two one-sign words became
unreadable. The retry was then limited to frame-filling ink. Every image it could affect was re-run on this build:
the whole negatives set, 26 printed and 440 look-alike images (`results/phase8/battery_c_*`).

## 4. Real photos outside the demo (scored separately)

**Inscription photos through Translate → Image.** The general route reads them; it does not translate them as a whole.

| Photo | Result |
|---|---|
| Lumbini pillar (`photos/lumbini_commons`) | Partial gloss "… by the king twenty … / … and a stone pillar …" with uncertain signs marked; the main screen says "Partial translation" |
| Your Sanchi stone screenshot | Reading only (ke?ḍiya / na?dinaga / ni?kayadū?); no meaning |
| Sarnath pillar, the multi-line rubbing from your Downloads | Reading only |
| 19 photos in the Phase 6 stone sets | Mean tolerant syllable error 0.78 and 1.12 (Phase 6: 0.79 and 1.12); no sentence translations |
| Unrelated Tamil/Grantha temple wall | No meaning shown (reading only, all signs unread) |

**Independent web word images (Wikimedia Commons, not in the demo, 26 images).**

| Result | Images |
|---|---|
| Correct (both workflows) | 0 |
| Rejected with a message | 25 |
| Wrong word | 1: the Girnar "Yona" crop is read as 𑀬𑀸𑀦 and shown as "yān — vehicle" |

Most of these images are later Brahmi, Gupta-era script, coin legends or weathered stone.
Details: `results/phase8b/web_independent.json`, `demo/word50/SELECTION.md`.

## 5. Design

The shell (`desktop/app.py`, `desktop/ui_kit.py`) follows your reference:

- the dark violet title bar and navigation rail with the Brahmi Transcript identity and stone imagery;
- a lavender workspace with a header: icon, title and subtitle, the Ready / Working / message status pill, and the
  Diagnostics, theme and About buttons;
- two aligned rounded panels: the Text Input / Image Input switch, input area, Examples, Source Language,
  Target Translation and the purple Translate button on the left; Results with Clear All and the lavender, blue and
  cream Reading / English / मराठी cards with Copy on the right;
- the Key Features strip.

Word Lookup and Image Input use the same panels and cards. A light and a dark theme are both styled.

Comparison at the same window size: `results/phase8b/compare_reference_vs_final.png`.
Reference: `results/phase8b/reference_design.jpg`.
Final screenshots: `results/phase8b/final/ui_shots/ref_1600x860/`. That folder has the Text Input view (01, 02), a
Translate → Image result (10 tree, 11 your screenshot, 12 Lumbini), Word Lookup (07, 08, 13) and the dark theme
(14, 15). The real window with its title bar is in `results/phase8b/final/launched_window_maximized.png`.

**Every visible control does something:**

| Control | Action |
|---|---|
| Translate, Word Lookup | switch workflow |
| Examples | list of sample passages, words, names and photos, opened in the right workflow |
| History | recent results of both workflows: open again, add to Favorites, delete, clear |
| Favorites | saved results: open or remove |
| Help & Guide | the help page with the key list |
| Settings | theme, start page, Latin-key typing default, highlighted result |
| Card icon in the header | Diagnostics |
| Moon / sun | light or dark theme |
| ⓘ | About, with the build identifier |
| Key Features tiles | go to the matching view |

**Material differences from the reference:**

1. The ⇄ swap button between the language fields is a Latin-key typing toggle (keyboard icon). The app cannot
   translate English or Marathi back into Brahmi, so a swap would imply a feature that does not exist.
2. Target Translation highlights the chosen card with an outline (Both = no highlight). Both cards are always shown.
3. "0 / 3000" is a plain character count, with no limit.
4. The identity uses the existing app logo, not the stone-carved emblem. The stone imagery comes from a Wikimedia
   photo of the Kondana caves (CC BY-SA 4.0, `desktop/assets/README.md`), so it is fainter and less architectural
   than the ruins in the reference.
5. A one-line status (for example "Translated.") sits under the main button. At window heights below 860 px and
   widths below 1,180 px the Key Features strip and the stone corner are hidden. Below 1,180 px the rail shows icons
   only. Below 960 px the two panels stack.

## 6. Open items and known failures

- **Real inscription translation is not ready.** Readings have many uncertain signs, and there are no full
  translations.
- **Photos outside the curated set.** Web word images were not read correctly (0 / 26), and one gave a wrong word,
  "Yona" → "yān", in both workflows. A wrong list word can appear when a misread happens to spell another list word.
- **UI pauses.** Every run on this build stayed under the 250 ms limit (Translate demo run: largest pause 231 ms). An
  earlier build had one intermittent 295–422 ms pause on a single image; it was not reproducible on rerun.
- **Name output.** "Sai Salpure — name" is the app's format for names in both workflows. Typed Translate text shows
  the bare name ("Sai Salpure").
- **Not checked here:**
  - the Windows display-scaling setting itself (150 % was tested with QT_SCALE_FACTOR);
  - a drag from Explorer and the native file dialog (the tests send the same Qt drop events);
  - screen-reader output (accessible names were checked).
- **3,000-word list.** Printed words reach 93.7 %, short of the Phase 7 target of 100 % (`README_PHASE7.md`). 36
  look-alike near misses are still matched to a list word.

## 7. Files changed in Phase 8

| File | Change |
|---|---|
| `BrahmiApp.pyw` | launcher (unchanged) |
| `desktop/app.py`, `desktop/ui_kit.py`, `desktop/assets/*`, `tools/make_ui_assets.py` | new shell per the design reference; icons, light and dark palettes, History / Favorites stores; restored size fits the screen |
| `dhamma_lipi/photo_route.py` | new: shared one-word / name photo route for Translate → Image |
| `brahmi_transcript/app.py` | Translate photo worker uses the shared route; result cards themed and restyled; photo notes shortened for the main screen |
| `dhamma_lipi/app.py` | one word-OCR read at a time (shared reader); themed Word card; exposes its panels to the shell |
| `brahmi_transcript/translate.py`, `compose.py`, `pipeline.py` | names from the names list, "satta" = beings, English-sentence refusal, word-meaning lines labelled |
| `brahmi_transcript/learned_ocr5.py`, `page_ocr.py` | second reader for uncertain signs; transparent PNGs on white; padded retry for frame-filling words only (`frame_filling_ink`) |
| `dhamma_lipi/vocab.py`, `respond.py`, `data/dhamma_lipi_words_supplement.csv`, `data/dhamma_lipi_names.csv` | supplement loading; name spelling "Sai Salpure"; 6 verified words; 3 names |
| `tools/make_word50.py`, `demo/word50/*` | demo set, expected values, both reports (runner verdict included) |
| `tests/ui_run_unified.py`, `tests/ui_shots.py`, `tests/ui_cases_p8b.json`, `tests/ui_cases_word50*.json`, `tests/p8_regression/*` | UI runner (drop uploads in Translate, shell controls, accessible-name lookups; History and Favorites restored after a run), screenshots, cases |
