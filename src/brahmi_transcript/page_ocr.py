"""Full-photo OCR: orientation -> scale estimate -> carved-stroke mask -> lines -> glyphs -> CNN -> decoded reading.

No line box, no fixed coordinates and no expected text are used. Steps:
  1. EXIF orientation is applied; the image is converted to grey.
  2. Scale: the carved-stroke detector from Phase 2 (photo_pipeline.stroke_mask) was tuned for glyphs ~256 px
     tall. Here it runs at a working glyph height WORK_H with all size parameters scaled. The glyph height of the
     photo is unknown, so several glyph-height hypotheses are probed; each resizes the image so that the
     hypothesis becomes WORK_H. The hypothesis whose mask contains the most glyph-sized stroke components that
     chain into text lines wins; one refinement pass re-centres on the measured glyph height.
  3. Orientation: 0 vs 90 degrees by the same line score; 0 vs 180 by the mean CNN confidence of the glyphs.
  4. Lines: glyph-sized components are chained left-to-right (gap and vertical-overlap limits) so curved or
     slightly skewed lines still chain; chains at the same height are merged (word spaces); short chains are dropped.
  5. Each line gets a local band; fragments and small marks inside the band are grouped into glyph candidates
     with the Phase 2 rules (x-overlap merge, mark attachment by vertical gap, isolated-mark flag).
  6. Each candidate's own strokes (dark on white) go through recognizer.Recognizer (blank-crop gate, Phase 1
     preprocessing, saved checkpoint). Folder IDs are decoded with mapping/folder_character_map.csv.
Diagnostics (positions, raw OCR, mapping gaps, timings, failures) are returned as a dict.
"""
import csv, json, math, time
from pathlib import Path

import numpy as np
import cv2
from PIL import Image, ImageOps

from . import paths
from .script import iast_display, brahmi_display
import photo_pipeline as pp            # Phase 2 (src/recognition/photo_preprocessing/photo_pipeline.py)
from recognizer import Recognizer       # Phase 1/2 (src/recognition/glyph_baseline/recognizer.py)

H_REF = 256          # glyph height the Phase 2 parameters were tuned for
WORK_H = 256         # working glyph height for detection + recognition (= Phase 2 tuning scale; chosen over 128 on Lumbini dev variants: correct 180-degree detection, similar AER)
PROBE_H = 96         # coarser working glyph height for the scale / orientation search
MAX_WORK_PIXELS = 14_000_000
UNCERTAIN_SCORE = 0.30     # top-1 below this -> flagged uncertain (confidence alone never proves a reading)


def scaled_params(k=WORK_H / H_REF):
    P = dict(pp.DEFAULTS)
    odd = lambda v: max(1, int(round(v)) | 1)
    P.update(smooth_sigma=P['smooth_sigma'] * k, norm_sigma=P['norm_sigma'] * k,
             blackhat_kernel=odd(P['blackhat_kernel'] * k), open_px=3 if k >= 0.45 else 1, open_low_px=odd(P['open_low_px'] * k),
             close_px=odd(P['close_px'] * k), seed_min_px=max(4, int(P['seed_min_px'] * k * k)),
             min_area=max(6, int(P['min_area'] * k * k)), dot_min_area=int(P['dot_min_area'] * k * k),
             mark_min_attach_area=int(P['mark_min_attach_area'] * k * k), merge_gap=max(2, int(P['merge_gap'] * k)),
             crop_pad=max(2, int(P['crop_pad'] * k)))
    return P


PARAMS = scaled_params()
PARAMS_PROBE = scaled_params(PROBE_H / H_REF)


class OCRError(Exception):
    """A failure the UI can show to the user (message is user-facing)."""


def load_image(path):
    try:
        im = Image.open(path)
        im.load()
    except Exception as e:  # noqa: BLE001 - any decode failure is an invalid image for the user
        raise OCRError(f'The file could not be opened as an image ({type(e).__name__}).') from e
    im = ImageOps.exif_transpose(im)
    if im.width < 32 or im.height < 32:
        raise OCRError(f'The image is too small ({im.width}×{im.height} px).')
    if im.mode in ('RGBA', 'LA') or (im.mode == 'P' and 'transparency' in im.info):
        # a transparent PNG (web renders, screenshots): transparent pixels go to white, not to black (convert('RGB')
        # alone drops the alpha channel and a black-on-transparent word becomes an all-black image)
        im = im.convert('RGBA'); bg = Image.new('RGBA', im.size, (255, 255, 255, 255)); bg.alpha_composite(im); im = bg
    return im.convert('RGB')


# ---------------------------------------------------------------- components and lines
def components(mask, P):
    n, lab, st, cen = cv2.connectedComponentsWithStats(mask, connectivity=8)
    comps = []
    for i in range(1, n):
        x, y, w, h, a = (int(v) for v in st[i])
        if a < P['min_area']:
            continue
        comps.append(dict(id=i, x0=x, y0=y, x1=x + w, y1=y + h, w=w, h=h, area=a, cx=float(cen[i][0]), cy=float(cen[i][1])))
    return comps, lab


def is_body(c, H=WORK_H):
    fill = c['area'] / max(1, c['w'] * c['h'])
    return 0.30 * H <= c['h'] <= 1.9 * H and 0.06 * H <= c['w'] <= 1.6 * H and fill <= 0.55


def chain_lines(comps, H=WORK_H, min_len=3):
    """Chain glyph-sized components into text lines. Returns list of lists of body components."""
    body = sorted([c for c in comps if is_body(c, H)], key=lambda c: c['x0'])
    parent = list(range(len(body)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]; i = parent[i]
        return i
    for i, a in enumerate(body):
        for j in range(i + 1, len(body)):
            b = body[j]
            if b['x0'] - a['x1'] > 1.0 * H:
                break
            if b['x0'] - a['x1'] < -0.3 * H:
                continue
            vov = min(a['y1'], b['y1']) - max(a['y0'], b['y0'])
            if vov >= 0.45 * min(a['h'], b['h']) and abs((a['y0'] + a['y1']) - (b['y0'] + b['y1'])) / 2 <= 0.45 * H:
                parent[find(i)] = find(j)
    groups = {}
    for i, c in enumerate(body):
        groups.setdefault(find(i), []).append(c)
    chains = [sorted(g, key=lambda c: c['x0']) for g in groups.values() if len(g) >= 2]
    # merge chains at the same height that do not overlap horizontally (word spaces, damaged stretches)
    chains.sort(key=lambda g: g[0]['x0'])
    merged = []
    for g in chains:
        gy = np.median([c['cy'] for c in g]); gx0, gx1 = g[0]['x0'], max(c['x1'] for c in g)
        for m in merged:
            my = np.median([c['cy'] for c in m]); mx0, mx1 = m[0]['x0'], max(c['x1'] for c in m)
            if abs(gy - my) <= 0.45 * H and (min(gx1, mx1) - max(gx0, mx0)) < 0.3 * H and gx0 - mx1 < 8 * H:
                m.extend(g); m.sort(key=lambda c: c['x0']); break
        else:
            merged.append(list(g))
    lines = []
    for m in merged:
        med = float(np.median([c['h'] for c in m]))
        if not (0.45 * H <= med <= 1.3 * H):
            continue                     # chain is not consistent with the glyph-height hypothesis
        keep = [c for c in m if 0.6 * med <= c['h'] <= 1.6 * med]
        if len(keep) >= min_len:
            lines.append(keep)
    lines.sort(key=lambda g: np.median([c['cy'] for c in g]))
    return lines


def line_score(lines):
    return sum(len(l) for l in lines)


# ---------------------------------------------------------------- scale + orientation search
def mask_at(gray, glyph_h, P=PARAMS, work_h=WORK_H):
    f = work_h / glyph_h
    W, H = gray.shape[1], gray.shape[0]
    if W * H * f * f > MAX_WORK_PIXELS:
        return None, f
    g = cv2.resize(gray, (max(8, int(round(W * f))), max(8, int(round(H * f)))),
                   interpolation=cv2.INTER_AREA if f < 1 else cv2.INTER_CUBIC)
    m, _ = pp.stroke_mask(g, P)
    return (g, m), f


CONF_HIGH = 0.80    # a chained component the CNN reads with at least this confidence counts as "glyph-like"


def probe_one(gray, gh, rec):
    """One glyph-height hypothesis at PROBE_H: chained components and how many the CNN reads confidently."""
    r, f = mask_at(gray, gh, PARAMS_PROBE, PROBE_H)
    if r is None:
        return None
    comps, lab = components(r[1], PARAMS_PROBE)
    lines = chain_lines(comps, PROBE_H)
    crops = [glyph_crop(lab, dict(c, comp_ids=[c['id']]), 2) for l in lines for c in l]
    confs = np.array([p['top'][0][1] if p['top'] else 0.0 for p in rec.predict_many(crops)]) if crops else np.zeros(0)
    return dict(glyph_h=round(gh, 1), lines=len(lines), chained=int(len(confs)), confident=int((confs >= CONF_HIGH).sum()),
                mean_conf=round(float(confs.mean()), 4) if len(confs) else 0.0)


def probe_scale(gray, rec):
    """Search glyph-height hypotheses (geometric grid, then a finer step around the best).

    Criterion (chosen on Lumbini dev variants only): the number of chained, glyph-sized stroke components that the
    CNN reads with confidence >= CONF_HIGH; ties -> higher mean confidence. Returns (best_probe, probes)."""
    short = min(gray.shape[:2])
    hyps, h = [], max(14.0, short / 45)
    while h <= short / 2.5:
        hyps.append(h); h *= 1.25
    key = lambda q: (q['confident'], q['mean_conf'])
    probes = []
    for gh in hyps:
        q = probe_one(gray, gh, rec)
        probes.append(q or dict(glyph_h=round(gh, 1), skipped='too large at this scale'))
    valid = [q for q in probes if 'skipped' not in q]
    if not valid:
        return None, probes
    best = max(valid, key=key)
    for gh in (best['glyph_h'] / 1.118, best['glyph_h'] * 1.118):
        q = probe_one(gray, gh, rec)
        if q:
            q['refinement'] = True; probes.append(q)
            if key(q) > key(best):
                best = q
    return best, probes


def analyse_at(gray, glyph_h, work_h=WORK_H, P=None):
    """Working-resolution mask, components and lines for one glyph-height estimate."""
    P = P or scaled_params(work_h / H_REF)
    r, f = mask_at(gray, glyph_h, P, work_h)
    if r is None:
        glyph_h = glyph_h * math.sqrt(gray.shape[0] * gray.shape[1] * (work_h / glyph_h) ** 2 / MAX_WORK_PIXELS) * 1.01
        r, f = mask_at(gray, glyph_h, P, work_h)
    comps, lab = components(r[1], P)
    lines = chain_lines(comps, work_h)
    return dict(glyph_h=glyph_h, gray=r[0], mask=r[1], f=f, lines=lines, comps=comps, lab=lab)


# ---------------------------------------------------------------- glyph grouping inside one line
def line_band_fn(line):
    xs = np.array([(c['x0'] + c['x1']) / 2 for c in line]); y0s = np.array([c['y0'] for c in line]); y1s = np.array([c['y1'] for c in line])

    def band(x):
        d = np.abs(xs - x); idx = np.argsort(d)[:5]
        return float(np.median(y0s[idx])), float(np.median(y1s[idx]))
    return band


def group_line(line, comps, P, H=WORK_H):
    """Phase 2 grouping rules applied around a (possibly curved) chained line. Returns candidates."""
    band = line_band_fn(line)
    lx0, lx1 = min(c['x0'] for c in line) - 0.6 * H, max(c['x1'] for c in line) + 0.6 * H
    body_ids = {c['id'] for c in line}
    members = []
    for c in comps:
        if c['id'] in body_ids:
            members.append(c); continue
        if not (lx0 <= c['cx'] <= lx1):
            continue
        b0, b1 = band(c['cx']); Hl = max(8.0, b1 - b0)
        if b0 - 0.30 * Hl <= c['cy'] <= b1 + 0.20 * Hl:
            members.append(c)
    Hl = float(np.median([c['h'] for c in line]))
    is_mark = lambda c: c['h'] < P['mark_max_frac'] * Hl and c['w'] < P['mark_max_frac'] * Hl

    def core_ov(c):
        b0, b1 = band(c['cx'])
        return max(0, min(c['y1'], b1) - max(c['y0'], b0)) / max(c['h'], 1)
    big = sorted([c for c in members if not is_mark(c) and (c['id'] in body_ids or core_ov(c) >= 0.4)], key=lambda c: c['x0'])
    marks = [c for c in members if is_mark(c)]
    groups = []
    for c in big:
        g = groups[-1] if groups else None
        if g is not None:
            ov = min(g['x1'], c['x1']) - max(g['x0'], c['x0'])
            if ov >= P['merge_overlap'] * min(g['x1'] - g['x0'], c['w']) or (c['x0'] - g['x1']) <= P['merge_gap']:
                g['comps'].append(c); g['x0'] = min(g['x0'], c['x0']); g['x1'] = max(g['x1'], c['x1']); continue
        groups.append(dict(comps=[c], x0=c['x0'], x1=c['x1']))
    for g in groups:
        g['by0'] = min(c['y0'] for c in g['comps']); g['by1'] = max(c['y1'] for c in g['comps'])
    isolated = []
    for mk in sorted(marks, key=lambda c: c['cx']):
        pad = P['mark_attach_frac'] * Hl
        hits = []
        for g in groups:
            vgap = max(0, g['by0'] - mk['y1'], mk['y0'] - g['by1'])
            if g['x0'] - pad <= mk['cx'] <= g['x1'] + pad and vgap <= P['mark_vgap_frac'] * Hl:
                hits.append((max(0, g['x0'] - mk['cx'], mk['cx'] - g['x1']) + vgap, g))
        if hits and mk['area'] >= P['mark_min_attach_area']:
            best = min(hits, key=lambda t: t[0])[1]
            best['comps'].append(mk); best.setdefault('marks', []).append(mk)
        elif mk['area'] >= P['dot_min_area']:
            b0, b1 = band(mk['cx'])
            if b0 <= mk['cy'] <= b1:
                isolated.append(dict(comps=[mk], x0=mk['x0'], x1=mk['x1'], isolated_mark=True))
    out = []
    for g in sorted(groups + isolated, key=lambda g: (g['x0'] + g['x1']) / 2):
        out.append(dict(x0=min(c['x0'] for c in g['comps']), y0=min(c['y0'] for c in g['comps']),
                        x1=max(c['x1'] for c in g['comps']), y1=max(c['y1'] for c in g['comps']),
                        comp_ids=[c['id'] for c in g['comps']], isolated_mark=bool(g.get('isolated_mark')),
                        n_marks=len(g.get('marks', []))))
    return out, Hl


def glyph_crop(lab, cand, pad):
    H, W = lab.shape
    x0, y0 = max(0, cand['x0'] - pad), max(0, cand['y0'] - pad)
    x1, y1 = min(W, cand['x1'] + pad), min(H, cand['y1'] + pad)
    sub = np.isin(lab[y0:y1, x0:x1], cand['comp_ids'])
    return Image.fromarray(np.where(sub, 0, 255).astype(np.uint8))


# ---------------------------------------------------------------- decoding
def load_folder_map(path=paths.FOLDER_MAP):
    with open(path, encoding='utf-8-sig') as f:
        return {r['folder_id']: r for r in csv.DictReader(f)}


class PageOCR:
    """Load once, reuse for every image (the desktop app keeps one instance)."""

    def __init__(self, artifacts=paths.ARTIFACTS, device='cpu', work_h=WORK_H):
        t = time.perf_counter()
        self.work_h = work_h
        self.P = PARAMS if work_h == WORK_H else scaled_params(work_h / H_REF)
        self.rec = Recognizer(artifacts, device=device)
        self.fmap = load_folder_map()
        self.load_seconds = time.perf_counter() - t

    def _recognise(self, lab, cand):
        crop = glyph_crop(lab, cand, self.P['crop_pad'])
        r = self.rec.predict_pil(crop)
        return crop, r

    def decode(self, r, cand):
        """Recognizer result -> token for the reading, with mapping status."""
        if cand['isolated_mark']:
            return None                                   # never read as a glyph on its own
        if not r['top']:
            return {'kind': 'gap', 'reason': f'unreadable crop: {r["reason"]}'}
        alts, flags = [], set()
        for fid, s in r['top']:
            m = self.fmap.get(fid)
            if m and m['confidence'] != 'unknown' and m['iast']:
                alts.append((m['iast'], s, fid, m['confidence'], m['brahmi']))
        top_fid, top_s = r['top'][0]
        m = self.fmap.get(top_fid)
        if not m or m['confidence'] == 'unknown' or not m['iast']:
            return {'kind': 'gap', 'reason': f'folder {top_fid} has no character mapping', 'folder': top_fid}
        if top_s < UNCERTAIN_SCORE:
            flags.add('uncertain')
        if m['confidence'] == 'low':
            flags.add('uncertain'); flags.add('low_confidence_mapping')
        return {'kind': 'aks', 'alts': [(a[0], a[1]) for a in alts], 'flags': flags, 'brahmi': m['brahmi'],
                'folder': top_fid, 'score': top_s, 'mapping_confidence': m['confidence'],
                'top3': [(f, round(s, 4)) for f, s in r['top']]}

    def run(self, path, log=lambda s: None, save_dir=None, cancelled=lambda: False):
        t0 = time.perf_counter(); timing = {}
        diag = dict(input=str(path), started=time.strftime('%Y-%m-%d %H:%M:%S'), failures=[])
        img = load_image(path)
        diag['image_size'] = list(img.size)
        gray0 = np.asarray(img.convert('L'))
        if int(gray0.max()) - int(gray0.min()) <= 2:
            raise OCRError('The image is blank (a single uniform colour); no inscription can be read.')
        timing['load'] = time.perf_counter() - t0

        # 1. scale + orientation axis (0 vs 90 degrees), coarse
        t = time.perf_counter()
        cand = []
        for rot in (0, 90):
            g = gray0 if rot == 0 else cv2.rotate(gray0, cv2.ROTATE_90_CLOCKWISE)
            best, probes = probe_scale(g, self.rec)
            diag.setdefault('orientation_probes', []).append(dict(rotation=rot, best=best, scale_probes=probes))
            if best:
                cand.append(((best['confident'], best['mean_conf']), rot, best['glyph_h'], g))
            if cancelled():
                raise OCRError('cancelled')
        if not cand:
            raise OCRError('No inscription text was found in this image.')
        (score, _), rot, gh, gray = max(cand, key=lambda c: c[0])
        timing['scale_search'] = time.perf_counter() - t
        if score < 3 or gh is None:
            diag['failures'].append('no text lines found (fewer than 3 glyph-like strokes in a row at any scale)')
            raise OCRError('No inscription text was found in this image. Use a photo in which the carved letters are '
                           'clearly visible and the lines run roughly horizontally or vertically.')
        log(f'text found: glyph height about {gh:.0f} px, rotation {rot} degrees')

        # 2. detection at working resolution
        t = time.perf_counter()
        res = analyse_at(gray, gh, self.work_h, self.P)
        if len(res['lines']) == 0:
            diag['failures'].append('lines found by the coarse search vanished at working resolution')
            raise OCRError('No inscription text lines could be isolated in this image.')
        P = self.P
        cands_by_line = [group_line(line, res['comps'], P, self.work_h) for line in res['lines']]
        timing['detect'] = time.perf_counter() - t

        # 3. 0 vs 180 degrees: mean CNN confidence on up to 40 glyphs, upright vs the 180-degree-rotated mask
        t = time.perf_counter()

        def mean_conf(lab, cbl):
            sample = [c for cands, _ in cbl for c in cands if not c['isolated_mark']][:40]
            vals = self.rec.predict_many([glyph_crop(lab, c, P['crop_pad']) for c in sample])
            return float(np.mean([v['top'][0][1] if v['top'] else 0 for v in vals])) if vals else 0.0
        up = mean_conf(res['lab'], cands_by_line)
        fm = np.ascontiguousarray(res['mask'][::-1, ::-1])
        comps_f, lab_f = components(fm, P)
        lines_f = chain_lines(comps_f, self.work_h)
        cbl_f = [group_line(line, comps_f, P, self.work_h) for line in lines_f]
        down = mean_conf(lab_f, cbl_f)
        diag['orientation'] = dict(axis_rotation=rot, mean_conf_upright=round(up, 4), mean_conf_rotated180=round(down, 4))
        if down > up + 0.05 and lines_f:
            rot = (rot + 180) % 360
            res = dict(res, gray=np.ascontiguousarray(res['gray'][::-1, ::-1]), mask=fm, comps=comps_f, lab=lab_f, lines=lines_f)
            cands_by_line = cbl_f
        diag['rotation_applied_degrees_clockwise'] = rot
        timing['orientation'] = time.perf_counter() - t
        if cancelled():
            raise OCRError('cancelled')

        t = time.perf_counter()
        inv = 1.0 / res['f']
        lines_out, tokens_all = [], []
        for li, (cands, Hl) in enumerate(cands_by_line, 1):
            toks, glyphs = [], []
            widths = [c['x1'] - c['x0'] for c in cands if not c['isolated_mark']]
            pitch = float(np.median(widths)) if widths else Hl
            prev_x1 = None
            for gi, c in enumerate(cands, 1):
                crop, r = self._recognise(res['lab'], c)
                tok = self.decode(r, c)
                gap_before = (c['x0'] - prev_x1) if prev_x1 is not None else 0
                if tok is not None:
                    if prev_x1 is not None and gap_before > 0.9 * pitch:
                        toks.append({'kind': 'space', 'width_px': round(gap_before * inv)})
                    toks.append(tok); prev_x1 = c['x1']
                glyphs.append(dict(index=gi, box_work=[c['x0'], c['y0'], c['x1'], c['y1']],
                                   box_photo_rotated=[round(v * inv) for v in (c['x0'], c['y0'], c['x1'], c['y1'])],
                                   isolated_mark=c['isolated_mark'], n_marks=c['n_marks'], status=r['status'],
                                   top3=[(fid, round(s, 4)) for fid, s in r['top']],
                                   token=(None if tok is None else {k: v for k, v in tok.items() if k != 'alts'} |
                                          ({'iast': tok['alts'][0][0]} if tok.get('alts') else {}))))
                if save_dir:
                    (Path(save_dir) / 'crops').mkdir(parents=True, exist_ok=True)
                    crop.save(Path(save_dir) / 'crops' / f'line{li:02d}_g{gi:03d}.png')
                    pd = self.P['crop_pad']; G = res['gray']
                    Image.fromarray(G[max(0, c['y0'] - pd):c['y1'] + pd, max(0, c['x0'] - pd):c['x1'] + pd]).save(
                        Path(save_dir) / 'crops' / f'line{li:02d}_g{gi:03d}_grey.png')
            for tk in toks:
                if 'flags' in tk:
                    tk['flags'] = set(tk['flags'])
            lines_out.append(dict(line=li, n_candidates=len(cands), glyph_height_work=round(Hl, 1),
                                  raw_iast=iast_display(toks), raw_brahmi=brahmi_display(toks), glyphs=glyphs))
            if tokens_all:
                tokens_all.append({'kind': 'space', 'line_break': True})
            tokens_all.extend(toks)
        timing['recognise'] = time.perf_counter() - t
        timing['total'] = time.perf_counter() - t0
        n_aks = sum(t['kind'] == 'aks' for t in tokens_all)
        n_gap = sum(t['kind'] == 'gap' for t in tokens_all)
        n_unc = sum(t['kind'] == 'aks' and 'uncertain' in t['flags'] for t in tokens_all)
        diag.update(glyph_height_px=round(res['glyph_h'], 1), working_scale=round(res['f'], 4), n_lines=len(lines_out),
                    lines=lines_out, n_aksharas=n_aks, n_gaps=n_gap, n_uncertain=n_unc,
                    mapping_gaps=[g for l in lines_out for g in l['glyphs'] if g['token'] and g['token'].get('kind') == 'gap'],
                    timing_seconds={k: round(v, 3) for k, v in timing.items()}, model_load_seconds=round(self.load_seconds, 3),
                    params=self.P, work_h=self.work_h, checkpoint=str(paths.ARTIFACTS / 'best_model.pt'), folder_map=str(paths.FOLDER_MAP))
        if save_dir:
            self._save_overlay(img, rot, res, cands_by_line, diag, save_dir)
        return tokens_all, diag

    def _save_overlay(self, img, rot, res, cands_by_line, diag, save_dir):
        from PIL import ImageDraw
        save_dir = Path(save_dir); save_dir.mkdir(parents=True, exist_ok=True)
        base = Image.fromarray(res['gray']).convert('RGB')
        d = ImageDraw.Draw(base)
        for li, (cands, _) in enumerate(cands_by_line, 1):
            for gi, c in enumerate(cands, 1):
                col = (255, 160, 0) if c['isolated_mark'] else (40, 220, 60)
                d.rectangle((c['x0'], c['y0'], c['x1'], c['y1']), outline=col, width=2)
                d.text((c['x0'] + 1, max(0, c['y0'] - 12)), f'{li}.{gi}', fill=(255, 255, 0))
        base.save(save_dir / 'overlay.jpg', quality=88)
        cv2.imwrite(str(save_dir / 'mask.png'), res['mask'])
        (save_dir / 'diagnostics.json').write_text(json.dumps(diag, indent=2, ensure_ascii=False, default=list), encoding='utf-8')
