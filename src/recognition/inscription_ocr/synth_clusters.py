"""Phase 6b synthetic TRAINING crops: rendered conjunct aksharas and style-varied single aksharas (Noto Sans Brahmi).

    .venv\\Scripts\\python.exe -I -X utf8 src\\recognition\\inscription_ocr\\synth_clusters.py --per-class 6

Style variation (stroke weight by dilation/erosion, horizontal shear, width scaling, contrast) is applied so the model
does not learn one font's exact shapes (Phase 6 confused ha/pha and ja/ṅa in an unseen font). All rows are marked
synthetic_print with 'sub' (subjoined consonant) labels. The held-out clear sets use another font (Segoe UI Historic).
"""
import sys, csv, argparse
from pathlib import Path

import numpy as np
import cv2

ROOT = Path(__file__).resolve().parents[3]
for p in (ROOT / 'src', ROOT / 'src' / 'recognition' / 'glyph_detector', ROOT / 'src' / 'recognition' / 'page_ocr', ROOT / 'src' / 'recognition' / 'inscription_ocr'):
    sys.path.insert(0, str(p))
import render                                                   # noqa: E402
from clusters import COMMON_CLUSTERS, factorise2, compose2, SUB  # noqa: E402
from factor_model import CONS_V, VOWELS                         # noqa: E402
from brahmi_transcript.script import iast_to_brahmi              # noqa: E402

OUT = ROOT / 'datasets/inscription_ocr' / 'synthetic_clusters'


def style(g, rng):
    """g: grey uint8, dark text on light. Random stroke weight, shear and width."""
    inv = 255 - g
    k = int(rng.integers(-1, 3))
    if k > 0:
        inv = cv2.dilate(inv, np.ones((k + 1, k + 1), np.uint8))
    elif k < 0:
        inv = cv2.erode(inv, np.ones((2, 2), np.uint8))
    H, W = inv.shape
    sh = rng.uniform(-0.25, 0.25); sx = rng.uniform(0.8, 1.25)
    M = np.float32([[sx, sh, -sh * H / 2], [0, 1, 0]])
    inv = cv2.warpAffine(inv, M, (int(W * sx) + 4, H), borderValue=0)
    return 255 - inv, M


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--per-class', type=int, default=6); ap.add_argument('--single-per-class', type=int, default=3)
    a = ap.parse_args()
    render._qt(); rng = np.random.default_rng(23); (OUT / 'crops').mkdir(parents=True, exist_ok=True)
    classes = []
    for cl in COMMON_CLUSTERS:
        for v in ('a', 'ā', 'i', 'u', 'e', 'o'):
            classes.append(cl + v)
    singles = [compose2(c, 'none', v, n) for c in CONS_V for v in VOWELS for n in (0, 1) if not (c == 'V' and False)]
    rows = []
    neigh = [compose2(c, 'none', v, 0) for c in CONS_V if c != 'V' for v in ('a', 'i', 'u', 'e')]
    for ci, (a_, reps) in enumerate([(x, a.per_class) for x in classes] + [(x, a.single_per_class) for x in singles]):
        f = factorise2(a_)
        if f is None:
            continue
        for k in range(reps):
            px = int(rng.integers(36, 90))
            seq = [neigh[int(rng.integers(0, len(neigh)))], a_, neigh[int(rng.integers(0, len(neigh)))]]
            g, boxes = render.render_line([iast_to_brahmi(x) for x in seq], render.FONT_TRAIN, px=px)
            b = boxes[1]
            if b is None:
                continue
            g, M = style(g, rng)
            p0 = M @ np.array([b[0], b[1], 1.0]); p1 = M @ np.array([b[2], b[3], 1.0]); p2 = M @ np.array([b[0], b[3], 1.0]); p3 = M @ np.array([b[2], b[1], 1.0])
            xs = [p0[0], p1[0], p2[0], p3[0]]
            b = [int(min(xs)), b[1], int(max(xs)) + 1, b[3]]
            img, Mp = render.photo_like(g, rng, strength=float(rng.uniform(0, 1.0)))
            b = render.map_box(b, Mp)
            w, h = b[2] - b[0], b[3] - b[1]
            pw, ph = w * rng.uniform(0.02, 0.22), h * rng.uniform(0.02, 0.22)
            x0, y0 = int(max(0, b[0] - pw)), int(max(0, b[1] - ph)); x1, y1 = int(min(img.shape[1], b[2] + pw)), int(min(img.shape[0], b[3] + ph))
            crop = img[y0:y1, x0:x1]
            if crop.size == 0:
                continue
            p = OUT / 'crops' / f'c{ci:04d}_{k:02d}.png'; cv2.imwrite(str(p), crop)
            rows.append(dict(path=str(p.relative_to(ROOT)), source_kind='synthetic_print', site='synthetic', split='train', label=a_,
                             cons=f[0], sub=f[1], vowel=f[2], anus=f[3], label_status='rendered (exact)', alignment_confidence='', synthetic=1,
                             provenance='Noto Sans Brahmi render + style variation + photo-like degradation'))
        if ci % 100 == 0:
            print(ci, a_, flush=True)
    with open(OUT / 'manifest.csv', 'w', newline='', encoding='utf-8') as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
    print('crops', len(rows), 'cluster classes', len(classes))


if __name__ == '__main__':
    main()
