"""Brahmi Transcript: Ashokan Brahmi photo/text -> reading -> English / Marathi.

Core modules (shared by the desktop app and the CLI):
  script     Unicode Brahmi <-> IAST, akshara segmentation, matching keys
  page_ocr   full-photo text-region/line detection, glyph grouping, CNN recognition, decoding
  translate  offline lexicon/rule translator (default) and an optional Claude API backend
  app        PySide6 desktop UI
"""
__version__ = '0.3.0'
