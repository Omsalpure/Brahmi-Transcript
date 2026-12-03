# Word Lookup 50-image demo set: how it was chosen

This is a **curated demo set**. Its score shows what the delivered build does on these 50 fixed images. It is not a
measure of general photo accuracy: the 3,000-word benchmark and the independent web and inscription photos are reported
separately in `HANDOVER_DESKTOP.md`.

## Fixed contents

| Source type | Images | Files |
|---|---|---|
| Web images (Wikimedia Commons, reuse licence recorded per file) | 8 | 01–08 |
| Locally rendered samples of verified list words | 42 | 09–50 |

`words.csv` holds the 50 expected rows (`brahmi,english,marathi`). `manifest.csv` maps every image to its vocabulary row,
its source page or render settings, its licence and its role. `expected.json` holds the exact card lines the app must show.
All three were written by `tools/make_word50.py build` before the final run, and the list was not changed afterwards.

## Selection criteria

1. One word per image, all letters and marks complete, a known reading and a meaning that can be checked.
2. Web images: found by a search of Wikimedia Commons and Wikipedia (106 unique candidates). Each one was checked on its
   own file page for the licence, the single-word content and the stated reading (41 passed this check). The Brahmi
   spelling of each chosen image was then compared glyph by glyph with the image.
3. Rejected web candidates are listed below with the reason. Two reasons came before any OCR run: the source gives no
   settled spelling (Kunala, Jalauka, Devānaṃpiyena), or the image is later Brahmi, Gupta or another script. The other
   rejected candidates were screened through the Word Lookup reader and failed (see "Screening").
4. Local renders: 60 familiar words were chosen from the 3,000-word list by their first English sense. They cover nature,
   objects, animals, family, colours, numbers, everyday actions and food, and include tree (झाड), money (पैसा) and
   car (कार). Each was rendered in a fresh image with Segoe UI Historic or Noto Sans Brahmi, both fonts used in
   training. All 60 passed screening, so the 42 used were fixed by the order in `tools/make_word50.py`. These are the
   first 38 modern words of the category rotation plus 4 attested Ashokan Prakrit words.
5. Modern Marathi words written in Brahmi are labelled `modern example`. Attested words are labelled `historical`.
   Names are labelled `name`.

## Screening

Every candidate was run once through the same code the Photo tab runs (`WordOCR.read` + `photo_response`) before the
list was fixed (`tmp/screen_local_v1.json`, `tmp/screen_web_v3.json`). Because only passing web images were kept, the
50/50 target measures the curated set. It does not measure the success rate on web images in general.

## Vocabulary additions for the web words

The web words were not in the 3,000-word list. They were added without changing any of the 3,000 entries:

| Id | Brahmi | Reading | English | Marathi | Source |
|---|---|---|---|---|---|
| DS0001 | 𑀥𑀁𑀫 | dhaṃma | Dhamma (moral law, righteousness) | धम्म | Woolner 1924 l. 371; Hultzsch 1925 |
| DS0002 | 𑀥𑀁𑀫𑀮𑀺𑀧𑀺 | dhaṃmalipi | Dhamma inscription, edict on Dhamma | धम्मलेख | Hultzsch 1925; Commons gloss |
| DS0003 | 𑀉𑀧𑀸𑀲𑀓 | upāsaka | lay follower of the Buddha, lay worshipper | उपासक | Woolner 1924 l. 3710; Hultzsch 1925 |
| DS0004 | 𑀳𑀢𑁆𑀣 | hattha | hand | हात | PTS Pali-English Dictionary; Commons gloss |
| DS0005 | 𑀩𑁄𑀥𑀺 | bodhi | enlightenment | बोधी | Rock Edict VIII (Hultzsch 1925) |
| DS0006 | 𑀩𑁆𑀭𑀸𑀳𑁆𑀫𑀻 | brāhmī | Brahmi (the name of the script) | ब्राह्मी लिपी | Commons description |
| N0003 | 𑀅𑀲𑁄𑀓 | Asoka | name | अशोक | Maski edict; en.wiktionary |
| N0004 | 𑀲𑀺𑀁𑀳𑀧𑀼𑀭 | Siṃhapura | place name ('lion city') | सिंहपुर | Commons description |
| N0005 | 𑀧𑀺𑀬𑀤𑀲𑀺 | Piyadasi | name of Ashoka | प्रियदर्शी | Lumbini inscription; Hultzsch 1925 |

DS0005 and DS0006 are in the supplement although their images failed screening. Their typed lookups still work.
Five independent reviewers checked all 50 rows for spelling, English sense and Marathi and found no errors
(workflow `word50-meaning-review`).

## Rejected web candidates

| Candidate | Reason |
|---|---|
| Kunala_in_Brahmi.jpg, Jalauka_in_Brahmi.jpg | the source gives only a Latin title; the second Kunala sign could be ṇa or na |
| Devanampiyena_in_the_Lumbini_Edict_of_Ashoka.jpg | pi or pī cannot be settled from the image |
| Yona_for_Greek_in_the_Girnar_2nd_Major_Rock_Edict_of_Ashoka.jpg | screened: read as 𑀬𑀸𑀦 and matched the wrong list word yān (vehicle); reported as a wrong-word failure |
| Dhamma_Libi_in_the_7th_Major_PIllar_Edict_of_Ashoka.jpg | screened: an extra ṃ was read (𑀥𑀁𑀫𑀁𑀮𑀺𑀩𑀺) |
| Ashoka_Sarnath_Lipii_word.jpg, Bodhi_inscription.jpg, Sambodhi_inscription.jpg, Shukla_Brahmi.svg | screened: not readable |
| Maski_inscription_Buddha.jpg, Jambudiipasi.jpg, Khingila images | the image carries Latin labels or a tracing overlay, and screening failed |
| Samskrta (×2), Prakrit (Mandsaur), Kushana, Visvasena, Mahakhatapa, Shastana, Agathukleyasa, Yuupah, Chera coin, Tamil-Brahmi, Old Tamil, NITI coin, One hundred | later Brahmi, Gupta, Tamil-Brahmi or coin scripts, outside the Ashokan letter forms the reader covers; screened unreadable or not downloaded |
| Khotanese_script_-_balysä.jpg | not Brahmi script |

## Regression cases inside the set

The manifest `role` column marks three images that were used while fixing a failure:

- 02 (dhaṃmalipi render) was used for the transparent-PNG loading fix.
- 01 (hattha) is also a transparent PNG.
- 06 (upāsaka) was used for the Translate clean-stem rule, which applies to Translate only.

Their results are reported in the same table, and the report counts them separately.
