"""Phase 5 translation backend, shared by Text mode and Image mode.

    translate_tokens(tokens, mode='text'|'image') -> dict

Every result carries a READING (script conversion: Roman/IAST and Devanagari) that is produced independently of the
lexicon (script.reading), so names, fragments and unknown words are never blanked out. A TRANSLATION (English and
Marathi) is added when at least one word with a meaning is recognised; unrecognised words stay visible in the
translation as their reading (‹…›), unreadable signs as […]. There is no coverage gate: coverage is reported only in
the diagnostics.

Translation is source-language aware (brahmi_transcript/prakrit.py): words are analysed as Ashokan Prakrit
(stem + case/verb ending, compounds, enclitics) and glossed from the stem lexicon; the result is a literal,
word-order-preserving gloss with light English reordering (genitives, 'ca', quotation marker).

Image mode uses the same path with two guards against invented meaning from OCR noise: a word is only accepted when
every akshara in it is read with enough confidence (top-1, or a top-3 alternative with a penalty) and short words
need higher confidence; one-akshara particles are only used next to an accepted word.
"""
import math, re

from .script import reading as script_reading, iast_display, brahmi_display, iast_to_devanagari
from . import prakrit

ENGINE = 'Phase 5 Prakrit-aware gloss engine (stem lexicon + inflection analysis), offline'
MAX_WORD = 10
UNKNOWN_COST = {'text': 1.5, 'image': 1.2}
GAP_COST = 0.3
WORD_COST = 0.45
PARTICLES = {'ca', 'pi', 'va', 'eva', 'hi', 'ti', 'iti', 'no', 'na', 'mā', 'kho', 'me', 'cu', 'tu'}
# image-mode acceptance (chosen on development photos: Lumbini, Nigali Sagar, Sarnath, Barabar)
IMG_MIN_P_TOP1 = 0.50         # every akshara of an accepted word: top-1 calibrated probability at least this ...
IMG_CLEAN_P = 0.9          # Phase 8: a bare stem of 3+ signs is accepted when every sign is read at least this surely
IMG_MIN_P_ALT = 0.35          # ... or one lower-ranked alternative with at least this probability (penalised)
IMG_SUB_MIN_LEN = 5           # ... and only in words of at least this many signs
IMG_WHOLE_WORD_MAX = 8        # a visually separated word of up to this many signs is translated only if fully analysed
                              # (a name such as yasodhalā must not become 'Glory ‹dhalā›')
IMG_ALT_PENALTY = 0.6
IMG_MIN_LEN = 3               # shorter words need IMG_SHORT_P on every akshara
IMG_SHORT_P = 0.85
IMG_MAX_SUBS_FRAC = 1 / 3


class TranslationError(Exception):
    """User-facing failure (nothing readable at all)."""


class UnsupportedSource(TranslationError):
    pass


def _chunks(tokens, mode):
    """Cut the token stream at punctuation (text) or OCR line ends (image). Inside a chunk every unit records the
    boundary typed before it: 'space', 'nl' (bare line end: inscription lines often break inside a word) or None.
    Word spans may cross a boundary at a cost, so a word split by an editor's spacing or a line end is still found."""
    chunks, cur, bnd, line = [], [], None, 0
    for t in tokens:
        if t['kind'] == 'space':
            hard = bool(t.get('punct')) if mode == 'text' else bool(t.get('line_break'))
            if hard:
                if cur:
                    chunks.append(cur); cur = []
                chunks.append(dict(t, line=line)); bnd = None
            else:
                bnd = 'nl' if t.get('nl_only') else 'space'     # image: a visible gap between glyphs
            if t.get('line_break'):
                line += 1
                if bnd == 'space' and mode == 'text':
                    bnd = 'nl_space'                              # space/line end with a space: a word boundary
            continue
        cur.append(dict(t, bnd=bnd if cur else 'space', line=line)); bnd = None
    if cur:
        chunks.append(cur)
    return chunks


def _candidates(units, mode):
    """Strings for a span: text -> the reading; image -> beam over top-3 alternatives with confidence bookkeeping."""
    if mode == 'text':
        return [(''.join(u['alts'][0][0] for u in units), 0.0, 0, [u['alts'][0][1] for u in units])]
    beams = [('', 0.0, 0, [])]
    for u in units:
        nb = []
        for s, pen, subs, ps in beams:
            for r, (a, p) in enumerate(u['alts'][:3]):
                if r == 0:
                    if p < IMG_MIN_P_TOP1 and not any(q >= IMG_MIN_P_ALT for _, q in u['alts'][1:3]):
                        nb.append((s + a, pen + 0.0, subs, ps + [p]))   # still allowed; filtered by the length rule
                    else:
                        nb.append((s + a, pen, subs, ps + [p]))
                elif p >= IMG_MIN_P_ALT and len(units) >= IMG_SUB_MIN_LEN:
                    nb.append((s + a, pen + IMG_ALT_PENALTY - 0.2 * math.log(max(p, 1e-6)), subs + 1, ps + [p]))
        beams = sorted(nb, key=lambda b: b[1])[:8]
    return beams


def _accept_image(n, subs, ps, analysis):
    """OCR word acceptance. A dictionary match on uncertain signs is how Phase 4 invented 'relatives' at Sarnath, so
    an OCR word is used for meaning only when every sign in it is read with calibrated probability >= IMG_MIN_P_TOP1
    (one lower-ranked alternative is allowed only in words of IMG_SUB_MIN_LEN+ signs, with p >= IMG_MIN_P_ALT), and
    the word is a direct analysis (attested form, inflected stem, verb form, enclitic): compound and fused-word
    analyses multiply the chance matches in noisy OCR and are not used in Image mode."""
    clean_stem = (analysis['how'] == 'stem' and n >= 3 and subs == 0 and min(ps) >= IMG_CLEAN_P and analysis['cost'] <= 0.25
                  and analysis.get('pos') not in ('ind', 'form', 'v'))
    if clean_stem:
        return True                        # a clearly printed word (every sign read with p >= IMG_CLEAN_P): its stem counts
    if analysis['how'] in ('compound', 'fused') or (analysis['how'] == 'stem' and analysis.get('pos') != 'name'):
        return False                       # a bare stem is accepted only for a known name (asoka, piyadasi ...)
    # Phase 6.1: only spellings attested in the lexicon (optionally + enclitic). Derived verb / case forms matched
    # on OCR spans produced false meanings on development photos (Lumbini 'jatesa' -> "will cause to be born",
    # Sarnath 'pāthatepi' -> "from the path also"). Inflected forms of known names stay allowed.
    how = analysis['how']
    host = (analysis.get('parts') or [analysis])[0] if how == 'enclitic' else analysis
    if not (host['how'] == 'form' or (host['how'] in ('stem', 'inflection') and host.get('pos') == 'name')):
        return False
    if how == 'enclitic' and n - 1 < IMG_MIN_LEN and analysis.get('pos') in ('ind', 'form'):
        return False                       # short pronoun + enclitic (Nigali '...si-tena ca' -> "and by that")
    if subs > (1 if n >= IMG_SUB_MIN_LEN else 0):
        return False
    if n < IMG_MIN_LEN:
        return subs == 0 and min(ps) >= IMG_SHORT_P and analysis['pos'] not in ('ind', 'form') and analysis['cost'] <= 0.25   # 'form' = pronoun-like lexicon entries (tena, se)
    top_ok = [p >= IMG_MIN_P_TOP1 for p in ps]
    return sum(top_ok) >= n - subs


def _joins_lines(span, a):
    """Text mode: True when a fused / compound analysis would run words from two lines together. Blocked: a line
    end typed after a space, any compound across a line end, and a fused pair whose word boundary falls exactly on
    the line end (salpure|om, mahīyite|silathabe). Allowed: a line end inside one attested part, i.e. an
    inscription word broken across lines (Barabar duva|dasa-vasābhisitena = duvādasa + vasābhisitena)."""
    cuts = [k for k in range(1, len(span)) if span[k].get('bnd') in ('nl', 'nl_space')]
    if not cuts:
        return False
    if a['how'] != 'fused' or len(a.get('parts') or []) != 2 or any(span[k].get('bnd') == 'nl_space' for k in cuts):
        return True
    s = [u['alts'][0][0] for u in span]
    for k in cuts:
        left, right = prakrit.analyse(''.join(s[:k])), prakrit.analyse(''.join(s[k:]))
        if left and right and left[0]['lemma'] == a['parts'][0]['lemma'] and right[0]['lemma'] == a['parts'][1]['lemma']:
            return True
        if left and left[0]['how'] not in ('fused', 'compound') and left[0]['lemma'] == a['parts'][0]['lemma']:
            return True                 # the first word ends exactly at the line end
    return False


def _segment(units, mode):
    """DP over one chunk of aksharas/gaps. Returns pieces: ('word', i, j, analysis, string, uncertain) /
    ('unk', i) / ('gap', i)."""
    n = len(units)
    INF = float('inf')
    best = [INF] * (n + 1); back = [None] * (n + 1); best[0] = 0.0
    ucost = UNKNOWN_COST[mode]
    for i in range(n):
        if best[i] == INF:
            continue
        u = units[i]
        if u['kind'] == 'gap':
            if best[i] + GAP_COST < best[i + 1]:
                best[i + 1] = best[i] + GAP_COST; back[i + 1] = ('gap', i)
            continue
        if best[i] + ucost < best[i + 1]:
            best[i + 1] = best[i] + ucost; back[i + 1] = ('unk', i)
        for j in range(i + 1, min(n, i + MAX_WORD) + 1):
            if units[j - 1]['kind'] != 'aks' or 'numeral' in units[j - 1].get('flags', ()):
                break
            span = units[i:j]
            bpen = 0.0
            if mode == 'text':
                bpen += sum(0.6 if u2.get('bnd') in ('space', 'nl_space') else 0.25 if u2.get('bnd') == 'nl' else 0 for u2 in span[1:])
                starts = span[0].get('bnd') is not None
                ends = j == n or units[j].get('bnd') is not None
                bpen += (0 if starts else 0.3) + (0 if ends else 0.3)
                if any(u2.get('bnd') is not None for u2 in span[1:]) and not (starts and ends):
                    continue                    # a word crossing a typed boundary must join whole typed words
            for s, pen, subs, ps in _candidates(span, mode):
                an = prakrit.analyse(s)
                if mode == 'text' and an:       # no compound / sandhi pair across a line end: fall back to the next analysis
                    an = [x for x in an if not (x['how'] in ('fused', 'compound') and _joins_lines(span, x))]
                if not an:
                    continue
                a = an[0]
                L = j - i
                if L == 1:
                    lem = a['lemma']
                    is_part = lem in PARTICLES or a['entry'].get('pos') == 'ind'
                    if mode == 'text' and not (starts and ends) and not (is_part and i > 0):
                        continue
                    if mode == 'image' and not (is_part and i > 0 and back[i] and back[i][0] == 'word'):
                        continue
                if mode == 'image' and L > 1 and not _accept_image(L, subs, ps, a):
                    continue
                c = best[i] + WORD_COST + a['cost'] + pen + bpen
                if c < best[j]:
                    unc = subs > 0 or any('uncertain' in x.get('flags', ()) for x in span)
                    best[j] = c; back[j] = ('word', i, a, s, unc, an)
        # numerals are words of their own
        if u['kind'] == 'aks' and 'numeral' in u.get('flags', ()):
            if best[i] + 0.1 < best[i + 1]:
                best[i + 1] = best[i] + 0.1; back[i + 1] = ('num', i)
    pieces, j = [], n
    while j > 0:
        b = back[j]
        if b[0] == 'word':
            pieces.append(('word', b[1], j, b[2], b[3], b[4], b[5])); j = b[1]
        else:
            pieces.append((b[0], b[1])); j = b[1]
    pieces = list(reversed(pieces))
    if mode == 'text':
        pieces = _keep_unknown_words_whole(units, pieces)
    else:
        pieces = _keep_unknown_words_whole(units, pieces, max_span=IMG_WHOLE_WORD_MAX)
    return pieces


def _keep_unknown_words_whole(units, pieces, max_span=None):
    """Text mode: a typed word that cannot be analysed completely stays whole as its reading. Without this an unknown
    name was cut into dictionary fragments ('kuṇālasa' -> '‹ku› not ‹la› truth'). Words that span a typed boundary
    (an editor's space or a line end inside a word) are kept: they are a complete analysis of both pieces."""
    starts = [i for i, u in enumerate(units) if u.get('bnd') is not None] + [len(units)]
    spans = list(zip(starts, starts[1:]))
    def span_of(i):
        return next(k for k, (s0, s1) in enumerate(spans) if s0 <= i < s1)
    sset = set(starts)
    while True:
        bad = {span_of(p[1]) for p in pieces if p[0] == 'unk'}
        if max_span is not None:      # image mode: only short visual words (names, single words) are kept whole;
            bad = {k for k in bad if spans[k][1] - spans[k][0] <= max_span}   # unspaced inscription lines may be partial
        out, changed = [], False
        for p in pieces:
            if p[0] == 'word':
                k0, k1 = span_of(p[1]), span_of(p[2] - 1)
                whole = p[1] in sset and p[2] in sset             # covers complete typed words only
                if (k0 == k1 and k0 in bad) or (k0 != k1 and not whole and max_span is None):
                    out.extend(('unk', i) for i in range(p[1], p[2])); changed = True
                    continue
            out.append(p)
        pieces = out
        if not changed:
            break
    return out


def translate_tokens(tokens, mode='text', language='auto'):
    rd = script_reading(tokens)
    if rd['n_aksharas'] == 0:
        if rd['unsupported']:
            raise TranslationError('No Brahmi letters were found. Unsupported characters: ' + '; '.join(rd['unsupported'][:5]))
        raise TranslationError('There is no readable Brahmi text to translate.')
    from .languages import detect_language, old_tamil_translate, LANG_LABEL
    if language in (None, '', 'auto'):
        lang, why = detect_language(rd['roman'])
    else:
        lang, why = language, 'chosen by the user'
    if lang in ('old_tamil', 'sanskrit'):
        return _other_language(lang, why, rd, tokens, mode)
    items = []                     # rendered pieces in order
    for ch in _chunks(tokens, mode):
        if isinstance(ch, dict):
            items.append(dict(type='sep', punct=ch.get('punct'), line_break=ch.get('line_break'), line=ch.get('line', 0)))
            continue
        for p in _segment(ch, mode):
            if p[0] == 'gap':
                g = ch[p[1]]
                items.append(dict(type='gap', unsupported='unsupported' in g.get('flags', ()), reason=g.get('reason', ''), line=g.get('line', 0)))
            elif p[0] == 'num':
                u = ch[p[1]]
                v = u['alts'][0][0]
                items.append(dict(type='word', iast=v, dev=iast_to_devanagari(v), en=v, mr=iast_to_devanagari(v), pos='num',
                                  lemma=v, morph='numeral', how='numeral', uncertain=False, n=1, line=u.get('line', 0)))
            elif p[0] == 'unk':
                u = ch[p[1]]
                a = u['alts'][0][0]; unc = 'uncertain' in u.get('flags', ())
                if items and items[-1]['type'] == 'unk' and u.get('bnd') is None:       # same typed word only
                    items[-1]['iast'] += a + ('?' if unc else ''); items[-1]['dev'] += iast_to_devanagari(a) + ('?' if unc else '')
                    items[-1]['n'] += 1
                else:
                    items.append(dict(type='unk', iast=a + ('?' if unc else ''), dev=iast_to_devanagari(a) + ('?' if unc else ''), n=1,
                                      line=u.get('line', 0)))
            else:
                _, i, j, a, s, unc, alts = p
                span = ch[i:j]
                if a.get('how') == 'fused' and a.get('parts'):
                    # two words fused by sandhi: keep them as two items so the composer sees both roles
                    for k_, part in enumerate(a['parts']):
                        pe, pm = prakrit.gloss(part)
                        items.append(dict(type='word', iast=(''.join(u['alts'][0][0] for u in span) if mode == 'text' else s) if k_ == 0 else '',
                                          dev='', en=pe, mr=pm, pos=part['entry'].get('pos'), lemma=part['lemma'], morph=part['morph'],
                                          how=part['how'], uncertain=unc, n=(j - i) if k_ == 0 else 0, analysis_cost=round(part['cost'], 3),
                                          source=part['entry'].get('source'), alternatives=[], line=span[0].get('line', 0),
                                          crosses_line=False, _a=part, _alts=list(prakrit.analyse(part['entry'].get('form') or part['lemma'])[1:4])))
                    continue
                en, mr = prakrit.gloss(a)
                items.append(dict(type='word', iast=''.join(u['alts'][0][0] for u in span) if mode == 'text' else s,
                                  dev=''.join(iast_to_devanagari(x) for x in _split(span, s, mode)),
                                  en=en, mr=mr, pos=a['entry'].get('pos'), lemma=a['lemma'], morph=a['morph'], how=a['how'],
                                  uncertain=unc, n=j - i, analysis_cost=round(a['cost'], 3),
                                  source=a['entry'].get('source'), alternatives=[(x['lemma'], x['morph']) for x in alts[1:3]],
                                  line=span[0].get('line', 0), crosses_line=any(u2.get('bnd') == 'nl' for u2 in span[1:]),
                                  _a=a, _alts=list(alts[1:4])))
    info = None if lang == 'prakrit' and language in (None, '', 'auto') else f'Language: {LANG_LABEL.get(lang, lang)} ({why}).'
    _fix_satta(items)
    _known_names(items, mode)
    return _assemble(items, rd, tokens, mode, info)


_ALL = ('save', 'sabba', 'sava')


def _fix_satta(items):
    """'satta' without the length mark (sabe satta sukhita hontu, typed without diacritics) is 'beings' when it stands
    next to 'all' or 'happy': the numeral 'seven' never does. The exact spelling sattā already resolves to 'beings'."""
    words = [k for k, x in enumerate(items) if x['type'] == 'word']
    for n_, k in enumerate(words):
        x = items[k]
        if x['lemma'] != 'sata' or not x['en'].startswith('seven'):
            continue
        near = [items[words[m]] for m in (n_ - 1, n_ + 1) if 0 <= m < len(words) and items[words[m]]['line'] == x['line']]
        if not any(y['lemma'] in _ALL or y['lemma'] == 'sukhita' for y in near):
            continue
        a = next((z for z in prakrit.analyse('sattā') if z['lemma'] == 'satta'), None)
        if a is None:
            continue
        en, mr = prakrit.gloss(a)
        x.update(en=en, mr=mr, pos=a['entry'].get('pos'), lemma=a['lemma'], morph=a['morph'], how='context (all/happy -> beings)',
                 analysis_cost=round(a['cost'], 3), alternatives=[('sata', 'seven')], _a=a, _alts=[])


def _known_names(items, mode):
    """Runs of unknown words that spell a name of the names list (data/dhamma_lipi_names.csv) become one name item
    with the list's spelling: English 'Sai Salpure', Marathi 'साई सालपुरे'. Typed text matches on the loose key (vowel
    length, conjunct form); a photo reading must match a listed spelling exactly, so an OCR guess never becomes a name."""
    try:
        from dhamma_lipi.vocab import default_vocabulary, split_words, loose_key, exact_key
        from dhamma_lipi.respond import plain_roman
        from .script import iast_to_brahmi, split_iast
    except Exception:  # noqa: BLE001 - the names list is optional for the Translate engine
        return
    v = default_vocabulary()
    if not v.name_forms:
        return
    exact, by_plain, joined = {}, {}, {}
    for n, words in v.name_forms:
        exact.setdefault(tuple(exact_key(w) for w in words), n)
        by_plain.setdefault(tuple(plain_roman(n['roman']).lower().split()), n)     # typed IAST: vowel length may differ
        joined.setdefault(loose_key(''.join(words)), n)                              # photo: the word space may be missed
    def _brahmi_of(x):
        return ''.join(iast_to_brahmi(a) for a in split_iast(x['iast'].replace('?', '')))

    def _joined_name(items, k, joined, mode):
        """Any run of words on one line whose letters, joined, spell a listed name (the segmenter may have cut a typed
        name into dictionary pieces: 𑀑𑀫 -> o + ma). The run must contain an unknown word or be the whole line."""
        line = items[k]['line']
        on_line = [x for x in items if x['line'] == line and x['type'] in ('word', 'unk')]
        best = None
        for j in range(k + 1, min(len(items), k + 8) + 1):
            run = items[k:j]
            if any(x['type'] not in ('word', 'unk') or x['line'] != line for x in run):
                break
            if mode == 'image' and any('?' in x['iast'] for x in run):
                break
            if not any(x['type'] == 'unk' for x in run) and len(run) != len(on_line):
                continue
            n = joined.get(loose_key(''.join(_brahmi_of(x) for x in run)))
            if n is not None:
                best = (len(run), n)
        return best

    def namelike(x):                               # an unknown word, or a lexicon word that is itself a name ('om')
        return x['type'] == 'unk' or (x['type'] == 'word' and (x.get('pos') in ('name', 'name_form') or x.get('lemma') in ('om',)))
    k = 0
    while k < len(items):
        if items[k]['type'] not in ('word', 'unk'):
            k += 1; continue
        j = k
        while j < len(items) and namelike(items[j]) and items[j]['line'] == items[k]['line'] and j - k < v.max_name_len:
            j += 1
        if j == k:
            j = k + 1
        run = items[k:j]
        hit = None
        for L in range(len(run), 0, -1):
            ws = []
            for x in run[:L]:
                b = ''.join(iast_to_brahmi(a) for a in split_iast(x['iast'].replace('?', '')))
                ws.append(b)
            if any('?' in x['iast'] for x in run[:L]) and mode == 'image':
                continue
            key = tuple(exact_key(w) for w in ws)
            n = exact.get(key)
            if n is None:
                n = joined.get(loose_key(''.join(ws)))
            if n is None and mode == 'text':
                r = v._name_at(ws)
                n = r[1] if r and r[0] == L else None
            if n is None and mode == 'text':
                n = by_plain.get(tuple(plain_roman(x['iast']).lower() for x in run[:L]))
            if n is not None:
                hit = (L, n); break
        if hit is None:
            hit = _joined_name(items, k, joined, mode)
        if hit is None:
            k += 1; continue
        L, n = hit
        run = items[k:k + L]
        if L == 1 and run[0]['type'] == 'word':
            k += 1; continue                       # a one-word lexicon name stays a lexicon word
        items[k] = dict(type='unk', line=run[0]['line'], iast=' '.join(x['iast'] for x in run[:L]),
                        dev=' '.join(x['dev'] for x in run[:L]), n=sum(x['n'] for x in run[:L]), known_name=n['name_id'],
                        name_en=plain_roman(n['roman']), name_roman=n['roman'], name_mr=n['devanagari'])
        del items[k + 1:k + L]
        k += 1


def _split(span, s, mode):
    if mode == 'text':
        return [u['alts'][0][0] for u in span]
    from .script import split_iast
    return split_iast(s) or [s]


def _is_name(w):
    return w['pos'] in ('name', 'name_form') or w['lemma'] in ('asoka', 'piyadasi', 'devānaṃpiya')


def _other_language(lang, why, rd, tokens, mode):
    """Old Tamil (experimental glossary) or Sanskrit (reading only)."""
    from .languages import old_tamil_translate, LANG_LABEL
    notes = [f'Language: {LANG_LABEL[lang]} ({why}).']
    english = marathi = None
    if lang == 'old_tamil':
        english, marathi, n = old_tamil_translate(rd['roman']); notes += n
    else:
        notes.append('Sanskrit is read (Roman and Devanagari) but not translated: no Sanskrit translation data is shipped.')
    kind = 'translation' if english else 'reading'
    return dict(engine=ENGINE, mode=mode, kind=kind, english=english, marathi=marathi, language=lang,
                reading=dict(roman=rd['roman'], devanagari=rd['devanagari'], brahmi=rd['brahmi']),
                reading_iast=rd['roman'], reading_devanagari=rd['devanagari'], raw_iast=rd['roman'], raw_brahmi=rd['brahmi'],
                words=[], unknown=[], names=[], segments=[], notes=notes, coverage=None, n_aksharas=rd['n_aksharas'], n_words=0,
                n_unknown_aksharas=0, warning=None, gloss_en=None, gloss_mr=None, line_spans=None,
                marathi_status='not available for this language')


def _assemble(items, rd, tokens, mode, language_info=None):
    words = [w for w in items if w['type'] == 'word']
    n_aks = rd['n_aksharas']
    covered = sum(w['n'] for w in words)
    meaningful = [w for w in words if w['lemma'] not in PARTICLES and w['pos'] not in ('ind',) and w['pos'] != 'num']
    names = [w for w in meaningful if _is_name(w)]
    has_known = any(x['type'] == 'unk' and x.get('known_name') for x in items)
    if not meaningful:
        kind = 'name' if has_known else 'reading'
    elif len(names) == len(meaningful) and len(meaningful) <= 2:
        kind = 'name'
    else:
        kind = 'translation'

    seq = [dict(x) for x in items]
    # 'va ... va' in a list means "or"
    wi = [k for k, x in enumerate(seq) if x['type'] == 'word']
    for n_, k in enumerate(wi):
        if seq[k]['lemma'] in ('va', 'vā'):
            near = [m for m in wi[max(0, n_ - 3):n_ + 4] if m != k and seq[m]['lemma'] in ('va', 'vā')]
            if near or seq[k]['lemma'] == 'vā':
                seq[k].update(en='or', mr='किंवा', lemma='vā')
    # number + "consecrated {n} years"
    k = 0
    while k < len(seq) - 1:
        a, b = seq[k], seq[k + 1]
        if a['type'] == 'word' and a['pos'] == 'num' and b['type'] == 'word' and '{n}' in b['en']:
            seq[k:k + 2] = [dict(b, en=b['en'].replace('{n}', a['en']), mr=b['mr'].replace('{n}', a['mr']), n=a['n'] + b['n'],
                                 uncertain=a['uncertain'] or b['uncertain'])]
        k += 1
    for x in seq:
        if x['type'] == 'word' and '{n}' in x['en']:
            x['en'] = x['en'].replace('{n}', '[number not read]'); x['mr'] = x['mr'].replace('{n}', '[संख्या वाचली नाही]')
    pre_compose = [dict(x) for x in seq]                  # number formulas joined, 'vā' fixed: input of the composer
    # apposition: "by Devānaṃpiya by Piyadasi by the king" -> "by Devānaṃpiya Piyadasi the king"
    k = 0
    while k < len(seq) - 1:
        a, b = seq[k], seq[k + 1]
        if a['type'] == b['type'] == 'word':
            pa = re.match(r'^(by|of|for|in) ', a['en']); pb = re.match(r'^(by|of|for|in) ', b['en'])
            if pa and pb and pa.group(1) == pb.group(1) and (_is_name(b) or b['lemma'] in ('lāja', 'lājine', 'lājā', 'rāja', 'lāñe')):
                seq[k:k + 2] = [dict(a, en=a['en'] + ' ' + b['en'][len(pb.group(0)):], mr=a['mr'] + ' ' + b['mr'], n=a['n'] + b['n'],
                                     uncertain=a['uncertain'] or b['uncertain'], lemma=a['lemma'])]
                continue
        k += 1
    # quotation marker 'ti' carries no words of its own in the gloss
    seq = [x for x in seq if not (x['type'] == 'word' and x['lemma'] in ('ti', 'iti'))]
    # enclitic 'ca' ("and") follows the word it joins: put it in front of that word
    out = []
    for x in seq:
        if x['type'] == 'word' and x['lemma'] == 'ca' and out and out[-1]['type'] in ('word', 'unk'):
            out.insert(len(out) - 1, x)
        else:
            out.append(x)

    def render(lang):
        parts = []
        s = list(out)
        if lang == 'en':        # genitive "of X" goes after the noun that follows it
            k = 0
            while k < len(s) - 1:
                a, b = s[k], s[k + 1]
                if a['type'] == 'word' and a['en'].startswith('of ') and b['type'] == 'word' and b['pos'] in ('n', 'nf', 'ni', 'nu') \
                        and b['morph'] in ('nom', 'acc', 'stem', 'nom/abl/stem', 'pl'):
                    s[k:k + 2] = [dict(b, en=f"{b['en']} {a['en']}", uncertain=a['uncertain'] or b['uncertain'])]
                k += 1
        for x in s:
            if x['type'] == 'sep':
                if x.get('punct') and any(c in x['punct'] for c in '।॥'):
                    parts.append('.' if lang == 'en' else '।')
                continue
            if x['type'] == 'gap':
                parts.append('[?]' if x.get('unsupported') else '[…]')
            elif x['type'] == 'unk':
                parts.append(f"‹{x['iast'] if lang == 'en' else x['dev']}›")
            else:
                t = x['en'] if lang == 'en' else x['mr']
                if x['uncertain']:
                    t += ' (?)'
                parts.append(t)
        txt = ' '.join(p for p in parts if p)
        txt = re.sub(r'\s+([.।,])', r'\1', txt)
        txt = re.sub(r'([.।])(\s*[.।])+', r'\1', txt)
        txt = re.sub(r'\s*/\s*$', '', txt).strip(' /')
        if not txt:
            return txt
        txt = txt[0].upper() + txt[1:]
        if not txt.endswith(('.', '।')):
            txt += '.' if lang == 'en' else '।'
        return txt

    english = marathi = None
    gloss_en = gloss_mr = None
    comp = None
    if kind == 'translation' or has_known:
        gloss_en, gloss_mr = render('en'), render('mr')              # literal word-by-word gloss (diagnostics only)
        from .compose import compose
        comp = compose(pre_compose, mode)
        english = '\n'.join(comp['english_lines']) or None
        marathi = '\n'.join(comp['marathi_lines']) or None
    unknown = [x['iast'] for x in items if x['type'] == 'unk' and not x.get('known_name')]
    known = [x for x in items if x['type'] == 'unk' and x.get('known_name')]
    notes = []
    if known:
        notes.append('Name from the names list: ' + ', '.join(f"{x['name_en']} ({x['name_roman']} / {x['name_mr']})" for x in known) + '.')
    if kind == 'reading':
        notes.append('No known Prakrit word was recognised, so only the reading is given. Names, single letters and short '
                     'fragments have no sentence meaning to translate.')
    elif kind == 'name' and names:
        notes.append('Recognised as a name: ' + ', '.join(f"{w['iast']} = {w['en']}" for w in names) + '. The reading is given; '
                     'a name has no sentence meaning to translate.')
    if comp:
        notes.extend(comp['notes'])
    if any(x['type'] == 'gap' and not x.get('unsupported') for x in items):
        notes.append('[…] in the reading marks signs that could not be read; they were not guessed.')
    if rd['unsupported']:
        notes.append('[?] marks characters that are not Brahmi letters: ' + '; '.join(rd['unsupported'][:3]))
    if any(x['type'] == 'word' and x['uncertain'] for x in items) or rd['uncertain']:
        notes.append('? in the reading marks uncertain signs.')
    seg = [{k: v for k, v in x.items() if not k.startswith('_')} for x in items]
    if language_info is not None:
        notes.insert(0, language_info)
    return dict(engine=ENGINE, mode=mode, kind=kind, english=english, marathi=marathi, gloss_en=gloss_en, gloss_mr=gloss_mr,
                language='prakrit',
                line_spans=(comp or {}).get('line_spans'),
                reading=dict(roman=rd['roman'], devanagari=rd['devanagari'], brahmi=rd['brahmi']),
                reading_iast=rd['roman'], reading_devanagari=rd['devanagari'], raw_iast=rd['roman'], raw_brahmi=rd['brahmi'],
                words=[dict(reading=w['iast'], lemma=w['lemma'], form=w['morph'], analysis=w['how'], en=w['en'], mr=w['mr'],
                            uncertain=w['uncertain']) for w in words],
                unknown=unknown, names=[w['en'] for w in names] + [x['name_en'] for x in known], segments=seg, notes=notes,
                known_names=[dict(name_id=x['known_name'], english=x['name_en'], roman=x['name_roman'], marathi=x['name_mr']) for x in known],
                partial_lines=(comp or {}).get('partial_lines', []),
                coverage=round(covered / max(1, n_aks), 3), n_aksharas=n_aks, n_words=len(words),
                n_unknown_aksharas=sum(x['n'] for x in items if x['type'] == 'unk'),
                warning=None, marathi_status='draft glosses, pending review by a Marathi/Prakrit reviewer')
