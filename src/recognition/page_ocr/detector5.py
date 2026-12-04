"""Phase 5 detector: the Phase 4 U-Net fine-tuned with clear printed/handwritten pages and texture-only negatives.

    .venv\\Scripts\\python.exe -I -X utf8 src\\recognition\\page_ocr\\detector5.py --variant p5 --epochs 12 --steps 120

Sources (training only, all with exact or aligned boxes): Phase 4 synthetic carved/rubbing pages, 1925 rubbing plates of
training sites, Phase 5 synthetic clear pages (Noto print / Brahmi_cleaned TRAIN-split handwriting, photo-like),
Phase 5 texture-only negative pages (stone, plaster, cave-wall blotches: no glyphs at all) and, when present, real
training-site photos with aligned glyph boxes (datasets/page_ocr/real_crops/pages.json).
"""
import sys, json, time, random, argparse
from pathlib import Path

import numpy as np
import torch, torch.nn.functional as F

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'src')); sys.path.insert(0, str(ROOT / 'src' / 'recognition' / 'glyph_detector'))
import detector as d4                       # noqa: E402

ART = ROOT / 'models' / 'page_ocr'


def load_sources5():
    src = d4.load_sources(True)
    for f, kind in ((ROOT / 'datasets/page_ocr' / 'synthetic' / 'pages' / 'pages_clear.json', 'synthetic_clear'),
                    (ROOT / 'datasets/page_ocr' / 'synthetic' / 'negatives' / 'negatives.json', 'negative_texture'),
                    (ROOT / 'datasets/page_ocr' / 'real_crops' / 'pages.json', 'photo_real')):
        if f.exists():
            for m in json.loads(f.read_text(encoding='utf-8')):
                src.append((m['path'], m['lines'], m['glyph_h'], 0, kind))
    return src


def train(a):
    torch.manual_seed(a.seed); np.random.seed(a.seed); random.seed(a.seed)
    src = load_sources5()
    kinds = {k: sum(s[4] == k for s in src) for k in {s[4] for s in src}}
    print('sources', kinds, flush=True)
    device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
    model = d4.UNet(a.width).to(device)
    if a.init:
        ck = torch.load(ROOT / a.init, map_location='cpu', weights_only=True); model.load_state_dict(ck['model_state'])
        print('init', a.init, flush=True)
    ds = d4.PatchSet(src, a.steps * a.batch, a.seed)
    dl = torch.utils.data.DataLoader(ds, batch_size=a.batch, shuffle=False, num_workers=0)
    opt = torch.optim.AdamW(model.parameters(), lr=a.lr, weight_decay=1e-4)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=a.lr, epochs=a.epochs, steps_per_epoch=a.steps, pct_start=0.15)
    out = ART / f'detector_{a.variant}'; out.mkdir(parents=True, exist_ok=True); hist = []
    for ep in range(1, a.epochs + 1):
        ds.epoch = ep; model.train(); t = time.time(); tl = 0
        for x, y in dl:
            x, y = x.to(device), y.to(device)
            o = model(x); p = torch.sigmoid(o)
            loss = F.binary_cross_entropy_with_logits(o, y, pos_weight=torch.tensor([3.0, 2.0], device=device).view(1, 2, 1, 1)) \
                + d4.dice(p, y).mean()
            opt.zero_grad(set_to_none=True); loss.backward(); opt.step(); sched.step(); tl += loss.item()
        hist.append(dict(epoch=ep, loss=tl / a.steps, seconds=round(time.time() - t, 1))); print(json.dumps(hist[-1]), flush=True)
    torch.save(dict(model_state=model.state_dict(), width=a.width, gh=d4.GH, variant=a.variant, synthetic=True, sources=kinds,
                    init=a.init), out / 'last.pt')
    (out / 'history.json').write_text(json.dumps(dict(hist=hist, sources=kinds, args=vars(a)), indent=1))
    print('saved', out / 'last.pt')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--variant', required=True); ap.add_argument('--epochs', type=int, default=12); ap.add_argument('--steps', type=int, default=120)
    ap.add_argument('--batch', type=int, default=12); ap.add_argument('--lr', type=float, default=1e-3); ap.add_argument('--width', type=int, default=16)
    ap.add_argument('--seed', type=int, default=42); ap.add_argument('--init', default='models/glyph_detector/detector_synth_plates/last.pt')
    train(ap.parse_args())


if __name__ == '__main__':
    main()
