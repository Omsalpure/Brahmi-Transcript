# Dhamma Lipi 7.0: agreed acceptance cases

This file was written **before** the Phase 7 frozen-build UI runs. Results are judged against it. The cases are not
changed after the results are seen.

The machine-readable copy is `tests/ui_cases_p7.json`. Each case has a `group` (`acceptance` or `informational`) and its
expected fields. `tests/ui_run_p7.py` computes pass/fail per case and the overall counts from those fields.

Expected words are given by their **Dhamma Lipi spelling** and names by their **Devanagari name**. They are never given by
`entry_id`, which can change when the list is edited. The runner resolves each spelling to its row in
`data/dhamma_lipi_words.csv`, or each name to its row in `data/dhamma_lipi_names.csv`. If a spelling is not exactly one
list word, the runner reports it under `case_file_errors`.

## Target

**100% of the `acceptance` cases must pass**, and no case in any group may show a wrong word. The release is marked
ready only when both hold on the frozen build, at both scales and both window sizes (see "Runs" below).

The `informational` groups are reported with their numbers but are not part of the 100% target:

- **real inscriptions**: `photo_real_inscription_crop`, `p6_statue_small_text`, `p6_garuda_coin`
- **synthetic handwriting**: `photo_handwriting_glyphs`, made from dataset glyphs composed into a word
- **robustness**: `photo_rotated_90`

Every case, informational ones included, must still meet the UI rules below. These cover a consistent display, the
stall limit, and stale results.

## Pass rule (per case)

| Field | Rule |
|---|---|
| `expect_status` | The result status (`ok`, `not_found`, `no_text`, `unreadable` or `empty`) is this value or one of these values. |
| `expect_brahmi` | The words found (status found or variant), in input order, are exactly these list spellings, with no "two possible words" item. The English card has a line `<roman> — <english>` and the Marathi card has a line `<devanagari> — <marathi>`, both taken from that word's row (`respond.entry_item`). |
| `expect_name` | One name item per listed name. The cards show `<Roman name> — name (no dictionary meaning)` and `<Devanagari name> — नाव (शब्दकोशातील अर्थ नाही)`. |
| `expect_not_in_list` | These spellings are shown as "not in the 3,000-word list", one card line each. |
| `expect_reject` | No word or name is claimed, and the cards show no meaning: only "not in the list" lines or "No meaning to show". `accept_brahmi` lists the words that may appear without counting as wrong. This is used only for the coin legend, where such a word must then be checked by eye. |
| `expect_typed` | The text box holds exactly this text after typing or pasting, before Look up. |
| all lookups | **Consistent display.** Status `ok` shows at least one item and an English card. Any other status shows a short message on the main screen. Raw OCR appears only in Diagnostics. |
| photo, drop | **UI stall.** The largest gap between 50 ms timer ticks while a photo is read is `ui_max_stall_ms < 250`, and the read finishes. |

Each result is also classed as `correct`, `rejected` (nothing claimed), `incomplete`, `ambiguous` or **`wrong_word`**
(a word or name was claimed that the case does not expect). A `wrong_word` in any group blocks release.

## Acceptance cases

The Text cases use Qt key and mouse events sent into the real window, built in-process by `tests/ui_run_p7.py`.

### Typing with Latin keys (phonetic on)

| id | Input (keys) | expect_typed | Status | Cards show |
|---|---|---|---|---|
| type_word | `ghar` | 𑀖𑀭 | ok | 𑀖𑀭 (ghar) |
| type_name | `sAI sAlapure` | 𑀲𑀸𑀈 𑀲𑀸𑀮𑀧𑀼𑀭𑁂 | ok | name साई सालपुरे |
| type_vowel_marks | `kaLI pustak` | 𑀓𑀴𑀻 𑀧𑀼𑀲𑁆𑀢𑀓 | ok | 𑀓𑀴𑀻, 𑀧𑀼𑀲𑁆𑀢𑀓 |
| type_mixed_out_of_list | `kitAb kaLI pustak` | 𑀓𑀺𑀢𑀸𑀩 𑀓𑀴𑀻 𑀧𑀼𑀲𑁆𑀢𑀓 | ok | 𑀓𑀴𑀻, 𑀧𑀼𑀲𑁆𑀢𑀓; 𑀓𑀺𑀢𑀸𑀩 "not in the list" |
| type_multiline | `ghar⏎pANI⏎dagaD` | 𑀖𑀭⏎𑀧𑀸𑀡𑀻⏎𑀤𑀕𑀟 | ok | 𑀖𑀭, 𑀧𑀸𑀡𑀻, 𑀤𑀕𑀟 |
| type_backspace_edit | `pANa`, Backspace, `I` | 𑀧𑀸𑀡𑀻 | ok | 𑀧𑀸𑀡𑀻 |
| type_select_all_replace | `ghar`, Ctrl+A, `dagaD` | 𑀤𑀕𑀟 | ok | 𑀤𑀕𑀟 |
| type_undo | `ghar`, Ctrl+A, `dagaD`, Ctrl+Z | 𑀖𑀭 | ok | 𑀖𑀭 |
| type_caps_lock_simulated | `GHAR` with Caps Lock reported on (patched) | 𑀖𑀭 | ok | 𑀖𑀭, and the Caps Lock note is shown |

In the previous runs the vowel-marks case used `kitAb kaLI pustak`, and *kitāb* is not a list word. That input is now
its own mixed case. A real OS Caps Lock is tested in `tests/os_typing_p7.py`.

### Pasted or set text

The `text_*` cases set the box directly. The `paste_*` cases put the text on the clipboard and press Ctrl+V into the
box, and the runner restores the clipboard afterwards.

| id | Input | Phonetic | expect_typed | Status | Cards show |
|---|---|---|---|---|---|
| text_several_words | 𑀖𑀭 𑀧𑀸𑀡𑀻 𑀤𑀕𑀟 | off | | ok | 𑀖𑀭, 𑀧𑀸𑀡𑀻, 𑀤𑀕𑀟 |
| text_name_devanagari | साई सालपुरे | off | | ok | name साई सालपुरे |
| text_name_brahmi_conjunct | 𑀑𑀫 𑀲𑀸𑀮𑁆𑀧𑀼𑀭𑁂 | off | | ok | name ओम सालपुरे |
| text_two_akshara_word | 𑀧𑀸𑀡𑀻 | off | | ok | 𑀧𑀸𑀡𑀻 |
| text_not_in_list | 𑀓𑀔𑀕 | off | | not_found | reject; 𑀓𑀔𑀕 "not in the list" |
| text_empty_input | (empty) | off | | empty | reject; banner "Type or paste…" |
| paste_ctrlv_brahmi | 𑀖𑀭 𑀧𑀸𑀡𑀻 𑀤𑀕𑀟 | off | same text | ok | 𑀖𑀭, 𑀧𑀸𑀡𑀻, 𑀤𑀕𑀟 |
| paste_ctrlv_brahmi_phonetic_on | 𑀖𑀭 𑀧𑀸𑀡𑀻 𑀤𑀕𑀟 | on | same text | ok | 𑀖𑀭, 𑀧𑀸𑀡𑀻, 𑀤𑀕𑀟 |
| paste_ctrlv_devanagari_name | साई सालपुरे | on | साई सालपुरे | ok | name साई सालपुरे |
| paste_ctrlv_latin_phonetic_on | ghar pANI | on | 𑀖𑀭 𑀧𑀸𑀡𑀻 | ok | 𑀖𑀭, 𑀧𑀸𑀡𑀻 |

### Window features

| id | Action | Expected |
|---|---|---|
| copy_english_marathi | Look up 𑀖𑀭, then click English Copy and Marathi Copy | Each clipboard text equals its card text, and the card shows the 𑀖𑀭 meanings. The clipboard is restored afterwards. |
| dialogs_open_close | Look up 𑀧𑀸𑀡𑀻, then open Diagnostics, Keyboard help and About (shown non-modally) and close them | Each opens with text and closes. Diagnostics contains 𑀧𑀸𑀡𑀻, Keyboard help contains `ghar`, and About contains `3,000`. |
| min_size_window | Set the window to its minimum size (720×540) and look up 𑀖𑀭 𑀧𑀸𑀡𑀻 𑀤𑀕𑀟 | Three words found. The input, Look up, the word card, both meaning cards, Diagnostics, the drop area and Read photo are all visible inside the window on both tabs. |
| drop_photo | Drag-and-drop event with a file URL of `print_00836.png` onto the drop area, then Read photo | The drop is accepted and the photo is set; 𑀧𑀸𑀡𑀻 is found; stall < 250 ms. |
| stale_result_check | Read photo A (Kondana facade), and while it is reading choose photo B | Cards are empty at once, and A's result never appears. |

### Photos (printed list words in the training fonts, unseen font, names, negatives)

| id | Image | Status | Expected |
|---|---|---|---|
| photo_print_pani | tests/p7_images/print/img/print_00836.png | ok | 𑀧𑀸𑀡𑀻 |
| photo_print_ghar | …/print_01915.png | ok | 𑀖𑀭 |
| photo_print_pustak_conjunct | …/print_02761.png | ok | 𑀧𑀼𑀲𑁆𑀢𑀓 |
| photo_two_akshara | …/print_00003.png | ok | 𑀅𑀨𑀽 |
| photo_one_akshara | …/print_00235.png | ok | 𑀩𑀻 |
| photo_name_sai_salpure | tests/p7_images/names/img/names_00000.png | ok | name साई सालपुरे |
| photo_name_om_salpure | …/names_00009.png | ok | name ओम सालपुरे |
| photo_unseen_font | tests/p7_images/unseen_font/img/unseen_font_00005.png | ok | 𑀘𑀸𑀴𑀡𑀻 |
| photo_out_of_list_word | tests/p7_images/negatives/img/negatives_00000.png (𑀅𑀭𑀼𑀁𑀤) | not_found / unreadable / no_text | reject |
| photo_blank_paper | …/negatives_00300.png | no_text / unreadable | reject |
| photo_devanagari_text | …/negatives_00303.png | no_text / unreadable / not_found | reject |

### Phase 6 failures, re-tested

| id | Image | Phase 6 failure | Expected in Phase 7 |
|---|---|---|---|
| p6_q_mitra | tests/clear_p6b/q_mitra.jpg | #1 conjunct lost | ok, 𑀫𑀺𑀢𑁆𑀭 (मित्र is a list word) |
| p6_q_jaya | tests/clear_p6b/q_jaya.jpg | #2 ja→ṅa | ok, 𑀚𑀬 (जय is a list word) |
| p6_q_putra | tests/clear_p6b/q_putra.jpg | #1 conjunct lost | reject: पुत्र is **not** in the list, so the result is "not in the list" or "not readable", never a different word |
| p6_q_hari | tests/clear_p6b/q_hari.jpg | #2 ha→pha | reject: हरि/हरी are not in the list |
| p6_garuda_coin (informational) | photos/final_p6/garuda_silver_coin/garuda_silver_coin_01.jpg | #5 coin legend | reject; only the legend words श्री 𑀰𑁆𑀭𑀻, राजा 𑀭𑀸𑀚𑀸 and गुप्त 𑀕𑀼𑀧𑁆𑀢 may appear, and each must be checked by eye |
| p6_statue_small_text (informational) | photos/final_p6/mathura_mat_statue/mathura_mat_statue_02.jpg | #4 small text, "0 signs" | reject, with a short message on the main screen |

Phase 6 failures #6 and #7 were sentence translation, and #8 was Old Tamil. All three are out of scope because Phase 7
has no sentence translator. Failure #9 (real Caps Lock) is covered by `tests/os_typing_p7.py`.

### Informational cases

| id | Image | Expected (reported, not in the 100% target) |
|---|---|---|
| photo_handwriting_glyphs | tests/p7_images/handwriting/img/handwriting_00003.png | 𑀓𑀁𑀤𑀻𑀮, otherwise a reject. Never a wrong word. |
| photo_rotated_90 | tests/p7_images/robust/img/robust_00000.png | 𑀅𑀮𑀁𑀓𑀸𑀭, otherwise a reject. Never a wrong word. |
| photo_real_inscription_crop | tests/p7_images/inscription/img/insc_005.jpg | 𑀳𑁂𑀫𑁂𑀯, otherwise a reject. Never a wrong word. |

## Operating-system-level typing (`tests/os_typing_p7.py`, launched `DhammaLipi.pyw`, phonetic on)

These cases are acceptance cases. Each one presses Ctrl+Enter, then the box text and the words found (read from the
app's log) are compared with the expected values.

| id | Keys / action | Expected box | Words |
|---|---|---|---|
| word_ghar | `ghar` | 𑀖𑀭 | 𑀖𑀭 |
| backspace_edit | `pANa`, Backspace, `I` | 𑀧𑀸𑀡𑀻 | 𑀧𑀸𑀡𑀻 |
| name_sai_salpure | `sAI sAlapure` | 𑀲𑀸𑀈 𑀲𑀸𑀮𑀧𑀼𑀭𑁂 | name साई सालपुरे |
| name_om_salpure_conjunct | `om sAlpure` | 𑀑𑀫 𑀲𑀸𑀮𑁆𑀧𑀼𑀭𑁂 | name ओम सालपुरे |
| several_lines | `ghar⏎pANI⏎dagaD` | 3 lines | 𑀖𑀭, 𑀧𑀸𑀡𑀻, 𑀤𑀕𑀟 |
| vowel_marks | `kaLI pustak` | 𑀓𑀴𑀻 𑀧𑀼𑀲𑁆𑀢𑀓 | 𑀓𑀴𑀻, 𑀧𑀼𑀲𑁆𑀢𑀓 |
| caps_lock_real | Real Caps Lock on (VK_CAPITAL), keys `ghar pANI` typed normally (Shift for capitals); the original Caps Lock state is restored | 𑀖𑀭 𑀧𑀸𑀡𑀻 | 𑀖𑀭, 𑀧𑀸𑀡𑀻 (the Caps note is checked in the screenshot) |
| paste_brahmi | Ctrl+V of 𑀖𑀭 𑀧𑀸𑀡𑀻 𑀤𑀕𑀟 | same | 3 words |
| paste_devanagari_name | Ctrl+V of साई सालपुरे | साई सालपुरे | name साई सालपुरे |
| paste_latin_phonetic | Ctrl+V of `ghar pANI` | 𑀖𑀭 𑀧𑀸𑀡𑀻 | 𑀖𑀭, 𑀧𑀸𑀡𑀻 |
| undo_ctrl_z | `ghar`, Ctrl+A, `dagaD`, Ctrl+Z | 𑀖𑀭 | 𑀖𑀭 |

## Runs that count

All runs use the frozen build. `ui_run.json` records the sha1 of the app, core and data files.

1. `tests\ui_run_p7.py --cases tests\ui_cases_p7.json --size 1280x820` at the default scale
2. The same run with `QT_SCALE_FACTOR=1.5` and `--size 1000x560` (this screen is 1920x1080 at 125 % Windows scaling, so at
   1.5 the logical screen is about 1024x576; 1280x820 would not fit)
3. Both of the above again with `--size 720x540`
4. `tests\os_typing_p7.py` (needs the desktop in front, and Caps Lock is touched only as described)
5. Before/after: `tests\ui_run_cases.py --cases tests\ui_cases_before_after_p6app.json` (Phase 6 app) and
   `tests\ui_run_p7.py --cases tests\ui_cases_before_after_p7app.json` (Phase 7 app)

## Photo image battery (`recognition\word_ocr_training\eval_word_images.py`, frozen build)

| Group | Set | Role | Target |
|---|---|---|---|
| Controlled printed words, every list word, training fonts | `print` (3,000) | **acceptance** | 100 % correct word and correct EN + MR; 0 wrong words |
| Out-of-list words and text-free images | `negatives` | **acceptance** | 0 false matches (never turned into a list word) |
| Look-alike list words / out-of-list near misses | `lookalike` | **acceptance** | 0 wrong words, 0 false matches; correct-word rate reported |
| Full names, fresh renders | `names_fresh` | **acceptance** | both names recognised as names in every image |
| Unseen font (Adinatha), words it can render | `unseen_font` | informational | reported |
| Handwritten glyph composites (dataset test split) | `handwriting` | informational (not real handwriting) | reported |
| Rotation / tilt / light / blur / inverted | `robust` | informational | reported |
| Real inscription crops (recogniser-validation photos) | `inscription` | informational | reported |
| Names set used during development | `names` | development (not blind) | reported, not counted |

A release can be marked ready only if every acceptance row meets its target. A shortfall is reported with its failed
examples (`results\phase7	est_<set>ailures\`).

## Not testable on this machine: flows that cannot be marked ready

- **Real camera photos** of printed words and of handwritten words. Every photo here is rendered from a font or composed
  from dataset glyphs, apart from the real inscription crops, which are informational. "Photo from a phone camera"
  (printed or handwritten) **cannot be marked ready** until the owner captures a real set: for example 30 printed and
  30 handwritten list words, both full names, 10 two-akshara words, 10 look-alike pairs and 10 out-of-list words, each
  with an expected spelling. That set must then be run once.
- **A Windows display-scaling change** (Settings → Display → Scale, e.g. 150%). Here only `QT_SCALE_FACTOR=1.5` can be
  set for the test process. That covers Qt's layout and fonts, but not the per-monitor DPI change, the window-frame
  scaling, or the move between monitors that a real scaling change brings. "Works at 150% Windows scaling" **cannot be
  marked ready** until it has been checked once with the real setting.
- **Drag-and-drop from Explorer** and the native **file dialog**. The runner sends Qt drag/drop events with a file URL
  straight to the drop area, and it uses `_set_photo` for the other photo cases. A real OS drag and the Choose-photo
  dialog are therefore untested here, and they need one manual check.
