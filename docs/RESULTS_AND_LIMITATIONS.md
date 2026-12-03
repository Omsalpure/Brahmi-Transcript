# Results and limitations

The data the results are based on is described in [`data/README.md`](../data/README.md): the vocabulary, the
50-image demo pack and the photos. The tests and how to run them are in [`tests/README.md`](../tests/README.md).

**Benchmarks not included.** The full 3,000-image benchmarks need generated test-image sets of about 0.5 GB, which
are not in this repository. Their saved results are summarised below and in
`reports/development/README_PHASE7.md`.

## How to read the results

- **The demo verdict and the runner verdict are reported separately.**
  - A demo image passes when the reading, the English card and the Marathi card all equal the expected values.
  - The UI runner adds its own checks: the run finished, the upload worked, and no UI pause lasted longer than
    250 ms.
  - So "content 50/50, runner 48/50" means every answer was right, but two runs had a UI pause over 250 ms.
- **The demo set is curated.** It shows that the pipeline works end to end on suitable photos. It is **not** an
  accuracy estimate for arbitrary photos.
- **Saved benchmarks** (development folder, `reports/development/README_PHASE7.md` and `HANDOVER_DESKTOP.md`):

  | Benchmark | Result |
  |---|---|
  | Printed words | 2,810 of 3,000 (93.7 %) |
  | Negatives | 3 false matches in 356 |
  | Look-alike near misses | 36 matched in 464 |
  | Names | 20 of 24 |
  | Stone inscriptions (19 photos, two test sets) | mean tolerant syllable error 0.78 and 1.12; readings, not translations |
  | Independent web word images | 0 of 26 correct, 25 rejected with a message, 1 wrong word |
- **Evaluation summaries** of the runs made on 2 December 2026 are in `reports/evaluation/`. The results of the
  verification run in this repository are recorded in `reports/evaluation/college_repo_check_2026-12-03.md`.

## Known limitations

- **Real inscriptions are not translated as wholes.** They get a reading with uncertain signs marked, and at most a
  partial gloss.
- **Photos outside the curated demo often fail.** A misread can also spell another list word: the Girnar "Yona" crop
  is shown as "yān — vehicle".
- **Printed-word accuracy is 93.7 %, not 100 %.** The proposal's targets (≥ 95 %, ≥ 90 %, > 85 %, < 3 s) are **not
  demonstrated**.
- **Language coverage is uneven.** Old Tamil gives a reading and English only; Sanskrit gives a reading only.
- **No reverse translation.** English or Marathi → Brahmi is not supported.
- **Expert review is pending.** Glyph identities, glosses and Marathi values have not been checked by an
  epigraphist.
- **Occasional UI pauses.** Pauses over 250 ms were seen on some photo runs; the result content was still correct.
- **Large photos need about 3.5 GB of free memory on the CPU build of torch.** If the PC runs out, Translate → Image
  closes the app without a message: torch's native code crashes instead of raising an error. This was measured and
  reproduced in `reports/evaluation/college_repo_check_2026-12-03.md`.
- **Training is not reproducible from this repository alone.** It needs the training datasets and source material
  kept in the team's development folder.
