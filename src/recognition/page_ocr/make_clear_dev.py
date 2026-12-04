"""DEVELOPMENT clear-image set (Noto font = training font, Brahmi_cleaned TRAIN split): used to tune Image-mode thresholds.
The held-out test set is made by make_clear_test.py with a different font and the TEST split.

Original notes of the test generator follow.

    .venv\\Scripts\\python.exe -I -X utf8 src\\recognition\\page_ocr\\make_clear_test.py

Printed images: font Segoe UI Historic (Windows system font; training uses Noto Sans Brahmi only).
Handwritten-style images: glyphs from data/Brahmi_cleaned TEST split (training uses the TRAIN split only).
Each image gets a camera-like degradation (paper tint, lighting gradient, slight perspective, blur, noise, JPEG).
These are rendered images, not camera photographs: a real phone photo of a printed or written name is still needed to
confirm the result (README_PHASE5.md, "Limits").
Output: tests/clear_p5/*.png|jpg and tests/clear_p5/clear_test.json (expected aksharas per line).
"""
import sys, json, hashlib
from pathlib import Path

import numpy as np
import cv2

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'src')); sys.path.insert(0, str(ROOT / 'src' / 'recognition' / 'page_ocr'))
import render                                     # noqa: E402
from brahmi_transcript.script import split_iast, iast_to_brahmi   # noqa: E402

OUT = ROOT / 'datasets/page_ocr' / 'clear_dev'

PRINTED = [
    ('d_naga', 'nāga', 70, 0.8), ('d_budha', 'budha', 60, 1.0), ('d_yasa', 'yasodhalā', 56, 0.9), ('d_tisa', 'tisa', 80, 0.6),
    ('d_line', 'iyaṃ dhaṃmalipī devānaṃpiyena / piyadasinā lājinā likhāpitā', 50, 0.9),
    ('d_passage', 'savata vijitasi devānaṃpiyasa piyadasine lājine / duve cikisā kaṭā manusacikisā ca pasucikisā ca / '
                  'osadhāni ca yāni manusopagāni ca pasopagāni ca', 44, 1.0),
]
HANDWRITTEN = [
    ('dh_naga', 'nāga', 0.8), ('dh_sumana', 'sumana', 0.9), ('dh_devadata', 'devadata', 0.7), ('dh_line', 'dhaṃmalipi / piyadasi', 1.0),
]


def lines_of(text):
    out = []
    for line in text.split('/'):
        L = []
        for w in line.split():
            if L:
                L.append(None)
            L.extend(split_iast(w))
        out.append(L)
    return out


def main():
    OUT.mkdir(parents=True, exist_ok=True); render._qt()
    items = []
    for k, (iid, text, px, st) in enumerate(PRINTED):
        rng = np.random.default_rng(5000 + k)
        L = lines_of(text)
        page, boxes = render.compose_page([[(iast_to_brahmi(a) if a else None, a or ' ') for a in l] for l in L], render.FONT_TRAIN, px=px)
        img, M = render.photo_like(page, rng, strength=st)
        p = OUT / f'{iid}.jpg'; cv2.imwrite(str(p), img, [cv2.IMWRITE_JPEG_QUALITY, 90])
        items.append(dict(id=iid, kind='printed', font='Noto Sans Brahmi', text=text, lines=[[a for a in l if a] for l in L],
                          n_chars=len(''.join(iast_to_brahmi(a) for l in L for a in l if a)),
                          boxes=[[render.map_box(b, M) for b, _ in bl] for bl in boxes], path=str(p.relative_to(ROOT))))
    bank = render.glyph_bank('train')
    for k, (iid, text, st) in enumerate(HANDWRITTEN):
        rng = np.random.default_rng(6000 + k)
        L = lines_of(text)
        missing = [a for l in L for a in l if a and a not in bank]
        if missing:
            raise SystemExit(f'{iid}: no TEST-split glyph for {missing}')
        page, boxes = render.compose_handwritten(L, bank, rng, h=int(rng.integers(50, 80)))
        img, M = render.photo_like(page, rng, strength=st)
        p = OUT / f'{iid}.jpg'; cv2.imwrite(str(p), img, [cv2.IMWRITE_JPEG_QUALITY, 90])
        items.append(dict(id=iid, kind='handwritten', font='Brahmi_cleaned TRAIN split glyphs', text=text,
                          lines=[[a for a in l if a] for l in L], n_chars=len(''.join(iast_to_brahmi(a) for l in L for a in l if a)),
                          boxes=[[render.map_box(b, M) for b, _ in bl] for bl in boxes], path=str(p.relative_to(ROOT))))
    for it in items:
        it['sha1'] = hashlib.sha1((ROOT / it['path']).read_bytes()).hexdigest()
    (OUT / 'clear_dev.json').write_text(json.dumps(dict(role='development', items=items), indent=1, ensure_ascii=False),
                                        encoding='utf-8')
    print(len(items), 'images;', 'passage chars:', [it['n_chars'] for it in items if it['id'] == 'p_passage'])


if __name__ == '__main__':
    main()
