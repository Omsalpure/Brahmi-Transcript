# Reference line for Phase 1 character mapping: Lumbini (Rummindei) pillar, line 1

Status (2026-11-28, updated in Phase 2): **photo downloaded (`photos/lumbini_commons/`); line 1 region and 23
manual glyph boxes marked (`lumbini_line1_manual_boxes.csv`, alignment "probable"/"uncertain", NOT checked by a
qualified reader); all character identities PROPOSED, pending review by a qualified Brahmi reader.**

## Inscription
| Field | Value |
|---|---|
| Inscription | Rummindei / Lumbini Minor Pillar Edict of Ashoka (c. 3rd century BCE) |
| Site | Lumbini (Rummindei), Rupandehi district, Nepal — Ashoka pillar, inscription on the shaft |
| Line used | **Line 1 of 5** (top line of the inscription) |

## Photo
| Field | Value |
|---|---|
| File | `Lumbini inscription (complete).jpg`, Wikimedia Commons |
| URL | https://commons.wikimedia.org/wiki/File:Lumbini_inscription_(complete).jpg |
| Authors (per file page) | "Photo Dharma from Penang, Malaysia" and "Charlie Phillips from London, UK" (Flickr); composite extracted by Commons user Pataliputra from two Commons files |
| Licence | CC BY 2.0 (attribution required if reproduced) |
| Upload date | 13 March 2022 (capture date not stated) |
| Resolution | 3,217 × 3,094 px |
| Local copy | `photos/lumbini_commons/Lumbini_inscription_(complete).jpg` (downloaded in Phase 2; SHA-1 matches Commons). Licence and attribution: `photos/lumbini_commons/SOURCE.md`. |

### Evidence that the photo shows the published lines
Neither Wikipedia nor Commons states which lines the photo shows, so I checked this by viewing the photo:
1. The Commons caption identifies it as Ashoka's Lumbini pillar inscription. The file is also shown on the Wikipedia article as "The Ashoka inscription on the pillar today".
2. The photo shows exactly **5 inscribed lines**, and the 5th is short. This matches the 5-line published text, whose line 5 (*aṭha-bhāgiye ca*) is the shortest.
3. Near its right end, photo line 4 shows a square glyph (Brahmi *ba*) preceded by an L-shaped glyph (*u*). This matches *ubalike* in published line 4.
4. Photo line 1 has about 23 glyphs. The published line 1 has 23 akṣaras (counted in `lumbini_line1_mapping.csv`). Its first glyphs read as *de-vā-naṃ-pi-ye-na*: a da-shape with e-sign, a va-shape with ā-sign, then an inverted-T *na*.

**Phase 2:** line region (manual) x 130-3120, y 200-620 in the full-resolution photo. 23 glyph boxes were marked
by eye in `lumbini_line1_manual_boxes.csv`: 20 clear, 3 faint/worn (positions 4 pi, 7 pi, 8 ya; alignment
"uncertain"). The visible glyph count (23) matches the 23 published akṣaras. **Still missing:** review of these
boxes by a qualified reader.

## Published reading of line 1
- Brahmi (Unicode, as given on Wikipedia): 𑀤𑁂𑀯𑀸𑀦𑀁𑀧𑀺𑀬𑁂𑀦 𑀧𑀺𑀬𑀤𑀲𑀺𑀦 𑀮𑀸𑀚𑀺𑀦 𑀯𑀻𑀲𑀢𑀺𑀯𑀲𑀸𑀪𑀺𑀲𑀺𑀢𑁂𑀦
- Transliteration: *Devānaṃpiyena Piyadasina lājina vīsati-vasābhisitena*
- Syllables (23): de · vā · naṃ · pi · ye · na · pi · ya · da · si · na · lā · ji · na · vī · sa · ti · va · sā · bhi · si · te · na

## Citation
- Transliteration: Wikipedia, "Lumbini pillar inscription", table captioned "Adapted from transliteration by E. Hultzsch". https://en.wikipedia.org/wiki/Lumbini_pillar_inscription (accessed 2026-11-28).
- Primary source: E. Hultzsch, *Inscriptions of Asoka* (Corpus Inscriptionum Indicarum, Vol. I, new ed.), Oxford: Clarendon Press, 1925, pp. 164–165.
  - **Not yet checked against the printed edition.** The page numbers come from the Wikipedia reference list.
- Also cited by Wikipedia: K. Tsukamoto (2006), "Reconsidering the Rummindei Pillar Edict of Asoka", *Journal of Indian and Buddhist Studies* 54(3), 1113–1120.

## English meaning (published)
- Wikipedia gives one translation for the whole inscription and attributes it to Paranavitana. It gives no volume or page number and notes that several alternative translations exist.
- The opening clause, which corresponds to line 1, reads: "When King Devanampriya Priyadarsin had been anointed twenty years".
- Line 1 by itself is an instrumental phrase, roughly "by King Devānaṃpiya Piyadasi, anointed twenty years". The main verb ("came himself and worshipped") is in line 2.
- To verify: Hultzsch 1925, pp. 164–165, and the Paranavitana source named on Wikipedia.

## Marathi (DRAFT — PENDING REVIEW, not from a cited source)
> देवानांप्रिय प्रियदर्शी राजाने, राज्याभिषेकाला वीस वर्षे झाल्यानंतर, …

Status: **machine-drafted by Claude from the English above. Not verified by a qualified reviewer or a published Marathi translation. Do not present as authoritative.**

## Characters needed for line 1 → dataset folders
See `lumbini_line1_mapping.csv`: one row per akṣara, with the proposed folder, a representative crop, confidence, evidence and review status. Summary:

| Item | Result |
|---|---|
| Akṣaras in the line | 23 positions, 18 distinct akṣaras |
| Distinct akṣaras with a proposed folder | 17 |
| Folders involved | 43, 81, 84, 91, 97, 106, 114, 117, 131, 135, 138, 147, 148, 150, 153, 154, 155 |
| Akṣaras with no dataset folder | **bhi** (𑀪𑀺). Only *bha* (folder 122) and *bhaṃ* (123) exist. Line 1 therefore cannot be fully recognised by the current class set. |
| Lowest-confidence proposals | 135 (ye), 154 (sā), 84 (te): the side of the vowel bar needs a reviewer's eye |

**Evidence basis.** Each proposal rests on two things:
- Visual comparison of the folder's crops with Unicode Brahmi reference glyphs rendered in Windows' Segoe UI Historic font (`review_sheets/`).
- The apparent order of the dataset's blocks: each consonant followed by its vowel forms a, ā, i, ī, u, ū, e, o, aṃ.

This is **not** an attested Ashokan palaeography table. A folder number by itself establishes nothing.

## Review sheets (visual aids, not training data)
- `review_sheets/all_train_classes_one_crop_each.png`: one training crop per folder.
- `review_sheets/unicode_reference_consonants_vowels.png`: Unicode Brahmi consonants and independent vowels (font rendering).
- `review_sheets/blocks_*.png`: per consonant, the font rendering with each vowel sign (top row) above two crops from each candidate folder.
