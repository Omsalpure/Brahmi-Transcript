"""Choose Photo-mode matching thresholds on the DEVELOPMENT set only (tests/p7_images/dev).

    .venv\\Scripts\\python.exe -I -X utf8 src\\recognition\\word_ocr_training\\tune_thresholds.py --report results\\word_ocr_training\\dev_default\\report.json [--write]

Replays the production decision (dhamma_lipi.word_ocr.decide_read: per-word gap tests, readability gate, margin over
every other list word, line merge, full names) under a grid of thresholds. The report must come from the current
word_ocr: read()['replay'] (one per image) holds every candidate within REPLAY_SPAN of the best, while images[].words
keep only the top TOP_CANDS for reading. Images whose record has no 'replay' (older reports) are replayed per word from
those short lists, which is not exact; a warning is printed.
Only decision thresholds are tuned: the alignment costs (EXTRA_GLYPH, MISSING_AKS, SPLIT_PEN, FRAG_PEN) shape the
recorded gaps and need a new evaluation run to change. Objective, in order: 0 false matches on out-of-list words and
text-free images, 0 wrong words, then the most correct words; ties -> the stricter setting.
Writes the choice to models/word_ocr/selected/selected.json (thresholds).
"""
import sys, json, argparse, itertools
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'src'))
from dhamma_lipi.word_ocr import DEFAULT_T, REPLAY_SPAN, decide_read, decide_word     # noqa: E402

DP_KEYS = ('EXTRA_GLYPH', 'MISSING_AKS', 'SPLIT_PEN', 'FRAG_PEN')


def outcomes(rec, T):
    """-> list of (status, ids) the photo would show: one item for an accepted full name, else one per (merged) word."""
    rp = rec.get('replay')
    if rp is None:                                     # older report: per-word replay (no merge, no names, top-5 rivals)
        return [decide_word(w, T) for w in rec['words']]
    d = decide_read(rp, T)
    if d['name']:
        return [('match', ['name:' + d['name']])]       # the photo shows only the name
    return [x for _, dec in d['lines'] for x in dec]


def score(recs, T):
    s = dict(correct=0, ambiguous_ok=0, wrong=0, false_match=0, rejected_words=0, n_words=0, n_neg=0)
    for r in recs:
        outs = outcomes(r, T) if r['words'] or r.get('replay') else []
        got = [ids for st, ids in outs if st == 'match']; amb = [ids for st, ids in outs if st == 'ambiguous']
        if r['expect'] == 'word':
            s['n_words'] += 1
            if got == [[r['entry_id']]] and not amb:
                s['correct'] += 1
            elif amb and r['entry_id'] in amb[0]:
                s['ambiguous_ok'] += 1
            elif got or amb:
                s['wrong'] += 1
            else:
                s['rejected_words'] += 1
        elif r['expect'] in ('not_in_list', 'no_word'):
            s['n_neg'] += 1
            if got or amb:
                s['false_match'] += 1
    return s


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--report', required=True); ap.add_argument('--write', action='store_true')
    a = ap.parse_args()
    rep = json.loads(Path(a.report).read_text(encoding='utf-8'))
    recs = rep['images']
    inexact = sum(1 for r in recs if r.get('replay') is None and r['words'])   # words keep only the top candidates
    old = sum(1 for r in recs for w in r['words'] if w['candidates'] and 'skipped' not in w['candidates'][0])
    if inexact or old:
        print(f'WARNING: {old} words come from an older word_ocr and {inexact} images with words have no replay record: '
              'the replay is not exact. Re-run src/recognition/word_ocr_training/eval_word_images.py first.')
    used = rep.get('summary', {}).get('thresholds', {})
    if any(k in used and used[k] != DEFAULT_T[k] for k in DP_KEYS):
        print('WARNING: the report was made with other alignment costs:', {k: used.get(k) for k in DP_KEYS})
    grid = dict(MAX_GAP_TOTAL=[1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 8.0], MAX_GAP_PER_GLYPH=[0.5, 1.0, 1.5, 2.0, 3.0, 4.0],
                MARGIN=[0.25, 0.5, 1.0, 1.5, 2.0], MIN_MEAN_P=[0.0, 0.3, 0.4, 0.5, 0.6])
    assert max(grid['MARGIN']) <= REPLAY_SPAN, 'rivals beyond the recorded candidate span cannot be replayed'
    base = {k: DEFAULT_T[k] for k in ('READABLE_P', 'MIN_GLYPH_P')}    # only label not_in_list vs unreadable
    best = None
    for vals in itertools.product(*grid.values()):
        T = dict(base, **dict(zip(grid, vals)))
        s = score(recs, T)
        key = (-s['false_match'], -s['wrong'], s['correct'] + 0.5 * s['ambiguous_ok'], -T['MAX_GAP_TOTAL'], -T['MAX_GAP_PER_GLYPH'], T['MARGIN'], T['MIN_MEAN_P'])
        if best is None or key > best[0]:
            best = (key, dict(zip(grid, vals)), s)
    print('chosen', json.dumps(best[1]), json.dumps(best[2]))
    print('default', json.dumps(score(recs, dict(DEFAULT_T))))
    if a.write:
        p = ROOT / 'models' / 'word_ocr' / 'selected' / 'selected.json'
        sel = json.loads(p.read_text(encoding='utf-8'))
        sel['thresholds'] = best[1]; sel['tuning'] = dict(dev_report=a.report, dev_score=best[2], objective='0 false matches, 0 wrong words, then most correct')
        p.write_text(json.dumps(sel, indent=1), encoding='utf-8')
        print('written', p)


if __name__ == '__main__':
    main()
