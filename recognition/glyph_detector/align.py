"""Align detected glyph candidates (plates or photos) to the published reading -> draft labels with confidence.

    .venv\\Scripts\\python.exe -I -X utf8 src\\recognition\\glyph_detector\\align.py [--model baseline|<factorised ckpt>] [--sites ...] [--tag r0]

Semi-global alignment (free start/end in the reference) of the glyph sequence (lines in reading order) against the
site's reference aksharas (CII line order). Scores: log P(reference akshara | crop) from the recogniser, constant
penalties for skipping a glyph (false detection) or a reference akshara (missed / lost glyph).
Each aligned glyph gets: label (IAST), restored flag (inside [...] in Hultzsch), emission probability and rank, local
diagonal consistency. Labels are CONFIDENT only if all of:
  aligned, not restored, not a consonant cluster, local consistency >= 2 of 4 neighbours, and the recogniser gives the
  label probability >= P_MIN or rank <= RANK_MAX.
Everything else goes to the review queue with a reason. Output: datasets/glyph_detector/labels/<tag>/<plate>.json + review_queue.csv
"""
import sys, json, csv, argparse, math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'src')); sys.path.insert(0, str(ROOT / 'src' / 'recognition' / 'glyph_detector'))
import numpy as np
from PIL import Image
from sources import SITES, OUT
from brahmi_transcript.script import aks_key, CONS_BY_LEN

GAP_GLYPH = -5.0
GAP_REF = -5.0
P_MIN = 0.05
RANK_MAX = 3


def load_reference(site):
    L = json.loads((OUT / 'readings' / f'{site}.json').read_text(encoding='utf-8'))
    ref = []
    for li, line in enumerate(L):
        for a in line['aksharas']:
            ref.append(dict(iast=a['iast'], restored=a['restored'], edict=line['edict'], line=line['line'], key=aks_key(a['iast'])))
    return ref


def is_cluster(iast):
    m = next((c for c in CONS_BY_LEN if iast.startswith(c)), '')
    rest = iast[len(m):]
    return bool(rest) and next((c for c in CONS_BY_LEN if rest.startswith(c)), None) is not None


class BaselineEmitter:
    """P(akshara key | mask crop) from the Phase 1 167-class model, summed over folders that map to the key."""
    name = 'baseline_167'

    def __init__(self):
        sys.path.insert(0, str(ROOT / 'src' / 'recognition' / 'glyph_baseline'))
        from recognizer import Recognizer
        from brahmi_transcript.page_ocr import load_folder_map
        self.rec = Recognizer(ROOT / 'models' / 'glyph_baseline')
        fmap = load_folder_map()
        self.keys = sorted({aks_key(m['iast']) for m in fmap.values() if m['iast'] and m['confidence'] != 'unknown'})
        self.kidx = {k: i for i, k in enumerate(self.keys)}
        self.fold2k = np.array([self.kidx.get(aks_key(fmap[f]['iast']) if fmap[f]['iast'] else '', -1) for f in self.rec.folder_ids])

    by = 'key'

    def prepare(self, items):
        self._get, self.joint = self.logprobs(items)

    def col(self, key):
        return self._get(key)

    def variant(self, iast, i):
        return iast

    def logprobs(self, items):
        """items: list of dict with 'mask' path. Returns function key->logp array (n,)"""
        import torch
        from common import preprocess_pil, to_tensor
        X = torch.stack([to_tensor(preprocess_pil(Image.open(ROOT / it['mask'])), self.rec.cfg) for it in items])
        with torch.no_grad():
            P = torch.softmax(self.rec.model(X), 1).numpy()
        K = np.zeros((len(items), len(self.keys)))
        for fi, ki in enumerate(self.fold2k):
            if ki >= 0:
                K[:, ki] += P[:, fi]
        K = np.log(np.clip(K, 1e-6, 1))
        floor = math.log(1e-6)

        def get(key):
            i = self.kidx.get(key)
            return K[:, i] if i is not None else np.full(len(items), floor)
        return get, K


def align(emitter, ref, n):
    """emitter.col(key or iast)->(n,) log-probs. Semi-global DP. Returns list (glyph i -> ref j or None)."""
    m = len(ref); by = emitter.by
    keys = sorted({r[by] for r in ref}); col = {k: emitter.col(k) for k in keys}
    E = np.stack([col[r[by]] for r in ref], axis=1)                        # (n, m)
    D_prev = np.zeros(m + 1)                                               # free leading reference skips
    ptr = np.zeros((n + 1, m + 1), dtype=np.int8); arg = np.zeros((n + 1, m + 1), dtype=np.int32)
    idx = np.arange(m + 1)
    for i in range(1, n + 1):
        diag = np.full(m + 1, -1e9); diag[1:] = D_prev[:-1] + E[i - 1]
        up = D_prev + GAP_GLYPH
        A = np.maximum(diag, up); src = np.where(diag >= up, 0, 1)
        B = A - GAP_REF * idx
        cm = np.maximum.accumulate(B)
        am = np.maximum.accumulate(np.where(B >= cm, idx, 0))
        left = cm + GAP_REF * idx
        D = np.where(left > A + 1e-9, left, A)
        ptr[i] = np.where(left > A + 1e-9, 2, src); arg[i] = am
        D_prev = D
    j = int(np.argmax(D_prev)); i = n; out = [None] * n
    while i > 0:
        p = ptr[i, j]
        if p == 2:
            j = int(arg[i, j]); p = ptr[i, j]
            if p == 2:      # should not happen (am points at a non-left cell)
                break
        if p == 0:
            out[i - 1] = j - 1; i -= 1; j -= 1
        else:
            i -= 1
    return out


def label_plate(meta, ref, emitter):
    items = [dict(it, line_idx=li) for li, L in enumerate(meta['lines']) for it in L]
    if not items:
        return []
    emitter.prepare(items); K = emitter.joint
    A = align(emitter, ref, len(items))
    res = []
    for i, it in enumerate(items):
        j = A[i]
        r = dict(plate=meta['plate'], site=meta['site'], group=meta['group'], source_kind='rubbing_plate', mask=it['mask'],
                 grey=it['grey'], box=it['box'], line_idx=it['line_idx'], glyph_idx=i)
        if j is None:
            r.update(label=None, status='doubtful', reason='not aligned (extra detection or unmatched)')
            res.append(r); continue
        a = ref[j]; lp = emitter.col(a[emitter.by])[i]; p = math.exp(lp)
        lab = emitter.variant(a['iast'], i) if emitter.by == 'iast' else a['iast']
        rank = int((K[i] > lp + 1e-12).sum()) + 1
        nb = sum(1 for d in (-2, -1, 1, 2) if 0 <= i + d < len(items) and A[i + d] is not None and A[i + d] - j == d)
        reasons = []
        if a['restored']: reasons.append('restored in Hultzsch [...]')
        if is_cluster(a['iast']): reasons.append('consonant cluster')
        if nb < 2: reasons.append(f'local alignment weak ({nb}/4 neighbours consistent)')
        if not (p >= P_MIN or rank <= RANK_MAX): reasons.append(f'recogniser disagrees (p={p:.3f}, rank {rank})')
        r.update(label=lab, reference_iast=a['iast'], ref_index=j, edict=a['edict'], ref_line=a['line'], restored=a['restored'],
                 emission_p=round(p, 4), emission_rank=rank, neighbours_consistent=nb,
                 alignment_confidence=round(min(1.0, (nb / 4) * (0.5 + 0.5 * min(1, p / P_MIN))), 3),
                 status='confident' if not reasons else 'doubtful', reason='; '.join(reasons))
        res.append(r)
    return res


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    ap = argparse.ArgumentParser(); ap.add_argument('--sites', nargs='*'); ap.add_argument('--tag', default='r0')
    ap.add_argument('--model', default='baseline')
    a = ap.parse_args()
    if a.model == 'baseline':
        emitter = BaselineEmitter()
    else:
        from factor_model import FactorEmitter
        emitter = FactorEmitter(a.model)
    out = OUT / 'labels' / a.tag; out.mkdir(parents=True, exist_ok=True)
    allrows = []
    for f in sorted((OUT / 'plates').glob('*.cands.json')):
        meta = json.loads(f.read_text(encoding='utf-8'))
        if a.sites and meta['site'] not in a.sites:
            continue
        if SITES[meta['site']]['group'] not in ('train', 'validation'):
            continue
        rows = label_plate(meta, load_reference(meta['site']), emitter)
        (out / f"{meta['plate']}.json").write_text(json.dumps(rows, indent=0, ensure_ascii=False), encoding='utf-8')
        nc = sum(r['status'] == 'confident' for r in rows)
        print(f"{meta['plate']:28s} cands {len(rows):4d} aligned {sum(r.get('label') is not None for r in rows):4d} confident {nc:4d}", flush=True)
        allrows += rows
    with open(out / 'review_queue.csv', 'w', newline='', encoding='utf-8-sig') as fh:
        cols = ['plate', 'site', 'group', 'glyph_idx', 'line_idx', 'label', 'edict', 'ref_line', 'emission_p', 'emission_rank',
                'neighbours_consistent', 'alignment_confidence', 'reason', 'mask', 'grey']
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction='ignore'); w.writeheader()
        w.writerows([r for r in allrows if r['status'] == 'doubtful' and r.get('label')])
    print('total', len(allrows), 'confident', sum(r['status'] == 'confident' for r in allrows))


if __name__ == '__main__':
    main()
