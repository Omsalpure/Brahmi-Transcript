"""Phase 5 recogniser: Phase 4 factorised network + a 'glyph / not a glyph' head + temperature calibration.

    .venv\\Scripts\\python.exe -I -X utf8 src\\recognition\\page_ocr\\recognizer5.py train --variant <name> --manifest <csv> [--epochs 20]
    .venv\\Scripts\\python.exe -I -X utf8 src\\recognition\\page_ocr\\recognizer5.py calibrate --ckpt models\\page_ocr\\recognizer_<name>\\best.pt

Why: Phase 4 read every crop as some akshara with high confidence (texture at Barabar, extra lines at Sarnath, 81%
wrong but only 1 of 49 flagged on the Sarnath close-up). The glyph head is trained on negatives (stone/plaster/paper
texture, between-line strips, crops straddling two glyphs) so non-text can be rejected; the three character heads
get per-head temperatures fitted on validation-site real crops (Lumbini) so the reported probabilities are calibrated.

Training data (manifest rows, all provenance-tracked): Phase 4 rows (clean dataset glyphs, 1925 rubbing plates,
Lumbini validation photo crops), Phase 5 real stone-photo crops from training sites (datasets/page_ocr/real_crops), Noto print
renders (synthetic_print) and Phase 4 synthetic carved/rubbing crops (synthetic). Test sites never enter.
"""
import sys, json, csv, math, random, argparse, time
from pathlib import Path

import numpy as np
import cv2
from PIL import Image
import torch, torch.nn as nn, torch.nn.functional as F

ROOT = Path(__file__).resolve().parents[3]
for p in (ROOT / 'src', ROOT / 'src' / 'recognition' / 'glyph_detector', ROOT / 'src' / 'recognition' / 'glyph_baseline', ROOT / 'src' / 'recognition' / 'photo_preprocessing'):
    sys.path.insert(0, str(p))
import factor_model as fm                            # noqa: E402
from factor_model import CONS_V, VOWELS, compose, factorise, prep, augment, load_grey, read_manifest   # noqa: E402

ART = ROOT / 'models' / 'page_ocr'
NEG_SOURCES = [ROOT / 'datasets/page_ocr' / 'synthetic' / 'negatives' / 'negatives.json',
               ROOT / 'datasets/page_ocr' / 'synthetic' / 'pages' / 'pages_clear.json',
               ROOT / 'datasets/glyph_detector' / 'synthetic' / 'pages' / 'pages.json']


def build_from_ckpt(ck):
    """Model of the right architecture for a checkpoint (Phase 4 FactorNet, Phase 5 FactorNet5, Phase 6 ResNet-18)."""
    arch = ck.get('arch', 'FactorNet')
    if arch == 'FactorNetR18':
        p6 = str(ROOT / 'src' / 'recognition' / 'inscription_ocr')
        if p6 not in sys.path:
            sys.path.insert(0, p6)
        from recognizer6 import FactorNetR18
        return FactorNetR18(pretrained=False, dropout=ck['model_args'].get('dropout', 0.3))
    if arch == 'FactorNet6':
        p6 = str(ROOT / 'src' / 'recognition' / 'inscription_ocr')
        if p6 not in sys.path:
            sys.path.insert(0, p6)
        from recognizer6 import FactorNet6
        return FactorNet6(**{k: v for k, v in ck['model_args'].items() if k in ('width', 'dropout')})
    if arch == 'FactorNet5':
        return FactorNet5(**{k: v for k, v in ck['model_args'].items() if k in ('width', 'dropout')})
    return fm.FactorNet(**ck['model_args'])


class FactorNet5(fm.FactorNet):
    def __init__(self, width=32, dropout=0.3):
        super().__init__(width, dropout)
        self.glyph = nn.Linear(8 * width, 2)

    def forward(self, x):
        h = self.features(x)
        return self.cons(h), self.vow(h), self.anus(h), self.glyph(h)


# ---------------- negatives ----------------
class NegSampler:
    """Random non-glyph crops: texture windows (negative pages), strips between text lines, and windows straddling
    two neighbouring glyphs (centre on the gap) from synthetic pages with exact boxes."""

    def __init__(self, seed=5):
        self.pages = []
        for f in NEG_SOURCES:
            if f.exists():
                self.pages += json.loads(f.read_text(encoding='utf-8'))
        self.rng = np.random.default_rng(seed); self.cache = {}

    def img(self, k):
        if k not in self.cache:
            a = cv2.imread(str(ROOT / self.pages[k]['path']), cv2.IMREAD_GRAYSCALE)
            self.cache[k] = a
            if len(self.cache) > 400:
                self.cache.pop(next(iter(self.cache)))
        return self.cache[k]

    def sample(self):
        rng = self.rng
        for _ in range(20):
            k = int(rng.integers(0, len(self.pages))); m = self.pages[k]; a = self.img(k)
            if a is None:
                continue
            H, W = a.shape; gh = max(8, m.get('glyph_h', 40))
            lines = [L for L in m.get('lines', []) if L]
            if not lines:                                       # pure texture
                h = int(gh * rng.uniform(0.7, 1.5)); w = int(h * rng.uniform(0.5, 1.3))
            else:
                mode = rng.random()
                L = lines[int(rng.integers(0, len(lines)))]
                if mode < 0.45 and len(L) >= 2:                 # straddle two glyphs
                    i = int(rng.integers(0, len(L) - 1)); b1, b2 = L[i], L[i + 1]
                    cx = (b1[2] + b2[0]) / 2; cy = (b1[1] + b1[3] + b2[1] + b2[3]) / 4
                    h = int((b1[3] - b1[1]) * rng.uniform(0.9, 1.2)); w = int(h * rng.uniform(0.6, 1.0))
                    x0, y0 = int(cx - w / 2), int(cy - h / 2)
                    crop = a[max(0, y0):y0 + h, max(0, x0):x0 + w]
                    if crop.size > 64:
                        return Image.fromarray(crop)
                    continue
                else:                                           # strip between / outside lines
                    ys = sorted(((b[1] + b[3]) / 2) for L2 in lines for b in L2)
                    h = int(gh * rng.uniform(0.8, 1.3)); w = int(h * rng.uniform(0.5, 1.2))
                    y = int(rng.integers(0, max(1, H - h)))
                    if any(abs(y + h / 2 - yy) < 0.9 * gh for yy in ys):
                        continue
            if h < 6 or w < 6 or H <= h or W <= w:
                continue
            y0 = int(rng.integers(0, H - h)); x0 = int(rng.integers(0, W - w))
            crop = a[y0:y0 + h, x0:x0 + w]
            if crop.size > 64:
                return Image.fromarray(crop)
        return Image.fromarray(np.full((40, 40), 128, np.uint8))


class MixSet(torch.utils.data.Dataset):
    def __init__(self, rows, n, neg_frac, seed=42):
        self.rows, self.n, self.neg_frac, self.seed = rows, n, neg_frac, seed
        self.neg = NegSampler(seed); self.epoch = 0
        kinds = [r['source_kind'] for r in rows]
        share = {'clean': 0.18, 'rubbing_plate': 0.22, 'photo': 0.10, 'photo_real': 0.22, 'synthetic': 0.13, 'synthetic_print': 0.15}
        present = set(kinds); tot = sum(share.get(k, 0.1) for k in present)
        cnt = {k: kinds.count(k) for k in present}
        w = np.array([share.get(k, 0.1) / tot / cnt[k] for k in kinds]); self.p = w / w.sum()

    def __len__(self):
        return self.n

    def __getitem__(self, i):
        rng = np.random.default_rng((self.seed * 1000003 + self.epoch * 7919 + i) & 0xffffffff)
        if rng.random() < self.neg_frac:
            im = augment(self.neg.sample(), rng, strong=True)
            return prep(im), 0, 0, 0, 0, 0
        r = self.rows[int(rng.choice(len(self.rows), p=self.p))]
        im = augment(load_grey(r['path']), rng, strong=r['source_kind'] != 'clean')
        return prep(im), CONS_V.index(r['cons']), VOWELS.index(r['vowel']), int(r['anus']), 1, 1


def val_groups(man):
    v = [r for r in man if r['split'] == 'validation']
    return {'clean': [r for r in v if r['source_kind'] == 'clean'],
            'rubbing_plate': [r for r in v if r['source_kind'] == 'rubbing_plate'],
            'photo_manual': [r for r in v if r['source_kind'] == 'photo' and r['label_status'] == 'manual_box'],
            'photo_auto': [r for r in v if r['source_kind'] == 'photo' and r['label_status'] != 'manual_box'],
            'photo_real': [r for r in v if r['source_kind'] == 'photo_real']}


@torch.no_grad()
def logits(model, rows, device, bs=256):
    xs = [prep(load_grey(r['path'])) for r in rows]
    outs = [[], [], [], []]
    model.eval()
    for i in range(0, len(xs), bs):
        o = model(torch.stack(xs[i:i + bs]).to(device))
        for k in range(4):
            outs[k].append(o[k].cpu())
    return [torch.cat(o) for o in outs]


def evaluate(model, rows, device):
    if not rows:
        return {}
    lc, lv, ln, lg = logits(model, rows, device)
    c = torch.tensor([CONS_V.index(r['cons']) for r in rows]); v = torch.tensor([VOWELS.index(r['vowel']) for r in rows])
    n = torch.tensor([int(r['anus']) for r in rows])
    ok = (lc.argmax(1) == c) & (lv.argmax(1) == v) & (ln.argmax(1) == n)
    return dict(n=len(rows), akshara_acc=ok.float().mean().item(), glyph_rate=(lg.argmax(1) == 1).float().mean().item())


@torch.no_grad()
def neg_reject_rate(model, device, n=600, seed=99):
    s = NegSampler(seed); xs = torch.stack([prep(s.sample()) for _ in range(n)]).to(device)
    model.eval(); lg = model(xs)[3]
    return (lg.argmax(1) == 0).float().mean().item()


def train(a):
    torch.manual_seed(a.seed); random.seed(a.seed); np.random.seed(a.seed)
    man = []
    for m in a.manifest:
        man += read_manifest(ROOT / m)
    tr = [r for r in man if r['split'] == 'train' and (a.synthetic or r['source_kind'] not in ('synthetic', 'synthetic_print'))]
    tr = [r for r in tr if factorise(r['label']) is not None]
    va = {k: v for k, v in val_groups(man).items() if v}
    out = ART / f'recognizer_{a.variant}'; out.mkdir(parents=True, exist_ok=True)
    device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
    model = FactorNet5(a.width, a.dropout).to(device)
    if a.init:
        ck = torch.load(ROOT / a.init, map_location='cpu', weights_only=True)
        missing = model.load_state_dict(ck['model_state'], strict=False); print('init from', a.init, missing, flush=True)
    ds = MixSet(tr, a.steps * a.batch, a.neg_frac, a.seed)
    dl = torch.utils.data.DataLoader(ds, batch_size=a.batch, shuffle=False, num_workers=0, drop_last=True)
    opt = torch.optim.AdamW(model.parameters(), lr=a.lr, weight_decay=5e-4)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=a.lr, epochs=a.epochs, steps_per_epoch=a.steps, pct_start=0.15)
    best, hist = -1, []
    for ep in range(1, a.epochs + 1):
        ds.epoch = ep; model.train(); t = time.time(); tl = 0
        for x, c, v, n, g, pos in dl:
            x, c, v, n, g, pos = (t_.to(device) for t_ in (x, c, v, n, g, pos))
            oc, ov, on, og = model(x)
            m = pos.bool()
            loss = F.cross_entropy(og, g)
            if m.any():
                loss = loss + F.cross_entropy(oc[m], c[m]) + F.cross_entropy(ov[m], v[m]) + 0.5 * F.cross_entropy(on[m], n[m])
            opt.zero_grad(set_to_none=True); loss.backward(); opt.step(); sched.step(); tl += loss.item()
        ev = {k: evaluate(model, rows, device) for k, rows in va.items()}
        real = [ev[k]['akshara_acc'] for k in ('rubbing_plate', 'photo_manual', 'photo_auto', 'photo_real') if k in ev]
        sel = float(np.mean(real)) if real else 0
        rej = neg_reject_rate(model, device)
        row = dict(epoch=ep, loss=round(tl / a.steps, 4), seconds=round(time.time() - t, 1), select=round(sel, 4), neg_reject=round(rej, 4),
                   **{f'{k}_{m_}': round(v2, 4) for k, e in ev.items() for m_, v2 in e.items() if m_ != 'n'})
        hist.append(row); print(json.dumps(row), flush=True)
        if sel > best:
            best = sel
            torch.save(dict(model_state=model.state_dict(), model_args=dict(width=a.width, dropout=a.dropout), epoch=ep, select=sel,
                            cons=CONS_V, vowels=VOWELS, variant=a.variant, synthetic=bool(a.synthetic), manifest=a.manifest,
                            temperature=[1.0, 1.0, 1.0], arch='FactorNet5'), out / 'best.pt')
    (out / 'history.json').write_text(json.dumps(hist, indent=1), encoding='utf-8')
    kinds = [r['source_kind'] for r in tr]
    cfg = dict(vars(a), n_train=len(tr), n_train_by_kind={k: kinds.count(k) for k in set(kinds)}, n_val={k: len(v) for k, v in va.items()},
               best_select=best, selection='mean akshara accuracy over validation-site (Lumbini) real crop groups')
    (out / 'config.json').write_text(json.dumps(cfg, indent=1), encoding='utf-8')
    print('best', best, '->', out / 'best.pt')
    calibrate(argparse.Namespace(ckpt=str((out / 'best.pt').relative_to(ROOT)), manifest=a.manifest))


def calibrate(a):
    """Per-head temperature by minimising NLL on validation-site real crops (Lumbini plate + photo)."""
    ck = torch.load(ROOT / a.ckpt, map_location='cpu', weights_only=True)
    device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
    model = build_from_ckpt(ck); model.load_state_dict(ck['model_state']); model.to(device)
    man = []
    for m in (a.manifest if isinstance(a.manifest, list) else [a.manifest]):
        man += read_manifest(ROOT / m)
    rows = [r for g, v in val_groups(man).items() if g != 'clean' for r in v]
    lc, lv, ln, lg = logits(model, rows, device)
    tg = [torch.tensor([CONS_V.index(r['cons']) for r in rows]), torch.tensor([VOWELS.index(r['vowel']) for r in rows]),
          torch.tensor([int(r['anus']) for r in rows])]
    # one shared temperature for the three heads, minimising the NLL of the joint (consonant, vowel, anusvara) label:
    # the reported akshara probability is the product of the three heads, so they are calibrated together
    def jnll(T):
        return sum(F.cross_entropy(L / T, y).item() for L, y in zip((lc, lv, ln), tg))
    T_nll = min((jnll(T), T) for T in np.arange(0.5, 6.01, 0.05))[1]
    Ts = None
    # expected calibration error of the joint top-1 before/after
    def ece(T):
        pc = F.softmax(lc / T[0], 1); pv = F.softmax(lv / T[1], 1); pn = F.softmax(ln / T[2], 1)
        conf = pc.max(1).values * pv.max(1).values * pn.max(1).values
        ok = ((pc.argmax(1) == tg[0]) & (pv.argmax(1) == tg[1]) & (pn.argmax(1) == tg[2])).float()
        e = 0
        for lo in np.arange(0, 1, 0.1):
            m = (conf >= lo) & (conf < lo + 0.1)
            if m.any():
                e += m.float().mean().item() * abs(conf[m].mean().item() - ok[m].mean().item())
        return round(e, 4), round(conf.mean().item(), 4), round(ok.mean().item(), 4)
    # standard temperature scaling: the shared temperature minimising the joint NLL on validation-site real crops.
    # (Choosing T by ECE on only ~100 crops would sharpen the model, the opposite of what failed in Phase 4; the
    # ECE-optimal value is reported for reference.) Slight under-confidence is the safe direction here: an
    # uncertain sign is flagged and not used to build meaning.
    grid = [round(float(T), 2) for T in np.arange(0.5, 4.01, 0.05)]
    T_ece = min(grid, key=lambda T: (ece([T, T, T])[0], abs(T - 1)))
    Ts = [round(float(T_nll), 2)] * 3
    rep = dict(n=len(rows), temperature=Ts, temperature_ece_optimal=T_ece, ece_before=ece([1, 1, 1]), ece_after=ece(Ts),
               ece_fields='(expected calibration error, mean joint top-1 confidence, joint top-1 accuracy)')
    ck['temperature'] = Ts; ck['calibration'] = rep
    torch.save(ck, ROOT / a.ckpt)
    print('calibration', json.dumps(rep))
    return rep


class EnsembleRecognizer:
    """Phase 6: average of several recognisers (log-probabilities of each head averaged, glyph probability averaged).
    selected.json 'recognizer' may be a list of checkpoints."""

    def __init__(self, ckpts, device=None):
        self.members = [Recognizer5(c, device) for c in ckpts]
        self.meta = dict(members=[str(c) for c in ckpts])

    def raw(self, imgs, bs=512):
        outs = [m.raw(imgs, bs) for m in self.members]
        if outs[0] is None:
            return None
        k = len(outs)
        subs = [m.last_sub for m in self.members if getattr(m, 'last_sub', None) is not None]
        self.last_sub = (torch.logsumexp(torch.stack(subs), 0) - math.log(len(subs))) if subs else None
        lc = torch.logsumexp(torch.stack([o[0] for o in outs]), 0) - math.log(k)
        lv = torch.logsumexp(torch.stack([o[1] for o in outs]), 0) - math.log(k)
        ln = torch.logsumexp(torch.stack([o[2] for o in outs]), 0) - math.log(k)
        pg = torch.stack([o[3] for o in outs]).mean(0)
        return lc, lv, ln, pg

    predict_many = None
    p_glyph = None


class Recognizer5:
    """Inference: predict_many(grey PIL crops) -> [{'top': [(iast, p)...], 'p_glyph': float, 'status', 'reason'}]."""

    def __init__(self, ckpt, device=None):
        ck = torch.load(ckpt, map_location='cpu', weights_only=True)
        self.arch = ck.get('arch', 'FactorNet')
        self.model = build_from_ckpt(ck)
        self.model.load_state_dict(ck['model_state']); self.model.eval()
        self.device = torch.device(device or ('cuda' if torch.cuda.is_available() else 'cpu')); self.model.to(self.device)
        self.T = ck.get('temperature', [1.0, 1.0, 1.0])
        self.meta = {k: v for k, v in ck.items() if k != 'model_state'}

    @torch.no_grad()
    def raw(self, imgs, bs=512):
        """Returns (consonant, vowel, anusvara log-probs, glyph prob); a conjunct model also sets self.last_sub."""
        lc, lv, ln, pg, ls = [], [], [], [], []
        for i in range(0, len(imgs), bs):
            x = torch.stack([prep(im) for im in imgs[i:i + bs]]).to(self.device)
            o = self.model(x)
            lc.append(F.log_softmax(o[0] / self.T[0], 1).cpu()); lv.append(F.log_softmax(o[1] / self.T[1], 1).cpu())
            ln.append(F.log_softmax(o[2] / self.T[2], 1).cpu())
            pg.append(F.softmax(o[3], 1)[:, 1].cpu() if len(o) >= 4 else torch.ones(len(x)))
            if len(o) >= 5:
                ls.append(F.log_softmax(o[4] / self.T[0], 1).cpu())
        self.last_sub = torch.cat(ls) if ls else None
        if not lc:
            return None
        return torch.cat(lc), torch.cat(lv), torch.cat(ln), torch.cat(pg)

    def predict_many(self, imgs, k=3):
        from recognizer import assess_crop
        res = [None] * len(imgs); ok = []
        for i, im in enumerate(imgs):
            a = assess_crop(im)
            res[i] = {'status': a['status'], 'reason': a['reason'], 'top': [], 'p_glyph': 0.0}
            if a['readable']:
                ok.append(i)
        if ok:
            lc, lv, ln, pg = self.raw([imgs[i] for i in ok])
            ls = getattr(self, 'last_sub', None)
            if ls is not None:
                p6 = str(ROOT / 'src' / 'recognition' / 'inscription_ocr')
                if p6 not in sys.path:
                    sys.path.insert(0, p6)
                from clusters import topk_aksharas2
            for j, i in enumerate(ok):
                res[i]['top'] = topk_aksharas2(lc[j], lv[j], ln[j], ls[j], k) if ls is not None else fm.topk_aksharas(lc[j], lv[j], ln[j], k)
                res[i]['p_glyph'] = float(pg[j])
        return res

    def p_glyph(self, imgs):
        r = self.raw(imgs)
        return r[3].numpy() if r is not None else np.zeros(0)


def main():
    ap = argparse.ArgumentParser(); sub = ap.add_subparsers(dest='cmd', required=True)
    t = sub.add_parser('train')
    t.add_argument('--variant', required=True); t.add_argument('--manifest', nargs='+', required=True)
    t.add_argument('--synthetic', type=int, default=1); t.add_argument('--epochs', type=int, default=20)
    t.add_argument('--steps', type=int, default=200); t.add_argument('--batch', type=int, default=128)
    t.add_argument('--lr', type=float, default=2e-3); t.add_argument('--width', type=int, default=32)
    t.add_argument('--dropout', type=float, default=0.3); t.add_argument('--seed', type=int, default=42)
    t.add_argument('--neg-frac', type=float, default=0.2); t.add_argument('--init', default='')
    c = sub.add_parser('calibrate'); c.add_argument('--ckpt', required=True); c.add_argument('--manifest', nargs='+', required=True)
    a = ap.parse_args()
    if a.cmd == 'train':
        train(a)
    else:
        calibrate(a)


if __name__ == '__main__':
    main()


EnsembleRecognizer.predict_many = Recognizer5.predict_many
EnsembleRecognizer.p_glyph = Recognizer5.p_glyph
