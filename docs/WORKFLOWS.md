# Workflows: from input to reading, English and Marathi

![Workflows](images/workflows.png)

## Three kinds of output

| Output | What it is | Where it comes from |
|---|---|---|
| **Reading** | Sign-by-sign conversion to Roman (IAST) and Devanagari. No meaning is implied. | `src/brahmi_transcript/script.py`. Always available for valid input. |
| **Word Lookup meaning** | One word → its entry in the 3,000-word list, or a listed name | `data/*.csv` through `src/dhamma_lipi/vocab.py` |
| **Passage translation** | Ashokan Prakrit words → stems + endings → English and Marathi sentences | `src/brahmi_transcript/prakrit.py`, `translate.py`, `compose.py`, `src/brahmi_transcript/data/` |

The neural networks only produce **signs**. Meanings always come from the vocabulary files or from the lexicon and
grammar rules. An unknown word is never given an invented meaning.

![Meaning sources](images/meaning.png)

## A. Translate → Text Input

1. **Input.**
   - You can type or paste Unicode Brahmi, Devanagari or Roman (IAST).
   - Alternatively, switch on Latin-key typing (`typing.py`, `phonetic.py`); for example, `sabe satta sukhita hontu`
     becomes Brahmi as you type.
2. **Tokens.** `script.py` splits the text into aksharas (syllables), word spaces, punctuation and line ends.
3. **Language.** `languages.py` picks Ashokan/Pali Prakrit, Later Prakrit, Old Tamil or Sanskrit. You can override it.
4. **Word analysis.** `prakrit.py` normalises spelling and finds the stem with its case or verb ending, compounds and
   enclitics. It uses the stem lexicon `src/brahmi_transcript/data/prakrit_stems.tsv` and the attested forms in
   `ashokan_lexicon*.csv`.
5. **Names.** `translate.py` replaces runs of unknown words that spell a listed name (`data/dhamma_lipi_names.csv`)
   with that name.
6. **Sentences.** `compose.py` turns the analysed words into English and Marathi, sentence by sentence:
   - case endings give the roles: subject, object, agent, "of";
   - Marathi verb forms come from `verb_forms.tsv`;
   - unknown words are shown as names or `…` and listed in the notes.
7. **Output.** The Reading, English and मराठी cards. Old Tamil gets a reading and English only; Sanskrit gets a
   reading only.

The 3,000-word list does **not** limit general translation; it is used here only for names.

## B. Translate → Image Input

![Page OCR](images/pageocr.png)

1. **Photo → text finding.** `learned_ocr5.py` is configured by `models/inscription_ocr/selected/selected.json`.
   - It tries several letter-height and orientation hypotheses with the U-Net detector.
   - It keeps the lines whose glyphs look like glyphs.
   - It cuts one crop per glyph.
2. **Glyph recognition.**
   - The ensemble of two page recognisers (p5a + p6b_conj) gives the top-3 aksharas per glyph, with calibrated
     probabilities.
   - Low-probability signs are marked as uncertain.
   - The word recogniser (FactorNet7) adds a second opinion.
3. **Translation.** The tokens go through the same path as text (steps 3–7 of A), with stricter rules: a word is
   accepted only when every sign in it is read confidently. The screen shows "Partial translation" when only some
   words are understood.
4. **Word-photo route** (`src/dhamma_lipi/photo_route.py`). The Word Lookup reader (C) also runs when both of these hold:
   - the page OCR found at most one line of at most 14 signs, or no text at all;
   - the source language is Auto or Prakrit.

   Its result is shown when it reads one line of at most 3 words and every word is a confirmed list word or listed
   name. With Prakrit selected, only Ashokan Prakrit entries and names count. Otherwise the general result above
   stays.

## C. Word Lookup (typed text or photo)

![Word OCR](images/wordocr.png)

- **Typed or pasted text** (`src/dhamma_lipi/vocab.py`):
  - each word is matched by its exact key, then a *loose* key, then a *variant* key;
    - the loose key absorbs virama and conjunct differences and nasal-before-stop;
    - the variant key absorbs long i/u versus short i/u;
  - full names are matched over space-separated words;
  - a word outside the list gets the message "not in the list". No inflected forms are generated.
- **Photo** (`src/dhamma_lipi/word_ocr.py`, entry point `WordOCR.read()`):
  1. `recognise()` first runs the same text finder as B.1 (`LearnedOCR5.locate()`). FactorNet7
     (`models/word_ocr/recognizer_p7a/best.pt`) then gives per-glyph probabilities for the consonant, subjoined
     consonant, vowel sign and modifier.
  2. `match_word()` aligns every list word to the glyphs and measures the cost of each glyph as its "gap" from that
     glyph's best reading.
  3. `decide_word()` / `decide_line()` / `decide_name()` / `decide_read()` apply the acceptance rule. A word is
     accepted only when all four conditions hold:
     - the photo is readable: mean probability ≥ `MIN_MEAN_P`;
     - the best word's total gap is ≤ `MAX_GAP_TOTAL`;
     - each glyph's gap is ≤ `MAX_GAP_PER_GLYPH`;
     - no other word is within `MARGIN`.
     
     The thresholds are stored in `models/word_ocr/selected/selected.json` and were tuned on development images
     only.
  4. Otherwise the result is "two possible words", "not in the list" or "not readable", never a guess.
- **Output** (`src/dhamma_lipi/respond.py`): the word in Brahmi, Roman and Devanagari, with its English and Marathi
  meanings, and a historical or modern marker.
