"""Score recogniser checkpoints on the Phase 6 validation groups (same rows for every candidate)."""
import sys, json
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
for p in (ROOT / 'src', ROOT / 'src' / 'recognition' / 'glyph_detector', ROOT / 'src' / 'recognition' / 'page_ocr', ROOT / 'src' / 'recognition' / 'inscription_ocr', ROOT / 'src' / 'recognition' / 'glyph_baseline', ROOT / 'src' / 'recognition' / 'photo_preprocessing'):
    sys.path.insert(0, str(p))
import torch, numpy as np
import recognizer5 as r5
from factor_model import read_manifest
MANIFESTS = ['datasets/glyph_detector/manifests/recognizer_r1.csv', 'datasets/inscription_ocr/real/dev/manifest_checked.csv']
man = []
for m in MANIFESTS:
    man += read_manifest(ROOT / m)
va = {k: v for k, v in r5.val_groups(man).items() if v}
dev = torch.device('cpu')
out = {}
for ck in sys.argv[1:]:
    c = torch.load(ROOT / ck, map_location='cpu', weights_only=True)
    m = r5.build_from_ckpt(c); m.load_state_dict(c['model_state']); m.to(dev)
    if c.get('arch', 'FactorNet') == 'FactorNet':
        class W(torch.nn.Module):
            def __init__(s, m): super().__init__(); s.m = m
            def forward(s, x):
                a, b, d = s.m(x); return a, b, d, torch.zeros(len(x), 2, device=x.device)
        m = W(m)
    ev = {k: r5.evaluate(m, rows, dev) for k, rows in va.items()}
    real = [ev[k]['akshara_acc'] for k in ('rubbing_plate', 'photo_manual', 'photo_auto', 'photo_real') if k in ev]
    out[ck] = dict(select=round(float(np.mean(real)), 4), **{k: round(v['akshara_acc'], 4) for k, v in ev.items()},
                   n={k: v['n'] for k, v in ev.items()})
    print(ck, json.dumps(out[ck]))
