"""stdin: kaikki English Wiktionary JSONL -> stdout: compact records of English senses that list a Marathi translation."""
import sys, json
out = sys.stdout
n = k = 0
for line in sys.stdin.buffer:
    n += 1
    if b'"mr"' not in line:
        continue
    e = json.loads(line)
    tr = [t for t in e.get('translations', []) if t.get('code') == 'mr' or t.get('lang_code') == 'mr']
    for s in e.get('senses', []):
        tr += [t for t in s.get('translations', []) if t.get('code') == 'mr' or t.get('lang_code') == 'mr']
    if not tr:
        continue
    k += 1
    out.write(json.dumps(dict(word=e.get('word'), pos=e.get('pos'),
                              tr=[dict(w=t.get('word'), sense=t.get('sense'), roman=t.get('roman')) for t in tr]), ensure_ascii=False) + '\n')
sys.stderr.write(f'lines {n} kept {k}\n')
