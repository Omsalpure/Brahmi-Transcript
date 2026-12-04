"""Phase 7 akshara label space (no torch import, so validation and lookup tools stay light).

An akshara = first consonant (or 'V' = independent vowel) x subjoined consonant (or 'none') x vowel sign x modifier.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT / 'src') not in sys.path:
    sys.path.insert(0, str(ROOT / 'src'))
from brahmi_transcript.script import CONS, CONS_BY_LEN       # noqa: E402

CONS_V = CONS + ['V']                                          # same order as src/recognition/glyph_detector/factor_model.CONS_V
SUB = [c for c in CONS_V if c != 'V'] + ['none']               # same order as src/recognition/inscription_ocr/clusters.SUB
VOWELS7 = ['a', 'ā', 'i', 'ī', 'u', 'ū', 'e', 'o', 'ai', 'au', 'ṛ']
MODS7 = ['', 'ṃ', 'ḥ']


def factorise7(iast):
    """'pra' -> ('p','r','a',''); 'kai' -> ('k','none','ai',''); 'duḥ' -> ('d','none','u','ḥ'); 'kṛ' -> ('k','none','ṛ','');
    'ā' -> ('V','none','ā',''). Three-consonant clusters, dead consonants, other signs -> None."""
    a = iast.replace('m̐', 'ṃ')
    mod = ''
    if a.endswith('ṃ') or a.endswith('ḥ'):
        mod, a = a[-1], a[:-1]
    c1 = next((x for x in CONS_BY_LEN if a.startswith(x)), '')
    rest = a[len(c1):]
    c2 = next((x for x in CONS_BY_LEN if rest.startswith(x)), '') if c1 else ''
    rest = rest[len(c2):]
    if c2 and next((x for x in CONS_BY_LEN if rest.startswith(x)), None):
        return None
    if rest not in VOWELS7 or (c1 and c1 not in CONS_V) or (c2 and c2 not in SUB):
        return None
    return (c1 or 'V', c2 or 'none', rest, mod)


def compose7(c1, c2, v, m):
    return ('' if c1 == 'V' else c1) + ('' if c2 == 'none' else c2) + v + m
