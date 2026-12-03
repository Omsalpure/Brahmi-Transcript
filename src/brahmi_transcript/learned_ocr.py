"""Phase 4 OCR engine: learned glyph/line detector + factorised recogniser. Same run() interface as page_ocr.PageOCR.

Full photo in, no region or coordinates. Steps:
  1. EXIF orientation; grey.
  2. Scale and 0/90 orientation: run the detector at several glyph-height hypotheses (image resized so the hypothesis
     becomes 32 px) and keep the one with the strongest set of glyph-sized cores.
  3. Lines from the detector's line map; glyphs = cores grouped per line, left to right; lines top to bottom.
  4. 0 vs 180 degrees: mean recogniser confidence on a sample of crops, upright vs rotated.
  5. Each glyph: grey crop from the full-resolution image -> readability gate -> factorised recogniser
     (consonant x vowel sign x anusvara) -> top-3 aksharas. top-1 below UNCERTAIN_SCORE is flagged 'uncertain'.
"""
import sys, json, math, time
from pathlib import Path

import numpy as np
import cv2
from PIL import Image, ImageDraw

from . import paths
from .script import iast_display, brahmi_display, iast_to_brahmi
from .page_ocr import OCRError, load_image

sys.path.insert(0, str(paths.ROOT / 'src' / 'recognition' / 'glyph_detector'))
from detector import Detector, GH            # noqa: E402
from factor_model import FactorRecognizer    # noqa: E402

UNCERTAIN_SCORE = 0.30
MIN_LONG = 10              # glyphs on long lines needed before a scale hypothesis counts
MODEL_DIR = paths.ROOT / 'models' / 'glyph_detector' / 'selected'


class LearnedOCR:
    engine = 'phase4_learned'

    def __init__(self, model_dir=MODEL_DIR, device=None):
        t = time.perf_counter()
        sel = json.loads((Path(model_dir) / 'selected.json').read_text(encoding='utf-8'))
        self.det = Detector(paths.ROOT / sel['detector'], device)
        self.rec = FactorRecognizer(paths.ROOT / sel['recognizer'], device)
        self.selected = sel
        self.load_seconds = time.perf_counter() - t

    def _score(self, gray, d):
        """Scale criterion (chosen on dev photos Lumbini, Lumbini-0.25x, Nigali Sagar): mean detector core probability,
        provided at least MIN_LONG glyphs sit on lines of >= 5 glyphs. At the right scale the cores are sharp glyph
        centres; too fine a scale yields many weak texture cores, too coarse a scale merges glyphs."""
        lines = [L for L in self.det.lines(d) if len(L) >= 5]
        n = sum(len(L) for L in lines)
        if n < MIN_LONG or not d['cores']:
            return 0.0, n
        return float(np.mean([c['p'] for c in d['cores']])), n

    def _search(self, gray):
        short = min(gray.shape[:2]); hyps, h = [], max(12.0, short / 60)
        while h <= short / 2.5:
            hyps.append(h); h *= 1.25
        probes, best = [], None
        for gh in hyps:
            d = self.det.detect_at(gray, gh)
            if d is None:
                probes.append(dict(glyph_h=round(gh, 1), skipped='too large')); continue
            d['score'], n = self._score(gray, d)
            probes.append(dict(glyph_h=round(gh, 1), glyphs_on_long_lines=n, mean_core_p=round(d['score'], 3)))
            if best is None or d['score'] > best['score']:
                best = d
        if best is not None:                               # finer step around the best hypothesis
            for gh in (best['glyph_h'] / 1.118, best['glyph_h'] * 1.118):
                d = self.det.detect_at(gray, gh)
                if d is not None:
                    d['score'], n = self._score(gray, d)
                    probes.append(dict(glyph_h=round(gh, 1), glyphs_on_long_lines=n, mean_core_p=round(d['score'], 3), refinement=True))
                    if d['score'] > best['score']:
                        best = d
        return best, probes

    def _crops(self, gray_full, det, lines):
        s = det['scale']; out = []
        H, W = gray_full.shape
        for L in lines:
            row = []
            for b in L:
                x0, y0, x1, y1 = b['x0'] / s, b['y0'] / s, b['x1'] / s, b['y1'] / s
                pw, ph = 0.12 * (x1 - x0), 0.12 * (y1 - y0)
                X0, Y0 = int(max(0, x0 - pw)), int(max(0, y0 - ph)); X1, Y1 = int(min(W, x1 + pw)), int(min(H, y1 + ph))
                if X1 - X0 < 4 or Y1 - Y0 < 4:
                    continue
                row.append(dict(box=[X0, Y0, X1, Y1], p_det=round(b['p'], 3), crop=Image.fromarray(gray_full[Y0:Y1, X0:X1])))
            out.append(row)
        return out

    def run(self, path, log=lambda s: None, save_dir=None, cancelled=lambda: False):
        t0 = time.perf_counter(); timing = {}
        diag = dict(input=str(path), engine=self.engine, started=time.strftime('%Y-%m-%d %H:%M:%S'), failures=[],
                    models=self.selected)
        img = load_image(path)
        diag['image_size'] = list(img.size)
        g0 = np.asarray(img.convert('L'))
        if int(g0.max()) - int(g0.min()) <= 2:
            raise OCRError('The image is blank (a single uniform colour); no inscription can be read.')
        timing['load'] = time.perf_counter() - t0
        t = time.perf_counter(); cands = []
        for rot in (0, 90):
            g = g0 if rot == 0 else cv2.rotate(g0, cv2.ROTATE_90_CLOCKWISE)
            best, probes = self._search(g)
            diag.setdefault('orientation_probes', []).append(dict(rotation=rot, probes=probes,
                                                                    best=None if best is None else dict(glyph_h=best['glyph_h'], score=best['score'])))
            if best is not None:
                cands.append((best['score'], rot, g, best))
            if cancelled():
                raise OCRError('cancelled')
        timing['scale_search'] = time.perf_counter() - t
        if not cands:
            raise OCRError('No inscription text was found in this image.')
        score, rot, gray, det = max(cands, key=lambda c: c[0])
        lines = self.det.lines(det)
        if not lines or sum(len(L) for L in lines) < 3:
            diag['failures'].append('detector found fewer than 3 glyphs in lines')
            raise OCRError('No inscription text was found in this image. Use a photo in which the carved letters are clearly visible.')
        log(f'text found: glyph height about {det["glyph_h"]:.0f} px, rotation {rot} degrees')

        # 0 vs 180
        t = time.perf_counter()
        crops = self._crops(gray, det, lines)
        flat = [c['crop'] for L in crops for c in L]
        sample = flat[:60]
        up = np.mean([r['top'][0][1] if r['top'] else 0 for r in self.rec.predict_many(sample)]) if sample else 0
        down = np.mean([r['top'][0][1] if r['top'] else 0 for r in self.rec.predict_many([c.rotate(180) for c in sample])]) if sample else 0
        diag['orientation'] = dict(axis_rotation=rot, mean_conf_upright=round(float(up), 4), mean_conf_rotated180=round(float(down), 4))
        if down > up + 0.05:
            rot = (rot + 180) % 360
            gray = np.ascontiguousarray(gray[::-1, ::-1])
            det2 = self.det.detect_at(gray, det['glyph_h'])
            det, lines = det2, self.det.lines(det2)
            crops = self._crops(gray, det, lines)
        diag['rotation_applied_degrees_clockwise'] = rot
        timing['orientation'] = time.perf_counter() - t
        if cancelled():
            raise OCRError('cancelled')

        t = time.perf_counter()
        tokens, lines_out = [], []
        for li, L in enumerate(crops, 1):
            preds = self.rec.predict_many([c['crop'] for c in L])
            toks, glyphs = [], []
            widths = [c['box'][2] - c['box'][0] for c in L]; pitch = float(np.median(widths)) if widths else 1
            prev = None
            for gi, (c, r) in enumerate(zip(L, preds), 1):
                if not r['top']:
                    tok = {'kind': 'gap', 'reason': f'unreadable crop: {r["reason"]}'}
                else:
                    top = r['top']; flags = set()
                    if top[0][1] < UNCERTAIN_SCORE:
                        flags.add('uncertain')
                    tok = {'kind': 'aks', 'alts': [(a, p) for a, p in top], 'flags': flags, 'brahmi': iast_to_brahmi(top[0][0]),
                           'score': top[0][1]}
                if prev is not None and c['box'][0] - prev > 0.9 * pitch:
                    toks.append({'kind': 'space'})
                toks.append(tok); prev = c['box'][2]
                glyphs.append(dict(index=gi, box_rotated=c['box'], p_det=c['p_det'], status=r['status'],
                                   top3=[(a, round(p, 4)) for a, p in r['top']]))
                if save_dir:
                    (Path(save_dir) / 'crops').mkdir(parents=True, exist_ok=True)
                    c['crop'].save(Path(save_dir) / 'crops' / f'line{li:02d}_g{gi:03d}_grey.png')
            lines_out.append(dict(line=li, n_candidates=len(L), raw_iast=iast_display(toks), raw_brahmi=brahmi_display(toks), glyphs=glyphs))
            if tokens:
                tokens.append({'kind': 'space', 'line_break': True})
            tokens.extend(toks)
        timing['recognise'] = time.perf_counter() - t
        timing['total'] = time.perf_counter() - t0
        diag.update(glyph_height_px=round(det['glyph_h'], 1), working_scale=round(det['scale'], 4), n_lines=len(lines_out),
                    lines=lines_out, n_aksharas=sum(t['kind'] == 'aks' for t in tokens), n_gaps=sum(t['kind'] == 'gap' for t in tokens),
                    n_uncertain=sum(t['kind'] == 'aks' and 'uncertain' in t['flags'] for t in tokens),
                    timing_seconds={k: round(v, 3) for k, v in timing.items()}, model_load_seconds=round(self.load_seconds, 3))
        if save_dir:
            sd = Path(save_dir); sd.mkdir(parents=True, exist_ok=True)
            vis = Image.fromarray(gray).convert('RGB'); d = ImageDraw.Draw(vis)
            for L in lines_out:
                for g in L['glyphs']:
                    d.rectangle(g['box_rotated'], outline=(40, 220, 60), width=max(1, int(2 / max(det['scale'], 0.2))))
            vis.thumbnail((2000, 2000)); vis.save(sd / 'overlay.jpg', quality=88)
            (sd / 'diagnostics.json').write_text(json.dumps(diag, indent=2, ensure_ascii=False, default=list), encoding='utf-8')
        return tokens, diag
