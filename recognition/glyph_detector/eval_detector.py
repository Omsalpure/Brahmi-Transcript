"""Detector evaluation on the VALIDATION site (Lumbini photo): classical (Phase 3) vs learned detector variants.

    .venv\\Scripts\\python.exe -I -X utf8 src\\recognition\\glyph_detector\\eval_detector.py --detectors models\\glyph_detector\\detector_a\\last.pt ... [--out datasets\glyph_detector\\eval\\detector_val.json]

Metrics:
  * line recall: reference line bands (tests/line_bands.json) matched by a detected line's median y
  * glyph localisation on line 1: precision / recall / F1 of detected boxes vs the 23 manual boxes
    (match = detected box centre inside a manual box and IoU >= 0.3; one-to-one, greedy by IoU)
  * glyph count per line vs reference akshara count
"""
import sys, json, csv, argparse, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'src')); sys.path.insert(0, str(ROOT / 'src' / 'recognition' / 'glyph_detector'))
import numpy as np
import cv2
from PIL import Image

PHOTO = 'photos/lumbini_commons/Lumbini_inscription_(complete).jpg'


def iou(a, b):
    ix = max(0, min(a[2], b[2]) - max(a[0], b[0])); iy = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    i = ix * iy
    return i / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - i + 1e-9)


def glyph_prf(det_boxes, gt_boxes):
    pairs = sorted(((iou(d, g), i, j) for i, d in enumerate(det_boxes) for j, g in enumerate(gt_boxes)
                    if g[0] <= (d[0] + d[2]) / 2 <= g[2] and g[1] <= (d[1] + d[3]) / 2 <= g[3]), reverse=True)
    used_d, used_g = set(), set()
    for v, i, j in pairs:
        if v >= 0.3 and i not in used_d and j not in used_g:
            used_d.add(i); used_g.add(j)
    tp = len(used_g)
    p = tp / max(1, len(det_boxes)); r = tp / max(1, len(gt_boxes))
    return dict(tp=tp, detected_in_line1_region=len(det_boxes), reference=len(gt_boxes), precision=round(p, 3), recall=round(r, 3),
                f1=round(2 * p * r / max(1e-9, p + r), 3))


def evaluate(lines_boxes, bands, gt):
    ys = [float(np.median([(b[1] + b[3]) / 2 for b in L])) for L in lines_boxes if L]
    found = [any(b['y0'] <= y <= b['y1'] for y in ys) for b in bands]
    l1 = bands[0]
    det_l1 = [b for L in lines_boxes for b in L if l1['y0'] <= (b[1] + b[3]) / 2 <= l1['y1']]
    return dict(lines_detected=len(ys), line_recall=round(sum(found) / len(bands), 3), lines_matched=sum(found),
                lines_outside_reference=sum(1 for y in ys if not any(b['y0'] <= y <= b['y1'] for b in bands)),
                glyphs_line1=glyph_prf(det_l1, gt), glyphs_per_line=[len(L) for L in lines_boxes])


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    ap = argparse.ArgumentParser(); ap.add_argument('--detectors', nargs='*', default=[]); ap.add_argument('--out', default='datasets/glyph_detector/eval/detector_val.json')
    a = ap.parse_args()
    bands = json.loads((ROOT / 'tests' / 'line_bands.json').read_text(encoding='utf-8'))[PHOTO]
    gt = [[int(r[k]) for k in ('x0', 'y0', 'x1', 'y1')] for r in csv.DictReader(open(ROOT / 'data' / 'mapping' / 'lumbini_line1_manual_boxes.csv', encoding='utf-8-sig'))]
    res = {}
    # classical (Phase 3 engine)
    from brahmi_transcript.page_ocr import PageOCR
    t = time.perf_counter(); toks, d = PageOCR().run(ROOT / PHOTO)
    L = [[g['box_photo_rotated'] for g in l['glyphs'] if not g['isolated_mark']] for l in d['lines']]
    res['classical_phase3'] = dict(evaluate(L, bands, gt), seconds=round(time.perf_counter() - t, 1))
    print('classical_phase3', json.dumps(res['classical_phase3']))
    from detector import Detector
    g0 = np.asarray(Image.open(ROOT / PHOTO).convert('L'))
    for ck in a.detectors:
        det = Detector(ROOT / ck)
        t = time.perf_counter()
        best = None
        short = min(g0.shape); h = max(12.0, short / 60)
        while h <= short / 2.5:
            dd = det.detect_at(g0, h)
            if dd is not None and (best is None or dd['score'] > best['score']):
                best = dd
            h *= 1.25
        lines = det.lines(best) if best else []
        s = best['scale'] if best else 1
        L = [[[b['x0'] / s, b['y0'] / s, b['x1'] / s, b['y1'] / s] for b in line] for line in lines]
        res[ck] = dict(evaluate(L, bands, gt), glyph_h=round(best['glyph_h'], 1) if best else None, seconds=round(time.perf_counter() - t, 1))
        print(ck, json.dumps(res[ck]))
    p = ROOT / a.out; p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(res, indent=1), encoding='utf-8')


if __name__ == '__main__':
    main()
