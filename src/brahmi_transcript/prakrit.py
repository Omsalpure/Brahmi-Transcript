"""Ashokan Prakrit word analysis (source-language aware): inflected word -> lemma + grammatical form -> gloss.

The Phase 3/4 engine only matched whole word forms listed in a lexicon. This module knows the language instead:
  * spelling normalisation ("loose" form): vowel length, retroflex/dental, sibilants, r/l (eastern l for r),
    geminates and Sanskritic clusters (pr -> p, kṣ -> kh, ts -> cch) are folded, so devānaṃpriyena, devanapiyena and
    devānaṃpiyena meet;
  * nominal inflection (a-, ā/ī-, i-, u-stems: nominative -e/-o, accusative -aṃ, instrumental -ena/-ehi, dative
    -āye, ablative -ā/-ate, genitive -asa/-ānaṃ, locative -asi/-esu, plural -āni ...);
  * verbal inflection on roots (present -ti/-aṃti/-āmi, imperative -tu/-aṃtu, optative -eya/-evu, future -isati,
    past participle -ita/-ta with case endings, causative -āpa-/-āpe-/-aya-, gerundive -taviya, infinitive -tave,
    absolutive -itu/-tpā/-ya, aorist -isu);
  * compounds (stem + analysed word) and enclitics (ca, pi, va/eva, ti, hi) attached to a word.
Lexicon: data/prakrit_stems.tsv (stems, glosses, Sanskrit equivalents) plus the attested word forms of the Phase 3/4
lexicon (data/ashokan_lexicon*.csv; multi-word phrase entries are NOT used, so no passage is looked up whole).
"""
import csv, re, unicodedata
from functools import lru_cache

from . import paths

DATA = paths.PKG / 'data'

# ---------------- spelling normalisation ----------------
_FOLD = [('m̐', 'M'), ('ṃ', 'M'), ('ṁ', 'M'), ('ā', 'a'), ('ī', 'i'), ('ū', 'u'), ('ṝ', 'ri'), ('ṛ', 'ri'), ('ḷ̥', 'li'),
         ('ṅ', 'n'), ('ñ', 'n'), ('ṇ', 'n'), ('ṉ', 'n'), ('ṭ', 't'), ('ḍ', 'd'), ('ś', 's'), ('ṣ', 's'), ('ḷ', 'l'),
         ('ḻ', 'l'), ('ṟ', 'l'), ('ḥ', ''), ('ẖ', ''), ('ḫ', ''), ('ĕ', 'e'), ('ŏ', 'o'), ('r', 'l')]
_CONS = 'kgcjtdpbmnyrlvsh'


def loose(w):
    """Folded spelling used for matching (keeps 'M' for anusvara)."""
    s = unicodedata.normalize('NFC', w.lower())
    s = re.sub(r"[^a-zāīūṛṝḹṅñṭḍṇśṣḷḻṟṉṃṁḥẖḫĕŏ̀-ͯ]", '', s)
    for a, b in _FOLD:
        s = s.replace(a, b)
    s = re.sub(r'[̀-ͯ]', '', s)
    s = s.replace('ks', 'kh').replace('ts', 'ch').replace('ps', 'ch')
    s = re.sub(r'm(?=[kgcjtdnszlvyh])', 'M', s)            # samnaṃdh / saṃnaṃdh: m before a consonant = anusvara
    s = re.sub(r'([kgcjtdpb])l', r'\1', s)                  # pr/br/tr/kr/gr/dr (after r->l) -> p/b/t/...
    s = re.sub(r'([kgcjtdpb])\1(h?)', r'\1\2', s)            # kk/tt/cc -> k/t/c ; tth -> th
    s = re.sub(r'([kgcjtdpb])([kgcjtdpb])h', r'\2h', s)      # cch / tth / ddh / kkh already; also 'tth'
    s = re.sub(r'([mnlsvy])\1', r'\1', s)                    # mm/nn/ll/ss/vv/yy
    s = re.sub(r'([sn])h(?=[aeiou])', lambda m: m.group(0), s)
    return s


def nom(s):
    """Loose form without anusvara (anusvara is written inconsistently in Ashokan inscriptions)."""
    return s.replace('M', '')


# ---------------- inflection tables (loose spellings) ----------------
NOMINAL = {
    'A': [('', 'stem'), ('a', 'nom/abl/stem'), ('e', 'nom'), ('o', 'nom'), ('aM', 'acc'), ('ena', 'instr'), ('ehi', 'instr.pl'),
          ('ehiM', 'instr.pl'), ('ebhi', 'instr.pl'), ('aye', 'dat'), ('aya', 'dat'), ('ate', 'abl'), ('ato', 'abl'),
          ('asa', 'gen'), ('asya', 'gen'), ('asi', 'loc'), ('amhi', 'loc'), ('asmiM', 'loc'), ('ani', 'pl'), ('aniM', 'pl'),
          ('anaM', 'gen.pl'), ('ana', 'gen.pl'), ('esu', 'loc.pl'), ('esuM', 'loc.pl')],
    'F': [('a', 'nom'), ('i', 'nom'), ('aM', 'acc'), ('iM', 'acc'), ('aye', 'obl'), ('aya', 'obl'), ('ya', 'obl'), ('iye', 'obl'),
          ('iya', 'obl'), ('ayo', 'pl'), ('iyo', 'pl'), ('ahi', 'instr.pl'), ('ihi', 'instr.pl'), ('anaM', 'gen.pl'),
          ('inaM', 'gen.pl'), ('asu', 'loc.pl'), ('isu', 'loc.pl')],
    'I': [('i', 'nom'), ('iM', 'acc'), ('ina', 'instr'), ('ine', 'gen'), ('isa', 'gen'), ('ino', 'gen'), ('isi', 'loc'),
          ('iye', 'dat'), ('iya', 'dat'), ('ini', 'pl'), ('iyo', 'pl'), ('ihi', 'instr.pl'), ('inaM', 'gen.pl'), ('isu', 'loc.pl')],
    'U': [('u', 'nom'), ('uM', 'acc'), ('una', 'instr'), ('usa', 'gen'), ('uno', 'gen'), ('usi', 'loc'), ('uni', 'pl'),
          ('uyo', 'pl'), ('uhi', 'instr.pl'), ('unaM', 'gen.pl'), ('usu', 'loc.pl')],
}
POS_CLASS = {'n': 'A', 'adj': 'A', 'nf': 'F', 'ni': 'I', 'nu': 'U'}

# verb remainder after the root (anusvara removed); first match wins
_CAUS = r'(?P<caus>ap|ape|apay|apaya|apayi|aye|aya|e|ay)?'
VERB_PATTERNS = [
    (r'^(a|e|aya|aye|i|u)?(n)?ti$', 'pres'),
    (r'^(a|e|aya|aye)?mi$', 'pres1'),
    (r'^(a|e|aya)?ma$', 'pres1p'),
    (r'^' + _CAUS + r'(i|e)?s(a|i)?(ti|nti|mi|ma|tha)?$', 'fut'),
    (r'^(o)?ha(ti|nti|mi)$', 'fut'),
    (r'^(ay|aye|e|ap|ape|apay)?iy(e|a)$', 'ger'),
    (r'^(i|e)?y(a|u|aM)$', 'opt'),
    (r'^evu$', 'opt'),
    (r'^' + _CAUS + r'(i)?tu$', 'abs'),
    (r'^(a|e|aya|o)?(n)?tu$', 'imp'),
    (r'^(a|e)?tha$', 'imp2p'),
    (r'^' + _CAUS + r'(i|e)?tav(i)?y(a|e|aM|ani|aye|o)?$', 'ger'),
    (r'^av(i)?y(a|e|aM|ani|aye|o)?$', 'ger'),
    (r'^ave$', 'inf'),
    (r'^' + _CAUS + r'(i|e)?tav(e|aye)$', 'inf'),
    (r'^' + _CAUS + r'(i)?tuM?$', 'inf'),
    (r'^' + _CAUS + r'(i)?t(a|e|o|aM|ani|ena|esu|asa|asi|aye|aya|i|ani)?$', 'pp'),
    (r'^' + _CAUS + r'(i)?(tpa|tva|ya|iya|ca)$', 'abs'),
    (r'^(i)?su$', 'aor'),
    (r'^iy(a|i)?(ti|te|nti)$', 'pass'),
    (r'^(a|e)$', 'pp'),          # irregular participle variants listed as roots (jāt-, kaṭ-, din-)
]
ENCLITICS = [('ceva', 'and also'), ('yeva', 'just'), ('eva', 'just'), ('ca', 'and'), ('pi', 'also'), ('va', 'just'),
             ('ti', '(quote)'), ('hi', 'for')]


@lru_cache(maxsize=1)
def lexicon():
    stems, forms = [], []
    with open(DATA / 'prakrit_stems.tsv', encoding='utf-8') as f:
        rows = [l.rstrip('\n').split('\t') for l in f if l.strip() and not l.startswith('#')]
    head = rows[0]
    for r in rows[1:]:
        r = (r + [''] * len(head))[:len(head)]
        e = dict(zip(head, r))
        e['source'] = 'stems'
        spell = [e['lemma']] + [v for v in e['variants'].split('/') if v]
        e['spellings'] = spell
        if e['pos'] in ('form', 'pron', 'ind', 'num'):
            for s in spell:
                forms.append(dict(e, form=s, key=nom(loose(s))))
        else:
            stems.append(e)
    # attested word forms from the Phase 3/4 lexicon (single words only; phrases are not used)
    for fn in ('ashokan_lexicon.csv', 'ashokan_lexicon_p4.csv'):
        p = DATA / fn
        if not p.exists():
            continue
        for r in csv.DictReader(open(p, encoding='utf-8-sig')):
            if ' ' in r['form'].strip() or r['kind'] == 'phrase':
                continue
            pos = {'particle': 'ind', 'num': 'num', 'after_num': 'after_num', 'name': 'name_form', 'word': 'form'}[r['kind']]
            forms.append(dict(lemma=r['form'], pos=pos, en=r['en'], mr=r['mr'], skt='', form=r['form'], key=nom(loose(r['form'])),
                              num=r['num'], source='p34_forms', note=r.get('note', ''), spellings=[r['form']]))
    by_key = {}
    for e in forms:
        by_key.setdefault(e['key'], []).append(e)
    # nominal stem index: base (stem minus its final vowel) -> entries
    nominal, verbs = {}, {}
    for e in stems:
        if e['pos'] == 'v':
            for s in e['spellings']:
                verbs.setdefault(nom(loose(s)), []).append(e)
            continue
        cls = POS_CLASS.get(e['pos'], 'A' if e['pos'] == 'name' else None)
        for s in e['spellings']:
            L = nom(loose(s))
            if e['pos'] == 'name':
                c = {'a': 'A', 'i': 'I', 'u': 'U'}.get(L[-1:], 'A')
            else:
                c = cls
            base = L[:-1] if L[-1:] in 'aeiou' else L
            nominal.setdefault((base, c), []).append((e, L))
    return dict(stems=stems, forms=forms, by_key=by_key, nominal=nominal, verbs=verbs)


class Analysis(dict):
    """keys: lemma, entry, pos, morph, cost, how, en, mr, parts (compound / enclitic sub-analyses)."""


def _nominal(word_l):
    lex = lexicon(); out = []
    w = nom(word_l)
    for cls, table in NOMINAL.items():
        for end, morph in table:
            e2 = nom(end)
            if e2 and not w.endswith(e2):
                continue
            base = w[:len(w) - len(e2)] if e2 else w
            if not base:
                continue
            if end == '' :          # bare stem: base must equal stem without final vowel? -> handled as 'stem' via base+vowel
                continue
            for e, L in lex['nominal'].get((base, cls), []):
                pl = morph.endswith('pl') or (morph == 'pl')
                exact_m = word_l.endswith(end) and (('M' in end) or not word_l.endswith('M'))
                out.append(Analysis(lemma=e['lemma'], entry=e, pos=e['pos'], morph=morph, plural=pl,
                                    cost=0.20 + (0.05 if morph in ('nom/abl/stem',) else 0) + (0 if exact_m else 0.06),
                                    how='inflection'))
    # bare stem (compound member, vocative, nominative of names in -i/-u)
    for (base, cls), lst in lex['nominal'].items():
        pass
    return out


def _bare_stem(w):
    lex = lexicon(); out = []
    for c in ('A', 'F', 'I', 'U'):
        base = w[:-1] if w[-1:] in 'aeiou' else w
        for e, L in lex['nominal'].get((base, c), []):
            if L == w:
                out.append(Analysis(lemma=e['lemma'], entry=e, pos=e['pos'], morph='stem', plural=False, cost=0.25, how='stem'))
    return out


def _verbal(word_l):
    lex = lexicon(); out = []
    w = nom(word_l)
    for k in range(min(len(w), 9), 1, -1):
        root = w[:k]
        for e in lex['verbs'].get(root, []):
            rem = w[k:]
            for pat, morph in VERB_PATTERNS:
                m = re.match(pat, rem)
                if m:
                    caus = bool(m.groupdict().get('caus')) if 'caus' in m.groupdict() else False
                    if morph == 'pp' and rem in ('a', 'e') and len(root) < 3:
                        continue
                    out.append(Analysis(lemma=e['lemma'], entry=e, pos='v', morph=morph, causative=caus and morph not in ('pres', 'imp'),
                                        plural=False, cost=0.30 + 0.02 * len(rem) / 4, how='verb'))
                    break
    return out


@lru_cache(maxsize=200000)
def analyse_loose(word_l, depth=0):
    """All analyses of a loose-spelled word, cheapest first."""
    lex = lexicon(); res = []
    w = nom(word_l)
    if not w:
        return ()
    for e in lex['by_key'].get(w, []):
        c = 0.05 if e['source'] == 'stems' else 0.10
        res.append(Analysis(lemma=e['lemma'], entry=e, pos=e['pos'], morph='form', plural=False, cost=c, how='form'))
    res += _nominal(word_l)
    res += _bare_stem(w)
    res += _verbal(word_l)
    if depth == 0 and len(w) >= 4:
        # enclitic attached to the word (sakyamunīti = sakyamuni + ti, silāthabheca = silāthabhe + ca)
        for enc, _ in ENCLITICS:
            if w.endswith(enc) and len(w) - len(enc) >= 2:
                head = analyse_loose(word_l[:len(word_l) - len(enc)] if word_l.endswith(enc) else w[:-len(enc)], 1)
                tail = analyse_loose(enc, 1)
                if head and tail:
                    h, t = head[0], tail[0]
                    res.append(Analysis(dict(h, cost=h['cost'] + t['cost'] + 0.15, how='enclitic', parts=[h, t])))
        # compound: stem + analysed word
        if not res and len(w) >= 6:
            for k in range(3, len(w) - 2):
                first = [a for a in _bare_stem(w[:k]) + _bare_stem(w[:k] + 'a')] +                         [Analysis(lemma=e['lemma'], entry=e, pos=e['pos'], morph='form', plural=False, cost=0.1, how='form')
                         for e in lex['by_key'].get(w[:k], []) if e['pos'] in ('num',)]
                if not first:
                    continue
                rest = analyse_loose(word_l[-(len(w) - k):] if len(word_l) == len(w) else w[k:], 1)
                if rest:
                    f, r = first[0], rest[0]
                    extra = 0.2 if r['entry'].get('source') == 'p34_forms' and '{n}' not in r['entry'].get('en', '') else 0.0
                    if r['entry'].get('source') == 'p34_forms' and not extra == 0.0:
                        continue                         # attested full forms are not compound heads
                    res.append(Analysis(dict(r, cost=f['cost'] + r['cost'] + 0.25 + extra, how='compound', parts=[f, r])))
        # two words fused by vowel sandhi (upāsakānaṃ + aṃtikaṃ -> upāsakānaṃtikaṃ): split anywhere, restoring an
        # elided initial 'a' of the second word
        if len(w) >= 7:
            for k in range(3, len(w) - 2):
                A = analyse_loose(w[:k], 1)
                if not A or A[0]['cost'] > 0.35 or A[0]['how'] == 'stem':
                    continue
                for second in (w[k:], 'a' + w[k:]):
                    B = analyse_loose(second, 1)
                    if B and B[0]['cost'] <= 0.35 and len(nom(second)) >= 3:
                        f, r = A[0], B[0]
                        weak = 0.15 if f['morph'] in ('stem', 'nom/abl/stem') else 0.0
                        res.append(Analysis(dict(f, cost=f['cost'] + r['cost'] + 0.3 + weak, how='fused', parts=[f, r])))
    res.sort(key=lambda a: a['cost'])
    seen, uniq = set(), []
    for a in res:
        k = (a['lemma'], a['morph'], a['how'], a['entry'].get('en'))
        if k not in seen:
            seen.add(k); uniq.append(a)
    return tuple(uniq)


def _norm_exact(w):
    w = unicodedata.normalize('NFC', w.lower()).replace('ṁ', 'ṃ').replace('m̐', 'ṃ')
    return re.sub(r"[^a-zāīūṛṝḹṅñṭḍṇśṣḷḻṟṉḥĕŏ]", '', w)       # anusvara dropped: it is written inconsistently


def _lev(a, b):
    if a == b:
        return 0
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


EXACT_PEN = 0.1       # per character of spelling difference from the lexicon spelling (tie-breaker, capped at 3)


def _spelling_distance(a, w):
    """How far the typed spelling w is from the entry's spellings (vowel length, retroflex, gemination ...)."""
    e = a['entry']
    if a.get('how') in ('enclitic', 'compound', 'fused'):
        return 0
    sp = [_norm_exact(x) for x in e.get('spellings', [e.get('lemma', '')]) if x]
    if not sp:
        return 0
    if a.get('how') == 'form':
        return min(_lev(w, x) for x in sp)
    best = 9
    for x in sp:
        stem = x[:-1] if x[-1:] in 'aāiīuūeo' and a.get('pos') != 'v' else x
        best = min(best, _lev(w[:len(stem)], stem))
    return best


def analyse(word_iast):
    """All analyses of a word, cheapest first. Matching uses the folded spelling (Ashokan spelling varies), and the
    exact spelling breaks ties: pāṇā is the plural of pāṇa 'living being', not the particle pana 'but';
    sattā is satta 'beings', not sata 'seven'."""
    res = analyse_loose(loose(word_iast))
    if not res:
        return res
    w = _norm_exact(word_iast)
    out = []
    for a in res:
        d = min(3, _spelling_distance(a, w))
        if d:
            a = Analysis(dict(a, cost=a['cost'] + EXACT_PEN * d, spelling_distance=d))
        if w.endswith('ā') and a.get('morph') == 'nom/abl/stem' and a.get('pos') in ('n', 'adj', 'name'):
            a = Analysis(dict(a, morph='pl', plural=True, cost=a['cost'] - 0.05))   # a-stem nominative plural in -ā
        out.append(a)
    out.sort(key=lambda x: x['cost'])
    return tuple(out)


# ---------------- glossing ----------------
_EN_CASE = {'instr': 'by {}', 'instr.pl': 'by {}', 'dat': 'for {}', 'abl': 'from {}', 'gen': 'of {}', 'gen.pl': 'of {}',
            'loc': 'in {}', 'loc.pl': 'among {}', 'obl': 'for {}'}
_MR_CASE = {'instr': 'ने', 'instr.pl': 'नी', 'dat': 'साठी', 'abl': 'पासून', 'gen': 'चे', 'gen.pl': 'चे', 'loc': 'मध्ये',
            'loc.pl': 'मध्ये', 'obl': 'साठी'}
_MATRA = set('ािीुूृेैोौंः्')


def _mr_oblique(word, suffix, plural=False):
    """Attach a Marathi postposition to the head word of a gloss ('धम्म (नीतिधर्म)' + 'ने' -> 'धम्माने (नीतिधर्म)')."""
    head, sep, rest = word.partition(' (')
    parts = head.split(' ')
    last = parts[-1]
    if plural:
        if last.endswith('ा'):
            last = last[:-1]
        if last and last[-1] in 'ीूे':
            last += 'ं'
        elif last and last[-1] not in _MATRA:
            last += 'ां'
        suffix = {'ने': 'नी'}.get(suffix, suffix)
    elif last and last[-1] not in _MATRA and 'क' <= last[-1] <= 'ह':
        last += 'ा'
    parts[-1] = last + suffix
    return ' '.join(parts) + (sep + rest if sep else '')


def _en_3s(v):
    if v == 'be':
        return 'is'
    if v.startswith('be '):
        return 'is ' + v[3:]
    w, _, rest = v.partition(' ')
    if w.endswith(('s', 'sh', 'ch', 'x', 'o')):
        w += 'es'
    elif w.endswith('y') and len(w) > 1 and w[-2] not in 'aeiou':
        w = w[:-1] + 'ies'
    else:
        w += 's'
    return (w + ' ' + rest).strip()


def gloss(a):
    """Analysis -> (english, marathi)."""
    e = a['entry']
    if a.get('how') == 'enclitic':
        h, t = a['parts']
        he, hm = gloss(h); te, tm = gloss(t)
        if t['lemma'] == 'ti':
            return he, hm
        if t['lemma'] in ('ca',):
            return f'and {he}', f'आणि {hm}'
        if t['lemma'] in ('pi', 'api'):
            return f'{he} also', f'{hm} सुद्धा'
        return f'{he} ({te})', f'{hm} ({tm})'
    if a.get('how') == 'fused':
        f, r = a['parts']
        fe, fm = gloss(f); re_, rm = gloss(r)
        if '{n}' in r['entry'].get('en', ''):
            return r['entry']['en'].replace('{n}', fe), r['entry']['mr'].replace('{n}', fm)
        return f'{fe} {re_}', f'{fm} {rm}'
    if a.get('how') == 'compound':
        f, r = a['parts']
        fe, fm = gloss(f); re_, rm = gloss(r)
        if r['entry'].get('pos') == 'after_num' or '{n}' in r['entry'].get('en', ''):
            return r['entry']['en'].replace('{n}', fe), r['entry']['mr'].replace('{n}', fm)
        return f'{re_} [{fe}]' if False else f'{fe}-{re_}' if r['pos'] == 'v' else _compound_en(fe, re_), f'{fm}-{rm}'
    en, mr = e['en'], e['mr']
    if a['pos'] == 'v':
        base, _, pp = en.partition(';'); pp = pp or base
        mp = (mr.split(';') + ['', '', '', ''])[:4]
        m = a['morph']; caus = a.get('causative')
        if m == 'pres':
            return (f'causes to {base}' if caus else _en_3s(base)), mp[0]
        if m in ('pres1', 'pres1p'):
            return (f'I cause to {base}' if caus else f'I {base}'), mp[0]
        if m == 'fut':
            return (f'will cause to be {pp}' if caus else f'will {base}'), f'{mp[0]} (पुढे)'
        if m == 'opt':
            return f'should {base}', mp[2]
        if m in ('imp', 'imp2p'):
            return f'let {base}' if base != 'be' else 'let it be', mp[2]
        if m == 'ger':
            return f'should be {pp}', mp[2]
        if m == 'inf':
            return f'to {base}', mp[3]
        if m == 'abs':
            return f'having {pp}', mp[3]
        if m == 'aor':
            return ('were' if base == 'be' else pp), mp[1]
        if m == 'pass':
            return f'is {pp}', mp[1]
        if m == 'pp':
            return (f'caused to be {pp}' if caus else (f'was {pp}' if base != 'be' else 'has been')), (f'{mp[1]} (करविले)' if caus else mp[1])
        return base, mp[0]
    sg, _, pl = en.partition('|')
    word_en = pl if (a.get('plural') and pl) else sg
    m = a['morph']
    if m in _EN_CASE and a['pos'] not in ('form', 'ind', 'num', 'after_num'):
        return _EN_CASE[m].format(word_en), _mr_oblique(mr, _MR_CASE[m], a.get('plural'))
    return word_en, mr


def _compound_en(first, second):
    # determinative compound: "stone" + "pillar" -> "stone pillar"; keep the case prefix of the second member in front
    m = re.match(r'^(by|for|from|of|in|among) (.*)$', second)
    if m:
        return f'{m.group(1)} {first} {m.group(2)}'
    return f'{first} {second}'
