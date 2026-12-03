"""Phase 6 sentence composer: analysed Prakrit words -> grammatical English and natural Marathi, in source order.

Input: the item list of translate.translate_tokens (analysed words, unknown words, unreadable signs, separators),
each tagged with its source line. Output: one English and one Marathi line per SENTENCE GROUP plus short notes.
Raw readings, unknown tokens, OCR guesses and metrics never go into the main text.

Sentence groups. A line end is a hard break (new output line) when the line before it is complete on its own: it
ends in a verb or punctuation, or it holds only names / unknown words (a list of names). Otherwise (a title or noun
phrase continuing into the next line, a word broken across the line end) lines are translated together.

Clauses. A clause ends at each verb (finite verb, predicate participle, gerundive, imperative). Roles come from the
case endings found by prakrit.py: nominative = subject (patient of a participle/gerundive), accusative = object,
instrumental = agent, genitive = 'of' (attached to the following noun), locative/dative/ablative = prepositional
phrases, 'na/no' = negation, 'ca' = 'and', 'vā ... vā' = 'or', 'ti' = a reason clause ('because ...').
English: a past participle with a personal agent is written in the active voice ('King Piyadasi had this dhamma
edict written'); an absolutive becomes a coordinated past verb ('came in person and worshipped'); 'all X ... not
to be V-ed' -> 'No X should be V-ed'; 'X happy may-be' -> 'May X be happy'; articles are added to common nouns.
Marathi keeps the source (subject-object-verb) order with case postpositions and finite verb forms
(data/verb_forms.tsv): 'कोणत्याही प्राण्याला मारू नये', 'सर्व प्राणी सुखी होवोत'.
Unknown words: inside a sentence an unknown word with a clear case ending (-ena/-inā = by, -sa = of) or directly
next to a name is written as a NAME and listed in the notes; any other unknown word is replaced by '…' and listed.
"""
import re
from functools import lru_cache

from . import paths
from .script import iast_to_devanagari, split_iast

NOUNS = ('n', 'nf', 'ni', 'nu', 'name', 'adj')
CASE = {'nom': 'NOM', 'acc': 'ACC', 'stem': 'NOM', 'pl': 'NOM', 'nom/abl/stem': 'NOM', 'instr': 'INSTR', 'instr.pl': 'INSTR',
        'gen': 'GEN', 'gen.pl': 'GEN', 'loc': 'LOC', 'loc.pl': 'LOC', 'dat': 'DAT', 'obl': 'DAT', 'abl': 'ABL', 'form': 'NOM'}
PREP = {'INSTR': 'by', 'GEN': 'of', 'LOC': 'in', 'DAT': 'for', 'ABL': 'from'}
MR_POST = {'LOC': 'मध्ये', 'DAT': 'साठी', 'ABL': 'पासून', 'GEN': 'चे', 'INSTR': 'ने'}
NEG = {'no', 'na', 'nā', 'nō', 'mā'}
HERE = {'hida', 'idha', 'iha', 'hetā', 'ata', 'atra'}
SELF = {'atana', 'sayaṃ', 'atanā'}
SKIP = {'eva', 'yeva', 'ceva', 'va', 'kho', 'hi', 'pi', 'api', 'pī'}
NAMELIKE = {'om'}
FUNCTION_EN = {'he', 'she', 'it', 'they', 'i', 'me', 'my', 'you', 'your', 'this', 'that', 'these', 'those', 'who', 'what', 'all',
               'him', 'them', 'his', 'their', 'by me', 'anyone', 'by anyone', 'something', 'anything', 'whose', 'which', 'one'}
DETERMINERS = ('this', 'these', 'that', 'those', 'all', 'every', 'my', 'your', 'his', 'her', 'its', 'our', 'their', 'no ',
               'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine', 'ten', 'twelve', 'twenty', 'some', 'any',
               'other', 'which', 'who', 'whose', 'many', 'much', 'whole', 'the ', 'a ', 'an ')
VERB_FORMS = {'āha': ('pres', 'say', 'said', 'म्हणतो'), 'āhā': ('pres', 'say', 'said', 'म्हणतो'), 'aha': ('pres', 'say', 'said', 'म्हणतो')}
VERBAL_EN = re.compile(r'^(was |were |is |are |will |should |let |may |has |have |having |caused |had )')
ROYAL = ('devānaṃpiy', 'devānaṃpriy', 'devanampiy', 'devānampiy')
KING = ('lāj', 'rāj', 'lāñ', 'rāñ', 'raño', 'lajin', 'rajin')
# Marathi grammatical gender of frequent nouns (draft, pending review): demonstratives and past verbs agree with it
MR_GENDER = {'लेख': 'm', 'धम्मलेख': 'm', 'स्तंभ': 'm', 'शिलास्तंभ': 'm', 'स्तूप': 'm', 'राजा': 'm', 'संघ': 'm', 'भिक्षू': 'm',
             'गुहा': 'f', 'शिला': 'f', 'आज्ञा': 'f', 'भिक्षुणी': 'f', 'राणी': 'f', 'प्रजा': 'f', 'दया': 'f', 'पूजा': 'f',
             'गाव': 'n', 'दान': 'n', 'वस्त्र': 'n', 'झाड': 'n', 'फळ': 'n', 'मूळ': 'n'}
DEMONSTR_MR = {'m': 'हा', 'f': 'ही', 'n': 'हे'}


def _mr_gender(phrase):
    for w in reversed(re.findall(r'[\u0900-\u097F]+', phrase or '')):
        if w in MR_GENDER:
            return MR_GENDER[w]
    return None


def _agree_mr(np_text, verb):
    """Fix the demonstrative (हा/ही/हे) and a past verb ending (-ला/-ली/-ले) to the gender of the object noun."""
    g = _mr_gender(np_text)
    if not g:
        return np_text, verb
    np_text = re.sub(r'^(हा|ही|हे) ', DEMONSTR_MR[g] + ' ', np_text)
    if verb and re.search(r'(ला|ली|ले)$', verb) and not verb.endswith('नये'):
        verb = verb[:-2] + {'m': 'ला', 'f': 'ली', 'n': 'ले'}[g]
    return np_text, verb


@lru_cache(maxsize=1)
def verb_forms():
    vf = {}
    lines = [l.rstrip('\n').split('\t') for l in open(paths.PKG / 'data' / 'verb_forms.tsv', encoding='utf-8')
             if l.strip() and not l.startswith('#')]
    head = lines[0]
    for r in lines[1:]:
        r = (r + [''] * len(head))[:len(head)]
        vf[r[0]] = dict(zip(head, r))
    return vf


# ---------------------------------------------------------------- small helpers
def clean(s):
    """Main-text form of a gloss: parenthetical explanations removed."""
    return re.sub(r'\s*\([^)]*\)', '', s or '').strip()


def _strip_prep(s):
    return re.sub(r'^(by|of|in|for|from|among|with) ', '', s)


def _name_en(iast):
    w = iast.replace('?', '')
    return w[:1].upper() + w[1:]


def _name_mr(dev):
    """Marathi spelling of a name read from Brahmi: the final virama is dropped (राहुल, किरण, रोहन); the faithful
    conversion stays in the Reading card."""
    return re.sub(r'्(?=\s|$)', '', dev.replace('?', ''))


def _mr_obl(word):
    """Marathi oblique stem before -ला/-ने: प्राणी -> प्राण्या, जीव -> जीवा, राजा -> राजा."""
    parts = word.split(' '); w = parts[-1]
    if w.endswith('ी'):
        w = w[:-1] + '्या'
    elif w and 'क' <= w[-1] <= 'ह':
        w += 'ा'
    parts[-1] = w
    return ' '.join(parts)


def _sg(en):
    w = en
    if '|' in w:
        return w.split('|')[0]
    if w.endswith('ies'):
        return w[:-3] + 'y'
    if w.endswith('s') and not w.endswith('ss'):
        return w[:-1]
    return w


def _guess_case(iast):
    w = iast.replace('?', '')
    for suf, base, case in (('enā', 'a', 'INSTR'), ('ena', 'a', 'INSTR'), ('inā', 'i', 'INSTR'), ('unā', 'u', 'INSTR'),
                            ('assa', 'a', 'GEN'), ('asa', 'a', 'GEN'), ('isa', 'i', 'GEN'), ('usa', 'u', 'GEN')):
        if w.endswith(suf) and len(w) > len(suf) + 2:
            return case, w[:-len(suf)] + base
    return None, w


def dev_word(w):
    return ''.join(iast_to_devanagari(a) for a in split_iast(w))


# ---------------------------------------------------------------- tokens
def make_toks(items):
    toks = []
    for it in items:
        base = dict(item=it, line=it.get('line', 0))
        if it['type'] == 'sep':
            toks.append(dict(base, role='SEP', punct=it.get('punct'))); continue
        if it['type'] == 'gap':
            toks.append(dict(base, role='GAP')); continue
        if it['type'] == 'unk':
            toks.append(dict(base, role='UNK', iast=it['iast'], dev=it['dev'], **({'name': True} if it.get('known_name') else {})))
            continue
        a = it.get('_a') or {}
        e = a.get('entry', {}) if a else {}
        lem, pos, morph = it['lemma'], it['pos'], it['morph']
        t = dict(base, lemma=lem, pos=pos, morph=morph, en=it['en'], mr=it['mr'], iast=it['iast'], plural=bool(a.get('plural')))
        en = it['en']
        if lem in NEG:
            t['role'] = 'NEG'
        elif lem == 'ca':
            t['role'] = 'AND'
        elif lem == 'vā':
            t['role'] = 'OR'
        elif lem in ('ti', 'iti'):
            t['role'] = 'QUOTE'
        elif lem in SKIP:
            t['role'] = 'SKIP'
        elif lem in VERB_FORMS or it['iast'] in VERB_FORMS:
            m_, base_, past, mr = VERB_FORMS.get(lem) or VERB_FORMS[it['iast']]
            t['role'] = 'VERB'; t['verb'] = dict(lemma=lem, morph=m_, caus=False, base=base_, pp=past, past=past, mr=[mr, '', '', ''],
                                                 plural=False)
        elif pos == 'num':
            t['role'] = 'NUM'; t['head'] = clean(en); t['mr'] = clean(it['mr'])
        elif pos == 'v':
            t['role'] = {'abs': 'ABS', 'inf': 'INF'}.get(morph, 'VERB')
            ent_en = e.get('en', '')
            vf = verb_forms().get(lem, {})
            t['verb'] = dict(lemma=lem, morph=morph, caus=bool(a.get('causative')), base=ent_en.split(';')[0],
                             pp=(ent_en.split(';') + [''])[1] or ent_en.split(';')[0], past=vf.get('en_past', ''),
                             mr=(e.get('mr', '').split(';') + ['', '', '', ''])[:4],
                             plural=it['iast'].replace('ṃ', 'n').rstrip('?').endswith(('ntu', 'nti')))
        elif pos == 'ind':
            t['role'] = 'ADV'
        elif pos in NOUNS or lem in NAMELIKE:
            t['role'] = CASE.get(morph, 'NOM'); t['head'] = clean(_strip_prep(en)); t['adj'] = pos == 'adj'
            t['sg'] = clean(_sg(e.get('en', en) if e else en))
            t['mr_head'] = clean(e.get('mr', it['mr'])) if e else clean(it['mr'])
        else:                                                  # attested full forms and pronoun forms
            alt = next((x for x in (it.get('_alts') or []) if x.get('pos') == 'v'), None)
            if alt is None and not VERBAL_EN.match(en):
                from .prakrit import analyse as _an
                alt = next((x for x in _an(it['iast']) if x.get('pos') == 'v' and x.get('morph') in ('pp', 'abs')), None)
            participle = bool(alt) and alt.get('morph') in ('pp', 'abs') and \
                bool(re.fullmatch(r'[a-z]+(ed|en|ne|ght|wn|rn|ade|id|ung)', clean(en) or '-'))
            if VERBAL_EN.match(en) or participle:
                t['role'] = 'ABS' if en.startswith('having ') else 'VERB'
                fixed = clean(en)
                past = re.sub(r'^(was |were |has been |had been )', '', fixed)
                t['verb'] = dict(lemma=alt['lemma'] if alt else lem, morph=alt['morph'] if alt else ('abs' if en.startswith('having ') else 'pp'),
                                 caus=('caused' in fixed) or bool(alt and alt.get('causative')),
                                 base=(alt['entry']['en'].split(';')[0] if alt else ''),
                                 pp=re.sub(r'^(was caused to be |were caused to be |caused to be |was |were |having )', '', fixed),
                                 past=past if not past.startswith(('caused', 'been')) else '', fixed_en=fixed, fixed_mr=clean(it['mr']),
                                 mr=(alt['entry']['mr'].split(';') + ['', '', '', ''])[:4] if alt else ['', clean(it['mr']), '', ''], plural=False)
                if t['role'] == 'ABS':
                    t['verb']['past'] = verb_forms().get(t['verb']['lemma'], {}).get('en_past') or {'having come': 'came'}.get(fixed, fixed.replace('having ', ''))
            else:
                m = re.match(r'^(by|of|in|for|from|among) (.*)$', en)
                if m and pos not in ('after_num',):
                    t['role'] = {'by': 'INSTR', 'of': 'GEN', 'in': 'LOC', 'among': 'LOC', 'for': 'DAT', 'from': 'ABL'}[m.group(1)]
                    t['head'] = clean(m.group(2))
                elif pos == 'after_num':
                    t['role'] = 'PART'; t['head'] = clean(en)
                else:
                    t['role'] = 'NOM'; t['head'] = clean(en)
                t['sg'] = _sg(t.get('head', ''))
                t['mr_head'] = clean(it['mr'])
                if alt is not None and alt['cost'] - (it.get('analysis_cost') or 0) < 0.3:
                    t['verb_alt'] = alt
        if pos in ('name', 'name_form') or lem in NAMELIKE or any(lem.startswith(p) for p in ROYAL) or lem in ('piyadasi', 'asoka'):
            t['name'] = True
        if 'consecrated' in en:
            t['role'] = 'PART'; t['head'] = clean(en)
        toks.append(t)
    return toks


# ---------------------------------------------------------------- grouping
_GERUND = re.compile(r'(taviy[ae]|tavy[ae]|taviya|tabb[ae]|niy[ae]|aniy[ae])\??$')   # gerundive: a clause's predicate


def sentence_groups(toks, mode='text'):
    lines = {}
    for t in toks:
        lines.setdefault(t['line'], []).append(t)
    order = sorted(lines)
    groups, cur = [], []
    for k, ln in enumerate(order):
        L = [t for t in lines[ln] if t['role'] != 'SEP']
        seps = [t for t in lines[ln] if t['role'] == 'SEP' and t.get('punct')]
        cur.extend(lines[ln])
        content = [t for t in L if t['role'] not in ('SKIP',)]
        names_only = bool(content) and all(t['role'] in ('UNK', 'GAP') or t.get('name') for t in content) and \
            not any(t['role'] in ('VERB', 'NEG') for t in content)
        ends_clause = bool(content) and (content[-1]['role'] in ('VERB', 'QUOTE') or
                                         any(c in (s.get('punct') or '') for s in seps for c in '।॥') or
                                         (mode == 'text' and bool(_GERUND.search(content[-1].get('iast') or ''))))
        nxt = lines[order[k + 1]] if k + 1 < len(order) else []
        next_crosses = any(t['item'].get('crosses_line') for t in nxt)
        nxt_content = [t for t in nxt if t['role'] not in ('SEP', 'SKIP')]
        nxt_verbless_tail = bool(nxt_content) and k + 2 >= len(order) and not any(t['role'] == 'VERB' for t in nxt_content) and             not all(t['role'] in ('UNK', 'GAP') or t.get('name') for t in nxt_content)
        if (names_only or ends_clause) and not next_crosses and not (ends_clause and nxt_verbless_tail):
            groups.append(cur); cur = []
    if cur:
        groups.append(cur)
    return groups


def split_clauses(group):
    toks = [t for t in group if t['role'] not in ('SEP',) or t.get('punct')]
    out, cur = [], []
    for k, t in enumerate(toks):
        if t['role'] == 'SEP':
            if cur:
                out.append(cur); cur = []
            continue
        cur.append(t)
        nxt = next((g for g in toks[k + 1:] if g['role'] not in ('SEP', 'SKIP')), None)
        if t['role'] == 'VERB':
            if nxt is not None and nxt['role'] in ('QUOTE', 'NEG'):
                continue
            if nxt is not None and nxt['role'] == 'AND':
                continue                                      # 'kālāpita ... ca' : the 'and' belongs here
            ahead = [g for g in toks[k + 1:k + 5] if g['role'] not in ('SEP', 'SKIP')]
            qpos = next((i for i, g in enumerate(ahead) if g['role'] == 'QUOTE'), None)
            if qpos is not None and not any(g['role'] == 'VERB' for g in ahead[:qpos]):
                continue                                      # 'budhe jāte sakyamuni ti': one quoted clause
            out.append(cur); cur = []
        elif t['role'] == 'QUOTE':
            out.append(cur); cur = []
    if cur:
        out.append(cur)
    merged = []
    for c in out:                                             # verbless stragglers after a verb belong to it
        has_v = any(t['role'] == 'VERB' for t in c)
        nouns = [t for t in c if t['role'] not in ('SKIP', 'AND', 'OR')]
        if merged and not has_v and len(nouns) <= 3 and any(t['role'] == 'VERB' for t in merged[-1]) and \
                not any(t['role'] == 'QUOTE' for t in merged[-1]):
            merged[-1] = merged[-1] + c
        else:
            merged.append(c)
    return merged


# ---------------------------------------------------------------- noun phrases
def _np_parts(ts):
    """Merge adjacent tokens of one role into words; a royal title sequence becomes one phrase."""
    lems = [t.get('lemma', '') for t in ts]
    has_royal = any(any(l.startswith(p) for p in ROYAL) for l in lems)
    has_piya = any(l.startswith('piyadas') or l.startswith('priyadas') for l in lems)
    has_king = any(any(l.startswith(p) for p in KING) for l in lems)
    if has_royal or (has_piya and has_king):
        rest = [t for t in ts if not (any(t.get('lemma', '').startswith(p) for p in ROYAL) or t.get('lemma', '').startswith(('piyadas', 'priyadas'))
                                      or any(t.get('lemma', '').startswith(p) for p in KING))]
        if has_piya:
            en = ('King ' if has_king else '') + 'Piyadasi' + (', Beloved of the Gods' if has_royal else '')
            mr = ('देवानांप्रिय ' if has_royal else '') + ('राजा ' if has_king else '') + 'प्रियदर्शी'
        elif has_king:
            en = 'the king, Beloved of the Gods'; mr = 'देवानांप्रिय राजा'
        else:
            en = 'the Beloved of the Gods'; mr = 'देवानांप्रिय'
        return [('royal', en, mr)] + _np_parts(rest) if rest else [('royal', en, mr)]
    out = []
    for t in ts:
        if t['role'] == 'UNK' or t.get('as_name'):
            mrn = _name_mr(t.get('name_dev', t.get('dev', '')))
            mrn += {'INSTR': 'ने', 'GEN': 'चा', 'LOC': 'मध्ये'}.get(t['role'], '')
            out.append(('name', _name_en(t.get('name_iast', t.get('iast', ''))), mrn))
        elif t['role'] in ('AND', 'OR'):
            out.append(('conj', 'and' if t['role'] == 'AND' else 'or', 'आणि' if t['role'] == 'AND' else 'किंवा'))
        elif t['role'] == 'NUM':
            out.append(('num', t['head'], t['mr']))
        else:
            head = t.get('head') or clean(_strip_prep(t['en']))
            kind = 'name' if t.get('name') else ('adj' if t.get('adj') else ('func' if head.lower() in FUNCTION_EN else 'noun'))
            mr = clean(t['mr']) if t['role'] in ('LOC', 'DAT', 'ABL', 'GEN', 'INSTR') else (t.get('mr_head') or clean(t['mr']))
            out.append((kind, head, mr))
    return out


def np_en(ts, article=True):
    parts = _np_parts(ts)
    words = []
    for k, (kind, en, _) in enumerate(parts):
        if words and words[-1] in ('and', 'or') and en in ('and', 'or'):
            continue
        words.append(en)
    s = ' '.join(w for w in words if w).strip(' ,')
    s = re.sub(r'\b(and|or)( \1)+\b', r'\1', s)
    s = re.sub(r'^(?:and|or) ', '', s)              # an enclitic 'ca' glossed into the head ("and a stone pillar")
    if article and s and parts and parts[0][0] in ('noun', 'adj') and not s.lower().startswith(DETERMINERS) \
            and not (parts[0][0] == 'adj' and len(parts) == 1):
        s = 'the ' + s
    if article and parts and parts[0][0] == 'name' and len(parts) > 1 and parts[-1][0] == 'noun':
        names = [p[1] for p in parts if p[0] == 'name']
        if len(names) == 1 and parts[1][0] in ('adj', 'noun') and parts[-1][1] in ('king', 'queen', 'prince'):
            s = names[0] + ', the ' + ' '.join(p[1] for p in parts[1:])
        else:
            s = 'the ' + s
    return s


def np_mr(ts):
    parts = _np_parts(ts)
    s = ' '.join(p[2] for p in parts if p[2])
    return re.sub(r'\b(आणि)( आणि)+', r'\1', s).strip()


# ---------------------------------------------------------------- clause realisation
def _roles(cl, notes, prev_has_name, image=False):
    """Assign unknown words; return ordered role groups [(role, tokens, genitive tokens)]."""
    seq = []
    for k, t in enumerate(cl):
        r = t['role']
        if r in ('VERB', 'NEG', 'SKIP', 'QUOTE', 'SEP'):
            continue
        if r == 'UNK':
            case, stem = _guess_case(t['iast'])
            neighbour_name = any(x.get('name') for x in cl[max(0, k - 1):k + 2] if x is not t)
            known = t['item'].get('known_name')             # a name of the names list: its listed spelling, both modes
            if known:
                t = dict(t, as_name=True, role='NOM', name_iast=t['item']['name_en'], name_dev=t['item']['name_mr'], name=True)
                r = t['role']
            elif (case or neighbour_name) and not image:    # OCR guesses never become names in the translation
                t = dict(t, as_name=True, role=case or 'NOM', name_iast=stem, name_dev=dev_word(stem) if case else t['dev'], name=True)
                notes.add(('name', t['item']['iast']))
                r = t['role']
            else:
                notes.add(('untranslated', t['item']['iast']))
                seq.append(['GAP', [t], None]); continue
        if r == 'GAP':
            if not (seq and seq[-1][0] == 'GAP'):
                seq.append(['GAP', [t], None])
            continue
        if r in ('AND', 'OR'):
            if seq and seq[-1][0] in ('NOM', 'ACC', 'INSTR', 'LOC', 'DAT', 'ABL', 'GEN') and k + 1 < len(cl) and \
                    cl[k + 1]['role'] == seq[-1][0]:
                seq[-1][1].append(t); continue
            seq.append([r, [t], None]); continue
        if r == 'NUM':
            r = 'NOM'
        if seq and seq[-1][0] == r and r in ('NOM', 'ACC', 'INSTR', 'LOC', 'DAT', 'ABL', 'GEN'):
            seq[-1][1].append(t)
        else:
            seq.append([r, [t], None])
    for k in range(len(seq) - 1):                       # genitive attaches to the next noun phrase
        if seq[k][0] == 'GEN':
            nxt = next((m for m in seq[k + 1:] if m[0] in ('NOM', 'ACC', 'INSTR', 'LOC', 'DAT', 'ABL')), None)
            if nxt is not None and nxt[2] is None:
                nxt[2] = seq[k][1]; seq[k][0] = 'USED'
    return [m for m in seq if m[0] != 'USED']


def _np_full_en(m, article=True):
    r, ts, gen = m
    s = np_en(ts, article)
    if gen:
        s += ' of ' + np_en(gen, True)
    return s


def _np_full_mr(m):
    r, ts, gen = m
    s = np_mr(ts)
    if gen:
        g = np_mr(gen)
        s = (g if g.endswith(('चा', 'ची', 'चे', 'च्या')) else _mr_obl(g) + 'चा') + ' ' + s
    return s


def _pp_phrase_en(ts):
    s = ' '.join(t['head'] for t in ts)
    m = re.match(r'having been consecrated (.+) years', s)
    if m:
        return f'when he had been consecrated {m.group(1)} years'
    return s


def realise(cl, notes, ctx, lang):
    verb = next((t for t in reversed(cl) if t['role'] == 'VERB'), None)
    if verb is None:
        alt = next((t for t in cl if t.get('verb_alt') and t['role'] == 'NOM'), None)
        if alt is not None and len([t for t in cl if t['role'] not in ('SKIP',)]) > 1:
            a = alt['verb_alt']
            alt = dict(alt, role='VERB', verb=dict(lemma=a['lemma'], morph=a['morph'], caus=bool(a.get('causative')),
                                                    base=a['entry']['en'].split(';')[0], pp=(a['entry']['en'].split(';') + [''])[1],
                                                    past=verb_forms().get(a['lemma'], {}).get('en_past', ''), mr=(a['entry']['mr'].split(';') + ['', '', '', ''])[:4],
                                                    plural=False))
            cl = [alt if t is not None and t['item'] is alt['item'] else t for t in cl]
            verb = alt
    neg = any(t['role'] == 'NEG' for t in cl)
    seq = _roles(cl, notes, False, image=ctx.get('mode') == 'image')
    subj = [m for m in seq if m[0] == 'NOM']
    agent = [m for m in seq if m[0] == 'INSTR']
    obj = [m for m in seq if m[0] == 'ACC']
    part = [m for m in seq if m[0] == 'PART']
    abss = [t for t in cl if t['role'] == 'ABS']
    advs = [m for m in seq if m[0] == 'ADV']
    pps = [m for m in seq if m[0] in ('LOC', 'DAT', 'ABL', 'GAP', 'INF', 'GEN')]
    conj_lead = [m for m in seq if m[0] in ('AND', 'OR')]
    v = verb['verb'] if verb else None
    vf = verb_forms().get(v['lemma'], {}) if v else {}
    pl = bool(v and v.get('plural')) or any(t.get('plural') for m in subj for t in m[1])
    # recipient of 'give': an instrumental plural after an agent ('dinā ājīvikehi' = given to the Ajivikas)
    recip = []
    if v and v['lemma'] == 'dā' and len(agent) >= 2:
        recip = [agent.pop()]
    # predicate adjectives with 'be' ('sattā sukhitā hontu')
    pred = []
    if subj and v and v['lemma'] in ('hu', 'as') and v['morph'] in ('imp', 'opt', 'imp2p'):
        last = subj[-1][1]
        while len(last) > 1 and last[-1].get('adj') and last[-1].get('lemma') not in ('save', 'sabba', 'sava'):
            pred.insert(0, last.pop())
    universal = neg and any(t.get('lemma') in ('save', 'sabba', 'sava') for m in subj for t in m[1])
    complement = []
    make = bool(v) and (v['lemma'] == 'kal' or v.get('fixed_en', '') in ('was made', 'made'))
    if v and v['morph'] in ('pp',) and subj and (make or all(t.get('adj') or t['role'] in ('AND', 'OR') for m in subj for t in m[1]))             and not any(t.get('name') for m in subj for t in m[1]):
        loc_e = next((m for m in pps if m[0] == 'LOC' and m[1][-1].get('iast', '').endswith('e')), None)
        if loc_e is not None:                     # -e is both nominative and locative in the eastern dialect
            complement = [t for m in subj for t in m[1]]
            pps = [m for m in pps if m is not loc_e]
            subj = [['NOM', [dict(t, role='NOM', head=re.sub(r'^in ', '', t.get('head', '')),
                                  mr_head=re.sub(r'(ा)?त$|मध्ये$', '', clean(t['mr']))) for t in loc_e[1]], loc_e[2]]]
    here = any(t.get('lemma') in HERE for m in advs for t in m[1])
    self_ = any(t.get('lemma') in SELF for m in advs for t in m[1])
    other_adv = [t for m in advs for t in m[1] if t.get('lemma') not in HERE and t.get('lemma') not in SELF]
    if lang == 'en':
        S = ' and '.join(_np_full_en(m) for m in subj)
        A = ' and '.join(_np_full_en(m) for m in agent) or (ctx.get('agent_en') if v and v['morph'] in ('pp',) and ctx.get('agent_en')
                                                             and (subj or obj or abss) else '')
        O = ' and '.join(_np_full_en(m) for m in obj)
        P = ', '.join(_pp_phrase_en(m[1]) for m in part)
        R = ' '.join(('…' if m[0] == 'GAP' else (f'{PREP[m[0]]} ' if m[0] in PREP else '') + _np_full_en(m)) for m in pps if m[0] != 'INF')
        R = R.replace('for ', 'for ', 1)
        ADV = ' '.join(clean(t['en']) for t in other_adv)
        lead = 'and ' if conj_lead and conj_lead[0][0] == 'AND' and cl and cl[0]['role'] == 'AND' else ''
        if agent and A:
            ctx['agent_en'] = 'he' if (A.startswith('King') or A.startswith('the king')) else A
        if not v:
            core = ' '.join(x for x in (S, P, O, ('by ' + A) if A and agent else '', R, ADV) if x)
            return (lead + core).strip()
        m_ = v['morph']; base = v['base'] or 'be'; pp = v['pp'] or base
        past = v.get('past') or vf.get('en_past') or pp
        absv = ' and '.join(x['verb'].get('past') or verb_forms().get(x['verb']['lemma'], {}).get('en_past') or x['verb']['pp'] for x in abss)
        selfw = ' in person' if self_ else ''
        herew = ' here' if here else ''
        rec = (' to ' + _np_full_en(recip[0])) if recip else ''
        if complement:
            comp_en = np_en(complement, article=False)
            if A:
                return (lead + ' '.join(x for x in (A, f'{past} {S} {comp_en}', R) if x)).strip()
            return (lead + ' '.join(x for x in (S, f"{'were' if pl else 'was'} {pp} {comp_en}", R) if x)).strip()
        if m_ in ('pp', 'aor') and A and v['lemma'] not in ('jāy',):
            if v['caus']:
                vp = f"had {S or O or 'it'} {pp}" if (S or O) else f'had it {pp}'
            else:
                vp = f'{past} {S}'.strip() if S else past
            if neg:
                vp = 'did not ' + (base + (' ' + S if S else '') if not v['caus'] else vp)
            if absv:
                vp = f'{absv}{selfw} and {vp}'; selfw = ''
            subj_part = A + (f', {P},' if P else '')
            return (lead + ' '.join(x for x in (subj_part, vp + selfw + rec + herew, R, ADV) if x)).strip()
        if m_ in ('pp', 'aor'):
            if v['lemma'] == 'jāy' or v.get('fixed_en', '').startswith('was born'):
                vp = 'were born' if pl else 'was born'
            elif v.get('fixed_en') and not v['base']:
                vp = v['fixed_en']
            elif v['caus']:
                vp = ('were' if pl else 'was') + f' caused to be {pp}'
            else:
                vp = ('were' if pl else 'was') + f' {pp}'
            if neg:
                vp = re.sub(r'^(was|were) ', r'\1 not ', vp)
            subj_np = S or O
            if here and v['lemma'] == 'jāy':
                return (lead + f'here {subj_np} {vp}' + (' ' + R if R else '')).strip()
            return (lead + ' '.join(x for x in (subj_np, vp + selfw + rec + herew, R, ADV) if x)).strip()
        if m_ == 'ger':
            if universal:
                noun = ' '.join(t.get('sg') or t.get('head') for m in subj for t in m[1] if t.get('lemma') not in ('save', 'sabba', 'sava'))
                return (lead + ' '.join(x for x in (f'no {noun or "one"} should be {pp}', O, R) if x)).strip()
            return (lead + ' '.join(x for x in (S or O, f"should{' not' if neg else ''} be {pp}", R) if x)).strip()
        if m_ in ('imp', 'opt', 'imp2p'):
            if v['lemma'] in ('hu', 'as'):
                p_ = ' '.join(t.get('head', '') for t in pred)
                return (lead + ' '.join(x for x in (f'may {S or "it"}', 'not' if neg else '', f'be {p_}'.strip(), R) if x)).strip()
            return (lead + ' '.join(x for x in (f'may {S or "they"}', 'not' if neg else '', base, O, R) if x)).strip()
        if m_ == 'fut':
            return (lead + ' '.join(x for x in (S or A or 'it', f"will{' not' if neg else ''} {base}", O, R) if x)).strip()
        if m_ in ('pres', 'pres1', 'pres1p', 'pass'):
            if m_ == 'pass':
                vp = f"{'are' if pl else 'is'}{' not' if neg else ''} {pp}"
            elif m_.startswith('pres1'):
                vp = f"{'do not ' if neg else ''}{base}"; S = S or 'I'
            else:
                from .prakrit import _en_3s
                vp = (f"do{'es' if not pl else ''} not {base}") if neg else (base if pl else _en_3s(base))
            thus = ' thus' if any(t.get('lemma') in ('hevaṃ', 'evaṃ') for t in other_adv) else ''
            ADV2 = ' '.join(clean(t['en']) for t in other_adv if t.get('lemma') not in ('hevaṃ', 'evaṃ'))
            return (lead + ' '.join(x for x in (S or A or 'he', vp + thus + herew, O, R, ADV2) if x)).strip()
        if m_ == 'inf':
            return (lead + ' '.join(x for x in (S, f'to {base}', O, R) if x)).strip()
        return (lead + ' '.join(x for x in (S or A, v.get('fixed_en') or base, O, R) if x)).strip()
    # ---------------- Marathi (subject-object-verb, as in the source)
    S = ' आणि '.join(_np_full_mr(m) for m in subj)
    A = ' '.join(_np_full_mr(m) for m in agent)
    if A and not A.endswith(('ने', 'नी', 'याने')):
        A = A + ' याने' if A.endswith(('प्रियदर्शी', 'राजा')) else A
    O = ' '.join(_np_full_mr(m) for m in obj)
    P = ' '.join(t.get('mr_head', t['mr']) for m in part for t in m[1])
    R = ' '.join(('…' if m[0] == 'GAP' else _np_full_mr(m)) for m in pps)
    ADV = ' '.join(clean(t['mr']) for m in advs for t in m[1] if t.get('lemma') not in ('hevaṃ', 'evaṃ'))
    lead = 'आणि ' if conj_lead and cl and cl[0]['role'] == 'AND' else ''
    if not v:
        return (lead + ' '.join(x for x in (A, P, S, O, R, ADV) if x)).strip()
    m_ = v['morph']; mrv = v['mr']
    absm = ' '.join(clean(x['item']['mr']) for x in abss)
    rec = (_mr_obl(_np_full_mr(recip[0]).replace('नी', '').strip()) + 'ना') if recip else ''
    if m_ in ('pp', 'aor'):
        if v.get('fixed_mr') and not vf:
            vp = v['fixed_mr']
        else:
            vp = (vf.get('mr_caus_past') if v['caus'] and vf.get('mr_caus_past') else vf.get('mr_past')) or mrv[1] or v.get('fixed_mr', '')
        if neg:
            vp += ' नाही'
        if complement:
            S = S + ' ' + np_mr(complement)
        if A and (S or O):
            if O:
                O, vp = _agree_mr(O, vp)
            else:
                S, vp = _agree_mr(S, vp)
        elif S:
            S, vp = _agree_mr(S, vp)
        return (lead + ' '.join(x for x in (A, P, ADV, S, O, rec, R, absm, vp) if x)).strip()
    if m_ == 'ger':
        if universal:
            noun = ' '.join(t.get('mr_head', t['mr']) for m in subj for t in m[1] if t.get('lemma') not in ('save', 'sabba', 'sava'))
            return (lead + ' '.join(x for x in (f'कोणत्याही {_mr_obl(noun)}ला' if noun else 'कोणालाही', O, R, vf.get('mr_should_not') or (mrv[2] + ' नये')) if x)).strip()
        vp = (vf.get('mr_should_not') if neg else vf.get('mr_should')) or (mrv[2] + (' नये' if neg else ''))
        return (lead + ' '.join(x for x in (S, O, R, vp) if x)).strip()
    if m_ in ('imp', 'opt', 'imp2p'):
        if v['lemma'] in ('hu', 'as'):
            p_ = ' '.join(t.get('mr_head', t['mr']) for t in pred)
            vp = (vf.get('mr_may_pl') if pl else vf.get('mr_may_sg')) or 'होवो'
            return (lead + ' '.join(x for x in (S, R, p_, ('न ' if neg else '') + vp) if x)).strip()
        vp = vf.get('mr_should_not') if neg else ((vf.get('mr_may_pl') if pl else vf.get('mr_may_sg')) or mrv[2])
        return (lead + ' '.join(x for x in (S, O, R, vp) if x)).strip()
    thus = 'असे ' if any(t.get('lemma') in ('hevaṃ', 'evaṃ') for m in advs for t in m[1]) else ''
    vp = mrv[0] if m_.startswith('pres') or m_ == 'fut' else (v.get('fixed_mr') or mrv[0])
    if m_ == 'pass':
        vp = vf.get('mr_past') or mrv[1]
    if neg:
        vp += ' नाही'
    return (lead + ' '.join(x for x in (A, S, O, R, ADV, thus + vp) if x)).strip()


def _fix(s):
    s = re.sub(r'\s+', ' ', s).strip()
    s = re.sub(r'Beloved of the Gods (?=[a-z])', 'Beloved of the Gods, ', s)
    s = re.sub(r'(the|a|an) ', r'', s)
    s = re.sub(r'\s+([,.;:।])', r'\1', s)
    s = re.sub(r'(…[\s,]*)+', '… ', s).strip()
    s = re.sub(r',\s*,', ',', s)
    s = re.sub(r'\b(and|or)( (and|or))+\b', r'\1', s)
    s = re.sub(r'(आणि)( आणि)+', r'\1', s)
    s = s.replace(', ,', ',').strip(' ,')
    return s


def _cap(s):
    return s[:1].upper() + s[1:] if s else s


def compose(items, mode='text'):
    """Returns dict(english_lines, marathi_lines, notes, line_spans)."""
    toks = make_toks(items)
    notes = set()
    en_lines, mr_lines, spans = [], [], []
    partial = set()                               # indices of output lines that are word lists, not sentences
    ctx = {'mode': mode}                          # the agent of an earlier sentence ('he') carries over
    for g in sentence_groups(toks, mode):
        content = [t for t in g if t['role'] not in ('SEP', 'SKIP')]
        if not content:
            continue
        lines = sorted({t['line'] for t in g})
        if mode == 'image' and not any(t['role'] not in ('UNK', 'GAP', 'SKIP', 'AND', 'OR') or t.get('name') for t in content):
            continue                              # an unreadable OCR line has no translation; it stays in the Reading
        if all(t['role'] in ('UNK', 'GAP') or t.get('name') for t in content):
            img = mode == 'image'                 # OCR guesses never become names in the translation (Image mode)

            def _unk(t, lang):                    # a name of the names list keeps its listed spelling (both modes)
                it = t['item']
                if it.get('known_name'):
                    return it['name_en'] if lang == 'en' else it['name_mr']
                if img:
                    return '…'
                return _name_en(t['iast']) if lang == 'en' else _name_mr(t['dev'])
            en = ' '.join(_unk(t, 'en') if t['role'] == 'UNK' else ('…' if t['role'] == 'GAP' else clean(t['en'])) for t in content)
            mr = ' '.join(_unk(t, 'mr') if t['role'] == 'UNK' else ('…' if t['role'] == 'GAP' else clean(t['mr'])) for t in content)
            for t in content:
                if t['role'] == 'UNK' and not t['item'].get('known_name'):
                    notes.add(('untranslated' if img else 'name', t['iast']))
            en_lines.append(_fix(en)); mr_lines.append(_fix(mr)); spans.append(lines); continue
        ens, mrs = [], []
        broken = False
        for cl in split_clauses(g):
            if not [t for t in cl if t['role'] not in ('SKIP', 'AND', 'OR')]:
                continue
            quote = any(t['role'] == 'QUOTE' for t in cl)
            if mode == 'image' and any(t['role'] in ('UNK', 'GAP') for t in cl):
                # partly read OCR clause: supported glosses in source order, … for unread parts; no roles inferred
                frag = [t for t in cl if t['role'] not in ('SKIP', 'SEP', 'QUOTE')]
                for t in frag:
                    if t['role'] == 'UNK':
                        notes.add(('untranslated', t['item']['iast']))
                e = _fix(' '.join('…' if t['role'] in ('UNK', 'GAP') else clean(t['en']) for t in frag))
                m = _fix(' '.join('…' if t['role'] in ('UNK', 'GAP') else clean(t['mr']) for t in frag))
                if re.search(r'[A-Za-z]{3,}', re.sub(r'\b(the|and|or|a|an|of|by|in|for|from)\b', '', e)):
                    ens.append(e); mrs.append(m)
                continue
            e = _fix(realise(cl, notes, ctx, 'en')); m = _fix(realise(cl, notes, dict(ctx), 'mr'))
            if not e.strip(' …') and not m.strip(' …'):
                continue
            if _not_a_sentence(cl, e):
                broken = True                     # the group is rendered as a word list below
            if mode == 'image' and not re.search(r'[A-Za-z]{3,}', re.sub(r'(the|and|or|a|an|of|by|in|for|from)', '', e)):
                continue                          # nothing but function words / placeholders left from an OCR line
            if quote and ens:
                ens[-1] += ', because ' + e; mrs[-1] += ', कारण ' + m
                continue
            if e.startswith('and ') and ens:
                ens[-1] += ', ' + e; mrs[-1] += ' ' + m
                continue
            ens.append(e); mrs.append(m)
        if broken:
            # some clause of this group has no supported sentence shape: the whole group lists its word meanings in
            # source order, labelled as such, instead of presenting a word-by-word gloss as a sentence
            partial.add(len(en_lines))
            en_lines.append(_word_list(g, 'en')); mr_lines.append(_word_list(g, 'mr')); spans.append(lines)
            continue
        if not ens:
            continue
        en_lines.append(' '.join(_cap(x).rstrip('.') + ('' if x.rstrip('.').endswith('…') else '.') for x in ens))
        mr_lines.append(' '.join(x.rstrip('।') + ('' if x.rstrip('।').endswith('…') else '।') for x in mrs))
        spans.append(lines)
    note_list = []
    names = sorted({w for k, w in notes if k == 'name'})
    unt = sorted({w for k, w in notes if k == 'untranslated'})
    if names:
        note_list.append('Read as names (not in the vocabulary): ' + ', '.join(names) + '.')
    if unt:
        note_list.append('Not translated, no supported meaning (shown as … in the translation): ' + ', '.join(unt) + '.')
    if partial:
        note_list.append('Word meanings only (no supported sentence for that part): translation line'
                         + ('s ' if len(partial) > 1 else ' ') + ', '.join(str(i + 1) for i in sorted(partial)) + '.')
    return dict(english_lines=en_lines, marathi_lines=mr_lines, notes=note_list, line_spans=spans, partial_lines=sorted(partial))


_BROKEN_EN = re.compile(r'\b(should|must|may|is|are|was|were|be) (not )?(be )?(should|must|may|is|are|was|were)\b|\b(\w+) \5\b')


def _not_a_sentence(cl, en):
    """A clause whose English is not a sentence: no verb while three or more content words were read, or two verb
    phrases collided (\"should not be should be done\")."""
    content = [t for t in cl if t['role'] not in ('SKIP', 'SEP', 'QUOTE', 'AND', 'OR')]
    if _BROKEN_EN.search(en):
        return True
    if all(t['role'] in ('UNK', 'GAP') or t.get('name') for t in content):
        return False                              # names / unread signs only: handled as a name line
    unread = [t for t in content if t['role'] in ('UNK', 'GAP') and not t['item'].get('known_name')]
    if len(content) >= 3 and len(unread) * 3 >= len(content):
        return True                               # a third or more of the words have no supported meaning
    has_v = any(t['role'] in ('VERB', 'ABS') or t.get('verb_alt') for t in cl)
    return not has_v and len(content) >= 3


def _word_list(cl, lang):
    out = []
    for t in cl:
        if t['role'] in ('SEP', 'QUOTE'):
            continue
        it = t['item']
        if t['role'] == 'UNK':
            if it.get('known_name'):
                out.append(it['name_en'] if lang == 'en' else it['name_mr'])
            else:
                out.append(f"‹{t['iast']}›" if lang == 'en' else f"‹{t['dev']}›")
        elif t['role'] == 'GAP':
            out.append('…')
        else:
            out.append(clean(t['en'] if lang == 'en' else t['mr']) or '…')
    return ('Word meanings: ' if lang == 'en' else 'शब्दार्थ: ') + ' · '.join(x for x in out if x)
