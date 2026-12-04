"""Extract Hultzsch's line-numbered Roman transliterations from the CII text layer, per site and edict.

    .venv\\Scripts\\python.exe -I -X utf8 src\\recognition\\glyph_detector\\readings.py

Output: datasets/glyph_detector/readings/<site>.json = [{edict, line, text_raw, aksharas:[{iast, restored}], pdf_page}]
  * restored = the akshara is inside [...] in Hultzsch (damaged or uncertain on the stone) -> never a confident label
  * the OCR of the 1925 print loses some diacritics; matching uses tolerant keys (script.aks_key), and an
    'm' before a consonant is read as anusvara.
Garbled Devanagari-transcript lines, English translations and footnotes are filtered out heuristically; every line
keeps its PDF page for audit.
"""
import re, sys, json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'src')); sys.path.insert(0, str(ROOT / 'src' / 'recognition' / 'glyph_detector'))
import pymupdf
from brahmi_transcript.script import split_iast
from sources import SITES, CII_PDF, OUT

STOP = {'the', 'of', 'and', 'to', 'by', 'is', 'in', 'this', 'that', 'was', 'be', 'read', 'which', 'with', 'are', 'for', 'as',
        'his', 'has', 'it', 'not', 'from', 'see', 'p.', 'cf.', 'line', 'have', 'or', 'all', 'on', 'my', 'me,', 'were', 'who'}
OK_CHARS = set("abcdefghijklmnopqrstuvwxyzāīūṃṁṇṭḍśṣñṅḥṛ[]()-–' .,:;")
EDICT_HDR = re.compile(r"^\s*((?:FIRST|SECOND|THIRD|FOURTH|FIFTH|SIXTH|SEVENTH|EIGHTH|NINTH|TENTH|ELEVENTH|TWELFTH|THIRTEENTH|"
                       r"FOURTEENTH|QUEEN.S|FIRST SEPARATE|SECOND SEPARATE|FIRST CAVE|SECOND CAVE|THIRD CAVE)[A-Z \-,'.]*?"
                       r"(?:EDICT|INSCRIPTION)S?)\s*:", re.I)


def translit_like(s):
    low = s.lower()
    letters = [c for c in low if not c.isdigit()]
    if len(letters) < 6:
        return False
    ok = sum(c in OK_CHARS for c in letters) / len(letters)
    words = re.findall(r"[a-z\.]+", low)
    stop = sum(w in STOP for w in words)
    return ok >= 0.93 and stop <= 1


def clean_line(s):
    s = re.sub(r'\(([A-Z]{1,2}|[A-Z]\d?)\)', ' ', s)           # sentence labels (A) (B) ...
    s = re.sub(r'(?<=[a-zāīūṃṇṭḍśṣ\]])\d+', '', s)               # footnote numbers glued to words
    s = re.sub(r'[*†‡§¶°®]', '', s)
    s = re.sub(r'\s+', ' ', s).strip()
    return s


def to_aksharas(text):
    out = []
    t = text.replace('ṁ', 'ṃ').replace('ç', 'ś')
    t = re.sub(r'I\b', 'ī', t)                                    # final capital I = ī (OCR)
    t = t.lower()
    # OCR renderings of anusvara in the 1925 print: rh, rii, riu (after a vowel), ih before a consonant
    t = re.sub(r'(?<=[aeiouāīū])(?:rh|rii|riu|ri1)', 'ṃ', t)
    t = re.sub(r'(?<=[aeiouāīū])ih(?=[kgcjṭḍtdnpbmyrlvśṣs])', 'ṃ', t)
    t = re.sub(r'(?<=[kgcjtdpbmnsh])l(?=y)', 'ī', t)                # ī read as l before y (mahlyite)
    # Hultzsch's conventions -> IAST: chh = ch (aspirate), ch = c, sh = ṣ
    t = t.replace('chh', '\x01').replace('ch', 'c').replace('\x01', 'ch').replace('sh', 'ṣ')
    # 'm' before a consonant = anusvara
    t = re.sub(r'([aeiouāīū])m(?=[kgcjṭḍtdnpbmyrlvśṣsh])', r'\1ṃ', t)
    t = re.sub(r'(?<=[aeiouāīū])m(?![a-zāīūṃṇṭḍśṣñṅḥṛ])', 'ṃ', t)   # word-final m = anusvara
    aks = []
    for tok in re.split(r"[\s\-–,.;:']+", t):
        chars, mask, inside = [], [], False
        for c in tok:                                            # keep a per-character 'restored' mask
            if c == '[':
                inside = True; continue
            if c == ']':
                inside = False; continue
            if re.match(r'[a-zāīūṃṇṭḍśṣñṅḥṛ]', c):
                chars.append(c); mask.append(inside)
        word = ''.join(chars)
        if not word:
            continue
        pos = 0
        for a in split_iast(word):
            n = len(a)
            aks.append({'iast': a, 'restored': any(mask[pos:pos + n])})
            pos += n
    return aks


def extract(site, doc):
    a, b = SITES[site]['text']
    lines, edict, cur = [], '', None
    for i in range(a, b + 1):
        for raw in doc[i].get_text().splitlines():
            r = raw.strip()
            if not r:
                continue
            m = EDICT_HDR.match(r)
            if m and r.upper() == r[:len(r)].upper():
                edict = re.sub(r'\s+', ' ', m.group(1)).strip().upper()
                continue
            mnum = re.match(r'^(\d{1,2})\s+(.*)$', r)
            if mnum and translit_like(mnum.group(2)):
                if cur:
                    lines.append(cur)
                cur = dict(edict=edict, line=int(mnum.group(1)), text_raw=mnum.group(2), pdf_page=i)
            elif cur and translit_like(r) and not re.match(r'^\d', r):
                cur['text_raw'] += ' ' + r
            else:
                if cur:
                    lines.append(cur); cur = None
    if cur:
        lines.append(cur)
    out = []
    for L in lines:
        txt = clean_line(L['text_raw'])
        aks = to_aksharas(txt)
        if len(aks) >= 3:
            out.append(dict(L, text=txt, aksharas=aks))
    return out


def main():
    doc = pymupdf.open(CII_PDF)
    d = OUT / 'readings'; d.mkdir(parents=True, exist_ok=True)
    summary = {}
    refs = json.loads((ROOT / 'tests' / 'reference_passages.json').read_text(encoding='utf-8'))
    for site in SITES:
        if site in ('lumbini', 'nigali_sagar'):   # their CII pages are shared; use the documented reference passages
            L = [dict(edict='MINOR PILLAR EDICT', line=k + 1, text_raw=t, text=t, pdf_page=340,
                      aksharas=to_aksharas(t), source='tests/reference_passages.json (Wikipedia tables adapted from Hultzsch 1925)')
                 for k, t in enumerate(refs[site]['transliteration_lines'])]
        else:
            L = extract(site, doc)
        (d / f'{site}.json').write_text(json.dumps(L, ensure_ascii=False, indent=1), encoding='utf-8')
        summary[site] = dict(lines=len(L), aksharas=sum(len(x['aksharas']) for x in L),
                             restored=sum(a['restored'] for x in L for a in x['aksharas']),
                             edicts=sorted({x['edict'] for x in L}))
        print(f"{site:20s} lines {len(L):4d} aksharas {summary[site]['aksharas']:6d} restored {summary[site]['restored']:5d}  {', '.join(summary[site]['edicts'])[:120]}")
    (d / '_summary.json').write_text(json.dumps(summary, indent=1, ensure_ascii=False), encoding='utf-8')


if __name__ == '__main__':
    main()
