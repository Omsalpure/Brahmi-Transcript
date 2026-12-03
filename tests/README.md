# tests/

Run every command from the repository root, after `deployment\Setup Windows.bat`. The `--out` folders are examples;
`test_runs/` is ignored by Git.

| Command | What it checks | Needs |
|---|---|---|
| `.\.venv\Scripts\python.exe -I -X utf8 tests\ci_text_checks.py` | Typed translation, vocabulary lookup, Latin-key typing (19 checks) | no models, no window |
| `.\.venv\Scripts\python.exe -I -X utf8 tests\probe_clone_paths.py [image] [--out report.json]` | One typed translation, one typed lookup, and the same demo photo through Word Lookup → Photo and Translate → Image, compared with `data/demo/word50/expected.json`. It also lists every code and model file loaded and fails if any comes from outside the repository. | models |
| `.\.venv\Scripts\python.exe -I -X utf8 tests\ui_run_unified.py --cases tests\ui_cases_word50.json --out test_runs\word50_lookup_ui --size 1600x860` | The 50 demo photos in **Word Lookup**, driven in the real window | models, interactive desktop |
| `... tests\ui_run_unified.py --cases tests\ui_cases_word50_translate.json --out test_runs\word50_translate_ui --size 1600x860` | The same 50 photos in **Translate → Image** | same |
| `... tests\ui_run_unified.py --cases tests\ui_cases_p8b.json --out test_runs\smoke --size 1600x860` | 63-case smoke test: typing, paste, examples, languages, copy, clear, dialogs, photos, stale results, launcher, shell controls | same |

## Rules for the UI runners

- **Hands off.** They open the real window and send real key, mouse, clipboard and drop events. Do not use the mouse
  or keyboard while they run.
- **Output.** Each run writes `ui_run.json`, with every case, timings and the build id.
- **Pass rule.** A case passes only when its content matches the expected values **and** no UI pause exceeds 250 ms.

## Support files

| File | Purpose |
|---|---|
| `ui_run_p7.py` | Shared helpers imported by `ui_run_unified.py` |
| `reference_passages.json` | Reference passages. The app's Examples page also reads them. |
| `p8_regression/`, `clear_p6/p6_lines.jpg`, `p7_images/*/img/*.png` | The input images the smoke cases open |

## Changes made when the tests were copied here

The case files were copied from the team's development folder. Only the input image paths changed, because the demo
pack and photos moved under `data/`:

- `demo/word50/…` became `data/demo/word50/…`;
- `photos/…` became `data/photos/…`.

**No expected value was changed.** The runners also gained `src/` on their import path. Their hashed-file list and
launcher case now point under `src/` (for example `src/BrahmiApp.pyw`), so the build id differs from the development
folder's (see `reports/evaluation/college_repo_check_2026-12-03.md`).
