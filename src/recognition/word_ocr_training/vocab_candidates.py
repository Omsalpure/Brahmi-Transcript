"""Phase 7 step 1: vocabulary CANDIDATES for the 3,000-word Dhamma Lipi list (selection is vocab_select.py).

    .venv\\Scripts\\python.exe -I -X utf8 src\\recognition\\word_ocr_training\\vocab_candidates.py --kaikki D:\\dl_p7\\kaikki\\marathi.jsonl

Sources
  * historical: brahmi_transcript/data/prakrit_stems.tsv rows with cited=yes in prakrit_stems_citations.csv
    (Woolner 1924 glossary line and/or Hultzsch 1925 CII I index pages) - Ashokan Prakrit, attested in inscriptions.
  * modern: English Wiktionary Marathi entries (kaikki.org machine-readable extract, CC BY-SA), lemma senses only.
Writes datasets/word_ocr/vocab_candidates.jsonl (one candidate headword per line, senses merged per Devanagari spelling).
"""
import sys, json, csv, re, argparse, unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'src'))
from brahmi_transcript.script import devanagari_to_brahmi, iast_to_brahmi, split_iast, iast_to_devanagari   # noqa: E402

OUT = ROOT / 'datasets/word_ocr'
DEV_OK = re.compile(r'^[\u0901-\u0903\u0905-\u090C\u090F\u0910\u0913-\u0928\u092A-\u0930\u0932\u0933\u0935-\u0939'
                    r'\u093E-\u0944\u0947\u0948\u094B-\u094D]+$')     # no nukta, no candra e/o (ॲ ऑ ॅ ॉ), no ऩ ऱ ऴ
TECH = {'sciences', 'medicine', 'natural-sciences', 'mathematics', 'linguistics', 'law', 'physical-sciences', 'geometry',
        'grammar', 'astronomy', 'astrology', 'mysticism', 'pathology', 'chemistry', 'physics', 'philosophy', 'biblical',
        'human-sciences', 'biology', 'botany', 'anatomy-technical', 'card-games', 'board-games', 'broadcasting', 'Islam'}
BAD_GLOSS = re.compile(r'(?i)\b(alternative form|alternative spelling|obsolete|archaic|abbreviation|initialism|letter of|'
                       r'the \w+ (vowel|consonant|letter)|inflection of|plural of|oblique|vocative)\b')


def clean_gloss(g):
    g = re.sub(r'\([^)]*\)', '', g)
    g = re.sub(r'\s+', ' ', g).strip(' ;,.')
    return g


def head_term(g, pos):
    t = g.split(';')[0].split(',')[0].strip()
    t = re.sub(r'^(to|a|an|the) ', '', t, flags=re.I) if pos != 'name' else t
    return t


def dev_valid(w):
    return bool(DEV_OK.match(w)) and not w.startswith(('्', 'ा', 'ि', 'ी', 'ु', 'ू', 'े', 'ै', 'ो', 'ौ', 'ं', 'ः', 'ँ'))


def kaikki(path):
    by = {}
    for line in open(path, encoding='utf-8'):
        e = json.loads(line)
        w = unicodedata.normalize('NFC', e['word'])
        if e['pos'] in ('character', 'suffix', 'prefix', 'proverb', 'phrase', 'prep') or not dev_valid(w):
            continue
        roman = next((f['form'] for f in e.get('forms', []) if 'romanization' in f.get('tags', [])), None)
        cats = [c.get('name') if isinstance(c, dict) else c for c in e.get('categories', [])]
        senses = []
        for s in e.get('senses', []):
            if 'form_of' in s or 'alt_of' in s:
                continue
            tags = set(s.get('tags', []))
            if tags & {'obsolete', 'archaic', 'rare', 'dated', 'vulgar', 'slang', 'offensive', 'derogatory'}:
                continue
            for g in s.get('glosses', [])[:1]:
                if BAD_GLOSS.search(g):
                    continue
                cg = clean_gloss(g)
                if cg and len(cg) <= 80:
                    senses.append(dict(en=cg, topics=s.get('topics', []), cats=[c.get('name') if isinstance(c, dict) else c
                                                                                for c in s.get('categories', [])]))
        if not senses:
            continue
        etym = e.get('etymology_text') or ''
        rec = by.setdefault(w, dict(dev=w, roman=roman, pos=[], senses=[], cats=set(), etym=[], source='Marathi'))
        rec['pos'].append(e['pos']); rec['senses'] += [dict(s, pos=e['pos']) for s in senses]
        rec['cats'] |= set(cats) | {c for s in senses for c in s['cats']}
        rec['etym'].append(etym[:200])
        rec['roman'] = rec['roman'] or roman
    return by


def prakrit():
    cit = {r['lemma']: r for r in csv.DictReader(open(ROOT / 'brahmi_transcript/data/prakrit_stems_citations.csv', encoding='utf-8'))}
    out = []
    for line in open(ROOT / 'brahmi_transcript/data/prakrit_stems.tsv', encoding='utf-8'):
        if line.startswith('#') or line.startswith('lemma\t'):
            continue
        p = line.rstrip('\n').split('\t')
        if len(p) < 4:
            continue
        lemma, pos, en, mr = p[:4]
        c = cit.get(lemma)
        if not c or c.get('cited') != 'yes':
            continue
        aks = split_iast(lemma)
        if not aks:
            continue
        refs = []
        if c.get('woolner_line'):
            refs.append(f"Woolner 1924, Asoka Text and Glossary II, glossary line {c['woolner_line']}")
        if c.get('hultzsch_index_pdf_pages'):
            refs.append(f"Hultzsch 1925, CII I, index (PDF pp. {c['hultzsch_index_pdf_pages']})")
        out.append(dict(iast=lemma, brahmi=''.join(iast_to_brahmi(a) for a in aks), dev=''.join(iast_to_devanagari(a) for a in aks),
                        pos=pos, en=en, mr=mr, source='Ashokan Prakrit', refs='; '.join(refs)))
    return out


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--kaikki', required=True); a = ap.parse_args()
    OUT.mkdir(exist_ok=True)
    k = kaikki(a.kaikki)
    with open(OUT / 'vocab_candidates_marathi.jsonl', 'w', encoding='utf-8') as fh:
        for w, r in k.items():
            r['cats'] = sorted(c for c in r['cats'] if c)
            r['brahmi'] = devanagari_to_brahmi(w)
            fh.write(json.dumps(r, ensure_ascii=False) + '\n')
    pk = prakrit()
    with open(OUT / 'vocab_candidates_prakrit.jsonl', 'w', encoding='utf-8') as fh:
        for r in pk:
            fh.write(json.dumps(r, ensure_ascii=False) + '\n')
    print('marathi headwords', len(k), 'prakrit attested', len(pk))


if __name__ == '__main__':
    main()
