"""Hultzsch plates -> images -> glyph candidates in reading order (classical detector, inverted rubbings).

    .venv\\Scripts\\python.exe -I -X utf8 src\\recognition\\glyph_detector\\plates.py [--sites s1 s2 ...]

For each plate page of a train/validation site:
  datasets/glyph_detector/plates/<site>_p<pdfpage>.png        native embedded image, grey, inverted (letters dark on light)
  datasets/glyph_detector/plates/<site>_p<pdfpage>.cands.json  candidates per detected line (box in plate pixels, mask crop path)
  datasets/glyph_detector/plates/crops/<site>_p<page>/...      mask crops (dark strokes on white) and grey crops
Test and reserved sites are never processed here.
"""
import sys, json, argparse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'src')); sys.path.insert(0, str(ROOT / 'src' / 'recognition' / 'glyph_detector'))
import numpy as np
import cv2
import pymupdf
from PIL import Image
from sources import SITES, CII_PDF, OUT
from brahmi_transcript import page_ocr as po
from recognizer import Recognizer

PL = OUT / 'plates'


def extract_plate(doc, idx):
    page = doc[idx]
    xref = max(page.get_images(full=True), key=lambda im: im[2] * im[3])[0]
    pix = pymupdf.Pixmap(doc, xref)
    if pix.n - pix.alpha > 1:
        pix = pymupdf.Pixmap(pymupdf.csGRAY, pix)
    a = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)[:, :, 0].copy()
    return a


def process(site, idx, doc, ocr):
    """Run the full classical OCR engine (orientation + scale search) on the inverted plate at work_h=128."""
    name = f'{site}_p{idx + 1}'
    a = extract_plate(doc, idx)
    inv = 255 - a                                     # rubbing: white letters on black -> dark letters
    png = PL / f'{name}.png'
    Image.fromarray(inv).save(png)
    run_dir = PL / 'runs' / name
    try:
        toks, diag = ocr.run(png, save_dir=run_dir)
    except po.OCRError as e:
        return dict(plate=name, error=str(e))
    lines = []
    for L in diag['lines']:
        items = []
        for g in L['glyphs']:
            if g['isolated_mark']:
                continue
            stem = f"line{L['line']:02d}_g{g['index']:03d}"
            items.append(dict(box_work=g['box_work'], box=g['box_photo_rotated'], top3=g['top3'], status=g['status'],
                              mask=str((run_dir / 'crops' / f'{stem}.png').relative_to(ROOT)),
                              grey=str((run_dir / 'crops' / f'{stem}_grey.png').relative_to(ROOT))))
        lines.append(items)
    meta = dict(plate=name, site=site, group=SITES[site]['group'], pdf_page=idx + 1, size=[int(a.shape[1]), int(a.shape[0])],
                rotation=diag['rotation_applied_degrees_clockwise'], glyph_h_px=diag['glyph_height_px'],
                work_scale=diag['working_scale'], n_lines=len(lines), n_cands=sum(len(L) for L in lines), lines=lines,
                source='Hultzsch 1925 plate (public-domain scan), PDF page %d' % (idx + 1))
    (PL / f'{name}.cands.json').write_text(json.dumps(meta, indent=1), encoding='utf-8')
    return {k: meta[k] for k in ('plate', 'rotation', 'glyph_h_px', 'n_lines', 'n_cands')}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--sites', nargs='*')
    a = ap.parse_args()
    PL.mkdir(parents=True, exist_ok=True)
    doc = pymupdf.open(CII_PDF)
    ocr = po.PageOCR(work_h=128)
    for site, v in SITES.items():
        if v['group'] not in ('train', 'validation') or (a.sites and site not in a.sites):
            continue
        for idx in v['plates']:
            if (PL / f'{site}_p{idx + 1}.cands.json').exists():
                continue
            print(process(site, idx, doc, ocr), flush=True)


if __name__ == '__main__':
    main()
