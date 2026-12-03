# AI-Based Brahmi Script Recognition and Translation System Using Deep Learning and Computer Vision

## Problem Statement

The Brahmi script is one of the oldest writing systems of ancient India and serves as the foundation for many modern Indian scripts. However, due to the scarcity of experts and the complexity of the script, translating Brahmi inscriptions is a difficult and time-consuming process. This project proposes an AI- powered system that automatically detects Brahmi characters from images, recognizes the script using deep learning, translates it into modern languages such as Marathi, Hindi, or English, and provides the translated output through a user-friendly application.

## Team Members

- Salpure Om Viresh (PRN: UEC23M1053)
- Tambe Pavan Namdev (PRN: UEC23M1061)
- Shinde Manoj Balasaheb (PRN: UEC22M1056)
- Jamdhade Sumedh Vishwas (PRN: 0124UECM2006)

## Guide

Prof.Y.R.Khandekar

## Department

Electronics and Computer Engineering

## Academic Year

2026-27

## Technology Stack

| Part | Technology |
|---|---|
| Language and UI | Python 3.13 (64-bitt), PySide6 6.12 (Qt): one desktop window with **Translate** and **Word Lookup** |
| Recognition | PyTorch 2.14 / torchvision 0.29: a U-Net text detector, a two-model CNN glyph recogniser, and the FactorNet7 word recogniser |
| Image handling | OpenCV 5.1, Pillow 13, NumPy 2.5 |
| Language | A rule-based Ashokan Prakrit analyser with a cited lexicon; English and Marathi sentence composer; Brahmi ↔ IAST ↔ Devanagari conversion |
| Data | A reviewed 3,000-word Dhamma Lipi vocabulary with English and Marathi meanings, plus 6 supplementary words and 5 names |
| Platform | Windows 10/11, fully offline. Brahmi is shown with the Windows font Segoe UI Historic. |

## Steps to Run the Project

1. Install **Python 3.13 (64-bit)** from python.org, with the "py launcher" option ticked.
2. Double-click **`deployment\Setup Windows.bat`** once. It creates `.venv` and installs `deployment\requirements.txt`.
3. Double-click **`deployment\Run Brahmi Transcript.bat`** to start the app. It works from any folder, including a
   path with spaces.
4. Try it:
   - **Translate → Text:** type `sabe satta sukhita hontu` with Latin-key typing on. Expected: "May all beings be
     happy."
   - **Word Lookup → Photo**, then **Translate → Image:** use the same picture from `data\demo\word50\images\`.

Problems? Use `deployment\Run Brahmi Transcript (console).bat` to see error messages, and read
[`deployment/SETUP_AND_TROUBLESHOOTING.md`](deployment/SETUP_AND_TROUBLESHOOTING.md).

## Project Structure

```
├── src/            application code (start: src/BrahmiApp.pyw)
│   ├── desktop/          the window and its panels
│   ├── brahmi_transcript/  Translate: text and photo → reading → English + Marathi
│   ├── dhamma_lipi/        Word Lookup: 3,000-word vocabulary, word-photo reader
│   └── recognition/        neural-network code and training scripts
├── models/         4 trained weight files (17 MB) + 2 selection files
├── data/           vocabulary CSVs, 50-image demo pack, sample inscription photos
├── deployment/     Run Brahmi Transcript.bat, Setup Windows.bat, requirements.txt
├── tests/          text checks, real-window UI tests and their expected values
├── reports/        final report (PDF/DOCX/LaTeX), development reports, test results
├── docs/           architecture, workflows, models, results and limitations
├── screenshots/    application screenshots
├── references/     bibliography, licences, attribution
└── presentation/   (not yet added)
```

## Where to Find

| Looking for | Go to |
|---|---|
| The application code | [`src/`](src/README.md) |
| Trained models and their checksums | [`models/README.md`](models/README.md) |
| Vocabulary and demo images | [`data/README.md`](data/README.md) |
| Launcher, setup, troubleshooting | [`deployment/`](deployment/SETUP_AND_TROUBLESHOOTING.md) |
| How it works | [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md), [`docs/WORKFLOWS.md`](docs/WORKFLOWS.md), [`docs/MODELS.md`](docs/MODELS.md) |
| Tests and how to run them | [`tests/README.md`](tests/README.md) |
| Test results | [`reports/evaluation/`](reports/README.md); per-image demo results in `data/demo/word50/REPORT.md` and `REPORT_TRANSLATE.md` |
| Project report | `reports/final_report/Brahmi_Transcript_Report.pdf` |
| Licences and sources | [`references/README.md`](references/README.md) |

## Results and Limitations

| What was measured | Result |
|---|---|
| 50-image demo pack, both photo workflows | Correct word, English and Marathi for **50/50** images. Re-checked in this repository on 3 Dec 2026 |
| Printed-word benchmark (full vocabulary) | **93.7 %** (2,810 of 3,000) |
| Real stone inscriptions | A reading with uncertain signs marked; at most a partial translation |
| Independent web word photos | **0 of 26** read correctly |

- **Memory:** with the CPU build of torch, a large inscription photo needs about 3.5 GB of free memory.
- **Expert review:** glosses and Marathi values still need review by a specialist.
- **Details:** [`docs/RESULTS_AND_LIMITATIONS.md`](docs/RESULTS_AND_LIMITATIONS.md) and
  [`reports/evaluation/college_repo_check_2026-12-03.md`](reports/evaluation/college_repo_check_2026-12-03.md).
