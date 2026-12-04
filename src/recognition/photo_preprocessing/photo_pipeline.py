"""Phase 2: real photo -> one text line -> glyph candidates (OpenCV) -> Phase 1 CNN folder predictions.

    .venv\\Scripts\\python.exe -I src\\recognition\\photo_preprocessing\\photo_pipeline.py --photo <image> [--line-box X0 Y0 X1 Y1] [--out results\\<name>]

* --line-box is the text-line region in photo pixel coordinates. It is a MANUAL input in Phase 2: line
  finding on a whole photo is not automated yet. Without it the whole photo is treated as one line, which
  only makes sense for a photo that is already cropped to a single line.
* Inside the region everything is automatic: illumination flattening, carved-stroke extraction (black-hat on
  a locally normalised image), connected components, grouping of stroke fragments into glyph candidates
  (small marks such as dots/vowel ticks are attached to the glyph they sit over), left-to-right ordering.
* Each candidate is recognised by the SAVED Phase 1 checkpoint (recognizer.Recognizer, same readability gate
  as predict.py) in two input variants:
    mask : the candidate's own extracted strokes, drawn dark-on-white (primary; closest to the training crops)
    raw  : the grey photo crop of the same box (secondary; shows the effect of the photo domain gap)
* Predictions come only from pixels. The published reading is NOT used here; compare_line.py compares the
  outputs with the reference afterwards. The number of boxes is never forced and nothing is filled in.

Outputs in --out: line_region_overlay.jpg, line_mask.png, boxes_overlay.png, crops/{raw,mask}/pos_XX.png,
contact_sheet.png, predictions.csv, candidates.json, run.json.
"""
import sys, json, csv, argparse, hashlib, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'src' / 'recognition' / 'glyph_baseline'))
import numpy as np
import cv2
from PIL import Image, ImageDraw, ImageFont
from recognizer import Recognizer, GATE_PARAMS

DEFAULTS = dict(
    smooth_sigma=2.5,      # px, light denoise before stroke extraction
    norm_sigma=60.0,       # px, local mean/std normalisation (removes the lighting gradient across the pillar)
    blackhat_kernel=41,    # px, > carved stroke width (~12-18 px here), < glyph size
    threshold=2.6,         # strong black-hat response (local standard deviations): seeds a stroke
    threshold_low=2.0,     # weak response kept only where connected to a strong seed (hysteresis; faint stroke parts)
    seed_min_px=30,        # a weak component needs at least this many strong pixels to be kept
    open_px=3,             # remove 1-2 px speckle from the strong mask
    open_low_px=5,         # stronger opening of the weak mask so texture does not bridge neighbouring glyphs
    close_px=11,           # bridge small breaks inside eroded grooves
    min_area=60,           # px; smaller components are dropped as speckle
    mark_max_frac=0.25,    # component with h and w < this * glyph height is a "small mark" (dot, vowel tick, or pit)
    mark_attach_frac=0.08, # a mark attaches to a glyph whose x-range (expanded by this * glyph height) contains it
    mark_vgap_frac=0.20,   # ... and whose main strokes are within this * glyph height vertically
    mark_min_attach_area=120,  # px; smaller specks are never attached (stone pits). NOTE: dots/pits >= this are indistinguishable by size
    dot_min_area=150,      # unattached marks at least this large stay as their own candidate (flagged), else dropped
    merge_overlap=0.30,    # merge big components whose x-overlap >= this * narrower width
    merge_gap=6,           # ... or whose horizontal gap <= this many px
    crop_pad=6,            # px padding around each box for the crops
)


def sha256(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def stroke_mask(gray, P):
    g = cv2.GaussianBlur(gray.astype(np.float32), (0, 0), P['smooth_sigma'])
    mu = cv2.GaussianBlur(g, (0, 0), P['norm_sigma'])
    sd = np.sqrt(np.maximum(cv2.GaussianBlur((g - mu) ** 2, (0, 0), P['norm_sigma']), 1.0))
    z = (g - mu) / sd
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (P['blackhat_kernel'],) * 2)
    bh = cv2.morphologyEx(z, cv2.MORPH_BLACKHAT, k)          # dark, thin structures = carved grooves (and pits)
    op = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (P['open_px'],) * 2)
    cl = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (P['close_px'],) * 2)
    strong = cv2.morphologyEx((bh > P['threshold']).astype(np.uint8), cv2.MORPH_OPEN, op)
    weak = cv2.morphologyEx((bh > P['threshold_low']).astype(np.uint8), cv2.MORPH_OPEN,
                            cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (P['open_low_px'],) * 2))
    n, lab = cv2.connectedComponents(weak, connectivity=8)
    seeds = np.bincount(lab[strong > 0].ravel(), minlength=n)
    keep = seeds >= P['seed_min_px']; keep[0] = False
    m = (keep[lab]).astype(np.uint8) * 255
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, cl)
    return m, bh


def text_band(m, comps):
    """Rows holding the main text: largest run where the row profile of sizeable components is >= 25% of max."""
    big = np.zeros_like(m)
    for c in comps:
        if c['area'] >= 400:
            big[c['labels_mask']] = 255
    prof = cv2.GaussianBlur((big > 0).sum(1).astype(np.float32).reshape(-1, 1), (1, 0), 5).ravel()
    on = prof >= 0.25 * prof.max()
    runs, s = [], None
    for i, v in enumerate(list(on) + [False]):
        if v and s is None: s = i
        if not v and s is not None: runs.append((s, i - 1)); s = None
    s, e = max(runs, key=lambda r: prof[r[0]:r[1] + 1].sum())
    return int(s), int(e)


def find_candidates(m, P):
    n, lab, st, cen = cv2.connectedComponentsWithStats(m, connectivity=8)
    comps = []
    for i in range(1, n):
        x, y, w, h, a = (int(v) for v in st[i])
        if a < P['min_area']:
            continue
        comps.append(dict(id=i, x0=x, y0=y, x1=x + w, y1=y + h, w=w, h=h, area=a, cx=float(cen[i][0]), cy=float(cen[i][1]),
                          labels_mask=(lab == i)))
    b0, b1 = text_band(m, comps)
    Hg = b1 - b0 + 1                                             # estimated glyph-body height (px)
    is_mark = lambda c: c['h'] < P['mark_max_frac'] * Hg and c['w'] < P['mark_max_frac'] * Hg
    core_ov = lambda c: max(0, min(c['y1'], b1) - max(c['y0'], b0)) / max(c['h'], 1)
    # big pieces must lie mostly in the core band; marks must sit within the band or just above/below it
    big = sorted([c for c in comps if not is_mark(c) and core_ov(c) >= 0.4], key=lambda c: c['x0'])
    marks = [c for c in comps if is_mark(c) and b0 - 0.25 * Hg <= c['cy'] <= b1 + 0.15 * Hg]
    inband = big + marks
    dropped_outside = [c for c in comps if c not in inband]

    groups = []                                                  # merge big fragments into glyph candidates
    for c in big:
        g = groups[-1] if groups else None
        if g is not None:
            ov = min(g['x1'], c['x1']) - max(g['x0'], c['x0'])
            narrow = min(g['x1'] - g['x0'], c['w'])
            if ov >= P['merge_overlap'] * narrow or (c['x0'] - g['x1']) <= P['merge_gap']:
                g['comps'].append(c); g['x0'] = min(g['x0'], c['x0']); g['x1'] = max(g['x1'], c['x1'])
                continue
        groups.append(dict(comps=[c], x0=c['x0'], x1=c['x1']))
    for g in groups:                                             # vertical extent of the MAIN strokes only
        g['by0'] = min(c['y0'] for c in g['comps']); g['by1'] = max(c['y1'] for c in g['comps'])
    dropped_marks, isolated = [], []
    for mk in sorted(marks, key=lambda c: c['cx']):
        pad = P['mark_attach_frac'] * Hg
        hits = []
        for g in groups:
            vgap = max(0, g['by0'] - mk['y1'], mk['y0'] - g['by1'])
            if g['x0'] - pad <= mk['cx'] <= g['x1'] + pad and vgap <= P['mark_vgap_frac'] * Hg:
                hgap = max(0, g['x0'] - mk['cx'], mk['cx'] - g['x1'])
                hits.append((hgap + vgap, g))
        if hits and mk['area'] >= P['mark_min_attach_area']:
            best = min(hits, key=lambda t: t[0])[1]
            best['comps'].append(mk); best.setdefault('marks', []).append(mk)
        elif mk['area'] >= P['dot_min_area'] and b0 <= mk['cy'] <= b1:
            isolated.append(dict(comps=[mk], x0=mk['x0'], x1=mk['x1'], isolated_mark=True))
        else:
            dropped_marks.append(mk)
    groups = sorted(groups + isolated, key=lambda g: (g['x0'] + g['x1']) / 2)
    widths = [g['x1'] - g['x0'] for g in groups if not g.get('isolated_mark')]
    wmed = float(np.median(widths)) if widths else 0.0
    out = []
    for g in groups:
        x0 = min(c['x0'] for c in g['comps']); x1 = max(c['x1'] for c in g['comps'])
        y0 = min(c['y0'] for c in g['comps']); y1 = max(c['y1'] for c in g['comps'])
        flags = []
        if g.get('isolated_mark'): flags.append('isolated_small_mark')
        if not g.get('isolated_mark') and (x1 - x0) > 1.6 * wmed: flags.append('wide:possible_merge')
        if not g.get('isolated_mark') and (y1 - y0) < 0.5 * Hg: flags.append('short:possible_fragment')
        if g.get('marks'): flags.append(f'{len(g["marks"])}_small_mark(s)_attached')
        out.append(dict(x0=x0, y0=y0, x1=x1, y1=y1, comp_ids=[c['id'] for c in g['comps']],
                        n_components=len(g['comps']), flags=flags))
    diag = dict(band_rows=[b0, b1], glyph_height_est=Hg, components_kept=len(comps), components_in_band=len(inband),
                components_outside_band_dropped=len(dropped_outside), marks_attached=sum(len(g.get('marks', [])) for g in groups),
                marks_isolated_kept=len(isolated), marks_dropped=len(dropped_marks), median_glyph_width=wmed)
    return out, lab, diag


def glyph_mask_crop(lab, cand, pad):
    H, W = lab.shape
    x0, y0 = max(0, cand['x0'] - pad), max(0, cand['y0'] - pad)
    x1, y1 = min(W, cand['x1'] + pad), min(H, cand['y1'] + pad)
    sub = np.isin(lab[y0:y1, x0:x1], cand['comp_ids'])
    return Image.fromarray(np.where(sub, 0, 255).astype(np.uint8)), (x0, y0, x1, y1)   # dark strokes on white


def load_folder_proposals():
    """Folder -> proposed reading from the Phase 1 mapping table (PROPOSED, pending review). Lookup by FOLDER only."""
    prop = {}
    with open(ROOT / 'data' / 'mapping' / 'lumbini_line1_mapping.csv', encoding='utf-8-sig') as f:
        for r in csv.DictReader(f):
            if r['proposed_folder_id']:
                prop[r['proposed_folder_id']] = (r['proposed_character_iast'], r['proposed_character_unicode'], r['review_status'])
    return prop


def font(sz):
    for name in ('arialbd.ttf', 'arial.ttf', 'segoeui.ttf'):
        try:
            return ImageFont.truetype(name, sz)
        except OSError:
            pass
    return ImageFont.load_default()


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument('--photo', required=True)
    ap.add_argument('--line-box', type=int, nargs=4, metavar=('X0', 'Y0', 'X1', 'Y1'),
                    help='text-line region in photo pixels (manual in Phase 2); default: whole photo')
    ap.add_argument('--out', help='results folder (default: results/<photo-stem>_<timestamp>)')
    ap.add_argument('--artifacts', default=str(ROOT / 'models' / 'glyph_baseline'))
    ap.add_argument('--line-label', default='', help='free text stored in run.json, e.g. "Lumbini line 1 (manual box)"')
    for k, v in DEFAULTS.items():
        ap.add_argument('--' + k.replace('_', '-'), type=type(v), default=v)
    a = ap.parse_args()
    P = {k: getattr(a, k) for k in DEFAULTS}
    photo = Path(a.photo)
    out = Path(a.out) if a.out else ROOT / 'results' / f'{photo.stem}_{datetime.datetime.now():%Y%m%d_%H%M%S}'
    if out.exists() and any(out.iterdir()):
        raise SystemExit(f'output folder exists and is not empty: {out} (choose a new --out)')
    (out / 'crops' / 'raw').mkdir(parents=True); (out / 'crops' / 'mask').mkdir(parents=True)

    img = Image.open(photo).convert('RGB')
    Wp, Hp = img.size
    x0, y0, x1, y1 = a.line_box if a.line_box else (0, 0, Wp, Hp)
    x0, y0, x1, y1 = max(0, x0), max(0, y0), min(Wp, x1), min(Hp, y1)
    region_src = 'manual --line-box' if a.line_box else 'whole photo (no --line-box given)'
    roi = img.crop((x0, y0, x1, y1))
    gray = np.asarray(roi.convert('L'))

    # 1. line-region overlay on the whole photo
    ov = img.copy(); d = ImageDraw.Draw(ov)
    d.rectangle((x0, y0, x1, y1), outline=(255, 40, 40), width=max(4, Wp // 400))
    d.text((x0 + 8, max(0, y0 - 70)), f'line region ({region_src}): x {x0}-{x1}, y {y0}-{y1}', fill=(255, 255, 0), font=font(max(20, Wp // 70)))
    ov.thumbnail((1600, 1600)); ov.save(out / 'line_region_overlay.jpg', quality=90)

    # 2. strokes + candidates
    m, _ = stroke_mask(gray, P)
    cands, lab, diag = find_candidates(m, P)
    cv2.imwrite(str(out / 'line_mask.png'), m)

    # 3. recognition
    rec = Recognizer(a.artifacts)
    prop = load_folder_proposals()
    rows = []
    for k, c in enumerate(cands, 1):
        mcrop, (cx0, cy0, cx1, cy1) = glyph_mask_crop(lab, c, P['crop_pad'])
        rcrop = roi.convert('L').crop((cx0, cy0, cx1, cy1))
        mcrop.save(out / 'crops' / 'mask' / f'pos_{k:02d}.png'); rcrop.save(out / 'crops' / 'raw' / f'pos_{k:02d}.png')
        rm, rr = rec.predict_pil(mcrop), rec.predict_pil(rcrop)
        row = dict(position=k, x0=c['x0'] + x0, y0=c['y0'] + y0, x1=c['x1'] + x0, y1=c['y1'] + y0,
                   width=c['x1'] - c['x0'], height=c['y1'] - c['y0'], n_components=c['n_components'],
                   seg_flags=';'.join(c['flags']), readability=rm['status'] + (f' ({rm["reason"]})' if rm['reason'] else ''))
        if rm['top']:
            for j, (fid, s) in enumerate(rm['top'], 1):
                row[f'top{j}_folder'] = fid; row[f'top{j}_score'] = round(s, 4)
            fid = rm['top'][0][0]
            row['predicted_folder_id'] = fid
            if 'isolated_small_mark' in c['flags']:
                row['proposed_reading_iast'] = row['proposed_reading_unicode'] = '?'
                row['mapping_status'] = 'UNKNOWN - isolated small mark (dot, broken-off stroke or stone pit); not read as a glyph'
            elif fid in prop:
                row['proposed_reading_iast'], row['proposed_reading_unicode'] = prop[fid][0], prop[fid][1]
                row['mapping_status'] = 'PROPOSED folder mapping - pending review'
            else:
                row['proposed_reading_iast'] = row['proposed_reading_unicode'] = '?'
                row['mapping_status'] = 'UNKNOWN - no character proposal for this folder'
        else:
            row['predicted_folder_id'] = 'UNREADABLE'
            row['proposed_reading_iast'] = row['proposed_reading_unicode'] = '?'
            row['mapping_status'] = 'UNREADABLE crop - no prediction'
        row['raw_crop_readability'] = rr['status']
        row['raw_crop_top1_folder'] = rr['top'][0][0] if rr['top'] else 'UNREADABLE'
        row['raw_crop_top1_score'] = round(rr['top'][0][1], 4) if rr['top'] else ''
        row['raw_crop_top3'] = ' '.join(f'{f}:{s:.3f}' for f, s in rr['top'])
        row['crop_mask'] = f'crops/mask/pos_{k:02d}.png'; row['crop_raw'] = f'crops/raw/pos_{k:02d}.png'
        rows.append(row)

    cols = ['position', 'x0', 'y0', 'x1', 'y1', 'width', 'height', 'n_components', 'seg_flags', 'readability',
            'predicted_folder_id', 'top1_folder', 'top1_score', 'top2_folder', 'top2_score', 'top3_folder', 'top3_score',
            'proposed_reading_iast', 'proposed_reading_unicode', 'mapping_status',
            'raw_crop_readability', 'raw_crop_top1_folder', 'raw_crop_top1_score', 'raw_crop_top3', 'crop_mask', 'crop_raw']
    with open(out / 'predictions.csv', 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.DictWriter(f, fieldnames=cols, restval=''); w.writeheader(); w.writerows(rows)

    # 4. numbered box overlay on the line region (+ mask strip underneath)
    S = 2 if roi.height < 700 else 1
    vis = roi.copy(); dv = ImageDraw.Draw(vis); fnt = font(28)
    for r in rows:
        bx = (r['x0'] - x0, r['y0'] - y0, r['x1'] - x0, r['y1'] - y0)
        col = (255, 60, 60) if r['predicted_folder_id'] == 'UNREADABLE' else ((255, 170, 0) if r['seg_flags'].strip() and
              any(t in r['seg_flags'] for t in ('wide', 'short', 'isolated')) else (60, 255, 60))
        dv.rectangle(bx, outline=col, width=4)
        dv.text((bx[0] + 2, max(0, bx[1] - 34)), str(r['position']), fill=col, font=fnt, stroke_width=2, stroke_fill=(0, 0, 0))
        dv.text((bx[0] + 2, min(vis.height - 32, bx[3] + 4)), str(r['predicted_folder_id']), fill=(255, 255, 255), font=font(24),
                stroke_width=2, stroke_fill=(0, 0, 0))
    mvis = Image.fromarray(m).convert('RGB')
    both = Image.new('RGB', (vis.width, vis.height * 2 + 10), (40, 40, 40)); both.paste(vis, (0, 0)); both.paste(mvis, (0, vis.height + 10))
    both.save(out / 'boxes_overlay.png')

    # 5. contact sheet: position | raw crop | mask crop | top-1 folder text
    T = 96; sheet = Image.new('RGB', (len(rows) * (T + 8) + 8, 2 * T + 70), (255, 255, 255)); ds = ImageDraw.Draw(sheet)
    for i, r in enumerate(rows):
        xo = 8 + i * (T + 8)
        for j, p in enumerate((r['crop_raw'], r['crop_mask'])):
            t = Image.open(out / p).convert('L'); t.thumbnail((T, T)); sheet.paste(t, (xo + (T - t.width) // 2, 24 + j * T))
        ds.text((xo, 2), f"#{r['position']}", fill=(0, 0, 0), font=font(18))
        ds.text((xo, 24 + 2 * T + 4), f"{r['predicted_folder_id']}", fill=(0, 0, 160), font=font(18))
        ds.text((xo, 24 + 2 * T + 24), f"{r['proposed_reading_iast']}", fill=(120, 0, 0), font=font(18))
    sheet.save(out / 'contact_sheet.png')

    cand_dump = [dict(position=k, **{kk: vv for kk, vv in c.items()}) for k, c in enumerate(cands, 1)]
    (out / 'candidates.json').write_text(json.dumps(dict(region_origin=[x0, y0], candidates=cand_dump), indent=2))
    run = dict(photo=str(photo), photo_sha256=sha256(photo), photo_size=[Wp, Hp], line_box=[x0, y0, x1, y1],
               line_box_source=region_src, line_label=a.line_label, params=P, readability_gate=GATE_PARAMS,
               checkpoint=str(Path(a.artifacts) / 'best_model.pt'), checkpoint_meta=rec.ckpt_meta,
               segmentation_diagnostics=diag, n_candidates=len(rows),
               n_unreadable=sum(r['predicted_folder_id'] == 'UNREADABLE' for r in rows),
               note='Predictions are from image pixels only. Folder IDs are provisional dataset classes; '
                    'readings come from PROPOSED folder mappings pending review. The published text is not used here.',
               created=datetime.datetime.now().isoformat(timespec='seconds'))
    (out / 'run.json').write_text(json.dumps(run, indent=2))
    src = photo.parent / 'SOURCE.md'                              # licence/attribution travels with derived images
    if src.exists():
        (out / 'PHOTO_SOURCE.md').write_text(src.read_text(encoding='utf-8'), encoding='utf-8')
    print(f'candidates: {len(rows)}  (unreadable {run["n_unreadable"]})  diagnostics: {json.dumps(diag)}')
    for r in rows:
        print(f"  #{r['position']:>2} x {r['x0']:>4}-{r['x1']:<4} y {r['y0']:>3}-{r['y1']:<3} comps {r['n_components']:<2} "
              f"mask->{r['predicted_folder_id']:>4} ({r.get('top1_score', '')})  {r['proposed_reading_iast']:<4} "
              f"raw->{r['raw_crop_top1_folder']:>4} ({r['raw_crop_top1_score']})  {r['seg_flags']}")
    print('outputs:', out)


if __name__ == '__main__':
    main()
