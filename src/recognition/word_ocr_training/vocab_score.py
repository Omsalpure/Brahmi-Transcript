"""Phase 7 step 2: score and categorise candidates (familiarity, category, exclusion reasons).

    .venv\\Scripts\\python.exe -I -X utf8 src\\recognition\\word_ocr_training\\vocab_score.py

Familiarity = wordfreq Zipf frequency of the English head term (Marathi has no wordfreq list).
Category = Wiktionary topical category when present, else the WordNet lexicographer file of the English head term.
Writes datasets/word_ocr/vocab_scored.jsonl.
"""
import sys, json, re, collections
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'src'))
import wordfreq                                                    # noqa: E402
import nltk                                                        # noqa: E402
nltk.data.path.insert(0, r'D:/dl_p7/nltk_data')
from nltk.corpus import wordnet as wn                              # noqa: E402

D = ROOT / 'datasets/word_ocr'
CATS = ['household', 'food_farming', 'body_people', 'nature', 'actions', 'qualities', 'places_trade', 'numbers_time_function', 'other']
WIKI_CAT = [  # (substring of a Wiktionary category, category)
    ('Clothing', 'household'), ('Furniture', 'household'), ('Tools', 'household'), ('Containers', 'household'), ('Jewelry', 'household'),
    ('Musical instruments', 'household'), ('Kitchenware', 'household'), ('Cooking', 'food_farming'), ('Foods', 'food_farming'),
    ('Fruits', 'food_farming'), ('Vegetables', 'food_farming'), ('Spices', 'food_farming'), ('Beverages', 'food_farming'),
    ('Grains', 'food_farming'), ('Agriculture', 'food_farming'), ('Dairy', 'food_farming'), ('Sweets', 'food_farming'),
    ('Anatomy', 'body_people'), ('Family', 'body_people'), ('Occupations', 'body_people'), ('People', 'body_people'),
    ('Body', 'body_people'), ('Animals', 'nature'), ('Birds', 'nature'), ('Mammals', 'nature'), ('Insects', 'nature'), ('Fish', 'nature'),
    ('Reptiles', 'nature'), ('Trees', 'nature'), ('Flowers', 'nature'), ('Plants', 'nature'), ('Weather', 'nature'),
    ('Celestial', 'nature'), ('Water', 'nature'), ('Colors', 'qualities'), ('Emotions', 'qualities'), ('Places in', 'places_trade'),
    ('Cities in', 'places_trade'), ('Countries', 'places_trade'), ('Rivers', 'places_trade'), ('Buildings', 'places_trade'),
    ('Money', 'places_trade'), ('Trade', 'places_trade'), ('Vehicles', 'places_trade'), ('Transport', 'places_trade'),
    ('Units of time', 'numbers_time_function'), ('Days of the week', 'numbers_time_function'), ('Months', 'numbers_time_function'),
    ('cardinal numbers', 'numbers_time_function'), ('ordinal numbers', 'numbers_time_function'), ('Directions', 'numbers_time_function'),
    ('pronouns', 'numbers_time_function'), ('postpositions', 'numbers_time_function'), ('conjunctions', 'numbers_time_function'),
    ('given names', 'other'), ('surnames', 'other')]
LEX = {'noun.artifact': 'household', 'noun.food': 'food_farming', 'noun.body': 'body_people', 'noun.person': 'body_people',
       'noun.animal': 'nature', 'noun.plant': 'nature', 'noun.phenomenon': 'nature', 'noun.object': 'nature', 'noun.substance': 'nature',
       'noun.feeling': 'qualities', 'noun.attribute': 'qualities', 'noun.location': 'places_trade', 'noun.possession': 'places_trade',
       'noun.time': 'numbers_time_function', 'noun.quantity': 'numbers_time_function', 'noun.group': 'body_people',
       'noun.state': 'qualities', 'noun.act': 'other', 'noun.event': 'other', 'noun.communication': 'other', 'noun.cognition': 'other',
       'noun.shape': 'qualities', 'noun.relation': 'other', 'noun.process': 'other', 'noun.motive': 'qualities', 'noun.Tops': 'other'}
FARMING = {'farm', 'farmer', 'field', 'plough', 'plow', 'harvest', 'crop', 'seed', 'sow', 'well', 'bullock', 'ox', 'cow', 'buffalo',
           'grain', 'wheat', 'rice', 'millet', 'sugarcane', 'cotton', 'manure', 'irrigation', 'sickle', 'hoe', 'granary', 'orchard',
           'garden', 'gardener', 'cattle', 'dairy', 'milk', 'butter', 'ghee', 'curd', 'yogurt', 'flour', 'jaggery', 'sugar', 'salt', 'oil'}
HOUSEHOLD_HYPER = ('container', 'device', 'clothing', 'garment', 'furniture', 'utensil', 'tool', 'covering', 'implement',
                   'instrumentality', 'decoration', 'jewelry', 'footwear', 'headdress', 'fabric', 'equipment', 'vessel', 'toy', 'box',
                   'bag', 'paper', 'lamp', 'source_of_illumination')
BODY_STATE = {'symptom.n.01', 'pathological_state.n.01', 'injury.n.01', 'physical_condition.n.01', 'ill_health.n.01'}
FUNCTION_POS = {'pron', 'postp', 'conj', 'det', 'particle', 'num'}
PRAKRIT_POS = {'n': 'noun', 'nf': 'noun', 'ni': 'noun', 'nu': 'noun', 'name': 'name', 'adj': 'adj', 'pron': 'pron', 'ind': 'adv',
               'num': 'num', 'v': 'verb'}
TECH = {'sciences', 'medicine', 'natural-sciences', 'mathematics', 'linguistics', 'law', 'physical-sciences', 'geometry', 'grammar',
        'astronomy', 'astrology', 'mysticism', 'pathology', 'chemistry', 'physics', 'philosophy', 'biblical', 'human-sciences',
        'biology', 'botany', 'card-games', 'board-games', 'broadcasting', 'government', 'finance', 'politics', 'Islam', 'religion',
        'Hinduism', 'Buddhism', 'music', 'media', 'television', 'film'}


def head(en, pos):
    t = en.split('|')[0].split(';')[0].split(',')[0].strip()
    t = re.sub(r'\([^)]*\)', '', t).strip()
    if pos != 'name':
        t = re.sub(r'^(to|a|an|the|be) ', '', t, flags=re.I)
    return t.strip()


def zipf(term):
    if not term:
        return 0.0
    ws = term.split()
    return min(wordfreq.zipf_frequency(w, 'en') for w in ws) if len(ws) <= 2 else 0.0


def category(pos, term, cats):
    for sub, c in WIKI_CAT:
        if any(sub in x for x in cats):
            return c, 'wiktionary:' + sub
    if pos == 'verb':
        return 'actions', 'pos'
    if pos in ('adj',):
        return 'qualities', 'pos'
    if pos in FUNCTION_POS or pos == 'adv':
        return 'numbers_time_function', 'pos'
    if pos == 'name':
        return 'other', 'pos'
    if term.lower() in FARMING:
        return 'food_farming', 'farming word'
    ss = wn.synsets(term.replace(' ', '_'), pos=wn.NOUN)
    if ss:
        lxs = [x.lexname() for x in ss[:4]]
        if 'noun.food' in lxs:
            return 'food_farming', 'wordnet:noun.food (any of the first 4 senses)'
        if {'color.n.01', 'color.n.02'} & {x.name() for x in ss[:4]}:
            return 'qualities', 'wordnet:color'     # British 'colour' starts with coloring_material (noun.substance)
        # an artifact among the first 4 senses makes a household word, unless the main sense is a living thing or a natural
        # phenomenon, event or place ('flood' is not household because of 'floodlight')
        if 'noun.artifact' in lxs and ss[0].lexname() not in ('noun.animal', 'noun.plant', 'noun.body', 'noun.person',
                                                               'noun.phenomenon', 'noun.event', 'noun.location'):
            art = next(x for x in ss[:4] if x.lexname() == 'noun.artifact')
            nm = ' '.join(h.name() for h in art.closure(lambda x: x.hypernyms()))
            if any(k in nm for k in HOUSEHOLD_HYPER) and not any(k in nm for k in ('building', 'conveyance', 'way.n')):
                return 'household', 'wordnet:noun.artifact (household type)'
        lx = ss[0].lexname()
        if lx == 'noun.Tops':           # a unique beginner ('animal', 'person', 'food'): file it like most of its hyponyms
            sub = collections.Counter(h.lexname() for h in ss[0].hyponyms() if h.lexname() != 'noun.Tops').most_common()
            # only a clear winner: hyponyms() comes back in no fixed order, so a tie would make the category random
            if sub and sub[0][0] in LEX and (len(sub) == 1 or sub[0][1] > sub[1][1]):
                return LEX[sub[0][0]], f'wordnet:noun.Tops ({ss[0].name()} -> hyponyms {sub[0][0]})'
        if lx == 'noun.state':          # bodily conditions (scar, wound, fever, disease) are body words, not qualities
            hyp = {ss[0].name()} | {h.name() for h in ss[0].closure(lambda x: x.hypernyms())}
            if hyp & BODY_STATE:
                return 'body_people', 'wordnet:noun.state (bodily condition)'
        if lx == 'noun.artifact':
            nm = ' '.join(h.name() for s in ss[:1] for h in s.closure(lambda x: x.hypernyms()))
            if any(k in nm for k in ('building', 'structure', 'conveyance', 'vehicle', 'way.n', 'road')):
                return 'places_trade', 'wordnet:' + lx
        return LEX.get(lx, 'other'), 'wordnet:' + lx
    return 'other', 'none'


def main():
    out = []
    for line in open(D / 'vocab_candidates_marathi.jsonl', encoding='utf-8'):
        r = json.loads(line)
        s0 = r['senses'][0]; pos = s0['pos']
        term = head(s0['en'], pos)
        tech = all(set(s['topics']) & TECH for s in r['senses'])
        compound = any(re.search(r'(?i)\bcompound of\b|\+', e) for e in r['etym']) or any('compound terms' in c for c in r['cats'])
        z = zipf(term)
        cat, why = category(pos, term, r['cats'])
        out.append(dict(r, pos0=pos, term=term, zipf=round(z, 2), category=cat, cat_basis=why, technical=tech, compound=compound,
                        n_aks=len([c for c in r['brahmi'] if 0x11005 <= ord(c) <= 0x11037])))
    for line in open(D / 'vocab_candidates_prakrit.jsonl', encoding='utf-8'):
        r = json.loads(line)
        pos = PRAKRIT_POS.get(r['pos'], 'noun')
        term = head(r['en'], pos)
        cat, why = category(pos, term, [])
        out.append(dict(r, pos0=pos, term=term, zipf=round(zipf(term), 2), category=cat, cat_basis=why, technical=False, compound=False,
                        n_aks=len([c for c in r['brahmi'] if 0x11005 <= ord(c) <= 0x11037])))
    with open(D / 'vocab_scored.jsonl', 'w', encoding='utf-8') as fh:
        for r in out:
            fh.write(json.dumps(r, ensure_ascii=False, default=list) + '\n')
    ok = [r for r in out if not r['technical'] and not r['compound'] and r['zipf'] >= 3.0]
    print('scored', len(out), 'eligible (zipf>=3, not technical/compound)', len(ok))
    print(collections.Counter(r['category'] for r in ok))
    print(collections.Counter(r['category'] for r in out))


if __name__ == '__main__':
    main()
