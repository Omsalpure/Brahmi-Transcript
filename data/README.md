# data/

| Path | Contents | Used by |
|---|---|---|
| `dhamma_lipi_words.csv` | The reviewed 3,000-word Dhamma Lipi vocabulary: Brahmi spelling, Roman, Devanagari, English, Marathi, historical/modern marker, per-row source reference. 2,780 rows are modern Marathi, 190 historical Ashokan, 30 both. | Word Lookup; the Translate word-photo route |
| `dhamma_lipi_words_supplement.csv` | 6 verified additions, same columns | same |
| `dhamma_lipi_names.csv` | 5 names: 2 full personal names and 3 historical names | both workflows |
| `DHAMMA_LIPI_VOCABULARY.md` | How the list was built and reviewed, spelling conventions, statistics | documentation |
| `mapping/` | Glyph-folder → character map (`folder_character_map.csv`) and the manual Lumbini line-1 reference | the oldest engine and research scripts |
| `demo/word50/` | The fixed 50-image demo pack. `images/` holds the photos. `expected.json` and `words.csv` hold the expected readings and meanings. `manifest.csv` records each image's source and licence. `REPORT.md` and `REPORT_TRANSLATE.md` hold the verified per-image results. | Examples page, UI tests |
| `photos/` | Three Wikimedia Commons inscription photos with their licence records (`SOURCE.md`, `meta.json`) | Examples page, smoke test |

**Not here.** The translator's lexicon (Prakrit stems, Ashokan word forms, verb forms, Old Tamil glossary) is package
data of the Translate engine, so it lives in `src/brahmi_transcript/data/`. The handwriting training dataset is not
part of this repository (see `references/README.md`).
