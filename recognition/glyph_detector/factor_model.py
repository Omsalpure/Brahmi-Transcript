"""Factorised Brahmi akshara recogniser: consonant head x vowel-sign head x anusvara head.

An akshara = (consonant or 'V' for an independent vowel) + vowel sign + optional anusvara. Combinations never seen
as a whole (e.g. bhi = bh + i) can still be emitted, because each head is learned from all aksharas sharing that part.

    .venv\\Scripts\\python.exe -I -X utf8 src\\recognition\\glyph_detector\\factor_model.py train --variant <name> [--synthetic 0|1] [--epochs 30]
"""
import os
os.environ.setdefault('CUBLAS_WORKSPACE_CONFIG', ':4096:8')
import sys, json, csv, math, random, argparse, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'src')); sys.path.insert(0, str(ROOT / 'src' / 'recognition' / 'glyph_baseline')); sys.path.insert(0, str(ROOT / 'src' / 'recognition' / 'glyph_detector'))
import numpy as np
from PIL import Image, ImageFilter
import torch, torch.nn as nn, torch.nn.functional as F
from common import preprocess_pil, PREPROCESS_DEFAULT
from brahmi_transcript.script import CONS, CONS_BY_LEN, aks_key

CONS_V = CONS + ['V']                       # 'V' = independent vowel (no consonant)
VOWELS = ['a', 'ā', 'i', 'ī', 'u', 'ū', 'e', 'o']
ART = ROOT / 'models' / 'glyph_detector'


def factorise(iast):
    """'bhi' -> ('bh','i',0); 'naṃ' -> ('n','a',1); 'ā' -> ('V','ā',0). Clusters / unknown vowels -> None."""
    a = iast
    anus = 1 if a.endswith('ṃ') else 0
    a = a.rstrip('ṃḥ')
    c = next((x for x in CONS_BY_LEN if a.startswith(x)), '')
    rest = a[len(c):]
    if c and next((x for x in CONS_BY_LEN if rest.startswith(x)), None):
        return None                         # consonant cluster
    if rest not in VOWELS:
        return None
    return (c or 'V', rest, anus)


def compose(c, v, n):
    return ('' if c == 'V' else c) + v + ('ṃ' if n else '')


class FactorNet(nn.Module):
    def __init__(self, width=32, dropout=0.3):
        super().__init__()
        def block(i, o):
            return nn.Sequential(nn.Conv2d(i, o, 3, padding=1, bias=False), nn.BatchNorm2d(o), nn.ReLU(inplace=True),
                                 nn.Conv2d(o, o, 3, padding=1, bias=False), nn.BatchNorm2d(o), nn.ReLU(inplace=True), nn.MaxPool2d(2))
        w = width
        self.features = nn.Sequential(block(1, w), block(w, 2 * w), block(2 * w, 4 * w), block(4 * w, 8 * w),
                                      nn.AdaptiveAvgPool2d(1), nn.Flatten(), nn.Dropout(dropout))
        self.cons = nn.Linear(8 * w, len(CONS_V)); self.vow = nn.Linear(8 * w, len(VOWELS)); self.anus = nn.Linear(8 * w, 2)

    def forward(self, x):
        h = self.features(x)
        return self.cons(h), self.vow(h), self.anus(h)


def prep(img):
    """grey PIL crop (glyph darker than background) -> (1,64,64) tensor, same normalisation as Phase 1."""
    a = preprocess_pil(img.convert('L'), PREPROCESS_DEFAULT)
    return torch.from_numpy((a - 0.5) / 0.5).unsqueeze(0).float()


def topk_aksharas(lc, lv, ln, k=3):
    """log-softmax head outputs (1-D tensors) -> top-k (iast, prob) over the product space."""
    pc, pv, pn = lc.exp(), lv.exp(), ln.exp()
    tc = torch.topk(pc, 6); tv = torch.topk(pv, 4)
    cand = []
    for ci, p1 in zip(tc.indices.tolist(), tc.values.tolist()):
        for vi, p2 in zip(tv.indices.tolist(), tv.values.tolist()):
            for ni in (0, 1):
                cand.append((compose(CONS_V[ci], VOWELS[vi], ni), p1 * p2 * float(pn[ni])))
    cand.sort(key=lambda t: -t[1])
    return cand[:k]


class FactorRecognizer:
    """Inference wrapper: predict_many(grey PIL crops) -> [{'top': [(iast, p) x3], 'heads': ...}] with the blank gate."""

    def __init__(self, ckpt, device=None):
        ck = torch.load(ckpt, map_location='cpu', weights_only=True)
        self.model = FactorNet(**ck['model_args']); self.model.load_state_dict(ck['model_state']); self.model.eval()
        self.device = torch.device(device or ('cuda' if torch.cuda.is_available() else 'cpu')); self.model.to(self.device)
        self.meta = {k: v for k, v in ck.items() if k not in ('model_state',)}

    @torch.no_grad()
    def heads(self, imgs, bs=512):
        outs = []
        for i in range(0, len(imgs), bs):
            x = torch.stack([prep(im) for im in imgs[i:i + bs]]).to(self.device)
            c, v, n = self.model(x)
            outs.append((F.log_softmax(c, 1).cpu(), F.log_softmax(v, 1).cpu(), F.log_softmax(n, 1).cpu()))
        if not outs:
            return torch.zeros(0, len(CONS_V)), torch.zeros(0, len(VOWELS)), torch.zeros(0, 2)
        return tuple(torch.cat([o[k] for o in outs]) for k in range(3))

    def predict_many(self, imgs, k=3):
        from recognizer import assess_crop
        res = [None] * len(imgs); ok = []
        for i, im in enumerate(imgs):
            a = assess_crop(im)
            res[i] = {'status': a['status'], 'reason': a['reason'], 'top': []}
            if a['readable']:
                ok.append(i)
        if ok:
            lc, lv, ln = self.heads([imgs[i] for i in ok])
            for j, i in enumerate(ok):
                res[i]['top'] = topk_aksharas(lc[j], lv[j], ln[j], k)
        return res

    def logp_of(self, imgs):
        """For alignment: function iast -> (n,) log P(akshara) under the factorised model."""
        lc, lv, ln = self.heads(imgs)
        def get(iast):
            f = factorise(iast)
            if f is None:
                return np.full(len(imgs), math.log(1e-6))
            c, v, n = f
            return (lc[:, CONS_V.index(c)] + lv[:, VOWELS.index(v)] + ln[:, n]).numpy()
        return get


LEN_V = {'a': 'ā', 'ā': 'a', 'i': 'ī', 'ī': 'i', 'u': 'ū', 'ū': 'u'}
CONS_ALT = {'t': ['ṭ'], 'ṭ': ['t'], 'd': ['ḍ'], 'ḍ': ['d'], 'n': ['ṇ'], 'ṇ': ['n'], 'th': ['ṭh'], 'ṭh': ['th'], 'dh': ['ḍh'],
            'ḍh': ['dh'], 's': ['ś', 'ṣ'], 'ś': ['s', 'ṣ'], 'ṣ': ['s', 'ś'], 'l': ['r'], 'r': ['l']}


def tolerant_variants(iast):
    """Spellings the 1925 scan text cannot distinguish (vowel length, retroflex/dental, sibilants, r/l)."""
    f = factorise(iast)
    if f is None:
        return []
    c, v, n = f
    cs = [c] + CONS_ALT.get(c, []); vs = [v] + ([LEN_V[v]] if v in LEN_V else [])
    return [(cc, vv, n) for cc in cs for vv in vs if cc in CONS_V]


class FactorEmitter:
    """Alignment emitter using grey crops; scores a reference akshara as the best of its tolerant spelling variants."""
    by = 'iast'

    def __init__(self, ckpt):
        self.r = FactorRecognizer(ckpt); self.name = 'factor:' + str(ckpt)

    def prepare(self, items):
        imgs = [Image.open(ROOT / it['grey']).convert('L') for it in items]
        self.lc, self.lv, self.ln = self.r.heads(imgs)
        self.n = len(imgs); self._cache = {}
        self.joint = (self.lc[:, :, None, None] + self.lv[:, None, :, None] + self.ln[:, None, None, :]).reshape(self.n, -1).numpy()

    def col(self, iast):
        if iast not in self._cache:
            vs = tolerant_variants(iast)
            if not vs:
                self._cache[iast] = (np.full(self.n, math.log(1e-6)), None, [])
            else:
                M = np.stack([(self.lc[:, CONS_V.index(c)] + self.lv[:, VOWELS.index(v)] + self.ln[:, n]).numpy() for c, v, n in vs], 1)
                self._cache[iast] = (M.max(1), M.argmax(1), vs)
        return self._cache[iast][0]

    def variant(self, iast, i):
        lp, am, vs = self._cache[iast]
        return compose(*vs[am[i]]) if vs else iast


# ------------------------------------------------------------------ data
def augment(img, rng, strong=True):
    """Photometric + small geometric changes only (no flips; rotation at most 6 degrees)."""
    im = img.convert('L')
    if rng.random() < 0.8:
        a = np.asarray(im, dtype=np.float32)
        g = rng.uniform(0.6, 1.6); a = 255 * (a / 255) ** g
        c = rng.uniform(0.5, 1.2); a = 128 + (a - 128) * c + rng.uniform(-30, 30)
        if strong and rng.random() < 0.5:
            a += rng.normal(0, rng.uniform(2, 14), a.shape)
        im = Image.fromarray(a.clip(0, 255).astype(np.uint8))
    if rng.random() < 0.4:
        im = im.filter(ImageFilter.GaussianBlur(rng.uniform(0.3, 1.4)))
    if rng.random() < 0.6:
        w, h = im.size; s = rng.uniform(0.88, 1.12)
        im = im.rotate(rng.uniform(-6, 6), resample=Image.BILINEAR, expand=False, fillcolor=int(np.median(np.asarray(im))))
        im = im.resize((max(4, int(w * s)), max(4, int(h * rng.uniform(0.9, 1.1)))), Image.BILINEAR)
    if strong and rng.random() < 0.3:                    # damage: erase a random patch with background colour
        a = np.asarray(im).copy(); h, w = a.shape
        ph, pw = int(h * rng.uniform(0.1, 0.3)), int(w * rng.uniform(0.1, 0.3))
        y, x = rng.integers(0, max(1, h - ph)), rng.integers(0, max(1, w - pw))
        a[y:y + ph, x:x + pw] = int(np.median(a)); im = Image.fromarray(a)
    return im


_IMG_CACHE = {}


def load_grey(path):
    im = _IMG_CACHE.get(path)
    if im is None:
        im = Image.open(ROOT / path).convert('L'); im.load()
        if max(im.size) > 160:                       # crops are normalised to 56 px later; keep memory small
            im.thumbnail((160, 160))
        _IMG_CACHE[path] = im
    return im


class CropSet(torch.utils.data.Dataset):
    def __init__(self, rows, train, seed=42):
        self.rows, self.train = rows, train; self.seed = seed; self.epoch = 0

    def __len__(self):
        return len(self.rows)

    def __getitem__(self, i):
        r = self.rows[i]
        im = load_grey(r['path'])
        if self.train:
            rng = np.random.default_rng(hash((self.seed, self.epoch, i)) & 0xffffffff)
            im = augment(im, rng, strong=r['source_kind'] != 'clean')
        return prep(im), CONS_V.index(r['cons']), VOWELS.index(r['vowel']), int(r['anus'])


def read_manifest(p):
    with open(p, encoding='utf-8-sig') as f:
        return list(csv.DictReader(f))


def evaluate(model, rows, device, bs=256):
    if not rows:
        return {}
    ds = CropSet(rows, train=False); dl = torch.utils.data.DataLoader(ds, batch_size=bs, shuffle=False, num_workers=0)
    model.eval(); C = V = N = A = 0; n = 0
    with torch.no_grad():
        for x, c, v, a in dl:
            oc, ov, on = model(x.to(device))
            pc, pv, pa = oc.argmax(1).cpu(), ov.argmax(1).cpu(), on.argmax(1).cpu()
            C += (pc == c).sum().item(); V += (pv == v).sum().item(); N += (pa == a).sum().item()
            A += ((pc == c) & (pv == v) & (pa == a)).sum().item(); n += len(c)
    return dict(n=n, akshara_acc=A / n, cons_acc=C / n, vowel_acc=V / n, anus_acc=N / n)


def train(args):
    torch.manual_seed(args.seed); random.seed(args.seed); np.random.seed(args.seed)
    man = read_manifest(ROOT / args.manifest)
    tr = [r for r in man if r['split'] == 'train' and (args.synthetic or r['source_kind'] != 'synthetic')]
    va = {'clean': [r for r in man if r['split'] == 'validation' and r['source_kind'] == 'clean'],
          'rubbing_plate': [r for r in man if r['split'] == 'validation' and r['source_kind'] == 'rubbing_plate'],
          'photo_manual': [r for r in man if r['split'] == 'validation' and r['source_kind'] == 'photo' and r['label_status'] == 'manual_box'],
          'photo_auto': [r for r in man if r['split'] == 'validation' and r['source_kind'] == 'photo' and r['label_status'] != 'manual_box']}
    out = ART / f'recognizer_{args.variant}'; out.mkdir(parents=True, exist_ok=True)
    device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
    model = FactorNet(args.width, args.dropout).to(device)
    # balance sources: clean / real / synthetic sampled so that real crops are not drowned out
    kinds = [r['source_kind'] for r in tr]
    wk = {k: 1.0 / max(1, kinds.count(k)) for k in set(kinds)}
    share = {'clean': 0.3, 'rubbing_plate': 0.35, 'photo': 0.15, 'synthetic': 0.35 if args.synthetic else 0}
    present = {k for k in set(kinds)}; tot = sum(share[k] for k in present)
    weights = [wk[k] * share[k] / tot for k in kinds]
    steps = args.steps_per_epoch
    sampler = torch.utils.data.WeightedRandomSampler(weights, num_samples=steps * args.batch, replacement=True,
                                                     generator=torch.Generator().manual_seed(args.seed))
    ds = CropSet(tr, train=True, seed=args.seed)
    dl = torch.utils.data.DataLoader(ds, batch_size=args.batch, sampler=sampler, num_workers=0, drop_last=True)
    opt = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=5e-4)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=args.lr, epochs=args.epochs, steps_per_epoch=steps, pct_start=0.15)
    best, hist = -1, []
    for ep in range(1, args.epochs + 1):
        ds.epoch = ep; model.train(); t = time.time(); tl = 0
        for x, c, v, a in dl:
            x, c, v, a = x.to(device), c.to(device), v.to(device), a.to(device)
            oc, ov, on = model(x)
            loss = F.cross_entropy(oc, c) + F.cross_entropy(ov, v) + 0.5 * F.cross_entropy(on, a)
            opt.zero_grad(set_to_none=True); loss.backward(); opt.step(); sched.step(); tl += loss.item()
        ev = {k: evaluate(model, rows, device) for k, rows in va.items() if rows}
        real = [ev[k]['akshara_acc'] for k in ('rubbing_plate', 'photo_manual', 'photo_auto') if k in ev]
        sel = float(np.mean(real)) if real else ev.get('clean', {}).get('akshara_acc', 0)
        row = dict(epoch=ep, loss=tl / steps, seconds=round(time.time() - t, 1), select=sel, **{f'{k}_{m}': round(v2, 4)
                   for k, e in ev.items() for m, v2 in e.items() if m != 'n'})
        hist.append(row); print(json.dumps(row), flush=True)
        if sel > best:
            best = sel
            torch.save(dict(model_state=model.state_dict(), model_args=dict(width=args.width, dropout=args.dropout), epoch=ep,
                            select=sel, cons=CONS_V, vowels=VOWELS, variant=args.variant, synthetic=bool(args.synthetic),
                            manifest=args.manifest), out / 'best.pt')
    (out / 'history.json').write_text(json.dumps(hist, indent=1), encoding='utf-8')
    cfg = dict(vars(args), n_train=len(tr), n_train_by_kind={k: kinds.count(k) for k in set(kinds)},
               n_val={k: len(v) for k, v in va.items()}, best_select=best,
               selection='mean akshara accuracy over validation-site real crop groups (Lumbini plate, Lumbini photo manual boxes, Lumbini photo automatic aligned crops)')
    (out / 'config.json').write_text(json.dumps(cfg, indent=1), encoding='utf-8')
    print('best', best, '->', out / 'best.pt')


def main():
    ap = argparse.ArgumentParser(); sub = ap.add_subparsers(dest='cmd', required=True)
    t = sub.add_parser('train')
    t.add_argument('--variant', required=True); t.add_argument('--manifest', default='datasets/glyph_detector/manifests/recognizer.csv')
    t.add_argument('--synthetic', type=int, default=1); t.add_argument('--epochs', type=int, default=30)
    t.add_argument('--steps-per-epoch', type=int, default=200); t.add_argument('--batch', type=int, default=128)
    t.add_argument('--lr', type=float, default=2e-3); t.add_argument('--width', type=int, default=32)
    t.add_argument('--dropout', type=float, default=0.3); t.add_argument('--seed', type=int, default=42)
    a = ap.parse_args()
    if a.cmd == 'train':
        train(a)


if __name__ == '__main__':
    main()
