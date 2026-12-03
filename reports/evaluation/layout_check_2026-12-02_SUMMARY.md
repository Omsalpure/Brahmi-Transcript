# Layout check, 2 December 2026: after moving the research code into `recognition/`

These runs were made on build `5bc6697d0774`, the reorganised layout. The same suites had been run earlier the same
day, before the move, on build `9599f669a4c1` (`results/report_check_2026-12-02/`). In the tables below, "content"
means the reading, the English card and the Marathi card all match `demo/word50/expected.json`.

## Demo photos (50 images)

| Suite | Before move | After move |
|---|---|---|
| 50 demo photos, Word Lookup | content 50/50; runner 31/50 (19 UI pauses > 250 ms) | content **50/50**; runner 49/50 (1 pause: `w50_01`, 469 ms) |
| 50 demo photos, Translate → Image | content 50/50; runner 48/50 (2 pauses) | content **50/50**; runner 46/50 (4 pauses: `w50tr_01`, `_25`, `_37`, `_46`; 282–510 ms) |

## Smoke suite and text checks

| Suite | Before move | After move |
|---|---|---|
| Smoke suite, 63 cases | acceptance 57/57; 62/63 overall | acceptance 55/57; 61/63 overall. Both failures were UI pauses only (`lk_photo_word` 303 ms, `tree_money_09_translate` 316 ms); their content was correct. 6/6 informational cases passed. |
| `tests/ci_text_checks.py` | all passed | **all passed** (`ci_text_checks.txt`) |

## What the failures mean

- **No content failure was seen.** Every failure in these runs is the 250 ms UI-responsiveness check, and no wrong
  word appeared.
- **The pauses vary from run to run.** They varied between the two runs of the same code: 19 pauses before the move,
  1 after, in Word Lookup.
- **The move did not change the algorithms.** It changed only import paths, so the pauses are not attributed to it.

## Launcher check

`Run Desktop.bat` exited with code 0. The window "Brahmi Transcript 8.2 build 5bc6697d0774" was shown within 4 s,
proven by the app's launcher marker. The window was then closed.

## Not completed

- **Printed-word benchmark (3,000 images).** It was started, but at about 5 s per image it would have taken about
  4 hours, so it was stopped after about 100 images.
- **300-image subset.** A rerun on 300 images was also stopped, at the owner's request, before it wrote a report.
  Its partial output is kept in `print_benchmark_first300/`.
- **Saved benchmark.** The saved full benchmark remains `results/phase8/battery_print/`, with 2,809 of 3,000 correct.
  It was **not** re-measured on the new layout.
