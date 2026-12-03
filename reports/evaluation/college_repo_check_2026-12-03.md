# Verification of the organized college repository, 3 December 2026

**Setup**

- **Branch:** `organize/brahmi-transcript-app`.
- **Environment:** a new `.venv` made by `deployment\Setup Windows.bat`. It was installed offline from the project's
  wheel files: Python 3.13.7, PySide6 6.12.0, torch 2.14.1+cpu (CPU only), numpy 2.5.4, opencv-python-headless
  5.1.0.95, pillow 13.0.0, wordfreq 3.1.1.
- **Build id:** `6d6cf5a2534b`. The build id changed because the app's hashed code files now sit under `src/`.
- **Code and models:** every check used only the code and model files inside this repository. The headless probe
  lists every loaded file. None came from outside the repository.

## Results

| Check | Result |
|---|---|
| `deployment\Run Brahmi Transcript.bat`, started from `C:\Windows` | exit 0; window "Brahmi Transcript 8.2 build 6d6cf5a2534b" shown after 3 s; closed afterwards |
| The same launcher through a path with spaces (`D:\Brahmi College Path Test\…`, a temporary junction to this repository) | exit 0; window shown after 2 s |
| `tests\ci_text_checks.py` | **19/19 passed** |
| `tests\probe_clone_paths.py` (headless; photo `data\demo\word50\images\09_jhāḍ.png`) | **all checks passed**. Typed `sabe satta sukhita hontu` → "May all beings be happy." / "सर्व प्राणी सुखी होवोत।". Typed lookup `jhaaD` → "jhāḍ — tree, plant" / "झाड". Same photo, Word Lookup → Photo: 𑀛𑀸𑀟, "jhāḍ — tree, plant", "झाड". Same photo, Translate → Image (word-photo route): 𑀛𑀸𑀟 / jhāḍ / झाड, "jhāḍ — tree, plant", "झाड". These equal `expected.json`. |
| 50 demo photos, Word Lookup → Photo (real window) | content **50/50** correct (reading, English, Marathi); runner 49/50. The one failure is a UI pause of 314 ms on `w50_39`, whose content was correct. No wrong word. |
| The same 50 photos, Translate → Image (real window) | content **50/50** correct; runner 39/50. All 11 failures are UI pauses of 256–315 ms, with correct content. No wrong word. |
| Smoke suite, 63 cases: first run | 55 cases ran, then the test process **crashed** (exit code 139, a native crash) while starting `tr_photo_sarnath_pillar`. Of the 55 cases, 52 passed. The 3 failures are: `ui_launcher_process` (acceptance; a path bug in the test runner, fixed, see below); `tr_photo_unreadable_blur` (acceptance; 316 ms pause, content correct: "No Brahmi text was found"); and `tr_photo_inscription_lumbini` (informational; 349 ms pause, content correct). |
| Smoke suite: rerun of the 9 cases not completed (launcher case + 8 cases that never ran) | **acceptance 8/8**. `ui_launcher_process` showed the window in 2.2 s. `tr_photo_sarnath_pillar` (informational) failed only on a 267 ms pause. **No crash** in the rerun. |

Combining the two smoke runs:

- All 63 cases have run.
- 56 of the 57 acceptance cases passed on content and UI checks.
- The one remaining acceptance failure is `tr_photo_unreadable_blur`. It is a UI pause only, and its content was
  correct.
- Informational cases: 4 of the 6 passed. The two failures, `tr_photo_inscription_lumbini` and
  `tr_photo_sarnath_pillar`, are UI pauses only.

## Smoke-suite crash: repeated and explained

Two more full 63-case runs were made at the owner's request. Neither finished.

| Run | Outcome |
|---|---|
| Run 2 | Crashed after 39 cases (exit 139); all 39 passed. |
| Run 3, with Python's fault handler | Crashed at the same point. All 39 cases before it passed. |

**The crash.** The fault handler recorded a Windows access violation inside the U-Net text detector (`src/recognition/glyph_detector/detector.py`, line 43, `forward`). It happened in the Translate worker thread while it read the Lumbini inscription photo (3,217 × 3,094 px). This is case `tr_photo_inscription_lumbini`, which follows `tr_stale_switch_photo`.

**What was measured** (diagnostic scripts `test_runs/mem_probe.py` and `test_runs/commit_cap_probe.py`, which are not part of the repository):

- **Peak memory.** One Translate → Image read of the Lumbini photo, in a fresh process on CPU torch, peaks at **3.46 GB of committed memory** (2.8 GB working set).
- **Available memory.** This PC has 15.6 GB of RAM and a 25.9 GB commit limit. While the tests ran, only **3.0–4.0 GB of commit was free**, because the rest was used by other programs.
- **Capped at 2.5 GB.** With the child process's committed memory capped at 2.5 GB by a Windows job object, the same read crashed with `0xC0000005` (access violation). The stack was identical to the smoke-suite crash: `detector.py` line 43. With a 6 GB cap, the same read completed normally (exit 0, 5 text lines).

**Conclusion.** When the PC runs short of memory, CPU torch does not raise a Python `MemoryError`. Its native convolution code crashes the whole process instead. This depends on free memory, not on the reorganised layout. It explains why the crash was intermittent and why it happened only on large inscription photos late in a long test process.

The development folder uses the CUDA build of torch, which keeps these activations in GPU memory. That is why the same suite completed there.

**What it means for users.** On a PC with the CPU build of torch and little free memory, Translate → Image on a large inscription photo can close the app without an error message.

**Workarounds** (documented in `deployment/SETUP_AND_TROUBLESHOOTING.md`):

- keep about 4 GB of memory free, by closing other large programs or enlarging the page file;
- use smaller or cropped photos;
- or use the CUDA build of torch on a PC with an NVIDIA GPU.

The app code was **not** changed. A real fix, such as a memory check before detection or a lower size limit on CPU, would change application behaviour and is left for the team to decide.

## What differs from the development folder

- **CPU-only torch.** This environment has the CPU build of torch, so photos take longer: about 10–100 s for a Translate
  photo in the UI runner, against a few seconds with the GPU build in the development folder.
- **UI pauses.** UI pauses over the 250 ms limit were more frequent here than in the GPU runs; the result content was
  unaffected.
- **Same pass rule.** All runs used the same pass rule as before (content and UI pause ≤ 250 ms). No expected value was
  changed.

## Fix made during verification

The test runner's launcher case pointed at `src\src\BrahmiApp.pyw`. That was a double path rewrite made while copying
the test into this repository. It was corrected to `src\BrahmiApp.pyw` and re-run. No app code was involved.

## Not performed

- **3,000-image benchmarks.** They need the generated test-image sets, which are not in this repository. The saved
  results are in `reports/development/README_PHASE7.md`.
- **A complete 63-case smoke run in a single process.** Three attempts all crashed: first after 55 cases, then
  twice after 39, from low free memory as explained above. All 63 cases were still covered across the runs, and every
  case that ran had correct content.
- **GPU (CUDA) build of torch.** Not tested in this repository.
- **Fresh machine.** Not tested on a second, fresh PC.
- **Online `pip install`.** Setup was tested only in its offline form; the online form, without a wheel folder, was not
  run.

## Re-check after the documentation tidy-up (3 December 2026)

Documentation was consolidated: README files only, and no code, model, data or test-case changes. The build id is
still `6d6cf5a2534b`.

| Check | Result |
|---|---|
| `deployment\Run Brahmi Transcript.bat`, started from `C:\Windows` | exit 0; window shown after 2 s |
| The same launcher through a path with spaces | exit 0; window shown after 2 s |
| `tests\ci_text_checks.py` | 19/19 passed |
| `tests\probe_clone_paths.py`, photo `09_jhāḍ.png` | all checks passed. Text: "May all beings be happy." / "सर्व प्राणी सुखी होवोत।". Lookup `jhaaD`: "jhāḍ — tree, plant" / "झाड". Both photo workflows: 𑀛𑀸𑀟, "jhāḍ — tree, plant", "झाड", as expected. |
| `tests\probe_clone_paths.py`, photo `10_paisā.png` | all checks passed. Both photo workflows: 𑀧𑁃𑀲𑀸, "paisā — paisa; money, wealth", "पैसा", as expected. |
| Real window: the same two photos in Word Lookup and in Translate → Image (4 cases copied unchanged from `ui_cases_word50*.json`) | 4/4 passed; largest UI pause 164 ms |

## Re-check of the crash cases after freeing disk space on C: (3 December 2026)

**Setup.** About 9.5 GB was freed on drive C:, where the system-managed Windows page file lives. Only the three cases
around the earlier crash point were re-run, in the real window and in their original order, copied unchanged from
`tests/ui_cases_p8b.json`. The full 63-case suite was not re-run.

**Memory.** The commit limit was 25.9 GB in the earlier runs and 27.9 GB in this one, because the page file could now
grow.

| Case | Group | Result |
|---|---|---|
| `tr_stale_switch_photo` | acceptance | passed |
| `tr_photo_inscription_lumbini` (the crash case) | informational | **No crash.** Correct partial gloss ("… by the king twenty …"); 222 s; failed only the 250 ms UI-pause check (878 ms) |
| `tr_photo_sarnath_pillar` | informational | No crash. Reading only, as expected; failed only the UI-pause check (273 ms) |

**What this supports.** The earlier crashes came from the memory limit, not from the repository. The app still needs
plenty of free memory for large inscription photos on CPU torch.
