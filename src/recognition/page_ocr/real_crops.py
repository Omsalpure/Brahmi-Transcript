"""Provenance-tracked REAL stone-photo crops from TRAINING sites (Phase 4 had none).

    .venv\\Scripts\\python.exe -I -X utf8 src\\recognition\\page_ocr\\real_crops.py --engine-models models\\page_ocr\\selected_round_a.json

For every photo in photos/train_p5/manifest.json (Wikimedia Commons, licence and author recorded; training-site
group only, asserted against src/recognition/glyph_detector/sources.SITES):
  1. Full-photo OCR with the Phase 5 engine (automatic scale, lines and glyph boxes; no manual input).
  2. The detected glyph sequence (all lines, reading order) is aligned to the site's published reading (Hultzsch 1925
     text, datasets/glyph_detector/readings/<site>.json) with the Phase 4 semi-global aligner and the Phase 5 recogniser as emitter.
  3. A crop is kept for training only when the alignment is confident (the Phase 4 rules: not restored, not a
     cluster, >= 2 of 4 neighbours consistent, recogniser agrees: p >= 0.05 or rank <= 3) AND the photo as a whole
     aligned coherently (>= 40% of its glyphs confident). Everything else goes to the review queue with its reason.
Output: datasets/page_ocr/real_crops/crops/*.png, datasets/page_ocr/real_crops/manifest.csv (source_kind photo_real), review_queue.csv,
        summary.json (counts per site / photo).
"""
import sys, json, csv, argparse, shutil, math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
for p in (ROOT / 'src', ROOT / 'src' / 'recognition' / 'glyph_detector', ROOT / 'src' / 'recognition' / 'page_ocr', ROOT / 'src' / 'recognition' / 'glyph_baseline', ROOT / 'src' / 'recognition' / 'photo_preprocessing'):
    sys.path.insert(0, str(p))
import numpy as np                                  # noqa: E402
from PIL import Image                               # noqa: E402
from sources import SITES                           # noqa: E402
import align                                        # noqa: E402
import factor_model as fm                           # noqa: E402
from recognizer5 import Recognizer5                 # noqa: E402

OUT = ROOT / 'datasets/page_ocr' / 'real_crops'


class Emitter5(fm.FactorEmitter):
    def __init__(self, rec):
        self.r = rec; self.name = 'phase5 recogniser'

    def prepare(self, items):
        imgs = [Image.open(ROOT / it['grey']).convert('L') for it in items]
        lc, lv, ln, _ = self.r.raw(imgs)
        self.lc, self.lv, self.ln = lc, lv, ln
        self.n = len(imgs); self._cache = {}
        self.joint = (lc[:, :, None, None] + lv[:, None, :, None] + ln[:, None, None, :]).reshape(self.n, -1).numpy()


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    ap = argparse.ArgumentParser(); ap.add_argument('--models', required=True, help='selected.json of the engine used for harvesting')
    ap.add_argument('--min-photo-conf', type=float, default=0.4)
    ap.add_argument('--exclude-sites', nargs='*', default=['nigali_sagar'],
                    help='nigali_sagar: same inscription as a development photo (kept out so the development score stays clean)')
    a = ap.parse_args()
    from brahmi_transcript.learned_ocr5 import LearnedOCR5
    from brahmi_transcript.page_ocr import OCRError
    sel_dir = ROOT / Path(a.models).parent
    tmpdir = OUT / 'engine'; tmpdir.mkdir(parents=True, exist_ok=True)
    shutil.copy(ROOT / a.models, tmpdir / 'selected.json')
    ocr = LearnedOCR5(model_dir=tmpdir)
    emitter = Emitter5(ocr.rec)
    man = json.loads((ROOT / 'photos' / 'train_p5' / 'manifest.json').read_text(encoding='utf-8'))
    (OUT / 'crops').mkdir(parents=True, exist_ok=True)
    rows, queue, summary = [], [], []
    for k, ph in enumerate(man):
        site = ph['site_key']
        if site in a.exclude_sites:
            summary.append(dict(photo=ph['path'], site=site, excluded='site excluded from harvesting')); continue
        assert SITES[site]['group'] == 'train', (site, SITES[site]['group'])
        run = OUT / 'runs' / f'{k:03d}_{site}'
        try:
            toks, diag = ocr.run(ROOT / ph['path'], save_dir=run)
        except OCRError as e:
            summary.append(dict(photo=ph['path'], site=site, error=str(e))); print(site, 'OCR:', e); continue
        lines = []
        for L in diag['lines']:
            items = []
            for g in L['glyphs']:
                stem = f"line{L['line']:02d}_g{g['index']:03d}"
                items.append(dict(box=g['box_photo_rotated'], mask=None, grey=str((run / 'crops' / f'{stem}_grey.png').relative_to(ROOT))))
            lines.append(items)
        meta = dict(plate=f'photo_{k:03d}_{site}', site=site, group='train', lines=lines)
        res = align.label_plate(meta, align.load_reference(site), emitter)
        n = len(res); conf = [r for r in res if r['status'] == 'confident']
        photo_ok = n >= 8 and len(conf) / max(1, n) >= a.min_photo_conf
        summary.append(dict(photo=ph['path'], site=site, glyphs=n, confident=len(conf), photo_coherent=photo_ok,
                            glyph_height_px=diag['glyph_height_px'], lines=diag['n_lines'], license=ph.get('license')))
        print(site, Path(ph['path']).name[:40], 'glyphs', n, 'confident', len(conf), 'kept' if photo_ok else 'NOT kept', flush=True)
        for r in res:
            f = fm.factorise(r['label']) if r.get('label') else None
            if photo_ok and r['status'] == 'confident' and f is not None:
                dst = OUT / 'crops' / f"{k:03d}_{site}_{Path(r['grey']).stem}.png"
                shutil.copy(ROOT / r['grey'], dst)
                rows.append(dict(path=str(dst.relative_to(ROOT)), source_kind='photo_real', site=site, split='train', label=r['label'],
                                 cons=f[0], vowel=f[1], anus=f[2], label_status='aligned to published reading (confident)',
                                 alignment_confidence=r['alignment_confidence'], synthetic=0,
                                 provenance=f"{ph.get('commons_title')} | {ph.get('license')} | {ph.get('artist')} | reading: Hultzsch 1925 "
                                            f"{r.get('edict')} line {r.get('ref_line')}"))
            else:
                queue.append(dict(photo=ph['path'], site=site, grey=r['grey'], label=r.get('label'), reference_iast=r.get('reference_iast'),
                                  status=r['status'] if photo_ok else 'photo not coherently aligned', reason=r.get('reason', ''),
                                  emission_p=r.get('emission_p'), edict=r.get('edict'), ref_line=r.get('ref_line')))
    fields = ['path', 'source_kind', 'site', 'split', 'label', 'cons', 'vowel', 'anus', 'label_status', 'alignment_confidence', 'synthetic', 'provenance']
    with open(OUT / 'manifest.csv', 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=fields); w.writeheader(); w.writerows(rows)
    if queue:
        with open(OUT / 'review_queue.csv', 'w', newline='', encoding='utf-8') as f:
            w = csv.DictWriter(f, fieldnames=list(queue[0].keys())); w.writeheader(); w.writerows(queue)
    by_site = {}
    for r in rows:
        by_site[r['site']] = by_site.get(r['site'], 0) + 1
    (OUT / 'summary.json').write_text(json.dumps(dict(photos=summary, crops=len(rows), crops_by_site=by_site, review_queue=len(queue)),
                                                 indent=1, ensure_ascii=False), encoding='utf-8')
    print('real crops', len(rows), by_site, 'review queue', len(queue))


if __name__ == '__main__':
    main()
