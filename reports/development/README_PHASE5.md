# Brahmi Transcript — Phase 5 handoff (desktop backend: Text and Image modes)

**Outcome in one paragraph.**

**Text mode works for any valid input.** Every valid input, from two letters to a passage of 100+ characters, gets a reading in Roman (IAST) and Devanagari. This was 100% on 1,488 oracle cases plus 674 category inputs. The reading is a script conversion that never depends on the dictionary.

**The 50% coverage gate is gone.** A grammar-aware Ashokan Prakrit gloss engine replaces it. Coverage is now only a diagnostic.

**Translation results:**
- **Development passages:** 50 of 52 English meaning units and 17 of 17 Marathi key terms, with 0 unsupported additions. Phase 4 reached 29/52 and 12/17.
- **Held-out passages (mostly later, non-Ashokan Prakrit):** it recovers only 12% of the reference content words and still adds some unsupported glosses.

**Image mode is new.** It has:
- a new text-region and line stage;
- a glyph / not-glyph head;
- a calibrated recogniser;
- a strict rule that stops weak dictionary matches from producing meaning.

**Image results:**
- **Held-out clear images** (printed in a font never trained on, and handwritten-style): 96.7% of lines found, 88.5% of characters correct, 2 false lines. Phase 4 read 14.5% of characters and reported 581 false lines.
- **Real stone photos:** recognition is still far from usable, with syllable error 0.41–0.80 on development photos and 0.78–2.7 on the reserved photos. The app therefore shows the reading with uncertain signs marked and gives no translation for them; it adds no invented meaning.

**Readiness for Android.** The Text-mode backend is ready to reuse. The Image-mode backend is reusable as code but **not yet accurate enough on stone**. The clear-image path is close (handwritten 98%, printed 84.5% against a 90% target). Expert review of the glosses and the Marathi is **still pending**.

## Launch (PowerShell, from D:\BRAHMNI_PROJECT)
```powershell
.\.venv\Scripts\pythonw.exe -I BrahmiTranscript.pyw
```
- **Engine:** Image mode uses the Phase 5 engine (`models/page_ocr/selected/selected.json`).
- **Baselines:** the Phase 4 and Phase 3 engines are kept as comparison baselines. Set `BRAHMI_ENGINE=phase4` or `BRAHMI_ENGINE=phase3` before launching to use one of them.
- **Command line:** uses the same code path as the app.
  ```powershell
  .\.venv\Scripts\python.exe -I -X utf8 brahmi_cli.py text "𑀅𑀲𑁄𑀓"
  ```
  ```powershell
  .\.venv\Scripts\python.exe -I -X utf8 brahmi_cli.py image tests\clear_p5\h_asoka.jpg --engine phase5
  ```

## What the user sees now
Each tab has three result cards and a notes line:
- **Reading · script conversion, not a translation:** Roman (IAST) and Devanagari, always shown. Unknown names stay visible. `?` marks an uncertain sign, `[…]` an unreadable one, and `[?]` a character that is not Brahmi.
- **English translation** and **Marathi translation:** shown when at least one word with meaning is recognised. Unknown words stay inside the translation as their reading, between `‹ ›`.
- **Names and fragments:** for a name or fragment the cards say why there is no translation, for example "Recognised as a name: asoka = Asoka". This is not shown as an error.
- **No percentages:** no dictionary-match percentage is shown anywhere. Coverage is in the diagnostics only.

Screenshots of every input are in `results/phase5/ui_run/`. Highlights:
- `T01_two_characters.png`: 𑀔𑀕 is shown as the reading *khaga / खग*.
- `T02_unfamiliar_name.png`: 𑀓𑀼𑀡𑀸𑀮 is shown as *kuṇāla / कुणाल* (reading only).
- `T03_known_name.png`: 𑀅𑀲𑁄𑀓 is recognised as the name Asoka.
- `T05_passage_with_gaps.png`: a three-line passage with two unknown names. The names stay as ‹mahiṃdena›, ‹kuṇālasa›.
- `I02_h_asoka.png`: a handwritten-style name image.
- `I03_p_passage.png`: a printed 105-character passage image.
- `I04`–`I19`: the development and reserved stone photos.

## Changed and new files
**App backend (`brahmi_transcript/`):**
- `script.py`, rewritten. One script-run tokenizer serves every input length, from one letter to a passage. It covers:
  - all assigned Unicode Brahmi signs: Old Tamil letters, Bhattiprolu ā, jihvāmūlīya and upadhmānīya, candrabindu, the number joiner and the additive numerals;
  - Devanagari and IAST input;
  - IAST → Devanagari output;
  - unsupported characters are kept as `[?]` with their code point.
- `prakrit.py`, new. Ashokan Prakrit analysis:
  - spelling folding;
  - noun case endings (a-, ā/ī-, i- and u-stems);
  - verb forms: present, imperative, optative, future, past participle, causative, gerundive, infinitive, absolutive, aorist;
  - compounds, enclitics and vowel-sandhi splitting;
  - English and Marathi gloss composition.
- `translate.py`, rewritten:
  - the reading, plus a translation when a word with meaning is found;
  - no coverage gate;
  - Image-mode acceptance rules;
  - the whole-word rule for unknown words.
  - The Phase 4 engine is kept as `translate_p4.py` for comparison.
- `learned_ocr5.py`, new: the Phase 5 OCR engine.
- `pipeline.py`: Phase 5 engine selection.
- `app.py`: reading and Marathi cards, neutral "no translation" states, no percentages, a clear message when memory runs out.
- `data/prakrit_stems.tsv`, new: 413 stems and forms with English, Marathi and Sanskrit equivalents.
- `data/prakrit_stems_citations.csv`, new: 361 of 413 stems are attested in Woolner 1924's glossary or in Hultzsch's 1925 index of words.

**Training and data (`recognition/page_ocr/`):**
- `render.py`: Qt-shaped Brahmi rendering with exact boxes, handwritten-style composition and phone-photo degradation.
- `synth_clear.py`: synthetic clear pages and crops, and texture-only negative pages.
- `make_clear_test.py`: the held-out clear-image test set. `make_clear_dev.py`: the clear-image development set.
- `detector5.py`: detector fine-tuning.
- `recognizer5.py`: the glyph-head recogniser and temperature calibration.
- `real_crops.py` and `real_align.py`: real stone-photo crops with line-level significance alignment.

**Tools (`tools/`):** `cite_lexicon.py` and `freeze_p5.py`.

**Tests (`tests/`):**
- `translit_oracle.py`, `eval_p5_text.py`, `eval_p5_image.py` and `ui_phase5_run.py`.
- `meaning_units.py`: shared by `eval_p4` and `eval_p5`.
- `heldout_text_p5.json`, `reference_p5_final.json`, `clear_p5/` and `line_bands.json` (bands added for the reserved photos).

**Top level:** `brahmi_cli.py` (Phase 5 output fields, `--engine phase5`) and `requirements-phase5.txt` (no new packages).

**Models (`models/page_ocr/`):**
- `detector_p5a/last.pt` (SHA-1 `78293d39…`) and `recognizer_p5a/best.pt` (SHA-1 `fc001bbe…`): the selected models.
- `recognizer_p5b_init4` and `recognizer_p5c_real`: compared, not selected.
- `selected/selected.json` and `selected/freeze*.json`: model selection and frozen file hashes.

## 1. Text mode

### Design
1. **Script conversion (`script.py`).** Every input goes through one tokenizer, which splits it into runs by script (Brahmi, Devanagari, Latin/IAST, other). It then produces aksharas, separators (punctuation, line ends) and gap tokens. A two-letter input and a long passage use the same code.
2. **Reading.** The reading comes from the tokens alone: Roman (IAST) and Devanagari, with Marathi conventions (ळ for ḷ, Devanagari digits). It never touches the lexicon.
3. **Language analysis (`prakrit.py`).** Every word is analysed as Ashokan Prakrit:
   - a stem plus a case or verb ending, a compound, a sandhi-fused pair, or a word with an attached enclitic;
   - spelling is folded the way Ashokan inscriptions vary it: vowel length, retroflex vs dental, sibilants, r/l, geminates, and Sanskritic clusters such as pr → p, kṣ → kh, ts → cch, and m before a consonant → anusvāra.
   - Only single-word entries of the Phase 3/4 lexicon are reused. Multi-word phrases are not, so no bundled passage is ever looked up whole.
4. **Gloss composition.** Each analysis becomes a gloss in both languages:
   - English: "by X", "of X", "in X", plurals, "was caused to be written", "should be done", "having come", and so on;
   - Marathi: oblique-case postpositions (राजाने, संघामध्ये, भिक्षूंनी) and verb forms;
   - light English reordering: genitives, *ca*, *vā … vā* → "or", number + "consecrated {n} years", royal titles.
5. **Unknown words.** An unknown word stays whole as its reading. A typed word that cannot be fully analysed is never split into dictionary fragments. Words joined across an editor's space or a line break are allowed only when they join whole words.
6. **Output kind.** The result is `translation` when at least one word with meaning is recognised, `name` when only names are recognised, and otherwise `reading`. There is no gate.

### Sources for the vocabulary
- **Hultzsch, *Inscriptions of Asoka* (CII I), 1925:** the published readings (used since Phase 4) and the Index of words (PDF pages 420–447), used as attestation.
- **Woolner, *Asoka Text and Glossary* Part II, 1924:** archive.org item `nifr_asoka-text-and-glossary-part-2…`, CC0 scan, saved in `sources/woolner_1924/`.
- **Citations:** `tools/cite_lexicon.py` records the Woolner glossary line and the quoted English sense, and the Hultzsch index pages, for each stem. 361 of 413 stems are attested. The 52 without a citation are mostly compounds whose parts are attested; they are listed in the CSV.
- **Marathi glosses:** drafts written for this build, **pending review**.
- **No translation service:** no online or LLM translation provider is used. There is no API key, and none was needed.

### Results (`results/phase5/text_eval_final/report.json`)
**A. Script conversion vs an independent oracle.** The oracle builds expected values from Unicode character *names*, not from the converter's tables (`tests/translit_oracle.py`).

| Group | Cases | Output available | Roman and Devanagari exact |
|---|---|---|---|
| Single akshara (34+4 consonants × every vowel sign and modifier, independent vowels) | 776 | 776 | 776 |
| Two-akshara inputs | 624 | 624 | 624 |
| Conjuncts with virāma | 63 | 63 | 63 |
| Final virāma | 10 | 10 | 10 |
| Digits, additive numbers (25, 256 with joiner), punctuation, spacing | 15 | 15 | 15 |
| **Total** | **1,488** | **100%** | **100%** |

**B. Published readings.** The Unicode Brahmi of each source was converted and compared, character by character, with that source's own transliteration:
- **Lumbini:** 0.973. **Nigali Sagar:** 0.972. **Girnar (Antiochus):** 1.00. **21 held-out items:** 0.81–1.00.
- **Every mismatch inspected is a difference inside the source, not a conversion error.** Examples:
  - the Brahmi typed in the source has *jāta* where the published reading has *jāte*;
  - Bharhut's source Brahmi has *vivadevasa* where its transliteration has *Visadevasa*;
  - the editors' lacunae are typed as dandas.
- Conversion correctness itself is measured by the oracle in A.

**C. Input categories.** Availability means a reading was returned: no error and no blank result.

| Category | Inputs | Reading available | Output kind |
|---|---|---|---|
| Two characters | 624 | 624 | 553 reading, 67 translation (they form a word), 4 name |
| Unfamiliar names | 20 | 20 | 16 reading, 1 name, 3 translated as words (failure, see below) |
| Passages of 100+ characters | 14 | 14 | 13 translation, 1 reading |
| Mixed scripts (Brahmi + Latin + digits + Devanagari digits) | 6 | 6 | — |
| Unsupported characters (unassigned code point, CJK, emoji, orphan signs) | 5 | 5 | shown as `[?]` / `?` |
| Vocabulary gaps (known sentence with unknown names) | 5 | 5 | 5 translation, names kept as ‹…› |

**D. Translation scored against cited references (direct text, no OCR).**

| Set | Phase 4 engine | Phase 5 engine |
|---|---|---|
| Development (Lumbini, Nigali Sagar, Sarnath, Barabar II; hand-defined meaning units) | EN 29/52, MR 12/17, unsupported additions 0; refuses Sarnath | **EN 50/52, MR 17/17, unsupported additions 0** |
| Held-out: 25 passages from `heldout_text_p5.json` + 7 reserved inscriptions (32 items; cited readings and translations) | translated 2 of 32, content-word recall **0.0** | translated 20 of 32, content-word recall **0.122** (53/435), **53 candidate unsupported terms** |

How to read the held-out row:
- **Not like the development set.** The held-out texts are mostly *not* Ashokan: Satavahana, Mathura and Sunga-era Prakrit, some Sanskritised. They test the engine on genuinely new language. Recall is low, and the engine still adds wrong glosses.
- **What the unsupported-term count means.** It counts content terms in the output that do not appear in the cited English (automatic; listed per item in the report).
- **Typical false glosses:**
  - *sa* (he, Sanskrit *saḥ*) glossed "six";
  - *deva* inside names glossed "queen";
  - *bhagava-* forms glossed "the Blessed One";
  - names built from real words: *mahiṃda* → "Great this", *saṃghamitā* → "Saṃgha friends", *devadata* → "Queen was given".
- **Better examples:**
  - Saru Maru: "Piyadasi indeed king prince … this country ‹papunitha› for pleasure tour". The reference has "the king … called Piyadasi came to this place for a pleasure tour while still a prince".
  - Bharhut A34: "‹vedisā› ‹cāpadevāyā› ‹revatimitabhāriyāya› first pillar gift". The reference is "The first pillar (is) the gift of Chāpadevāyā, the wife of Revatimita, from Vedisa".
- **Marathi on held-out texts:** no cited Marathi translation exists, so held-out Marathi is unscored.

**Text-mode verdict:**
- **Output availability and transliteration:** 100%; this requirement is met.
- **Ashokan development passages:** translation works.
- **New, non-Ashokan language:** translation is weak, and it can still assign word meanings to names that look like ordinary words. Shown to users as a literal gloss.

## 2. Image mode

### Pipeline (`brahmi_transcript/learned_ocr5.py`)
The engine takes a full photo; it needs no boxes, line coordinates or glyph correction.
1. **EXIF and scale.** EXIF orientation is applied and the image is converted to greyscale. Photos are worked on at most 3,000 px.
2. **Scale and orientation search.**
   - Letter-height hypotheses (×1.25 steps) and two axis orientations (0°, 90°) are each scored as: mean detector core probability × mean **glyph probability** from the recogniser's new glyph / not-glyph head × evidence weight (1 − e^(−n/6)).
   - Texture read at the wrong scale scores low. Two lucky candidates cannot beat a whole text block.
   - If nothing looks like text, the result is "No Brahmi text was found".
3. **Lines.** Lines are built by chaining letter-sized cores at the same height. Phase 4 used connected components of a line map, which merged Barabar's letters with the wall texture.
4. **Region and line filter.** A line is kept only if:
   - its mean glyph probability is at least 0.45;
   - its letter height is within 0.55–1.7× the main text;
   - it is not an isolated short line far from the text block.
   Single candidates with glyph probability below 0.15 are dropped.
5. **0° vs 180°.** Decided by mean recogniser confidence.
6. **Recogniser.** A factorised recogniser (consonant × vowel sign × anusvāra) with a shared temperature (T = 1.95) fitted by NLL on the validation-site real crops. An akshara is flagged uncertain if its calibrated top-1 probability is below 0.5.
7. **Translation.** The same backend as Text mode is used. A word is used for meaning only if all of these hold:
   - every sign in it has probability ≥ 0.5;
   - it is at least 3 signs long, or 2 signs each with p ≥ 0.85;
   - one lower-ranked alternative is allowed only in words of 5+ signs;
   - it is a direct analysis: compound, fused-word and bare-stem analyses are not used on OCR;
   - a visually separated word of up to 8 signs must be analysed completely.
   Otherwise the reading is shown, with `?` on uncertain signs.

### Training data (all provenance-tracked; test sites never used)
| Source | Use | Count |
|---|---|---|
| Phase 4 manifest: clean dataset glyphs, 1925 rubbing plates of training sites, synthetic carved/rubbing crops | recogniser | 2,212 + 1,214 + 4,840 |
| Noto Sans Brahmi renders (OFL) with photo-like degradation, every consonant × vowel × anusvāra, `synthetic_print` | recogniser | 4,480 |
| Negatives: texture-only stone/plaster/cave-wall pages, between-line strips, crops straddling two glyphs | glyph head | sampled online |
| Synthetic clear pages: Noto print and handwritten-style lines from the Brahmi_cleaned **train** split, photo-like | detector | 500 pages |
| Texture-only negative pages | detector | 200 pages |
| Phase 4 detector sources: synthetic carved pages and training-site plates | detector | 300 + 33 |
| **Real stone photos:** 27 Commons photos from 12 training sites (`photos/train_p5/manifest.json`; licence, author and URL per photo; Nigali Sagar excluded because it is a development photo) | real crops | 503 aligned crops from Girnar, Dhauli and Lauriya-Araraj (460 "agree" used for training; 43 "substitution" sent to `datasets/page_ocr/real_crops/review_queue_substitutions.csv`) |

How the real crops were labelled:
- **Whole-photo alignment failed.** Aligning each whole photo to its site reading gave at most 12% confident glyphs; a photo shows an unknown stretch of a long edict.
- **Line-level alignment instead (`recognition/page_ocr/real_align.py`).** Each detected line is aligned (Smith-Waterman) to the reading and compared with 30 shuffled readings. A line is accepted at z ≥ 4, with a run of 6 or more and at least 60% agreement. 46 of 171 lines were accepted.
- **Spot check.** I checked 48 crops by eye (`tmp/p5/real_crops_sheet.png`). Most "agree" labels look right; "substitution" labels were less reliable, so they were withheld from training.
- **Review.** These are draft labels, not expert-checked.

### Model selection (all done on validation and development data before the reserved runs; `models/page_ocr/selected/selected.json`)
| Recogniser | Validation (Lumbini crops, mean akshara accuracy) | Mean tolerant syllable error, 5 development photos |
|---|---|---|
| **p5a**: from scratch, data above (selected) | **0.817** | **0.606** |
| p5b: same data, initialised from the Phase 4 recogniser | 0.744 | — |
| p5c: p5a + 460 real stone crops | 0.801 | 0.617 |

- **Real crops did not help.** They did not improve either criterion, so p5c is reported but not used.
- **Calibration** (on only 94 validation crops):
  - joint top-1 confidence 0.89 → 0.72 against an accuracy of 0.80;
  - ECE 0.159 → 0.186, i.e. slightly under-confident afterwards (the safe direction).
  - The ECE-optimal temperature (0.55) would have sharpened the model, which is the Phase 4 failure, so it was not used.
- **Detector:** a single fine-tune of the Phase 4 detector (p5a).

### Results — clear images, held-out (frozen models)
- **Test set:** `tests/clear_p5`, made before any training (`recognition/page_ocr/make_clear_test.py`):
  - **printed:** Segoe UI Historic, a font never used for training;
  - **handwritten-style:** glyphs from the Brahmi_cleaned TEST split, never used for training.
- **Images:** 13 printed and 10 handwritten, 1–5 lines each, including names and a 105-character passage. Each has a camera-like degradation: perspective, lighting gradient, blur, noise and JPEG.
- **These are rendered images, not camera photographs** (see Limits).

| Set | Engine | Line detection (reference lines found) | False-positive lines | Character accuracy |
|---|---|---|---|---|
| All 23 | Phase 4 | 93.3% | 581 | 14.5% |
| All 23 | **Phase 5** | **96.7%** | **2** | **88.5%** |
| Printed (13) | Phase 5 | 94.4% | 2 | 84.5% |
| Handwritten-style (10) | Phase 5 | 100% | 0 | 98.0% |

- **Targets:** ≥90% line detection is **met** (96.7%). ≥90% character accuracy is **missed** overall (88.5%) and for printed (84.5%), and **met** for handwritten-style (98%).
- **Per-image errors:**
  - `p_rama` (2 aksharas): not found.
  - `p_kunala` → *kunama*.
  - `p_mahinda` → *maphida*.
  - `p_upagupta` → *upagutu*: the conjunct *pta* cannot be represented by the factorised model.
  - In the passage: *ja* → *bā*, *ha* → *pha*.
  - The full per-image table is in `results/phase5/tables.md`.

### Results — development stone photos (regressions; Sarnath and Barabar were the Phase 4 test set)
Syllable error = akshara edit distance ÷ reference aksharas; character error = Unicode code-point edit distance.

| Photo | Engine | Lines found / ref | False-positive lines | Syllable error tolerant / exact | Character error | Output | Unsupported additions |
|---|---|---|---|---|---|---|---|
| Lumbini | Phase 4 | 5/5 | 2 | 0.567 / 0.722 | 0.554 | translation, 3/13 EN units | "animals" |
| Lumbini | **Phase 5** | 5/5 | **0** | **0.411 / 0.500** | **0.372** | translation, 2/13 EN units | **0** |
| Nigali Sagar | Phase 4 | (no bands) | — | 0.586 / 0.657 | 0.556 | 0/12 | 0 |
| Nigali Sagar | **Phase 5** | (no bands) | — | **0.500 / 0.586** | **0.509** | 1/12 | 0 |
| Sarnath full | Phase 4 | 8/8 | 4 | 0.676 / 0.746 | 0.651 | 2/18 | 0 |
| Sarnath full | **Phase 5** | 7/8 | **1** | **0.648 / 0.699** | **0.623** | reading only | 0 |
| Sarnath close-up | Phase 4 | 3/4 | 1 | 0.812 / 0.872 | 0.813 | 1/18 | **"relatives"** |
| Sarnath close-up | **Phase 5** | 3/4 | 1 | 0.797 / 0.872 | 0.794 | reading only | **0** |
| Barabar II | Phase 4 | 4/4 at a wrong scale, 130 lines | 89 | 15.1 / 15.2 | 4.94 | reading | 0 |
| Barabar II | **Phase 5** | 3/4 | **0** | **0.676 / 0.784** | **0.717** | reading only | 0 |

How each Phase 4 failure fared:
- **Barabar scale and region:** fixed. Correct letter size, 0 false lines.
- **Sarnath extra lines:** 4 → 1 on the full photo.
- **Overconfidence:** on the Sarnath close-up Phase 5 flags most signs uncertain, and the "relatives" invention is gone.
- **Recognition accuracy itself improved only modestly.**

### Results — reserved final stone photos (never used for tuning; bands marked after freezing)
`tests/reference_p5_final.json` lists 8 Commons photos of 7 sites outside the training split. Their readings and translations are cited per item; licences and authors are in each `meta.json`.

**They are mostly later Brahmi.** Satavahana, Sunga and Kushan-era letter forms (Naneghat, Karla, Kanaganahalli, Heliodorus) differ from the Ashokan forms the models learned.

| Photo | Engine | Lines found / ref | False-positive lines | Syllable error tolerant / exact | Character error | Output | Meaning recovered | Unsupported additions | Time s |
|---|---|---|---|---|---|---|---|---|---|
| Heliodorus pillar | Phase 4 | 7/7 | 43 | 4.92 / 4.97 | 1.22 | reading | 0/35 | 0 | 10.5 |
| Heliodorus pillar | Phase 5 | 3/7 | 0 | 0.961 / 0.971 | 0.94 | reading | 0/35 | 0 | 4.1 |
| Saru Maru (faint) | Phase 4 | 5/5 (first run); memory failure in the re-run | 33 | 20.8 / 21.0 | 19.5 | reading | 0/13 | 0 | 29 |
| Saru Maru (faint) | Phase 5 | 2/5 | 0 | 0.939 / 0.939 | 0.872 | reading | 0/13 | 0 | 5.6 |
| Karla pillar 9 | Phase 4 | 3/3 | 2 | 0.857 / 0.952 | 1.04 | translation (nonsense gloss) | 0/5 | 0 | 16.8 |
| Karla pillar 9 | Phase 5 | 3/3 | 0 | 0.857 / 0.905 | 1.04 | reading | 0/5 | 0 | 4.5 |
| Bharhut A34, crop | Phase 4 | 1/1 | 0 | 3.32 / 3.44 | 2.42 | reading | 0/7 | 0 | 1.1 |
| Bharhut A34, crop | Phase 5 | 1/1 | 0 | 0.96 / 0.96 | 0.805 | reading | 0/7 | 0 | 1.4 |
| Bharhut A34, whole pillar (vertical text) | Phase 4 | 1/1 | 8 | 1.24 / 1.24 | 1.05 | reading | 0/7 | 0 | 9.9 |
| Bharhut A34, whole pillar (vertical text) | Phase 5 | **0/1** | 5 | 0.92 / 0.92 | 0.805 | reading | 0/7 | 0 | 8.2 |
| Kanaganahalli label | Phase 4 | 1/1 | 0 | 2.6 / 2.8 | 1.88 | reading | 0/2 | 0 | 2.0 |
| Kanaganahalli label | Phase 5 | 1/1 | 0 | 1.4 / 1.6 | 0.875 | reading | 0/2 | 0 | 2.5 |
| Ai-Khanoum coin (metal) | Phase 4 | 1/1 | 4 | 3.89 / 3.89 | 2.53 | reading | 0/2 | 0 | 5.5 |
| Ai-Khanoum coin (metal) | Phase 5 | 1/1 | 3 | 2.67 / 2.67 | 2.27 | reading | 0/2 | 0 | 4.5 |
| Naneghat detail | Phase 4 | 1/1 | 0 | 18.6 / 18.9 | 12.4 | reading | 0/2 | 0 | 3.7 |
| Naneghat detail | Phase 5 | 1/1 | 0 | 0.778 / 1.00 | 0.50 | reading | 0/2 | 0 | 2.9 |

Phase 5 line recall on the reserved photos is 12 of 20 reference lines (60%), with 8 false lines. Phase 4 reaches 20 of 20, but it does so by reading the whole surface: 90 false lines. Phase 4's Saru Maru figures are from its first run.

### Photo → translation vs direct text
**Direct text** (the published reading typed in) is translated: see section 1, D.

**From photos:**
- **Development photos:** Lumbini and Nigali Sagar give partial English and Marathi, with 0 unsupported additions.
  - Lumbini recovers 2 of 13 meaning units: "twenty" and "born". The second comes from a wrongly analysed verb form, "will cause to be born", so it is a hit only on paper.
  - Nigali Sagar recovers 1 of 12: "himself".
- **The other photos, including all reserved ones:** no word passes the confidence rule, so they give the reading only.
- **Fewer refusals are not the same as better accuracy.** Phase 5 produces *fewer* photo translations than Phase 4, because it refuses to build meaning on uncertain signs. It recovers no more meaning from stone; it no longer invents meaning.

### A newly written or printed name
- **Printed:** `tests/clear_p5/p_*.jpg`, Segoe UI Historic.
- **Handwritten-style:** `h_*.jpg`, test-split glyphs.
- **Printed single names:** 6 of 10 read exactly: *sītā*, *asoka*, *gotamī*, *vasudeva*, *nāgasena*, *kāludāyī*.
- **Handwritten-style single names:** 5 of 6 read exactly; *nāgasena* came out as *nāgūsena*.
- **Words:** the words *dhaṃma* and *dhaṃmalipi* were also read exactly.
- **Recognised as names in the app:** *asoka*, *piyadasi*, *devānaṃpiya*.
- **Weathered inscriptions are far harder:** see the stone tables above.

## 3. Live Windows app run
- **Script:** `tests/ui_phase5_run.py` drives the real `MainWindow`, the same code as `BrahmiTranscript.pyw`.
- **Results:** `results/phase5/ui_run/ui_run.json` and 19 screenshots.
- **Text inputs:** answered in 0.03–0.05 s.
- **Image inputs:** 0.9–8.0 s on this PC (GeForce RTX 2050, 4 GB). An earlier live run, with other programs competing for memory, took up to 19.5 s.
- **Responsiveness:** the UI never freezes for longer than 0.12 s, except on the first image, where model loading stalls it for about 2.4 s.

| Input | Shown |
|---|---|
| 𑀔𑀕 (two characters) | Reading *khaga* / *खग*; "No known word … reading only" |
| 𑀓𑀼𑀡𑀸𑀮 (unfamiliar name) | Reading *kuṇāla* / *कुणाल*; reading only |
| 𑀅𑀲𑁄𑀓 | Reading *asoka* / *असोक*; "Recognised as a name: asoka = Asoka" |
| 𑀥𑀁𑀫 | *dhaṃma* / *धंम*; EN "The Dhamma (moral law)."; MR "धम्म।" |
| Three-line passage with two unknown names (`T05`) | EN "Devānaṃpiya (Beloved of the Gods) Piyadasi king thus I this Dhamma inscription ‹mahiṃdena› was caused to be written and ‹kuṇālasa› … everywhere in dominion many years good and gift and compassion and self-control." Marathi in parallel |
| *rāma* + the Lumbini opening (mixed short and long) | EN "‹rāma› by Devānaṃpiya (Beloved of the Gods) Piyadasi the king having been consecrated twenty years himself having come worshipped" |
| Handwritten-style *asoka* image | Reading *asoka*; recognised as a name |
| Printed passage image | Reading with `?` on 14 uncertain signs; partial EN and MR with unread parts as ‹…› |
| Stone photos | Reading with `?` marks; "No word could be read reliably enough to translate" |

The full table is in `results/phase5/tables.md`.

## 4. Requirement check
| Requirement | Result |
|---|---|
| 100% valid-input output availability on the direct-text test set | **Met:** 1,488/1,488 oracle cases, 674/674 category inputs |
| Correct transliteration against expected readings | **Met** against the Unicode-name oracle (100%). Published-reading comparisons differ only where the sources disagree internally |
| No dictionary percentages shown; transliteration labelled as script conversion; unknown words visible | **Met** (screenshots T01–T06) |
| Hard 50% gate replaced; low coverage never blanks the result | **Met** |
| Source-language-aware translation evaluated on new input | Done. Development 50/52 units; held-out recall 0.122, with 53 candidate unsupported terms (weak) |
| ≥90% reference line detection on held-out clear images | **Met:** 96.7% |
| ≥90% character accuracy on held-out clear images | **Missed:** 88.5% overall (printed 84.5%, handwritten-style 98%) |
| False-positive lines and character/syllable error on stone photos, per photo | Reported above; recognition on stone is not usable yet |
| No unsupported meaning added from photos | **Met** on all development and reserved photos (0). On held-out direct text it is **not met**: see D |
| Phase 4 loadable as baseline | **Met:** `BRAHMI_ENGINE=phase4`, `--engine phase4`; CLI regression in `logs/phase5_cli_regression.log` (Phase 3 also loads; it finds no text on Barabar, as before) |

## 5. Failures, with reproducible examples
Each command reproduces the failure on the frozen build.
1. **2-akshara printed name not found** (`tests/clear_p5/p_rama.jpg`): 2 false lines, the text is not read.
   ```powershell
   .\.venv\Scripts\python.exe -I -X utf8 brahmi_cli.py image tests\clear_p5\p_rama.jpg
   ```
2. **Printed-font confusions:**
   - `p_kunala.jpg` → *kunama*: ṇā/la vs na/ma.
   - `p_passage.jpg` → *ja*→*bā*, *ha*→*pha*.
   - `p_upagupta.jpg`: the conjunct *pta* is outside the factorised model.
3. **Stone recognition:** every reserved photo has syllable error ≥ 0.78. Example:
   ```powershell
   .\.venv\Scripts\python.exe -I -X utf8 brahmi_cli.py image photos\final_p5\heliodorus_besnagar\heliodorus_besnagar_01.jpg
   ```
   It reads 3 of 7 lines and recognises almost no letters. Diagnostics (boxes, scores, probes) are in the `--out` folder.
4. **Vertical text on a large sculpture** (`photos/final_p5/bharhut_a34/bharhut_a34_02.jpg`): the label is missed and 5 false lines are reported.
5. **Names that are also words, in Text mode:**
   ```powershell
   .\.venv\Scripts\python.exe -I -X utf8 brahmi_cli.py text "𑀫𑀳𑀺𑀁𑀤"
   ```
   This gives "Great this." Likewise *saṃghamitā* gives "Saṃgha friends" and *devadata* gives "Queen was given".
6. **Held-out (non-Ashokan) passages:** wrong glosses such as *sa* → "six" (per item in `results/phase5/text_eval_final/report.json`, `D_translation.heldout[*].p5.auto.candidate_unsupported`).
7. **Memory on this PC:** with about 5 GB of commit memory free, the Phase 3 engine (Karla photo) and the Phase 4 engine (Saru Maru) ran out of host memory during evaluation.
   - Phase 5 hit the same error in the first live-app run on 3 large photos.
   - Fixed by releasing memory between runs. The app now shows a "not enough free memory" message instead of a crash text.
   - The second and third live runs completed all 13 images.

## 6. Changes after the first freeze (stated so the numbers can be judged)
The models were frozen and the first final runs were made (`models/page_ocr/selected/freeze_v1_before_postfreeze_fixes.json`; first results in `results/phase5/clear_test`, `stone_final`, `text_eval`). Four changes followed:
1. **Memory release and the "out of memory" message** (live app run). OCR outputs are unchanged; the readings are identical across runs.
2. **Text mode: unknown typed words kept whole.** Found in the live-app run on my own test passage: "kuṇālasa" had become "‹ku› not ‹la› truth". The fix:
   - leaves development text results unchanged (50/52, 0 unsupported);
   - changes held-out text from recall 0.159, 177 candidate unsupported terms (frozen v1) to recall 0.122, 53 candidate unsupported terms (final).
   **The held-out text set had already been seen when this fix was made**, so the final held-out numbers are not blind. The v1 numbers are the blind ones.
3. **Image mode: the same whole-word rule for short, visually separated words.** Found on the development clear set: "yasodhalā" had become "Glory ‹dhalā›". OCR metrics are unchanged. The reserved clear names no longer receive invented glosses: "vasudeva" had been "‹vasu› queen" and "kāludāyī" had been "‹kālu› compassion".
4. **App wording** for "no reliable word in a photo".

## 7. Readiness for Android Studio
- **Reuse as is (pure Python, no dependencies):** `script.py`, `prakrit.py`, `translate.py` and `data/*.tsv|csv`.
  - Under Chaquopy they run unchanged.
  - A Kotlin port is straightforward: tables, a dynamic-programming segmenter and regex suffix tables.
  - The output contract (`reading`, `kind`, `english`, `marathi`, `notes`, `words`) is stable and UI-independent.
- **Image models:** two small PyTorch networks (detector 3.4 MB, recogniser 4.8 MB). They can be exported to TorchScript or ONNX for mobile.
  - On this laptop GPU, scale search takes 1–15 s per photo; on a phone CPU expect several times longer. Limit the hypotheses, for example from the camera framing.
- **Not ready:**
  - recognition on real stone (syllable error 0.41–2.7);
  - printed-font accuracy (84.5%);
  - false glosses on non-Ashokan text and on names that are also words;
  - the Marathi, which needs a reviewer.
- **Recommendation:**
  - Ship Text mode, and Image mode for clear, framed text (names and printed pages), to Android.
  - Label stone-photo results as "reading only, experimental".
- **Pending:** a real phone photo of a printed and a handwritten name still has to be tested; all clear-image tests here are renders.

## Limits and provenance
- **Clear-image tests are rendered images** with camera-like degradation, not camera photos. Please add 3–5 phone photos of a printed and a handwritten Brahmi name to `tests/clear_p5/` and run:
  ```powershell
  .\.venv\Scripts\python.exe -I -X utf8 brahmi_cli.py image <photo>
  ```
- **Reserved sets.** The reserved photos and held-out texts were collected by a separate helper. Their readings were not opened before the models were frozen; the image bands were marked by eye after freezing.
  - **One exception:** while scouting candidate pages before the reserved set existed, I saw one line of the Piprahwa reading on Wikipedia. Piprahwa is a held-out *text* item. None of its specific words (*salila*, *nidhana*, *sukiti*, …) is in the lexicon.
- **Training-site photos:** licence caveats are recorded per photo in `photos/train_p5/manifest.json`. Brahmagiri and Siddapura carry a third-party watermark. Jaugada's source has no recorded permission.
- **Expert review pending:**
  - the stem glosses and all Marathi;
  - the 460 real-crop labels and 43 substitution labels;
  - the Phase 4 review queue;
  - the character map.

## Reproduce
Synthetic data, held-out sets, training and calibration, then evaluation and the live run. Run from `D:\BRAHMNI_PROJECT`, in this order.

1. Synthetic data:
   ```powershell
   .\.venv\Scripts\python.exe -I -X utf8 recognition\page_ocr\synth_clear.py negatives --n 200
   ```
   ```powershell
   .\.venv\Scripts\python.exe -I -X utf8 recognition\page_ocr\synth_clear.py crops --per-class 8
   ```
   ```powershell
   .\.venv\Scripts\python.exe -I -X utf8 recognition\page_ocr\synth_clear.py pages --n 500
   ```
2. Held-out and development clear-image sets:
   ```powershell
   .\.venv\Scripts\python.exe -I -X utf8 recognition\page_ocr\make_clear_test.py
   ```
   ```powershell
   .\.venv\Scripts\python.exe -I -X utf8 recognition\page_ocr\make_clear_dev.py
   ```
3. Detector:
   ```powershell
   .\.venv\Scripts\python.exe -I -X utf8 recognition\page_ocr\detector5.py --variant p5a --epochs 12 --steps 120
   ```
4. Recogniser (selected variant p5a):
   ```powershell
   .\.venv\Scripts\python.exe -I -X utf8 recognition\page_ocr\recognizer5.py train --variant p5a --manifest datasets\glyph_detector\manifests\recognizer_r1.csv datasets\page_ocr\synthetic\crops_print_manifest.csv --epochs 16 --steps 200
   ```
5. Real stone crops (round C, compared but not selected):
   ```powershell
   .\.venv\Scripts\python.exe -I -X utf8 recognition\page_ocr\real_crops.py --models models\page_ocr\round_a\selected.json
   ```
   ```powershell
   .\.venv\Scripts\python.exe -I -X utf8 recognition\page_ocr\real_align.py
   ```
6. Lexicon citations:
   ```powershell
   .\.venv\Scripts\python.exe -I -X utf8 tools\cite_lexicon.py
   ```
7. Evaluation:
   ```powershell
   .\.venv\Scripts\python.exe -I -X utf8 tests\eval_p5_text.py --out results\phase5\text_eval_final
   ```
   ```powershell
   .\.venv\Scripts\python.exe -I -X utf8 tests\eval_p5_image.py --set clear_test --engines phase4 phase5 --out results\phase5\clear_test_final
   ```
   ```powershell
   .\.venv\Scripts\python.exe -I -X utf8 tests\eval_p5_image.py --set stone_dev --engines phase4 phase5 --out results\phase5\stone_dev_final
   ```
   ```powershell
   .\.venv\Scripts\python.exe -I -X utf8 tests\eval_p5_image.py --set stone_final --engines phase4 phase5 --out results\phase5\stone_final_final
   ```
8. Live run of the Windows app:
   ```powershell
   .\.venv\Scripts\python.exe -I -X utf8 tests\ui_phase5_run.py --out results\phase5\ui_run
   ```
