"""Phase 6 recogniser candidates (same output heads as Phase 5: consonant x vowel x anusvara + glyph/not-glyph).

    .venv\\Scripts\\python.exe -I -X utf8 src\\recognition\\inscription_ocr\\recognizer6.py --variant p6_small --arch small  [--epochs 16]
    .venv\\Scripts\\python.exe -I -X utf8 src\\recognition\\inscription_ocr\\recognizer6.py --variant p6_r18 --arch r18     [--epochs 16]

Changes against Phase 5 p5a:
  * carved-relief augmentation: a directional-light shading of the glyph (emboss) applied to clean, rubbing and
    synthetic crops so they look more like photographed grooves;
  * real stone-photo crops from training sites labelled by neighbour-fixed alignment (src/recognition/inscription_ocr/harvest_real.py), with
    'disagree' labels only when visually checked (datasets/inscription_ocr/real/train/manifest_checked.csv), sampled at a modest share;
  * optional ImageNet-pretrained ResNet-18 backbone (torchvision, weights downloaded once from download.pytorch.org);
  * wider validation: Lumbini crops (validation site) + checked development-photo crops (Sarnath x2, Barabar, Lumbini;
    datasets/inscription_ocr/real/dev/manifest_checked.csv). Model selection uses the mean akshara accuracy over the real groups.
Test-site photos of the final evaluation (photos/final_p6) never enter.
"""
import sys, json, random, argparse, time
from pathlib import Path

import numpy as np
import cv2
from PIL import Image
import torch, torch.nn as nn, torch.nn.functional as F

ROOT = Path(__file__).resolve().parents[3]
for p in (ROOT / 'src', ROOT / 'src' / 'recognition' / 'glyph_detector', ROOT / 'src' / 'recognition' / 'page_ocr', ROOT / 'src' / 'recognition' / 'glyph_baseline', ROOT / 'src' / 'recognition' / 'photo_preprocessing'):
    sys.path.insert(0, str(p))
import factor_model as fm                                       # noqa: E402
from factor_model import CONS_V, VOWELS, factorise, prep, augment, load_grey, read_manifest   # noqa: E402
import recognizer5 as r5                                        # noqa: E402

ART = ROOT / 'models' / 'inscription_ocr'
MANIFESTS = ['datasets/glyph_detector/manifests/recognizer_r1.csv', 'datasets/page_ocr/synthetic/crops_print_manifest.csv',
             'datasets/inscription_ocr/real/train/manifest_checked.csv', 'datasets/inscription_ocr/real/dev/manifest_checked.csv']
MANIFESTS_6B = MANIFESTS + ['datasets/inscription_ocr/synthetic_clusters/manifest.csv']
sys.path.insert(0, str(ROOT / 'src' / 'recognition' / 'inscription_ocr'))
from clusters import SUB, NONE, factorise2                                  # noqa: E402


class FactorNet6(r5.FactorNet5):
    """Phase 6b: + subjoined-consonant head (conjuncts)."""

    def __init__(self, width=32, dropout=0.3):
        super().__init__(width, dropout)
        self.sub = nn.Linear(8 * width, len(SUB))

    def forward(self, x):
        h = self.features(x)
        return self.cons(h), self.vow(h), self.anus(h), self.glyph(h), self.sub(h)


class FactorNetR18(nn.Module):
    def __init__(self, pretrained=True, dropout=0.3, **_):
        super().__init__()
        import torchvision
        w = torchvision.models.ResNet18_Weights.IMAGENET1K_V1 if pretrained else None
        m = torchvision.models.resnet18(weights=w)
        c1 = m.conv1
        conv = nn.Conv2d(1, 64, 7, 2, 3, bias=False)
        with torch.no_grad():
            conv.weight.copy_(c1.weight.mean(1, keepdim=True))
        m.conv1 = conv; m.fc = nn.Identity()
        self.features = nn.Sequential(m, nn.Dropout(dropout))
        self.cons = nn.Linear(512, len(CONS_V)); self.vow = nn.Linear(512, len(VOWELS)); self.anus = nn.Linear(512, 2)
        self.glyph = nn.Linear(512, 2)

    def forward(self, x):
        h = self.features(x)
        return self.cons(h), self.vow(h), self.anus(h), self.glyph(h)


def relief(im, rng):
    """Directional-light shading: grooves get a bright and a dark edge like a photographed carving."""
    a = np.asarray(im, dtype=np.float32)
    ink = 255 - a
    ang = rng.uniform(0, 2 * np.pi); k = rng.uniform(0.6, 1.8)
    gx = cv2.Sobel(ink, cv2.CV_32F, 1, 0, ksize=3); gy = cv2.Sobel(ink, cv2.CV_32F, 0, 1, ksize=3)
    sh = (np.cos(ang) * gx + np.sin(ang) * gy) / 8.0
    base = rng.uniform(110, 190)
    tex = cv2.GaussianBlur(rng.normal(0, 1, a.shape).astype(np.float32), (0, 0), rng.uniform(0.6, 2.5)) * rng.uniform(4, 18)
    out = base + k * sh - rng.uniform(0.0, 0.35) * ink + tex
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8))


class MixSet6(r5.MixSet):
    def __init__(self, rows, n, neg_frac, seed=42):
        super().__init__(rows, n, neg_frac, seed)
        kinds = [r['source_kind'] for r in rows]
        share = {'clean': 0.17, 'rubbing_plate': 0.22, 'photo': 0.08, 'photo_real': 0.13, 'synthetic': 0.20, 'synthetic_print': 0.20}
        present = set(kinds); tot = sum(share.get(k, 0.1) for k in present); cnt = {k: kinds.count(k) for k in present}
        w = np.array([share.get(k, 0.1) / tot / cnt[k] for k in kinds]); self.p = w / w.sum()

    def __getitem__(self, i):
        rng = np.random.default_rng((self.seed * 1000003 + self.epoch * 7919 + i) & 0xffffffff)
        if rng.random() < self.neg_frac:
            im = augment(self.neg.sample(), rng, strong=True)
            return prep(im), 0, 0, 0, 0, 0, NONE
        r = self.rows[int(rng.choice(len(self.rows), p=self.p))]
        im = load_grey(r['path'])
        if r['source_kind'] in ('clean', 'synthetic', 'rubbing_plate', 'synthetic_print') and rng.random() < 0.3:
            im = relief(im.convert('L'), rng)
        im = augment(im, rng, strong=r['source_kind'] != 'clean')
        sub = SUB.index(r['sub']) if r.get('sub') else NONE
        return prep(im), CONS_V.index(r['cons']), VOWELS.index(r['vowel']), int(r['anus']), 1, 1, sub


def build(arch, **kw):
    if arch == 'small6':
        return FactorNet6(kw.get('width', 32), kw.get('dropout', 0.3))
    return FactorNetR18(**kw) if arch == 'r18' else r5.FactorNet5(kw.get('width', 32), kw.get('dropout', 0.3))


def train(a):
    torch.manual_seed(a.seed); random.seed(a.seed); np.random.seed(a.seed)
    man = []
    for m in (MANIFESTS_6B if a.arch == 'small6' else MANIFESTS):
        if (ROOT / m).exists():
            man += read_manifest(ROOT / m)
    tr = [r for r in man if r['split'] == 'train' and (factorise(r['label']) is not None or (a.arch == 'small6' and r.get('sub')))]
    va = {k: v for k, v in r5.val_groups(man).items() if v}
    out = ART / f'recognizer_{a.variant}'; out.mkdir(parents=True, exist_ok=True)
    device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
    model = build(a.arch, width=a.width, dropout=a.dropout).to(device)
    if a.init:
        ck0 = torch.load(ROOT / a.init, map_location='cpu', weights_only=True)
        print('init', a.init, model.load_state_dict(ck0['model_state'], strict=False), flush=True)
    ds = MixSet6(tr, a.steps * a.batch, a.neg_frac, a.seed)
    dl = torch.utils.data.DataLoader(ds, batch_size=a.batch, shuffle=False, num_workers=0, drop_last=True)
    opt = torch.optim.AdamW(model.parameters(), lr=a.lr, weight_decay=5e-4)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=a.lr, epochs=a.epochs, steps_per_epoch=a.steps, pct_start=0.15)
    best, hist = -1, []
    for ep in range(1, a.epochs + 1):
        ds.epoch = ep; model.train(); t = time.time(); tl = 0
        for x, c, v, n, g, pos, sb in dl:
            x, c, v, n, g, pos, sb = (t_.to(device) for t_ in (x, c, v, n, g, pos, sb))
            o = model(x)
            oc, ov, on, og = o[:4]
            msk = pos.bool()
            loss = F.cross_entropy(og, g)
            if msk.any():
                loss = loss + F.cross_entropy(oc[msk], c[msk], label_smoothing=0.05) + F.cross_entropy(ov[msk], v[msk], label_smoothing=0.05) \
                    + 0.5 * F.cross_entropy(on[msk], n[msk])
                if len(o) == 5:
                    loss = loss + F.cross_entropy(o[4][msk], sb[msk])
            opt.zero_grad(set_to_none=True); loss.backward(); opt.step(); sched.step(); tl += loss.item()
        ev = {k: r5.evaluate(model, rows, device) for k, rows in va.items()}
        real = [ev[k]['akshara_acc'] for k in ('rubbing_plate', 'photo_manual', 'photo_auto', 'photo_real') if k in ev]
        sel = float(np.mean(real)) if real else 0
        rej = r5.neg_reject_rate(model, device)
        row = dict(epoch=ep, loss=round(tl / a.steps, 4), seconds=round(time.time() - t, 1), select=round(sel, 4), neg_reject=round(rej, 4),
                   **{f'{k}_{m_}': round(v2, 4) for k, e in ev.items() for m_, v2 in e.items() if m_ != 'n'})
        hist.append(row); print(json.dumps(row), flush=True)
        if sel > best:
            best = sel
            torch.save(dict(model_state=model.state_dict(), model_args=dict(width=a.width, dropout=a.dropout, pretrained=False),
                            epoch=ep, select=sel, cons=CONS_V, vowels=VOWELS, variant=a.variant, manifests=MANIFESTS,
                            temperature=[1.0, 1.0, 1.0], arch={'r18': 'FactorNetR18', 'small6': 'FactorNet6'}.get(a.arch, 'FactorNet5')), out / 'best.pt')
    (out / 'history.json').write_text(json.dumps(hist, indent=1), encoding='utf-8')
    kinds = [r['source_kind'] for r in tr]
    (out / 'config.json').write_text(json.dumps(dict(vars(a), n_train=len(tr), n_train_by_kind={k: kinds.count(k) for k in set(kinds)},
                                                     n_val={k: len(v) for k, v in va.items()}, best_select=best), indent=1), encoding='utf-8')
    print('best', best, '->', out / 'best.pt')
    r5.calibrate(argparse.Namespace(ckpt=str((out / 'best.pt').relative_to(ROOT)), manifest=MANIFESTS))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--variant', required=True); ap.add_argument('--arch', choices=['small', 'r18', 'small6'], default='small')
    ap.add_argument('--init', default='')
    ap.add_argument('--epochs', type=int, default=16); ap.add_argument('--steps', type=int, default=200)
    ap.add_argument('--batch', type=int, default=128); ap.add_argument('--lr', type=float, default=2e-3)
    ap.add_argument('--width', type=int, default=32); ap.add_argument('--dropout', type=float, default=0.3)
    ap.add_argument('--seed', type=int, default=42); ap.add_argument('--neg-frac', type=float, default=0.2)
    train(ap.parse_args())


if __name__ == '__main__':
    main()
