"""Three-way diagnosis support: candidate glyph crops of a development photo aligned to its published reading.

    .venv\\Scripts\\python.exe -I -X utf8 src\\recognition\\inscription_ocr\\diag_crops.py --key barabar_2 --photo photos\\test_barabar\\...jpg

1. Runs the selected Image-mode engine on the full photo (automatic region, scale, lines).
2. Aligns each detected line (Smith-Waterman on tolerant keys, recogniser top-3) to the reference text of the lines
   visible in the photo, and also records where reference aksharas got no detected box at all.
3. Writes a numbered contact sheet (crop, reference akshara, recogniser top-1) for VISUAL VERIFICATION, and a JSON
   with candidates. The verified subset (ids accepted by eye) is stored by src/recognition/inscription_ocr/verified_crops.py; only verified
   crops are used to measure recognition separately from detection.
Output: datasets/inscription_ocr/diag/<key>_<photo stem>/candidates.json, sheet_*.png, crops/*.png
"""
import sys, json, argparse, shutil
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[3]
for p in (ROOT / 'src', ROOT / 'src' / 'recognition' / 'page_ocr', ROOT / 'src' / 'recognition' / 'glyph_detector'):
    sys.path.insert(0, str(p))
from brahmi_transcript.script import aks_key, text_to_tokens, iast_to_brahmi   # noqa: E402
from real_align import sw                                                       # noqa: E402

OUT = ROOT / 'datasets/inscription_ocr' / 'diag'


def ref_aksharas(key, photo):
    R = json.loads((ROOT / 'tests' / 'reference_passages.json').read_text(encoding='utf-8'))[key]
    idx = R.get('photo_lines', {}).get(photo, list(range(len(R['brahmi_lines']))))
    out = []
    for li in idx:
        for t in text_to_tokens(R['brahmi_lines'][li]):
            if t['kind'] == 'aks':
                out.append(dict(iast=t['alts'][0][0], line=li + 1))
    return out


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    ap = argparse.ArgumentParser(); ap.add_argument('--key', required=True); ap.add_argument('--photo', required=True)
    ap.add_argument('--models', default=None)
    a = ap.parse_args()
    from brahmi_transcript.learned_ocr5 import LearnedOCR5
    ocr = LearnedOCR5(a.models)
    d = OUT / f'{a.key}_{Path(a.photo).stem[:30]}'
    if d.exists():
        shutil.rmtree(d)
    run = d / 'run'
    toks, diag = ocr.run(ROOT / a.photo, save_dir=run)
    ref = ref_aksharas(a.key, a.photo.replace('\\', '/')); rkeys = [aks_key(r['iast']) for r in ref]
    cands, used_ref = [], set()
    for L in diag['lines']:
        gl = [g for g in L['glyphs'] if g.get('top3')]
        if not gl:
            continue
        ocr_k = [(aks_key(g['top3'][0][0]), {aks_key(x) for x, _ in g['top3']}) for g in gl]
        S, path = sw(ocr_k, rkeys)
        pos = {int(i): int(j) for i, j in path}
        for i, g in enumerate(gl):
            j = pos.get(i)
            cands.append(dict(id=len(cands), line=L['line'], glyph=g['index'], box=g['box_photo_rotated'], top3=g['top3'],
                              p_glyph=g.get('p_glyph'), ref_index=j, ref_iast=ref[j]['iast'] if j is not None else None,
                              ref_line=ref[j]['line'] if j is not None else None,
                              crop=str((run / 'crops' / f"line{L['line']:02d}_g{g['index']:03d}_grey.png").relative_to(ROOT))))
            if j is not None:
                used_ref.add(j)
    missing = [dict(ref_index=j, iast=r['iast'], line=r['line']) for j, r in enumerate(ref) if j not in used_ref]
    (d / 'candidates.json').write_text(json.dumps(dict(photo=a.photo, key=a.key, n_ref=len(ref), n_detected=len(cands),
                                                       n_aligned=sum(c['ref_index'] is not None for c in cands), ref_not_aligned=missing,
                                                       glyph_height_px=diag['glyph_height_px'], rotation=diag['rotation_applied_degrees_clockwise'],
                                                       lines=diag['n_lines'], candidates=cands), indent=1, ensure_ascii=False, default=int), encoding="utf-8")
    # contact sheets: 40 per sheet, 8 columns
    fb = ImageFont.truetype(r'C:\Windows\Fonts\seguihis.ttf', 18); fs = ImageFont.truetype(r'C:\Windows\Fonts\segoeui.ttf', 12)
    cell = 120
    for s0 in range(0, len(cands), 40):
        part = cands[s0:s0 + 40]
        sheet = Image.new('RGB', (8 * cell, 5 * (cell + 34)), 'white'); dr = ImageDraw.Draw(sheet)
        for k, c in enumerate(part):
            im = Image.open(ROOT / c['crop']).convert('L'); im.thumbnail((cell - 8, cell - 8))
            x, y = (k % 8) * cell, (k // 8) * (cell + 34)
            sheet.paste(im, (x + 4, y + 4))
            lab = c['ref_iast'] or '-'
            dr.text((x + 4, y + cell - 2), f"#{c['id']} ref {lab}", fill='red', font=fs)
            dr.text((x + 4, y + cell + 12), f"ocr {c['top3'][0][0]}", fill='black', font=fs)
            if c['ref_iast']:
                dr.text((x + cell - 30, y + cell + 6), iast_to_brahmi(c['ref_iast']), fill='blue', font=fb)
        sheet.save(d / f'sheet_{s0 // 40:02d}.png')
    print(json.dumps(dict(dir=str(d), n_ref=len(ref), detected=len(cands), aligned=sum(c['ref_index'] is not None for c in cands),
                          ref_without_box=len(missing), lines=diag['n_lines'], glyph_h=diag['glyph_height_px'])))


if __name__ == '__main__':
    main()
