"""Phase 7 TRAINING renders: per-akshara crops from rendered candidate words in the two training fonts.

    .venv\\Scripts\\python.exe -I -X utf8 src\\recognition\\word_ocr_training\\make_train_render.py --per-font 3

Words: every Phase 7 vocabulary candidate (datasets/word_ocr/vocab_scored.jsonl, a superset of the final list) whose aksharas fit
the recogniser label space. 8 % of words (stable hash) are VALIDATION words: their crops are only used for model
selection. Fonts: Noto Sans Brahmi (OFL) and Segoe UI Historic (Windows). Each render gets a random size, stroke weight,
shear, width, optional rotation, camera-like degradation and, sometimes, light-on-dark inversion.
The clear-image TEST set is made by a different script (src/recognition/word_ocr_training/make_test_images.py) with other seeds and settings;
the unseen-font test uses Adinatha Tamil Brahmi, which is never rendered here.
"""
import sys, csv, json, argparse, zlib
from pathlib import Path

import numpy as np
import cv2

ROOT = Path(__file__).resolve().parents[3]
for p in (ROOT / 'src', ROOT / 'src' / 'recognition' / 'glyph_detector', ROOT / 'src' / 'recognition' / 'page_ocr', ROOT / 'src' / 'recognition' / 'inscription_ocr', ROOT / 'src' / 'recognition' / 'word_ocr_training'):
    sys.path.insert(0, str(p))
import render                                                   # noqa: E402
from labels7 import factorise7                              # noqa: E402

OUT = ROOT / 'datasets/word_ocr' / 'train_render'
FONTS = {'noto': render.FONT_TRAIN, 'segoe': render.FONT_TEST}


def word_aksharas(brahmi):
    L = render.aksharas_of(brahmi)
    return [x for line in L for x in line if x[0] is not None]


def is_val(word):
    return zlib.crc32(word.encode('utf-8')) % 100 < 8


def rotate(img, boxes, deg):
    H, W = img.shape
    M = cv2.getRotationMatrix2D((W / 2, H / 2), deg, 1.0)
    c, s = abs(M[0, 0]), abs(M[0, 1]); nW, nH = int(H * s + W * c), int(H * c + W * s)
    M[0, 2] += nW / 2 - W / 2; M[1, 2] += nH / 2 - H / 2
    out = cv2.warpAffine(img, M, (nW, nH), borderValue=255)
    nb = []
    for b in boxes:
        pts = np.array([[b[0], b[1], 1], [b[2], b[1], 1], [b[0], b[3], 1], [b[2], b[3], 1]], np.float32) @ M.T
        nb.append([int(pts[:, 0].min()), int(pts[:, 1].min()), int(np.ceil(pts[:, 0].max())), int(np.ceil(pts[:, 1].max()))])
    return out, nb


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--per-font', type=int, default=3); ap.add_argument('--seed', type=int, default=707)
    a = ap.parse_args()
    from synth_clusters import style                            # torch-importing module: load only here
    render._qt(); rng = np.random.default_rng(a.seed); (OUT / 'crops').mkdir(parents=True, exist_ok=True)
    words = sorted({json.loads(l)['brahmi'] for l in open(ROOT / 'datasets/word_ocr' / 'vocab_scored.jsonl', encoding='utf-8')})
    rows, n_words, skipped = [], 0, 0
    for wi, w in enumerate(words):
        aks = word_aksharas(w)
        if not aks or any(factorise7(i) is None for _, i in aks):
            skipped += 1; continue
        n_words += 1; split = 'validation' if is_val(w) else 'train'
        for fk, fp in FONTS.items():
            for k in range(a.per_font):
                px = int(rng.integers(30, 110))
                g, boxes = render.render_line([b for b, _ in aks], fp, px=px)
                g, M = style(g, rng)
                boxes = [None if b is None else [int(min(M[0, 0] * b[0] + M[0, 1] * b[1] + M[0, 2], M[0, 0] * b[0] + M[0, 1] * b[3] + M[0, 2])), b[1],
                                                 int(max(M[0, 0] * b[2] + M[0, 1] * b[1] + M[0, 2], M[0, 0] * b[2] + M[0, 1] * b[3] + M[0, 2])) + 1, b[3]] for b in boxes]
                keep = [(b, i) for b, (_, i) in zip(boxes, aks) if b is not None]
                if rng.random() < 0.5:
                    g, nb = rotate(g, [b for b, _ in keep], float(rng.uniform(-12, 12)))
                    keep = [(b2, i) for b2, (_, i) in zip(nb, keep)]
                img, Mp = render.photo_like(g, rng, strength=float(rng.uniform(0, 1.2)))
                if rng.random() < 0.12:
                    img = 255 - img                      # light text on a dark background (screens, signs)
                for j, (b, iast) in enumerate(keep):
                    b = render.map_box(b, Mp)
                    w_, h_ = b[2] - b[0], b[3] - b[1]
                    pw, ph = w_ * rng.uniform(0.04, 0.2), h_ * rng.uniform(0.04, 0.2)
                    x0, y0 = int(max(0, b[0] - pw)), int(max(0, b[1] - ph)); x1, y1 = int(min(img.shape[1], b[2] + pw)), int(min(img.shape[0], b[3] + ph))
                    crop = img[y0:y1, x0:x1]
                    if crop.size == 0 or crop.shape[0] < 6 or crop.shape[1] < 4:
                        continue
                    if np.mean(crop) < 110:                 # recogniser input: dark glyph on light ground
                        crop = 255 - crop
                    p = OUT / 'crops' / f'w{wi:05d}_{fk}{k}_{j:02d}.png'; cv2.imwrite(str(p), crop)
                    f = factorise7(iast)
                    rows.append(dict(path=str(p.relative_to(ROOT)), source_kind='render_p7', site=fk, split=split, label=iast,
                                     cons=f[0], sub=f[1], vowel=f[2], anus=1 if f[3] else 0, label_status='rendered (exact)',
                                     alignment_confidence='', synthetic=1, provenance=f'{fk} render of candidate word {w}'))
        if wi % 500 == 0:
            print(wi, len(rows), flush=True)
    with open(OUT / 'manifest.csv', 'w', newline='', encoding='utf-8') as fh:
        wr = csv.DictWriter(fh, fieldnames=list(rows[0].keys())); wr.writeheader(); wr.writerows(rows)
    print('words', n_words, 'skipped (outside label space)', skipped, 'crops', len(rows),
          'val crops', sum(r['split'] == 'validation' for r in rows))


if __name__ == '__main__':
    main()
