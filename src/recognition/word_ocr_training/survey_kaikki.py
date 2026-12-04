import json, sys, collections, re
p = sys.argv[1]
pos = collections.Counter(); n = 0; lem = 0; sp = 0; formof = 0; noglo = 0; latin=0
cats = collections.Counter(); topics = collections.Counter()
ex = []
for line in open(p, encoding='utf-8'):
    e = json.loads(line); n += 1
    w = e['word']; pos[e['pos']] += 1
    if ' ' in w or '-' in w: sp += 1; continue
    if not re.fullmatch(r'[ऀ-ॿ]+', w): latin += 1; continue
    senses = e.get('senses', [])
    gl = [g for s in senses for g in s.get('glosses', []) if 'form_of' not in s and 'alt_of' not in s]
    if any('form_of' in s or 'alt_of' in s for s in senses) and not gl: formof += 1; continue
    if not gl: noglo += 1; continue
    lem += 1
    for s in senses:
        for c in s.get('categories', []):
            cats[c.get('name') if isinstance(c, dict) else c] += 1
        for t in s.get('topics', []): topics[t] += 1
    if len(ex) < 15: ex.append((w, e['pos'], gl[:2], [f['form'] for f in e.get('forms', []) if 'romanization' in f.get('tags', [])][:1]))
print('entries', n, 'lemma-like with glosses', lem, 'spaces', sp, 'nondeva', latin, 'formof', formof, 'noglosses', noglo)
print(pos.most_common())
print([c for c in cats.most_common(60)])
print(topics.most_common(40))
for x in ex: print(x)
