# Setup, launch and troubleshooting (Windows)

## Requirements

- Windows 10 or 11, 64-bit.
- **Python 3.13, 64-bit**, from https://www.python.org/downloads/windows/. During installation keep
  "Install launcher for all users (py)" ticked.
- About 2–3 GB of free disk space for the environment.
- An internet connection for the one-time setup, unless you use offline wheels (see below).

## One-time setup

1. Double-click **`deployment\Setup Windows.bat`**.
2. The script does three things:
   - checks for 64-bit Python 3.13;
   - creates the environment `.venv` in the repository root;
   - installs `deployment\requirements.txt` (PySide6, torch, torchvision, numpy, opencv-python-headless, pillow,
     wordfreq).
3. Wait for "Setup complete".

**What gets installed.** From PyPI, `torch` on Windows is the CPU build. The app then runs on the CPU, which is slower
on the first photo but gives the same results. On a PC with an NVIDIA GPU you can install the CUDA build of the same
torch version from https://download.pytorch.org/whl/ instead.

### Offline setup

If you have a folder of the matching wheel files (`.whl`), run this from a console:

```powershell
& ".\deployment\Setup Windows.bat" "D:\path\to\wheels"
```

## Launch

Double-click **`deployment\Run Brahmi Transcript.bat`**.

- **Path handling.** The launcher works out the repository folder from its own location. The repository can be
  anywhere, including a folder whose path contains spaces, and you can start it from any directory.
- **Pre-launch checks.** Before starting, it checks for:
  - `.venv`;
  - `src\BrahmiApp.pyw`;
  - `models\word_ocr\selected\selected.json`;
  - `data\dhamma_lipi_words.csv`.

  If one is missing, it stops with a message.

To see error messages, use **`deployment\Run Brahmi Transcript (console).bat`**, or run from PowerShell in the
repository root:

```powershell
.\.venv\Scripts\python.exe -I .\src\BrahmiApp.pyw
```

## Troubleshooting

| Problem | What to do |
|---|---|
| "The Python environment was not found" | Run `deployment\Setup Windows.bat` first. |
| Setup says 64-bit Python 3.13 is required | Install Python 3.13 (64-bit) with the `py` launcher; `py -3.13 --version` must work in a console. |
| `pip` fails during setup | Check the internet connection or proxy, then run Setup again. It reuses an existing `.venv`. Or use offline setup. |
| "The recognition models are missing" | `models\` is incomplete. The four `.pt` files and two `selected.json` files listed in `models\README.md` must be present. |
| Brahmi letters show as boxes | Windows needs the Segoe UI Historic font, which ships with Windows 10/11. |
| The app closes without a message while reading a large inscription photo in Translate → Image | The PC ran out of memory. With the CPU build of torch, one large photo needs about 3.5 GB of free memory, and torch crashes instead of reporting the shortage. Close other large programs (browsers, IDEs), enlarge the Windows page file, use a smaller or cropped photo, or install the CUDA build of torch on a PC with an NVIDIA GPU. See `reports/evaluation/college_repo_check_2026-12-03.md`. |
| The first photo takes a long time | Normal: the models load on the first photo, and the CPU build of torch is slower than a GPU. |
| Window opens and closes at once | Use the console launcher to see the error message. |
| Moved the repository folder | Fine for the launcher. If `.venv` stops working after a move, delete `.venv` and run Setup again. |

## Where the app stores your data

| Data | Location |
|---|---|
| History, Favorites, Translate run folders and diagnostics | `%LOCALAPPDATA%\BrahmiTranscript\` |
| Word Lookup logs | `%LOCALAPPDATA%\DhammaLipi\` |
| Window settings | Windows registry, under `HKCU\Software\BrahmiTranscript` and `HKCU\Software\DhammaLipi` |

Nothing is written into the repository during normal use.

## Command line

The same translation pipeline is available without a window. It has two commands:

- `text "<text>"`
- `image <photo> [--out <folder>]`. This saves its diagnostics in `<folder>`. Without `--out`, it creates
  `results\app_cli\<photo>_<time>` under the current folder. When you run it from the repository root, pass `--out` to
  keep that output out of the repository.

```powershell
.\.venv\Scripts\python.exe -I -X utf8 .\src\tools\brahmi_cli.py text "sabe satta sukhita hontu"
```
