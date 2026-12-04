"""Phase 5 synthetic TRAINING data for clear images (printed / handwritten Brahmi photographed on paper or a screen),
and texture-only negative pages for the detector. Every item is marked synthetic in its manifest.

    .venv\\Scripts\\python.exe -I -X utf8 src\\recognition\\page_ocr\\synth_clear.py pages --n 500
    .venv\\Scripts\\python.exe -I -X utf8 src\\recognition\\page_ocr\\synth_clear.py negatives --n 200
    .venv\\Scripts\\python.exe -I -X utf8 src\\recognition\\page_ocr\\synth_clear.py crops --per-class 8

Sources (training only): Noto Sans Brahmi (OFL, sources/fonts_p5) and data/Brahmi_cleaned TRAIN split glyphs.
The held-out clear-image test set uses a different font (Segoe UI Historic) and the Brahmi_cleaned TEST split.
"""
import sys, json, csv, argparse
from pathlib import Path

import numpy as np
import cv2

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'src')); sys.path.insert(0, str(ROOT / 'src' / 'recognition' / 'page_ocr')); sys.path.insert(0, str(ROOT / 'src' / 'recognition' / 'glyph_detector'))
import render                                            # noqa: E402
from factor_model import CONS_V, VOWELS, compose, factorise   # noqa: E402
from synth import stone                                  # noqa: E402
from brahmi_transcript.script import iast_to_brahmi, split_iast   # noqa: E402

OUT = ROOT / 'datasets/page_ocr' / 'synthetic'


def vocab_words():
    """Training word list: lemmas of the stem lexicon (no test passages)."""
    rows = [l.split('\t') for l in open(ROOT / 'brahmi_transcript' / 'data' / 'prakrit_stems.tsv', encoding='utf-8')
            if l.strip() and not l.startswith('#')][1:]
    ws = [r[0] for r in rows if r[0] and all(factorise(a) for a in split_iast(r[0]))]
    return ws


def all_classes():
    out = []
    for c in CONS_V:
        for v in VOWELS:
            for n in (0, 1):
                if c == 'V' and v not in ('a', 'ā', 'i', 'ī', 'u', 'ū', 'e', 'o'):
                    continue
                out.append(compose(c, v, n))
    return out


def random_line(rng, words, classes, max_len):
    L = []
    while sum(1 for x in L if x) < max_len:
        if rng.random() < 0.6:
            w = split_iast(words[int(rng.integers(0, len(words)))])
        else:
            w = [classes[int(rng.integers(0, len(classes)))] for _ in range(int(rng.integers(1, 6)))]
        if L:
            L.append(None)
        L.extend(w)
    return L[:max_len + 3]


def page_printed(rng, words, classes):
    n_lines = int(rng.integers(1, 6)); px = int(rng.integers(36, 96))
    lines = [random_line(rng, words, classes, int(rng.integers(2, 16))) for _ in range(n_lines)]
    lines_aks = [[(iast_to_brahmi(a) if a else None, a or ' ') for a in L] for L in lines]
    page, boxes = render.compose_page(lines_aks, render.FONT_TRAIN, px=px, line_gap=rng.uniform(0.75, 1.3))
    return page, boxes


def page_hand(rng, bank, words):
    ok = set(bank)
    n_lines = int(rng.integers(1, 5)); h = int(rng.integers(40, 90)); lines = []
    for _ in range(n_lines):
        L = []
        while len(L) < int(rng.integers(2, 14)):
            if rng.random() < 0.5:
                w = [a for a in split_iast(words[int(rng.integers(0, len(words)))]) if a in ok]
            else:
                w = [list(ok)[int(rng.integers(0, len(ok)))] for _ in range(int(rng.integers(1, 5)))]
            if w:
                if L:
                    L.append(None)
                L.extend(w)
        lines.append(L)
    page, boxes = render.compose_handwritten(lines, bank, rng, h=h, gap=rng.uniform(0.08, 0.3), line_gap=rng.uniform(1.4, 2.2))
    return page, boxes


def make_pages(n, seed=11):
    rng = np.random.default_rng(seed); d = OUT / 'pages'; d.mkdir(parents=True, exist_ok=True)
    words, classes, bank = vocab_words(), all_classes(), render.glyph_bank('train')
    meta = []
    for k in range(n):
        style = 'printed' if rng.random() < 0.55 else 'handwritten'
        page, lines = page_printed(rng, words, classes) if style == 'printed' else page_hand(rng, bank, words)
        img, M = render.photo_like(page, rng, strength=float(rng.uniform(0, 1.2)))
        if rng.random() < 0.12:
            img = 255 - img                                 # light text on a dark surface
            style += '_inverted'
        L2 = [[render.map_box(b, M) for b, _ in L] for L in lines if L]
        gh = float(np.median([b[3] - b[1] for L in L2 for b in L]))
        p = d / f'clear_{k:04d}.png'; cv2.imwrite(str(p), img)
        meta.append(dict(path=str(p.relative_to(ROOT)), glyph_h=gh, style=style, synthetic=1,
                         lines=L2, labels=[[a for _, a in L] for L in lines if L]))
        if k % 50 == 0:
            print('page', k, style, img.shape, flush=True)
    (d / 'pages_clear.json').write_text(json.dumps(meta), encoding='utf-8')


def make_negatives(n, seed=13):
    """Texture-only pages (stone, paper, plaster): the detector must return no glyphs on them."""
    rng = np.random.default_rng(seed); d = OUT / 'negatives'; d.mkdir(parents=True, exist_ok=True); meta = []
    for k in range(n):
        H, W = int(rng.integers(300, 900)), int(rng.integers(300, 1200))
        a = stone(H, W, rng)
        if rng.random() < 0.5:                              # large-scale blotches and crevices like cave walls
            for _ in range(int(rng.integers(3, 30))):
                cv2.ellipse(a, (int(rng.integers(0, W)), int(rng.integers(0, H))),
                            (int(rng.integers(5, 80)), int(rng.integers(3, 40))), float(rng.uniform(0, 180)), 0, 360,
                            float(a.mean() + rng.uniform(-60, 60)), int(rng.choice([-1, 2, 4])))
            a = cv2.GaussianBlur(a, (0, 0), rng.uniform(0.5, 2.5))
        img = np.clip(a, 0, 255).astype(np.uint8)
        p = d / f'neg_{k:04d}.png'; cv2.imwrite(str(p), img)
        meta.append(dict(path=str(p.relative_to(ROOT)), glyph_h=float(rng.uniform(20, 80)), style='negative_texture', synthetic=1, lines=[]))
    (d / 'negatives.json').write_text(json.dumps(meta), encoding='utf-8')


def make_crops(per_class, seed=17):
    rng = np.random.default_rng(seed); d = OUT / 'crops'; d.mkdir(parents=True, exist_ok=True)
    classes = all_classes(); rows = []
    for ci, a in enumerate(classes):
        for k in range(per_class):
            px = int(rng.integers(36, 90))
            left = [classes[int(rng.integers(0, len(classes)))]]; right = [classes[int(rng.integers(0, len(classes)))]]
            seq = left + [a] + right
            g, boxes = render.render_line([iast_to_brahmi(x) for x in seq], render.FONT_TRAIN, px=px)
            b = boxes[1]
            if b is None:
                continue
            img, M = render.photo_like(g, rng, strength=float(rng.uniform(0, 1.0)))
            b = render.map_box(b, M)
            w, h = b[2] - b[0], b[3] - b[1]
            pw, ph = w * rng.uniform(0.02, 0.25), h * rng.uniform(0.02, 0.25)
            x0, y0 = int(max(0, b[0] - pw + rng.normal(0, 0.04 * w))), int(max(0, b[1] - ph + rng.normal(0, 0.04 * h)))
            x1, y1 = int(min(img.shape[1], b[2] + pw)), int(min(img.shape[0], b[3] + ph))
            crop = img[y0:y1, x0:x1]
            if crop.size == 0:
                continue
            if rng.random() < 0.1:
                crop = 255 - crop
            p = d / f'p_{ci:03d}_{k:02d}.png'; cv2.imwrite(str(p), crop)
            c, v, nn_ = factorise(a)
            rows.append(dict(path=str(p.relative_to(ROOT)), source_kind='synthetic_print', site='synthetic', split='train', label=a,
                             cons=c, vowel=v, anus=nn_, label_status='rendered (exact)', alignment_confidence='', synthetic=1,
                             provenance='Noto Sans Brahmi render + photo-like degradation'))
        if ci % 50 == 0:
            print('class', ci, a, flush=True)
    with open(OUT / 'crops_print_manifest.csv', 'w', newline='', encoding='utf-8') as f:
        wr = csv.DictWriter(f, fieldnames=list(rows[0].keys())); wr.writeheader(); wr.writerows(rows)
    print('crops', len(rows))


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('what', choices=['pages', 'negatives', 'crops'])
    ap.add_argument('--n', type=int, default=500); ap.add_argument('--per-class', type=int, default=8)
    a = ap.parse_args()
    render._qt()
    {'pages': lambda: make_pages(a.n), 'negatives': lambda: make_negatives(a.n), 'crops': lambda: make_crops(a.per_class)}[a.what]()


if __name__ == '__main__':
    main()
