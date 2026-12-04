"""Predict the provisional dataset folder ID for one character crop.

    .venv\\Scripts\\python.exe -I src\\recognition\\glyph_baseline\\predict.py --image <path-to-crop> [--artifacts models\\glyph_baseline] [--topk 3]

Loads best_model.pt, class_index.json and preprocess.json from the artifacts folder (nothing is
re-derived from data folders). Output folder IDs are dataset class IDs, not verified characters.
Phase 2: the raw crop first passes the readability gate in recognizer.py; empty or uniform crops are reported
as UNREADABLE instead of receiving a class.
"""
import sys, argparse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from PIL import Image
from common import ROOT
from recognizer import Recognizer


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--image', required=True)
    p.add_argument('--artifacts', default=str(ROOT / 'models' / 'glyph_baseline'))
    p.add_argument('--topk', type=int, default=3)
    a = p.parse_args()
    rec = Recognizer(a.artifacts)
    img_path = Path(a.image)
    r = rec.predict_pil(Image.open(img_path), topk=a.topk)
    parent, split = img_path.resolve().parent.name, img_path.resolve().parent.parent.name
    expected = parent if parent.isdigit() and split in ('train', 'validation', 'test') else 'unknown (path is not <split>/<folder_id>/file)'
    print(f'image:              {img_path}')
    print(f'checkpoint:         {rec.artifacts / "best_model.pt"} (epoch {rec.ckpt_meta["epoch"]}, val macro-F1 {rec.ckpt_meta["val_macro_f1"]:.4f})')
    print(f'expected folder ID: {expected}')
    print(f'readability:        {r["status"]}' + (f'  ({r["reason"]})' if r['reason'] else ''))
    if not r['top']:
        print('  result: UNREADABLE - no class prediction is made for this crop')
    for k, (fid, s) in enumerate(r['top'], 1):
        mark = '  <- matches expected' if fid == expected else ''
        print(f'  top{k}: folder {fid:>4}  score {s:.4f}{mark}')
    print('note: folder IDs are provisional dataset classes, not verified Brahmi characters')


if __name__ == '__main__':
    main()
