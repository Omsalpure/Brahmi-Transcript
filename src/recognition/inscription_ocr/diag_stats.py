"""Recognition-vs-detection statistics for the diagnosis candidates (datasets/inscription_ocr/diag/*/candidates.json).

Re-aligns every detected line semi-globally (whole OCR line against any stretch of the visible reference; mismatches
and gaps scored, free ends on the reference) so that a line with one misread letter is not cut short, then reports:
reference aksharas that received an aligned box (detection coverage), and on aligned boxes the recogniser's top-1 /
top-3 accuracy (tolerant key and exact IAST). Boxes wider than 1.8x the line median are counted as merged glyphs.
"""
import sys, json, glob
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'src'))
from brahmi_transcript.script import aks_key

def semiglobal(o, r):
    n, m = len(o), len(r); G = -1.0
    H = np.zeros((n + 1, m + 1)); T = np.zeros((n + 1, m + 1), int)
    H[1:, 0] = G * np.arange(1, n + 1)
    for i in range(1, n + 1):
        t1, t3 = o[i - 1]
        for j in range(1, m + 1):
            s = 2 if r[j - 1] == t1 else (1 if r[j - 1] in t3 else -1)
            c = [H[i - 1, j - 1] + s, H[i - 1, j] + G, H[i, j - 1] + G]
            k = int(np.argmax(c)); H[i, j] = c[k]; T[i, j] = k
    j = int(np.argmax(H[n])); i = n; pairs = {}
    while i > 0 and j > 0:
        k = T[i, j]
        if k == 0: pairs[i - 1] = j - 1; i, j = i - 1, j - 1
        elif k == 1: i -= 1
        else: j -= 1
    return pairs

rep = {}
for f in sorted(glob.glob(str(ROOT / 'datasets/inscription_ocr' / 'diag' / '*' / 'candidates.json'))):
    D = json.load(open(f, encoding='utf-8'))
    sys.path.insert(0, str(ROOT / "recognition" / "inscription_ocr")); from phase6_ref import ref_for
    ref = ref_for(D['key'], D['photo']); rk = [aks_key(x) for x in ref]
    lines = {}
    for c in D['candidates']:
        lines.setdefault(c['line'], []).append(c)
    used = set(); t1 = t1x = t3 = n = merged = 0
    for L in lines.values():
        w = [c['box'][2] - c['box'][0] for c in L]; med = float(np.median(w))
        merged += sum(x > 1.8 * med for x in w)
        o = [(aks_key(c['top3'][0][0]), {aks_key(a) for a, _ in c['top3']}) for c in L]
        pr = semiglobal(o, rk)
        for i, j in pr.items():
            if rk[j] == o[i][0] or rk[j] in o[i][1] or True:
                n += 1; used.add(j)
                t1 += rk[j] == o[i][0]; t3 += rk[j] in o[i][1]; t1x += ref[j] == L[i]['top3'][0][0]
    rep[Path(f).parent.name] = dict(ref_aksharas=len(ref), detected_boxes=D['n_detected'], merged_boxes=merged, lines=D['lines'],
                                    ref_with_aligned_box=len(used), coverage=round(len(used) / max(1, len(ref)), 3), aligned=n,
                                    top1_tolerant=round(t1 / max(1, n), 3), top1_exact=round(t1x / max(1, n), 3), top3_tolerant=round(t3 / max(1, n), 3))
print(json.dumps(rep, indent=1))
(ROOT / 'datasets/inscription_ocr' / 'diag' / 'stats.json').write_text(json.dumps(rep, indent=1), encoding='utf-8')
