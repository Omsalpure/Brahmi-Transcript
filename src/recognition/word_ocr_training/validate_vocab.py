"""Validate data/dhamma_lipi_words.csv and run every entry through the production Text lookup.

    .venv\\Scripts\\python.exe -I -X utf8 src\\recognition\\word_ocr_training\\validate_vocab.py [--out results/phase7/vocab_validation.json]

Checks: exactly 3,000 rows; unique entry IDs and spellings; required fields; spelling validity (only Brahmi-block
characters, every character part of an akshara, no orphan signs, no spaces); Devanagari round trip for Marathi rows;
lookup ambiguity (two headwords sharing an exact key = error; different words sharing a loose or vowel-length variant key =
listed, the exact spelling finds each); homographs (several senses in one row); photo-mode label support.
Checks against the SOURCES (data_p7), not against the row itself:
  * every alt form must share an English head word with its headword in the sources (a folded different word is an error);
  * every fold in vocab_selection_report.json whose headword is in the list must be reachable (the form is an alt form
    of that row), and no eligible form may have been folded under a headword of a worse tier;
  * text_response() on every spelling and alt form must return its row, and that row's meaning must be one the sources
    give for the typed spelling (so a form that reaches another word's meaning fails);
  * a source word NOT in the list must not come back as an exact 'found' match carrying a meaning the sources never
    give it (an unlisted word sharing a loose key with a listed different word, परवा -> पर्वा 'care');
  * a row labelled fully 'cross-checked' must have every shown sense in a translation table of that word; a
    translation-table row's senses must come from tables of its part of speech;
  * a Wiktionary roman reading must spell the same letters as the word (vocab_select.roman_skeleton).
The two full names must come back as names.
"""
import sys, csv, json, re, argparse, collections, unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'src')); sys.path.insert(0, str(ROOT / 'src' / 'recognition' / 'word_ocr_training'))
from brahmi_transcript.script import brahmi_to_tokens, devanagari_to_brahmi        # noqa: E402
from dhamma_lipi.vocab import Vocabulary, exact_key, loose_key, variant_key, SENSE_SEP   # noqa: E402
import dhamma_lipi.vocab as _vocab                                                   # noqa: E402
_NASAL_RE = getattr(_vocab, '_NASAL_RE', re.compile('(?!)'))     # lookup's nasal+virama = anusvara rule (private)
from dhamma_lipi.respond import text_response, entry_item                           # noqa: E402
from vocab_select import roman_skeleton, mr_roman_fallback, EN_POS                   # noqa: E402
from vocab_score import head                                                        # noqa: E402

D = ROOT / 'datasets/word_ocr'

REQUIRED = ['entry_id', 'dhamma_lipi', 'roman', 'source_language', 'english', 'marathi', 'category', 'status', 'source_reference',
            'review_status']


def _head(sense, pos=''):
    return head(re.sub(r'^\(Ashokan Prakrit\)\s*', '', sense), pos).lower()


def source_meanings():
    """-> (heads, bpos): brahmi spelling -> English head words any source gives it (Marathi entries, translation tables,
    Prakrit glossary), and Devanagari word -> {(translation-table head, pos)}."""
    heads, bpos = collections.defaultdict(set), collections.defaultdict(set)
    for l in open(D / 'vocab_candidates_marathi.jsonl', encoding='utf-8'):
        r = json.loads(l)
        heads[r['brahmi']] |= {_head(s['en'], s['pos']) for s in r['senses']}
    for l in open(D / 'wiktionary_en_mr_translations.jsonl', encoding='utf-8'):
        e = json.loads(l)
        for t in e['tr']:
            w = (t.get('w') or '').strip()
            if w and ' ' not in w:
                heads[devanagari_to_brahmi(w)].add(e['word'].lower()); bpos[w].add((e['word'].lower(), EN_POS.get(e.get('pos'), 'other')))
    for l in open(D / 'vocab_candidates_prakrit.jsonl', encoding='utf-8'):
        h = json.loads(l)
        heads[h['brahmi']].add(_head(re.sub(r'\([^)]*\)', '', h['en'].split('|')[0]).strip()))
    return heads, bpos


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--out', default=str(ROOT / 'results' / 'word_ocr_training' / 'vocab_validation.json'))
    a = ap.parse_args(); Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    rows = list(csv.DictReader(open(ROOT / 'data' / 'dhamma_lipi_words.csv', encoding='utf-8')))
    errs = collections.defaultdict(list); info = {}
    info['rows'] = len(rows)
    if len(rows) != 3000:
        errs['count'].append(len(rows))
    for k, c in collections.Counter(r['entry_id'] for r in rows).items():
        if c > 1:
            errs['duplicate_id'].append(k)
    for k, c in collections.Counter(exact_key(r['dhamma_lipi']) for r in rows).items():
        if c > 1:
            errs['duplicate_spelling'].append(k)
    lk = collections.defaultdict(list); vk = collections.defaultdict(list)
    for r in rows:
        for f in [r['dhamma_lipi']] + [x for x in r['alt_forms'].split(';') if x]:
            lk[loose_key(f)].append(r['entry_id']); vk[variant_key(f)].append(r['entry_id'])
    # a loose key shared by two rows is allowed only for different words (वर्ण / व्रण): exact lookup tells them apart and
    # an inexact spelling is reported as ambiguous. Same-meaning rows sharing one should have been folded (listed).
    SRC, BPOS = source_meanings()
    by_id = {r['entry_id']: r for r in rows}

    def row_heads(r):
        return {_head(s, r['pos']) for s in r['english'].split(SENSE_SEP)} | SRC.get(r['dhamma_lipi'], set())
    info['loose_key_shared'] = [sorted(set(v)) for v in lk.values() if len(set(v)) > 1]
    info['loose_key_shared_same_meaning'] = [ids for ids in info['loose_key_shared']
                                             if set.intersection(*[row_heads(by_id[i]) for i in ids])]
    info['variant_key_shared'] = [sorted(set(v)) for v in vk.values() if len(set(v)) > 1]
    # alt forms: same word (a shared English head word in the sources), never another word with its own meaning
    for r in rows:
        for f in [x for x in r['alt_forms'].split(';') if x]:
            if not SRC.get(f, set()) & row_heads(r):
                errs['alt_form_meaning_mismatch'].append(f"{r['entry_id']} {r['devanagari']} <- {f}")
    # folds recorded by vocab_select: reachable when the headword is listed; never under a worse-tier headword
    rep_path = D / 'vocab_selection_report.json'
    sel = json.loads(rep_path.read_text(encoding='utf-8')) if rep_path.exists() else {}
    if 'folds' not in sel:
        errs['selection_report_without_folds'].append(str(rep_path))
    head_of = {r['dhamma_lipi']: r for r in rows}
    for f in sel.get('folds', []):
        hw = head_of.get(f['final_headword_brahmi'])
        if f['chosen'] != (hw is not None):
            errs['fold_report_inconsistent'].append(f"{f['form']} -> {f['final_headword']}")
        if hw is not None and f['form_brahmi'] not in hw['alt_forms'].split(';'):
            errs['folded_form_not_reachable'].append(f"{f['form']} -> {f['final_headword']}")
        if f['form_eligible'] and f['form_tier'] < f['head_tier']:
            errs['fold_under_worse_tier'].append(f"{f['form']} (tier {f['form_tier']}) -> {f['headword']} (tier {f['head_tier']})")
    info['folds'] = dict(collections.Counter(f"{f['kind']}: {'listed' if f['chosen'] else 'headword not chosen'}"
                                             for f in sel.get('folds', [])))
    from dhamma_lipi.word_ocr import word_factors
    photo_unsupported = []
    for r in rows:
        for f in REQUIRED:
            if not (r.get(f) or '').strip():
                errs['missing_' + f].append(r['entry_id'])
        b = r['dhamma_lipi']
        if b != unicodedata.normalize('NFC', b) or re.search(r'\s', b) or any(not (0x11000 <= ord(c) <= 0x1107F) for c in b):
            errs['invalid_characters'].append(r['entry_id'])
        toks = brahmi_to_tokens(b)
        if any(t['kind'] != 'aks' for t in toks) or any(t.get('flags') & {'orphan_sign', 'dead'} for t in toks if t['kind'] == 'aks'):
            errs['invalid_akshara_structure'].append(r['entry_id'])
        if r['source_language'].startswith('Marathi') and devanagari_to_brahmi(r['devanagari']) != b:
            errs['devanagari_round_trip'].append(r['entry_id'])
        if word_factors(b) is None:
            photo_unsupported.append(r['entry_id'])
        if r.get('roman_source') == 'Wiktionary' and roman_skeleton(r['roman']) != roman_skeleton(mr_roman_fallback(r['devanagari'])):
            errs['roman_spelling_mismatch'].append(f"{r['entry_id']} {r['devanagari']} '{r['roman']}'")
        senses = [s for s in r['english'].split(SENSE_SEP) if not s.startswith('(Ashokan Prakrit)')]
        if r['review_status'].startswith('English: cross-checked') and \
                not all(_head(s, r['pos']) in {h for h, _ in BPOS.get(r['devanagari'], ())} for s in senses):
            errs['cross_checked_label_unsupported'].append(f"{r['entry_id']} {r['devanagari']}")
        if 'translation table' in r['review_status'] and not all((_head(s, r['pos']), r['pos']) in BPOS.get(r['devanagari'], ())
                                                                 for s in senses):
            errs['translation_pos_mismatch'].append(f"{r['entry_id']} {r['devanagari']} ({r['pos']}): {r['english']}")
    info['rows_with_several_senses'] = sum(1 for r in rows if SENSE_SEP.strip() in r['english'])
    info['photo_unsupported'] = photo_unsupported
    info['by_category'] = dict(collections.Counter(r['category'] for r in rows))
    info['by_status'] = dict(collections.Counter(r['status'] for r in rows))
    info['by_review'] = dict(collections.Counter(re.sub(r' \(automatic\): cross-checked .*', ' (automatic): <per sense>; needs review',
                                                        r['review_status']) for r in rows))
    info['by_source_language'] = dict(collections.Counter(r['source_language'] for r in rows))
    # production lookup of every spelling (headword and alt forms): it must return its row, and the meaning shown must be
    # one the SOURCES give for the typed spelling (not just the row's own text, which would only confirm the entry_id)
    V = Vocabulary()
    bad = []; n_lookup = 0
    for r in rows:
        shown = {_head(s, r['pos']) for s in r['english'].split(SENSE_SEP)}
        for f in [r['dhamma_lipi']] + [x for x in r['alt_forms'].split(';') if x]:
            n_lookup += 1
            resp = text_response(f, V)
            it = resp['items'][0] if len(resp['items']) == 1 else None
            why = ('no single item' if not it else 'wrong entry' if it['entry_id'] != r['entry_id'] else
                   'status ' + it['status'] if it['status'] != 'found' else
                   'card text' if (it['english'], it['marathi']) != (entry_item(r)['english'], entry_item(r)['marathi']) else
                   'meaning not in the sources for this spelling' if not shown & SRC.get(f, set()) else '')
            if why:
                bad.append(dict(entry_id=r['entry_id'], form=f, why=why, got=[(x['entry_id'], x['status']) for x in resp['items']]))
    info['lookup_checked'] = n_lookup; info['lookup_failures'] = bad
    # source words NOT in the list (परवा 'day after tomorrow' next to the listed पर्वा 'care'): the lookup must not show
    # them as an exact 'found' match with a meaning the sources never give that spelling. A 'variant' result is labelled
    # as a spelling variant on the card and is only counted.
    listed = {f for r in rows for f in [r['dhamma_lipi']] + [x for x in r['alt_forms'].split(';') if x]}
    # nasal convention only (अन्तर = अंतर, candrabindu = anusvara; viramas kept): the same word, so counted, not an error
    conv = lambda s: _NASAL_RE.sub('\U00011001', exact_key(s)).replace('\U00011000', '\U00011001')   # noqa: E731
    unl_found, unl_variant, unl_nasal = [], 0, []
    for f, src_heads in SRC.items():
        if f in listed or not f:
            continue
        res = V.lookup_word(f)
        if res['status'] not in ('found', 'variant') or len(res['entries']) != 1:
            continue
        r = res['entries'][0]
        if {_head(s, r['pos']) for s in r['english'].split(SENSE_SEP)} & src_heads:
            continue                    # same word under another spelling: the meaning shown is right
        if conv(f) in {conv(x) for x in [r['dhamma_lipi']] + [x for x in r['alt_forms'].split(';') if x]}:
            unl_nasal.append(f"{f} -> {r['entry_id']} {r['devanagari']}")
        elif res['status'] == 'found':
            unl_found.append(f"{f} ({'/'.join(sorted(src_heads))[:60]}) -> {r['entry_id']} {r['devanagari']} '{r['english'][:40]}'")
        else:
            unl_variant += 1
    errs['unlisted_word_found_with_other_meaning'] = unl_found
    info['unlisted_word_variant_with_other_meaning'] = unl_variant
    info['unlisted_nasal_spelling_other_sources_meaning'] = unl_nasal
    # devanagari paste route for Marathi rows
    badd = [r['entry_id'] for r in rows if r['source_language'].startswith('Marathi') and
            [i['entry_id'] for i in text_response(r['devanagari'], V)['items']] != [r['entry_id']]]
    info['devanagari_paste_failures'] = badd
    # names
    names = list(csv.DictReader(open(ROOT / 'data' / 'dhamma_lipi_names.csv', encoding='utf-8')))
    nres = []
    for n in names:
        for form in (n['dhamma_lipi'], n['devanagari']):
            resp = text_response(form, V)
            nres.append(dict(name_id=n['name_id'], input=form, ok=len(resp['items']) == 1 and resp['items'][0]['kind'] == 'name'
                             and resp['items'][0]['roman'] == n['roman'] and resp['items'][0]['devanagari'] == n['devanagari']))
    info['names'] = nres
    rep = dict(errors={k: v for k, v in errs.items() if v}, info=info,
               passed=not any(errs.values()) and not bad and not badd and all(x['ok'] for x in nres))
    Path(a.out).write_text(json.dumps(rep, indent=1, ensure_ascii=False), encoding='utf-8')
    short = dict(passed=rep['passed'], errors={k: (len(v) if isinstance(v, list) else v) for k, v in rep['errors'].items()},
                 rows=len(rows), lookup_failures=len(bad), devanagari_paste_failures=len(badd), names=nres,
                 photo_unsupported=len(photo_unsupported), variant_key_shared=len(info['variant_key_shared']),
                 loose_key_shared=len(info['loose_key_shared']), loose_key_shared_same_meaning=len(info['loose_key_shared_same_meaning']),
                 folds=info['folds'], lookup_checked=n_lookup, unlisted_variant_other_meaning=unl_variant,
                 rows_with_several_senses=info['rows_with_several_senses'], by_category=info['by_category'], by_review=info['by_review'],
                 by_status=info['by_status'])
    print(json.dumps(short, indent=1, ensure_ascii=False))


if __name__ == '__main__':
    main()
