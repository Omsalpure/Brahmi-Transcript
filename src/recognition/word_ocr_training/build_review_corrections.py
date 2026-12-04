"""Turn a meaning-review workflow result into vocabulary corrections (keyed by Devanagari spelling, stable across reselection).

    .venv\\Scripts\\python.exe -I -X utf8 src\\recognition\\word_ocr_training\\build_review_corrections.py --review results\\word_ocr_training\\meaning_review_raw.json --round 1

Only flags confirmed by BOTH independent verifiers are used:
  exclude   wrong_meaning, obscure_or_not_simple, not_a_headword_inflected_form, offensive_or_unsuitable, marathi_gloss_wrong,
            misleading_primary_sense (unless the sense-order fix restores the everyday sense - checked at selection time
            only for 'missing/dropped sense' cases; see vocab_select.py)
  roman     roman_reading_wrong -> the Roman reading is recomputed from the spelling
  category  category_wrong -> category from the reviewer's suggestion when it names one of the nine categories
  note      missing_common_sense -> kept, with the missing sense recorded in review_status
Writes datasets/word_ocr/review_corrections_round<N>.json.
"""
import json, argparse, re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
EXCLUDE = {'wrong_meaning', 'obscure_or_not_simple', 'not_a_headword_inflected_form', 'offensive_or_unsuitable', 'marathi_gloss_wrong'}
EXCLUDE_LATER_ROUNDS = {'misleading_primary_sense'}   # from round 2 on the reviewers saw the current text

CAT_WORDS = [('household', 'household'), ('clothing', 'household'), ('food', 'food_farming'), ('farming', 'food_farming'),
             ('drink', 'food_farming'), ('body', 'body_people'), ('family', 'body_people'), ('people', 'body_people'),
             ('person', 'body_people'), ('animal', 'nature'), ('plant', 'nature'), ('nature', 'nature'), ('weather', 'nature'),
             ('action', 'actions'), ('verb', 'actions'), ('colour', 'qualities'), ('color', 'qualities'), ('feeling', 'qualities'),
             ('qualit', 'qualities'), ('emotion', 'qualities'), ('place', 'places_trade'), ('travel', 'places_trade'),
             ('trade', 'places_trade'), ('number', 'numbers_time_function'), ('time', 'numbers_time_function'),
             ('direction', 'numbers_time_function'), ('function', 'numbers_time_function'), ('abstract', 'other'), ('name', 'other'),
             ('other', 'other')]


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--review', required=True); ap.add_argument('--round', type=int, required=True)
    a = ap.parse_args()
    r = json.loads(Path(a.review).read_text(encoding='utf-8'))
    out = dict(round=a.round, source=a.review, exclude={}, roman={}, category={}, note={})
    for f in r['flags']:
        if f['confirmations'] < 2:
            continue
        w = f['word']
        if f['issue'] in EXCLUDE or (a.round >= 2 and f['issue'] in EXCLUDE_LATER_ROUNDS):
            out['exclude'][w] = f"{f['issue']}: {f['explanation'][:160]}"
        elif f['issue'] == 'roman_reading_wrong':
            out['roman'][w] = f['explanation'][:160]
        elif f['issue'] == 'category_wrong':
            s = (f.get('suggested_fix') or '').lower()
            hit = next((c for k, c in CAT_WORDS if re.search(k, s)), None)
            if hit:
                out['category'][w] = hit
        elif f['issue'] == 'missing_common_sense':
            out['note'][w] = f"AI review: a common sense may be missing ({f['explanation'][:120]})"
    p = ROOT / 'datasets/word_ocr' / f'review_corrections_round{a.round}.json'
    p.write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding='utf-8')
    print({k: len(v) for k, v in out.items() if isinstance(v, dict)}, '->', p)


if __name__ == '__main__':
    main()
