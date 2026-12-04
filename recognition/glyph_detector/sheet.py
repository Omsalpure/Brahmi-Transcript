"""Contact sheet of labelled crops for visual checking: python -I -X utf8 src/recognition/glyph_detector/sheet.py <labels.json|dir> <out.png> [status] [n]"""
import sys, json, random
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
ROOT = Path(__file__).resolve().parents[3]
src, out = Path(sys.argv[1]), sys.argv[2]
status = sys.argv[3] if len(sys.argv) > 3 else 'confident'; n = int(sys.argv[4]) if len(sys.argv) > 4 else 60
files = [src] if src.is_file() else sorted(src.glob('*.json'))
rows = [r for f in files for r in json.loads(f.read_text(encoding='utf-8')) if r.get('status') == status and r.get('label')]
random.Random(0).shuffle(rows); rows = rows[:n]
T = 64; cols = 12; f = ImageFont.truetype('arial.ttf', 13)
G = Image.new('L', (cols * (T + 4), ((len(rows) + cols - 1) // cols) * (T + 18)), 255); d = ImageDraw.Draw(G)
for k, r in enumerate(rows):
    im = Image.open(ROOT / r['grey']).convert('L'); im.thumbnail((T, T))
    x, y = (k % cols) * (T + 4), (k // cols) * (T + 18)
    G.paste(im, (x + (T - im.width) // 2, y)); d.text((x + 2, y + T + 1), r['label'], fill=0, font=f)
G.save(out); print(len(rows), 'crops ->', out)
