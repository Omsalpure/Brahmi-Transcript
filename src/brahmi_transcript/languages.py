"""Script variety vs underlying language (Phase 6).

The script is always Brahmi (Unicode block U+11000-1107F); the LANGUAGE written in it decides how the text is read
for meaning. Supported language codes:
  'prakrit'        Ashokan Prakrit and closely related Pali/Prakrit (stem lexicon + inflection analysis, prakrit.py)
  'later_prakrit'  Prakrit of later Brahmi inscriptions (same analyser; vocabulary coverage is low, see README)
  'old_tamil'      Old Tamil written in Tamil-Brahmi (glossary-based, experimental; datasets/inscription_ocr/tamil_brahmi)
  'sanskrit'       Sanskrit (reading only; no Sanskrit translation model is shipped)
detect_language() is used for 'auto': Old Tamil letters (ḻ ṟ ṉ ĕ ŏ, Old Tamil virama) or a majority of Old Tamil
glossary words -> 'old_tamil'; Sanskrit markers (visarga, -asya, -āya, śr/ṣṭ/tr clusters, Sanskrit-only stems) above
a threshold -> 'sanskrit'; otherwise 'prakrit'. The decision and its evidence are returned so the app can show it
and the user can override it.
"""
import csv, re
from functools import lru_cache
from pathlib import Path

from . import paths

OLD_TAMIL_LETTERS = set('ḻṟṉĕŏ')
LANG_LABEL = {'prakrit': 'Ashokan / Pali Prakrit', 'later_prakrit': 'Later Prakrit', 'old_tamil': 'Old Tamil (Tamil-Brahmi)',
              'sanskrit': 'Sanskrit'}
TAMIL_GLOSSARY = paths.PKG / 'data' / 'old_tamil_glossary.tsv'


@lru_cache(maxsize=1)
def tamil_glossary():
    g = {}
    if TAMIL_GLOSSARY.exists():
        rows = [l.rstrip('\n').split('\t') for l in open(TAMIL_GLOSSARY, encoding='utf-8') if l.strip() and not l.startswith('#')]
        head = rows[0]
        for r in rows[1:]:
            d = dict(zip(head, (r + [''] * len(head))[:len(head)]))
            for k in {d.get('word', ''), d.get('normalized_iast', '')}:
                k = _tnorm(k)
                if k:
                    g.setdefault(k, d)
    return g


def _tnorm(w):
    w = (w or '').lower().strip()
    w = re.sub(r"[^a-zāīūṛṅñṭḍṇśṣḷḻṟṉĕŏēōṃ]", '', w)
    w = w.replace('ē', 'e').replace('ō', 'o').replace('ĕ', 'e').replace('ŏ', 'o')
    return w.translate(str.maketrans('ḷḻṟṉṇṅñāīū', 'lllnnnnaiu'))          # tolerant: sources spell Tamil-Brahmi variously


def words_of(roman):
    return [w for w in re.split(r'[\s\-–—|.,;:]+', roman.replace('?', '')) if w]


def detect_language(roman):
    ws = words_of(roman)
    if not ws:
        return 'prakrit', 'no words'
    letters = set(roman)
    if letters & OLD_TAMIL_LETTERS:
        return 'old_tamil', 'Old Tamil letters (ḻ/ṟ/ṉ/ĕ/ŏ) present'
    g = tamil_glossary()
    hits = sum(_tnorm(w) in g for w in ws)
    if g and len(ws) >= 2 and hits / len(ws) >= 0.5:
        return 'old_tamil', f'{hits} of {len(ws)} words are Old Tamil glossary words'
    cons_final = sum(bool(re.search(r'[kgcjṭḍṇtdnpbmyrlvsḷḻṟṉ]$', w)) for w in ws)   # Prakrit words end in a vowel or ṃ
    if cons_final >= 2 and hits >= 1:
        return 'old_tamil', f'{cons_final} words end in a consonant and {hits} is an Old Tamil glossary word'
    sk = sum(bool(re.search(r'(asya|āya|ḥ$|śr|ṣṭ|tr|dhv|ṣy|kṣ)', w)) for w in ws)
    if len(ws) >= 2 and sk / len(ws) >= 0.4:
        return 'sanskrit', f'{sk} of {len(ws)} words show Sanskrit spelling (-asya, -āya, visarga, tr/śr/kṣ clusters)'
    return 'prakrit', 'default (no Old Tamil or Sanskrit markers)'


def old_tamil_translate(roman):
    """Glossary-based Old Tamil reading aid: each word found in the cited glossary is glossed; the rest are kept as
    names. Returns (english, marathi or None, notes)."""
    g = tamil_glossary()
    out_en, found, unknown = [], 0, []
    for line in roman.split('\n'):
        parts = []
        for w in words_of(line):
            d = g.get(_tnorm(w))
            if d:
                parts.append(d.get('english_gloss') or d.get('english', '')); found += 1
            else:
                parts.append(w[:1].upper() + w[1:]); unknown.append(w)
        if parts:
            out_en.append(' '.join(parts))
    notes = [f'Old Tamil (Tamil-Brahmi), experimental: {found} word(s) glossed from the cited glossary; '
             f'{len(unknown)} word(s) kept as names or unexplained.',
             'Marathi is not produced for Old Tamil: no reviewed Old Tamil-Marathi glossary is available.']
    return ('\n'.join(out_en) if found else None), None, notes
