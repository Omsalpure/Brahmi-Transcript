"""Draft labels from real stone photos of TRAIN / VALIDATION sites only (never test sites).

    .venv\\Scripts\\python.exe -I -X utf8 src\\recognition\\glyph_detector\\photo_labels.py [--model baseline|<factor ckpt>] [--tag r0]

1. Manually verified crops: Lumbini line 1 boxes (mapping/lumbini_line1_manual_boxes.csv, marked by eye in Phase 2,
   not expert-checked) -> grey crops with the published akshara of each position. Status 'manual_box'.
2. Automatic crops: the Phase 3 classical OCR (work_h 256) on each photo, aligned to the site's published reading
   with align.py; confident / doubtful as for plates.
Output: datasets/glyph_detector/labels/<tag>/photo_<site>.json and datasets/glyph_detector/photo_crops/...
"""
import sys, json, csv, argparse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'src')); sys.path.insert(0, str(ROOT / 'src' / 'recognition' / 'glyph_detector'))
from PIL import Image
from sources import SITES, PHOTOS, OUT
import align
from brahmi_transcript import page_ocr as po


def manual_lumbini():
    photo = Image.open(ROOT / PHOTOS['lumbini'][0]).convert('L')
    d = OUT / 'photo_crops' / 'lumbini_manual'; d.mkdir(parents=True, exist_ok=True)
    rows = []
    for r in csv.DictReader(open(ROOT / 'data' / 'mapping' / 'lumbini_line1_manual_boxes.csv', encoding='utf-8-sig')):
        x0, y0, x1, y1 = (int(r[k]) for k in ('x0', 'y0', 'x1', 'y1'))
        pad = 10
        g = photo.crop((x0 - pad, y0 - pad, x1 + pad, y1 + pad)); p = d / f"pos_{int(r['position']):02d}.png"; g.save(p)
        rows.append(dict(plate='photo_lumbini', site='lumbini', group='validation', source_kind='photo', grey=str(p.relative_to(ROOT)),
                         mask=None, box=[x0, y0, x1, y1], label=r['published_aksara_iast'], status='manual_box',
                         alignment_confidence=1.0 if r['alignment'] == 'probable' else 0.5, visibility=r['visibility'],
                         reason='' if r['visibility'] == 'clear' else 'faint/worn position', label_source='published reading, '
                         'position marked by eye (Phase 2); not expert-checked'))
    return rows


def auto(site, emitter, tag):
    rows = []
    for k, f in enumerate(PHOTOS[site]):
        run = OUT / 'photos' / f'{site}_{k}'
        ocr = po.PageOCR(work_h=256)
        try:
            toks, diag = ocr.run(ROOT / f, save_dir=run)
        except po.OCRError as e:
            print(site, 'OCR failed:', e); continue
        lines = []
        for L in diag['lines']:
            items = []
            for g in L['glyphs']:
                if g['isolated_mark']:
                    continue
                stem = f"line{L['line']:02d}_g{g['index']:03d}"
                items.append(dict(box=g['box_photo_rotated'], mask=str((run / 'crops' / f'{stem}.png').relative_to(ROOT)),
                                  grey=str((run / 'crops' / f'{stem}_grey.png').relative_to(ROOT))))
            lines.append(items)
        meta = dict(plate=f'photo_{site}_{k}', site=site, group=SITES[site]['group'], lines=lines)
        rr = align.label_plate(meta, align.load_reference(site), emitter)
        for r in rr:
            r['source_kind'] = 'photo'
        rows += rr
    return rows


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    ap = argparse.ArgumentParser(); ap.add_argument('--model', default='baseline'); ap.add_argument('--tag', default='r0')
    a = ap.parse_args()
    emitter = align.BaselineEmitter() if a.model == 'baseline' else __import__('factor_model').FactorEmitter(ROOT / a.model)
    out = OUT / 'labels' / a.tag; out.mkdir(parents=True, exist_ok=True)
    man = manual_lumbini()
    (out / 'photo_lumbini_manual.json').write_text(json.dumps(man, indent=0, ensure_ascii=False), encoding='utf-8')
    for site in ('lumbini', 'nigali_sagar'):
        assert SITES[site]['group'] in ('train', 'validation')
        rows = auto(site, emitter, a.tag)
        (out / f'photo_{site}.json').write_text(json.dumps(rows, indent=0, ensure_ascii=False), encoding='utf-8')
        print(site, 'auto crops', len(rows), 'aligned', sum(r.get('label') is not None for r in rows),
              'confident', sum(r['status'] == 'confident' for r in rows))
    print('lumbini manual crops', len(man))


if __name__ == '__main__':
    main()
