"""Render Brahmi text to images with exact per-akshara boxes (Qt text shaping, so vowel signs and conjuncts are placed
by the font), and compose handwritten-style lines from single-glyph crops.

Used for
  * the held-out CLEAR-IMAGE test set (font: Segoe UI Historic, Windows system font, never used for training;
    handwritten: data/Brahmi_cleaned TEST split glyphs, never used for training), and
  * synthetic training data (font: Noto Sans Brahmi, OFL, sources/fonts_p5; handwritten: Brahmi_cleaned TRAIN split).
Every generated sample is marked synthetic in its manifest.
"""
import sys, csv, random
from pathlib import Path

import numpy as np
import cv2
from PIL import Image

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'src'))
from brahmi_transcript.script import text_to_tokens, iast_to_brahmi  # noqa: E402

FONT_TEST = Path(r'C:\Windows\Fonts\seguihis.ttf')
FONT_TRAIN = ROOT / 'sources' / 'fonts_p5' / 'NotoSansBrahmi-Regular.ttf'

_app = None
_families = {}


def _qt():
    global _app
    from PySide6.QtWidgets import QApplication
    if QApplication.instance() is None:
        _app = QApplication(['render', '-platform', 'offscreen'])
    return QApplication.instance()


def _family(font_path):
    from PySide6.QtGui import QFontDatabase
    _qt()
    fp = str(font_path)
    if fp not in _families:
        fid = QFontDatabase.addApplicationFont(fp)
        fams = QFontDatabase.applicationFontFamilies(fid)
        if not fams:
            raise RuntimeError(f'cannot load font {fp}')
        _families[fp] = fams[0]
    return _families[fp]


def render_line(aksharas, font_path, px=64, pad=None, gap_after=None):
    """aksharas: list of Brahmi strings (one per akshara) or None for a word space. Returns (grey uint8 HxW, boxes)
    with boxes [x0,y0,x1,y1] per akshara (ink extent), black text on white."""
    from PySide6.QtGui import QImage, QPainter, QFont, QFontMetricsF, QColor
    from PySide6.QtCore import Qt, QPointF
    fam = _family(font_path)
    f = QFont(fam); f.setPixelSize(px)
    fm = QFontMetricsF(f)
    text = ''.join(a if a is not None else ' ' for a in aksharas)
    pad = pad if pad is not None else px // 2
    W = int(fm.horizontalAdvance(text) + 2 * pad + 4); H = int(fm.height() * 1.6 + 2 * pad)
    img = QImage(W, H, QImage.Format_Grayscale8); img.fill(QColor(255, 255, 255))
    p = QPainter(img); p.setRenderHint(QPainter.Antialiasing); p.setFont(f); p.setPen(QColor(0, 0, 0))
    base = pad + fm.ascent() * 1.15
    p.drawText(QPointF(pad, base), text); p.end()
    g = np.array(img.constBits(), dtype=np.uint8).reshape(H, img.bytesPerLine())[:, :W].copy()
    boxes, prefix = [], ''
    for a in aksharas:
        if a is None:
            prefix += ' '; boxes.append(None); continue
        x0 = pad + fm.horizontalAdvance(prefix); prefix += a; x1 = pad + fm.horizontalAdvance(prefix)
        cols = g[:, max(0, int(x0) - 1):min(W, int(np.ceil(x1)) + 1)] < 128
        ys = np.nonzero(cols.any(1))[0]; xs = np.nonzero(cols.any(0))[0]
        if len(ys) == 0:
            boxes.append(None); continue
        bx0 = max(0, int(x0) - 1) + xs.min(); bx1 = max(0, int(x0) - 1) + xs.max() + 1
        boxes.append([int(bx0), int(ys.min()), int(bx1), int(ys.max()) + 1])
    return g, boxes


def aksharas_of(text):
    """Brahmi/IAST text -> per-line lists of (brahmi string or None for a space, iast)."""
    lines = []
    for line in text.split('\n'):
        out = []
        for t in text_to_tokens(line):
            if t['kind'] == 'space':
                if out and out[-1][0] is not None:
                    out.append((None, ' '))
            elif t['kind'] == 'aks':
                out.append((t.get('brahmi') or iast_to_brahmi(t['alts'][0][0]), t['alts'][0][0]))
        while out and out[-1][0] is None:
            out.pop()
        lines.append(out)
    return lines


def compose_page(lines_aks, font_path, px=64, line_gap=0.9, margin=None):
    """Several lines -> page grey + list of lines, each a list of (box, iast)."""
    rendered = []
    for L in lines_aks:
        g, b = render_line([a for a, _ in L], font_path, px)
        rendered.append((g, [(bb, i) for bb, (a, i) in zip(b, L) if a is not None and bb is not None]))
    margin = margin if margin is not None else px // 2
    W = max(g.shape[1] for g, _ in rendered) + 2 * margin
    hs = [g.shape[0] for g, _ in rendered]
    H = int(sum(hs) * line_gap) + 2 * margin + px
    page = np.full((H, W), 255, np.uint8); y = margin; out = []
    for g, items in rendered:
        h, w = g.shape
        page[y:y + h, margin:margin + w] = np.minimum(page[y:y + h, margin:margin + w], g)
        out.append([([b[0] + margin, b[1] + y, b[2] + margin, b[3] + y], i) for b, i in items])
        y += int(h * line_gap)
    return page, out


# ---- handwritten-style composition from single-glyph crops (Brahmi_cleaned) ----
def glyph_bank(split):
    fmap = {r['folder_id']: r for r in csv.DictReader(open(ROOT / 'data' / 'mapping' / 'folder_character_map.csv', encoding='utf-8-sig'))}
    bank = {}
    for d in (ROOT / 'data' / 'Brahmi_cleaned' / split).iterdir():
        m = fmap.get(d.name)
        if not m or m['confidence'] not in ('high', 'medium') or not m['iast']:
            continue
        bank.setdefault(m['iast'], []).extend(sorted(d.iterdir()))
    return bank


def compose_handwritten(lines_iast, bank, rng, h=72, gap=0.18, line_gap=1.7):
    """lines_iast: list of lists of IAST aksharas (None = space). Glyph crops are scaled to height h with jitter."""
    rows = []
    for L in lines_iast:
        x, items, row = 0, [], []
        for a in L:
            if a is None:
                x += int(h * 0.6); continue
            f = rng.choice(bank[a])
            g = np.asarray(Image.open(f).convert('L'), dtype=np.float32)
            g = (g - g.min()) / max(1, g.max() - g.min())
            m = g < 0.5
            ys, xs = np.nonzero(m)
            g = g[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
            hh = int(h * rng.uniform(0.85, 1.1)); s = hh / g.shape[0]
            w = max(4, int(g.shape[1] * s * rng.uniform(0.9, 1.1)))
            g = cv2.resize(g, (w, hh), interpolation=cv2.INTER_AREA)
            dy = int(rng.integers(-h // 10, h // 10 + 1))
            row.append((x, dy, g)); items.append(([x, dy, x + w, dy + hh], a))
            x += w + int(h * gap * rng.uniform(0.7, 1.3))
        rows.append((x, row, items))
    W = max(r[0] for r in rows) + 2 * h; H = int(len(rows) * h * line_gap) + 2 * h
    page = np.ones((H, W), np.float32); out = []; y = h
    for _, row, items in rows:
        for x, dy, g in row:
            yy = y + dy + h // 5
            page[yy:yy + g.shape[0], h + x:h + x + g.shape[1]] = np.minimum(page[yy:yy + g.shape[0], h + x:h + x + g.shape[1]], g)
        out.append([([b[0] + h, b[1] + y + h // 5, b[2] + h, b[3] + y + h // 5], a) for b, a in items])
        y += int(h * line_gap)
    return (page * 255).astype(np.uint8), out


# ---- camera-like degradation (paper photo) ----
def photo_like(g, rng, strength=1.0):
    """Grey page -> phone-photo look: paper tint, lighting gradient, slight perspective, blur, noise, JPEG.
    Returns (image, 3x3 homography applied) so boxes can be mapped."""
    H, W = g.shape
    f = g.astype(np.float32) / 255
    ink = rng.uniform(0.05, 0.25); paper = rng.uniform(0.75, 0.97)
    f = ink + (paper - ink) * f
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    ang = rng.uniform(0, 2 * np.pi)
    grad = (np.cos(ang) * xx / W + np.sin(ang) * yy / H)
    f = f * (1 - 0.25 * strength * (grad - grad.min()) / max(1e-6, np.ptp(grad)))
    d = 0.06 * strength * min(W, H)
    src = np.float32([[0, 0], [W, 0], [W, H], [0, H]])
    dst = src + rng.uniform(-d, d, size=(4, 2)).astype(np.float32)
    dst -= dst.min(0)
    M = cv2.getPerspectiveTransform(src, dst)
    OW, OH = int(dst[:, 0].max()) + 1, int(dst[:, 1].max()) + 1
    f = cv2.warpPerspective(f, M, (OW, OH), borderValue=float(paper * 0.9))
    k = rng.choice([0, 1, 1, 2]) * strength
    if k > 0:
        f = cv2.GaussianBlur(f, (0, 0), 0.4 + 0.5 * k)
    f = f + rng.normal(0, 0.02 + 0.02 * strength, f.shape).astype(np.float32)
    out = np.clip(f * 255, 0, 255).astype(np.uint8)
    ok, enc = cv2.imencode('.jpg', out, [cv2.IMWRITE_JPEG_QUALITY, int(rng.integers(55, 92))])
    return cv2.imdecode(enc, cv2.IMREAD_GRAYSCALE), M


def map_box(b, M):
    pts = np.float32([[b[0], b[1]], [b[2], b[1]], [b[2], b[3]], [b[0], b[3]]]).reshape(-1, 1, 2)
    q = cv2.perspectiveTransform(pts, M).reshape(-1, 2)
    return [int(q[:, 0].min()), int(q[:, 1].min()), int(np.ceil(q[:, 0].max())), int(np.ceil(q[:, 1].max()))]
