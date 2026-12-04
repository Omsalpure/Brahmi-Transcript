"""Real-inscription word images: crop list words from real camera photos of inscriptions.

    .venv\\Scripts\\python.exe -I -X utf8 src\\recognition\\word_ocr_training\\make_inscription_crops.py              (crop + write expected.csv)
    .venv\\Scripts\\python.exe -I -X utf8 src\\recognition\\word_ocr_training\\make_inscription_crops.py --relabel    (only re-label expected.csv)

Word positions come from the Phase 6 alignment of each photo's published reading to its detected glyphs
(datasets/inscription_ocr/diag/*/candidates.json); a word is cropped only when every one of its aksharas has an aligned glyph box.
Each crop is the union box plus a margin, cut from the ORIGINAL photo. Crops were then checked by eye (contact sheet
tmp/p7_inscription_sheet.png). Sites: Sarnath (2 photos), Barabar, Lumbini - Phase 6 development photos.

NOT AN INDEPENDENT TEST. These photos are not recogniser TRAINING data, but every one of them supplied glyph crops to
datasets/inscription_ocr/real/dev/manifest_checked.csv (split=validation: Sarnath 95, Lumbini 36, Barabar 6 glyphs), which
src/recognition/word_ocr_training/recognizer7.py loads as the 'photo_real' validation group - one of the accuracies averaged to choose best.pt.
The word crops therefore contain the same glyph pixels that helped select the Phase 7 checkpoint, and a score on this
set is optimistic. Each row is labelled from the Phase 6 manifests (recogniser_use()):
  group = recogniser-validation | recogniser-training | independent,  font = real-<group>:<site>
so eval_word_images reports them per group; only 'independent' rows may be quoted as an unbiased real-photo result
(none exist at present).
"""
import sys, json, csv, argparse
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'src'))

OUT = ROOT / 'tests' / 'p7_images' / 'inscription'
MANIFESTS = {'recogniser-validation': ['datasets/inscription_ocr/real/dev/manifest.csv', 'datasets/inscription_ocr/real/dev/manifest_checked.csv'],
             'recogniser-training': ['datasets/inscription_ocr/real/train/manifest.csv', 'datasets/inscription_ocr/real/train/manifest_checked.csv']}


def _photo_key(p):
    """Photo identity across path styles ('photos/x/A_b.jpg', 'File:A b.jpg', '..._thumb3840px.jpg')."""
    s = Path(p.split(' | ')[0].replace('File:', '')).stem.lower().replace(' ', '_')
    return s.replace('_thumb3840px', '')


def recogniser_use():
    """photo key -> 'recogniser-validation' / 'recogniser-training' from the provenance column of the Phase 6 manifests."""
    use = {}
    for group in ('recogniser-validation', 'recogniser-training'):         # training wins if a photo is in both
        for m in MANIFESTS[group]:
            if (ROOT / m).exists():
                for r in csv.DictReader(open(ROOT / m, encoding='utf-8')):
                    use[_photo_key(r['provenance'])] = group
    return use


def label(row, use):
    g = use.get(_photo_key(row['photo']), 'independent')
    site = row['font'].split(':', 1)[1] if ':' in row['font'] else row['font']
    return dict(row, group=g, font=f'real-{g}:{site}')


def relabel():
    """Re-label an existing expected.csv in place (images untouched)."""
    use = recogniser_use()
    rows = [label(r, use) for r in csv.DictReader(open(OUT / 'expected.csv', encoding='utf-8'))]
    with open(OUT / 'expected.csv', 'w', newline='', encoding='utf-8') as fh:
        wr = csv.DictWriter(fh, fieldnames=list(rows[0].keys())); wr.writeheader(); wr.writerows(rows)
    for r in rows:
        print(r['file'], r['group'], r['font'], r['photo'])


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--relabel', action='store_true'); a = ap.parse_args()
    if a.relabel:
        return relabel()
    from brahmi_transcript.script import text_to_tokens
    from dhamma_lipi.vocab import default_vocabulary
    V = default_vocabulary(); use = recogniser_use()
    R = json.loads((ROOT / 'tests' / 'reference_passages.json').read_text(encoding='utf-8'))
    (OUT / 'img').mkdir(parents=True, exist_ok=True)
    rows, sheet = [], []
    for d in sorted((ROOT / 'datasets/inscription_ocr' / 'diag').iterdir()):
        f = d / 'candidates.json'
        if not f.exists():
            continue
        c = json.loads(f.read_text(encoding='utf-8'))
        ref = R[c['key']]
        idx = ref.get('photo_lines', {}).get(c['photo'], list(range(len(ref['brahmi_lines']))))
        words, k = [], 0                                    # (brahmi word, [ref indices])
        for li in idx:
            for w in ref['brahmi_lines'][li].split():
                n = sum(t['kind'] == 'aks' for t in text_to_tokens(w))
                words.append((w, list(range(k, k + n)), li + 1)); k += n
        box_of = {x['ref_index']: x['box'] for x in c['candidates'] if x.get('ref_index') is not None}
        img = cv2.imread(str(ROOT / c['photo']))
        for w, ids, line in words:
            lw = V.lookup_word(w)
            if lw['status'] != 'found' or not all(i in box_of for i in ids):
                continue
            bs = np.array([box_of[i] for i in ids])
            x0, y0, x1, y1 = bs[:, 0].min(), bs[:, 1].min(), bs[:, 2].max(), bs[:, 3].max()
            mx, my = 0.12 * (y1 - y0), 0.45 * (y1 - y0)      # tight sideways: inscriptions have no word spaces
            X0, Y0, X1, Y1 = int(max(0, x0 - mx)), int(max(0, y0 - my)), int(min(img.shape[1], x1 + mx)), int(min(img.shape[0], y1 + my))
            crop = img[Y0:Y1, X0:X1]
            fn = f'insc_{len(rows):03d}.jpg'; cv2.imwrite(str(OUT / 'img' / fn), crop)
            e = lw['entries'][0]
            rows.append(label(dict(file=f'img/{fn}', expect='word', entry_id=e['entry_id'], text=w, font=f'real:{c["key"]}',
                                   photo=c['photo'], line=line, box=[X0, Y0, X1, Y1], list_meaning=e['english'][:60],
                                   list_status=e['status']), use))
            h = 180; sm = cv2.resize(crop, (max(1, int(crop.shape[1] * h / crop.shape[0])), h))[:, :360]
            sheet.append(cv2.copyMakeBorder(sm, 3, 3, 3, 363 - sm.shape[1], cv2.BORDER_CONSTANT, value=(128, 128, 128)))
    with open(OUT / 'expected.csv', 'w', newline='', encoding='utf-8') as fh:
        wr = csv.DictWriter(fh, fieldnames=list(rows[0].keys())); wr.writeheader(); wr.writerows(rows)
    if sheet:
        while len(sheet) % 3:
            sheet.append(np.full_like(sheet[0], 128))
        cv2.imwrite(str(ROOT / 'tmp' / 'p7_inscription_sheet.png'), np.vstack([np.hstack(sheet[i:i + 3]) for i in range(0, len(sheet), 3)]))
    for r in rows:
        print(r['file'], r['text'], r['font'], 'line', r['line'], r['list_meaning'])


if __name__ == '__main__':
    main()
