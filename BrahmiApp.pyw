"""Launcher for the unified Brahmi Transcript desktop app (Translate + Word Lookup).

    .\\.venv\\Scripts\\pythonw.exe -I BrahmiApp.pyw      (no console window)
    .\\.venv\\Scripts\\python.exe  -I BrahmiApp.pyw      (with a console, shows errors)
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from desktop.app import main

if __name__ == '__main__':
    sys.exit(main())
