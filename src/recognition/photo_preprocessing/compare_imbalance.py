"""Phase 2 step 5: baseline (plain CE) vs class-weighted CE, validation only.

    .venv\\Scripts\\python.exe -I src\\recognition\\photo_preprocessing\\compare_imbalance.py

Reads models/glyph_baseline and models/weighted_glyphs (history.csv, val_report.json, config.json).
Low-sample classes = the train classes with <= LOW_MAX training images. Selection uses the Phase 1 rule:
higher validation macro-F1 over supported classes, tie -> lower validation loss. The test split is not read.
Writes models/baseline_validation/imbalance_comparison.json and .md.
"""
import json, csv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
RUNS = {'baseline': ROOT / 'models' / 'glyph_baseline', 'weighted': ROOT / 'models' / 'weighted_glyphs'}
OUT = ROOT / 'models' / 'baseline_validation'
LOW_MAX = 10


def best_row(d):
    h = list(csv.DictReader(open(d / 'history.csv')))
    return [r for r in h if r['best'] == '*'][-1]


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    res = {}
    for name, d in RUNS.items():
        rep = json.loads((d / 'val_report.json').read_text()); cfg = json.loads((d / 'config.json').read_text())
        b = best_row(d)
        res[name] = dict(dir=str(d.relative_to(ROOT)), loss=cfg['loss'], class_weights=cfg.get('class_weights'),
                         best_epoch=rep['best_epoch'], val_macro_f1=rep['val_macro_f1_supported_classes'],
                         evaluated_classes=rep['evaluated_classes'], val_accuracy=rep['val_accuracy'],
                         val_correct=round(rep['val_accuracy'] * rep['validation_images']), val_images=rep['validation_images'],
                         val_top3=rep['val_top3_accuracy'], val_loss=float(b['val_loss']),
                         confusions=rep['most_confused_true_to_pred'],
                         per_class={p['folder_id']: p for p in rep['per_class']})
    assert res['baseline']['evaluated_classes'] == res['weighted']['evaluated_classes'] == 162
    pcb, pcw = res['baseline']['per_class'], res['weighted']['per_class']
    low = sorted([f for f, p in pcb.items() if p['train_images'] <= LOW_MAX], key=lambda f: (pcb[f]['train_images'], int(f)))
    low_rows = [dict(folder_id=f, train_images=pcb[f]['train_images'], val_support=pcb[f]['val_support'],
                     baseline_f1=pcb[f]['f1'], weighted_f1=pcw[f]['f1'],
                     baseline_recall=pcb[f]['recall'], weighted_recall=pcw[f]['recall']) for f in low]
    scored = [r for r in low_rows if r['val_support'] > 0]
    mean = lambda k: sum(r[k] for r in scored) / len(scored)
    key = lambda n: (res[n]['val_macro_f1'], -res[n]['val_loss'])
    selected = max(res, key=key)
    tie = res['baseline']['val_macro_f1'] == res['weighted']['val_macro_f1']
    summary = dict(
        selection_rule='higher validation macro-F1 over the 162 supported classes; tie -> lower validation loss (Phase 1 rule)',
        selected=selected, macro_f1_tied=tie,
        runs={n: {k: v for k, v in r.items() if k != 'per_class'} for n, r in res.items()},
        low_sample_definition=f'train classes with <= {LOW_MAX} training images',
        low_sample_classes=low_rows,
        low_sample_scored=len(scored), low_sample_unscored=[r['folder_id'] for r in low_rows if r['val_support'] == 0],
        low_sample_mean_f1=dict(baseline=mean('baseline_f1'), weighted=mean('weighted_f1')),
        low_sample_val_images=sum(r['val_support'] for r in scored),
        classes_where_f1_differs=[dict(folder_id=f, baseline=pcb[f]['f1'], weighted=pcw[f]['f1'])
                                  for f in pcb if pcb[f]['val_support'] > 0 and pcb[f]['f1'] != pcw[f]['f1']],
        test_split_read=False)
    (OUT / 'imbalance_comparison.json').write_text(json.dumps(summary, indent=2))

    L = ['# Class-imbalance comparison (validation only)', '',
         '| Run | Loss | Best epoch | Val macro-F1 (162 classes) | Val accuracy | Val top-3 | Val loss at best |',
         '|---|---|---|---|---|---|---|']
    for n, r in res.items():
        L.append(f"| {n} | {r['loss']} | {r['best_epoch']} | {r['val_macro_f1']:.4f} | {r['val_accuracy']:.4f} "
                 f"({r['val_correct']}/{r['val_images']}) | {r['val_top3']:.4f} | {r['val_loss']:.4f} |")
    cw = res['weighted']['class_weights']
    L += ['', f"Weighting formula: `{cw['formula']}` with N_train = {cw['N_train']}, C = {cw['C']}; "
              f"weights range {cw['min']:.3f} to {cw['max']:.3f}. Computed from training counts only.", '',
          f'## Low-sample classes (<= {LOW_MAX} training images)', '',
          '| Folder | Train images | Val images | Baseline F1 | Weighted F1 |', '|---|---|---|---|---|']
    for r in low_rows:
        f1 = lambda v: f'{v:.3f}' if r['val_support'] else 'not scored'
        L.append(f"| {r['folder_id']} | {r['train_images']} | {r['val_support']} | {f1(r['baseline_f1'])} | {f1(r['weighted_f1'])} |")
    L += ['', f"Mean F1 over the {len(scored)} scored low-sample classes ({summary['low_sample_val_images']} validation images): "
              f"baseline {summary['low_sample_mean_f1']['baseline']:.4f}, weighted {summary['low_sample_mean_f1']['weighted']:.4f}.",
          f"Classes (any size) whose validation F1 differs between runs: {len(summary['classes_where_f1_differs'])}.", '',
          f"Selected: **{selected}**" + (' (macro-F1 tied; selected by lower validation loss)' if tie else ''), '',
          'Test split (534 images) not read.']
    (OUT / 'imbalance_comparison.md').write_text('\n'.join(L) + '\n', encoding='utf-8')
    print('\n'.join(L))


if __name__ == '__main__':
    main()
