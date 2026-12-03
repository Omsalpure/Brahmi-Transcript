# Dhamma Lipi 3,000-word vocabulary

- **Canonical file:** `data/dhamma_lipi_words.csv` (UTF-8, one row per distinct headword, exactly 3,000 rows).
- **Full names:** `data/dhamma_lipi_names.csv` (not counted in the 3,000).
- **Rebuild:**

  ```powershell
  .\.venv\Scripts\python.exe -I -X utf8 phase7\vocab_candidates.py --kaikki D:\dl_p7\kaikki\marathi.jsonl
  .\.venv\Scripts\python.exe -I -X utf8 phase7\vocab_score.py
  .\.venv\Scripts\python.exe -I -X utf8 phase7\vocab_select.py --en-mr data_p7\wiktionary_en_mr_translations.jsonl
  .\.venv\Scripts\python.exe -I -X utf8 phase7\check_meanings.py
  .\.venv\Scripts\python.exe -I -X utf8 phase7\validate_vocab.py
  .\.venv\Scripts\python.exe -I -X utf8 phase7\vocab_doc_stats.py
  ```

- **Validation:** `phase7\validate_vocab.py` (structure and production lookup) and `phase7\check_meanings.py` (every meaning traced to its source).
- **Numbers in this document:** every count about the list (categories, status, review, AI review rounds, folds, shared keys, roman readings, validation) is in the generated section at the end ("Numbers (generated)"), written by `phase7\vocab_doc_stats.py` from the CSV and the result files; the prose does not repeat them. `vocab_doc_stats.py --check` reports whether the section is stale.

## Columns

| Column | Content |
|---|---|
| entry_id | Stable ID `DL0001`–`DL3000`. IDs are assigned after sorting by category, then Roman reading. |
| dhamma_lipi | Headword in Unicode Brahmi (NFC). |
| roman | Roman reading (see the convention below). |
| devanagari | The same spelling in Devanagari. |
| source_language | One of: `Marathi`; `Ashokan Prakrit`; `Marathi (also Ashokan Prakrit)` when the same spelling exists in both. |
| english | English meaning(s). Several senses of one headword are separated by ` \| ` (one row, never extra rows). |
| marathi | Marathi meaning. For a modern Marathi word this is **the Marathi word itself**, in Devanagari (no separate Marathi gloss). For a Prakrit word it is the lexicon's Marathi gloss, a draft that needs review. |
| pos | Part of speech. |
| category | One of the nine categories of the Phase 7 brief. |
| status | `historical (attested in Ashokan inscriptions)` / `modern rendering (Marathi word written in Dhamma Lipi)` / `modern rendering; same spelling attested in Ashokan Prakrit`. "Historical" means a stem of the Prakrit lexicon with a Woolner/Hultzsch citation (see Sources). |
| source_reference | The source(s) for spelling and meaning (see below). |
| review_status | What has and has not been checked (see below). |
| alt_forms | Other spellings or forms that look up this headword, `;`-separated. |
| roman_source | `Wiktionary`, `IAST (published reading)`, `computed`, or `computed (Wiktionary reading did not match the spelling)`. |
| ai_review | `AI-reviewed (roundN): no confirmed issue`, `AI-reviewed (roundN): <note>` (a doubly confirmed remark, e.g. a common sense may be missing), or `AI review pending` (row new or changed since the last round). |
| english_familiarity_zipf, category_basis | The selection evidence (`AI review correction` when the AI review changed the category). |

## Spelling and Roman conventions

### Dhamma Lipi spelling

- **Modern words** are the standard Marathi Devanagari spelling (the Wiktionary headword), mapped letter for letter to the parallel Unicode Brahmi letters.
  - Vowel signs, anusvara (ं → 𑀁), visarga (ः → 𑀂) and candrabindu map directly.
  - ळ is written 𑀴 (Brahmi LLA).
  - A consonant cluster is written with the virama (𑁆) between its consonants, and fonts draw it as a conjunct.
- **Words that were excluded rather than respelled:**
  - letters Brahmi lacks: nukta letters, ॲ, ऑ, eyelash ऱ;
  - a final dead consonant;
  - three-consonant clusters, which the Photo-mode recogniser cannot represent.
- **Prakrit words** use the lexicon stem's IAST, converted akshara by akshara: dhaṃma = 𑀥𑀁𑀫. The lexicon normalises a stem to its eastern spelling where usual (`brahmi_transcript/data/prakrit_stems.tsv`). The Brahmi is that stem, not a form quoted from a particular inscription: inscribed forms are inflected and vary by edict, and the spelling has not been checked against each inscription.

### Roman reading

- **Modern words:** Wiktionary's Marathi romanisation, which drops silent inherent vowels (घर = *ghar*, चेहरा = *cehrā*). Its marks for the dental affricates are simplified (ċ → c, j̈ → j).
- **Prakrit words:** the lexicon stem's IAST.
- **Computed readings:** when Wiktionary gives no romanisation, when its reading spells other letters than the word, or when the AI review confirmed it wrong, the reading is computed letter by letter, with a word-final inherent *a* dropped. Counts per `roman_source` are in the generated section.

## How input is matched (`dhamma_lipi/vocab.py`)

Lookup tries three keys in order:

1. **Exact:** NFC, with ZWNJ/ZWJ ignored.
2. **Loose:** a nasal consonant + virama before a stop is read as anusvara, then every virama is ignored, and candrabindu is read as anusvara.
   - So the keyboard's conjunct form and the list's plain form match: *sAlpure* 𑀲𑀸𑀮𑁆𑀧𑀼𑀭𑁂 = 𑀲𑀸𑀮𑀧𑀼𑀭𑁂.
   - Nasal clusters match the list's anusvara spelling: *alankAr* 𑀅𑀮𑀦𑁆𑀓𑀸𑀭, Devanagari अलङ्कार and the list's 𑀅𑀮𑀁𑀓𑀸𑀭 all match. The nasals covered are dental n before any stop; ṅ, ñ, ṇ and m before a stop of their own class; and m before m (*kimmat* = 𑀓𑀺𑀁𑀫𑀢). n before n is not covered, because अन्न *anna* and Prakrit 𑀅𑀁𑀦 *aṃna* are different words.
   - This is a lookup key only. Stored spellings are not changed. `phase7/vocab_select.py` uses the same key when it folds forms.
   - A few headword pairs share a loose key because they are different words that differ only by a virama (𑀧𑀭𑀸𑀡𑀻 *parāṇī* "goad" / 𑀧𑁆𑀭𑀸𑀡𑀻 *prāṇī* "animal"). Each is found by its exact spelling first. An input that matches only their shared loose key returns both as "ambiguous". The validator lists these pairs under `loose_key_shared`; the current pairs are in the generated section.
3. **Variant:** long ī/ū read as short. This is used only if it identifies one headword, and the result says "spelling variant". Rows sharing this key are listed in the generated section.

Other rules:

- **Alternate forms** (`alt_forms`) are matched like headwords.
- **Inflected forms are not generated.** An inflected form that is not listed gets the "not in the 3,000-word list" message.
- **Input in any script, or a mix of scripts:** each script run is converted separately before lookup.
  - Brahmi is used as it is.
  - Devanagari is converted letter for letter.
  - Latin uses the phonetic keys, which also accept IAST.
    - *ṭh*/*ḍh* are aspirates.
    - *ng*/*nj* give a nasal followed by g/j, as in *angaṭhī*.
    - A word with IAST diacritics is read in lower case, because its capitals are only capitalisation. So a roman reading copied from a card can be pasted back: *Sāī Sālpure*, *Eśiyā*.
    - In a text that has such words, a capitalised word without diacritics is read in lower case too. Capitalised means the first letter is a capital and the rest are lower case, or all letters are capitals: *Om Sālpure*. A word with capitals inside it keeps its key meaning: *Sāī pANI* = sāī pāṇī.
    - Otherwise, capitals keep their key meaning (A = ā, O = au). Lookup then makes one more try. If a capitalised word finds nothing by its key meaning, it is looked up again in lower case: *Om saalpure* finds the name. This retry is used for words and full names, but only where the key reading finds nothing. When a roman text is pasted into the box with phonetic typing on, it is converted to Brahmi when it is pasted. That conversion follows the rules above but has no retry, so a pasted *Om saalpure* stays 𑀒𑀫 (auma) there.
  - How many roman readings find their own row when typed back, and which do not, is in the generated section. The failures use Marathi spellings that the keys do not follow: *ru* for ṛ (*krupā*), *dny* for jñ (*dnyān*), and a few irregular readings.
- **Word splitting:** words are separated by spaces, line breaks and punctuation, including the danda, the other Brahmi punctuation marks, quotes, brackets, hyphens and dashes, and the invisible ZWSP and BOM. Input with no words gets the empty-input prompt.
- **Full names** are matched before words, only across words separated by plain spaces, never across a danda, comma or line break. The vowel-length variant key also applies to names (*saai saalpure* 𑀲𑀸𑀇 = 𑀲𑀸𑀈), and the result notes the variant. One-word names are matched too.
- **Ambiguous results** start with the reading of what was typed, roman on the English card and Devanagari on the Marathi card, and then give each alternative with its own spelling.

## Sources

1. **English Wiktionary, Marathi entries.** These come from the kaikki.org machine-readable extract, downloaded 2026-12-01 to `D:\dl_p7\kaikki\marathi.jsonl`; 5,970 entries (CC BY-SA). Only lemma senses are used: no form-of or alt-of senses, and no obsolete, rare or slang senses.
2. **English Wiktionary translation tables.** All English entries in the same extract that list a Marathi translation: 8,266 English entries, kept in `data_p7/wiktionary_en_mr_translations.jsonl`.
3. **Ashokan Prakrit lexicon:** `brahmi_transcript/data/prakrit_stems.tsv`. Only rows with a citation are used, from `prakrit_stems_citations.csv`: Woolner 1924, *Asoka Text and Glossary* II (glossary line), and/or Hultzsch 1925, *CII* I (index pages).
   - The `historical` label therefore means: a lexicon stem whose word Woolner/Hultzsch list for the Ashokan inscriptions. The spelling is the lexicon's normalised (eastern) stem; it was not checked against each inscription, and the citations have not been re-checked by a person in Phase 7.
   - Its Marathi column is a draft gloss written for the lexicon, not a published translation.
   - Verb roots, fixed inflected forms and case forms ("by the king") were dropped.
   - Homographs keep every attested sense: aṭha = "eight | purpose".

## Selection (`phase7/vocab_select.py`)

### Eligibility

- a single word with no spaces;
- valid in Dhamma Lipi and readable by Photo mode;
- at most 6 aksharas (7 for verbs);
- not a technical-only sense, and not a compound by its etymology;
- familiar enough. Familiarity is the wordfreq Zipf frequency of the English head word, and for descriptive glosses that of their rarest content word. The minimum is set per category: 2.0 for food and farming up to 3.6 for "other".

### Tiers

Each category is filled tier by tier, the most familiar first:

1. **Tier 1:** historical (attested), or *cross-checked*. A cross-checked word is one that sources 1 and 2 pair with the same English head word: two separate Wiktionary pages.
2. **Tier 2:** a Marathi Wiktionary entry only.
3. **Tier 3:** a translation table only. Accepted only for a common English word, and only if the Devanagari word is also common in written Hindi (wordfreq, Zipf ≥ 2.5). This guards against rare coinages, for example जनिका for "bus".

### Folding

- **Automatic** (`vocab_select.py`): spellings with one loose key that share an English head word, and same-meaning gender or number forms (काळे, काळी → काळा; कोयती → कोयता), fold into one headword. The folded spelling is kept in `alt_forms` and finds the row.
- **Manual** (`data_p7/manual_folds.json`, each pair with its reason): two spellings of one Marathi word that the rules cannot see, because they differ in vowel length and their Wiktionary entries give different English heads: गति → गती, बधिर → बधीर. The second spelling is the headword; every sense of the first is appended to it (no sense is dropped) and the first becomes an alt form. A pair is applied only when both are eligible Marathi-only rows.
- **Not folded: words of different source languages.** लिपि (Ashokan Prakrit stem *lipi* "writing", historical) and लिपी (modern Marathi "script, writing") stay two rows, each labelled with its own source language. The same holds for साधु (Prakrit *sādhu* "good") and साधू (Marathi "monk"), which also differ in meaning. Other Prakrit/Marathi cognates (for example अज / आज) are likewise kept as two labelled rows.
- A fold frees a place, which the quota refill gives to the next eligible word. A refilled or changed row is marked `AI review pending` until a review round covers it.

### Distribution against the suggestion

The sources do not contain enough eligible concrete words for some suggested quotas (household, food, nature, places). Each of those categories takes every eligible word, and the shortfall is moved to the categories with eligible surplus. No shortfall is filled with invented entries. The table is in the generated section.

### Status

- No modern rendering is labelled as an inscription word.
- A spelling that is both a Marathi word and a Prakrit stem is one row with both senses (the Prakrit sense marked "(Ashokan Prakrit)").

## Review status (honest)

- **No meaning has been reviewed by a person** (native speaker or otherwise).
- **Faithful copying is checked:** `phase7/check_meanings.py` traces every English and Marathi field back to its source record. This shows the list copies its sources; it does not show the sources are right.
- **The Marathi meaning of a modern row is the Marathi word itself.** The Marathi card shows the word, not a Marathi definition. Only historical rows carry a Marathi gloss, and that gloss is a draft.
- **AI meaning review:** all rows were read by an AI reviewer in 5 rounds (round 1 = all rows; later rounds = rows that were new or changed). Every flag went to 2 independent AI verifiers (`results/phase7/meaning_review_*raw.json`), and only flags that **both** confirmed were acted on: the row was excluded, its roman reading recomputed, its category changed, or a note was put in `ai_review` (`data_p7/review_corrections_round*.json`). Flags not confirmed by both were not acted on. This is a machine check, not a substitute for a reviewer.
- Per-round counts, the `review_status` and `ai_review` counts, and the rows still pending are in the generated section.

## Full names (`data/dhamma_lipi_names.csv`)

| name_id | Dhamma Lipi | Marathi spelling | Roman |
|---|---|---|---|
| N0001 | 𑀲𑀸𑀈 𑀲𑀸𑀮𑀧𑀼𑀭𑁂 | साई सालपुरे | Sāī Sālpure |
| N0002 | 𑀑𑀫 𑀲𑀸𑀮𑀧𑀼𑀭𑁂 | ओम सालपुरे | Om Sālpure |

- Spelling and word spacing are preserved, and no dictionary meaning is assigned.
- Names are matched as whole word sequences before single-word lookup.

## Numbers (generated)

<!-- BEGIN AUTO-GENERATED by phase7/vocab_doc_stats.py: do not edit by hand -->

Computed from `data/dhamma_lipi_words.csv` (3,000 rows) and the files named in each part.

### Distribution against the suggestion

"Eligible" = candidates left after eligibility, AI-review exclusions and folding (`vocab_selection_report.json`, `available_by_tier`). Where eligible < suggested, the whole category is taken and the shortfall is filled from the eligible surplus of other categories (best tier, then most familiar).

| Category | Suggested | Final | Eligible in the sources | Shortfall moved elsewhere |
|---|---|---|---|---|
| household objects, clothing and everyday items | 450 | 214 | 214 | 236 |
| food, drink and farming | 350 | 156 | 156 | 194 |
| body, family and people | 300 | 300 | 399 | 0 |
| animals, plants, nature and weather | 350 | 239 | 239 | 111 |
| common actions and verbs | 400 | 400 | 439 | 0 |
| qualities, colours and feelings | 350 | 554 | 716 | 0 |
| places, travel and trade | 300 | 249 | 249 | 51 |
| numbers, time, directions and function words | 250 | 298 | 340 | 0 |
| other everyday words and names | 250 | 590 | 717 | 0 |
| **total** | 3,000 | 3,000 | 3,469 | 592 |

Final rows by tier: tier 1: 1,112, tier 2: 1,752, tier 3: 136. Candidates excluded by the AI meaning review: 225. Shortfall after refill: 0.

### Status

| status | Rows |
|---|---|
| modern rendering (Marathi word written in Dhamma Lipi) | 2,780 |
| historical (attested in Ashokan inscriptions) | 190 |
| modern rendering; same spelling attested in Ashokan Prakrit | 30 |

- Marathi meaning is the Marathi word itself (marathi = devanagari): 2,817 rows (every modern row). Lexicon Marathi gloss (historical rows, a draft): 183 rows.

### review_status

| review_status | Rows |
|---|---|
| English: single source (Wiktionary Marathi entry); needs review | 1,752 |
| English: cross-checked in two Wiktionary sources (automatic); not reviewed by a person | 650 |
| English: partly cross-checked (automatic): some senses cross-checked, the rest single source; needs review | 272 |
| English: from Hultzsch 1925 / Woolner 1924 glosses (published source); Marathi: draft, needs review | 190 |
| English: single source (Wiktionary translation table, no Marathi entry page); needs review | 136 |

- Rows reviewed by a person: **0**.

### AI meaning review

Each round sent rows to an AI reviewer; every flag went to 2 independent AI verifiers, and only flags both confirmed were acted on. This is not a human or native-speaker review.

| Round | Rows sent (`reviewed_pairs.json`) | Rows read | Flags | Confirmed by both | by one | by none | Raw file | Rows now labelled with this round |
|---|---|---|---|---|---|---|---|---|
| round1 | 3,000 | 3,000 | 477 | 388 | 59 | 30 | `results/phase7/meaning_review_raw.json` | 2,700 |
| round2 | 297 | 297 | 71 | 51 | 9 | 11 | `results/phase7/meaning_review_round2_raw.json` | 252 |
| round3 | 44 | 44 | 12 | 7 | 5 | 0 | `results/phase7/meaning_review_round3_raw.json` | 40 |
| round4 | 4 | 4 | 3 | 2 | 0 | 1 | `results/phase7/meaning_review_round4_raw.json` | 3 |
| round5 | 1 | 1 | 0 | 0 | 0 | 0 | `results/phase7/meaning_review_round5_raw.json` | 1 |
| round6 | 4 | 4 | 2 | 2 | 0 | 0 | `results/phase7/meaning_review_round6_raw.json` | 4 |

Corrections applied by `vocab_select.py` (keyed by Devanagari):

| File | Excluded | Roman recomputed | Category changed | Note on the row |
|---|---|---|---|---|
| `review_corrections_round1.json` | 160 | 28 | 60 | 61 |
| `review_corrections_round1b.json` | 39 | 0 | 0 | 0 |
| `review_corrections_round2.json` | 21 | 8 | 14 | 7 |
| `review_corrections_round3.json` | 4 | 2 | 1 | 0 |
| `review_corrections_round4.json` | 1 | 0 | 0 | 1 |
| `review_corrections_round6.json` | 0 | 1 | 1 | 0 |

- ai_review column: round1: 2,700, round2: 252, round3: 40, round4: 3, round5: 1, round6: 4.
- Rows whose ai_review carries a confirmed note (mostly "a common sense may be missing"): 68.

### Folds and alternate forms

| Fold kind | In the list | Headword not chosen |
|---|---|---|
| spelling | 0 | 1 |
| gender/number form | 13 | 3 |
| manual spelling variant | 2 | 0 |

- Rows with alt_forms: 12; alt forms in total: 15.
- Folded forms in the list: पांढरे → पांढरा, काळे → काळा, हिरवे → हिरवा, निळे → निळा, पापी → पापा, बहिरे → बहिरा, दुबळी → दुबळा, दुबळे → दुबळा, ओली → ओला, ओले → ओला, कोयती → कोयता, छोटा → छोटे, छोटी → छोटे, गति → गती, बधिर → बधीर.
- Manual folds (`data_p7/manual_folds.json`): गति → गती (applied); बधिर → बधीर (applied).
- Kept separate on purpose: साधु / साधू: The listed साधु is not a Marathi row but the Ashokan Prakrit stem sādhu 'good' (Woolner/Hultzsch); साधू is the modern Marathi noun 'monk, ascetic'. Different source languages and different meanings, so two rows (as for लिपि / लिपी). There is no Marathi साधु candidate to fold; लिपि / लिपी: लिपि is the Ashokan Prakrit stem lipi 'writing' (historical, Woolner/Hultzsch); लिपी is the modern Marathi word 'script, writing'. Different source languages, so two rows.

### Lookup keys shared by different rows (`results/phase7/vocab_validation.json`)

- Loose key (differ only by a virama) — 3 pairs, same meaning: 0: DL0116 पराणी *parāṇī* / DL0827 प्राणी *prāṇī*; DL0628 व्रण *vraṇ* / DL1791 वर्ण *varṇa*; DL2288 परवा *parvā* / DL2711 पर्वा *parvā*.
- Vowel-length variant key — 6 pairs (includes the loose-key pairs): DL0116 पराणी *parāṇī* / DL0827 प्राणी *prāṇī*; DL0600 साधू *sādhū* / DL1732 साधु *sādhu*; DL0628 व्रण *vraṇ* / DL1791 वर्ण *varṇa*; DL0861 सूकल *sūkala* / DL1714 सुकल *sukala*; DL2288 परवा *parvā* / DL2711 पर्वा *parvā*; DL2628 लिपि *lipi* / DL2629 लिपी *lipī*.
- Each is found by its exact spelling; an input matching only the shared key returns both as "ambiguous".

### Roman readings

| roman_source | Rows |
|---|---|
| Wiktionary | 2,776 |
| IAST (published reading) | 190 |
| computed (Wiktionary reading did not match the spelling) | 33 |
| computed | 1 |

Typing each row's roman reading back as Latin input (`text_response`): own row 2,958, own row only as one of an ambiguous result 0, **not found back 42**. These use Marathi spellings the phonetic keys do not follow (*ru* for ṛ, *dny* for jñ, irregular readings):

DL0162 *smrutī*, DL0280 *krutī*, DL0439 *gruhastha*, DL0554 *pruṣṭha*, DL0616 *vaidnyānik*, DL0629 *vruṣaṇ*, DL0826 *pruthvī*, DL0884 *vruṣabh*, DL1314 *adhikrut*, DL1423 *dnyāt*, DL1454 *gruhīt*, DL1533 *krupā*, DL1534 *krutadnya*, DL1645 *prakrutī*, DL1649 *prākrut*, DL1728 *svīkrut*, DL1779 *utkruṣṭa*, DL1808 *vruttī*, DL1904 *druśya*, DL1918 *gruh*, DL1992 *mahāngar*, DL2288 *parvā*, DL2313 *rutū*, DL2509 *dnyān*, DL2511 *druṣṭa*, DL2563 *ishāk*, DL2570 *jidnyāsā*, DL2604 *krutya*, DL2605 *kruṣṇa*, DL2642 *malpruṣṭha*, DL2661 *mrutyū*, DL2674 *nairutya*, DL2681 *netrutva*, DL2712 *parvāngī*, DL2780 *ruṣī*, DL2809 *samruddhī*, DL2837 *srujan*, DL2868 *truptī*, DL2901 *vidnyān*, DL2918 *vruttapatra*, DL2930 *vānmay*, DL2957 *ākrutī*.

### Validation

- `validate_vocab.py`: **passed**; errors: none.
- 3,000 rows; production `text_response()` on 3,015 spellings (headwords + alt forms): 0 failures; Devanagari paste route: 0 failures; photo label space: 0 unsupported.
- Full names returned as names: 4 of 4 inputs.
- Rows with several senses: 1,170. Unlisted source words that reach a listed row only as a labelled spelling variant with another meaning: 22.
- `check_meanings.py` (faithful copying from the sources): 3,000 rows, **0 mismatches**.

<!-- END AUTO-GENERATED -->
