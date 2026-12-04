"""Phase 1 baseline: train a small CNN that predicts a provisional dataset folder ID from one character crop.

Plain cross-entropy (no class weights, no label smoothing, no resampling) so Phase 2 has a clean
class-imbalance baseline. Uses train + validation only; the test split is counted but never loaded.

    .venv\\Scripts\\python.exe -I src\\recognition\\glyph_baseline\\train.py                 # full run (defaults below)
    .venv\\Scripts\\python.exe -I src\\recognition\\glyph_baseline\\train.py --inspect-only  # data checks + batch preview, no training
"""
import os
os.environ.setdefault('CUBLAS_WORKSPACE_CONFIG', ':4096:8')   # deterministic cuBLAS
import sys, json, csv, time, math, random, argparse, platform, collections
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np
from PIL import Image
import torch
import torch.nn.functional as F
from common import (ROOT, ZIP_PATH, DS_DIR, EXPECTED, PREPROCESS_DEFAULT, ensure_extracted, list_split,
                    build_class_index, preprocess_pil, SmallCNN, sha256_file)


def parse():
    p = argparse.ArgumentParser()
    p.add_argument('--out', default='models/glyph_baseline')
    p.add_argument('--epochs', type=int, default=40)
    p.add_argument('--batch', type=int, default=64)
    p.add_argument('--lr', type=float, default=2e-3)
    p.add_argument('--weight-decay', type=float, default=5e-4)
    p.add_argument('--width', type=int, default=32)
    p.add_argument('--dropout', type=float, default=0.3)
    p.add_argument('--aug-translate', type=float, default=0.06, help='max shift, fraction of half-canvas (0.06 = ~2 px)')
    p.add_argument('--aug-scale', type=float, nargs=2, default=[0.90, 1.03])
    p.add_argument('--seed', type=int, default=42)
    p.add_argument('--device', default='auto')
    p.add_argument('--class-weights', choices=['none', 'balanced'], default='none',
                   help="none = Phase 1 baseline. balanced: w_c = N_train / (C * n_c), from TRAIN counts only")
    p.add_argument('--inspect-only', action='store_true')
    return p.parse_args()


def seed_all(s):
    random.seed(s); np.random.seed(s); torch.manual_seed(s); torch.cuda.manual_seed_all(s)
    torch.backends.cudnn.deterministic = True; torch.backends.cudnn.benchmark = False
    torch.use_deterministic_algorithms(True, warn_only=True)


def check_data():
    """Counts and class coverage against the archive. Raises on any discrepancy."""
    ds = ensure_extracted()
    files = {s: list_split(s, ds) for s in ('train', 'validation', 'test')}
    report = {'zip': ZIP_PATH.name, 'zip_sha256': sha256_file(ZIP_PATH), 'dataset_dir': str(ds.relative_to(ROOT))}
    bad = []
    for s, exp in EXPECTED.items():
        n = len(files[s]); report[f'{s}_images'] = n
        report[f'{s}_classes'] = len({c for _, c in files[s]})
        if n != exp: bad.append(f'{s}: expected {exp}, found {n} under {ds / s}')
    tr = {c for _, c in files['train']}
    for s in ('validation', 'test'):
        cs = {c for _, c in files[s]}
        report[f'{s}_classes_not_in_train'] = sorted(cs - tr, key=int)
        report[f'train_classes_absent_from_{s}'] = sorted(tr - cs, key=int)
        if cs - tr: bad.append(f'{s} has classes not in train: {sorted(cs - tr, key=int)}')
    # loaders read only active split folders; confirm nothing from Text/review is reachable through them
    for s in files:
        for p, _ in files[s]:
            if p.parent.parent.name != s: bad.append(f'unexpected path {p}')
    if bad:
        raise SystemExit('DATA CHECK FAILED:\n  ' + '\n  '.join(bad))
    return files, report


def load_arrays(items, cfg, idx):
    X = np.stack([preprocess_pil(Image.open(p), cfg) for p, _ in items]).astype(np.float32)
    y = np.array([idx[c] for _, c in items], dtype=np.int64)
    return X, y


def inspect_batch(X, items, cfg, out_dir):
    """Save a preview grid and stroke-survival statistics for the preprocessed training images."""
    n = len(X)
    ink = X > 0.10                      # any visible ink
    solid = X > 0.50                    # clearly visible stroke
    border = np.zeros_like(ink[0]); border[:2, :] = border[-2:, :] = border[:, :2] = border[:, -2:] = True
    stats = []
    for i in range(n):
        inkn = int(ink[i].sum())
        stats.append(dict(path=str(items[i][0].relative_to(ROOT)), folder_id=items[i][1], ink_px=inkn,
                          solid_ratio=round(float(solid[i].sum()) / max(1, inkn), 3),
                          peak=round(float(X[i].max()), 3), touches_border=bool((ink[i] & border).any())))
    worst = sorted(stats, key=lambda s: s['solid_ratio'])[:16]
    summary = {
        'images': n,
        'empty_after_preprocess': sum(s['ink_px'] == 0 for s in stats),
        'peak_below_0.5': sum(s['peak'] < 0.5 for s in stats),
        'ink_touching_2px_border': sum(s['touches_border'] for s in stats),
        'solid_ratio_min': min(s['solid_ratio'] for s in stats),
        'solid_ratio_median': float(np.median([s['solid_ratio'] for s in stats])),
        'lowest_solid_ratio_examples': worst,
    }
    # preview: first 48 training items (deterministic order) + 16 faintest-stroke items, original | preprocessed
    pick = list(range(0, n, max(1, n // 48)))[:48] + [next(i for i in range(n) if stats[i]['path'] == w['path']) for w in worst]
    T = cfg['canvas']; cols = 8; rows = math.ceil(len(pick) / cols)
    G = Image.new('L', (cols * (2 * T + 6), rows * (T + 4)), 128)
    for k, i in enumerate(pick):
        o = Image.open(items[i][0]).convert('L'); o.thumbnail((T, T))
        t = Image.new('L', (T, T), 255); t.paste(o, ((T - o.width) // 2, (T - o.height) // 2))
        pre = Image.fromarray((255 - X[i] * 255).astype(np.uint8))   # shown ink-dark for readability
        x, y = (k % cols) * (2 * T + 6), (k // cols) * (T + 4)
        G.paste(t, (x, y)); G.paste(pre, (x + T + 2, y))
    G = G.resize((G.width * 2, G.height * 2), Image.NEAREST)
    G.save(out_dir / 'preprocess_preview.png')
    (out_dir / 'preprocess_check.json').write_text(json.dumps(summary, indent=2))
    return summary


def augment(xb, g, translate, scale):
    """Small random scale + shift only (no rotation, no flips, no shear). xb: (B,1,H,W) in [0,1], background 0."""
    B = xb.shape[0]
    s = torch.empty(B, device=xb.device).uniform_(scale[0], scale[1], generator=g)
    t = torch.empty(B, 2, device=xb.device).uniform_(-translate, translate, generator=g)
    theta = torch.zeros(B, 2, 3, device=xb.device)
    theta[:, 0, 0] = 1 / s; theta[:, 1, 1] = 1 / s; theta[:, :, 2] = t
    grid = F.affine_grid(theta, xb.shape, align_corners=False)
    return F.grid_sample(xb, grid, mode='bilinear', padding_mode='zeros', align_corners=False)


def metrics(logits, y, n_classes):
    pred = logits.argmax(1)
    top3 = logits.topk(3, 1).indices
    yv, pv = y.cpu().numpy(), pred.cpu().numpy()
    support = np.bincount(yv, minlength=n_classes)
    tp = np.bincount(yv[pv == yv], minlength=n_classes)
    pc = np.bincount(pv, minlength=n_classes)
    prec = np.divide(tp, pc, out=np.zeros(n_classes), where=pc > 0)
    rec = np.divide(tp, support, out=np.zeros(n_classes), where=support > 0)
    f1 = np.divide(2 * prec * rec, prec + rec, out=np.zeros(n_classes), where=(prec + rec) > 0)
    ev = support > 0
    return dict(acc=float((pv == yv).mean()), top3=float((top3 == y[:, None]).any(1).float().mean()),
                macro_f1=float(f1[ev].mean()), n_eval_classes=int(ev.sum()),
                per_class=dict(precision=prec, recall=rec, f1=f1, support=support, tp=tp, predicted=pc), pred=pv)


@torch.no_grad()
def evaluate(model, X, y, device, bs=256):
    model.eval(); outs = []
    for i in range(0, len(X), bs):
        outs.append(model(X[i:i + bs].to(device)).float())
    logits = torch.cat(outs)
    return logits, float(F.cross_entropy(logits, y.to(device)).item())


def main():
    a = parse()
    out = (ROOT / a.out); out.mkdir(parents=True, exist_ok=True)
    seed_all(a.seed)
    device = torch.device('cuda' if (a.device == 'auto' and torch.cuda.is_available()) else ('cpu' if a.device == 'auto' else a.device))
    files, data_report = check_data()
    print('Data check passed:', json.dumps({k: v for k, v in data_report.items() if 'sha' not in k}))
    ci = build_class_index()
    idx = ci['id_to_index']; C = len(ci['folder_ids'])
    (out / 'class_index.json').write_text(json.dumps(ci, indent=2))
    cfg = dict(PREPROCESS_DEFAULT)
    (out / 'preprocess.json').write_text(json.dumps(cfg, indent=2))

    t0 = time.time()
    Xtr, ytr = load_arrays(files['train'], cfg, idx)
    Xva, yva = load_arrays(files['validation'], cfg, idx)
    print(f'Preprocessed {len(Xtr)} train / {len(Xva)} validation crops in {time.time() - t0:.1f}s (test split not loaded)')
    insp = inspect_batch(Xtr, files['train'], cfg, out)
    print('Preprocess check:', json.dumps({k: v for k, v in insp.items() if k != 'lowest_solid_ratio_examples'}))

    tr_counts = collections.Counter(c for _, c in files['train'])
    va_counts = collections.Counter(c for _, c in files['validation'])
    with open(out / 'train_class_counts.csv', 'w', newline='') as f:
        w = csv.writer(f); w.writerow(['class_index', 'folder_id', 'train_images', 'validation_images'])
        for c in ci['folder_ids']: w.writerow([idx[c], c, tr_counts[c], va_counts.get(c, 0)])
    zero_val = [c for c in ci['folder_ids'] if va_counts.get(c, 0) == 0]

    config = dict(vars(a), device=str(device), n_classes=C, model='SmallCNN', params=None,
                  loss=('cross_entropy (unweighted, no label smoothing)' if a.class_weights == 'none' else
                        'cross_entropy with class weights w_c = N_train / (C * n_c) (train counts only), no label smoothing'),
                  optimizer='AdamW', schedule='OneCycle cosine',
                  augmentation=f'random scale {a.aug_scale} + shift <= {a.aug_translate} half-canvas; no rotation/flip/shear',
                  selection='best validation macro-F1 over classes with validation support (tie: lower val loss)',
                  data=data_report, zero_validation_support_classes=zero_val,
                  versions=dict(python=platform.python_version(), torch=torch.__version__, numpy=np.__version__,
                                cuda=torch.version.cuda, gpu=torch.cuda.get_device_name(0) if device.type == 'cuda' else None))
    if a.inspect_only:
        (out / 'config.json').write_text(json.dumps(config, indent=2)); print('Inspect-only: stopping before training.'); return

    if a.class_weights == 'balanced':
        n_c = np.array([tr_counts[c] for c in ci['folder_ids']], dtype=np.float64)
        w_np = len(Xtr) / (C * n_c)
        config['class_weights'] = dict(formula='w_c = N_train / (C * n_c)', N_train=len(Xtr), C=C,
                                       min=float(w_np.min()), max=float(w_np.max()),
                                       per_folder={c: round(float(w), 6) for c, w in zip(ci['folder_ids'], w_np)})
        class_w = torch.tensor(w_np, dtype=torch.float32, device=device)
    else:
        class_w = None
    norm = lambda X: (torch.from_numpy(X).unsqueeze(1) - cfg['mean']) / cfg['std']
    Xtr_t = torch.from_numpy(Xtr).unsqueeze(1).to(device)      # kept in [0,1] for augmentation
    ytr_t = torch.from_numpy(ytr).to(device)
    Xva_t, yva_t = norm(Xva), torch.from_numpy(yva)
    model = SmallCNN(C, a.width, a.dropout).to(device)
    config['params'] = sum(p.numel() for p in model.parameters())
    (out / 'config.json').write_text(json.dumps(config, indent=2))
    opt = torch.optim.AdamW(model.parameters(), lr=a.lr, weight_decay=a.weight_decay)
    steps = math.ceil(len(Xtr) / a.batch)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=a.lr, epochs=a.epochs, steps_per_epoch=steps, pct_start=0.15)
    g = torch.Generator(device=device); g.manual_seed(a.seed)
    gperm = torch.Generator(); gperm.manual_seed(a.seed)

    best = (-1, float('inf')); hist = []
    hf = open(out / 'history.csv', 'w', newline=''); hw = csv.writer(hf)
    hw.writerow(['epoch', 'lr', 'train_loss', 'train_acc', 'val_loss', 'val_acc', 'val_top3', 'val_macro_f1', 'val_eval_classes', 'best', 'seconds'])
    for ep in range(1, a.epochs + 1):
        t = time.time(); model.train()
        perm = torch.randperm(len(Xtr), generator=gperm).to(device)
        tl, tc = 0.0, 0
        for i in range(steps):
            b = perm[i * a.batch:(i + 1) * a.batch]
            xb = (augment(Xtr_t[b], g, a.aug_translate, a.aug_scale) - cfg['mean']) / cfg['std']
            logits = model(xb); loss = F.cross_entropy(logits, ytr_t[b], weight=class_w)
            opt.zero_grad(set_to_none=True); loss.backward(); opt.step(); sched.step()
            tl += loss.item() * len(b); tc += int((logits.argmax(1) == ytr_t[b]).sum())
        vlog, vloss = evaluate(model, Xva_t, yva_t, device)
        m = metrics(vlog.cpu(), yva_t, C)
        is_best = (m['macro_f1'], -vloss) > (best[0], -best[1])
        if is_best:
            best = (m['macro_f1'], vloss)
            torch.save({'model_state': model.state_dict(), 'model_args': dict(n_classes=C, width=a.width, dropout=a.dropout),
                        'epoch': ep, 'val_macro_f1': m['macro_f1'], 'val_acc': m['acc'], 'seed': a.seed,
                        'class_index_folder_ids': ci['folder_ids'], 'preprocess': cfg}, out / 'best_model.pt')
            best_m, best_ep = m, ep
        row = [ep, f'{sched.get_last_lr()[0]:.6f}', f'{tl / len(Xtr):.4f}', f'{tc / len(Xtr):.4f}', f'{vloss:.4f}',
               f"{m['acc']:.4f}", f"{m['top3']:.4f}", f"{m['macro_f1']:.4f}", m['n_eval_classes'], '*' if is_best else '', f'{time.time() - t:.1f}']
        hw.writerow(row); hf.flush()
        print('ep {:>2} lr {} train_loss {} acc {} | val_loss {} acc {} top3 {} macroF1 {} ({} cls) {} {}s'.format(*row))
    hf.close()

    pc = best_m['per_class']; inv = ci['folder_ids']
    conf = collections.Counter((inv[t], inv[p]) for t, p in zip(yva, best_m['pred']) if t != p)
    report = dict(best_epoch=best_ep, val_accuracy=best_m['acc'], val_top3_accuracy=best_m['top3'],
                  val_macro_f1_supported_classes=best_m['macro_f1'], evaluated_classes=best_m['n_eval_classes'],
                  train_classes=C, validation_images=len(yva), zero_validation_support_classes=zero_val,
                  classes_f1_zero=[inv[i] for i in range(C) if pc['support'][i] > 0 and pc['f1'][i] == 0],
                  most_confused_true_to_pred=[dict(true=t, pred=p, count=n) for (t, p), n in conf.most_common(20)],
                  per_class=[dict(folder_id=inv[i], train_images=tr_counts[inv[i]], val_support=int(pc['support'][i]),
                                  precision=round(float(pc['precision'][i]), 4), recall=round(float(pc['recall'][i]), 4),
                                  f1=round(float(pc['f1'][i]), 4)) for i in range(C)],
                  note='Validation only. Test split untouched and reserved for final evaluation.')
    (out / 'val_report.json').write_text(json.dumps(report, indent=2))
    print(f"\nBEST epoch {best_ep}: val macro-F1 {best_m['macro_f1']:.4f} over {best_m['n_eval_classes']} classes, "
          f"val acc {best_m['acc']:.4f}, top-3 {best_m['top3']:.4f}; zero-support classes: {zero_val}")


if __name__ == '__main__':
    main()
