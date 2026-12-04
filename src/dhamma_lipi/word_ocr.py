"""Dhamma Lipi Photo mode: a photo of a word (or a full name) -> reading -> vocabulary entry, with no boxes or corrections.

UI-independent. Stages (each callable on its own):
  1. locate(): text finding from the Phase 6 engine (scale and orientation search, text-line filter).
  2. recognise(): Phase 7 recogniser (models/word_ocr/selected) on every glyph crop -> per-glyph log-probabilities for
     consonant, subjoined consonant, vowel sign and modifier, and the raw reading (best valid akshara per glyph).
  3. match(): vocabulary matching. Every list word is aligned to the glyphs (DP; an unexplained extra glyph and a
     missing akshara are penalised). All costs are GAPS: cost above each glyph's best reading, so a gap is >= 0 and the
     total gap of a word is the sum of its per-glyph gaps. A list word is accepted only when
       * the photo is readable: mean best-reading probability >= MIN_MEAN_P;
       * the best-fitting list word (lowest total gap over ALL list words) has total gap <= MAX_GAP_TOTAL and every
         per-glyph gap <= MAX_GAP_PER_GLYPH: every akshara must be about as likely as the best reading of its glyph;
       * no other list word fits within MARGIN of it; otherwise the answer is "ambiguous" with up to three words.
     Otherwise the result is the raw reading with "not in the list" (confident glyphs) or "not readable".
The decision is the pure function decide_read() / decide_word() over the inputs read() records in result['replay'], so
src/recognition/word_ocr_training/tune_thresholds.py replays exactly this rule on the development report. Thresholds are chosen there on development
images only and stored in models/word_ocr/selected/selected.json ("thresholds"; DEFAULT_T until then).
"""
import sys, json, math, time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]          # repository root (code is in src/)
for p in (ROOT / 'src', ROOT / 'src' / 'recognition' / 'glyph_detector', ROOT / 'src' / 'recognition' / 'page_ocr', ROOT / 'src' / 'recognition' / 'inscription_ocr', ROOT / 'src' / 'recognition' / 'word_ocr_training'):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from brahmi_transcript.script import brahmi_to_tokens, iast_to_brahmi    # noqa: E402
from dhamma_lipi.vocab import loose_key                                   # noqa: E402,F401

SELECTED = ROOT / 'models' / 'word_ocr' / 'selected' / 'selected.json'
MIN_GLYPH_DIV = 30          # smallest letter height searched = image short side / 30 (Phase 6 pages: / 70)
# MIN_MEAN_P 0.4: on the first development run every correct word had mean_p >= 0.46 and every false match <= 0.22
DEFAULT_T = dict(MAX_GAP_PER_GLYPH=3.0, MAX_GAP_TOTAL=5.0, MARGIN=1.0, EXTRA_GLYPH=3.0, MISSING_AKS=9.0, READABLE_P=0.5,
                 MIN_GLYPH_P=0.35, MIN_MEAN_P=0.4, SPLIT_PEN=1.0, FRAG_PEN=1.0)
DECISION_KEYS = ('MAX_GAP_PER_GLYPH', 'MAX_GAP_TOTAL', 'MARGIN', 'MIN_MEAN_P', 'READABLE_P', 'MIN_GLYPH_P')
REPLAY_SPAN = 4.0           # candidates within this total gap of the best are recorded: exact replay for MARGIN <= 4
TOP_CANDS = 5               # candidates always recorded, and the only ones read()'s words / diagnostics carry (the full
                            # span, up to thousands on a noisy word, stays in read()['replay'] only)
MAX_ONE_GLYPH_W = 1.6       # single-glyph fallback: ink at most 1.6 x as wide as tall (two aksharas are about 2 x)


# ---------------- decision rule (pure; replayed by src/recognition/word_ocr_training/tune_thresholds.py) ----------------
def passes(c, T):
    return c['gap'] <= T['MAX_GAP_TOTAL'] and c['worst_glyph_gap'] <= T['MAX_GAP_PER_GLYPH']


def decide_word(word, T):
    """word = dict(candidates, mean_p, mean_pg) as match_word records it (candidates: one per entry, sorted by total gap,
    every entry within REPLAY_SPAN of the best) -> (status, entry_ids). The best-fitting list word must pass the gap tests
    itself (a worse word that passes does not stand in for it), and every other entry within MARGIN is a rival."""
    cands = word['candidates']
    if cands and word['mean_p'] >= T['MIN_MEAN_P'] and passes(cands[0], T):
        best = cands[0]
        rivals = [c['entry_id'] for c in cands[1:] if c['gap'] - best['gap'] < T['MARGIN']]
        if rivals:
            return 'ambiguous', [best['entry_id']] + rivals[:2]
        return 'match', [best['entry_id']]
    confident = word['mean_p'] >= T['READABLE_P'] and word.get('mean_pg', 1.0) >= T['MIN_GLYPH_P']
    return ('not_in_list' if confident else 'unreadable'), []


def decide_line(parts, whole, T):
    """parts: the words the spacing rule cut one line into; whole: the same glyphs read as one word (None for a one-word
    line). -> (merged, [(status, entry_ids)] per part, or one item for the merged word)."""
    d = [decide_word(p, T) for p in parts]
    if whole is None or len(parts) < 2 or all(s == 'match' for s, _ in d):
        return False, d
    s, ids = decide_word(whole, T)
    if s != 'match':
        return False, d
    # The spacing rule may have cut one word in two. One list word replaces the parts only when it explains some glyph
    # of every part (no part is dropped as unexplained glyphs) and fits the line at least as well as the parts' own best
    # list words together.
    w = whole['candidates'][0]; skipped = set(w.get('skipped', [])); start = 0
    for p in parts:
        if all(i in skipped for i in range(start, start + p['n_glyphs'])):
            return False, d
        start += p['n_glyphs']
    if w['gap'] > sum(p['candidates'][0]['gap'] if p['candidates'] else math.inf for p in parts):
        return False, d
    return True, [(s, ids)]


def decide_name(names, words, T):
    """names: name candidates as read() records them (sorted by total gap); words: the photo's words (decision inputs).
    -> name_id or None. Same evidence rules as a word: readable words, every word of the best-fitting name passes the gap
    tests, and no other name fits within MARGIN (two names that fit about equally -> no name; the words are shown)."""
    if not words or not names or any(w['mean_p'] < T['MIN_MEAN_P'] for w in words):   # 1 word: unsplit name
        return None
    best = names[0]
    if not all(passes(x, T) for x in best['words']):
        return None
    if any(n['gap'] - best['gap'] < T['MARGIN'] for n in names[1:]):
        return None
    return best['name_id']


def decide_read(replay, T):
    """Whole-photo decision from read()['replay'] -> dict(name=name_id|None, lines=[(merged, [(status, entry_ids)])])."""
    lines = [decide_line(L['parts'], L.get('whole'), T) for L in replay['lines']]
    parts = [p for L in replay['lines'] for p in L['parts']]
    return dict(name=decide_name(replay.get('names') or [], parts, T), lines=lines)


def _decision_inputs(r):
    """The fields of a match_word result that decide_word / decide_line use (what read() records for replay)."""
    return dict(mean_p=r['mean_p'], mean_pg=r['mean_pg'], n_glyphs=r['n_glyphs'], candidates=r['candidates'])


def _check(cancelled):
    if cancelled():
        from brahmi_transcript.page_ocr import OCRError
        raise OCRError('cancelled')


def _gpu_failure(e):
    """True for an error the CPU fallback can fix: CUDA out of memory, or a CUDA / cuBLAS / cuDNN allocation or launch
    failure (another program holds the GPU; e.g. CUBLAS_STATUS_ALLOC_FAILED has no 'out of memory' in its text)."""
    m = str(e).lower()
    return any(k in m for k in ('out of memory', 'alloc_failed', 'cublas', 'cudnn', 'cuda error', 'cuda driver', 'cuda runtime'))


def word_factors(brahmi):
    """Brahmi word -> list of factor tuples, or None if any akshara is outside the recogniser's label space."""
    from labels7 import factorise7
    toks = brahmi_to_tokens(brahmi)
    out = []
    for t in toks:
        if t['kind'] == 'space':
            continue
        if t['kind'] != 'aks':
            return None
        f = factorise7(t['alts'][0][0])
        if f is None:
            return None
        out.append(f)
    return out or None


class Recognizer7:
    def __init__(self, ckpt, device=None):
        import torch
        from recognizer7 import FactorNet7
        ck = torch.load(ckpt, map_location='cpu', weights_only=True)
        self.model = FactorNet7(**ck['model_args']); self.model.load_state_dict(ck['model_state']); self.model.eval()
        self.device = torch.device(device or ('cuda' if torch.cuda.is_available() else 'cpu')); self.model.to(self.device)
        self.set_labels(ck['cons'], ck['sub'], ck['vowels'], ck['mods'])
        self.T = ck.get('temperature', [1.0, 1.0, 1.0, 1.0])

    def set_labels(self, cons, sub, vowels, mods):
        self.cons, self.sub, self.vowels, self.mods = cons, sub, vowels, mods
        self._ix = [{x: i for i, x in enumerate(L)} for L in (cons, sub, vowels, mods)]

    def logprobs(self, crops, bs=256):
        """-> list of dict(c, s, v, m: np log-prob arrays, pg: glyph probability)."""
        import torch, torch.nn.functional as F
        from factor_model import prep
        out = []
        with torch.no_grad():
            for i in range(0, len(crops), bs):
                x = torch.stack([prep(c) for c in crops[i:i + bs]]).to(self.device)
                oc, ov, om, og, os_ = self.model(x)
                lc = F.log_softmax(oc / self.T[0], 1).cpu().numpy(); lv = F.log_softmax(ov / self.T[1], 1).cpu().numpy()
                lm = F.log_softmax(om / self.T[2], 1).cpu().numpy(); ls = F.log_softmax(os_ / self.T[3], 1).cpu().numpy()
                pg = F.softmax(og, 1)[:, 1].cpu().numpy()
                for j in range(len(lc)):
                    out.append(dict(c=lc[j], s=ls[j], v=lv[j], m=lm[j], pg=float(pg[j])))
        return out

    def best(self, lp):
        """Best akshara under the label constraints: an independent vowel ('V') has no subjoined consonant, so the best
        non-V consonant with the best subjoined consonant competes with V + 'none' (taking each head's argmax on its own
        is not the best valid akshara when V wins the consonant head). -> (factors, log-prob)."""
        c, s = lp['c'], lp['s']
        ci, si = int(np.argmax(c)), int(np.argmax(s))
        V, none = self._ix[0].get('V'), self._ix[1]['none']
        if V is not None:
            cn = c.copy(); cn[V] = -np.inf; ci_n = int(np.argmax(cn))
            ci, si = (ci_n, si) if c[ci_n] + s[si] >= c[V] + s[none] else (V, none)
        vi = int(np.argmax(lp['v'])); mi = int(np.argmax(lp['m']))
        # same summation order as score(), so the best reading itself has a gap of exactly 0
        return (self.cons[ci], self.sub[si], self.vowels[vi], self.mods[mi]), float(lp['c'][ci] + lp['s'][si] + lp['v'][vi] + lp['m'][mi])

    def score(self, lp, f):
        ic, is_, iv, im = self._ix
        return float(lp['c'][ic[f[0]]] + lp['s'][is_[f[1]]] + lp['v'][iv[f[2]]] + lp['m'][im[f[3]]])


def iast_of(f):
    from labels7 import compose7
    return compose7(*f)


class WordOCR:
    def __init__(self, vocab, selected=SELECTED, device=None):
        from brahmi_transcript.learned_ocr5 import LearnedOCR5
        sel = json.loads(Path(selected).read_text(encoding='utf-8'))
        self.selected = sel
        self.page = LearnedOCR5(sel['page_engine'], device)
        self.page.min_glyph_div = MIN_GLYPH_DIV        # a word photo: letters are at least 1/30 of the short side
        self.rec = Recognizer7(ROOT / sel['recognizer'], device)
        self.device_note = None                         # set by to_cpu()
        self.T = dict(DEFAULT_T); self.T.update(sel.get('thresholds', {}))
        self.build_index(vocab)

    def build_index(self, vocab):
        """Factorised list words (headwords and listed alternate forms) by length, and names (no torch needed)."""
        self.vocab = vocab
        self.entries = []                                   # (entry_id, brahmi, factors)
        for r in vocab.rows:
            for form in [r['dhamma_lipi']] + [x for x in (r.get('alt_forms') or '').split(';') if x]:
                f = word_factors(form)                      # listed alternate forms are read like headwords
                if f:
                    self.entries.append((r['entry_id'], form, f))
        self.by_len = {}
        for e in self.entries:
            self.by_len.setdefault(len(e[2]), []).append(e)
        self.names = [(n, [word_factors(w) for w in words]) for n, words in vocab.name_forms]
        self.name_by_id = {n['name_id']: n for n in vocab.names}

    def to_cpu(self):
        """Move every model to the CPU (used after a CUDA memory / allocation error; results are the same, only slower)."""
        import gc, torch
        from brahmi_transcript.learned_ocr5 import LearnedOCR5
        gc.collect()
        if torch.cuda.is_available():
            try:
                torch.cuda.empty_cache()
            except RuntimeError:                           # the CUDA context itself may be the thing that failed
                pass
        self.page = LearnedOCR5(self.selected['page_engine'], 'cpu'); self.page.min_glyph_div = MIN_GLYPH_DIV
        self.rec = Recognizer7(ROOT / self.selected['recognizer'], 'cpu')
        self.device_note = 'cpu (the GPU was not available)'

    # ---- stage 1 + 2 ----
    def _single_glyph(self, path):
        """Fallback for a one-akshara word: the page text finder needs two glyphs on a line, so a photo of a single
        akshara (𑀘 'and', 𑀩𑁂 'two') would otherwise be 'no text'. The ink of a plain-background photo is taken as one
        glyph when it is compact (width <= MAX_ONE_GLYPH_W x height), is not two ink blocks side by side, and the
        recogniser's glyph head accepts it. The box is in full-image pixels, like the normal path."""
        import cv2
        from PIL import Image
        from brahmi_transcript.page_ocr import load_image
        g = np.asarray(load_image(path).convert('L'))
        s = min(1.0, 600 / max(g.shape))
        if s < 1:
            g = cv2.resize(g, (max(1, int(g.shape[1] * s)), max(1, int(g.shape[0] * s))), interpolation=cv2.INTER_AREA)
        b = cv2.GaussianBlur(g, (3, 3), 0)
        best = None
        for inv in (False, True):
            src = 255 - b if inv else b                     # dark ink on light paper in both polarities (what prep expects)
            _, th = cv2.threshold(src, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
            ratio = th.mean() / 255
            if not (0.003 < ratio < 0.3):
                continue
            n, lab, st, _ = cv2.connectedComponentsWithStats(th, 8)
            H, W = th.shape
            keep = [i for i in range(1, n) if st[i, 4] >= 0.0008 * H * W and st[i, 0] > 0 and st[i, 1] > 0
                    and st[i, 0] + st[i, 2] < W and st[i, 1] + st[i, 3] < H]
            if not keep:
                continue
            x0 = min(st[i, 0] for i in keep); y0 = min(st[i, 1] for i in keep)
            x1 = max(st[i, 0] + st[i, 2] for i in keep); y1 = max(st[i, 1] + st[i, 3] for i in keep)
            h = y1 - y0
            if h < 12 or (x1 - x0) > MAX_ONE_GLYPH_W * h or self._two_blocks(np.isin(lab[y0:y1, x0:x1], keep), h):
                continue
            p = int(0.15 * h)
            crop = src[max(0, y0 - p):y1 + p, max(0, x0 - p):x1 + p]
            cand = (ratio, crop, [float(v) / s for v in (x0, y0, x1, y1)])
            if best is None or ratio < best[0]:
                best = cand
        if best is None:
            return None
        lp = self.rec.logprobs([Image.fromarray(np.ascontiguousarray(best[1]))])[0]
        if lp['pg'] < 0.6:
            return None
        f, sc = self.rec.best(lp)
        return [[[dict(box=best[2], lp=lp, best=f, best_cost=-sc, p_best=math.exp(sc), pg=lp['pg'])]]]

    RESCUE_MAX = 3              # ink pieces re-admitted per line at most (more candidates = texture: none is taken)
    RESCUE_PG = 0.6             # the word recogniser's glyph head must accept a re-admitted piece (as in _single_glyph)

    def _rescue(self, gray, L, glyph_h):
        """The page text finder was trained on inscriptions and sometimes drops a thin letter of a printed word (Noto's
        𑀭 is a vertical stroke whose detector core is tiny) or a letter at the end of the line. On the text line's band,
        ink pieces between 0.4 and 1.6 letter heights tall that no glyph box covers are cropped like the others and kept
        when the Phase 7 glyph head accepts them. L: [(det_box, crop_box, PIL crop, p_glyph)] sorted by x -> the same
        with the re-admitted pieces inserted (det_box = dict(p=0, rescued=True))."""
        import cv2
        from PIL import Image
        if not L:
            return L
        H, W = gray.shape
        bxs = [bx for _, bx, _, _ in L]
        y0 = max(0, int(min(b[1] for b in bxs))); y1 = min(H, int(max(b[3] for b in bxs)))
        x0 = max(0, int(min(b[0] for b in bxs) - glyph_h)); x1 = min(W, int(max(b[2] for b in bxs) + glyph_h))
        strip = gray[y0:y1, x0:x1]
        if strip.size == 0 or int(strip.max()) - int(strip.min()) < 20:
            return L
        _, th = cv2.threshold(cv2.GaussianBlur(strip, (3, 3), 0), 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
        if th.mean() > 127:                                 # light letters on a dark ground: ink is the minority class
            th = 255 - th
        n, _, st, _ = cv2.connectedComponentsWithStats(th, 8)
        found = []
        for i in range(1, n):
            cx0, cy0, cw, ch = int(st[i, 0]) + x0, int(st[i, 1]) + y0, int(st[i, 2]), int(st[i, 3])
            if not (0.4 * glyph_h <= ch <= 1.6 * glyph_h and 2 <= cw <= 1.2 * glyph_h):
                continue
            covered = max((min(cx0 + cw, b[2]) - max(cx0, b[0])) / cw for b in bxs)
            if covered >= 0.5:
                continue
            found.append((cx0, cy0, cx0 + cw, cy0 + ch))
        if not found or len(found) > self.RESCUE_MAX:
            return L
        crops, boxes = [], []
        for (a, b, c, d) in found:
            pw, ph = int(0.12 * (c - a)), int(0.12 * (d - b))
            X0, Y0, X1, Y1 = max(0, a - pw), max(0, b - ph), min(W, c + pw), min(H, d + ph)
            if X1 - X0 < 4 or Y1 - Y0 < 4:
                continue
            boxes.append([X0, Y0, X1, Y1]); crops.append(Image.fromarray(np.ascontiguousarray(gray[Y0:Y1, X0:X1])))
        if not crops:
            return L
        lps = self.rec.logprobs(crops)
        extra = [(dict(p=0.0, rescued=True), bx, c, lp['pg']) for bx, c, lp in zip(boxes, crops, lps) if lp['pg'] >= self.RESCUE_PG]
        return sorted(L + extra, key=lambda it: it[1][0]) if extra else L

    @staticmethod
    def _two_blocks(mask, h):
        """True when the ink splits, at an empty column gap >= 0.08 x height, into two or more blocks each at least
        0.35 x height wide (two aksharas side by side; a dot such as anusvara or visarga is narrower)."""
        cols = mask.any(0); min_gap = max(2, int(0.08 * h)); blocks, run, gap = [], 0, 0
        for on in cols:
            if on:
                if gap >= min_gap and run:
                    blocks.append(run); run = 0
                run += 1; gap = 0
            else:
                gap += 1
        if run:
            blocks.append(run)
        return sum(w >= 0.35 * h for w in blocks) >= 2

    def recognise(self, path, cancelled=lambda: False, save_dir=None):
        from brahmi_transcript.page_ocr import OCRError
        try:
            loc = self.page.locate(path, save_dir=save_dir, cancelled=cancelled)
        except OCRError as e:
            if str(e) == 'cancelled':
                raise
            _check(cancelled)
            one = self._single_glyph(path)
            if one is None:
                raise
            bx = one[0][0][0]['box']
            return one, dict(rotation=0, glyph_h=float(bx[3] - bx[1]), single_glyph_fallback=True)
        words = []                                        # list of lines -> list of words -> list of glyph dicts
        loc['rescued'] = 0
        for L in loc['lines']:
            _check(cancelled)
            n0 = len(L); L = self._rescue(loc['gray'], L, loc['glyph_h']); loc['rescued'] += len(L) - n0
            crops = [c for _, _, c, _ in L]
            lps = self.rec.logprobs(crops)
            widths = [bx[2] - bx[0] for _, bx, _, _ in L]; pitch = float(np.median(widths)) if widths else 1
            line, cur, prev = [], [], None
            for (b, bx, c, pg6), lp in zip(L, lps):
                if prev is not None and bx[0] - prev > 0.9 * pitch and cur:
                    line.append(cur); cur = []
                f, s = self.rec.best(lp)
                cur.append(dict(box=bx, lp=lp, best=f, best_cost=-s, p_best=math.exp(s), pg=max(lp['pg'], pg6)))
                prev = bx[2]
            if cur:
                line.append(cur)
            words.append(line)
        return words, loc

    # ---- stage 3 ----
    def _align(self, glyphs, facs, memo=None):
        """DP explaining the glyphs by the akshara factors of one word, in gap units (cost above each glyph's best
        reading): match = -score - best_cost, split = split cost - both glyphs' best costs, unexplained glyph = its extra
        cost, missing akshara = MISSING_AKS. All steps are >= 0.
        -> (total gap, per-step gaps along the path (sum == total), indices of the glyphs no akshara explains).
        memo: a dict shared by calls on the same glyph list (per-glyph scores repeat across list words)."""
        memo = {} if memo is None else memo
        n, k = len(glyphs), len(facs); D = float(self.T['MISSING_AKS'])
        INF = math.inf

        def mg(i, f):
            v = memo.get((i, f))
            if v is None:
                v = memo[(i, f)] = max(0.0, float(-self.rec.score(glyphs[i]['lp'], f) - glyphs[i]['best_cost']))
            return v

        def sg(i, f):
            v = memo.get(('s', i, f))
            if v is None:
                v = memo[('s', i, f)] = max(0.0, float(self._split_cost(glyphs[i], glyphs[i + 1], f)
                                                  - glyphs[i]['best_cost'] - glyphs[i + 1]['best_cost']))
            return v
        xg = memo.get('x')
        if xg is None:
            xg = memo['x'] = [float(self._extra_cost(glyphs, i)) for i in range(n)]
        dp = [[INF] * (k + 1) for _ in range(n + 1)]; dp[0][0] = 0.0; bt = {}
        for i in range(n + 1):
            for j in range(k + 1):
                d0 = dp[i][j]
                if d0 == INF:
                    continue
                if i < n and j < k:
                    c = d0 + mg(i, facs[j])
                    if c < dp[i + 1][j + 1]:
                        dp[i + 1][j + 1] = c; bt[(i + 1, j + 1)] = (i, j, 'm')
                if i + 1 < n and j < k and facs[j][1] != 'none':
                    # a cluster drawn as dead consonant + consonant (side by side) and cut into two glyphs
                    c = d0 + sg(i, facs[j])
                    if c < dp[i + 2][j + 1]:
                        dp[i + 2][j + 1] = c; bt[(i + 2, j + 1)] = (i, j, 's')
                if i < n:
                    c = d0 + xg[i]                                                              # unexplained glyph
                    if c < dp[i + 1][j]:
                        dp[i + 1][j] = c; bt[(i + 1, j)] = (i, j, 'x')
                if j < k:
                    c = d0 + D
                    if c < dp[i][j + 1]:
                        dp[i][j + 1] = c; bt[(i, j + 1)] = (i, j, 'd')
        gaps, skipped, i, j = [], [], n, k
        while (i, j) != (0, 0):
            pi, pj, op = bt[(i, j)]
            if op == 'm':
                gaps.append(mg(pi, facs[pj]))
            elif op == 's':
                gaps.append(sg(pi, facs[pj]))
            elif op == 'x':
                gaps.append(xg[pi]); skipped.append(pi)
            else:
                gaps.append(D)
            i, j = pi, pj
        return float(dp[n][k]), gaps[::-1], skipped[::-1]

    def _extra_cost(self, glyphs, i):
        """Gap for a glyph no akshara explains (on top of its own best reading, which then is not used).
        A glyph that mostly overlaps a neighbour (a second detection of part of a conjunct or vowel sign) costs
        FRAG_PEN + EXTRA_GLYPH x (glyph prob x best-reading prob): cheap for a weak partial reading, but a confidently
        read akshara costs about as much as a separate one. A separate glyph costs EXTRA_GLYPH x (0.5 + glyph prob)."""
        g = glyphs[i]; b = g['box']; w = max(1.0, b[2] - b[0])
        for j in (i - 1, i + 1):
            if 0 <= j < len(glyphs):
                o = glyphs[j]['box']
                if (min(b[2], o[2]) - max(b[0], o[0])) / w >= 0.5:
                    return self.T['FRAG_PEN'] + self.T['EXTRA_GLYPH'] * g['pg'] * g['p_best']
        return self.T['EXTRA_GLYPH'] * (0.5 + g['pg'])

    def _split_cost(self, g1, g2, f):
        """Cost of reading cluster akshara f = (c1, c2, v, m) from two glyphs: g1 shows c1 (its subjoined consonant,
        vowel sign and modifier are ignored, i.e. their best values are taken: a dead consonant carries a virama-like
        mark the recogniser was not trained on alone, and a crop of the first part often includes a piece of the second,
        which the subjoined head then reports), g2 shows c2 + v + m. g1's part is never better than g1's best reading,
        so the gap is >= 0."""
        r = self.rec; ic = r._ix[0]
        c1 = g1['lp']['c'][ic[f[0]]] + float(np.max(g1['lp']['s'])) + float(np.max(g1['lp']['v'])) + float(np.max(g1['lp']['m']))
        c2 = r.score(g2['lp'], (f[1], 'none', f[2], f[3])) if f[1] in ic else -1e9
        return -(c1 + c2) + self.T['SPLIT_PEN']

    def match_word(self, glyphs, cancelled=lambda: False):
        """-> dict(status='match'|'ambiguous'|'not_in_list'|'unreadable', entry_ids, reading_brahmi, reading_iast,
        n_glyphs, mean_p, mean_pg, candidates). candidates: one per entry (its best-fitting form), sorted by total gap,
        each dict(entry_id, brahmi, gap, worst_glyph_gap, skipped = glyph indices no akshara explains); all entries within
        REPLAY_SPAN of the best are kept (at least 5), so decide_word() on this dict reproduces the status exactly."""
        reading_iast = [iast_of(g['best']) for g in glyphs]
        reading = ''.join(iast_to_brahmi(a) for a in reading_iast)
        n = len(glyphs); per_entry = {}; memo = {}
        for L in range(max(1, n - 2), n + 2):
            for e_i, (eid, b, facs) in enumerate(self.by_len.get(L, [])):
                if e_i % 500 == 0:
                    _check(cancelled)
                tot, gaps, skipped = self._align(glyphs, facs, memo)
                c = (round(tot, 3), round(max(gaps), 3), eid, b, skipped)
                if eid not in per_entry or c[:2] < per_entry[eid][:2]:
                    per_entry[eid] = c
        cands = sorted(per_entry.values(), key=lambda c: c[:4])
        cands = [c for i_, c in enumerate(cands) if i_ < TOP_CANDS or c[0] <= cands[0][0] + REPLAY_SPAN]
        top = [dict(entry_id=c[2], brahmi=c[3], gap=c[0], worst_glyph_gap=c[1], skipped=c[4]) for c in cands]
        base = dict(reading_brahmi=reading, reading_iast=''.join(reading_iast), n_glyphs=n, candidates=top,
                    mean_p=round(float(np.mean([g['p_best'] for g in glyphs])), 3),
                    mean_pg=round(float(np.mean([g['pg'] for g in glyphs])), 3))
        status, ids = decide_word(base, self.T)
        return dict(base, status=status, entry_ids=ids)

    def read(self, path, cancelled=lambda: False, save_dir=None):
        """Full photo -> dict(status, words=[...], name=..., diagnostics, seconds, replay). status: 'ok' | 'no_text'.
        replay: the decision inputs (per line: parts and the merged line; name candidates) for decide_read(), with the
        full candidate lists. words and diagnostics['words'] carry only the top TOP_CANDS candidates of each word (they
        go to the saved log and the Diagnostics dialog), so decide_word() on them is not an exact replay."""
        from brahmi_transcript.page_ocr import OCRError
        t0 = time.perf_counter()
        try:
            try:
                lines, loc = self.recognise(path, cancelled, save_dir)
            except RuntimeError as e:                      # torch.OutOfMemoryError / AcceleratorError are RuntimeErrors
                if not _gpu_failure(e) or self.device_note:
                    raise
                self.to_cpu()                              # another program holds the GPU: continue on the CPU
                lines, loc = self.recognise(path, cancelled, save_dir)
        except OCRError as e:
            if str(e) == 'cancelled':
                raise
            return dict(status='no_text', message=str(e), words=[], seconds=round(time.perf_counter() - t0, 2))
        lines = [[w for w in line if w] for line in lines]
        lines = [line for line in lines if line]
        if not lines:
            return dict(status='no_text', message='No Dhamma Lipi letters were read in this photo.', words=[],
                        seconds=round(time.perf_counter() - t0, 2))
        line_res, replay = [], dict(lines=[], names=[])
        for line in lines:
            parts = [self.match_word(w, cancelled) for w in line]
            # the merged line is always scored (not only when a part fails) so the tuner can replay any thresholds
            whole = self.match_word([g for w in line for g in w], cancelled) if len(line) > 1 else None
            line_res.append((parts, whole))
            replay['lines'].append(dict(parts=[_decision_inputs(p) for p in parts],
                                        whole=_decision_inputs(whole) if whole else None))
        split_words = [w for line in lines for w in line]
        if split_words:                                   # also one unsplit run: the space may not be detected
            replay['names'] = self._name_candidates(split_words, cancelled)
        dec = decide_read(replay, self.T)
        results, groups = [], []
        for line, (parts, whole), (merged, _) in zip(lines, line_res, dec['lines']):
            if merged:                                     # the spacing rule had cut one word in two
                results.append(dict(whole, merged_from=len(line))); groups.append([g for w in line for g in w])
            else:
                results += parts; groups += line
        results = [dict(r, candidates=r['candidates'][:TOP_CANDS]) for r in results]   # full lists stay in replay
        diag = dict(rotation=loc['rotation'], glyph_h=round(loc['glyph_h'], 1), n_lines=len(lines),
                    single_glyph_fallback=bool(loc.get('single_glyph_fallback')), rescued_glyphs=int(loc.get('rescued', 0)),
                    device=self.device_note or str(getattr(self.rec, 'device', '')),
                    words=[dict(r, glyphs=[dict(best=iast_of(g['best']), p=round(g['p_best'], 3), p_glyph=round(g['pg'], 3)) for g in w])
                           for r, w in zip(results, groups)])
        name = self.name_by_id.get(dec['name']) if dec['name'] else None
        return dict(status='ok', words=results, name=name, diagnostics=diag, seconds=round(time.perf_counter() - t0, 2),
                    replay=replay)

    def _name_candidates(self, words, cancelled=lambda: False):
        """Names with as many words as the photo, each name word within the same length window as match_word
        (glyphs - 2 .. glyphs + 1 aksharas). -> sorted list of dict(name_id, gap (sum over words), words=[dict(gap,
        worst_glyph_gap)]), all within REPLAY_SPAN of the best (at least 5). Identical spellings are kept once."""
        by_name, memos = {}, [{} for _ in words]
        for n, facs in self.names:
            _check(cancelled)
            if any(f is None for f in facs):
                continue
            if len(facs) != len(words):
                if len(words) == 1 and len(facs) > 1:
                    # the photo's word space was not detected (साई सालपुरे read as one run of glyphs): align the whole
                    # run with the name's letters joined, under the same per-word gap rules
                    facs = [[a for f in facs for a in f]]
                else:
                    continue
            if any(not (max(1, len(g) - 2) <= len(f) <= len(g) + 1) for g, f in zip(words, facs)):
                continue
            ws = []
            for wi, (g, f) in enumerate(zip(words, facs)):
                tot, gaps, _ = self._align(g, f, memos[wi])
                ws.append(dict(gap=round(tot, 3), worst_glyph_gap=round(max(gaps), 3)))
            candidate = dict(name_id=n['name_id'], gap=round(sum(w['gap'] for w in ws), 3), words=ws)
            previous = by_name.get(n['name_id'])
            if previous is None or candidate['gap'] < previous['gap']:
                by_name[n['name_id']] = candidate
        out = sorted(by_name.values(), key=lambda d: (d['gap'], d['name_id']))
        return [d for i, d in enumerate(out) if i < TOP_CANDS or d['gap'] <= out[0]['gap'] + REPLAY_SPAN]
