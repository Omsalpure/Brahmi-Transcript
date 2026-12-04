"""Phase 2 step 4: compare an automatic photo_pipeline run with manually marked reference positions.

    .venv\\Scripts\\python.exe -I src\\recognition\\photo_preprocessing\\compare_line.py --run results\\<run> [--manual mapping\\lumbini_line1_manual_boxes.csv]

Runs AFTER photo_pipeline.py, which never sees the published text. This script:
  1. Segmentation: assigns each automatic box to the manual position that contains its centre (else 'extra'),
     then classifies each manual position as ok / split / merged / partial / missed.
  2. Recognition on automatic boxes: predicted folder vs the PROPOSED folder for that position (mapping CSV).
     'agrees with proposal' is NOT 'correct': the folder->character mappings are pending review.
  3. Manual-crop check: the CNN on the manually marked boxes (raw photo crop, and the same stroke mask as the
     pipeline cropped to the manual box). If a manual crop is recognised but the automatic one is not, the
     error is in segmentation; if both fail, it is recognition / domain gap.
Writes comparison.csv, comparison_summary.json, comparison_overlay.png and manual_crops/ into the run folder.
"""
import sys, json, csv, argparse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'src' / 'recognition' / 'glyph_baseline')); sys.path.insert(0, str(ROOT / 'src' / 'recognition' / 'photo_preprocessing'))
import numpy as np
import cv2
from PIL import Image, ImageDraw
from recognizer import Recognizer
import photo_pipeline as pp


def read_csv(p):
    with open(p, encoding='utf-8-sig') as f:
        return list(csv.DictReader(f))


def iou(a, b):
    ix = max(0, min(a[2], b[2]) - max(a[0], b[0])); iy = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    return inter / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter)


def main():
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    ap = argparse.ArgumentParser()
    ap.add_argument('--run', required=True)
    ap.add_argument('--manual', default=str(ROOT / 'data' / 'mapping' / 'lumbini_line1_manual_boxes.csv'))
    ap.add_argument('--extra-artifacts', default=str(ROOT / 'models' / 'weighted_glyphs'),
                    help='second checkpoint also run on the manual crops (information only; not used for selection)')
    a = ap.parse_args()
    run_dir = Path(a.run)
    run = json.loads((run_dir / 'run.json').read_text())
    auto = read_csv(run_dir / 'predictions.csv')
    manual = read_csv(a.manual)
    mapping = {r['line_position']: r for r in read_csv(ROOT / 'data' / 'mapping' / 'lumbini_line1_mapping.csv')}
    for r in auto:
        r['box'] = tuple(int(r[k]) for k in ('x0', 'y0', 'x1', 'y1'))
    for m in manual:
        m['box'] = tuple(int(m[k]) for k in ('x0', 'y0', 'x1', 'y1'))

    # --- 1. assignment by box centre
    assigned = {m['position']: [] for m in manual}
    extra = []
    for r in auto:
        cx, cy = (r['box'][0] + r['box'][2]) / 2, (r['box'][1] + r['box'][3]) / 2
        hit = [m for m in manual if m['box'][0] <= cx < m['box'][2]]
        if hit:
            assigned[hit[0]['position']].append(r)
        else:
            extra.append(r)
    # merged: an automatic box covering >= 30% of the width of two or more manual positions
    def xcov(abox, mbox):
        return max(0, min(abox[2], mbox[2]) - max(abox[0], mbox[0])) / (mbox[2] - mbox[0])
    merged_auto = {r['position']: [m['position'] for m in manual if xcov(r['box'], m['box']) >= 0.30] for r in auto}

    # --- 3. manual crops through the same recognizer (+ stroke mask from the pipeline's own parameters)
    photo = Image.open(run['photo']).convert('RGB')
    lx0, ly0, lx1, ly1 = run['line_box']
    gray_roi = np.asarray(photo.crop((lx0, ly0, lx1, ly1)).convert('L'))
    mask, _ = pp.stroke_mask(gray_roi, run['params'])
    n, lab, st, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    rec = Recognizer(ROOT / 'models' / 'glyph_baseline')
    rec2 = Recognizer(a.extra_artifacts) if a.extra_artifacts and Path(a.extra_artifacts).exists() else None
    mdir = run_dir / 'manual_crops'; mdir.mkdir(exist_ok=True)

    rows = []
    for m in manual:
        pos = m['position']; mp = mapping[pos]; prop = mp['proposed_folder_id'] or ''
        A = [r for r in assigned[pos] if 'isolated_small_mark' not in r['seg_flags']]
        A_marks = [r for r in assigned[pos] if 'isolated_small_mark' in r['seg_flags']]
        best_iou = max([iou(r['box'], m['box']) for r in A], default=0.0)
        merged_with = sorted({p for r in A for p in merged_auto[r['position']] if p != pos}, key=int)
        if not A:
            seg = 'missed' + (f' ({len(A_marks)} isolated fragment(s) only)' if A_marks else '')
        elif merged_with:
            seg = f'merged with position(s) {",".join(merged_with)}'
        elif len(A) > 1 or A_marks:
            seg = f'split into {len(A) + len(A_marks)} boxes'
        elif best_iou < 0.5:
            seg = f'partial (IoU {best_iou:.2f})'
        else:
            seg = 'ok'
        main_auto = max(A, key=lambda r: iou(r['box'], m['box'])) if A else None
        auto_pred = main_auto['predicted_folder_id'] if main_auto else ''
        if not prop:
            rec_cmp = 'no dataset folder for this aksara (unsupported)'
        elif not main_auto:
            rec_cmp = 'no automatic box'
        else:
            rec_cmp = 'agrees with proposal' if auto_pred == prop else 'differs from proposal'

        # manual crops
        bx0, by0, bx1, by1 = m['box']
        raw = photo.crop(m['box']).convert('L')
        sub = lab[by0 - ly0:by1 - ly0, bx0 - lx0:bx1 - lx0]
        keep = [i for i in np.unique(sub) if i and st[i][4] >= run['params']['min_area']]
        mcrop = Image.fromarray(np.where(np.isin(sub, keep), 0, 255).astype(np.uint8))
        raw.save(mdir / f'pos_{int(pos):02d}_raw.png'); mcrop.save(mdir / f'pos_{int(pos):02d}_mask.png')
        pm, pr = rec.predict_pil(mcrop), rec.predict_pil(raw)
        fmt = lambda p: ' '.join(f'{f}:{s:.3f}' for f, s in p['top']) if p['top'] else 'UNREADABLE'
        t1 = lambda p: p['top'][0][0] if p['top'] else 'UNREADABLE'
        row = dict(position=pos, published_aksara=m['published_aksara_iast'], visibility=m['visibility'],
                   alignment=m['alignment'], manual_box=' '.join(map(str, m['box'])), proposed_folder=prop or '(none)',
                   mapping_status=mp['review_status'] or 'no folder', segmentation=seg,
                   auto_positions=' '.join(r['position'] for r in assigned[pos]),
                   auto_best_iou=round(best_iou, 3), auto_pred_folder=auto_pred,
                   auto_top3=(' '.join(f"{main_auto[f'top{j}_folder']}:{main_auto[f'top{j}_score']}" for j in (1, 2, 3)
                                       if main_auto.get(f'top{j}_folder')) if main_auto else ''),
                   auto_vs_proposal=rec_cmp,
                   manual_mask_top1=t1(pm), manual_mask_top3=fmt(pm),
                   manual_mask_vs_proposal=('n/a' if not prop else ('agrees' if t1(pm) == prop else 'differs')),
                   manual_raw_top1=t1(pr), manual_raw_top3=fmt(pr),
                   manual_raw_vs_proposal=('n/a' if not prop else ('agrees' if t1(pr) == prop else 'differs')))
        if rec2:
            p2 = rec2.predict_pil(mcrop)
            row['weighted_model_manual_mask_top1'] = t1(p2)
            row['weighted_model_auto_pred'] = (t1(rec2.predict_pil(Image.open(run_dir / main_auto['crop_mask'])))
                                               if main_auto else '')
        rows.append(row)

    with open(run_dir / 'comparison.csv', 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)

    cnt = lambda pred: sum(1 for r in rows if pred(r))
    clear = [r for r in rows if r['visibility'] == 'clear']
    summ = dict(
        run=str(run_dir), manual_positions=len(rows), automatic_boxes=len(auto),
        automatic_boxes_isolated_marks=sum('isolated_small_mark' in r['seg_flags'] for r in auto),
        extra_boxes_outside_all_manual_positions=[r['position'] for r in extra],
        segmentation=dict(ok=cnt(lambda r: r['segmentation'] == 'ok'),
                          split=cnt(lambda r: r['segmentation'].startswith('split')),
                          merged=cnt(lambda r: r['segmentation'].startswith('merged')),
                          partial=cnt(lambda r: r['segmentation'].startswith('partial')),
                          missed=cnt(lambda r: r['segmentation'].startswith('missed'))),
        recognition_auto=dict(agrees_with_proposal=cnt(lambda r: r['auto_vs_proposal'] == 'agrees with proposal'),
                              differs=cnt(lambda r: r['auto_vs_proposal'] == 'differs from proposal'),
                              no_box=cnt(lambda r: r['auto_vs_proposal'] == 'no automatic box'),
                              unsupported=cnt(lambda r: r['auto_vs_proposal'].startswith('no dataset folder'))),
        recognition_auto_on_ok_segments=dict(
            n=cnt(lambda r: r['segmentation'] == 'ok' and r['proposed_folder'] != '(none)'),
            agrees=cnt(lambda r: r['segmentation'] == 'ok' and r['auto_vs_proposal'] == 'agrees with proposal')),
        manual_mask_agrees=cnt(lambda r: r['manual_mask_vs_proposal'] == 'agrees'),
        manual_raw_agrees=cnt(lambda r: r['manual_raw_vs_proposal'] == 'agrees'),
        manual_mask_agrees_clear=sum(r['manual_mask_vs_proposal'] == 'agrees' for r in clear),
        clear_positions_with_folder=sum(r['proposed_folder'] != '(none)' for r in clear),
        positions_with_folder=cnt(lambda r: r['proposed_folder'] != '(none)'),
        weighted_model_manual_mask_agrees=(cnt(lambda r: r['proposed_folder'] != '(none)' and
                                               r.get('weighted_model_manual_mask_top1') == r['proposed_folder']) if rec2 else None),
        weighted_model_auto_agrees=(cnt(lambda r: r['proposed_folder'] != '(none)' and
                                        r.get('weighted_model_auto_pred') == r['proposed_folder']) if rec2 else None),
        note='Development example: this line was used to build and tune the pipeline, so these counts are not an '
             'unbiased estimate. "agrees" = matches the PROPOSED folder mapping (pending review), not verified truth.')
    (run_dir / 'comparison_summary.json').write_text(json.dumps(summ, indent=2))

    # overlay: manual (cyan, with published aksara) vs automatic (green ok / orange flagged)
    roi = photo.crop((lx0, ly0, lx1, ly1)); d = ImageDraw.Draw(roi)
    for r in auto:
        b = (r['box'][0] - lx0, r['box'][1] - ly0, r['box'][2] - lx0, r['box'][3] - ly0)
        d.rectangle(b, outline=(255, 160, 0) if r['seg_flags'] and any(t in r['seg_flags'] for t in ('wide', 'short', 'isolated'))
                    else (60, 255, 60), width=3)
    for m, r in zip(manual, rows):
        b = (m['box'][0] - lx0 - 4, m['box'][1] - ly0 - 4, m['box'][2] - lx0 + 4, m['box'][3] - ly0 + 4)
        d.rectangle(b, outline=(0, 230, 255), width=2)
        d.text((b[0] + 2, 2), f"{m['position']}", fill=(0, 230, 255), font=pp.font(26), stroke_width=2, stroke_fill=(0, 0, 0))
        d.text((b[0] + 2, roi.height - 64), m['published_aksara_iast'], fill=(255, 255, 255), font=pp.font(24), stroke_width=2, stroke_fill=(0, 0, 0))
        tag = {'ok': 'ok'}.get(r['segmentation'], r['segmentation'].split()[0])
        d.text((b[0] + 2, roi.height - 34), f"{tag}/{r['auto_pred_folder'] or '-'}", fill=(255, 255, 0), font=pp.font(20),
               stroke_width=2, stroke_fill=(0, 0, 0))
    roi.save(run_dir / 'comparison_overlay.png')

    print(json.dumps(summ, indent=2, ensure_ascii=False))
    print(f"\n{'pos':>3} {'aksara':6} {'vis':7} {'prop':>5} {'segmentation':34} {'auto':>5} {'manual-mask':>11} {'manual-raw':>10}")
    for r in rows:
        print(f"{r['position']:>3} {r['published_aksara']:6} {r['visibility']:7} {r['proposed_folder']:>5} {r['segmentation'][:34]:34} "
              f"{r['auto_pred_folder']:>5} {r['manual_mask_top1']:>11} {r['manual_raw_top1']:>10}")


if __name__ == '__main__':
    main()
