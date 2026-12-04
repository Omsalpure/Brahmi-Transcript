"""Regression checks for the blank-crop fix (Phase 2, step 1).

    .venv\\Scripts\\python.exe -I src\\recognition\\photo_preprocessing\\regression_blank_crop.py

* Synthetic cases (solid white/black/grey, JPEG-compressed white, a lone speck, faint glyphs) are written to
  models/baseline_validation/regression_cases/ and run through the OLD path (no gate) and the NEW gated path.
* The whole 628-image validation split runs through the gated path: rejected / low-contrast / correct counts.
* The checkpoint hash is recorded before and after to show the Phase 1 model file is untouched.
The test split is not read.
"""
import sys, json, io
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'src' / 'recognition' / 'glyph_baseline'))
import numpy as np
from PIL import Image
from common import ROOT, DS_DIR, ensure_extracted, list_split, sha256_file
from recognizer import Recognizer, GATE_PARAMS

ART = ROOT / 'models' / 'glyph_baseline'
OUT = ROOT / 'models' / 'baseline_validation'
CASES = OUT / 'regression_cases'


def jpeg_roundtrip(img, q=75):
    b = io.BytesIO(); img.save(b, 'JPEG', quality=q); b.seek(0)
    return Image.open(b).convert('L')


def faint(img, lo):
    """Map a dark-on-white crop into [lo, 255]: the glyph stays visible but with low contrast."""
    a = np.asarray(img.convert('L'), dtype=np.float32)
    a = lo + (a - a.min()) / max(a.max() - a.min(), 1) * (255 - lo)
    return Image.fromarray(a.round().astype(np.uint8))


def main():
    ensure_extracted()
    OUT.mkdir(parents=True, exist_ok=True); CASES.mkdir(exist_ok=True)
    ck_before = sha256_file(ART / 'best_model.pt')
    rec = Recognizer(ART)

    ref_path = DS_DIR / 'validation' / '97' / 'train_11.jpg'
    ref = Image.open(ref_path).convert('L')
    W, H = ref.size
    speck = np.full((H, W), 255, np.uint8); speck[H // 2:H // 2 + 2, W // 2:W // 2 + 2] = 0
    cases = {
        'solid_white': Image.new('L', (W, H), 255),
        'solid_black': Image.new('L', (W, H), 0),
        'solid_grey128': Image.new('L', (W, H), 128),
        'white_jpeg_q75': jpeg_roundtrip(Image.new('L', (W, H), 255)),
        'white_one_2x2_speck': Image.fromarray(speck),
        'faint_glyph_97_range_30': faint(ref, 225),
        'faint_glyph_97_range_15': faint(ref, 240),
        'faint_glyph_97_range_10_jpeg': jpeg_roundtrip(faint(ref, 245), 90),
        'original_glyph_97': ref,
    }
    expect = {'solid_white': 'unreadable', 'solid_black': 'unreadable', 'solid_grey128': 'unreadable',
              'white_jpeg_q75': 'unreadable', 'white_one_2x2_speck': 'unreadable',
              'faint_glyph_97_range_30': 'readable', 'faint_glyph_97_range_15': 'readable',
              'faint_glyph_97_range_10_jpeg': 'readable', 'original_glyph_97': 'readable'}
    synth = []
    print(f'{"case":34s} {"old (no gate) top1":22s} {"new status":14s} new top1 / reason')
    for name, img in cases.items():
        img.save(CASES / f'{name}.png')
        old = rec.predict_unguarded(img)
        new = rec.predict_pil(img)
        ok = (new['status'] == 'unreadable') == (expect[name] == 'unreadable')
        synth.append({'case': name, 'expected': expect[name], 'old_top3': old, 'new_status': new['status'],
                      'new_reason': new['reason'], 'new_top3': new['top'], 'stats': new['stats'], 'pass': ok})
        nt = f'{new["top"][0][0]} ({new["top"][0][1]:.3f})' if new['top'] else new['reason']
        print(f'{name:34s} {old[0][0] + f" ({old[0][1]:.3f})":22s} {new["status"]:14s} {nt}   {"PASS" if ok else "FAIL"}')

    val = list_split('validation')
    n_rej = n_low = n_ok_correct = n_correct = 0
    rejected, low, wrong = [], [], []
    for p, fid in val:
        r = rec.predict_pil(Image.open(p))
        if r['status'] == 'unreadable':
            n_rej += 1; rejected.append({'path': str(p.relative_to(ROOT)), 'reason': r['reason']}); continue
        if r['status'] == 'low_contrast':
            n_low += 1; low.append({'path': str(p.relative_to(ROOT)), 'robust_contrast': r['stats']['robust_contrast']})
        if r['top'][0][0] == fid:
            n_correct += 1
        else:
            wrong.append({'path': str(p.relative_to(ROOT)), 'true': fid, 'pred_top3': r['top']})
    ck_after = sha256_file(ART / 'best_model.pt')
    rep = {'gate_params': GATE_PARAMS, 'synthetic_cases': synth,
           'synthetic_all_pass': all(s['pass'] for s in synth),
           'validation': {'n': len(val), 'rejected_unreadable': n_rej, 'flagged_low_contrast_but_accepted': n_low,
                          'correct_of_all': n_correct, 'accuracy_of_all': n_correct / len(val),
                          'rejected': rejected, 'low_contrast': low, 'errors': wrong},
           'checkpoint_sha256_before': ck_before, 'checkpoint_sha256_after': ck_after,
           'checkpoint_unchanged': ck_before == ck_after, 'test_split_read': False}
    (OUT / 'regression_blank_crop.json').write_text(json.dumps(rep, indent=2))
    print(f'\nvalidation: {len(val)} crops, rejected {n_rej}, flagged low-contrast {n_low}, '
          f'correct {n_correct}/{len(val)} = {n_correct / len(val):.4f}')
    print('errors:', [(w['path'], w['true'], w['pred_top3'][0]) for w in wrong])
    print('checkpoint unchanged:', ck_before == ck_after, ck_after[:12])
    print('synthetic all pass:', rep['synthetic_all_pass'])


if __name__ == '__main__':
    main()
