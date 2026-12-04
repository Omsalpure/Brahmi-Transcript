"""Phase 6b: conjunct (stacked consonant) support for the factorised recogniser.

An akshara is now (first consonant | 'V') x (subjoined consonant | 'none') x vowel sign x anusvara. Phase 4/5 models
had no subjoined-consonant head, so prakāśa, salpure, sattā, hontu, mitra ... always lost a letter. Training data for
clusters is rendered (Noto Sans Brahmi, OFL) with style variation; real stone crops have no cluster labels.
"""
import sys
from pathlib import Path

import torch

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'src')); sys.path.insert(0, str(ROOT / 'src' / 'recognition' / 'glyph_detector'))
from factor_model import CONS_V, VOWELS, compose                 # noqa: E402
from brahmi_transcript.script import CONS_BY_LEN                 # noqa: E402

SUB = [c for c in CONS_V if c != 'V'] + ['none']                   # subjoined consonant classes
NONE = SUB.index('none')
COMMON_CLUSTERS = ['pr', 'tr', 'kr', 'gr', 'dr', 'br', 'bhr', 'sr', 'śr', 'mr', 'tt', 'kk', 'pp', 'mm', 'nn', 'll', 'ss', 'cc', 'jj',
                   'ṭṭ', 'dd', 'nt', 'nd', 'mb', 'mp', 'ṅk', 'ṅg', 'ñc', 'ñj', 'ṇḍ', 'ṇṭ', 'st', 'sp', 'sm', 'sv', 'sy', 'ty', 'dy',
                   'ny', 'my', 'vy', 'lp', 'lk', 'kṣ', 'jñ', 'tv', 'dv', 'hm', 'hy', 'hv', 'ṇy', 'ṣṭ', 'ṣṇ', 'śv', 'kt', 'pt', 'bd',
                   'cch', 'tth', 'ddh', 'kkh', 'ggh', 'ṭṭh', 'ḍḍh', 'pph', 'bbh', 'jjh', 'gn', 'dhv', 'mh', 'nh', 'lh', 'vh', 'rv', 'ry']


def factorise2(iast):
    """'pra' -> ('p','r','a',0); 'sattā' syllable 'ttā' -> ('t','t','ā',0); 'bhi' -> ('bh','none','i',0); 'ā' -> ('V','none','ā',0).
    Three-consonant clusters / unknown vowels -> None."""
    a = iast
    anus = 1 if a.endswith('ṃ') else 0
    a = a.rstrip('ṃḥ')
    c1 = next((x for x in CONS_BY_LEN if a.startswith(x)), '')
    rest = a[len(c1):]
    c2 = next((x for x in CONS_BY_LEN if rest.startswith(x)), '') if c1 else ''
    rest = rest[len(c2):]
    if c2 and next((x for x in CONS_BY_LEN if rest.startswith(x)), None):
        return None
    if rest not in VOWELS or (c1 and c1 not in CONS_V) or (c2 and c2 not in SUB):
        return None
    return (c1 or 'V', c2 or 'none', rest, anus)


def compose2(c1, c2, v, n):
    return ('' if c1 == 'V' else c1) + ('' if c2 == 'none' else c2) + v + ('ṃ' if n else '')


def topk_aksharas2(lc, lv, ln, ls, k=3):
    """log-softmax heads (1-D) -> top-k (iast, prob) over consonant x subjoined x vowel x anusvara."""
    pc, pv, pn, ps = lc.exp(), lv.exp(), ln.exp(), ls.exp()
    tc = torch.topk(pc, 6); tv = torch.topk(pv, 4); ts = torch.topk(ps, 3)
    cand = []
    for ci, p1 in zip(tc.indices.tolist(), tc.values.tolist()):
        for si, p4 in zip(ts.indices.tolist(), ts.values.tolist()):
            if CONS_V[ci] == 'V' and SUB[si] != 'none':
                continue
            for vi, p2 in zip(tv.indices.tolist(), tv.values.tolist()):
                for ni in (0, 1):
                    cand.append((compose2(CONS_V[ci], SUB[si], VOWELS[vi], ni), p1 * p4 * p2 * float(pn[ni])))
    cand.sort(key=lambda t: -t[1])
    return cand[:k]
