"""Phase 7 word-image sets for Photo mode (separate from training renders: other seeds, sizes and degradations).

    .venv\\Scripts\\python.exe -I -X utf8 src\\recognition\\word_ocr_training\\make_test_images.py --set dev|print|unseen_font|handwriting|negatives|names|names_fresh|lookalike

Sets (written to tests/p7_images/<set>/ with expected.csv):
  dev          threshold tuning ONLY: held-out validation words (never in training renders) in the training fonts, plus
               out-of-list words and text-free images. Not used for any reported score.
  print        CONTROLLED test: every one of the 3,000 list words once, fonts alternating by entry (Noto Sans Brahmi /
               Segoe UI Historic = the training fonts), mild camera-like degradation, new random seed.
  unseen_font  every list word that Adinatha Tamil Brahmi can render completely (a font never used in training).
  handwriting  every list word whose aksharas all exist in the Brahmi_cleaned TEST split (never used in training),
               composed from those handwritten glyph images (rendered handwriting, not a camera photo).
  negatives    out-of-list Marathi words (candidates not selected) in the training fonts + text-free images
               (plain paper, stone texture from a photo margin, Latin and Devanagari text). The dev text-free images
               come from other photos, regions, words and Latin fonts (NEG_SOURCES), so the tuned thresholds are not
               scored on near-duplicates; the out-of-list words of dev and negatives are disjoint (is_val split).
  names        the two full names from data/dhamma_lipi_names.csv in both training fonts and the unseen font where possible.
               DEVELOPMENT ONLY since the v2 name fix was found on it (freeze.json note) - quote names_fresh instead.
  names_fresh  blind names set made after the freeze: both names, 4 renders per font (Noto, Segoe, Adinatha where it
               covers the letters), new seed, px / padding / degradation ranges outside those of 'names', 1-2 word
               spaces, small rotations. A handwritten composition is added only if the TEST glyph bank has every akshara;
               the set's README.md records what is missing.
  lookalike    kind=list_neighbour: list words with another list word one akshara factor away (same akshara count, one
               akshara differs in its consonant, subjoined consonant, vowel sign or anusvara/visarga), up to 300, taken
               pair by pair; kind=near_miss: up to 300 out-of-list words made by changing ONE vowel sign or consonant of a
               list word (confusable letters preferred), kept only if no exact / loose / variant key hits the list or a
               name word. Each word: Noto or Segoe (alternating) + Adinatha where covered + TEST-bank handwriting where
               covered. Columns kind, change (factor changed), pair (the list neighbour / source word).
"""
import sys, csv, json, argparse, zlib
from pathlib import Path

import numpy as np
import cv2

ROOT = Path(__file__).resolve().parents[3]
for p in (ROOT / 'src', ROOT / 'src' / 'recognition' / 'glyph_detector', ROOT / 'src' / 'recognition' / 'page_ocr', ROOT / 'src' / 'recognition' / 'inscription_ocr', ROOT / 'src' / 'recognition' / 'word_ocr_training'):
    sys.path.insert(0, str(p))
import render                                                   # noqa: E402
from make_train_render import word_aksharas, is_val, rotate     # noqa: E402
from labels7 import factorise7, compose7, CONS_V, VOWELS7       # noqa: E402

OUT = ROOT / 'tests' / 'p7_images'
ADINATHA = Path(r'D:\dl_p7\fonts\adinatha\Adinatha-Tamil-Brahmi.otf')
FONTS = {'noto': render.FONT_TRAIN, 'segoe': render.FONT_TEST}


def vocab_rows():
    return list(csv.DictReader(open(ROOT / 'data' / 'dhamma_lipi_words.csv', encoding='utf-8')))


def page(text_aks, font, rng, px_range=(40, 120), strength=(0.0, 0.6), pad_range=(0.6, 1.6), deg=0.0):
    px = int(rng.integers(*px_range))
    g, _ = render.render_line(text_aks, font, px=px, pad=int(px * rng.uniform(*pad_range)))
    if deg:
        g, _ = rotate(g, [], deg)
    img, _ = render.photo_like(g, rng, strength=float(rng.uniform(*strength)))
    return img


def name_aks(text, spaces=1):
    """Full name -> Brahmi aksharas with `spaces` word spaces (None) between the words."""
    aks = []
    for wi, wd in enumerate(text.split()):
        aks += [None] * spaces if wi else []
        aks += [b for b, _ in word_aksharas(wd)]
    return aks


def hand(iasts, bank, rng):
    """Handwritten composition from the TEST glyph bank (None = word space), as in the 'handwriting' set."""
    g, _ = render.compose_handwritten([iasts], bank, rng, h=int(rng.integers(50, 90)))
    return render.photo_like(g, rng, strength=float(rng.uniform(0, 0.6)))[0]


def supported_by(font_path, brahmi):
    from PySide6.QtGui import QRawFont
    render._qt()
    f = QRawFont(str(font_path), 40)
    return all(f.supportsCharacter(ord(c)) for c in brahmi if ord(c) > 0x2000)


def write(set_name, items, note=''):
    d = OUT / set_name; (d / 'img').mkdir(parents=True, exist_ok=True)
    for old in (d / 'img').glob(f'{set_name}_*.png'):           # a re-run with fewer items leaves no stale images
        old.unlink()
    if note:
        (d / 'README.md').write_text(note, encoding='utf-8')
    rows = []
    for k, (img, exp) in enumerate(items):
        fn = f'{set_name}_{k:05d}.png'; cv2.imwrite(str(d / 'img' / fn), img)
        rows.append(dict(file=f'img/{fn}', **exp))
    with open(d / 'expected.csv', 'w', newline='', encoding='utf-8') as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
    print(set_name, len(rows), '->', d)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--set', required=True); a = ap.parse_args()
    render._qt()
    V = vocab_rows(); in_list = {r['dhamma_lipi'] for r in V}
    items = []
    if a.set == 'dev':
        rng = np.random.default_rng(1001)
        dev_words = [r for r in V if is_val(r['dhamma_lipi'])][:250]
        for k, r in enumerate(dev_words):
            aks = word_aksharas(r['dhamma_lipi'])
            fk = 'noto' if k % 2 else 'segoe'
            items.append((page([b for b, _ in aks], FONTS[fk], rng), dict(expect='word', entry_id=r['entry_id'], text=r['dhamma_lipi'], font=fk)))
        out = [json.loads(l)['brahmi'] for l in open(ROOT / 'datasets/word_ocr' / 'vocab_scored.jsonl', encoding='utf-8')]
        out = [w for w in out if w not in in_list and is_val(w)][:120]
        for k, w in enumerate(out):
            aks = word_aksharas(w)
            items.append((page([b for b, _ in aks], FONTS['noto' if k % 2 else 'segoe'], rng), dict(expect='not_in_list', entry_id='', text=w, font='')))
        items += negatives(rng, 40, 'dev')
    elif a.set == 'print':
        rng = np.random.default_rng(9001)
        for k, r in enumerate(V):
            fk = 'noto' if zlib.crc32(r['entry_id'].encode()) % 2 else 'segoe'
            aks = word_aksharas(r['dhamma_lipi'])
            items.append((page([b for b, _ in aks], FONTS[fk], rng), dict(expect='word', entry_id=r['entry_id'], text=r['dhamma_lipi'], font=fk)))
    elif a.set == 'unseen_font':
        rng = np.random.default_rng(9002)
        for r in V:
            if supported_by(ADINATHA, r['dhamma_lipi']):
                aks = word_aksharas(r['dhamma_lipi'])
                items.append((page([b for b, _ in aks], ADINATHA, rng), dict(expect='word', entry_id=r['entry_id'], text=r['dhamma_lipi'], font='adinatha')))
    elif a.set == 'handwriting':
        rng = np.random.default_rng(9003)
        bank = render.glyph_bank('test')
        for r in V:
            aks = word_aksharas(r['dhamma_lipi'])
            if aks and all(i in bank for _, i in aks):
                g, _ = render.compose_handwritten([[i for _, i in aks]], bank, rng, h=int(rng.integers(50, 90)))
                img, _ = render.photo_like(g, rng, strength=float(rng.uniform(0, 0.6)))
                items.append((img, dict(expect='word', entry_id=r['entry_id'], text=r['dhamma_lipi'], font='handwritten-test-split')))
    elif a.set == 'negatives':
        rng = np.random.default_rng(9004)
        out = [json.loads(l)['brahmi'] for l in open(ROOT / 'datasets/word_ocr' / 'vocab_scored.jsonl', encoding='utf-8')]
        from dhamma_lipi.vocab import loose_key
        keys = {loose_key(w) for w in in_list}
        out = [w for w in out if loose_key(w) not in keys and not is_val(w) and all(factorise7(i) for _, i in word_aksharas(w))]
        rng.shuffle(out)
        for k, w in enumerate(out[:300]):
            items.append((page([b for b, _ in word_aksharas(w)], FONTS['noto' if k % 2 else 'segoe'], rng),
                          dict(expect='not_in_list', entry_id='', text=w, font='noto' if k % 2 else 'segoe')))
        items += negatives(rng, 60, 'test')
    elif a.set == 'names':
        rng = np.random.default_rng(9005)
        for n in csv.DictReader(open(ROOT / 'data' / 'dhamma_lipi_names.csv', encoding='utf-8')):
            for fk, fp in list(FONTS.items()) + ([('adinatha', ADINATHA)] if supported_by(ADINATHA, n['dhamma_lipi']) else []):
                for k in range(3):
                    aks = []
                    for wi, wd in enumerate(n['dhamma_lipi'].split()):
                        if wi:
                            aks.append(None)
                        aks += [b for b, _ in word_aksharas(wd)]
                    items.append((page(aks, fp, rng), dict(expect='name', entry_id=n['name_id'], text=n['dhamma_lipi'], font=fk)))
    elif a.set == 'names_fresh':
        return names_fresh()
    elif a.set == 'lookalike':
        return lookalike(V)
    else:
        raise SystemExit(f'unknown set {a.set}')
    write(a.set, items)


def names_fresh():
    """Blind names set (see module docstring). 'names' used px 40-119, pad 0.6-1.6 px, strength 0-0.6, 1 space, no
    rotation; here renders alternate small (px 30-39, pad 0.2-0.5) / large (px 121-160, pad 1.7-2.4), strength 0.3-0.85,
    renders 3-4 have two word spaces and a 2-6 degree rotation."""
    rng = np.random.default_rng(9007)                             # unused by any other set
    bank = render.glyph_bank('test'); items, notes = [], []
    for n in csv.DictReader(open(ROOT / 'data' / 'dhamma_lipi_names.csv', encoding='utf-8')):
        t = n['dhamma_lipi']; exp = dict(expect='name', entry_id=n['name_id'], text=t)
        fonts = list(FONTS.items()) + ([('adinatha', ADINATHA)] if supported_by(ADINATHA, t) else [])
        if len(fonts) < 3:
            notes.append(f'- {n["name_id"]} {t}: Adinatha Tamil Brahmi does not cover every letter, no Adinatha renders.')
        for fk, fp in fonts:
            for k in range(4):
                small = k % 2 == 0
                deg = float(rng.uniform(2, 6) * rng.choice([-1, 1])) if k >= 2 else 0.0
                img = page(name_aks(t, 1 + k // 2), fp, rng, px_range=(30, 40) if small else (121, 161), strength=(0.3, 0.85),
                           pad_range=(0.2, 0.5) if small else (1.7, 2.4), deg=deg)
                items.append((img, dict(exp, font=fk)))
        iasts = [[i for _, i in word_aksharas(w)] for w in t.split()]
        miss = sorted({i for w in iasts for i in w if i not in bank})
        if miss:
            notes.append(f'- {n["name_id"]} {t}: NO handwritten composition - the Brahmi_cleaned TEST glyph bank has no '
                         f'glyphs for {", ".join(miss)} (bank: {len(bank)} aksharas). Handwritten names remain untested.')
        else:
            for k in range(4):
                seq = [x for wi, w in enumerate(iasts) for x in ([None] if wi else []) + w]
                items.append((hand(seq, bank, rng), dict(exp, font='handwritten-test-split')))
    note = ('# names_fresh\n\nBlind names test set, generated after the Phase 7 freeze by `src/recognition/word_ocr_training/make_test_images.py --set '
            'names_fresh` (seed 9007). The older `names` set was used to find the v2 name fix and is a development set.\n\n'
            'Coverage notes:\n' + ('\n'.join(notes) if notes else '- all fonts and the handwriting bank cover both names.') + '\n')
    write('names_fresh', items, note)


CONFUSABLE = {'h': ['ph'], 'ph': ['h'], 'j': ['ṅ'], 'ṅ': ['j'], 'l': ['ḷ'], 'ḷ': ['l'], 't': ['ṭ'], 'ṭ': ['t'], 'd': ['ḍ'],
              'ḍ': ['d'], 'n': ['ṇ'], 'ṇ': ['n'], 's': ['ś', 'ṣ'], 'ś': ['s'], 'ṣ': ['s'], 'b': ['v'], 'v': ['b']}
LENGTH = {'a': 'ā', 'ā': 'a', 'e': 'ai', 'ai': 'e', 'o': 'au', 'au': 'o', 'i': 'ī', 'ī': 'i', 'u': 'ū', 'ū': 'u'}
CHANGE = ['consonant', 'subjoined', 'vowel', 'mod']               # index = factor position in factorise7's tuple


def lookalike(V):
    from dhamma_lipi.vocab import default_vocabulary, exact_key, loose_key, variant_key
    from brahmi_transcript.script import iast_to_brahmi
    rng = np.random.default_rng(9008)                             # unused by any other set
    voc = default_vocabulary(); bank = render.glyph_bank('test')
    row_of, fac = {}, {}
    for r in V:                                                   # words the model can spell, found by exact lookup
        w = r['dhamma_lipi']; f = tuple(factorise7(i) for _, i in word_aksharas(w))
        if f and all(f) and voc.lookup_word(w)['status'] == 'found':
            row_of[w], fac[w] = r, f
    # (a) list neighbours: words sharing a key with one factor of one akshara wildcarded differ in exactly that factor
    buckets = {}
    for w, f in fac.items():
        for p in range(len(f)):
            for j in range(4):
                buckets.setdefault((len(f), p, j, f[:p] + (f[p][:j] + ('*',) + f[p][j + 1:],) + f[p + 1:]), []).append(w)
    pairs = sorted({(min(x, y), max(x, y), CHANGE[k[2]]) for k, ws in buckets.items() for x in ws for y in ws
                    if x != y and fac[x] != fac[y]})
    rng.shuffle(pairs)
    rank, order = {}, []                                          # round-robin over change types (only 11 anusvara pairs)
    for p in pairs:
        rank[p[2]] = rank.get(p[2], -1) + 1; order.append((rank[p[2]], p))
    pairs = [p for _, p in sorted(order, key=lambda t: t[0])]
    chosen = {}                                                   # word -> (change, neighbour), both words of a pair
    for x, y, ch in pairs:
        for u, v in ((x, y), (y, x)):
            if u not in chosen and len(chosen) < 300:
                chosen[u] = (ch, v)
    # (b) near misses: one vowel sign or (first) consonant changed; not a list word or name word by any key
    name_words = [w for n in voc.names for w in n['dhamma_lipi'].split()]
    name_keys = {loose_key(w) for w in name_words}; name_vkeys = {variant_key(w) for w in name_words}
    hit = lambda s: (exact_key(s) in voc.exact or loose_key(s) in voc.loose or variant_key(s) in voc.variant  # noqa: E731
                     or loose_key(s) in name_keys or variant_key(s) in name_vkeys)
    srcs = sorted(fac); rng.shuffle(srcs); near = {}
    for k, src in enumerate(srcs):
        if len(near) >= 300:
            break
        f = fac[src]; p = int(rng.integers(len(f))); c1, c2, v, m = f[p]
        if k % 2 and c1 != 'V':                                   # consonant change (confusable letter half the time)
            opts = CONFUSABLE.get(c1) if rng.random() < 0.5 else None
            opts = opts or [c for c in CONS_V if c not in ('V', c1)]
            nf, ch = (str(rng.choice(opts)), c2, v, m), 'consonant'
        else:                                                     # vowel sign change (length partner half the time)
            opts = [LENGTH[v]] if v in LENGTH and rng.random() < 0.5 else [x for x in VOWELS7 if x != v]
            nf, ch = (c1, c2, str(rng.choice(opts)), m), 'vowel'
        aks = [b for b, _ in word_aksharas(src)]
        aks[p] = iast_to_brahmi(compose7(*nf)); w = ''.join(aks)
        back = [factorise7(i) for _, i in word_aksharas(w)]       # must re-read as the intended aksharas
        if back != list(f[:p] + (nf,) + f[p + 1:]) or hit(w) or w in near:
            continue
        near[w] = (ch, src)
    items, fk_alt = [], 0
    for kind, words in (('list_neighbour', chosen), ('near_miss', near)):
        for w, (ch, other) in words.items():
            exp = (dict(expect='word', entry_id=row_of[w]['entry_id']) if kind == 'list_neighbour'
                   else dict(expect='not_in_list', entry_id=''))
            meta = dict(text=w, kind=kind, change=ch, pair=other)
            aks = word_aksharas(w); fk = 'noto' if fk_alt % 2 else 'segoe'; fk_alt += 1
            items.append((page([b for b, _ in aks], FONTS[fk], rng), dict(exp, font=fk, **meta)))
            if supported_by(ADINATHA, w):
                items.append((page([b for b, _ in aks], ADINATHA, rng), dict(exp, font='adinatha', **meta)))
            if all(i in bank for _, i in aks):
                items.append((hand([i for _, i in aks], bank, rng), dict(exp, font='handwritten-test-split', **meta)))
    by = lambda kd: sum(1 for _, e in items if e['kind'] == kd)  # noqa: E731
    note = (f'# lookalike\n\n`src/recognition/word_ocr_training/make_test_images.py --set lookalike` (seed 9008). {len(chosen)} list words with a list '
            f'neighbour one akshara factor away ({len(pairs)} such pairs in the list; {by("list_neighbour")} images) and '
            f'{len(near)} out-of-list near-miss words ({by("near_miss")} images). Expected: the word itself / not_in_list.\n')
    write('lookalike', items, note)


# Text-free / non-Brahmi sources. 'dev' (threshold tuning) and 'test' (the reported negatives set) share NO photo,
# region, word or Latin font, so a threshold tuned to reject the dev images is scored on unseen backgrounds and text.
# Letter-free regions (photo, y0, y1, x0, x1; None = to the edge) were checked by eye. Dev regions come from photos that are
# never reported for Photo mode (Lumbini: Phase 6 development photo; Delhi-Mirath pillar: Phase 5 training-site photo);
# test regions come from the Phase 6 final-test photos (photos/final_p6), which are not used for any Phase 7 tuning.
# The only Devanagari font on this machine is Nirmala (Nirmala.ttc): dev uses its regular face, test its bold face and
# other words - the Devanagari test negatives share the typeface family with dev (documented limitation).
NEG_SOURCES = {
    'dev': dict(regions=[('photos/lumbini_commons/Lumbini_inscription_(complete).jpg', 2520, 2880, 1100, None),
                         ('photos/train_p5/delhi_mirath/Ashokan_pillar1.jpg', 1180, None, 0, 1350)],
                latin=['C:/Windows/Fonts/segoeui.ttf'], deva_bold=False, px=(50, 90),
                latin_words=['house', 'water', 'Hello', 'Mumbai'], deva_words=['घर', 'पाणी', 'नमस्कार', 'शाळा']),
    'test': dict(regions=[('photos/final_p6/kondana_facade/kondana_facade_01.jpg', 3600, None, 0, None),
                          ('photos/final_p6/mehrauli_pillar/mehrauli_pillar_01.jpg', 2800, None, 0, None)],
                 latin=['C:/Windows/Fonts/times.ttf', 'C:/Windows/Fonts/georgia.ttf', 'C:/Windows/Fonts/verdana.ttf'],
                 deva_bold=True, px=(40, 110),
                 latin_words=['river', 'garden', 'Thank you', 'Pune', 'library'], deva_words=['नदी', 'बाग', 'धन्यवाद', 'पुस्तक', 'आकाश']),
}


def _text_image(text, family, px, bold):
    """One line of system-font text (font loaded from file so it renders offscreen), cropped to the ink + margin."""
    from PySide6.QtGui import QImage, QPainter, QFont, QColor
    from PySide6.QtCore import QPointF
    W, H = 1100, 260
    im = QImage(W, H, QImage.Format_Grayscale8); im.fill(QColor(255, 255, 255))
    p = QPainter(im); f = QFont(family); f.setPixelSize(px); f.setBold(bold)
    p.setFont(f); p.setPen(QColor(0, 0, 0)); p.drawText(QPointF(40, 170), text); p.end()
    g = np.array(im.constBits(), dtype=np.uint8).reshape(H, im.bytesPerLine())[:, :W].copy()
    cols = np.where((g < 128).any(0))[0]
    return g[:, :min(W, cols.max() + 40)] if len(cols) else g


def negatives(rng, n, split):
    """n text-free or non-Brahmi images from the sources of `split` ('dev' or 'test', see NEG_SOURCES), in turn:
    plain paper, a letter-free stone / iron surface, a Latin word, a Devanagari word. font column = negative-<kind>:<source>."""
    src = NEG_SOURCES[split]
    blanks = []
    for f, y0, y1, x0, x1 in src['regions']:
        g = cv2.imread(str(ROOT / f), cv2.IMREAD_GRAYSCALE)
        if g is None:                                     # never fall back silently to another kind
            raise SystemExit(f'negatives: missing region photo {f}')
        blanks.append((Path(f).stem, g[y0:y1, x0:x1]))
    latin = [(Path(f).stem, render._family(f)) for f in src['latin']]
    deva = render._family('C:/Windows/Fonts/Nirmala.ttc')
    out = []
    for k in range(n):
        kind = k % 4
        if kind == 0:                                     # blank paper photo
            g = np.full((int(rng.integers(200, 500)), int(rng.integers(300, 800))), 255, np.uint8)
            img, _ = render.photo_like(g, rng, strength=1.0); label = 'paper'
        elif kind == 1:                                   # letter-free rock / iron surface
            name, b = blanks[k // 4 % len(blanks)]; H, W = b.shape
            hh, ww = min(H, int(rng.integers(200, 500))), min(W, int(rng.integers(400, 900)))
            y = int(rng.integers(0, H - hh + 1)); x = int(rng.integers(0, W - ww + 1))
            img = b[y:y + hh, x:x + ww].copy(); label = f'surface:{name}'
        elif kind == 2:                                   # Latin text (not Dhamma Lipi)
            fname, fam = latin[int(rng.integers(0, len(latin)))]
            t = src['latin_words'][int(rng.integers(0, len(src['latin_words'])))]
            img, _ = render.photo_like(_text_image(t, fam, int(rng.integers(*src['px'])), False), rng, strength=0.5)
            label = f'latin:{fname}'
        else:                                             # Devanagari text
            t = src['deva_words'][int(rng.integers(0, len(src['deva_words'])))]
            img, _ = render.photo_like(_text_image(t, deva, int(rng.integers(*src['px'])), src['deva_bold']), rng, strength=0.5)
            label = 'devanagari:nirmala' + ('-bold' if src['deva_bold'] else '')
        out.append((img, dict(expect='no_word', entry_id='', text='', font=f'negative-{kind}:{label}')))
    return out


if __name__ == '__main__':
    main()
