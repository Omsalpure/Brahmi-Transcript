"""Phase 5 OCR engine. Same run() interface as page_ocr.PageOCR and learned_ocr.LearnedOCR (Phase 4, kept loadable).

Full photo in, no region, line or glyph input. Changes against Phase 4 (README_PHASE4 "Where it fails"):
  1. Scale and orientation: every glyph-height hypothesis is scored with the detector AND the recogniser's
     glyph/not-glyph head: score = mean core probability x mean glyph probability of the candidate glyphs, with at
     least 2 glyphs on a line (short names count). Texture read at a wrong scale gets a low glyph probability
     (Barabar), so it no longer wins. Hypotheses with no glyph-like line at all -> "no text found".
  2. Text region and lines: each detected line is kept only if its glyphs look like glyphs (mean glyph probability),
     its letter height agrees with the main text, and it is not an isolated short line far from the text block
     (Sarnath extra lines). Single glyph candidates with a very low glyph probability are dropped.
  3. Calibrated recogniser (per-head temperatures fitted on validation-site real crops): an akshara whose top-1
     probability is below UNCERTAIN_P is flagged uncertain and the translator will not build meaning on it.
"""
import json, time
from pathlib import Path

import numpy as np
import cv2
from PIL import Image, ImageDraw

from . import paths
from .script import iast_display, brahmi_display, iast_to_brahmi
from .page_ocr import OCRError, load_image
import sys
for _p in (paths.ROOT / 'src' / 'recognition' / 'glyph_detector', paths.ROOT / 'src' / 'recognition' / 'page_ocr'):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
from detector import Detector, GH            # noqa: E402
from recognizer5 import Recognizer5          # noqa: E402

MODEL_DIR = paths.ROOT / 'models' / 'page_ocr' / 'selected'
UNCERTAIN_P = 0.50          # calibrated top-1 probability below this -> 'uncertain'
LINE_MIN_PGLYPH = 0.45      # a line is text if its glyph candidates average at least this glyph probability
GLYPH_MIN_PGLYPH = 0.15     # single candidates below this are treated as texture and dropped
HEIGHT_RANGE = (0.55, 1.7)  # line letter height relative to the main text
ISOLATED_GAP = 3.0          # a short line further than this many line pitches from the block is dropped
SAMPLE = 48                 # glyph candidates per hypothesis scored by the recogniser
EVIDENCE_N = 6.0            # score x (1 - exp(-n_glyphs / EVIDENCE_N))
GLYPH_POW = 1.0             # Phase 6 selected value is read from selected.json params (glyph probability squared)
SECOND_MIN_P = 0.6          # second-opinion recogniser (Phase 7 word recogniser): replaces an uncertain Phase 6 reading
SECOND_MIN_PG = 0.5         #   when its own akshara probability and glyph probability reach these values
SECOND_STRONG = 0.9         #   and a confident Phase 6 reading (below SECOND_STRONG_P6) when it is this sure
SECOND_STRONG_P6 = 0.75
SECOND_SELECTED = paths.ROOT / 'models' / 'word_ocr' / 'selected' / 'selected.json'


def frame_filling_ink(g):
    """True when the image is one high-contrast mark that spans most of the frame (a tight crop or screenshot of a
    word): ink and background differ by at least FILL_MIN_CONTRAST grey levels, ink covers 2-55 % of the image, and the
    ink box spans at least FILL_MIN_SPAN of the width or the height. Plain paper, texture and a small word in the middle
    of a photo are not frame-filling, so the padded retry never runs on them."""
    small = cv2.resize(g, (max(8, g.shape[1] // 4), max(8, g.shape[0] // 4)), interpolation=cv2.INTER_AREA) if min(g.shape[:2]) > 64 else g
    b = cv2.GaussianBlur(small, (3, 3), 0)
    t, th = cv2.threshold(b, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    dark, light = b[th == 0], b[th == 255]
    if not len(dark) or not len(light) or float(light.mean()) - float(dark.mean()) < FILL_MIN_CONTRAST:
        return False
    ink = (th == 0) if len(dark) <= len(light) else (th == 255)          # the minority class is the ink
    frac = float(ink.mean())
    if not (0.02 <= frac <= 0.55):
        return False
    ys, xs = np.nonzero(ink)
    span_x = (np.percentile(xs, 99) - np.percentile(xs, 1)) / ink.shape[1]
    span_y = (np.percentile(ys, 99) - np.percentile(ys, 1)) / ink.shape[0]
    return max(span_x, span_y) >= FILL_MIN_SPAN


FILL_MIN_CONTRAST = 70
FILL_MIN_SPAN = 0.8


class LearnedOCR5:
    engine = 'phase5_learned'

    def __init__(self, model_dir=None, device=None):
        import os
        t = time.perf_counter()
        model_dir = model_dir or os.environ.get('BRAHMI_P5_MODELS') or MODEL_DIR
        model_dir = Path(model_dir) if Path(model_dir).is_absolute() else paths.ROOT / model_dir
        sel = json.loads((Path(model_dir) / 'selected.json').read_text(encoding='utf-8'))
        self.det = Detector(paths.ROOT / sel['detector'], device)
        if isinstance(sel['recognizer'], list):
            from recognizer5 import EnsembleRecognizer
            self.rec = EnsembleRecognizer([paths.ROOT / r for r in sel['recognizer']], device)
        else:
            self.rec = Recognizer5(paths.ROOT / sel['recognizer'], device)
        self.selected = sel
        self.params = dict(UNCERTAIN_P=UNCERTAIN_P, LINE_MIN_PGLYPH=LINE_MIN_PGLYPH, GLYPH_MIN_PGLYPH=GLYPH_MIN_PGLYPH,
                           HEIGHT_RANGE=HEIGHT_RANGE, ISOLATED_GAP=ISOLATED_GAP)
        self.params.update(sel.get('params', {}))
        self.second = None; self._second_tried = False; self.device = device
        self.load_seconds = time.perf_counter() - t

    def _second_opinion(self):
        """The Phase 7 word recogniser (FactorNet7, trained on fonts and handwriting) as a second reader of the same
        crops: clean printed words and screenshots, where the inscription-tuned Phase 5/6 recogniser is often unsure.
        Loaded once, on the first run; BRAHMI_SECOND_OPINION=0 disables it (results then equal Phase 6)."""
        import os
        if self._second_tried:
            return self.second
        self._second_tried = True
        if os.environ.get('BRAHMI_SECOND_OPINION', '1') == '0' or not SECOND_SELECTED.exists():
            return None
        try:
            from dhamma_lipi.word_ocr import Recognizer7
            sel = json.loads(SECOND_SELECTED.read_text(encoding='utf-8'))
            self.second = Recognizer7(paths.ROOT / sel['recognizer'], self.device)
            self.second_name = sel['recognizer']
        except Exception as e:  # noqa: BLE001 - the second reader is optional
            self.second = None; self.second_error = f'{type(e).__name__}: {e}'
        return self.second

    def _consult(self, crops, preds):
        """Merge the second reader's akshara into each prediction where the rule applies. Returns per-glyph records."""
        sec = self._second_opinion()
        if sec is None:
            return [None] * len(crops)
        import math
        from dhamma_lipi.word_ocr import iast_of
        P = self.params
        out = []
        for c, r, lp in zip(crops, preds, sec.logprobs(crops)):
            f, s = sec.best(lp); iast7 = iast_of(f); p7 = math.exp(s); pg7 = lp['pg']
            rec = dict(iast=iast7, p=round(p7, 4), p_glyph=round(pg7, 4), used=False)
            p6 = r['top'][0][1] if r['top'] else 0.0
            same = bool(r['top']) and r['top'][0][0] == iast7
            if pg7 >= P.get('SECOND_MIN_PG', SECOND_MIN_PG) and not same and (
                    (p6 < P['UNCERTAIN_P'] and p7 >= P.get('SECOND_MIN_P', SECOND_MIN_P)) or
                    (p6 < P.get('SECOND_STRONG_P6', SECOND_STRONG_P6) and p7 >= P.get('SECOND_STRONG', SECOND_STRONG))):
                r['top'] = [(iast7, p7)] + [(a, p) for a, p in r['top'] if a != iast7][:2]
                r['status'] = 'second opinion'; rec['used'] = True
            elif same and r['top'] and p6 < P['UNCERTAIN_P'] and p7 >= P.get('SECOND_MIN_P', SECOND_MIN_P):
                r['top'] = [(iast7, max(p6, p7))] + r['top'][1:]      # both readers agree: the reading is not uncertain
                r['status'] = 'second opinion agrees'; rec['used'] = True
            out.append(rec)
        return out

    # ---------------- helpers ----------------
    @staticmethod
    def _lines(det):
        """Group detector cores into text lines by chaining (the Phase 4 grouping used connected components of the
        line map, which merged real lines with wall texture at Barabar). Only glyph-sized cores take part; a core links
        to the next core to its right when their centres are at the same height (within 0.45 letter heights) and the
        horizontal gap is at most 2.2 letter heights. Chains of 2+ cores are lines, sorted top to bottom."""
        cs = [c for c in det['cores'] if 0.22 * GH <= c['h'] <= 0.9 * GH and 0.06 * GH <= c['w'] <= 1.0 * GH]
        cs.sort(key=lambda c: c['cx'])
        n = len(cs); parent = list(range(n))

        def find(i):
            while parent[i] != i:
                parent[i] = parent[parent[i]]; i = parent[i]
            return i
        for i in range(n):
            best, bd = None, None
            for j in range(i + 1, n):
                dx = cs[j]['cx'] - cs[i]['cx']
                if dx > 2.2 * GH:
                    break
                dy = abs(cs[j]['cy'] - cs[i]['cy'])
                if dx > 0.15 * GH and dy < 0.45 * GH:
                    d = dx + 2 * dy
                    if bd is None or d < bd:
                        best, bd = j, d
            if best is not None:
                parent[find(best)] = find(i)
        groups = {}
        for i in range(n):
            groups.setdefault(find(i), []).append(cs[i])
        out = []
        for g in groups.values():
            if len(g) < 2:
                continue
            g.sort(key=lambda c: c['cx'])
            boxes = []
            for c in g:
                w, h = c['x1'] - c['x0'], c['y1'] - c['y0']
                boxes.append(dict(x0=c['cx'] - w, y0=c['cy'] - h, x1=c['cx'] + w, y1=c['cy'] + h, p=c['p']))
            out.append(boxes)
        out.sort(key=lambda L: np.median([(b['y0'] + b['y1']) / 2 for b in L]))
        return out

    @staticmethod
    def _box_crop(gray_full, s, b, pad=0.12):
        H, W = gray_full.shape
        x0, y0, x1, y1 = b['x0'] / s, b['y0'] / s, b['x1'] / s, b['y1'] / s
        pw, ph = pad * (x1 - x0), pad * (y1 - y0)
        X0, Y0 = int(max(0, x0 - pw)), int(max(0, y0 - ph)); X1, Y1 = int(min(W, x1 + pw)), int(min(H, y1 + ph))
        if X1 - X0 < 4 or Y1 - Y0 < 4:
            return None, None
        return [X0, Y0, X1, Y1], Image.fromarray(gray_full[Y0:Y1, X0:X1])

    def _hyp(self, gray, gh, rng):
        d = self.det.detect_at(gray, gh)
        if d is None:
            return None, dict(glyph_h=round(gh, 1), skipped='too large')
        lines = self._lines(d)
        boxes = [b for L in lines for b in L]
        if not boxes:
            return None, dict(glyph_h=round(gh, 1), glyphs_on_lines=0)
        idx = rng.choice(len(boxes), size=min(SAMPLE, len(boxes)), replace=False)
        crops = [self._box_crop(gray, d['scale'], boxes[i])[1] for i in idx]
        crops = [c for c in crops if c is not None]
        pg = float(np.mean(self.rec.p_glyph(crops))) if crops else 0.0
        pc = float(np.mean([b['p'] for b in boxes]))
        # evidence weight: a hypothesis resting on two or three candidates must not beat a full text block
        n_ev = self.params.get('EVIDENCE_N', EVIDENCE_N); gpow = self.params.get('GLYPH_POW', GLYPH_POW)
        d['score'] = pc * (pg ** gpow) * (1 - np.exp(-len(boxes) / n_ev)); d['p_glyph'] = pg; d['p_core'] = pc; d['n_glyphs'] = len(boxes)
        return d, dict(glyph_h=round(gh, 1), glyphs_on_lines=len(boxes), mean_core_p=round(pc, 3), mean_p_glyph=round(pg, 3),
                       score=round(d['score'], 4))

    def _search(self, gray, rng):
        short = min(gray.shape[:2]); hyps, h = [], max(10.0, short / getattr(self, 'min_glyph_div', 70))
        while h <= short / 1.6:
            hyps.append(h); h *= 1.25
        probes, best = [], None
        for gh in hyps:
            d, info = self._hyp(gray, gh, rng); probes.append(info)
            if d is not None and (best is None or d['score'] > best['score']):
                best = d
            d = None                                   # drop the maps of a losing hypothesis right away
        if best is not None:
            for gh in (best['glyph_h'] / 1.118, best['glyph_h'] * 1.118):
                d, info = self._hyp(gray, gh, rng); info['refinement'] = True; probes.append(info)
                if d is not None and d['score'] > best['score']:
                    best = d
        return best, probes

    def _filter_lines(self, gray, det):
        P = self.params
        s = det['scale']; lines = self._lines(det)
        info, kept = [], []
        for li, L in enumerate(lines):
            cr = [self._box_crop(gray, s, b) for b in L]
            ok = [(b, bx, c) for b, (bx, c) in zip(L, cr) if c is not None]
            if len(ok) < 2:
                continue
            pg = self.rec.p_glyph([c for _, _, c in ok])
            hs = [bx[3] - bx[1] for _, bx, _ in ok]
            cy = float(np.median([(bx[1] + bx[3]) / 2 for _, bx, _ in ok]))
            info.append(dict(i=li, n=len(ok), p_glyph=float(np.mean(pg)), h=float(np.median(hs)), cy=cy,
                             items=[(b, bx, c, float(g)) for (b, bx, c), g in zip(ok, pg)]))
        if not info:
            return [], []
        text = [x for x in info if x['p_glyph'] >= P['LINE_MIN_PGLYPH']]
        rep = []
        if not text:
            return [], [dict(line=x['i'], n=x['n'], p_glyph=round(x['p_glyph'], 3), kept=False, why='glyph probability') for x in info]
        hm = float(np.median([x['h'] for x in text]))
        text2 = [x for x in text if P['HEIGHT_RANGE'][0] * hm <= x['h'] <= P['HEIGHT_RANGE'][1] * hm]
        # isolated short lines far from the text block
        if len(text2) >= 3:
            cys = sorted(x['cy'] for x in text2)
            pitch = float(np.median(np.diff(cys))) if len(cys) > 1 else hm * 2
            core = [x for x in text2 if x['n'] >= 4]
            if core:
                lo, hi = min(x['cy'] for x in core), max(x['cy'] for x in core)
                text2 = [x for x in text2 if x['n'] >= 4 or (lo - P['ISOLATED_GAP'] * pitch <= x['cy'] <= hi + P['ISOLATED_GAP'] * pitch)]
        keep_ids = {x['i'] for x in text2}
        for x in info:
            why = '' if x['i'] in keep_ids else ('glyph probability' if x['p_glyph'] < P['LINE_MIN_PGLYPH'] else
                                                  'letter height differs' if x in text and x not in text2 else 'isolated short line')
            rep.append(dict(line=x['i'], n=x['n'], p_glyph=round(x['p_glyph'], 3), height=round(x['h'], 1), kept=x['i'] in keep_ids, why=why))
            if x['i'] in keep_ids:
                items = [it for it in x['items'] if it[3] >= P['GLYPH_MIN_PGLYPH']]
                if len(items) >= 2 or (len(items) == 1 and len(text2) == 1):
                    kept.append(items)
        kept.sort(key=lambda L: np.median([(bx[1] + bx[3]) / 2 for _, bx, _, _ in L]))
        return kept, rep

    # ---------------- main ----------------
    @staticmethod
    def _release():
        """Return freed host and GPU memory between runs (large photos on a machine with little free memory)."""
        import gc
        gc.collect()
        try:
            import torch
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
        except Exception:  # noqa: BLE001
            pass

    def run(self, path, log=lambda s: None, save_dir=None, cancelled=lambda: False):
        self._release()
        try:
            return self._run(path, log, save_dir, cancelled)
        finally:
            self._release()

    def locate(self, path, log=lambda s: None, save_dir=None, cancelled=lambda: False):
        """Text finding only (scale search, line filter, 0/90/180/270 orientation). Phase 7 word OCR uses this and runs
        its own recogniser on the crops. Returns dict(lines=[[(det_box, crop_box, PIL crop, p_glyph), ...], ...],
        gray, rotation, glyph_h, scale, k_down, diag, timing). Raises OCRError like run()."""
        self._release()
        try:
            return self._run(path, log, save_dir, cancelled, locate_only=True)
        finally:
            self._release()

    def _run(self, path, log=lambda s: None, save_dir=None, cancelled=lambda: False, locate_only=False):
        t0 = time.perf_counter(); timing = {}; P = self.params
        rng = np.random.default_rng(0)
        diag = dict(input=str(path), engine=self.engine, started=time.strftime('%Y-%m-%d %H:%M:%S'), failures=[], models=self.selected,
                    params=P)
        img = load_image(path)
        diag['image_size'] = list(img.size)
        g0 = np.asarray(img.convert('L'))
        if int(g0.max()) - int(g0.min()) <= 2:
            raise OCRError('The image is blank (a single uniform colour); no inscription can be read.')
        k_down = 1.0
        if max(g0.shape) > 3000:                       # very large photos: work at most 3000 px on the long side
            k = k_down = 3000 / max(g0.shape); g0 = cv2.resize(g0, (int(g0.shape[1] * k), int(g0.shape[0] * k)), interpolation=cv2.INTER_AREA)
            diag['downscaled_to'] = list(g0.shape[::-1])
        timing['load'] = time.perf_counter() - t0
        t = time.perf_counter()

        def search_all(gimg):
            out = []
            for rot in (0, 90):
                g = gimg if rot == 0 else cv2.rotate(gimg, cv2.ROTATE_90_CLOCKWISE)
                best, probes = self._search(g, rng)
                diag.setdefault('orientation_probes', []).append(dict(rotation=rot, probes=probes,
                                                                        best=None if best is None else dict(glyph_h=best['glyph_h'], score=best['score'])))
                if best is not None:
                    out.append((best['score'], rot, g, best))
                if cancelled():
                    raise OCRError('cancelled')
            return out
        cands = search_all(g0)
        if (not cands or max(c[0] for c in cands) <= 0 or not self._filter_lines(max(cands, key=lambda c: c[0])[2],
                                                                                  max(cands, key=lambda c: c[0])[3])[0])                 and frame_filling_ink(g0):
            # letters filling the frame (a tight crop or screenshot of one word) are taller than the largest letter size
            # the scale search tries: retry once with a plain border of the image's own background colour
            pad = int(0.45 * min(g0.shape[:2])) + 16
            border = int(np.median(np.concatenate([g0[0], g0[-1], g0[:, 0], g0[:, -1]])))
            g_pad = cv2.copyMakeBorder(g0, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=border)
            cands_pad = search_all(g_pad)
            if cands_pad and max(c[0] for c in cands_pad) > 0:
                cands, g0 = cands_pad, g_pad
                diag['padded_border_px'] = pad
        timing['scale_search'] = time.perf_counter() - t
        def fail(msg, why):
            diag['failures'].append(why)
            if save_dir:
                Path(save_dir).mkdir(parents=True, exist_ok=True)
                (Path(save_dir) / 'diagnostics.json').write_text(json.dumps(diag, indent=2, ensure_ascii=False, default=list), encoding='utf-8')
            raise OCRError(msg)
        if not cands or max(c[0] for c in cands) <= 0:
            fail('No Brahmi text was found in this image.', 'no scale hypothesis produced glyph candidates on lines')
        score, rot, gray, det = max(cands, key=lambda c: c[0])
        lines, line_report = self._filter_lines(gray, det)
        diag['line_filter'] = line_report
        if not lines:
            diag['chosen'] = dict(rotation=rot, glyph_h=det['glyph_h'], score=score)
            fail('No Brahmi text was found in this image. Use a photo in which the letters are clearly visible.', 'no detected line looks like text')
        log(f'text found: letter height about {det["glyph_h"]:.0f} px, {len(lines)} line(s)')
        # 0 vs 180 degrees: mean calibrated confidence upright vs rotated
        t = time.perf_counter()
        sample = [c for L in lines for _, _, c, _ in L][:60]
        up = np.mean([r['top'][0][1] if r['top'] else 0 for r in self.rec.predict_many(sample)])
        down = np.mean([r['top'][0][1] if r['top'] else 0 for r in self.rec.predict_many([c.rotate(180) for c in sample])])
        diag['orientation'] = dict(axis_rotation=rot, mean_conf_upright=round(float(up), 4), mean_conf_rotated180=round(float(down), 4))
        if down > up + 0.05:
            rot = (rot + 180) % 360
            gray = np.ascontiguousarray(gray[::-1, ::-1])
            det = self.det.detect_at(gray, det['glyph_h'])
            lines, line_report = self._filter_lines(gray, det); diag['line_filter'] = line_report
        diag['rotation_applied_degrees_clockwise'] = rot
        timing['orientation'] = time.perf_counter() - t
        if cancelled():
            raise OCRError('cancelled')
        if locate_only:
            if not lines:
                fail('No Brahmi text was found in this image.', 'no text line after orientation check')
            return dict(lines=lines, gray=gray, rotation=rot, glyph_h=det['glyph_h'], scale=det['scale'], k_down=k_down, diag=diag,
                        timing=timing)
        t = time.perf_counter(); tokens, lines_out = [], []
        n_second = 0
        for li, L in enumerate(lines, 1):
            preds = self.rec.predict_many([c for _, _, c, _ in L])
            seconds = self._consult([c for _, _, c, _ in L], preds)
            n_second += sum(1 for x in seconds if x and x['used'])
            widths = [bx[2] - bx[0] for _, bx, _, _ in L]; pitch = float(np.median(widths)) if widths else 1
            toks, glyphs, prev = [], [], None
            for gi, ((b, bx, c, pg), r, sec) in enumerate(zip(L, preds, seconds), 1):
                if not r['top']:
                    tok = {'kind': 'gap', 'reason': f'unreadable crop: {r["reason"]}', 'flags': set()}
                else:
                    top = r['top']; flags = set()
                    if top[0][1] < P['UNCERTAIN_P']:
                        flags.add('uncertain')
                    tok = {'kind': 'aks', 'alts': [(a, p) for a, p in top], 'flags': flags, 'brahmi': iast_to_brahmi(top[0][0]),
                           'score': top[0][1], 'p_glyph': pg}
                if prev is not None and bx[0] - prev > 0.9 * pitch:
                    toks.append({'kind': 'space'})
                toks.append(tok); prev = bx[2]
                glyphs.append(dict(index=gi, box_rotated=bx, box_photo_rotated=[round(v / k_down, 1) for v in bx], p_det=round(b['p'], 3), p_glyph=round(pg, 3), status=r['status'],
                                   top3=[(a, round(p, 4)) for a, p in r['top']], second=sec))
                if save_dir:
                    (Path(save_dir) / 'crops').mkdir(parents=True, exist_ok=True)
                    c.save(Path(save_dir) / 'crops' / f'line{li:02d}_g{gi:03d}_grey.png')
            lines_out.append(dict(line=li, n_candidates=len(L), raw_iast=iast_display(toks), raw_brahmi=brahmi_display(toks), glyphs=glyphs))
            if tokens:
                tokens.append({'kind': 'space', 'line_break': True})
            tokens.extend(toks)
        timing['recognise'] = time.perf_counter() - t
        timing['total'] = time.perf_counter() - t0
        diag.update(glyph_height_px=round(det['glyph_h'], 1), working_scale=round(det['scale'], 4), n_lines=len(lines_out), lines=lines_out,
                    n_aksharas=sum(t_['kind'] == 'aks' for t_ in tokens), n_gaps=sum(t_['kind'] == 'gap' for t_ in tokens),
                    n_uncertain=sum(t_['kind'] == 'aks' and 'uncertain' in t_['flags'] for t_ in tokens),
                    second_opinion=dict(recogniser=getattr(self, 'second_name', None), used=n_second,
                                        error=getattr(self, 'second_error', None)),
                    timing_seconds={k: round(v, 3) for k, v in timing.items()}, model_load_seconds=round(self.load_seconds, 3))
        if save_dir:
            sd = Path(save_dir); sd.mkdir(parents=True, exist_ok=True)
            vis = Image.fromarray(gray).convert('RGB'); dr = ImageDraw.Draw(vis)
            for L in lines_out:
                for gl in L['glyphs']:
                    col = (40, 220, 60) if gl['top3'] and gl['top3'][0][1] >= P['UNCERTAIN_P'] else (240, 160, 30)
                    dr.rectangle(gl['box_rotated'], outline=col, width=max(1, int(2 / max(det['scale'], 0.2))))
            vis.thumbnail((2000, 2000)); vis.save(sd / 'overlay.jpg', quality=88)
            (sd / 'diagnostics.json').write_text(json.dumps(diag, indent=2, ensure_ascii=False, default=list), encoding='utf-8')
        return tokens, diag
