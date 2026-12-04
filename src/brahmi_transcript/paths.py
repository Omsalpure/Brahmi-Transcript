"""Project paths and import wiring for the Phase 1/2 modules that the app reuses."""
import os, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]          # repository root (code is in src/)
PKG = Path(__file__).resolve().parent
ARTIFACTS = ROOT / 'models' / 'glyph_baseline'          # selected model (Phase 2 comparison)
FOLDER_MAP = ROOT / 'data' / 'mapping' / 'folder_character_map.csv'
LEXICON = PKG / 'data' / 'ashokan_lexicon.csv'
ASSETS = PKG / 'assets'
for p in (ROOT / 'src' / 'recognition' / 'glyph_baseline', ROOT / 'src' / 'recognition' / 'photo_preprocessing'):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))


def user_dir():
    """Per-user data folder for settings and diagnostics (LOCALAPPDATA/BrahmiTranscript)."""
    base = Path(os.environ.get('LOCALAPPDATA') or Path.home() / 'AppData' / 'Local')
    d = base / 'BrahmiTranscript'
    d.mkdir(parents=True, exist_ok=True)
    return d
