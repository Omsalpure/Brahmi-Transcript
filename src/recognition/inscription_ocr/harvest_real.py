"""Phase 6 real stone-photo crop harvesting with labels that do NOT depend on the recogniser agreeing.

    .venv\\Scripts\\python.exe -I -X utf8 src\\recognition\\inscription_ocr\\harvest_real.py --what train     (training-site photos, datasets/page_ocr/real_crops/runs)
    .venv\\Scripts\\python.exe -I -X utf8 src\\recognition\\inscription_ocr\\harvest_real.py --what dev       (development photos, datasets/inscription_ocr/diag/*/run)

Why: Phase 5 kept only crops whose label was in the recogniser's top 3 ("agree"); 78% of them were already read
correctly, so they taught the model almost nothing (README_PHASE6, section 2).
Method per detected line:
  1. Locate the line in the published reading: Smith-Waterman on tolerant keys + a shuffle test (z >= 4, run >= 6),
     as in Phase 5 (training photos). Development photos use the reading of the lines visible in the photo.
  2. Align the WHOLE line semi-globally to a window around that location (every detected glyph is placed; gaps cost).
  3. A crop gets the reference akshara as label when it sits on the alignment diagonal with BOTH neighbours also on
     the diagonal and agreeing with the recogniser's top 3 (so its position is fixed by its neighbours, not by its own
     prediction). Status 'agree' (label in its own top 3) or 'disagree' (not). Restored text and consonant clusters
     are skipped. 'disagree' crops go to a contact sheet for visual verification before use (verified_real.json).
Output: datasets/inscription_ocr/real/<what>/manifest.csv, sheets_disagree/*.png
"""
import sys, json, csv, argparse, shutil
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[3]
for p in (ROOT / 'src', ROOT / 'src' / 'recognition' / 'glyph_detector', ROOT / 'src' / 'recognition' / 'page_ocr', ROOT / 'src' / 'recognition' / 'inscription_ocr'):
    sys.path.insert(0, str(p))
import align                                                   # noqa: E402
from factor_model import factorise                             # noqa: E402
from real_align import sw, Z_MIN, MIN_RUN, N_SHUFFLE           # noqa: E402
from brahmi_transcript.script import aks_key, iast_to_brahmi   # noqa: E402

OUT = ROOT / 'datasets/inscription_ocr' / 'real'


def semiglobal(o, r):
    n, m = len(o), len(r); G = -1.0
    H = np.zeros((n + 1, m + 1)); T = np.zeros((n + 1, m + 1), int)
    H[1:, 0] = G * np.arange(1, n + 1)
    for i in range(1, n + 1):
        t1, t3 = o[i - 1]
        for j in range(1, m + 1):
            s = 2 if r[j - 1] == t1 else (1 if r[j - 1] in t3 else -1)
            c = (H[i - 1, j - 1] + s, H[i - 1, j] + G, H[i, j - 1] + G)
            k = int(np.argmax(c)); H[i, j] = c[k]; T[i, j] = k
    j = int(np.argmax(H[n])); i = n; pairs = {}
    while i > 0 and j > 0:
        k = T[i, j]
        if k == 0:
            pairs[i - 1] = j - 1; i, j = i - 1, j - 1
        elif k == 1:
            i -= 1
        else:
            j -= 1
    return pairs


def label_line(gl, ref, rk, rng, need_z=True):
    ocr = [(aks_key(g['top3'][0][0]), {aks_key(a) for a, _ in g['top3']}) for g in gl]
    lo, hi = 0, len(rk)
    if need_z:
        S, path = sw(ocr, rk)
        null = []
        for _ in range(N_SHUFFLE):
            sh = list(rk); rng.shuffle(sh); null.append(sw(ocr, sh)[0])
        z = (S - np.mean(null)) / (np.std(null) + 1e-6)
        if z < Z_MIN or len(path) < MIN_RUN:
            return None, float(z)
        lo, hi = max(0, path[0][1] - len(gl) - 5), min(len(rk), path[-1][1] + len(gl) + 5)
    else:
        z = None
    pr = semiglobal(ocr, rk[lo:hi])
    pr = {i: j + lo for i, j in pr.items()}
    out = []
    for i, j in pr.items():
        if pr.get(i - 1) != j - 1 or pr.get(i + 1) != j + 1:
            continue
        if rk[j - 1] not in ocr[i - 1][1] or rk[j + 1] not in ocr[i + 1][1]:
            continue
        r = ref[j]
        if r.get('restored') or align.is_cluster(r['iast']):
            continue
        g = gl[i]
        if rk[j] in ocr[i][1]:
            lab = next(a for a, _ in g['top3'] if aks_key(a) == rk[j]); st = 'agree'
        else:
            lab = r['iast']; st = 'disagree'
        if factorise(lab) is None:
            continue
        out.append(dict(glyph=g, ref=r, label=lab, status=st))
    return out, (round(float(z), 2) if z is not None else None)


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    ap = argparse.ArgumentParser(); ap.add_argument('--what', choices=['train', 'dev'], required=True); a = ap.parse_args()
    rng = np.random.default_rng(0)
    out = OUT / a.what; (out / 'crops').mkdir(parents=True, exist_ok=True)
    rows = []
    if a.what == 'train':
        man = json.loads((ROOT / 'photos' / 'train_p5' / 'manifest.json').read_text(encoding='utf-8'))
        runs = []
        for k, ph in enumerate(man):
            d = ROOT / 'datasets/page_ocr' / 'real_crops' / 'runs' / f'{k:03d}_{ph["site_key"]}'
            if (d / 'diagnostics.json').exists() and ph['site_key'] != 'nigali_sagar':
                ref = align.load_reference(ph['site_key'])
                runs.append((d, ph['site_key'], ref, ph, True))
    else:
        sys.path.insert(0, str(ROOT / 'src' / 'recognition' / 'inscription_ocr'))
        from phase6_ref import ref_for
        runs = []
        for cj in sorted((ROOT / 'datasets/inscription_ocr' / 'diag').glob('*/candidates.json')):
            D = json.loads(cj.read_text(encoding='utf-8'))
            ref = [dict(iast=x, restored=False, edict='visible lines', line=0) for x in ref_for(D['key'], D['photo'])]
            runs.append((cj.parent / 'run', D['key'], ref, dict(path=D['photo'], commons_title=D['photo']), False))
    for d, site, ref, ph, need_z in runs:
        rk = [aks_key(r['iast']) for r in ref]
        D = json.loads((d / 'diagnostics.json').read_text(encoding='utf-8'))
        for L in D['lines']:
            gl = [g for g in L['glyphs'] if g.get('top3')]
            if len(gl) < 4:
                continue
            res, z = label_line(gl, ref, rk, rng, need_z)
            if not res:
                continue
            for x in res:
                g = x['glyph']; f = factorise(x['label'])
                src = d / 'crops' / f"line{L['line']:02d}_g{g['index']:03d}_grey.png"
                if not src.exists():
                    continue
                dst = out / 'crops' / f"{d.name if a.what == 'train' else d.parent.name}_l{L['line']:02d}_g{g['index']:03d}.png"
                shutil.copy(src, dst)
                rows.append(dict(path=str(dst.relative_to(ROOT)), source_kind='photo_real', site=site,
                                 split='train' if a.what == 'train' else 'validation', label=x['label'], cons=f[0], vowel=f[1], anus=f[2],
                                 label_status=x['status'], alignment_confidence=z if z is not None else '', synthetic=0,
                                 top1=g['top3'][0][0], reference_iast=x['ref']['iast'],
                                 provenance=f"{ph.get('commons_title')} | reading {x['ref'].get('edict')} line {x['ref'].get('line')}"))
    fields = list(rows[0].keys())
    with open(out / 'manifest.csv', 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=fields); w.writeheader(); w.writerows(rows)
    dis = [r for r in rows if r['label_status'] == 'disagree']
    fb = ImageFont.truetype(r'C:\Windows\Fonts\seguihis.ttf', 18); fs = ImageFont.truetype(r'C:\Windows\Fonts\segoeui.ttf', 12)
    sd = out / 'sheets_disagree'; sd.mkdir(exist_ok=True)
    for s0 in range(0, len(dis), 40):
        sheet = Image.new('RGB', (8 * 120, 5 * 154), 'white'); dr = ImageDraw.Draw(sheet)
        for k, r in enumerate(dis[s0:s0 + 40]):
            im = Image.open(ROOT / r['path']).convert('L'); im.thumbnail((112, 112))
            x, y = (k % 8) * 120, (k // 8) * 154
            sheet.paste(im, (x + 4, y + 4))
            dr.text((x + 4, y + 118), f"#{s0 + k} ref {r['label']}", fill='red', font=fs)
            dr.text((x + 4, y + 134), f"ocr {r['top1']}", fill='black', font=fs)
            dr.text((x + 90, y + 122), iast_to_brahmi(r['label']), fill='blue', font=fb)
        sheet.save(sd / f'sheet_{s0 // 40:02d}.png')
    by = {}
    for r in rows:
        by.setdefault(r['site'], {'agree': 0, 'disagree': 0})[r['label_status']] += 1
    print(json.dumps(dict(rows=len(rows), by_site=by, disagree_sheets=(len(dis) + 39) // 40)))


if __name__ == '__main__':
    main()
