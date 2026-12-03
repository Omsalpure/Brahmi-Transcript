"""Phonetic Latin keys -> Unicode Brahmi, for live typing ("Type Brahmi" mode).

Key scheme follows the Lexilogos Brahmi keyboard (lexilogos.com/keyboard/brahmi.htm, code/car_brah.js), extended
with the Old Tamil letters of Tamil-Brahmi:
  vowels      a  aa/A/ā  i  ii/I/ī  u  uu/U/ū  e  ai  o  au   -r = ṛ  -l = ḷ̥    e- / o- = short ĕ / ŏ (Tamil-Brahmi)
  consonants  k kh g gh  G/ṅ   c ch j jh  J/ñ   T Th D Dh N (retroflex)   t th d dh n   p ph b bh m
              y r l v   sh/z/ś = ś   S/ṣ = ṣ   s h   L/ḷ = ḷ   zh/ḻ = ḻ   R/ṟ = ṟ   n2/ṉ = ṉ
              ng/ngh = ṅ+g/ṅ+gh and nj/njh = ñ+j/ñ+jh (a nasal before its stop, as in romanised Marathi
              'angaṭhī', 'pinjrā'; the g/j is kept). A bare ṅ / ñ is G / J (or ṅ / ñ).
  signs       M/ṃ = anusvara   MM = candrabindu   H/ḥ = visarga   & = virama (explicit dead consonant)
              x = zero-width non-joiner (no conjunct)   | or / = danda   || = double danda   0+ .. 9+ = Brahmi digits
A consonant without a following vowel is joined to the next consonant (conjunct). While a word is being typed its
last consonant shows a virama; when the word ends (space, punctuation, Enter) the virama goes and the inherent 'a'
remains, as on the Lexilogos keyboard. Type '&' after a consonant to keep an explicit final virama.
IAST typed with diacritics (ā ī ū ṅ ñ ṭ ṭh ḍ ḍh ṇ ś ṣ ṃ ḥ ḷ ḻ ṟ ṉ, ē/ō = e/o) is accepted too. A word that contains
an IAST diacritic is IAST, where capitals are only capitalisation: it is read in lower case (pasted 'Sāī Sālpure' =
sāī sālpure, not ṣ...). In a text that has IAST words, convert_text also reads a capitalised word without diacritics
('Om', 'OM': first letter capital and the rest lower case, or all capitals) in lower case ('Om Sālpure'); a word with
capitals inside it keeps its key meaning ('Sāī pANI' = sāī pāṇī). Otherwise capitals keep their key meaning
(A = ā, S = ṣ, O = au, ...); fold_caps=True reads capitalised words in lower case in any text (dictionary lookup retry).
"""
import re
import unicodedata

from .script import INV_CONS, INV_INDEP, INV_SIGN, VIRAMA

# Latin key sequences, longest first. Value: ('C', iast) consonant, ('C', (iast, iast)) consonant pair, ('V', iast)
# vowel, or ('S', char) sign/symbol
_KEYS = {
    'kh': ('C', 'kh'), 'gh': ('C', 'gh'), 'ch': ('C', 'ch'), 'jh': ('C', 'jh'), 'Th': ('C', 'ṭh'), 'Dh': ('C', 'ḍh'),
    'th': ('C', 'th'), 'dh': ('C', 'dh'), 'ph': ('C', 'ph'), 'bh': ('C', 'bh'), 'sh': ('C', 'ś'), 'zh': ('C', 'ḻ'),
    'ṭh': ('C', 'ṭh'), 'ḍh': ('C', 'ḍh'),
    'ngh': ('C', ('ṅ', 'gh')), 'ng': ('C', ('ṅ', 'g')), 'njh': ('C', ('ñ', 'jh')), 'nj': ('C', ('ñ', 'j')), 'n2': ('C', 'ṉ'),
    'k': ('C', 'k'), 'g': ('C', 'g'), 'G': ('C', 'ṅ'), 'ṅ': ('C', 'ṅ'), 'c': ('C', 'c'), 'j': ('C', 'j'), 'J': ('C', 'ñ'),
    'ñ': ('C', 'ñ'), 'T': ('C', 'ṭ'), 'ṭ': ('C', 'ṭ'), 'D': ('C', 'ḍ'), 'ḍ': ('C', 'ḍ'), 'N': ('C', 'ṇ'), 'ṇ': ('C', 'ṇ'),
    't': ('C', 't'), 'd': ('C', 'd'), 'n': ('C', 'n'), 'p': ('C', 'p'), 'b': ('C', 'b'), 'm': ('C', 'm'), 'y': ('C', 'y'),
    'r': ('C', 'r'), 'l': ('C', 'l'), 'v': ('C', 'v'), 'w': ('C', 'v'), 'z': ('C', 'ś'), 'ś': ('C', 'ś'), 'S': ('C', 'ṣ'),
    'ṣ': ('C', 'ṣ'), 's': ('C', 's'), 'h': ('C', 'h'), 'L': ('C', 'ḷ'), 'ḷ': ('C', 'ḷ'), 'ḻ': ('C', 'ḻ'), 'R': ('C', 'ṟ'),
    'ṟ': ('C', 'ṟ'), 'ṉ': ('C', 'ṉ'), 'q': ('C', 'k'), 'f': ('C', 'ph'),
    'aa': ('V', 'ā'), 'ai': ('V', 'ai'), 'au': ('V', 'au'), 'ii': ('V', 'ī'), 'uu': ('V', 'ū'), 'ee': ('V', 'e'),
    'oo': ('V', 'o'), 'e-': ('V', 'ĕ'), 'o-': ('V', 'ŏ'), '-r': ('V', 'ṛ'), '-l': ('V', 'ḷ̥'),
    'a': ('V', 'a'), 'A': ('V', 'ā'), 'ā': ('V', 'ā'), 'â': ('V', 'ā'), 'i': ('V', 'i'), 'I': ('V', 'ī'), 'ī': ('V', 'ī'),
    'u': ('V', 'u'), 'U': ('V', 'ū'), 'ū': ('V', 'ū'), 'e': ('V', 'e'), 'E': ('V', 'ai'), 'o': ('V', 'o'), 'O': ('V', 'au'),
    'ṛ': ('V', 'ṛ'), 'ē': ('V', 'e'), 'ō': ('V', 'o'),
    'MM': ('S', '\U00011000'), 'M': ('S', '\U00011001'), 'ṃ': ('S', '\U00011001'), 'ṁ': ('S', '\U00011001'),
    'H': ('S', '\U00011002'), 'ḥ': ('S', '\U00011002'), '&': ('S', 'VIRAMA'), 'x': ('S', '‌'),
    '||': ('S', '\U00011048'), '|': ('S', '\U00011047'), '/': ('S', '\U00011047'),
}
_KEYS.update({f'{d}+': ('S', chr(0x11066 + d)) for d in range(10)})
_ORDER = sorted(_KEYS, key=len, reverse=True)
LATIN_KEYS = set(''.join(_KEYS)) | set('0123456789+')


def _cons(c):
    return chr(INV_CONS[c])


def has_iast_marks(s):
    """True when s has a Latin letter with a diacritic (ā, Ṣ, ṭ ...): the text is IAST, not phonetic keys.
    Only Latin combining marks (U+0300-036F) count; Devanagari or Brahmi signs in a mixed paste do not."""
    return any('̀' <= ch <= 'ͯ' for ch in unicodedata.normalize('NFD', s or ''))


def convert_word(latin, final=True, iast=None):
    """One Latin word (no spaces) -> Brahmi. final=False keeps a visible virama on a trailing consonant.
    The word is read in lower case when it has IAST diacritics, or when iast=True (convert_text: the text has some)."""
    latin = unicodedata.normalize('NFC', latin)
    if iast or has_iast_marks(latin):
        latin = latin.lower()
    out, i, pending = [], 0, []          # pending: consonants (iast) waiting for a vowel

    def flush_pending(final_flag):
        nonlocal pending
        if not pending:
            return
        s = (chr(VIRAMA)).join(_cons(c) for c in pending)
        if not final_flag:
            s += chr(VIRAMA)
        out.append(s); pending = []

    while i < len(latin):
        m = next((k for k in _ORDER if latin.startswith(k, i)), None)
        if m is None:
            flush_pending(True); out.append(latin[i]); i += 1; continue
        kind, val = _KEYS[m]; i += len(m)
        if kind == 'C':
            pending.extend(val) if isinstance(val, tuple) else pending.append(val)
        elif kind == 'V':
            if pending:
                s = chr(VIRAMA).join(_cons(c) for c in pending)
                if val != 'a':
                    s += chr(INV_SIGN[val])
                out.append(s); pending = []
            else:
                out.append(chr(INV_INDEP[val]))
        else:
            if val == 'VIRAMA':
                if pending:
                    out.append(chr(VIRAMA).join(_cons(c) for c in pending) + chr(VIRAMA)); pending = []
                elif out and not out[-1].endswith(chr(VIRAMA)):
                    out[-1] += chr(VIRAMA)
                continue
            flush_pending(True if val in ('\U00011001', '\U00011000', '\U00011002') else True)
            out.append(val)
    flush_pending(final)
    return ''.join(out)


def is_capitalised(word):
    """True when the word's capitals can only be capitalisation: 'Om', 'Sālpure', 'OM' (2+ letters), not 'pANI'."""
    lets = [c for c in word if c.isalpha()]
    if not lets or not lets[0].isupper():
        return False
    return all(c.islower() for c in lets[1:]) or (len(lets) > 1 and all(c.isupper() for c in lets))


def convert_text(text, final=True, fold_caps=False):
    """Whole Latin text -> Brahmi, word by word; spaces, newlines and other characters kept as typed.
    A word is read in lower case when it has IAST diacritics, or when it is capitalised and the text has IAST words
    (pasted 'Om Sālpure') or fold_caps is set. Other words keep the key meaning of their capitals ('Sāī pANI')."""
    parts = re.split(r'(\s+)', text)
    fold = fold_caps or has_iast_marks(text)
    return ''.join(p if (not p or p.isspace()) else convert_word(p, final, fold and is_capitalised(p)) for p in parts)


def is_phonetic_key(ch):
    return bool(ch) and len(ch) == 1 and (ch in LATIN_KEYS or ch in 'āīūṛṅñṭḍṇśṣṃṁḥḷḻṟṉâ')
