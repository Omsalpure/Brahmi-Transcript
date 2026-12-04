"""Robustness set: controlled-test word images with ONE stress each (rotation, tilt, uneven light, low contrast, blur,
inverted). Source: tests/p7_images/print (every 10th image -> 300 words). Written to tests/p7_images/robust/.

    .venv\\Scripts\\python.exe -I -X utf8 src\\recognition\\word_ocr_training\\make_robust_set.py
"""
import csv
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[3]
SRC = ROOT / 'tests' / 'p7_images' / 'print'
OUT = ROOT / 'tests' / 'p7_images' / 'robust'
STRESS = ['rot90', 'rot180', 'rot270', 'tilt12', 'uneven_light', 'low_contrast', 'blur', 'inverted']


def apply(img, kind, rng):
    if kind == 'rot90':
        return cv2.rotate(img, cv2.ROTATE_90_CLOCKWISE)
    if kind == 'rot180':
        return cv2.rotate(img, cv2.ROTATE_180)
    if kind == 'rot270':
        return cv2.rotate(img, cv2.ROTATE_90_COUNTERCLOCKWISE)
    if kind == 'tilt12':
        H, W = img.shape; a = float(rng.choice([-12, 12]))
        M = cv2.getRotationMatrix2D((W / 2, H / 2), a, 1.0)
        c, s = abs(M[0, 0]), abs(M[0, 1]); nW, nH = int(H * s + W * c), int(H * c + W * s)
        M[0, 2] += nW / 2 - W / 2; M[1, 2] += nH / 2 - H / 2
        return cv2.warpAffine(img, M, (nW, nH), borderValue=int(np.median(img)))
    f = img.astype(np.float32)
    if kind == 'uneven_light':
        H, W = img.shape; yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        g = 0.35 + 0.65 * (xx / W)                          # dark on one side, bright on the other
        return np.clip(f * g, 0, 255).astype(np.uint8)
    if kind == 'low_contrast':
        m = f.mean(); return np.clip(m + (f - m) * 0.35, 0, 255).astype(np.uint8)
    if kind == 'blur':
        return cv2.GaussianBlur(img, (0, 0), 1.8)
    if kind == 'inverted':
        return 255 - img
    raise ValueError(kind)


def main():
    rng = np.random.default_rng(9006)
    rows = list(csv.DictReader(open(SRC / 'expected.csv', encoding='utf-8')))[::10]
    (OUT / 'img').mkdir(parents=True, exist_ok=True); out = []
    for k, r in enumerate(rows):
        kind = STRESS[k % len(STRESS)]
        img = apply(cv2.imread(str(SRC / r['file']), cv2.IMREAD_GRAYSCALE), kind, rng)
        fn = f'robust_{k:05d}.png'; cv2.imwrite(str(OUT / 'img' / fn), img)
        out.append(dict(r, file=f'img/{fn}', font=f"{r['font']}:{kind}"))
    with open(OUT / 'expected.csv', 'w', newline='', encoding='utf-8') as fh:
        w = csv.DictWriter(fh, fieldnames=list(out[0].keys())); w.writeheader(); w.writerows(out)
    print('robust', len(out))


if __name__ == '__main__':
    main()
