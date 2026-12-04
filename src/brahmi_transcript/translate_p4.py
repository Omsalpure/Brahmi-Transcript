"""Shared translation module: tokens (from Text mode or from OCR) -> English and Marathi.

Engine 'offline' (default, always available, tested):
  * Source-language check: the reading is segmented against an Ashokan Prakrit lexicon
    (data/ashokan_lexicon.csv). If too little of it is covered, the text is reported as not recognised as Ashokan
    Prakrit instead of producing a translation.
  * Segmentation: dynamic programming over aksharas with tolerant keys (script.aks_key). For OCR input each akshara
    carries the CNN's top-3 alternatives; a lexicon word may use a lower-ranked alternative (penalised, flagged '(?)')
    but only for words of 3+ aksharas and at most one substitution per 3 aksharas. Illegible positions are never
    matched or filled: they stay as [illegible] in both languages.
  * Composition: phrase/word glosses in source order; number words combine with "...vasābhisitena" templates
    ("having been consecrated {n} years"); unknown stretches are shown as [untranslated: <transliteration>].
    This is a literal, gloss-based translation; names and numbers are carried through from the lexicon entries.
No online service is used: no API keys or network access are needed (none were configured on the build machine).
"""
import csv, math, re
from functools import lru_cache

from . import paths
from .script import split_iast, aks_key, iast_display, brahmi_display

MIN_COVERAGE_TEXT = 0.50     # Text mode: share of aksharas covered by lexicon words of 2+ aksharas
MIN_COVERAGE_IMAGE = 0.20    # Image mode: lower bar, because OCR gaps are expected; gaps are marked, not filled
MIN_WORD_AKSHARAS_IMAGE = 3  # Image mode: 1-2 akshara words (ca, pi, me, dāna ...) match OCR noise too easily -> not used
UNKNOWN_COST = 2.0
GAP_COST = 0.5
SUB_COST = 0.7


class TranslationError(Exception):
    """User-facing translation failure."""


class UnsupportedSource(TranslationError):
    pass


LEXICON_FILES = (paths.LEXICON, paths.LEXICON.with_name('ashokan_lexicon_p4.csv'))


@lru_cache(maxsize=1)
def load_lexicon():
    entries = []
    rows = []
    for path in LEXICON_FILES:
        if path.exists():
            with open(path, encoding='utf-8-sig') as f:
                rows += list(csv.DictReader(f))
    if True:
        for r in rows:
            aks = [a for w in r['form'].split() for a in split_iast(w)]
            r['keys'] = tuple(aks_key(a) for a in aks)
            r['n'] = len(aks)
            r['num'] = int(r['num']) if r['num'] else None
            entries.append(r)
    by_first = {}
    for e in entries:
        by_first.setdefault(e['keys'][0], []).append(e)
    return entries, by_first


def entry_cost(n):
    return {1: 1.6, 2: 1.2}.get(n, 1.0)


def units_from_tokens(tokens):
    """Drop spaces (word division in inscriptions is editorial or visual); keep aksharas and gaps."""
    return [t for t in tokens if t['kind'] in ('aks', 'gap')]


def segment(units, ocr):
    entries, by_first = load_lexicon()
    n = len(units)
    INF = float('inf')
    best = [INF] * (n + 1); back = [None] * (n + 1); best[0] = 0.0
    keysets = []
    for u in units:
        if u['kind'] != 'aks':
            keysets.append({}); continue
        ks = {}
        for r, (iast, p) in enumerate(u['alts'][:3] if ocr else u['alts'][:1]):
            if r > 0 and p < 0.05:
                continue
            k = aks_key(iast)
            if k not in ks:
                ks[k] = (r, p, iast)
        keysets.append(ks)
    for i in range(n):
        if best[i] == INF:
            continue
        u = units[i]
        c = best[i] + (GAP_COST if u['kind'] == 'gap' else UNKNOWN_COST)
        if c < best[i + 1]:
            best[i + 1] = c; back[i + 1] = (i, None, None)
        if u['kind'] != 'aks':
            continue
        cands = set()
        for k in keysets[i]:
            for e in by_first.get(k, []):
                cands.add(id(e))
        for e in (e for e in entries if id(e) in cands):
            L = e['n']
            if i + L > n or (ocr and L < MIN_WORD_AKSHARAS_IMAGE):
                continue
            subs, pen, used = 0, 0.0, []
            ok = True
            for j in range(L):
                ks = keysets[i + j]
                hit = ks.get(e['keys'][j])
                if hit is None:
                    ok = False; break
                r, p, iast = hit
                if r > 0:
                    subs += 1; pen += SUB_COST + 0.15 * -math.log(max(p, 1e-6))
                used.append(hit)
            if not ok or (subs and (L < 3 or subs > L // 3)):
                continue
            c = best[i] + entry_cost(L) + pen
            if c < best[i + L]:
                best[i + L] = c; back[i + L] = (i, e, used)
    segs, i = [], n
    while i > 0:
        j, e, used = back[i]
        segs.append((j, i, e, used)); i = j
    return list(reversed(segs))


def translate_tokens(tokens, mode='text'):
    """Offline engine. Returns dict(english, marathi, coverage, segments, reading_iast, notes, engine)."""
    units = units_from_tokens(tokens)
    ocr = mode == 'image'
    n_aks = sum(u['kind'] == 'aks' for u in units)
    if n_aks == 0:
        raise TranslationError('There is no readable Brahmi text to translate.')
    segs = segment(units, ocr)
    covered = sum(e['n'] for _, _, e, _ in segs if e is not None and e['n'] >= 2)
    coverage = covered / n_aks
    need = MIN_COVERAGE_IMAGE if ocr else MIN_COVERAGE_TEXT
    warning = None
    if ocr and 0 < covered and coverage < need:
        # Image mode: the source language is known to be the target (Ashokan inscriptions), so low coverage means
        # OCR failure, not another language. Translate only the matched words and say how little that is.
        warning = (f'Only {coverage:.0%} of the recovered text could be matched to known words. The translation below '
                   f'covers just those parts; the rest of the inscription is marked as unread.')
    elif coverage < need:
        raise UnsupportedSource(
            f'Only {coverage:.0%} of the {"recovered reading" if ocr else "text"} matches known Ashokan Prakrit words '
            f'(at least {need:.0%} is needed). It was not translated, to avoid inventing a meaning. '
            + ('The OCR reading is shown so it can be checked.' if ocr else
               'Check that the text is Ashokan Prakrit in Brahmi script (other languages are not supported yet).'))

    # build output chunks
    chunks = []   # dict(type, en, mr, uncertain, iast)
    for j, i, e, used in segs:
        span = units[j:i]
        if e is None:
            u = span[0]
            if u['kind'] == 'gap':
                if chunks and chunks[-1]['type'] == 'gap':
                    chunks[-1]['count'] += 1
                else:
                    chunks.append(dict(type='gap', count=1))
            else:
                a = u['alts'][0][0] + ('?' if 'uncertain' in u.get('flags', ()) else '')
                if chunks and chunks[-1]['type'] == 'unknown':
                    chunks[-1]['iast'] += a; chunks[-1]['count'] += 1
                else:
                    chunks.append(dict(type='unknown', iast=a, count=1))
            continue
        unc = any(h[0] > 0 for h in used) or any('uncertain' in u.get('flags', ()) for u in span)
        read = ''.join(h[2] for h in used)
        chunks.append(dict(type=e['kind'], en=e['en'], mr=e['mr'], num=e['num'], uncertain=unc, iast=read,
                           form=e['form'], substituted=sum(h[0] > 0 for h in used)))
    # number templates
    out = []
    for c in chunks:
        if c['type'] == 'after_num':
            prev = out[-1] if out else None
            if prev and prev['type'] == 'num':
                out.pop()
                c = dict(c, en=c['en'].replace('{n}', prev['en']), mr=c['mr'].replace('{n}', prev['mr']),
                         uncertain=c['uncertain'] or prev['uncertain'], iast=prev['iast'] + c['iast'])
            else:
                c = dict(c, en=c['en'].replace('{n}', '[number not read]'), mr=c['mr'].replace('{n}', '[संख्या वाचता आली नाही]'))
        out.append(c)

    # enclitic 'ca' ("and") follows the word it joins: move it in front of that word (both languages)
    moved = []
    for c in out:
        if c['type'] == 'particle' and c['en'] == 'and' and moved and moved[-1]['type'] not in ('gap',):
            moved.insert(len(moved) - 1, c)
        else:
            moved.append(c)
    out[:] = moved

    def render(lang):
        parts = []
        seq = list(out)
        if lang == 'en':     # English: genitive "of X" goes after the head noun of the next chunk ("the stupa of X ...")
            k = 0
            while k < len(seq) - 1:
                c, d = seq[k], seq[k + 1]
                if c.get('en', '').startswith('of ') and d.get('en') and re.match(r'^the \w+', d['en']):
                    m = re.match(r'^(the \w+)(.*)$', d['en'])
                    seq[k:k + 2] = [dict(d, en=m.group(1) + ' ' + c['en'] + m.group(2), uncertain=c['uncertain'] or d['uncertain'])]
                k += 1
        if ocr:              # one marker per unread stretch: merge neighbouring gaps and unmatched signs
            merged = []
            for c in seq:
                if c['type'] in ('gap', 'unknown') and merged and merged[-1]['type'] == 'unread':
                    merged[-1]['count'] += c.get('count', 1)
                elif c['type'] in ('gap', 'unknown'):
                    merged.append(dict(type='unread', count=c.get('count', 1)))
                else:
                    merged.append(c)
            seq = merged
        for c in seq:
            if c['type'] == 'unread':
                k = c['count']
                parts.append(f'[unread: {k} sign{"s" if k != 1 else ""}]' if lang == 'en' else f'[{k} अक्षरे वाचता आली नाहीत]')
                continue
            if c['type'] == 'gap':
                parts.append('[illegible]' if lang == 'en' else '[अवाचनीय]')
                if c['count'] > 1:
                    parts[-1] = parts[-1][:-1] + f' ×{c["count"]}]'
            elif c['type'] == 'unknown':
                if ocr:          # OCR stretch that matched no word: report its size, not garbled letters
                    k = len(re.findall(r'[^?]+?\??(?=[^?]|$)', c['iast'])) if c['iast'] else 0
                    k = c.get('count', k)
                    parts.append(f'[unread: {k} sign{"s" if k != 1 else ""}]' if lang == 'en' else f'[न वाचलेली {k} अक्षरे]')
                else:
                    parts.append(f'[untranslated: {c["iast"]}]' if lang == 'en' else f'[अनुवाद नाही: {c["iast"]}]')
            else:
                t = c[lang]
                if c['uncertain']:
                    t += ' (?)'
                if c['type'] == 'after_num' and lang == 'en':
                    t += ','
                parts.append(t)
        s = ' '.join(p for p in parts if p).strip()
        s = re.sub(r'\s+,', ',', s); s = re.sub(r',(\s*,)+', ',', s).strip(' ,')
        if not s:
            return s
        s = s[0].upper() + s[1:]
        return s + ('.' if lang == 'en' else '।')

    notes = [warning] if warning else []
    if any(c['type'] == 'gap' for c in out):
        notes.append('Parts of the inscription could not be read; they are marked [illegible] and were not filled in.')
    if any(c['type'] == 'unknown' for c in out):
        notes.append('Signs that match no known word are shown as [unread: N signs] and were not guessed.' if ocr else
                     'Words not in the lexicon are shown as [untranslated: …] in transliteration and were not guessed.')
    if any(c.get('uncertain') for c in out):
        notes.append('(?) marks words read from uncertain glyphs or from a lower-ranked OCR alternative.')
    names = [c['en'] for c in out if c['type'] == 'name']
    nums = [c['en'] for c in out if c['type'] in ('num',)] + [c['en'] for c in out if c['type'] == 'after_num']
    reading = []
    for j, i, e, used in segs:
        if e is None:
            u = units[j]
            reading.append('[…]' if u['kind'] == 'gap' else u['alts'][0][0])
        else:
            reading.append(''.join(h[2] for h in used))
    return dict(engine='offline lexicon (Ashokan Prakrit, v1)', english=render('en'), marathi=render('mr'),
                coverage=round(coverage, 3), n_aksharas=n_aks, warning=warning,
                segments=[{k: v for k, v in c.items()} for c in out], names=names, numbers=nums,
                reading_iast=' '.join(reading), raw_iast=iast_display(tokens), raw_brahmi=brahmi_display(tokens),
                notes=notes, marathi_status='draft glosses, pending review by a Marathi/Prakrit reviewer')
