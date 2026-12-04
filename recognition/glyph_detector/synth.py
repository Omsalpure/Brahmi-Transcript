"""Synthetic training data (TRAINING ONLY; every sample is flagged source_kind='synthetic' in the manifests).

Glyph shapes come from the cleaned dataset's TRAIN split (data/Brahmi_cleaned/train) with their proposed labels; they are
rendered as (a) carved grooves on procedural stone (directional light, pits, streaks, illumination gradient, blur, JPEG)
or (b) rubbing-style prints (as the inverted Hultzsch plates look). No validation or test images are used.

    .venv\\Scripts\\python.exe -I -X utf8 src\\recognition\\glyph_detector\\synth.py crops --n-per-class 40
    .venv\\Scripts\\python.exe -I -X utf8 src\\recognition\\glyph_detector\\synth.py pages --n 400
"""
import sys, json, csv, argparse, io
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'src')); sys.path.insert(0, str(ROOT / 'src' / 'recognition' / 'glyph_detector'))
import numpy as np
import cv2
from PIL import Image
from factor_model import factorise

OUT = ROOT / 'datasets/glyph_detector' / 'synthetic'


def clean_glyphs():
    fmap = {r['folder_id']: r for r in csv.DictReader(open(ROOT / 'data' / 'mapping' / 'folder_character_map.csv', encoding='utf-8-sig'))}
    items = []
    for d in sorted((ROOT / 'data' / 'Brahmi_cleaned' / 'train').iterdir(), key=lambda p: int(p.name)):
        m = fmap.get(d.name)
        if not m or m['confidence'] not in ('high', 'medium') or not m['iast'] or factorise(m['iast']) is None:
            continue
        for f in sorted(d.iterdir()):
            items.append((f, m['iast'], d.name))
    return items


def ink_mask(path, h, rng):
    g = np.asarray(Image.open(path).convert('L'), dtype=np.float32)
    g = (g - g.min()) / max(1, g.max() - g.min())
    m = (g < 0.5).astype(np.uint8)
    ys, xs = np.nonzero(m)
    if len(ys) == 0:
        return None
    m = m[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    s = h / m.shape[0]
    w = max(3, int(round(m.shape[1] * s * rng.uniform(0.85, 1.15))))
    m = cv2.resize(m * 255, (w, h), interpolation=cv2.INTER_AREA)
    m = (m > 100).astype(np.uint8)
    k = int(rng.integers(-1, 3))                     # stroke weight variation
    if k > 0:
        m = cv2.dilate(m, np.ones((k + 1, k + 1), np.uint8))
    elif k < 0 and m.sum() > 50:
        m = cv2.erode(m, np.ones((2, 2), np.uint8))
    return m.astype(np.float32)


def stone(H, W, rng, base=None):
    base = rng.uniform(70, 200) if base is None else base
    a = np.full((H, W), base, np.float32)
    for sig, amp in ((1, rng.uniform(4, 14)), (4, rng.uniform(3, 12)), (16, rng.uniform(3, 15)), (64, rng.uniform(5, 25))):
        if sig > min(H, W) / 3:
            continue
        n = cv2.GaussianBlur(rng.normal(0, 1, (H, W)).astype(np.float32), (0, 0), sig)
        a += amp * (n - n.mean()) / (n.std() + 1e-6)
    if rng.random() < 0.7:                           # pits
        for _ in range(int(H * W / rng.uniform(1500, 6000))):
            cv2.circle(a, (int(rng.integers(0, W)), int(rng.integers(0, H))), int(rng.integers(1, 4)), float(base - rng.uniform(30, 90)), -1)
    if rng.random() < 0.4:                           # streaks / cracks
        for _ in range(int(rng.integers(1, 5))):
            p0 = (int(rng.integers(0, W)), int(rng.integers(0, H))); p1 = (int(rng.integers(0, W)), int(rng.integers(0, H)))
            cv2.line(a, p0, p1, float(base + rng.uniform(-50, 50)), int(rng.integers(1, 4)))
    gy, gx = np.mgrid[0:H, 0:W].astype(np.float32)
    ang = rng.uniform(0, 2 * np.pi)
    a += rng.uniform(0, 60) * ((np.cos(ang) * gx / W + np.sin(ang) * gy / H) - 0.5)
    return a


def carve(canvas, m, x, y, rng, light, depth_k):
    h, w = m.shape
    pad = 6
    mm = np.zeros((h + 2 * pad, w + 2 * pad), np.float32); mm[pad:pad + h, pad:pad + w] = m
    d = cv2.GaussianBlur(mm, (0, 0), rng.uniform(0.8, 2.0))
    gx = cv2.Sobel(d, cv2.CV_32F, 1, 0, ksize=3); gy = cv2.Sobel(d, cv2.CV_32F, 0, 1, ksize=3)
    shade = (np.cos(light) * gx + np.sin(light) * gy) * depth_k * rng.uniform(15, 40)
    inner = -d * rng.uniform(20, 70)
    y0, x0 = y - pad, x - pad
    H, W = canvas.shape
    ya, xa = max(0, y0), max(0, x0); yb, xb = min(H, y0 + mm.shape[0]), min(W, x0 + mm.shape[1])
    canvas[ya:yb, xa:xb] += (shade + inner)[ya - y0:yb - y0, xa - x0:xb - x0]


def finish(a, rng):
    a = a + rng.normal(0, rng.uniform(1, 8), a.shape)
    if rng.random() < 0.5:
        a = cv2.GaussianBlur(a, (0, 0), rng.uniform(0.4, 1.3))
    im = Image.fromarray(a.clip(0, 255).astype(np.uint8))
    if rng.random() < 0.7:
        b = io.BytesIO(); im.save(b, 'JPEG', quality=int(rng.integers(35, 90))); b.seek(0); im = Image.open(b).convert('L')
    return im


def render_crop(path, rng):
    style = 'carved' if rng.random() < 0.7 else 'rubbing'
    h = int(rng.integers(40, 110))
    m = ink_mask(path, h, rng)
    if m is None:
        return None, style
    pad = int(h * rng.uniform(0.1, 0.35))
    H, W = h + 2 * pad, m.shape[1] + 2 * pad
    if style == 'carved':
        a = stone(H, W, rng); carve(a, m, pad, pad, rng, rng.uniform(0, 2 * np.pi), 1.0)
    else:                                            # inverted rubbing look: dark letters on mottled light ground
        a = stone(H, W, rng, base=rng.uniform(150, 230))
        a[pad:pad + m.shape[0], pad:pad + m.shape[1]] -= m * rng.uniform(70, 150)
        sp = rng.random((H, W)) < rng.uniform(0.0, 0.04); a[sp] = rng.uniform(40, 230)
    return finish(a, rng), style


def make_crops(n_per_class, seed=42):
    rng = np.random.default_rng(seed)
    items = clean_glyphs()
    by = {}
    for f, iast, fid in items:
        by.setdefault(fid, []).append((f, iast))
    d = OUT / 'crops'; d.mkdir(parents=True, exist_ok=True)
    rows = []
    for fid, lst in by.items():
        for k in range(n_per_class):
            f, iast = lst[k % len(lst)]
            im, style = render_crop(f, rng)
            if im is None:
                continue
            p = d / f'f{fid}_{k:03d}_{style}.png'; im.save(p)
            c, v, n = factorise(iast)
            rows.append(dict(path=str(p.relative_to(ROOT)), source_kind='synthetic', site='synthetic', split='train', label=iast,
                             cons=c, vowel=v, anus=n, style=style, glyph_source=str(f.relative_to(ROOT)), synthetic=1))
    return rows


def make_pages(n, seed=7):
    """Synthetic multi-line pages with exact glyph boxes, for the detector."""
    rng = np.random.default_rng(seed)
    items = clean_glyphs()
    d = OUT / 'pages'; d.mkdir(parents=True, exist_ok=True)
    meta = []
    for k in range(n):
        gh = int(rng.integers(24, 48))                  # detector trains at ~32 px glyph height
        W, H = int(rng.integers(512, 900)), int(rng.integers(384, 700))
        style = 'carved' if rng.random() < 0.75 else 'rubbing'
        a = stone(H, W, rng) if style == 'carved' else stone(H, W, rng, base=rng.uniform(150, 230))
        light = rng.uniform(0, 2 * np.pi); pitch = gh * rng.uniform(1.6, 2.6)
        y = int(rng.uniform(0.3, 1.0) * gh); boxes = []; li = 0
        curve = rng.uniform(-0.15, 0.15) * gh
        while y + gh * 1.3 < H:
            x = int(rng.uniform(0.2, 2.0) * gh); line = []
            while x + gh < W:
                f, iast, fid = items[int(rng.integers(0, len(items)))]
                m = ink_mask(f, int(gh * rng.uniform(0.75, 1.1)), rng)
                if m is None:
                    continue
                yy = int(y + curve * np.sin(np.pi * x / W) + rng.uniform(-0.06, 0.06) * gh)
                if x + m.shape[1] >= W or yy + m.shape[0] >= H:
                    break
                if style == 'carved':
                    carve(a, m, x, yy, rng, light, 1.0)
                else:
                    a[yy:yy + m.shape[0], x:x + m.shape[1]] -= m * rng.uniform(70, 150)
                line.append([x, yy, x + m.shape[1], yy + m.shape[0]])
                x += m.shape[1] + int(gh * rng.uniform(0.15, 0.5))
                if rng.random() < 0.08:
                    x += int(gh * rng.uniform(0.8, 2.0))   # word gap / damage
            if line:
                boxes.append(line); li += 1
            y += int(pitch)
        im = finish(a, rng); p = d / f'page_{k:04d}.png'; im.save(p)
        meta.append(dict(path=str(p.relative_to(ROOT)), glyph_h=gh, style=style, lines=boxes, synthetic=1))
    (d / 'pages.json').write_text(json.dumps(meta), encoding='utf-8')
    return meta


def main():
    ap = argparse.ArgumentParser(); sub = ap.add_subparsers(dest='cmd', required=True)
    c = sub.add_parser('crops'); c.add_argument('--n-per-class', type=int, default=40)
    p = sub.add_parser('pages'); p.add_argument('--n', type=int, default=400)
    a = ap.parse_args()
    if a.cmd == 'crops':
        rows = make_crops(a.n_per_class)
        with open(OUT / 'crops_manifest.csv', 'w', newline='', encoding='utf-8-sig') as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
        print(len(rows), 'synthetic crops')
    else:
        print(len(make_pages(a.n)), 'synthetic pages')


if __name__ == '__main__':
    main()
