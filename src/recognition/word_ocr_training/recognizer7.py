"""Phase 7 recogniser: factorised akshara classifier for Dhamma Lipi words.

    .venv\\Scripts\\python.exe -I -X utf8 src\\recognition\\word_ocr_training\\recognizer7.py --variant p7a --epochs 14

An akshara = first consonant (or 'V' = independent vowel) x subjoined consonant (or none) x vowel sign x modifier.
Against Phase 6 (p6b_conj) the vowel head adds ai, au and vocalic r, and the modifier head adds visarga:
  VOWELS7 = a ā i ī u ū e o ai au ṛ        MODS7 = none, anusvara (ṃ), visarga (ḥ)
Three-consonant clusters and dead (virama-final) consonants stay outside the label space (words containing them are
marked photo-unsupported in the vocabulary).
Initialised from models/inscription_ocr/recognizer_p6b_conj (features and the consonant/subjoined/glyph heads; the old 8 vowel
rows and 2 modifier rows are copied). Training adds rendered vocabulary aksharas in the two TRAINING fonts
(Noto Sans Brahmi, Segoe UI Historic): datasets/word_ocr/train_render/manifest.csv, made by src/recognition/word_ocr_training/make_train_render.py.
"""
import sys, json, random, argparse, time, math
from pathlib import Path

import numpy as np
import torch, torch.nn as nn, torch.nn.functional as F

ROOT = Path(__file__).resolve().parents[3]
for p in (ROOT / 'src', ROOT / 'src' / 'recognition' / 'glyph_detector', ROOT / 'src' / 'recognition' / 'page_ocr', ROOT / 'src' / 'recognition' / 'inscription_ocr', ROOT / 'src' / 'recognition' / 'word_ocr_training', ROOT / 'src' / 'recognition' / 'glyph_baseline', ROOT / 'src' / 'recognition' / 'photo_preprocessing'):
    sys.path.insert(0, str(p))
import factor_model as fm                                       # noqa: E402
from factor_model import CONS_V, prep, augment, load_grey, read_manifest   # noqa: E402
import recognizer5 as r5                                        # noqa: E402
from clusters import SUB                                        # noqa: E402
from brahmi_transcript.script import CONS_BY_LEN                # noqa: E402

from labels7 import VOWELS7, MODS7, factorise7, compose7, CONS_V as _CV, SUB as _SUB   # noqa: E402
assert _CV == CONS_V and _SUB == SUB
NONE = SUB.index('none')
ART = ROOT / 'models' / 'word_ocr'
BASE_MANIFESTS = ['datasets/glyph_detector/manifests/recognizer_r1.csv', 'datasets/page_ocr/synthetic/crops_print_manifest.csv',
                  'datasets/inscription_ocr/real/train/manifest_checked.csv', 'datasets/inscription_ocr/real/dev/manifest_checked.csv',
                  'datasets/inscription_ocr/synthetic_clusters/manifest.csv']
P7_MANIFESTS = ['datasets/word_ocr/train_render/manifest.csv']


class FactorNet7(nn.Module):
    def __init__(self, width=32, dropout=0.3):
        super().__init__()
        base = fm.FactorNet(width, dropout)
        self.features = base.features
        d = 8 * width
        self.cons = nn.Linear(d, len(CONS_V)); self.sub = nn.Linear(d, len(SUB)); self.vow = nn.Linear(d, len(VOWELS7))
        self.mod = nn.Linear(d, len(MODS7)); self.glyph = nn.Linear(d, 2)

    def forward(self, x):
        h = self.features(x)
        return self.cons(h), self.vow(h), self.mod(h), self.glyph(h), self.sub(h)


def init_from_p6(model, path):
    full = torch.load(ROOT / path, map_location='cpu', weights_only=True)
    if full.get('arch') == 'FactorNet7':                 # continue from a Phase 7 checkpoint: same heads, load as is
        model.load_state_dict(full['model_state']); return
    ck = full['model_state']
    own = model.state_dict()
    for k, v in ck.items():
        if k.startswith('features.') or k.startswith(('cons.', 'sub.', 'glyph.')):
            if k in own and own[k].shape == v.shape:
                own[k] = v
    for k in ('vow.weight', 'vow.bias'):
        own[k][:8] = ck[k][:8]
    for k in ('anus.weight', 'anus.bias'):
        own[k.replace('anus', 'mod')][:2] = ck[k][:2]
    model.load_state_dict(own)


def row_label(r):
    """manifest row -> (cons, sub, vowel, mod) indices or None."""
    if r.get('label'):
        f = factorise7(r['label'])
        if f:
            return CONS_V.index(f[0]), SUB.index(f[1]), VOWELS7.index(f[2]), MODS7.index(f[3])
    try:
        return (CONS_V.index(r['cons']), SUB.index(r.get('sub') or 'none'), VOWELS7.index(r['vowel']), int(r['anus']))
    except (ValueError, KeyError):
        return None


class MixSet7(torch.utils.data.Dataset):
    SHARE = {'clean': 0.14, 'rubbing_plate': 0.12, 'photo_real': 0.08, 'synthetic': 0.08, 'synthetic_print': 0.14,
             'render_p7': 0.44}

    def __init__(self, rows, n, neg_frac, seed=42, boost_rare=1.0):
        self.rows = [r for r in rows if r['_lab'] is not None]
        self.n, self.neg_frac, self.seed, self.epoch = n, neg_frac, seed, 0
        self.neg = r5.NegSampler(seed)
        kinds = [r['source_kind'] for r in self.rows]; present = set(kinds)
        tot = sum(self.SHARE.get(k, 0.05) for k in present); cnt = {k: kinds.count(k) for k in present}
        w = np.array([self.SHARE.get(k, 0.05) / tot / cnt[k] for k in kinds])
        # conjuncts (subjoined consonant) and modifiers (anusvara, visarga) are about a tenth of the crops and were the
        # weakest classes of p7a (Segoe conjunct aksharas 86 %, anusvara 89 % on validation renders): sample them more
        rare = np.array([r['_lab'][1] != NONE or r['_lab'][3] != 0 for r in self.rows])
        w = w * np.where(rare, boost_rare, 1.0); self.p = w / w.sum()

    def __len__(self):
        return self.n

    def __getitem__(self, i):
        rng = np.random.default_rng((self.seed * 1000003 + self.epoch * 7919 + i) & 0xffffffff)
        if rng.random() < self.neg_frac:
            return prep(augment(self.neg.sample(), rng, strong=True)), 0, NONE, 0, 0, 0, 0
        r = self.rows[int(rng.choice(len(self.rows), p=self.p))]
        im = load_grey(r['path'])
        if r['source_kind'] in ('clean', 'synthetic', 'rubbing_plate', 'synthetic_print', 'render_p7') and rng.random() < 0.2:
            from recognizer6 import relief
            im = relief(im.convert('L'), rng)
        im = augment(im, rng, strong=r['source_kind'] != 'clean')
        c, s, v, m = r['_lab']
        return prep(im), c, s, v, m, 1, 1


@torch.no_grad()
def evaluate(model, rows, device, bs=256):
    rows = [r for r in rows if r['_lab'] is not None]
    if not rows:
        return {}
    model.eval(); ok = 0
    for i in range(0, len(rows), bs):
        x = torch.stack([prep(load_grey(r['path'])) for r in rows[i:i + bs]]).to(device)
        oc, ov, om, og, os_ = model(x)
        lab = torch.tensor([r['_lab'] for r in rows[i:i + bs]], device=device)
        ok += ((oc.argmax(1) == lab[:, 0]) & (os_.argmax(1) == lab[:, 1]) & (ov.argmax(1) == lab[:, 2]) & (om.argmax(1) == lab[:, 3])).sum().item()
    return dict(n=len(rows), akshara_acc=ok / len(rows))


def load_rows():
    man = []
    for m in BASE_MANIFESTS + P7_MANIFESTS:
        if (ROOT / m).exists():
            man += read_manifest(ROOT / m)
    for r in man:
        r['_lab'] = row_label(r)
    return man


def train(a):
    torch.manual_seed(a.seed); random.seed(a.seed); np.random.seed(a.seed)
    man = load_rows()
    tr = [r for r in man if r['split'] == 'train']
    va = {k: [r for r in v if r['_lab'] is not None] for k, v in r5.val_groups(man).items()}
    va['render_p7'] = [r for r in man if r['split'] == 'validation' and r['source_kind'] == 'render_p7']
    va = {k: v for k, v in va.items() if v}
    out = ART / f'recognizer_{a.variant}'; out.mkdir(parents=True, exist_ok=True)
    device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
    model = FactorNet7(a.width, a.dropout)
    if a.init:
        init_from_p6(model, a.init)
    model.to(device)
    ds = MixSet7(tr, a.steps * a.batch, a.neg_frac, a.seed, a.boost_rare)
    dl = torch.utils.data.DataLoader(ds, batch_size=a.batch, shuffle=False, num_workers=0, drop_last=True)
    opt = torch.optim.AdamW(model.parameters(), lr=a.lr, weight_decay=5e-4)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=a.lr, epochs=a.epochs, steps_per_epoch=a.steps, pct_start=0.15)
    best, hist = -1, []
    for ep in range(1, a.epochs + 1):
        ds.epoch = ep; model.train(); t = time.time(); tl = 0
        for x, c, s, v, m, g, pos in dl:
            x, c, s, v, m, g, pos = (t_.to(device) for t_ in (x, c, s, v, m, g, pos))
            oc, ov, om, og, os_ = model(x)
            msk = pos.bool(); loss = F.cross_entropy(og, g)
            if msk.any():
                loss = loss + F.cross_entropy(oc[msk], c[msk], label_smoothing=0.05) + F.cross_entropy(ov[msk], v[msk], label_smoothing=0.05) \
                    + 0.5 * F.cross_entropy(om[msk], m[msk]) + F.cross_entropy(os_[msk], s[msk])
            opt.zero_grad(set_to_none=True); loss.backward(); opt.step(); sched.step(); tl += loss.item()
        ev = {k: evaluate(model, rows, device) for k, rows in va.items()}
        # selection: printed renders (validation words) and real/handwritten groups weigh equally
        keys = [k for k in ('render_p7', 'clean', 'rubbing_plate', 'photo_real') if k in ev]
        sel = float(np.mean([ev[k]['akshara_acc'] for k in keys])) if keys else 0
        row = dict(epoch=ep, loss=round(tl / a.steps, 4), seconds=round(time.time() - t, 1), select=round(sel, 4),
                   **{f'{k}_acc': round(e['akshara_acc'], 4) for k, e in ev.items()})
        hist.append(row); print(json.dumps(row), flush=True)
        if sel > best:
            best = sel
            torch.save(dict(model_state=model.state_dict(), model_args=dict(width=a.width, dropout=a.dropout), arch='FactorNet7',
                            epoch=ep, select=sel, cons=CONS_V, sub=SUB, vowels=VOWELS7, mods=MODS7, variant=a.variant,
                            manifests=BASE_MANIFESTS + P7_MANIFESTS, temperature=[1.0, 1.0, 1.0, 1.0]), out / 'best.pt')
    (out / 'history.json').write_text(json.dumps(hist, indent=1), encoding='utf-8')
    kinds = [r['source_kind'] for r in tr]
    (out / 'config.json').write_text(json.dumps(dict(vars(a), n_train=len(tr), n_train_by_kind={k: kinds.count(k) for k in set(kinds)},
                                                     n_val={k: len(v) for k, v in va.items()}, best_select=best), indent=1), encoding='utf-8')
    print('best', best, '->', out / 'best.pt')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--variant', required=True); ap.add_argument('--init', default='models/inscription_ocr/recognizer_p6b_conj/best.pt')
    ap.add_argument('--epochs', type=int, default=14); ap.add_argument('--steps', type=int, default=300)
    ap.add_argument('--batch', type=int, default=128); ap.add_argument('--lr', type=float, default=1.5e-3)
    ap.add_argument('--width', type=int, default=32); ap.add_argument('--dropout', type=float, default=0.3)
    ap.add_argument('--seed', type=int, default=42); ap.add_argument('--neg-frac', type=float, default=0.15)
    ap.add_argument('--boost-rare', type=float, default=1.0, help='sampling weight factor for conjunct / modifier crops')
    train(ap.parse_args())


if __name__ == '__main__':
    main()
