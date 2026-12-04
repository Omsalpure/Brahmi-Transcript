"""Line-level local alignment of OCR'd training-site photos to the published reading, with a significance test.

    .venv\\Scripts\\python.exe -I -X utf8 src\\recognition\\page_ocr\\real_align.py

Why: a photo of a rock edict shows an unknown stretch of a long text (Girnar: 14 edicts). Whole-photo alignment
(src/recognition/page_ocr/real_crops.py) reached at most 12% confident glyphs per photo, i.e. mostly chance matches. Here each detected
line is aligned on its own (Smith-Waterman over aksharas, tolerant keys: +2 top-1 agrees, +1 reference in top-3,
-1 mismatch, -1.5 gap) against the site reading, and the best score is compared with the best scores obtained
against 30 shuffled copies of the reading. A line is accepted only if z >= Z_MIN, the aligned run has >= 6 aksharas
and >= 60% of its pairs agree with the recogniser's top-3. Inside accepted lines a crop gets a label when
  * 'agree'        : the reference akshara is among the recogniser's top-3 (label = that alternative's spelling), or
  * 'substitution' : the recogniser disagrees but both neighbours on the diagonal agree (label = reference akshara);
restored text ([...] in Hultzsch), consonant clusters and signs the factorised model cannot represent are skipped.
Inputs: datasets/page_ocr/real_crops/runs/*/diagnostics.json and crops (written by real_crops.py from the full-photo OCR).
Output: datasets/page_ocr/real_crops/manifest.csv (source_kind photo_real), line_alignments.json, review_queue_lines.csv.
"""
import sys, json, csv, shutil
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
for p in (ROOT / 'src', ROOT / 'src' / 'recognition' / 'glyph_detector'):
    sys.path.insert(0, str(p))
import align                                   # noqa: E402
from factor_model import factorise             # noqa: E402
from brahmi_transcript.script import aks_key   # noqa: E402

OUT = ROOT / 'datasets/page_ocr' / 'real_crops'
Z_MIN = 4.0
MIN_RUN = 6
MIN_AGREE = 0.6
N_SHUFFLE = 30


def sw(ocr, ref):
    """ocr: list of (top1_key, set(top3 keys)); ref: list of keys. Returns best score and path [(i, j, kind)]."""
    n, m = len(ocr), len(ref)
    H = np.zeros((n + 1, m + 1), np.float32); T = np.zeros((n + 1, m + 1), np.int8)
    refa = np.array(ref, dtype=object)
    for i in range(1, n + 1):
        t1, t3 = ocr[i - 1]
        match = np.where(refa == t1, 2.0, np.where(np.isin(refa, list(t3)), 1.0, -1.0)).astype(np.float32)
        diag = H[i - 1, :-1] + match
        up = H[i - 1, 1:] - 1.5
        row = np.zeros(m + 1, np.float32); tr = np.zeros(m + 1, np.int8)
        for j in range(1, m + 1):
            best, t = 0.0, 0
            if diag[j - 1] > best:
                best, t = diag[j - 1], 1
            if up[j - 1] > best:
                best, t = up[j - 1], 2
            if row[j - 1] - 1.5 > best:
                best, t = row[j - 1] - 1.5, 3
            row[j], tr[j] = best, t
        H[i], T[i] = row, tr
    i, j = np.unravel_index(int(np.argmax(H)), H.shape)
    score = float(H[i, j]); path = []
    while i > 0 and j > 0 and H[i, j] > 0:
        t = T[i, j]
        if t == 1:
            path.append((i - 1, j - 1)); i, j = i - 1, j - 1
        elif t == 2:
            i -= 1
        else:
            j -= 1
    return score, list(reversed(path))


def best_only(ocr, ref):
    return sw(ocr, ref)[0]


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    rng = np.random.default_rng(0)
    man = {Path(p['path']).name: p for p in json.loads((ROOT / 'photos' / 'train_p5' / 'manifest.json').read_text(encoding='utf-8'))}
    summ = json.loads((OUT / 'summary.json').read_text(encoding='utf-8'))
    photo_of = {}
    for k, p in enumerate(json.loads((ROOT / 'photos' / 'train_p5' / 'manifest.json').read_text(encoding='utf-8'))):
        photo_of[f'{k:03d}_{p["site_key"]}'] = p
    rows, report, queue = [], [], []
    (OUT / 'crops').mkdir(parents=True, exist_ok=True)
    for run in sorted((OUT / 'runs').iterdir()):
        dj = run / 'diagnostics.json'
        if not dj.exists():
            continue
        ph = photo_of[run.name]; site = ph['site_key']
        ref = align.load_reference(site); rkeys = [r['key'] for r in ref]
        D = json.loads(dj.read_text(encoding='utf-8'))
        for L in D['lines']:
            gl = [g for g in L['glyphs'] if g.get('top3')]
            if len(gl) < MIN_RUN:
                continue
            ocr = [(aks_key(g['top3'][0][0]), {aks_key(a) for a, _ in g['top3']}) for g in gl]
            S, path = sw(ocr, rkeys)
            null = []
            for _ in range(N_SHUFFLE):
                sh = list(rkeys); rng.shuffle(sh)
                null.append(best_only(ocr, sh))
            mu, sd = float(np.mean(null)), float(np.std(null)) + 1e-6
            z = (S - mu) / sd
            pairs = [(i, j) for i, j in path]
            agree = [(i, j) for i, j in pairs if rkeys[j] in ocr[i][1]]
            ok = z >= Z_MIN and len(pairs) >= MIN_RUN and len(agree) / max(1, len(pairs)) >= MIN_AGREE
            rec = dict(run=run.name, site=site, line=L['line'], glyphs=len(gl), score=round(S, 1), null_mean=round(mu, 2), null_sd=round(sd, 2),
                       z=round(z, 2), run_len=len(pairs), agree=len(agree), accepted=ok,
                       ref_span=f"{ref[pairs[0][1]]['edict']} l.{ref[pairs[0][1]]['line']} .. l.{ref[pairs[-1][1]]['line']}" if pairs else '')
            report.append(rec)
            if not ok:
                continue
            pset = {i: j for i, j in pairs}
            for i, j in pairs:
                g = gl[i]; r = ref[j]
                if r['restored'] or align.is_cluster(r['iast']):
                    continue
                if rkeys[j] in ocr[i][1]:
                    lab = next(a for a, _ in g['top3'] if aks_key(a) == rkeys[j]); kind = 'agree'
                else:
                    if not (pset.get(i - 1) == j - 1 and pset.get(i + 1) == j + 1 and rkeys[j - 1] in ocr[i - 1][1] and j + 1 < len(rkeys)
                            and rkeys[j + 1] in ocr[i + 1][1]):
                        continue
                    lab = r['iast']; kind = 'substitution'
                f = factorise(lab)
                if f is None:
                    continue
                src = run / 'crops' / f"line{L['line']:02d}_g{g['index']:03d}_grey.png"
                if not src.exists():
                    continue
                dst = OUT / 'crops' / f"{run.name}_l{L['line']:02d}_g{g['index']:03d}.png"
                shutil.copy(src, dst)
                rows.append(dict(path=str(dst.relative_to(ROOT)), source_kind='photo_real', site=site, split='train', label=lab, cons=f[0],
                                 vowel=f[1], anus=f[2], label_status=f'line alignment z={z:.1f} ({kind})', alignment_confidence=round(min(1, z / 10), 3),
                                 synthetic=0, provenance=f"{ph.get('commons_title')} | {ph.get('license')} | {ph.get('artist')} | Hultzsch 1925 "
                                                         f"{r['edict']} line {r['line']}, reference '{r['iast']}'"))
        print(run.name, 'accepted lines', sum(1 for r in report if r['run'] == run.name and r['accepted']), '/',
              sum(1 for r in report if r['run'] == run.name), flush=True)
    fields = ['path', 'source_kind', 'site', 'split', 'label', 'cons', 'vowel', 'anus', 'label_status', 'alignment_confidence', 'synthetic', 'provenance']
    with open(OUT / 'manifest.csv', 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=fields); w.writeheader(); w.writerows(rows)
    (OUT / 'line_alignments.json').write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding='utf-8')
    by = {}
    for r in rows:
        by.setdefault(r['site'], {'agree': 0, 'substitution': 0})
        by[r['site']]['agree' if 'agree' in r['label_status'] else 'substitution'] += 1
    print('lines', len(report), 'accepted', sum(r['accepted'] for r in report), 'crops', len(rows), by)
    summ['line_alignment'] = dict(lines=len(report), accepted=sum(r['accepted'] for r in report), crops=len(rows), by_site=by,
                                  rule=f'z>={Z_MIN}, run>={MIN_RUN}, agree>={MIN_AGREE}, {N_SHUFFLE} shuffles')
    (OUT / 'summary.json').write_text(json.dumps(summ, indent=1, ensure_ascii=False), encoding='utf-8')


if __name__ == '__main__':
    main()
