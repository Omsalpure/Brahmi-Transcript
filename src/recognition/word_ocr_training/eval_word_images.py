"""Evaluate Photo mode on a word-image set (tests/p7_images/<set>/ or a user photo folder with expected.csv).

    .venv\\Scripts\\python.exe -I -X utf8 src\\recognition\\word_ocr_training\\eval_word_images.py --set print [--limit N] [--out results/phase7/img_print]

Per image: the production path (WordOCR.read -> respond.photo_response), then
  ocr_exact      raw reading (best akshara per glyph, before any vocabulary use) == expected spelling (loose key)
  outcome        what the USER is shown (respond.photo_response items, which the app lists one by one, 'not readable'
                 items included). Word / name images, first rule that applies:
                   wrong_word              a definite list word or name other than the expected one is shown
                                           (whatever else is shown, e.g. the correct word as an ambiguity alternative)
                   correct_word            the expected entry is the ONLY item: one card line, no message
                   correct_with_extra      the expected entry is shown as a definite match, but with other items too
                                           (an ambiguity line + 'Two possible list words' message, a 'not in the list'
                                           or 'not readable' fragment, or a duplicate). Not counted as correct.
                   ambiguous_incl_correct  no definite word; some ambiguous item lists the expected entry
                   ambiguous_wrong         no definite word; ambiguous items that do not list the expected entry
                   not_found | unreadable | no_text   nothing from the list is shown (photo_response status)
                 Out-of-list / text-free images: correct_reject | false_match (any definite or ambiguous item).
                 tune_thresholds.score (dev objective) is coarser: its 'correct' also accepts extra not-in-list /
                 unreadable fragments (part of correct_with_extra here) and its 'ambiguous_ok' also takes a correct match
                 plus an ambiguous item listing it. Compare dev numbers with this rule, not with the tuning score.
  meaning_ok     (word images) the expected entry is shown as a definite match AND every card line of the response
                 carries the meanings of the row it names, read straight from data/dhamma_lipi_words.csv with the
                 documented column conventions (english / marathi senses separated by ' | ', see
                 data/DHAMMA_LIPI_VOCABULARY.md) - not via respond.entry_item. Every sense must appear in the item and on
                 its card line, the line must not contain a raw '|', no sense may be empty, the Marathi meaning must be
                 Devanagari, and the item's Dhamma Lipi must be the row's. Problems are listed in meaning_problems.
  en_ok / mr_ok  the same check for the English / the Marathi side alone (problems not tied to one language, e.g. a
                 card-line count or Dhamma Lipi mismatch, fail both); meaning_ok = en_ok and mr_ok.
Summary per set, per font, per akshara count of the expected text ('aks:1', 'aks:2', 'aks:3+'; a name counts all its
words) and, when expected.csv has kind / change columns (lookalike set), per 'kind:<kind>' and 'kind:<kind>/<change>'.
en_correct_rate / mr_correct_rate = correct_word with that language's card correct (meaning_correct_rate needs both). Failed examples (outcome other than correct_word / correct_reject) are copied to
<out>/failures/, which is emptied at the start of every run. A --limit run writes report_first<N>.json and
failures_first<N>/ so it never overwrites the full report.
"""
import sys, csv, json, time, argparse, shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'src'))
from dhamma_lipi.vocab import default_vocabulary, loose_key           # noqa: E402
from brahmi_transcript.script import text_to_tokens                     # noqa: E402

VOCAB_CSV = ROOT / 'data' / 'dhamma_lipi_words.csv'
SEP = ' | '                       # sense separator of the english / marathi columns (DHAMMA_LIPI_VOCABULARY.md)


def classify(exp, entry_id, resp):
    """Outcome of one image from the response the user sees (rules in the module docstring)."""
    items = resp['items']
    got_ids = [it['entry_id'] for it in items if it['status'] in ('found', 'name')]
    amb = [it for it in items if it['status'] == 'ambiguous']
    if exp not in ('word', 'name'):
        return 'false_match' if (got_ids or amb) else 'correct_reject'
    if any(x != entry_id for x in got_ids):
        return 'wrong_word'
    if got_ids:
        return 'correct_word' if len(items) == 1 else 'correct_with_extra'
    if any(x['entry_id'] == entry_id for it in amb for x in it['alternatives']):
        return 'ambiguous_incl_correct'
    if amb:
        return 'ambiguous_wrong'
    return {'no_text': 'no_text', 'unreadable': 'unreadable'}.get(resp['status'], 'not_found')


def _meaning(line):
    return line.split(' — ', 1)[1] if ' — ' in line else line


def card_problems_by_lang(resp, rows_by_id):
    """Check every list item of a response (and its card line) against the CSV rows.
    -> dict(english=[...], marathi=[...]); a problem that is not specific to one language (card-line count, wrong Dhamma
    Lipi, row missing) is listed under both."""
    pr = dict(english=[], marathi=[])
    both = lambda m: (pr['english'].append(m), pr['marathi'].append(m))  # noqa: E731
    shown = [it for it in resp['items'] if it['status'] != 'unreadable']     # respond._cards leaves these off the cards
    en_lines = resp['english'].split('\n') if resp['english'] else []
    mr_lines = resp['marathi'].split('\n') if resp['marathi'] else []
    if len(en_lines) != len(shown) or len(mr_lines) != len(shown):
        both(f'{len(shown)} items but {len(en_lines)} English / {len(mr_lines)} Marathi card lines')
        return pr
    for it, en, mr in zip(shown, en_lines, mr_lines):
        if it['kind'] != 'word' or it['status'] not in ('found', 'variant', 'ambiguous'):
            continue
        for a in (it.get('alternatives') or []) if it['status'] == 'ambiguous' else [it]:
            row = rows_by_id.get(a['entry_id'])
            if row is None:
                both(f"{a['entry_id']}: not in {VOCAB_CSV.name}"); continue
            if a['dhamma_lipi'] != row['dhamma_lipi']:
                both(f"{a['entry_id']}: item shows {a['dhamma_lipi']}, row is {row['dhamma_lipi']}")
            for col, line in (('english', en), ('marathi', mr)):
                senses = [s.strip() for s in row[col].split(SEP)]
                if not row[col].strip() or not all(senses) or any('|' in s for s in senses):
                    pr[col].append(f"{a['entry_id']}: empty sense or malformed ' | ' in the {col} column ({row[col]!r})")
                if '|' in _meaning(line):
                    pr[col].append(f"{a['entry_id']}: raw '|' on the {col} card ({line!r})")
                for s in filter(None, senses):
                    if s not in a[col] or s not in _meaning(line):
                        pr[col].append(f"{a['entry_id']}: {col} sense {s!r} missing from item / card ({line!r})")
            if not any('ऀ' <= ch <= 'ॿ' for ch in row['marathi']):
                pr['marathi'].append(f"{a['entry_id']}: Marathi meaning is not Devanagari ({row['marathi']!r})")
    return pr


def card_problems(resp, rows_by_id):
    """All problems of card_problems_by_lang, each once, in order (the combined meaning check)."""
    pr = card_problems_by_lang(resp, rows_by_id)
    return list(dict.fromkeys(pr['english'] + pr['marathi']))


def n_aksharas(text):
    """Aksharas in the expected text (all words of a name), None if there is no text."""
    return sum(t['kind'] == 'aks' for t in text_to_tokens(text)) if text else None


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--set'); ap.add_argument('--dir'); ap.add_argument('--limit', type=int, default=0)
    ap.add_argument('--out'); ap.add_argument('--thresholds', default='')
    ap.add_argument('--recognizer', default='', help='try another Phase 7 recogniser checkpoint (comparison runs only)')
    a = ap.parse_args()
    from dhamma_lipi.word_ocr import WordOCR                           # loads the recogniser (torch)
    from dhamma_lipi.respond import photo_response
    d = Path(a.dir) if a.dir else ROOT / 'tests' / 'p7_images' / a.set
    out = Path(a.out or ROOT / 'results' / 'word_ocr_training' / f'img_{a.set or d.name}'); out.mkdir(parents=True, exist_ok=True)
    tag = f'_first{a.limit}' if a.limit else ''                        # a partial run never overwrites the full report
    fail_dir = out / f'failures{tag}'
    if fail_dir.exists():
        shutil.rmtree(fail_dir)                                        # only this run's failures, never stale copies
    rows = list(csv.DictReader(open(d / 'expected.csv', encoding='utf-8')))
    if a.limit:
        rows = rows[:a.limit]
    csv_rows = {r['entry_id']: r for r in csv.DictReader(open(VOCAB_CSV, encoding='utf-8'))}   # independent of the vocab module
    V = default_vocabulary(); ocr = WordOCR(V)
    if a.thresholds:
        ocr.T.update(json.loads(a.thresholds))
    if a.recognizer:
        from dhamma_lipi.word_ocr import Recognizer7
        ocr.rec = Recognizer7(ROOT / a.recognizer)
    recs = []
    t0 = time.perf_counter()
    for i, r in enumerate(rows):
        res = ocr.read(d / r['file'])
        resp = photo_response(res, V)
        words = res.get('words') or []
        reading = ' '.join(w['reading_brahmi'] for w in words)
        exp = r['expect']
        if exp in ('word', 'not_in_list'):             # resolve against the CURRENT list (IDs are not trusted from file)
            lw = V.lookup_word(r['text'])
            if lw['status'] == 'found':
                exp, r = 'word', dict(r, entry_id=lw['entries'][0]['entry_id'])
            else:
                exp, r = 'not_in_list', dict(r, entry_id='')
        ocr_exact = bool(words) and loose_key(reading.replace(' ', '')) == loose_key(r['text'].replace(' ', ''))
        got_ids = [it['entry_id'] for it in resp['items'] if it['status'] in ('found', 'name')]
        amb = [it for it in resp['items'] if it['status'] == 'ambiguous']
        outcome = classify(exp, r['entry_id'], resp)
        meaning_ok = en_ok = mr_ok = None; probs = []
        if exp == 'word':
            pl = card_problems_by_lang(resp, csv_rows)
            probs = list(dict.fromkeys(pl['english'] + pl['marathi']))
            shown = r['entry_id'] in got_ids
            meaning_ok, en_ok, mr_ok = shown and not probs, shown and not pl['english'], shown and not pl['marathi']
        rec = dict(file=r['file'], expect=exp, entry_id=r['entry_id'], text=r['text'], font=r.get('font', ''), outcome=outcome,
                   kind=r.get('kind', ''), change=r.get('change', ''), aks=n_aksharas(r['text']),
                   ocr_exact=ocr_exact, meaning_ok=meaning_ok, en_ok=en_ok, mr_ok=mr_ok, meaning_problems=probs,
                   status=resp['status'], got=got_ids,
                   ambiguous=[x['entry_id'] for it in amb for x in it['alternatives']], reading=reading, seconds=res.get('seconds'),
                   words=[dict(status=w['status'], reading=w['reading_brahmi'], mean_p=w['mean_p'], mean_pg=w['mean_pg'],
                               n_glyphs=w['n_glyphs'], candidates=w['candidates']) for w in words],
                   english=resp['english'], marathi=resp['marathi'],
                   replay=res.get('replay'))                           # exact whole-photo replay for src/recognition/word_ocr_training/tune_thresholds.py
        recs.append(rec)
        if outcome not in ('correct_word', 'correct_reject'):
            fail_dir.mkdir(exist_ok=True)
            src = Path(r['file'])                                      # keep the folder path and the source format
            shutil.copy(d / src, fail_dir / f"{'__'.join(src.with_suffix('').parts)}_{outcome}{src.suffix}")
        if i % 100 == 0:
            print(i, json.dumps({k: rec[k] for k in ('file', 'outcome', 'reading', 'text')}, ensure_ascii=False), flush=True)
    summ = summarise(recs)
    summ.update(set=a.set or str(d), n=len(recs), limit=a.limit or None, seconds=round(time.perf_counter() - t0, 1), thresholds=ocr.T,
                recogniser=ocr.selected.get('recognizer'))
    (out / f'report{tag}.json').write_text(json.dumps(dict(summary=summ, images=recs), indent=1, ensure_ascii=False), encoding='utf-8')
    print(json.dumps(summ, indent=1, ensure_ascii=False))


def summarise(recs):
    import collections
    s = {}
    aks_bin = lambda r: None if r.get('aks') is None else 'aks:' + ('3+' if r['aks'] >= 3 else str(r['aks']))  # noqa: E731
    kinds = lambda r: [f"kind:{r['kind']}", f"kind:{r['kind']}/{r.get('change') or '-'}"] if r.get('kind') else []  # noqa: E731
    groups = ([('all', lambda r: True)] + [(f'font:{f}', (lambda f: lambda r: r['font'] == f)(f)) for f in sorted({r['font'] for r in recs})]
              + [(b, (lambda b: lambda r: aks_bin(r) == b)(b)) for b in ('aks:1', 'aks:2', 'aks:3+')]
              + [(k, (lambda k: lambda r: k in kinds(r))(k)) for k in sorted({k for r in recs for k in kinds(r)})])
    for key, sel in groups:
        rs = [r for r in recs if sel(r)]
        if not rs:
            continue
        w = [r for r in rs if r['expect'] in ('word', 'name')]; neg = [r for r in rs if r['expect'] not in ('word', 'name')]
        c = collections.Counter(r['outcome'] for r in rs)
        rate = lambda k: round(k / len(w), 4) if w else None                          # noqa: E731
        s[key] = dict(images=len(rs), word_images=len(w), negative_images=len(neg), outcomes=dict(c),
                      ocr_exact_rate=rate(sum(r['ocr_exact'] for r in w)),
                      word_correct_rate=rate(c['correct_word']),                       # the expected word and nothing else
                      word_shown_rate=rate(c['correct_word'] + c['correct_with_extra']),  # shown as a definite match
                      meaning_correct_rate=rate(sum(r['outcome'] == 'correct_word' and bool(r['meaning_ok']) for r in w)),
                      en_correct_rate=rate(sum(r['outcome'] == 'correct_word' and bool(r.get('en_ok')) for r in w)),
                      mr_correct_rate=rate(sum(r['outcome'] == 'correct_word' and bool(r.get('mr_ok')) for r in w)),
                      meaning_problem_images=sum(bool(r.get('meaning_problems')) for r in w),
                      wrong_word=c['wrong_word'], ambiguous_wrong=c['ambiguous_wrong'], correct_with_extra=c['correct_with_extra'],
                      false_match=c['false_match'],
                      reject_rate_negatives=round(c['correct_reject'] / len(neg), 4) if neg else None)
    return s


if __name__ == '__main__':
    main()
