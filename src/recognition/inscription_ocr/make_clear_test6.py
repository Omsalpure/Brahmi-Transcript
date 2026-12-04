"""Phase 6 FRESH reserved clear-image test set (new texts and seeds; made before the Phase 6 model choice and not
used for tuning). Same rules as the Phase 5 set (tests/clear_p5, now a regression set).

Original notes:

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

OUT = ROOT / 'tests' / 'clear_p6'

PRINTED = [
    ('p6_ka', 'kavi', 70, 0.7), ('p6_go', 'gopa', 84, 0.5), ('p6_ravi', 'ravi', 64, 1.0), ('p6_meena', 'mīnā', 58, 0.9),
    ('p6_anand', 'ānaṃda', 66, 0.8), ('p6_prakash', 'prakāśa', 60, 1.1), ('p6_sumati', 'sumati', 52, 0.9), ('p6_devika', 'devikā', 74, 0.6),
    ('p6_lines', 'sāi salpure / rāhula / kiraṇa', 56, 0.8),
    ('p6_sentence', 'sabe pāṇā na hantaviyā / sabe sattā sukhitā hontu', 50, 0.9),
    ('p6_passage', 'iyaṃ dhaṃmalipī devānaṃpiyena piyadasinā lājinā likhāpitā / hida no kiṃci jīvaṃ ālabhitu pajohitaviye / '
                   'no pi ca samāje kaṭaviye bahukaṃ hi dosaṃ samājasa / dakhati devānaṃpiye piyadasi lājā', 44, 1.0),
    ('p6_tamil', 'muḻu paḷḷi', 64, 0.8),
]
HANDWRITTEN = [
    ('h6_nagasena', 'nāgasena', 0.9), ('h6_vasu', 'vasu', 0.8), ('h6_mana', 'mana', 1.0), ('h6_devadata', 'devadata', 0.7),
    ('h6_pita', 'pitā', 0.9), ('h6_lines', 'dhaṃma / saṃgha / devā', 0.8), ('h6_sentence', 'dhaṃmalipi saṃghe', 0.9),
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
        rng = np.random.default_rng(7000 + k)
        L = lines_of(text)
        page, boxes = render.compose_page([[(iast_to_brahmi(a) if a else None, a or ' ') for a in l] for l in L], render.FONT_TEST, px=px)
        img, M = render.photo_like(page, rng, strength=st)
        p = OUT / f'{iid}.jpg'; cv2.imwrite(str(p), img, [cv2.IMWRITE_JPEG_QUALITY, 90])
        items.append(dict(id=iid, kind='printed', font='Segoe UI Historic', text=text, lines=[[a for a in l if a] for l in L],
                          n_chars=len(''.join(iast_to_brahmi(a) for l in L for a in l if a)),
                          boxes=[[render.map_box(b, M) for b, _ in bl] for bl in boxes], path=str(p.relative_to(ROOT))))
    bank = render.glyph_bank('test')
    for k, (iid, text, st) in enumerate(HANDWRITTEN):
        rng = np.random.default_rng(8000 + k)
        L = lines_of(text)
        missing = [a for l in L for a in l if a and a not in bank]
        if missing:
            print(f'{iid}: skipped, no TEST-split glyph for {missing}'); continue
        page, boxes = render.compose_handwritten(L, bank, rng, h=int(rng.integers(50, 80)))
        img, M = render.photo_like(page, rng, strength=st)
        p = OUT / f'{iid}.jpg'; cv2.imwrite(str(p), img, [cv2.IMWRITE_JPEG_QUALITY, 90])
        items.append(dict(id=iid, kind='handwritten', font='Brahmi_cleaned TEST split glyphs', text=text,
                          lines=[[a for a in l if a] for l in L], n_chars=len(''.join(iast_to_brahmi(a) for l in L for a in l if a)),
                          boxes=[[render.map_box(b, M) for b, _ in bl] for bl in boxes], path=str(p.relative_to(ROOT))))
    for it in items:
        it['sha1'] = hashlib.sha1((ROOT / it['path']).read_bytes()).hexdigest()
    (OUT / 'clear_test.json').write_text(json.dumps(dict(frozen='before the Phase 6 model choice', items=items), indent=1, ensure_ascii=False),
                                        encoding='utf-8')
    print(len(items), 'images;', 'passage chars:', [it['n_chars'] for it in items if it['id'] == 'p_passage'])


if __name__ == '__main__':
    main()
