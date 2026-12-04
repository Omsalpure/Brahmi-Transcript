"""Shared single-crop recognizer with an explicit readability gate (Phase 2 fix).

The Phase 1 bug: preprocess_pil() autocontrasts each crop. A uniform crop (for example solid white) has
hi == lo, so it becomes all zeros. After inversion it is all 255, i.e. a solid block of "ink", and the CNN
then returned a confident class for it.

Fix: assess_crop() inspects the RAW grayscale crop BEFORE autocontrast.
  * unreadable / 'uniform'   : raw max - min <= UNIFORM_RANGE (flat image: solid white, black, grey).
  * unreadable / 'no_signal' : fewer than MIN_SIGNAL_FRAC of the pixels (and fewer than MIN_SIGNAL_PX) deviate
                               from the median by more than a noise-aware threshold (stray JPEG specks).
  * accepted  / 'low_contrast': passes both tests, but the robust contrast (p99 - p1) is below LOW_CONTRAST.
                               Kept, NOT rejected, so faint strokes still reach the model; flagged for review.
  * accepted  / 'ok'
Accepted crops go through the unchanged Phase 1 preprocess_pil() and the unchanged Phase 1 checkpoint.
Both src/recognition/glyph_baseline/predict.py and the Phase 2 photo pipeline call Recognizer.predict_pil(), so the gate is shared.
"""
import json
from pathlib import Path

import numpy as np
import torch
from PIL import Image

from common import preprocess_pil, to_tensor, SmallCNN

UNIFORM_RANGE = 2          # grey levels; raw max-min at or below this is a flat crop
SIGNAL_ABS_MIN = 6         # grey levels; minimum deviation from the median that can count as signal
SIGNAL_NOISE_K = 5.0       # ... or this many robust noise sigmas, whichever is larger
MIN_SIGNAL_FRAC = 0.003    # fraction of the crop area that must be signal
MIN_SIGNAL_PX = 6          # and at least this many pixels
LOW_CONTRAST = 40          # robust contrast (p99 - p1) below this is flagged 'low_contrast' (still accepted)
MIN_SIDE = 4               # px; smaller crops are unreadable

GATE_PARAMS = dict(UNIFORM_RANGE=UNIFORM_RANGE, SIGNAL_ABS_MIN=SIGNAL_ABS_MIN, SIGNAL_NOISE_K=SIGNAL_NOISE_K,
                   MIN_SIGNAL_FRAC=MIN_SIGNAL_FRAC, MIN_SIGNAL_PX=MIN_SIGNAL_PX, LOW_CONTRAST=LOW_CONTRAST,
                   MIN_SIDE=MIN_SIDE)


def assess_crop(img):
    """Inspect the raw crop (before any autocontrast). Returns dict(readable, status, reason, stats)."""
    g = np.asarray(img.convert('L'), dtype=np.float32)
    h, w = g.shape[:2] if g.ndim == 2 else (0, 0)
    stats = {'w': int(w), 'h': int(h)}
    if h < MIN_SIDE or w < MIN_SIDE:
        return {'readable': False, 'status': 'unreadable', 'reason': f'too_small ({w}x{h})', 'stats': stats}
    lo, hi = float(g.min()), float(g.max())
    med = float(np.median(g))
    # Noise from neighbouring-pixel differences (robust to how much of the crop is ink; a global MAD is not:
    # an ink-heavy crop is bimodal and its MAD measures the glyph, not the noise).
    d = np.abs(np.diff(g, axis=1)).ravel()
    mad = float(np.median(d)) * 1.4826 / np.sqrt(2) if d.size else 0.0
    p1, p99 = (float(v) for v in np.percentile(g, [1, 99]))
    thr = max(SIGNAL_ABS_MIN, SIGNAL_NOISE_K * max(mad, 1.0))
    n_sig = int(max(np.count_nonzero(g < med - thr), np.count_nonzero(g > med + thr)))
    need = max(MIN_SIGNAL_PX, int(np.ceil(MIN_SIGNAL_FRAC * g.size)))
    stats.update(raw_min=lo, raw_max=hi, raw_range=hi - lo, median=med, noise_mad=round(mad, 3),
                 robust_contrast=p99 - p1, signal_thr=thr, signal_px=n_sig, signal_px_needed=need)
    if hi - lo <= UNIFORM_RANGE:
        return {'readable': False, 'status': 'unreadable', 'reason': f'uniform (raw range {hi - lo:.0f})', 'stats': stats}
    if n_sig < need:
        return {'readable': False, 'status': 'unreadable',
                'reason': f'no_signal ({n_sig} px beyond +/-{thr:.1f} of median, need {need})', 'stats': stats}
    if p99 - p1 < LOW_CONTRAST:
        return {'readable': True, 'status': 'low_contrast',
                'reason': f'robust contrast {p99 - p1:.0f} < {LOW_CONTRAST}; accepted, review', 'stats': stats}
    return {'readable': True, 'status': 'ok', 'reason': '', 'stats': stats}


class Recognizer:
    """Loads the saved Phase 1 artifacts once; predicts folder IDs for PIL crops behind the readability gate."""

    def __init__(self, artifacts_dir, device='cpu'):
        art = Path(artifacts_dir)
        self.artifacts = art
        self.class_index = json.loads((art / 'class_index.json').read_text())
        self.cfg = json.loads((art / 'preprocess.json').read_text())
        ck = torch.load(art / 'best_model.pt', map_location='cpu', weights_only=True)
        if ck['class_index_folder_ids'] != self.class_index['folder_ids']:
            raise SystemExit('class_index.json does not match the checkpoint')
        self.ckpt_meta = {'epoch': ck['epoch'], 'val_macro_f1': ck['val_macro_f1']}
        self.device = torch.device(device)
        self.model = SmallCNN(**ck['model_args'])
        self.model.load_state_dict(ck['model_state'])
        self.model.to(self.device).eval()
        self.folder_ids = self.class_index['folder_ids']

    @torch.no_grad()
    def predict_pil(self, img, topk=3):
        a = assess_crop(img)
        out = {'status': a['status'], 'reason': a['reason'], 'stats': a['stats'], 'top': []}
        if not a['readable']:
            return out
        x = to_tensor(preprocess_pil(img, self.cfg), self.cfg).unsqueeze(0).to(self.device)
        prob = torch.softmax(self.model(x), 1)[0].cpu()
        t = prob.topk(topk)
        out['top'] = [(self.folder_ids[i], float(s)) for s, i in zip(t.values.tolist(), t.indices.tolist())]
        return out

    @torch.no_grad()
    def predict_many(self, imgs, topk=3, batch=256):
        """Same gate and output format as predict_pil, for many crops in one forward pass per batch."""
        outs, todo = [], []
        for k, img in enumerate(imgs):
            a = assess_crop(img)
            outs.append({'status': a['status'], 'reason': a['reason'], 'stats': a['stats'], 'top': []})
            if a['readable']:
                todo.append((k, to_tensor(preprocess_pil(img, self.cfg), self.cfg)))
        for i in range(0, len(todo), batch):
            chunk = todo[i:i + batch]
            x = torch.stack([t for _, t in chunk]).to(self.device)
            prob = torch.softmax(self.model(x), 1).cpu()
            t = prob.topk(topk, dim=1)
            for (k, _), vals, idxs in zip(chunk, t.values.tolist(), t.indices.tolist()):
                outs[k]['top'] = [(self.folder_ids[j], float(s)) for s, j in zip(vals, idxs)]
        return outs

    @torch.no_grad()
    def predict_unguarded(self, img, topk=3):
        """Phase 1 behaviour (no gate). Used ONLY by the regression script to document the old bug."""
        x = to_tensor(preprocess_pil(img, self.cfg), self.cfg).unsqueeze(0).to(self.device)
        prob = torch.softmax(self.model(x), 1)[0].cpu()
        t = prob.topk(topk)
        return [(self.folder_ids[i], float(s)) for s, i in zip(t.values.tolist(), t.indices.tolist())]
