"""Dhamma Lipi vocabulary: load the canonical 3,000-word list and the full-name table, and look words up.

UI-independent (no Qt): Text mode, Photo mode and a later Android port use the same functions.

Spelling and matching convention (also in data/DHAMMA_LIPI_VOCABULARY.md):
  * A headword is its Unicode Brahmi spelling (NFC). One row per distinct spelling; several senses of one spelling are
    kept in that row (homographs), never split into extra rows.
  * exact key   = the spelling with ZWNJ/ZWJ removed.
  * loose key   = exact key with a nasal + virama before a stop read as anusvara, then every virama removed and
    candrabindu read as anusvara. A typed word that ends a consonant with an explicit virama, or writes a cluster
    without a conjunct (or with one), matches the same headword: keyboard 'sAlpure' (𑀲𑀸𑀮𑁆𑀧𑀼𑀭𑁂) = list spelling
    𑀲𑀸𑀮𑀧𑀼𑀭𑁂; 'alankAr' (𑀅𑀮𑀦𑁆𑀓𑀸𑀭) and Devanagari अलङ्कार = list spelling 𑀅𑀮𑀁𑀓𑀸𑀭. Only the lookup key changes;
    stored spellings are not respelled.
  * variant key = loose key with long i/u read as short. Used only when it identifies exactly one headword, and the
    result says it was a spelling variant. Full names use the same loose-then-variant order.
  * Listed alternate spellings (alt_forms) are matched like headwords and point to their headword.
  Inflected forms are not generated: a form outside the list gets the "not in the list" message.
Input text: each script run (Brahmi, Devanagari, Latin) is converted on its own, so mixed input is read whole. Latin
capitals keep their key meaning unless the text has IAST diacritics (brahmi_transcript.phonetic); a Latin word that is
only capitalised ('Om', 'OM') and finds nothing that way is retried in lower case ('Om saalpure' = om saalpure). Words are
split at spaces and punctuation (danda, Brahmi punctuation, quotes, brackets, hyphens/dashes, ZWSP/BOM). A full name
is matched only over words separated by spaces, never across a danda, comma, line break or other punctuation.
"""
import csv, re, unicodedata
from functools import lru_cache
from pathlib import Path

from brahmi_transcript.script import devanagari_to_brahmi, is_brahmi, is_devanagari

ROOT = Path(__file__).resolve().parents[2]          # repository root (code is in src/)
VOCAB_CSV = ROOT / 'data' / 'dhamma_lipi_words.csv'
NAMES_CSV = ROOT / 'data' / 'dhamma_lipi_names.csv'
SUPPLEMENT_CSV = ROOT / 'data' / 'dhamma_lipi_words_supplement.csv'   # verified additions (ids DS####), same columns
VIRAMAS = '\U00011046\U00011070'
JOINERS = '‌‍'
BRAHMI_RE = re.compile(r'[\U00011000-\U0001107F]')
SENSE_SEP = ' | '
# nasal consonant + virama before a stop = anusvara (lookup key only). Dental n (the usual typed nasal: 'alankAr',
# 'bandUk') before any stop; ṅ ñ ṇ m before a stop of their own class (aṅga, pañca, ceṇḍū, cambū); m before m
# ('dhamma' = 𑀥𑀁𑀫, 'kimmat' = 𑀓𑀺𑀁𑀫𑀢). Not n before n: अन्न 'anna' (food) and Prakrit 𑀅𑀁𑀦 'aṃna' are two words.
_V = '[\U00011046\U00011070]'
_NASAL_RE = re.compile('|'.join(
    f'{n}{_V}(?=[{s}])' for n, s in (('\U00011026', '\U00011013-\U00011016\U00011018-\U0001101B\U0001101D-\U00011020'
                                                   '\U00011022-\U00011025\U00011027-\U0001102A'),
                                     ('\U00011017', '\U00011013-\U00011016'), ('\U0001101C', '\U00011018-\U0001101B'),
                                     ('\U00011021', '\U0001101D-\U00011020'),
                                     ('\U0001102B', '\U00011027-\U0001102A\U0001102B'))))
# word separators. Horizontal space (and ZWSP/BOM) is a "weak" separator: words joined only by it can form a full name.
_SEP = (r'[\s\u200B\u2060\uFEFF\U00011047-\U0001104D|/\\,.;:!?\u0964\u0965"\'`\u00B4\u2018-\u201F\u00AB\u00BB\u2039\u203A'
        r'()\[\]{}<>\-\u2010-\u2015_\u2026\u00B7\u2022*~&+=]+')
_SEP_RE = re.compile(f'({_SEP})')
_WEAK_RE = re.compile(r'[ \t\u00A0\u1680\u2000-\u200B\u202F\u205F\u2060\u3000\uFEFF]+')


def exact_key(s):
    s = unicodedata.normalize('NFC', s or '')
    return ''.join(c for c in s if c not in JOINERS).strip()


def loose_key(s):
    k = _NASAL_RE.sub('\U00011001', exact_key(s))
    k = ''.join(c for c in k if c not in VIRAMAS)
    return k.replace('\U00011000', '\U00011001')


def variant_key(s):
    return loose_key(s).replace('\U0001103B', '\U0001103A').replace('\U0001103D', '\U0001103C') \
        .replace('\U00011008', '\U00011007').replace('\U0001100A', '\U00011009')


def _run_script(ch):
    if is_brahmi(ch):
        return 'brahmi'
    if is_devanagari(ch):
        return 'devanagari'
    base = unicodedata.normalize('NFD', ch)[0]
    if base.isascii() and base.isalpha() or ch in 'ṅñṭḍṇśṣṃṁḥḷḻṟṉ':
        return 'latin'
    return None                                    # neutral (space, punctuation, digit, joiner, mark): stays in its run


def to_brahmi(text, fold_caps=False):
    """Each script run is converted on its own: Brahmi passes through, Devanagari is converted letter for letter,
    Latin by the phonetic keys. Neutral characters (spaces, punctuation, digits, joiners) stay with the run before them.
    fold_caps: read capitalised Latin words ('Om', 'OM') in lower case instead of by the key meaning of their capitals."""
    from brahmi_transcript.phonetic import convert_text
    text = unicodedata.normalize('NFC', text or '')
    runs, cur, cur_s = [], '', None
    for ch in text:
        sc = _run_script(ch) or cur_s or 'brahmi'
        if cur_s is not None and sc != cur_s:
            runs.append((cur_s, cur)); cur = ''
        cur_s = sc; cur += ch
    if cur:
        runs.append((cur_s, cur))
    conv = {'brahmi': lambda s: s, 'devanagari': devanagari_to_brahmi, 'latin': lambda s: convert_text(s, fold_caps=fold_caps)}
    return ''.join(conv[sc](chunk) for sc, chunk in runs)


def split_words(brahmi):
    """-> [(word, joined)]: joined = the word follows the previous one across horizontal space only (a full name may
    continue). Words that are nothing but ZWJ/ZWNJ are dropped (they are invisible); they do not break a name."""
    out, weak = [], True
    for k, part in enumerate(_SEP_RE.split(brahmi or '')):
        if k % 2:                                  # separator
            weak = weak and bool(_WEAK_RE.fullmatch(part))
        elif exact_key(part):
            out.append((part, bool(out) and weak)); weak = True
    return out


class Vocabulary:
    def __init__(self, vocab_csv=VOCAB_CSV, names_csv=NAMES_CSV, supplement_csv=SUPPLEMENT_CSV):
        self.rows = list(csv.DictReader(open(vocab_csv, encoding='utf-8')))
        self.n_main = len(self.rows)                       # the 3,000-word list itself
        if supplement_csv and Path(supplement_csv).exists():
            # verified additions are looked up like list words; they never replace a main-list entry or its meaning
            have = {r['entry_id'] for r in self.rows}
            self.rows += [r for r in csv.DictReader(open(supplement_csv, encoding='utf-8')) if r['entry_id'] not in have]
        self.n_supplement = len(self.rows) - self.n_main
        self.by_id = {r['entry_id']: r for r in self.rows}
        self.exact, self.loose, self.variant = {}, {}, {}
        for r in self.rows:
            forms = [r['dhamma_lipi']] + [f for f in (r.get('alt_forms') or '').split(';') if f.strip()]
            for k, f in enumerate(forms):
                f = f.strip()
                self.exact.setdefault(exact_key(f), set()).add(r['entry_id'])
                self.loose.setdefault(loose_key(f), set()).add(r['entry_id'])
                self.variant.setdefault(variant_key(f), set()).add(r['entry_id'])
        self.names = list(csv.DictReader(open(names_csv, encoding='utf-8'))) if Path(names_csv).exists() else []
        self.name_forms = []
        for n in self.names:
            for form in (n['dhamma_lipi'], *(n.get('alt_forms') or '').split(';')):
                if form.strip():
                    self.name_forms.append((n, form.split()))
        # A spelling key is usable only when it identifies one name.
        self.name_keys, self.name_variant_keys = (
            self._name_index(key) for key in (loose_key, variant_key)
        )
        self.max_name_len = max((len(k) for k in self.name_keys), default=0)

    def _name_index(self, key):
        matches = {}
        for name, words in self.name_forms:
            matches.setdefault(tuple(map(key, words)), {})[name['name_id']] = name
        return {form: next(iter(names.values())) for form, names in matches.items() if len(names) == 1}

    # ---- single word ----
    def lookup_word(self, word):
        """-> dict(status='found'|'variant'|'ambiguous'|'not_found', entries=[rows], query=word)."""
        w = exact_key(word)
        # only an exact (or listed alternate) spelling is 'found'; a match that needs the loose key (virama / conjunct /
        # nasal ignored) can be a different real word (व्ही 'vee' vs वही 'notebook'), so it is reported as a variant
        for table, key, status in ((self.exact, exact_key, 'found'), (self.loose, loose_key, 'variant'),
                                   (self.variant, variant_key, 'variant')):
            ids = table.get(key(w)) if w else None
            if ids:
                ents = [self.by_id[i] for i in sorted(ids)]
                if len(ents) > 1:
                    return dict(status='ambiguous', entries=ents, query=word)
                return dict(status=status, entries=ents, query=word)
        return dict(status='not_found', entries=[], query=word)

    def is_word(self, brahmi):
        return bool(self.loose.get(loose_key(brahmi)))

    def _name_at(self, words):
        """Longest full name at the start of `words` (all joined by spaces) -> (length, name row, variant) or None."""
        for L in range(min(self.max_name_len, len(words)), 0, -1):
            n = self.name_keys.get(tuple(loose_key(w) for w in words[:L]))
            if n:
                return L, n, False
            n = self.name_variant_keys.get(tuple(variant_key(w) for w in words[:L]))
            if n:
                return L, n, True
        return None

    # ---- text: names first, then words, in input order ----
    def lookup_text(self, text):
        """Split input into words (spaces, newlines, punctuation); full names are matched first as word sequences,
        and only over words separated by spaces.
        -> list of items in input order: dict(kind='name', query, name, variant) | dict(kind='word', status, entries, query).
        An input with no words (only spaces, punctuation or joiners) gives []."""
        sw = split_words(to_brahmi(text or ''))
        words = [w for w, _ in sw]
        # retry reading: capitalised Latin words in lower case ('Om' = om, not auma). Used only where the key reading
        # finds nothing, and only when both readings split into the same words (else there is no retry).
        sf = split_words(to_brahmi(text or '', fold_caps=True))
        folded = [w for w, _ in sf] if [j for _, j in sf] == [j for _, j in sw] else words
        out, i = [], 0
        while i < len(words):
            j = i + 1                              # words[i:j] = the space-joined run a name may span
            while j < len(words) and j - i < self.max_name_len and sw[j][1]:
                j += 1
            hit = self._name_at(words[i:j]) if self.max_name_len else None
            if not hit and folded[i:j] != words[i:j] and self.max_name_len:
                hit = self._name_at(folded[i:j]); ws = folded
            else:
                ws = words
            if hit:
                L, n, var = hit
                out.append(dict(kind='name', query=' '.join(ws[i:i + L]), name=n, variant=var)); i += L; continue
            r = self.lookup_word(words[i])
            if r['status'] == 'not_found' and folded[i] != words[i]:
                rf = self.lookup_word(folded[i])
                r = rf if rf['status'] != 'not_found' else r
            out.append(dict(kind='word', **r)); i += 1
        return out


@lru_cache(maxsize=1)
def default_vocabulary():
    return Vocabulary()
