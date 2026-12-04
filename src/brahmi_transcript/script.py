"""Unicode Brahmi <-> IAST <-> Devanagari script conversion, akshara (syllable) segmentation and tolerant keys.

This module is pure script conversion: it never consults the lexicon or the translator, so a reading in Roman (IAST)
and Devanagari is always available for any valid Brahmi input, from one akshara to a long passage, and for OCR output.

Text mode and Image mode both produce a list of tokens:
    {'kind': 'aks', 'alts': [(iast, prob), ...], 'flags': set(), 'brahmi': str}   one akshara (OCR: top-k alternatives)
    {'kind': 'space', 'punct': None|'।'|'॥'|..., 'line_break': bool}             word space / punctuation / line end
    {'kind': 'gap', 'reason': str, 'brahmi': str}                                  unreadable or unsupported sign
Flags: 'numeral' (alts hold the numeric value), 'uncertain' (OCR or malformed input), 'orphan_sign' (a vowel sign,
anusvara or visarga with no letter to attach to), 'dead' (consonant with virama and no following letter).

Coverage of the Unicode Brahmi block (U+11000-1107F, Unicode 15.1): all assigned letters, vowel signs (incl. Bhattiprolu
AA and Old Tamil short e/o), candrabindu, anusvara, visarga, jihvamuliya, upadhmaniya, virama and Old Tamil virama,
the seven punctuation marks, numbers 1-1000 with the number joiner (additive, x100/x1000 multipliers), and digits 0-9.
Unassigned code points become 'gap' tokens with the code point in the reason, never silently dropped.
"""
import re
import unicodedata

# ---- inventory (IAST) ----
CONS = ['k', 'kh', 'g', 'gh', 'ṅ', 'c', 'ch', 'j', 'jh', 'ñ', 'ṭ', 'ṭh', 'ḍ', 'ḍh', 'ṇ', 't', 'th', 'd', 'dh', 'n',
        'p', 'ph', 'b', 'bh', 'm', 'y', 'r', 'l', 'v', 'ś', 'ṣ', 's', 'h', 'ḷ']          # order = U+11013..U+11034
EXTRA_CONS = {0x11035: 'ḻ', 0x11036: 'ṟ', 0x11037: 'ṉ', 0x11075: 'ḷ'}                # Old Tamil letters
B_CONS = {0x11013 + i: c for i, c in enumerate(CONS)}
B_CONS.update(EXTRA_CONS)
B_INDEP = {0x11005: 'a', 0x11006: 'ā', 0x11007: 'i', 0x11008: 'ī', 0x11009: 'u', 0x1100A: 'ū', 0x1100B: 'ṛ',
           0x1100C: 'ṝ', 0x1100D: 'ḷ̥', 0x1100E: 'ḹ', 0x1100F: 'e', 0x11010: 'ai', 0x11011: 'o', 0x11012: 'au',
           0x11071: 'ĕ', 0x11072: 'ŏ'}
B_SIGN = {0x11038: 'ā', 0x11039: 'ā', 0x1103A: 'i', 0x1103B: 'ī', 0x1103C: 'u', 0x1103D: 'ū', 0x1103E: 'ṛ', 0x1103F: 'ṝ',
          0x11040: 'ḷ̥', 0x11041: 'ḹ', 0x11042: 'e', 0x11043: 'ai', 0x11044: 'o', 0x11045: 'au', 0x11073: 'ĕ', 0x11074: 'ŏ'}
B_MOD = {0x11000: 'm̐', 0x11001: 'ṃ', 0x11002: 'ḥ', 0x11003: 'ẖ', 0x11004: 'ḫ'}
VIRAMAS = {0x11046, 0x11070}
VIRAMA = 0x11046
B_PUNCT = {0x11047: '।', 0x11048: '॥', 0x11049: '·', 0x1104A: ':', 0x1104B: '–', 0x1104C: '◡', 0x1104D: '❀'}
NUM_JOINER = 0x1107F
B_DIGIT = {0x11066 + i: i for i in range(10)}
B_NUM = {0x11052 + i: v for i, v in enumerate([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100, 1000])}
JOINERS = {0x200C, 0x200D}                     # ZWNJ / ZWJ: rendering hints, no reading of their own
INV_CONS = {c: cp for cp, c in B_CONS.items() if cp < 0x11035}
INV_CONS.update({'ḻ': 0x11035, 'ṟ': 0x11036, 'ṉ': 0x11037})
INV_INDEP = {v: cp for cp, v in B_INDEP.items()}
INV_SIGN = {v: cp for cp, v in B_SIGN.items() if cp != 0x11039}
INV_MOD = {v: cp for cp, v in B_MOD.items()}

VOWELS = ['ai', 'au', 'ḷ̥', 'ā', 'ī', 'ū', 'ṛ', 'ṝ', 'ḹ', 'ĕ', 'ŏ', 'a', 'i', 'u', 'e', 'o']
MODS = ['m̐', 'ṃ', 'ḥ', 'ẖ', 'ḫ']
CONS_BY_LEN = sorted(CONS + ['ḻ', 'ṟ', 'ṉ'], key=len, reverse=True)

# ---- Devanagari (Marathi conventions: ळ for ḷ, Devanagari digits) ----
DEV_CONS = dict(zip(CONS, 'क ख ग घ ङ च छ ज झ ञ ट ठ ड ढ ण त थ द ध न प फ ब भ म य र ल व श ष स ह ळ'.split()))
DEV_CONS.update({'ḻ': 'ऴ', 'ṟ': 'ऱ', 'ṉ': 'ऩ'})
DEV_INDEP = {'a': 'अ', 'ā': 'आ', 'i': 'इ', 'ī': 'ई', 'u': 'उ', 'ū': 'ऊ', 'ṛ': 'ऋ', 'ṝ': 'ॠ', 'ḷ̥': 'ऌ', 'ḹ': 'ॡ',
             'e': 'ए', 'ai': 'ऐ', 'o': 'ओ', 'au': 'औ', 'ĕ': 'ऎ', 'ŏ': 'ऒ'}
DEV_SIGN = {'a': '', 'ā': 'ा', 'i': 'ि', 'ī': 'ी', 'u': 'ु', 'ū': 'ू', 'ṛ': 'ृ', 'ṝ': 'ॄ', 'ḷ̥': 'ॢ', 'ḹ': 'ॣ',
            'e': 'े', 'ai': 'ै', 'o': 'ो', 'au': 'ौ', 'ĕ': 'ॆ', 'ŏ': 'ॊ'}
DEV_MOD = {'m̐': 'ँ', 'ṃ': 'ं', 'ḥ': 'ः', 'ẖ': 'ᳵ', 'ḫ': 'ᳶ'}
DEV_VIRAMA = '्'
DEV_DIGITS = '०१२३४५६७८९'
DEV_PUNCT = {'।': '।', '॥': '॥', '·': '॰', ':': ':', '–': '–', '◡': '◡', '❀': '❀'}
ROMAN_PUNCT = {'।': '|', '॥': '||', '·': '·', ':': ':', '–': '–', '◡': '◡', '❀': '❀'}


def is_brahmi(ch):
    return 0x11000 <= ord(ch) <= 0x1107F


def is_devanagari(ch):
    return 0x0900 <= ord(ch) <= 0x097F


def _letters(text):
    return [c for c in text if not c.isspace() and unicodedata.category(c)[0] in 'LMN']


def brahmi_share(text):
    L = _letters(text)
    return sum(is_brahmi(c) for c in L) / max(1, len(L))


def devanagari_share(text):
    L = _letters(text)
    return sum(is_devanagari(c) for c in L) / max(1, len(L))


def _space(toks, punct=None, line_break=False):
    """Add or merge a separator. 'nl_only' is True while the separator is nothing but a line end: inscription lines
    often break inside a word, so the translator does not treat such a separator as a word boundary."""
    if toks and toks[-1]['kind'] == 'space':
        if punct:
            toks[-1]['punct'] = (toks[-1].get('punct') or '') + punct
        if not line_break or punct:
            toks[-1]['nl_only'] = False
        toks[-1]['line_break'] = toks[-1].get('line_break', False) or line_break
    elif toks or punct:
        toks.append({'kind': 'space', 'punct': punct, 'line_break': line_break, 'nl_only': bool(line_break and not punct)})


def _numeral(cps):
    """Brahmi numerals: digits (positional) or numbers (additive; 100/1000 + joiner + unit = multiple)."""
    if all(c in B_DIGIT for c in cps):
        return int(''.join(str(B_DIGIT[c]) for c in cps))
    total, i = 0, 0
    while i < len(cps):
        c = cps[i]
        if c in B_DIGIT:                          # stray digit inside a number sequence: append positionally
            total = total * 10 + B_DIGIT[c]; i += 1; continue
        v = B_NUM.get(c, 0)
        if i + 2 < len(cps) and cps[i + 1] == NUM_JOINER and v in (100, 1000):
            m = B_NUM.get(cps[i + 2], B_DIGIT.get(cps[i + 2], 1))
            total += v * m; i += 3; continue
        total += v; i += 1
    return total


def brahmi_to_tokens(text, strip=True):
    """Unicode Brahmi -> tokens. One state machine for every input length (one akshara to a full passage)."""
    toks = []
    cur = None            # dict(cons=[...], vowel=str|None, mods=str, brahmi=str, flags=set())
    cluster = None        # consonants waiting after a virama: dict(cons=[...], brahmi=str)
    numbuf = []

    def flush_aks():
        nonlocal cur
        if cur is not None:
            v = cur['vowel'] if cur['vowel'] is not None else ('a' if cur['cons'] else '')
            iast = ''.join(cur['cons']) + v + cur['mods']
            toks.append({'kind': 'aks', 'alts': [(iast, 1.0)], 'flags': set(cur['flags']), 'brahmi': cur['brahmi']})
        cur = None

    def flush_cluster():
        nonlocal cluster
        if cluster is not None:                     # consonant(s) + virama with nothing after: dead consonant
            toks.append({'kind': 'aks', 'alts': [(''.join(cluster['cons']), 1.0)], 'flags': {'dead'}, 'brahmi': cluster['brahmi']})
        cluster = None

    def flush_num():
        nonlocal numbuf
        if numbuf:
            cps = [c for c, _ in numbuf]
            toks.append({'kind': 'aks', 'alts': [(str(_numeral(cps)), 1.0)], 'flags': {'numeral'},
                         'brahmi': ''.join(ch for _, ch in numbuf)})
        numbuf = []

    def flush_all():
        flush_aks(); flush_cluster(); flush_num()

    for ch in unicodedata.normalize('NFC', text):
        cp = ord(ch)
        if cp in JOINERS:
            if cur is not None:
                cur['brahmi'] += ch
            elif cluster is not None:
                cluster['brahmi'] += ch
            continue
        if cp in B_DIGIT or cp in B_NUM or (cp == NUM_JOINER and numbuf) or ('0' <= ch <= '9'):
            flush_aks(); flush_cluster()
            if '0' <= ch <= '9':
                cp = 0x11066 + int(ch)
            numbuf.append((cp, ch)); continue
        if numbuf:
            flush_num()
        if cp in B_CONS:
            if cluster is not None:
                cur = dict(cons=cluster['cons'] + [B_CONS[cp]], vowel=None, mods='', brahmi=cluster['brahmi'] + ch, flags=set())
                cluster = None
            else:
                flush_aks(); cur = dict(cons=[B_CONS[cp]], vowel=None, mods='', brahmi=ch, flags=set())
        elif cp in B_INDEP:
            flush_aks(); flush_cluster()
            cur = dict(cons=[], vowel=B_INDEP[cp], mods='', brahmi=ch, flags=set())
        elif cp in B_SIGN:
            if cur is not None and cur['cons'] and cur['vowel'] is None and not cur['mods']:
                cur['vowel'] = B_SIGN[cp]; cur['brahmi'] += ch
            else:                                  # vowel sign with no consonant to carry it
                flush_aks(); flush_cluster()
                cur = dict(cons=[], vowel=B_SIGN[cp], mods='', brahmi=ch, flags={'orphan_sign', 'uncertain'})
        elif cp in B_MOD:
            if cur is not None:
                cur['mods'] += B_MOD[cp]; cur['brahmi'] += ch
            else:
                flush_cluster()
                cur = dict(cons=[], vowel='', mods=B_MOD[cp], brahmi=ch, flags={'orphan_sign', 'uncertain'})
        elif cp in VIRAMAS:
            if cur is not None and cur['cons'] and cur['vowel'] is None and not cur['mods']:
                cluster = dict(cons=cur['cons'], brahmi=cur['brahmi'] + ch); cur = None
            else:
                flush_all()
                toks.append({'kind': 'gap', 'reason': 'virama with no consonant before it', 'brahmi': ch, 'flags': {'unsupported'}})
        elif cp in B_PUNCT:
            flush_all(); _space(toks, punct=B_PUNCT[cp])
        elif ch in '\r\n':
            flush_all(); _space(toks, line_break=True)
        elif ch.isspace() or ch in '-–—_':
            flush_all(); _space(toks)
        elif ch in '.,;:!?|/()[]{}"\'':
            flush_all(); _space(toks, punct={'|': '।', '.': '।'}.get(ch, ch) if ch not in '()[]{}"\'' else None)
        elif is_brahmi(ch):
            flush_all()
            toks.append({'kind': 'gap', 'reason': f'unassigned Brahmi code point U+{cp:05X}', 'brahmi': ch, 'flags': {'unsupported'}})
        else:
            flush_all()
            try:
                nm = unicodedata.name(ch)
            except ValueError:
                nm = 'unnamed'
            toks.append({'kind': 'gap', 'reason': f'not a Brahmi character: {ch!r} (U+{cp:04X} {nm})', 'brahmi': ch,
                         'flags': {'unsupported'}})
    flush_all()
    while strip and toks and toks[-1]['kind'] == 'space' and not toks[-1].get('punct'):
        toks.pop()
    return toks


def split_iast(word, skipped=None):
    """IAST word -> list of aksharas (consonant cluster + vowel [+ṃ/ḥ]); stray final consonants attach to the last one.
    Characters that are not IAST letters are skipped; pass a list as `skipped` to collect them."""
    w = unicodedata.normalize('NFC', word.lower()).replace('ṁ', 'ṃ').replace('ṃ̐', 'm̐')
    out, i, cluster = [], 0, ''
    while i < len(w):
        m = None if w.startswith('ḷ̥', i) else next((c for c in CONS_BY_LEN if w.startswith(c, i)), None)
        if m:
            cluster += m; i += len(m); continue
        v = next((x for x in VOWELS if w.startswith(x, i)), None)
        if v:
            i += len(v); a = cluster + v; cluster = ''
            while True:
                md = next((x for x in MODS if w.startswith(x, i)), None)
                if not md:
                    break
                a += md; i += len(md)
            out.append(a); continue
        md = next((x for x in MODS if w.startswith(x, i)), None)
        if md and out and not cluster:
            out[-1] += md; i += len(md); continue
        if skipped is not None and w[i] not in "'’`":
            skipped.append(w[i])
        i += 1                                     # ignore anything else (apostrophes etc.)
    if cluster:                                    # word-final consonant(s): a dead consonant (virama) of its own
        out.append(cluster)
    return out


def iast_to_tokens(text, strip=True):
    toks = []
    for part in re.split(r'(\d+|[\s\-–—,.;:|/()\[\]{}"!?]+)', unicodedata.normalize('NFC', text)):
        if not part:
            continue
        if part.isdigit():
            toks.append({'kind': 'aks', 'alts': [(str(int(part)), 1.0)], 'flags': {'numeral'}, 'brahmi': iast_to_brahmi(str(int(part)))}); continue
        if re.fullmatch(r'[\s\-–—,.;:|/()\[\]{}"!?]+', part):
            p = '॥' if '||' in part else ('।' if ('|' in part or '.' in part) else (''.join(c for c in part if c in ',;:!?') or None))
            _space(toks, punct=p, line_break='\n' in part)
            continue
        for sub in re.split(r"([^a-zāīūṛṝḹĕŏṃṁḥẖḫṅñṭḍṇśṣḷḻṟṉ̀-ͯ'’`]+)", unicodedata.normalize('NFC', part.lower())):
            if not sub:
                continue
            bad = []
            aks = split_iast(sub, bad)
            if bad or not aks:                     # letters that are not IAST (x, q, f, w, z ...): kept as unsupported
                toks.append({'kind': 'gap', 'reason': f'not a Brahmi letter or IAST transliteration: {sub!r}',
                             'brahmi': sub, 'flags': {'unsupported'}}); continue
            for a in aks:
                toks.append({'kind': 'aks', 'alts': [(a, 1.0)], 'flags': set(), 'brahmi': iast_to_brahmi(a)})
    while strip and toks and toks[-1]['kind'] == 'space' and not toks[-1].get('punct'):
        toks.pop()
    return toks


# Devanagari input is converted letter by letter to Brahmi and read by the same state machine.
_DEV2B = {}
for _c, _d in DEV_CONS.items():
    _DEV2B[_d] = chr(INV_CONS[_c])
for _v, _d in DEV_INDEP.items():
    _DEV2B[_d] = chr(INV_INDEP[_v])
for _v, _d in DEV_SIGN.items():
    if _d:
        _DEV2B[_d] = chr(INV_SIGN[_v])
for _m, _d in DEV_MOD.items():
    _DEV2B[_d] = chr(INV_MOD[_m])
_DEV2B[DEV_VIRAMA] = chr(VIRAMA)
_DEV2B['।'] = chr(0x11047); _DEV2B['॥'] = chr(0x11048)
for _i, _d in enumerate(DEV_DIGITS):
    _DEV2B[_d] = chr(0x11066 + _i)


def devanagari_to_brahmi(text):
    t = unicodedata.normalize('NFD', text)
    t = t.replace('़', '')                    # nukta: no Brahmi equivalent; base letter kept
    return ''.join(_DEV2B.get(c, c) for c in unicodedata.normalize('NFC', t))


def detect_script(text):
    if brahmi_share(text) >= 0.5:
        return 'brahmi'
    if devanagari_share(text) >= 0.5:
        return 'devanagari'
    return 'iast'


def _run_script(ch):
    if is_brahmi(ch):
        return 'brahmi'
    if is_devanagari(ch):
        return 'devanagari'
    if ch.isspace() or ch.isdigit() or ch in '-–—_,.;:!?|/()[]{}"\'' or unicodedata.category(ch).startswith('P'):
        return 'neutral'
    nfd = unicodedata.normalize('NFD', ch)
    if 'a' <= nfd[0].lower() <= 'z' or unicodedata.category(ch) == 'Mn':
        return 'latin'
    return 'other'


def text_to_tokens(text):
    """Text mode entry point, one path for every length: the text is cut into script runs (Unicode Brahmi,
    Devanagari, IAST/Latin); each run is read by the matching converter and the tokens are concatenated.
    Characters of any other script become 'gap' tokens marked unsupported (shown as [?]), never dropped."""
    text = unicodedata.normalize('NFC', text or '')
    runs, cur, cur_s = [], '', None
    for ch in text:
        sc = _run_script(ch)
        if sc == 'neutral' and cur_s is not None:
            sc = cur_s if not ch.isdigit() or cur_s != 'latin' else cur_s
        if sc == 'neutral':
            sc = 'latin'
        if cur_s is not None and sc != cur_s:
            runs.append((cur_s, cur)); cur = ''
        cur_s = sc; cur += ch
    if cur:
        runs.append((cur_s, cur))
    toks = []
    for sc, chunk in runs:
        if sc == 'brahmi':
            part = brahmi_to_tokens(chunk, strip=False)
        elif sc == 'devanagari':
            part = brahmi_to_tokens(devanagari_to_brahmi(chunk), strip=False)
        elif sc == 'latin':
            part = iast_to_tokens(chunk, strip=False)
        else:
            part = []
            for ch in chunk:
                try:
                    nm = unicodedata.name(ch)
                except ValueError:
                    nm = 'unnamed'
                part.append({'kind': 'gap', 'reason': f'not a Brahmi character: {ch!r} (U+{ord(ch):04X} {nm})',
                             'brahmi': ch, 'flags': {'unsupported'}})
        for t in part:
            if t['kind'] == 'space':
                _space(toks, punct=t.get('punct'), line_break=t.get('line_break', False))
            else:
                toks.append(t)
    while toks and toks[-1]['kind'] == 'space' and not toks[-1].get('punct'):
        toks.pop()
    while toks and toks[0]['kind'] == 'space' and not toks[0].get('punct'):
        toks.pop(0)
    return toks


def parse_aks(aks):
    """IAST akshara -> (consonants, vowel, modifiers). vowel '' for a dead consonant."""
    i, cons = 0, []
    while i < len(aks):
        m = None if aks.startswith('ḷ̥', i) else next((c for c in CONS_BY_LEN if aks.startswith(c, i)), None)
        if not m:
            break
        cons.append(m); i += len(m)
    rest = aks[i:]
    mods = ''
    while True:
        md = next((x for x in MODS if rest.endswith(x)), None)
        if not md or len(rest) == len(md) and not cons:
            if md and not cons and rest == md:
                mods = md + mods; rest = ''
            break
        mods = md + mods; rest = rest[:-len(md)]
    return cons, rest, mods


def iast_to_brahmi(aks):
    """One IAST akshara -> Unicode Brahmi (virama for clusters and dead consonants)."""
    if aks.isdigit():
        return ''.join(chr(0x11066 + int(d)) for d in aks)
    cons, v, mods = parse_aks(aks)
    s = ''
    if not cons:
        s = chr(INV_INDEP[v]) if v in INV_INDEP else v
    else:
        for k, c in enumerate(cons):
            s += chr(INV_CONS[c]) if c in INV_CONS else c
            if k < len(cons) - 1:
                s += chr(VIRAMA)
        if v == '':
            s += chr(VIRAMA)
        elif v != 'a':
            s += chr(INV_SIGN[v]) if v in INV_SIGN else v
    return s + ''.join(chr(INV_MOD[m]) if m in INV_MOD else m for m in re.findall('|'.join(map(re.escape, MODS)), mods))


def iast_to_devanagari(aks):
    """One IAST akshara (or a numeral) -> Devanagari."""
    if aks.isdigit():
        return ''.join(DEV_DIGITS[int(d)] for d in aks)
    cons, v, mods = parse_aks(aks)
    if not cons:
        s = DEV_INDEP.get(v, v)
    else:
        s = DEV_VIRAMA.join(DEV_CONS.get(c, c) for c in cons)
        s += DEV_VIRAMA if v == '' else DEV_SIGN.get(v, v)
    return s + ''.join(DEV_MOD.get(m, m) for m in re.findall('|'.join(map(re.escape, MODS)), mods))


# ---- tolerant matching key (Ashokan spelling is not standardised; OCR confuses vowel length) ----
_KEY_SUBS = [('ḷ̥', 'li'), ('ā', 'a'), ('ī', 'i'), ('ū', 'u'), ('ĕ', 'e'), ('ŏ', 'o'), ('ṅ', 'n'), ('ñ', 'n'),
             ('ṇ', 'n'), ('ṉ', 'n'), ('ṭ', 't'), ('ḍ', 'd'), ('ś', 's'), ('ṣ', 's'), ('ḷ', 'l'), ('ḻ', 'l'), ('ṟ', 'l'),
             ('r', 'l'), ('ṛ', 'li'), ('m̐', ''), ('ṃ', ''), ('ḥ', ''), ('ẖ', ''), ('ḫ', '')]


def aks_key(a):
    k = a
    for x, y in _KEY_SUBS:
        k = k.replace(x, y)
    # cluster simplification: geminates and Sanskritic clusters (pr -> p, ty -> t, sv -> s)
    m = re.match(r'^([^aeiou]*)([aeiou].*)?$', k)
    cl, v = (m.group(1) or ''), (m.group(2) or '')
    letters = re.findall(r'[kgcjtdpb]h|[a-z]', cl)
    simp = []
    for L in letters:
        if simp and (L == simp[-1] or L in ('l', 'y', 'v') and len(simp) >= 1):
            continue
        simp.append(L)
    if len(simp) >= 2 and simp[0] + 'h' == simp[1]:          # 'tth' -> 'th'
        simp = simp[1:]
    return ''.join(simp) + v


# ---- display ----
def _render(tokens, aks_fn, punct_map, gap_unread='[…]', gap_unsupported='[?]'):
    out = []
    for t in tokens:
        if t['kind'] == 'space':
            p = t.get('punct')
            s = ''
            if p:
                q = ''.join(punct_map.get(c, c) for c in p)
                s = (' ' + q) if q.startswith('|') else q
            s += '\n' if t.get('line_break') else ' '
            out.append(s)
        elif t['kind'] == 'gap':
            out.append(gap_unsupported if 'unsupported' in t.get('flags', ()) else gap_unread)
        else:
            a = t['alts'][0][0]
            out.append(aks_fn(a, t) + ('?' if 'uncertain' in t.get('flags', ()) else ''))
    s = ''.join(out)
    s = re.sub(r'[ \t]+', ' ', s)
    s = re.sub(r' *\n *', '\n', s)
    return s.strip()


def iast_display(tokens):
    """Tokens -> IAST reading. '[…]' marks an unreadable sign, '[?]' an unsupported character, '?' an uncertain akshara."""
    return _render(tokens, lambda a, t: a, ROMAN_PUNCT)


def devanagari_display(tokens):
    """Tokens -> Devanagari (Marathi) reading of the same signs (script conversion, not translation)."""
    return _render(tokens, lambda a, t: iast_to_devanagari(a), DEV_PUNCT)


def brahmi_display(tokens):
    return _render(tokens, lambda a, t: t.get('brahmi') or iast_to_brahmi(a), {v: chr(k) for k, v in B_PUNCT.items()})


def reading(tokens):
    """Script conversion of a token list: dict(roman, devanagari, brahmi, n_aksharas, unsupported=[...], uncertain=int)."""
    return dict(roman=iast_display(tokens), devanagari=devanagari_display(tokens), brahmi=brahmi_display(tokens),
                n_aksharas=sum(t['kind'] == 'aks' for t in tokens),
                unsupported=[t['reason'] for t in tokens if t['kind'] == 'gap' and 'unsupported' in t.get('flags', ())],
                unreadable=sum(t['kind'] == 'gap' and 'unsupported' not in t.get('flags', ()) for t in tokens),
                uncertain=sum(t['kind'] == 'aks' and 'uncertain' in t.get('flags', ()) for t in tokens))
