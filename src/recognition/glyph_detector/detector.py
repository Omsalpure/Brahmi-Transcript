"""Learned glyph + text-line detector (small U-Net), trained on synthetic pages and plate pseudo-boxes.

Outputs two maps at input resolution (glyph height normalised to GH=32 px):
  ch0 'core' : shrunken glyph boxes (centre 50% of width and height)
  ch1 'line' : text-line bands (boxes joined along each line, 60% of glyph height)

    .venv\\Scripts\\python.exe -I -X utf8 src\\recognition\\glyph_detector\\detector.py train --variant <name> [--synthetic 0|1] [--epochs 25]
"""
import os
os.environ.setdefault('CUBLAS_WORKSPACE_CONFIG', ':4096:8')
import sys, json, math, time, argparse, random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'src')); sys.path.insert(0, str(ROOT / 'src' / 'recognition' / 'glyph_detector'))
import numpy as np
import cv2
from PIL import Image
import torch, torch.nn as nn, torch.nn.functional as F
from sources import SITES, OUT

GH = 32            # normalised glyph height
PATCH = 256
ART = ROOT / 'models' / 'glyph_detector'


class UNet(nn.Module):
    def __init__(self, c=16):
        super().__init__()
        def cb(i, o):
            return nn.Sequential(nn.Conv2d(i, o, 3, padding=1, bias=False), nn.BatchNorm2d(o), nn.ReLU(inplace=True),
                                 nn.Conv2d(o, o, 3, padding=1, bias=False), nn.BatchNorm2d(o), nn.ReLU(inplace=True))
        self.e1, self.e2, self.e3, self.e4 = cb(1, c), cb(c, 2 * c), cb(2 * c, 4 * c), cb(4 * c, 8 * c)
        self.b = cb(8 * c, 8 * c)
        self.d4, self.d3, self.d2, self.d1 = cb(16 * c, 4 * c), cb(8 * c, 2 * c), cb(4 * c, c), cb(2 * c, c)
        self.out = nn.Conv2d(c, 2, 1)

    def forward(self, x):
        e1 = self.e1(x); e2 = self.e2(F.max_pool2d(e1, 2)); e3 = self.e3(F.max_pool2d(e2, 2)); e4 = self.e4(F.max_pool2d(e3, 2))
        b = self.b(F.max_pool2d(e4, 2))
        up = lambda t, s: F.interpolate(t, size=s.shape[-2:], mode='bilinear', align_corners=False)
        d4 = self.d4(torch.cat([up(b, e4), e4], 1)); d3 = self.d3(torch.cat([up(d4, e3), e3], 1))
        d2 = self.d2(torch.cat([up(d3, e2), e2], 1)); d1 = self.d1(torch.cat([up(d2, e1), e1], 1))
        return self.out(d1)


def norm_img(a):
    """grey uint8 -> float tensor input (local contrast normalised; polarity: glyphs darker than background)."""
    a = a.astype(np.float32)
    mu = cv2.GaussianBlur(a, (0, 0), 24); sd = np.sqrt(cv2.GaussianBlur((a - mu) ** 2, (0, 0), 24)) + 4
    return np.clip((a - mu) / sd, -4, 4) / 2


def targets(shape, lines, s):
    H, W = shape
    core = np.zeros((H, W), np.float32); line = np.zeros((H, W), np.float32)
    for L in lines:
        L = sorted(L, key=lambda b: b[0])
        for b in L:
            x0, y0, x1, y1 = [v * s for v in b]
            cx, cy, w, h = (x0 + x1) / 2, (y0 + y1) / 2, x1 - x0, y1 - y0
            cv2.rectangle(core, (int(cx - w * 0.25), int(cy - h * 0.25)), (int(cx + w * 0.25), int(cy + h * 0.25)), 1, -1)
        for a, b in zip(L, L[1:] + [None]):
            ax0, ay0, ax1, ay1 = [v * s for v in a]
            hh = (ay1 - ay0) * 0.3; cy = (ay0 + ay1) / 2
            cv2.rectangle(line, (int(ax0), int(cy - hh)), (int(ax1), int(cy + hh)), 1, -1)
            if b is not None:
                bx0, by0, bx1, by1 = [v * s for v in b]
                if bx0 - ax1 < 2.5 * (ay1 - ay0):
                    cy2 = (by0 + by1) / 2
                    pts = np.array([[ax1, cy - hh], [bx0, cy2 - hh], [bx0, cy2 + hh], [ax1, cy + hh]], np.int32)
                    cv2.fillPoly(line, [pts], 1)
    return core, line


def load_sources(use_synth):
    """List of (grey image path, lines of boxes in image px, glyph height px, rotation, kind)."""
    src = []
    if use_synth:
        for m in json.loads((OUT / 'synthetic' / 'pages' / 'pages.json').read_text()):
            src.append((m['path'], m['lines'], m['glyph_h'], 0, 'synthetic'))
    for f in sorted((OUT / 'plates').glob('*.cands.json')):
        m = json.loads(f.read_text())
        if SITES[m['site']]['group'] != 'train' or m['n_cands'] < 20:
            continue
        # boxes are in the rotated working frame scaled back to plate px ('box' = rotated-frame px)
        lines = [[it['box'] for it in L] for L in m['lines'] if L]
        src.append((f'datasets/glyph_detector/plates/{m["plate"]}.png', lines, m['glyph_h_px'], m['rotation'], 'rubbing_plate'))
    return src


def rotate(a, rot):
    return {0: a, 90: cv2.rotate(a, cv2.ROTATE_90_CLOCKWISE), 180: cv2.rotate(a, cv2.ROTATE_180),
            270: cv2.rotate(a, cv2.ROTATE_90_COUNTERCLOCKWISE)}[rot]


class PatchSet(torch.utils.data.Dataset):
    def __init__(self, src, n, seed=42):
        self.src, self.n, self.seed, self.cache = src, n, seed, {}
        self.epoch = 0

    def __len__(self):
        return self.n

    def page(self, k):
        if k not in self.cache:
            path, lines, gh, rot, kind = self.src[k]
            a = np.asarray(Image.open(ROOT / path).convert('L'))
            a = rotate(a, rot)
            s = GH / gh
            a = cv2.resize(a, (max(8, int(a.shape[1] * s)), max(8, int(a.shape[0] * s))), interpolation=cv2.INTER_AREA)
            core, line = targets(a.shape, lines, s)
            self.cache[k] = (norm_img(a).astype(np.float16), core.astype(np.uint8), line.astype(np.uint8))
        return self.cache[k]

    def raw(self, k):
        return self.page(k)

    def __getitem__(self, i):
        rng = np.random.default_rng((self.seed * 1000003 + self.epoch * 7919 + i) & 0xffffffff)
        k = int(rng.integers(0, len(self.src)))
        x16, c8, l8 = self.raw(k)
        sc = rng.uniform(0.75, 1.3)                       # scale jitter around the normalised glyph height
        S = int(round(PATCH / sc))                        # source window that becomes one patch
        H, W = x16.shape
        y0 = int(rng.integers(0, max(1, H - S + 1))); x0 = int(rng.integers(0, max(1, W - S + 1)))
        xs = np.zeros((S, S), np.float32); cs = np.zeros((S, S), np.float32); ls = np.zeros((S, S), np.float32)
        h, w = min(S, H - y0), min(S, W - x0)
        xs[:h, :w] = x16[y0:y0 + h, x0:x0 + w]; cs[:h, :w] = c8[y0:y0 + h, x0:x0 + w]; ls[:h, :w] = l8[y0:y0 + h, x0:x0 + w]
        X = cv2.resize(xs, (PATCH, PATCH)); C = cv2.resize(cs, (PATCH, PATCH), interpolation=cv2.INTER_NEAREST)
        L = cv2.resize(ls, (PATCH, PATCH), interpolation=cv2.INTER_NEAREST)
        if rng.random() < 0.3:
            X = X + rng.normal(0, 0.2, X.shape).astype(np.float32)
        if rng.random() < 0.3:
            X = -X                                        # polarity robustness (raised vs carved, lighting)
        return torch.from_numpy(X).unsqueeze(0), torch.from_numpy(np.stack([C, L]))


def dice(p, t, eps=1):
    return 1 - (2 * (p * t).sum((2, 3)) + eps) / (p.sum((2, 3)) + t.sum((2, 3)) + eps)


def train(a):
    torch.manual_seed(a.seed); np.random.seed(a.seed); random.seed(a.seed)
    src = load_sources(bool(a.synthetic))
    kinds = {k: sum(s[4] == k for s in src) for k in {s[4] for s in src}}
    print('sources', kinds, flush=True)
    device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
    model = UNet(a.width).to(device)
    ds = PatchSet(src, a.steps * a.batch, a.seed)
    dl = torch.utils.data.DataLoader(ds, batch_size=a.batch, shuffle=False, num_workers=0)
    opt = torch.optim.AdamW(model.parameters(), lr=a.lr, weight_decay=1e-4)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=a.lr, epochs=a.epochs, steps_per_epoch=a.steps, pct_start=0.15)
    out = ART / f'detector_{a.variant}'; out.mkdir(parents=True, exist_ok=True)
    hist = []
    for ep in range(1, a.epochs + 1):
        ds.epoch = ep; model.train(); t = time.time(); tl = 0
        for x, y in dl:
            x, y = x.to(device), y.to(device)
            o = model(x); p = torch.sigmoid(o)
            loss = F.binary_cross_entropy_with_logits(o, y, pos_weight=torch.tensor([3.0, 2.0], device=device).view(1, 2, 1, 1)) \
                + dice(p, y).mean()
            opt.zero_grad(set_to_none=True); loss.backward(); opt.step(); sched.step(); tl += loss.item()
        hist.append(dict(epoch=ep, loss=tl / a.steps, seconds=round(time.time() - t, 1))); print(json.dumps(hist[-1]), flush=True)
    torch.save(dict(model_state=model.state_dict(), width=a.width, gh=GH, variant=a.variant, synthetic=bool(a.synthetic),
                    sources=kinds), out / 'last.pt')
    (out / 'history.json').write_text(json.dumps(dict(hist=hist, sources=kinds, args=vars(a)), indent=1))
    print('saved', out / 'last.pt')


# ------------------------------------------------------------------ inference
class Detector:
    def __init__(self, ckpt, device=None):
        ck = torch.load(ckpt, map_location='cpu', weights_only=True)
        self.model = UNet(ck['width']); self.model.load_state_dict(ck['model_state']); self.model.eval()
        self.device = torch.device(device or ('cuda' if torch.cuda.is_available() else 'cpu')); self.model.to(self.device)
        self.meta = {k: v for k, v in ck.items() if k != 'model_state'}

    @torch.no_grad()
    def maps(self, gray_scaled):
        x = torch.from_numpy(norm_img(gray_scaled)).float()[None, None]
        H, W = x.shape[-2:]
        ph, pw = (16 - H % 16) % 16, (16 - W % 16) % 16
        x = F.pad(x, (0, pw, 0, ph))
        p = torch.sigmoid(self.model(x.to(self.device)))[0, :, :H, :W].cpu().numpy()
        return p[0], p[1]

    def detect_at(self, gray, glyph_h, max_px=6_000_000):
        s = GH / glyph_h
        if gray.shape[0] * gray.shape[1] * s * s > max_px:
            return None
        g = cv2.resize(gray, (max(16, int(gray.shape[1] * s)), max(16, int(gray.shape[0] * s))), interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_CUBIC)
        core, line = self.maps(g)
        n, lab, st, cen = cv2.connectedComponentsWithStats((core > 0.5).astype(np.uint8), connectivity=4)
        cores = []
        for i in range(1, n):
            x, y, w, h, ar = st[i]
            if ar < 6:
                continue
            m = float(core[lab == i].mean())
            cores.append(dict(x0=x, y0=y, x1=x + w, y1=y + h, w=w, h=h, p=m, cx=float(cen[i][0]), cy=float(cen[i][1])))
        good = [c for c in cores if 0.25 * GH <= c['h'] <= 0.85 * GH and 0.08 * GH <= c['w'] <= 0.9 * GH]
        score = sum(c['p'] for c in good)
        return dict(scale=s, glyph_h=glyph_h, cores=cores, good=good, score=score, core_map=core, line_map=line, gray=g)

    def lines(self, det):
        """Group core boxes into lines with the line map; returns lines of glyph boxes in the scaled frame."""
        lm = (det['line_map'] > 0.5).astype(np.uint8)
        n, lab = cv2.connectedComponents(lm, connectivity=8)
        groups = {}
        for c in det['cores']:
            cy, cx = int(min(lab.shape[0] - 1, c['cy'])), int(min(lab.shape[1] - 1, c['cx']))
            k = int(lab[cy, cx])
            if k == 0:
                ys = slice(max(0, cy - GH // 2), cy + GH // 2); vals = lab[ys, cx]; vals = vals[vals > 0]
                k = int(np.bincount(vals).argmax()) if len(vals) else 0
            if k:
                groups.setdefault(k, []).append(c)
        out = []
        for k, cs in groups.items():
            if len(cs) < 2:
                continue
            cs.sort(key=lambda c: c['cx'])
            boxes = []
            for c in cs:                                   # core = centre 50% -> full glyph box ~2x
                w, h = c['x1'] - c['x0'], c['y1'] - c['y0']
                boxes.append(dict(x0=c['cx'] - w, y0=c['cy'] - h, x1=c['cx'] + w, y1=c['cy'] + h, p=c['p']))
            out.append(boxes)
        out.sort(key=lambda L: np.median([(b['y0'] + b['y1']) / 2 for b in L]))
        return out


def main():
    ap = argparse.ArgumentParser(); sub = ap.add_subparsers(dest='cmd', required=True)
    t = sub.add_parser('train'); t.add_argument('--variant', required=True); t.add_argument('--synthetic', type=int, default=1)
    t.add_argument('--epochs', type=int, default=25); t.add_argument('--steps', type=int, default=150)
    t.add_argument('--batch', type=int, default=12); t.add_argument('--lr', type=float, default=2e-3)
    t.add_argument('--width', type=int, default=16); t.add_argument('--seed', type=int, default=42)
    a = ap.parse_args()
    train(a)


if __name__ == '__main__':
    main()
