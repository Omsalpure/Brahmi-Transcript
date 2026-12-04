"""Held-out CLEAR-IMAGE test set (frozen before any Phase 5 training; never used for training or tuning).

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

OUT = ROOT / 'tests' / 'clear_p5'

PRINTED = [   # id, text (IAST, '/' = new line), px, degradation strength
    ('p_rama', 'rāma', 80, 0.6), ('p_sita', 'sītā', 64, 1.0), ('p_kunala', 'kuṇāla', 72, 0.8),
    ('p_asoka', 'asoka', 56, 1.1), ('p_mahinda', 'mahiṃda', 90, 0.5), ('p_gotami', 'gotamī', 48, 0.9),
    ('p_vasudeva', 'vasudeva', 70, 1.2), ('p_nagasena', 'nāgasena', 60, 0.7), ('p_upagupta', 'upagupta', 66, 0.9),
    ('p_kaludayi', 'kāludāyī', 52, 1.0),
    ('p_royal', 'devānaṃpiye piyadasi lājā / hevaṃ āhā', 58, 0.8),
    ('p_dhamma', 'dhaṃmalipi likhāpitā', 62, 1.0),
    ('p_passage', 'devānaṃpiye piyadasi lājā hevaṃ āhā / dhaṃme sādhu kiyaṃ cu dhaṃme ti / apāsinave bahu kayāne dayā dāne / '
                  'sace socaye mādave sādhave ca / hevaṃ janasa hitasukhāye', 46, 0.9),
]
HANDWRITTEN = [
    ('h_asoka', 'asoka', 0.6), ('h_piyadasi', 'piyadasi', 0.8), ('h_kunala', 'kunāla', 1.0), ('h_vasudeva', 'vasudeva', 0.7),
    ('h_sutasoma', 'sutasoma', 0.9), ('h_nagasena', 'nāgasena', 0.6), ('h_dhammalipi', 'dhaṃmalipi', 1.0),
    ('h_devanampiya', 'devānaṃpiya / piyadasi', 0.8), ('h_two', 'dhaṃma', 0.7), ('h_phrase', 'dhaṃmalipi saṃgha / devānaṃpiyena', 1.0),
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
        rng = np.random.default_rng(1000 + k)
        L = lines_of(text)
        page, boxes = render.compose_page([[(iast_to_brahmi(a) if a else None, a or ' ') for a in l] for l in L], render.FONT_TEST, px=px)
        img, M = render.photo_like(page, rng, strength=st)
        p = OUT / f'{iid}.jpg'; cv2.imwrite(str(p), img, [cv2.IMWRITE_JPEG_QUALITY, 90])
        items.append(dict(id=iid, kind='printed', font='Segoe UI Historic', text=text, lines=[[a for a in l if a] for l in L],
                          n_chars=len(''.join(iast_to_brahmi(a) for l in L for a in l if a)),
                          boxes=[[render.map_box(b, M) for b, _ in bl] for bl in boxes], path=str(p.relative_to(ROOT))))
    bank = render.glyph_bank('test')
    for k, (iid, text, st) in enumerate(HANDWRITTEN):
        rng = np.random.default_rng(2000 + k)
        L = lines_of(text)
        missing = [a for l in L for a in l if a and a not in bank]
        if missing:
            raise SystemExit(f'{iid}: no TEST-split glyph for {missing}')
        page, boxes = render.compose_handwritten(L, bank, rng, h=int(rng.integers(50, 80)))
        img, M = render.photo_like(page, rng, strength=st)
        p = OUT / f'{iid}.jpg'; cv2.imwrite(str(p), img, [cv2.IMWRITE_JPEG_QUALITY, 90])
        items.append(dict(id=iid, kind='handwritten', font='Brahmi_cleaned TEST split glyphs', text=text,
                          lines=[[a for a in l if a] for l in L], n_chars=len(''.join(iast_to_brahmi(a) for l in L for a in l if a)),
                          boxes=[[render.map_box(b, M) for b, _ in bl] for bl in boxes], path=str(p.relative_to(ROOT))))
    for it in items:
        it['sha1'] = hashlib.sha1((ROOT / it['path']).read_bytes()).hexdigest()
    (OUT / 'clear_test.json').write_text(json.dumps(dict(frozen='before Phase 5 training', items=items), indent=1, ensure_ascii=False),
                                        encoding='utf-8')
    print(len(items), 'images;', 'passage chars:', [it['n_chars'] for it in items if it['id'] == 'p_passage'])


if __name__ == '__main__':
    main()
