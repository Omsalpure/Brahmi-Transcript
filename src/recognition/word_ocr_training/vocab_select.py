"""Phase 7 step 3: select exactly 3,000 headwords and write data/dhamma_lipi_words.csv.

    .venv\\Scripts\\python.exe -I -X utf8 src\\recognition\\word_ocr_training\\vocab_select.py --en-mr D:\\dl_p7\\kaikki\\en_mr.jsonl

Pools
  A  Marathi entries of English Wiktionary (kaikki extract): Marathi word -> English glosses.         (src/recognition/word_ocr_training/vocab_candidates.py)
  B  English Wiktionary translation tables: English word (+ sense) -> Marathi translation.            (src/recognition/word_ocr_training/filter_en_mr.py)
  H  Ashokan Prakrit stems with a Woolner 1924 / Hultzsch 1925 citation (historical, attested).
A Marathi word is CROSS-CHECKED when pools A and B independently pair it with the same English head word (two separate
Wiktionary pages, usually different editors). Only cross-checked pool-B words enter the list (a translation-table entry
alone is not treated as enough). Selection order inside a category: cross-checked first, then English familiarity
(wordfreq Zipf of the English head word). Category quotas follow the Phase 7 suggestion; shortfalls are moved to
categories with eligible surplus and reported.
Folding (alt_forms): only spellings of the SAME word (a shared English head word) fold together; the headword is the best
tier, so a fold never drops a better-sourced spelling. Every fold is in the report with whether its headword was chosen.
Manual folds (datasets/word_ocr/manual_folds.json, pairs + reason) fold same-word spellings the rules cannot detect, keeping all senses.
A Wiktionary roman reading that spells other letters than the word (roman_skeleton) is replaced by the computed reading.
"""
import sys, json, re, csv, argparse, collections, zlib, unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'src')); sys.path.insert(0, str(ROOT / 'src' / 'recognition' / 'word_ocr_training'))
import wordfreq                                                    # noqa: E402
from brahmi_transcript.script import devanagari_to_brahmi, brahmi_to_tokens, iast_display   # noqa: E402
from vocab_candidates import dev_valid                             # noqa: E402
from vocab_score import category, head, zipf, TECH                 # noqa: E402
from dhamma_lipi.vocab import loose_key, variant_key               # noqa: E402
from dhamma_lipi.word_ocr import word_factors                      # noqa: E402

D = ROOT / 'datasets/word_ocr'
QUOTA = collections.OrderedDict([('household', 450), ('food_farming', 350), ('body_people', 300), ('nature', 350), ('actions', 400),
                                 ('qualities', 350), ('places_trade', 300), ('numbers_time_function', 250), ('other', 250)])
CAT_LABEL = {'household': 'household objects, clothing and everyday items', 'food_farming': 'food, drink and farming',
             'body_people': 'body, family and people', 'nature': 'animals, plants, nature and weather', 'actions': 'common actions and verbs',
             'qualities': 'qualities, colours and feelings', 'places_trade': 'places, travel and trade',
             'numbers_time_function': 'numbers, time, directions and function words', 'other': 'other everyday words and names'}
DIRECTIONS = {'north', 'south', 'east', 'west', 'left', 'right', 'up', 'down', 'above', 'below', 'front', 'back', 'near', 'far',
              'inside', 'outside', 'here', 'there'}
EN_POS = {'noun': 'noun', 'verb': 'verb', 'adj': 'adj', 'adv': 'adv', 'num': 'num', 'pron': 'pron', 'name': 'name', 'postp': 'postp',
          'prep': 'postp', 'conj': 'conj', 'det': 'pron', 'intj': 'intj'}
MAX_AKS = 6
MIN_ZIPF = {'household': 2.3, 'food_farming': 2.0, 'nature': 2.5, 'body_people': 2.8, 'places_trade': 3.0, 'actions': 3.0,
            'qualities': 3.3, 'numbers_time_function': 3.0, 'other': 3.6}
STOP = {'a', 'an', 'the', 'of', 'or', 'and', 'to', 'in', 'on', 'for', 'with', 'by', 'one', "one's", 'someone', 'something', 'kind', 'type',
        'sort', 'which', 'that', 'is', 'be', 'as', 'from', 'at', 'into', 'its', 'used', 'made'}


def gloss_zipf(en, pos):
    """Familiarity of an English gloss: a 1-2 word head -> its Zipf frequency; a description (3+ words, e.g. 'a short,
    quick drag of smoke') -> the Zipf frequency of its RAREST content word, so a description never borrows the
    frequency of 'short'."""
    chunk = re.sub(r'\([^)]*\)', '', en.split('|')[0].split(';')[0].split(',')[0]).strip().lower()
    if pos == 'verb':
        chunk = re.sub(r'^to ', '', chunk)
    words = [w for w in re.findall(r"[a-z']+", chunk)]
    content = [w for w in words if w not in STOP]
    if not content:
        return 0.0
    if len(words) <= 2:
        return min(wordfreq.zipf_frequency(w, 'en') for w in content)
    return min(wordfreq.zipf_frequency(w, 'en') for w in content) - 0.3


def norm_roman(r):
    """Wiktionary Marathi romanisation, with its dental-affricate marks simplified (ċ -> c, j̈ -> j, ż -> z)."""
    r = unicodedata.normalize('NFC', r or '')
    return unicodedata.normalize('NFC', unicodedata.normalize('NFD', r).replace('̇', '').replace('̈', '')) if r else r


def n_aks(brahmi):
    return sum(t['kind'] == 'aks' for t in brahmi_to_tokens(brahmi))


def mr_roman_fallback(dev):
    """Letter-by-letter IAST of the Devanagari spelling with the Marathi word-final inherent a dropped."""
    r = iast_display(brahmi_to_tokens(devanagari_to_brahmi(dev)))
    return r[:-1] if r.endswith('a') and not re.search(r'[āiīuūeo]a$', r) and len(r) > 2 and dev[-1] not in 'ािीुूेैोौंः' else r


def roman_skeleton(r):
    """Consonant skeleton of a romanisation: vowels dropped, every nasal (anusvara, n, m, ñ, ṅ, ṇ, a nasal tilde) read as N,
    aspiration kept as h, Marathi conventions folded (dny = jñ, dental ż = j, f = ph). Two readings of one spelling agree
    on it whatever their schwa deletion or anusvara convention (sāmbār = sāṃbār). A reading that lost a letter does not:
    the extract writes anusvara before s/h/v/r as 'u' (हंस 'hausa', संसार 'sausār'), which reads as the au diphthong."""
    out, prev = [], ''
    for ch in unicodedata.normalize('NFD', (r or '').lower().replace('dny', 'jñ')):
        if ch in '̃̐':                        # nasal tilde / candrabindu; ñ (n + tilde) and m̐ are one nasal
            if prev not in 'nm':
                out.append('N')
            continue
        if unicodedata.combining(ch) or not ch.isalpha():
            continue
        prev = ch
        out += ['N'] if ch in 'nm' else [] if ch in 'aeiou' else ['p', 'h'] if ch == 'f' else \
            [{'z': 'j', 'w': 'v', 'q': 'k'}.get(ch, ch)]
    return ''.join(out)


def mr_roman(wiki, dev):
    """-> (roman, roman_source). The Wiktionary romanisation when it spells the same letters as the Devanagari word,
    else the computed IAST reading (a reading that disagrees with the spelling would be typed back as another word)."""
    r = norm_roman(wiki)
    if not r:
        return mr_roman_fallback(dev), 'computed'
    if roman_skeleton(r) != roman_skeleton(mr_roman_fallback(dev)):
        return mr_roman_fallback(dev), 'computed (Wiktionary reading did not match the spelling)'
    return r, 'Wiktionary'


def load_pool_b(path):
    by_mr = collections.defaultdict(list)            # Devanagari word -> [(english word, pos, sense, roman)]
    for line in open(path, encoding='utf-8'):
        e = json.loads(line)
        if not e.get('word') or ' ' in e['word'] or not re.fullmatch(r"[A-Za-z][a-z'-]*", e['word']):
            continue
        for t in e['tr']:
            w = (t.get('w') or '').strip()
            if w and ' ' not in w:
                by_mr[w].append((e['word'], EN_POS.get(e.get('pos'), 'other'), t.get('sense') or '', t.get('roman') or ''))
    return by_mr


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--en-mr', required=True); ap.add_argument('--out', default=str(ROOT / 'data' / 'dhamma_lipi_words.csv'))
    a = ap.parse_args()
    poolA = {}
    for line in open(D / 'vocab_scored.jsonl', encoding='utf-8'):
        r = json.loads(line)
        if r['source'] == 'Marathi':
            poolA[r['dev']] = r
    H = [json.loads(l) for l in open(D / 'vocab_candidates_prakrit.jsonl', encoding='utf-8')]
    B = load_pool_b(a.en_mr)

    cands = {}                                       # brahmi -> candidate dict
    # ---- pool A (+ cross-check with B)
    for dev, r in poolA.items():
        if r['technical'] or r['compound']:
            continue
        b_heads = {e.lower() for e, *_ in B.get(dev, [])}
        senses = []
        for s in r['senses']:
            h = head(s['en'], s['pos']).lower()
            if set(s['topics']) & TECH and wordfreq.zipf_frequency(h, 'en') < 3.0:   # rare technical terms only (keeps 'thorn')
                continue
            if senses and (set(s['topics']) & {'games', 'board-games', 'card-games', 'sports', 'hobbies', 'chess'}
                           or any(k in c_ for c_ in s.get('cats', []) for k in ('games', 'Games', 'Chess', 'Sports', 'Astrology'))):
                continue                # jargon sense of an everyday word (घर 'home square' in board games)
            senses.append(dict(en=s['en'], pos=s['pos'], head=h, checked=h in b_heads))
        if not senses:
            continue
        # keep the source's sense order (the first sense is the everyday one); an earlier version sorted cross-checked
        # senses first and, keeping three, dropped primary senses (काटा lost 'thorn' and kept 'tails')
        brahmi = devanagari_to_brahmi(dev)
        roman, roman_src = mr_roman(r['roman'], dev)
        # checked = one of the SHOWN senses (the first three) is cross-checked; a 4th+ sense never shown does not count
        cands[brahmi] = dict(brahmi=brahmi, dev=dev, roman=roman, roman_src=roman_src,
                             pos=senses[0]['pos'], senses=senses[:3], cats=r['cats'], source_language='Marathi',
                             checked=any(s['checked'] for s in senses[:3]), heads={s['head'] for s in senses},
                             refs=[f'English Wiktionary, entry "{dev}" (Marathi), via kaikki.org extract']
                             + ([f'English Wiktionary translation table of "{s["head"]}"' for s in senses[:3] if s['checked']]))
    # ---- pool B words with no pool-A entry: tier 3 (single source: a translation table), common English words only
    b_only = [w for w in B if w not in poolA and dev_valid(w)]
    for w in b_only:
        ens = [x for x in B[w] if x[1] in ('noun', 'verb', 'adj', 'adv', 'num', 'pron', 'postp', 'conj')]
        if not ens:
            continue
        # one part of speech per row: the one with the most distinct English heads (first listed on a tie). Heads from
        # other POS tables are dropped, not relabelled (देवता noun 'god | deity' must not gain the verb 'deify').
        by_pos = collections.OrderedDict()
        for e, p, *_ in ens:
            by_pos.setdefault(p, []).append(e.lower())
        pos = max(by_pos, key=lambda p: len(set(by_pos[p])))
        heads = list(dict.fromkeys(by_pos[pos]))
        brahmi = devanagari_to_brahmi(w)
        if brahmi in cands:
            continue
        rom = next((x[3] for x in ens if x[3] and x[1] == pos), '') or next((x[3] for x in ens if x[3]), '')
        senses = [dict(en=('to ' + h if pos == 'verb' else h), pos=pos, head=h, checked=False) for h in heads[:3]]
        if wordfreq.zipf_frequency(w, 'hi') < 2.5:
            continue                    # guard against rare coinages listed in translation tables (e.g. जनिका for 'bus')
        roman, roman_src = mr_roman(rom, w)
        cands[brahmi] = dict(brahmi=brahmi, dev=w, roman=roman, roman_src=roman_src,
                             pos=pos, senses=senses, cats=[], source_language='Marathi', checked=False, tier3=True, heads=set(heads),
                             refs=[f'English Wiktionary translation table of "{h}" (Marathi translation)' for h in heads[:3]])
    # ---- historical (Prakrit), merged when the spelling coincides
    for h in H:
        en0 = re.sub(r'\([^)]*\)', '', h['en'].split('|')[0]).strip()
        if not en0 or h['pos'] in ('v', 'form'):
            continue                    # verb roots and fixed inflected forms (imaṃ 'this', yasa 'whose') are not headwords
        if h['pos'] in ('n', 'nf', 'ni', 'nu', 'pron', 'name') and re.match(r'^(of|by|in|for|to|with|from) ', en0):
            continue                    # a case form glossed 'by the king', 'of this' is an inflection, not a headword                    # verb ROOTS are not usable words; inflected verb forms are not in the stem lexicon
        c = cands.get(h['brahmi'])
        ref = h['refs']
        if c and c.get('historical_only'):        # Prakrit homograph (aṭha 'eight' / 'purpose'): keep every attested sense
            if en0 not in [s_['en'] for s_ in c['senses']]:
                c['senses'].append(dict(en=en0, pos=c['pos'], head=head(en0, c['pos']).lower(), checked=False))
                c['heads'].add(c['senses'][-1]['head'])
                c['mr_gloss'] += ' | ' + re.sub(r'\s*\([^)]*\)', '', h['mr']).strip()
            continue
        if c:
            c['historical'] = dict(iast=h['iast'], en=en0, mr=h['mr'], refs=ref)
            c['heads'].add(head(en0, c['pos']).lower())
            continue
        pos = {'n': 'noun', 'nf': 'noun', 'ni': 'noun', 'nu': 'noun', 'name': 'name', 'adj': 'adj', 'v': 'verb', 'num': 'num',
               'pron': 'pron', 'ind': 'adv'}.get(h['pos'], 'noun')
        cands[h['brahmi']] = dict(brahmi=h['brahmi'], dev=h['dev'], roman=h['iast'], roman_src='IAST (published reading)', pos=pos,
                                  senses=[dict(en=en0, pos=pos, head=head(en0, pos).lower(), checked=False)], cats=[],
                                  heads={head(en0, pos).lower()},
                                  source_language='Ashokan Prakrit', checked=False, refs=[ref], historical_only=True,
                                  mr_gloss=re.sub(r'\s*\([^)]*\)', '', h['mr']).strip())

    # ---- AI meaning review corrections (both verifiers confirmed), keyed by Devanagari spelling
    import glob
    REV = dict(exclude={}, roman={}, category={}, note={})
    for f in sorted(glob.glob(str(D / 'review_corrections_round*.json'))):
        rc = json.loads(Path(f).read_text(encoding='utf-8'))
        for k in REV:
            REV[k].update(rc.get(k, {}))
    reviewed = {}
    if (D / 'reviewed_pairs.json').exists():
        for rnd, pairs in json.loads((D / 'reviewed_pairs.json').read_text(encoding='utf-8')).items():
            for dev_, en_ in pairs:
                reviewed.setdefault((dev_, en_), rnd)

    # ---- scoring, category, eligibility
    rows = []
    for c in cands.values():
        s0 = c['senses'][0]
        c['zipf'] = max(gloss_zipf(s['en'], s['pos']) for s in c['senses'])
        cat, basis = category(s0['pos'], s0['head'], c['cats'])
        if cat in ('places_trade', 'other') and s0['head'] in DIRECTIONS:
            cat, basis = 'numbers_time_function', 'direction word'
        if s0['pos'] == 'name' and cat not in ('places_trade',):
            cat = 'other'
        if c['dev'] in REV['category']:
            cat, basis = REV['category'][c['dev']], 'AI review correction'
        c['category'], c['cat_basis'] = cat, basis
        c['n_aks'] = n_aks(c['brahmi'])
        why = []
        if c['n_aks'] > MAX_AKS + (1 if s0['pos'] == 'verb' else 0):
            why.append('long')
        if c['n_aks'] < 1:
            why.append('empty')
        if c['zipf'] < (2.5 if c.get('historical_only') else max(3.0, MIN_ZIPF[cat]) if c.get('tier3') else MIN_ZIPF[cat]):
            why.append('unfamiliar')
        toks = brahmi_to_tokens(c['brahmi'])
        if any(t['kind'] != 'aks' or (t.get('flags') & {'orphan_sign', 'dead'}) for t in toks):
            why.append('malformed spelling (dead consonant or orphan sign)')
        elif word_factors(c['brahmi']) is None:
            why.append('outside the photo label space (three-consonant cluster or rare sign)')
        if c['dev'] in REV['exclude']:
            why.append('AI review: ' + REV['exclude'][c['dev']])
        c['excluded'] = why
        rows.append(c)

    def tier(c):
        return 1 if (c['checked'] or c.get('historical_only')) else 3 if c.get('tier3') else 2

    def fold(into, c, kind):            # c becomes an alt form of `into` (with the alt forms c already had)
        into.setdefault('alt_forms', []).extend([c['brahmi']] + c.get('alt_forms', []))
        folds.append(dict(kind=kind, form=c['dev'], form_brahmi=c['brahmi'], headword=into['dev'], head_brahmi=into['brahmi'],
                          form_tier=tier(c), head_tier=tier(into), form_eligible=not c['excluded']))
    folds = []
    # ---- alternate spellings: candidates with one loose key fold into the best (eligible, tier, most familiar) one, but
    # ONLY when they share an English head word, i.e. are spellings of the same word. loose_key drops every virama, so
    # different words collide (वर्ण 'colour' / व्रण 'scar', परवा 'day after tomorrow' / पर्वा 'care', पराणी 'goad' /
    # प्राणी 'animal'): they stay separate candidates. In the list an exact spelling finds its own row and an inexact one
    # (virama added or dropped) is reported as ambiguous by the lookup. A spelling excluded by the AI meaning review is
    # never folded in (its meaning was found wrong).
    rows.sort(key=lambda c: (c['excluded'] != [], tier(c), -c['zipf']))
    groups, kept = collections.defaultdict(list), []
    for c in rows:
        g = groups[loose_key(c['brahmi'])]
        m = next((x for x in g if x['heads'] & c['heads']), None)
        if m is not None and not any(w.startswith('AI review') for w in c['excluded']):
            fold(m, c, 'spelling'); continue
        if m is None:
            g.append(c); kept.append(c)
    # ---- Marathi gender / number forms with the same meaning (काळे, काळी -> काळा). Only eligible rows take part (an
    # excluded row can never be chosen, so folding an eligible form into it lost the word). The -ā form is the headword
    # unless a folded form has a better tier; then that form is the headword and the -ā spelling its alt form (छोटे is
    # cross-checked, छोटा only in a translation table: folded into छोटा all three spellings lost the tier-3 quota).
    by_dev = {c['dev']: c for c in kept if not c['excluded'] and not c.get('historical_only')}
    for m in [c for c in by_dev.values() if c['dev'].endswith('ा')]:
        grp = []
        for d in (m['dev'][:-1] + 'ी', m['dev'][:-1] + 'े'):
            c = by_dev.get(d)
            if c is None or 'verb' in (c['pos'], m['pos']):
                continue
            same_adj = c['pos'] == 'adj' and m['pos'] == 'adj' and {s_['head'] for s_ in c['senses']} & {s_['head'] for s_ in m['senses']}
            same_first = c['senses'][0]['head'] == m['senses'][0]['head'] and len(m['senses']) <= len(c['senses'])
            if same_adj or same_first:  # काळे -> काळा; कोयती -> कोयता (both 'sickle'); not जोडी 'pair' vs जोडा 'pair; shoe'
                grp.append(c)
        if grp:
            hw = min([m] + grp, key=lambda x: (tier(x), x is not m))
            for c in [m] + grp:
                if c is not hw:
                    fold(hw, c, 'gender/number form'); kept.remove(c)
    # ---- manual folds (datasets/word_ocr/manual_folds.json): same-word Marathi spellings the rules above cannot see (गति / गती differ
    # in vowel length, so no shared loose key, and their entries give different English heads). Every sense of the form
    # is appended to the headword, so no sense is lost. Skipped (and reported) unless both are eligible Marathi-only rows.
    mf_path, manual = D / 'manual_folds.json', []
    by_dev = {c['dev']: c for c in kept}
    for p in (json.loads(mf_path.read_text(encoding='utf-8'))['folds'] if mf_path.exists() else []):
        c, hw = by_dev.get(p['form']), by_dev.get(p['headword'])
        why = ('not a candidate' if c is None or hw is None else
               'not a Marathi-only row' if any(x.get('historical_only') or x.get('historical') for x in (c, hw)) else
               'not eligible' if c['excluded'] or hw['excluded'] else '')
        manual.append(dict(form=p['form'], headword=p['headword'], applied=not why, skipped_because=why))
        if why:
            continue
        fold(hw, c, 'manual spelling variant'); kept.remove(c)          # tiers recorded before the merge
        hw['senses'] += [s for s in c['senses'] if s['en'] not in {x['en'] for x in hw['senses']}]
        hw['heads'] |= c['heads']; hw['zipf'] = max(hw['zipf'], c['zipf'])
        hw['refs'] += [r_ for r_ in c['refs'] if r_ not in hw['refs']]
    # ---- quotas, filled tier by tier inside each category
    elig = [c for c in kept if not c['excluded']]
    by = collections.defaultdict(list)
    for c in elig:
        by[c['category']].append(c)
    for v in by.values():
        v.sort(key=lambda c: (tier(c), not c.get('historical_only'), -c['zipf']))
    take, short = {}, {}
    for cat, q in QUOTA.items():
        take[cat] = by[cat][:q]; short[cat] = q - len(take[cat])
    chosen = [c for v in take.values() for c in v]
    need = 3000 - len(chosen)
    report = dict(quota=dict(QUOTA), available_by_tier={k: dict(collections.Counter(tier(c) for c in by[k])) for k in QUOTA},
                  shortfall_before_refill=short)
    # refill: surplus from other categories, best tier then most familiar first
    if need > 0:
        rest = sorted([c for cat in QUOTA for c in by[cat][QUOTA[cat]:]], key=lambda c: (tier(c), -c['zipf']))
        chosen += rest[:need]; need = 3000 - len(chosen)
    report['final_by_tier'] = dict(collections.Counter(tier(c) for c in chosen))
    report['ai_review_excluded'] = sum(1 for c in kept if any(w.startswith('AI review') for w in c['excluded']))
    report['final_by_category'] = dict(collections.Counter(c['category'] for c in chosen))
    report['shortfall'] = need
    report['pool_b_only_skipped'] = len(b_only)
    # folds, with the FINAL headword (a spelling folded into छोटा that was itself folded into छोटे ends under छोटे) and
    # whether that headword made the list: a fold whose headword was not chosen is not in the list at all
    into = {f['form_brahmi']: f['head_brahmi'] for f in folds}
    chosen_b = {c['brahmi']: c for c in chosen}
    for f in folds:
        hb = f['head_brahmi']
        while hb in into:
            hb = into[hb]
        f['final_headword_brahmi'] = hb; f['chosen'] = hb in chosen_b
        f['final_headword'] = chosen_b[hb]['dev'] if hb in chosen_b else next((c['dev'] for c in rows if c['brahmi'] == hb), '')
    report['folds'] = folds
    report['manual_folds'] = manual
    report['folds_summary'] = dict(collections.Counter(f"{f['kind']}: {'in the list' if f['chosen'] else 'headword not chosen'}" for f in folds))
    # loose-key collisions of different words: both spellings in the list (exact lookup finds each), or one only
    lk = collections.Counter(loose_key(c['brahmi']) for c in chosen)
    report['loose_key_shared_by_different_listed_words'] = sorted(c['dev'] for c in chosen if lk[loose_key(c['brahmi'])] > 1)
    report['roman_recomputed_wiktionary_mismatch'] = sum(1 for c in chosen if c['roman_src'].startswith('computed (Wiktionary'))

    # ---- write
    chosen.sort(key=lambda c: (list(QUOTA).index(c['category']), c['roman'].lower()))
    out_rows = []
    for i, c in enumerate(chosen, 1):
        hist = c.get('historical')
        en = ' | '.join(dict.fromkeys(s['en'] for s in c['senses']))
        if c.get('historical_only'):
            status = 'historical (attested in Ashokan inscriptions)'; mr = c['mr_gloss']; src_lang = 'Ashokan Prakrit'
        elif hist:
            status = 'modern rendering; same spelling attested in Ashokan Prakrit'; mr = c['dev']; src_lang = 'Marathi (also Ashokan Prakrit)'
            en = en + ' | (Ashokan Prakrit) ' + hist['en'] if hist['en'].lower() not in en.lower() else en
        else:
            status = 'modern rendering (Marathi word written in Dhamma Lipi)'; mr = c['dev']; src_lang = 'Marathi'
        refs = '; '.join(c['refs'] + ([hist['refs']] if hist else []))
        roman, roman_src = c['roman'], c['roman_src']
        if c['dev'] in REV['roman'] and not c.get('historical_only'):
            roman, roman_src = mr_roman_fallback(c['dev']), 'computed (Wiktionary reading did not match the spelling)'
        rnd = reviewed.get((c['dev'], en))
        ai = (f'AI-reviewed ({rnd}): ' + (REV['note'][c['dev']] if c['dev'] in REV['note'] else 'no confirmed issue')) if rnd else 'AI review pending'
        if c.get('historical_only'):
            review = 'English: from Hultzsch 1925 / Woolner 1924 glosses (published source); Marathi: draft, needs review'
        elif c['checked'] and all(s['checked'] for s in c['senses']):
            review = 'English: cross-checked in two Wiktionary sources (automatic); not reviewed by a person'
        elif c['checked']:              # the label must not cover a shown sense that only one source gives
            hd = lambda ok: '", "'.join(s['head'].split(' — ')[0] for s in c['senses'] if s['checked'] == ok)   # noqa: E731
            review = (f'English: partly cross-checked (automatic): cross-checked "{hd(True)}"; '
                      f'single source (Wiktionary Marathi entry) "{hd(False)}"; needs review')
        elif c.get('tier3'):
            review = 'English: single source (Wiktionary translation table, no Marathi entry page); needs review'
        else:
            review = 'English: single source (Wiktionary Marathi entry); needs review'
        out_rows.append(dict(entry_id=f'DL{i:04d}', dhamma_lipi=c['brahmi'], roman=roman, devanagari=c['dev'],
                             source_language=src_lang, english=en, marathi=mr, pos=c['pos'], category=CAT_LABEL[c['category']],
                             status=status, source_reference=refs, review_status=review,
                             alt_forms=';'.join(c.get('alt_forms', [])), roman_source=roman_src, ai_review=ai,
                             english_familiarity_zipf=round(c['zipf'], 2), category_basis=c['cat_basis']))
    with open(a.out, 'w', newline='', encoding='utf-8') as fh:
        w = csv.DictWriter(fh, fieldnames=list(out_rows[0].keys())); w.writeheader(); w.writerows(out_rows)
    (D / 'vocab_selection_report.json').write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding='utf-8')
    print(json.dumps({k: v for k, v in report.items() if k != 'folds'}, indent=1, ensure_ascii=False))
    print('wrote', len(out_rows), 'rows ->', a.out)


if __name__ == '__main__':
    main()
