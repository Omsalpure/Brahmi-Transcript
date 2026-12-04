"""Assemble the recogniser dataset manifest + counts by source, site and split.

    .venv\\Scripts\\python.exe -I -X utf8 src\\recognition\\glyph_detector\\build_manifest.py --tag r0 [--out datasets/glyph_detector/manifests/recognizer.csv]

Rows: path, source_kind (clean | rubbing_plate | photo | synthetic), site, split (train | validation), label, cons, vowel,
anus, label_status, alignment_confidence, synthetic flag, provenance.
  * clean      : data/Brahmi_cleaned train -> train, validation -> validation (folder-map labels, high/medium only)
  * plates     : CONFIDENT aligned labels only; split = the site's frozen group (test/reserved sites never appear)
  * photos     : Lumbini manual boxes (validation, clear positions only) + confident aligned photo crops
  * synthetic  : datasets/glyph_detector/synthetic/crops (train only, flagged)
Doubtful labels are excluded here and listed in datasets/glyph_detector/labels/<tag>/review_queue.csv.
"""
import sys, json, csv, argparse, collections
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'src')); sys.path.insert(0, str(ROOT / 'src' / 'recognition' / 'glyph_detector'))
from sources import SITES, OUT
from factor_model import factorise

COLS = ['path', 'source_kind', 'site', 'split', 'label', 'cons', 'vowel', 'anus', 'label_status', 'alignment_confidence',
        'synthetic', 'provenance']


def clean_rows():
    fmap = {r['folder_id']: r for r in csv.DictReader(open(ROOT / 'data' / 'mapping' / 'folder_character_map.csv', encoding='utf-8-sig'))}
    rows = []
    for split in ('train', 'validation'):
        for d in sorted((ROOT / 'data' / 'Brahmi_cleaned' / split).iterdir(), key=lambda p: int(p.name)):
            m = fmap.get(d.name)
            if not m or m['confidence'] not in ('high', 'medium') or not m['iast'] or factorise(m['iast']) is None:
                continue
            for f in sorted(d.iterdir()):
                rows.append(dict(path=str(f.relative_to(ROOT)), source_kind='clean', site='dataset', split=split, label=m['iast'],
                                 label_status=f"folder map ({m['confidence']})", alignment_confidence='', synthetic=0,
                                 provenance=f'Brahmi_cleaned/{split}/{d.name}'))
    return rows


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--tag', default='r0'); ap.add_argument('--out', default='datasets/glyph_detector/manifests/recognizer.csv')
    ap.add_argument('--no-synthetic', action='store_true')
    a = ap.parse_args()
    rows = clean_rows()
    for f in sorted((OUT / 'labels' / a.tag).glob('*.json')):
        for r in json.loads(f.read_text(encoding='utf-8')):
            g = SITES[r['site']]['group']
            assert g in ('train', 'validation'), (r['site'], g)          # test sites can never enter
            ok = r['status'] == 'confident' or (r['status'] == 'manual_box' and r.get('visibility') == 'clear')
            if not ok or not r.get('label'):
                continue
            rows.append(dict(path=r['grey'], source_kind=r.get('source_kind', 'rubbing_plate'), site=r['site'], split=g,
                             label=r['label'], label_status=r['status'], alignment_confidence=r.get('alignment_confidence', ''),
                             synthetic=0, provenance=f"{r['plate']} glyph {r.get('glyph_idx', '')} ({r.get('label_source', 'aligned to Hultzsch reading')})"))
    if not a.no_synthetic:
        for r in csv.DictReader(open(OUT / 'synthetic' / 'crops_manifest.csv', encoding='utf-8-sig')):
            rows.append(dict(path=r['path'], source_kind='synthetic', site='synthetic', split='train', label=r['label'],
                             label_status='synthetic (rendered from clean train glyph)', alignment_confidence='', synthetic=1,
                             provenance=r['glyph_source'] + ' / ' + r['style']))
    out_rows = []
    for r in rows:
        f = factorise(r['label'])
        if f is None:
            continue
        r['cons'], r['vowel'], r['anus'] = f
        out_rows.append(r)
    p = ROOT / a.out; p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, 'w', newline='', encoding='utf-8-sig') as fh:
        w = csv.DictWriter(fh, fieldnames=COLS); w.writeheader(); w.writerows(out_rows)
    cnt = collections.Counter((r['source_kind'], r['split']) for r in out_rows)
    by_site = collections.Counter((r['site'], r['source_kind'], r['split']) for r in out_rows)
    counts = dict(by_source_split={f'{k[0]}/{k[1]}': v for k, v in sorted(cnt.items())},
                  by_site={f'{k[0]}/{k[1]}/{k[2]}': v for k, v in sorted(by_site.items())}, total=len(out_rows), tag=a.tag)
    (p.with_suffix('.counts.json')).write_text(json.dumps(counts, indent=1), encoding='utf-8')
    for k, v in sorted(cnt.items()):
        print(f'{k[0]:14s} {k[1]:10s} {v}')
    print('total', len(out_rows), '->', p)


if __name__ == '__main__':
    main()
