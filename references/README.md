# References, sources and attribution

## Bibliography

`references.bib` lists the works cited in the project report. Each entry was checked against publisher, DOI or
archive records on 2 December 2026. It covers:

- the Brahmi OCR literature;
- U-Net, PyTorch, batch normalisation, dropout and calibration;
- Tesseract;
- Hultzsch 1925 and Woolner 1924;
- Salomon 1998;
- the Unicode Brahmi chart;
- Wiktextract;
- Qt for Python, Noto Sans Brahmi and OpenCV.

## Sources of the project's data

| Material | Source | Licence / status |
|---|---|---|
| Vocabulary `data/dhamma_lipi_words.csv` | Built by the project from Wiktionary data (via the kaikki.org / Wiktextract extracts), Hultzsch 1925 (*Inscriptions of Asoka*) and Woolner 1924 (*Asoka Text and Glossary*). Each row has a `source_reference`. | Wiktionary content is **CC BY-SA 3.0**. The CSV must keep its per-row source references, and reuse must credit Wiktionary. |
| Translation lexicon `src/brahmi_transcript/data/` | Hultzsch 1925, Woolner 1924, the PTS Pali–English dictionary and Wikipedia pages on the inscriptions; citations in `prakrit_stems_citations.csv` | Project compilation with citations. Hultzsch 1925 and Woolner 1924 are old printed works. |
| Demo images `data/demo/word50/` | 8 Wikimedia Commons images (author and licence per row in `manifest.csv`: 3 CC BY-SA 4.0, 2 CC BY-SA 3.0, 1 CC BY 2.0, 2 public domain) and 42 renders made by the project | The CC BY and CC BY-SA images require attribution (and share-alike for CC BY-SA). The public-domain images have no conditions. |
| `data/photos/lumbini_commons/` | Wikimedia Commons, Photo Dharma and Charlie Phillips (`SOURCE.md`) | CC BY 2.0 |
| `data/photos/final_p6/gujarra_rock/` | Wikimedia Commons, Ashok.tapase (`meta.json`) | CC BY-SA 3.0 |
| `data/photos/test_sarnath/` | Wikimedia Commons (`*.meta.json`) | CC BY-SA 3.0 |
| App background images `src/desktop/assets/stone_*.png` | Adapted from "Kondana Caves Scultpure Brahmi Script" by Shishirdasika ([`src/desktop/assets/README.md`](../src/desktop/assets/README.md)) | CC BY-SA 4.0 |
| Brahmi font used for training renders | Noto Sans Brahmi (Google) | SIL Open Font License 1.1 (`licences/NotoSansBrahmi_OFL.txt`); the font file itself is not included |
| Brahmi display font | Segoe UI Historic (Microsoft, part of Windows) | Windows system font; **not redistributable**, not included |

## Licence questions that are still open

1. **Handwriting dataset (`Brahmi_cleaned`).** It was cleaned from a "Brahmi Dataset" upload provided to the team,
   and the licence of that original upload is **not recorded**. The dataset is **not** in this repository. The
   trained weights in `models/` were trained **partly on it**, so whether the weights may be shared outside the
   college depends on that licence.
2. **Project code licence.** No licence has been chosen for the project's own code. The repository is private, so this
   only matters if it is ever made public.
3. **Attribution on public release.** CC BY / CC BY-SA images and the Wiktionary-derived vocabulary need their
   attribution kept, as it is now, if the work is ever published. CC BY-SA content also needs share-alike.
4. **Copyrighted web reference.** The team's development folder holds copies of a copyrighted web reference (the
   Lexilogos keyboard pages). They were used only to design the Latin-key typing scheme, and are **not** included
   here.

## Personal information in this repository

- **Names.** The college README lists the team members with their PRNs, as written by the project admin. The project
  report and `data/dhamma_lipi_names.csv` contain team members' names.
- **Screenshots.** `tests/p8_regression/owner_*.png` are the team's own screenshots.
- **No contact details.** No e-mail addresses or phone numbers are included.
