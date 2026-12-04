"""Check that every English meaning in data/dhamma_lipi_words.csv is reproduced from its cited source record.

    .venv\\Scripts\\python.exe -I -X utf8 src\\recognition\\word_ocr_training\\check_meanings.py

Marathi-entry words: each sense must equal a cleaned gloss of that word's English-Wiktionary Marathi entry.
Translation-table words: each English head must be an English Wiktionary entry that lists this Marathi word.
Historical words: the English must be the Hultzsch/Woolner gloss in brahmi_transcript/data/prakrit_stems.tsv, and the
Marathi gloss the lexicon's Marathi column. Marathi meaning of a modern word = the Marathi word itself (Devanagari).
This verifies faithful copying from the sources; it does not verify that the sources are right.
"""
import sys, json, csv, re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'src')); sys.path.insert(0, str(ROOT / 'src' / 'recognition' / 'word_ocr_training'))
from vocab_candidates import clean_gloss                 # noqa: E402

D = ROOT / 'datasets/word_ocr'


def main():
    A = {}
    for l in open(D / 'vocab_candidates_marathi.jsonl', encoding='utf-8'):
        r = json.loads(l); A[r['dev']] = A[r['brahmi']] = {clean_gloss(s['en']) for s in r['senses']}
    B = {}
    for l in open(D / 'wiktionary_en_mr_translations.jsonl', encoding='utf-8'):
        e = json.loads(l)
        for t in e['tr']:
            B.setdefault(t.get('w'), set()).add(e['word'].lower())
    H = {}
    for l in open(D / 'vocab_candidates_prakrit.jsonl', encoding='utf-8'):
        h = json.loads(l); H.setdefault(h['brahmi'], []).append(h)
    rows = list(csv.DictReader(open(ROOT / 'data' / 'dhamma_lipi_words.csv', encoding='utf-8')))
    bad = []
    for r in rows:
        senses = [s.strip() for s in r['english'].split(' | ')]
        if r['status'].startswith('historical'):
            hs = H.get(r['dhamma_lipi'], [])
            src_en = {re.sub(r'\([^)]*\)', '', h['en'].split('|')[0]).strip() for h in hs}
            src_mr = {re.sub(r'\s*\([^)]*\)', '', h['mr']).strip() for h in hs}
            ok = bool(hs) and set(senses) <= src_en and set(m.strip() for m in r['marathi'].split(' | ')) <= src_mr
        elif 'translation table' in r['review_status']:
            heads = {re.sub(r'^to ', '', s).lower() for s in senses if not s.startswith('(Ashokan Prakrit)')}
            ok = heads <= B.get(r['devanagari'], set()) and r['marathi'] == r['devanagari']
        else:
            modern = [s for s in senses if not s.startswith('(Ashokan Prakrit)')]
            src = A.get(r['devanagari'], set()).union(*[A.get(f, set()) for f in r['alt_forms'].split(';') if f])   # folded spellings' senses
            ok = set(modern) <= src and r['marathi'] == r['devanagari']
            if ok and any(s.startswith('(Ashokan Prakrit)') for s in senses):
                h = H.get(r['dhamma_lipi'])
                ok = bool(h)
        if not ok:
            bad.append(r['entry_id'])
    out = dict(rows=len(rows), mismatches=len(bad), mismatch_ids=bad)
    (ROOT / 'results' / 'word_ocr_training').mkdir(parents=True, exist_ok=True)
    (ROOT / 'results' / 'word_ocr_training' / 'meaning_source_check.json').write_text(json.dumps(out, indent=1), encoding='utf-8')
    print(json.dumps(dict(rows=len(rows), mismatches=len(bad), first=bad[:10])))


if __name__ == '__main__':
    main()
