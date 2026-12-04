"""Dhamma Lipi response formatting: one UI-neutral result structure for Text and Photo mode (and a later Android app).

text_response(text) / photo_response(path) return
  dict(status, message, items, english, marathi, diagnostics)
    status   'ok' | 'empty' | 'not_found' | 'no_text' | 'unreadable'
    message  short feedback for the main screen when the user needs to act ('' when the results speak for themselves)
    items    one per input word or full name, in input order:
             dict(kind='word'|'name', status, dhamma_lipi, roman, devanagari, english, marathi, entry_id, note)
    english / marathi   the text of the two result cards (one line per item)
    diagnostics         raw OCR, alternatives, scores, lookup keys - for the Diagnostics view and the saved log only
"""
from .vocab import default_vocabulary, SENSE_SEP

NOT_IN_LIST_EN = 'not in the 3,000-word list'
NOT_IN_LIST_MR = '३,००० शब्दांच्या यादीत नाही'
UNREADABLE_MARK = '—'                          # Word card placeholder for a photo word that could not be read
NO_MATCH_EN = 'no matching word in the 3,000-word list'    # photo: the letters read match no list word (may be a misread)
NO_MATCH_MR = '३,००० शब्दांच्या यादीत जुळणारा शब्द नाही'
NAME_EN = 'name'                               # a full name has no dictionary meaning; the cards say "name" / "नाव"
NAME_MR = 'नाव'
_PLAIN = str.maketrans('āīūṛṝḷṅñṭḍṇśṣṃḥĀĪŪṚṜḶṄÑṬḌṆŚṢṂḤ', 'aiurrlnntdnssmhAIURRLNNTDNSSMH')


def plain_roman(roman):
    """Everyday Latin spelling of a name (Sāī Sālpure -> Sai Salpure); the IAST form stays in roman_iast."""
    return (roman or '').translate(_PLAIN)


def _senses(s):
    return [x.strip() for x in (s or '').split(SENSE_SEP) if x.strip()]


def entry_item(row, status='found', query=None):
    en = _senses(row['english']); mr = _senses(row['marathi'])
    return dict(kind='word', status=status, entry_id=row['entry_id'], dhamma_lipi=row['dhamma_lipi'], roman=row['roman'],
                devanagari=row.get('devanagari', ''), english='; '.join(en), marathi='; '.join(mr),
                source_language=row.get('source_language', ''), status_hist=row.get('status', ''), query=query,
                note='spelling variant of the list word' if status == 'variant' else '')


def name_item(n, query=None, variant=False):
    return dict(kind='name', status='name', entry_id=n['name_id'], dhamma_lipi=n['dhamma_lipi'], roman=plain_roman(n['roman']),
                roman_iast=n['roman'], devanagari=n['devanagari'], english=NAME_EN, marathi=NAME_MR, query=query,
                note='spelling variant of the name' if variant else '')


def _reading(brahmi):
    """Brahmi -> (roman, devanagari) reading of the text itself (no lexicon)."""
    from brahmi_transcript.script import brahmi_to_tokens, iast_display, devanagari_display
    toks = brahmi_to_tokens(brahmi or '')
    return iast_display(toks), devanagari_display(toks)


def _mr_line(dev, marathi, sep=' — '):
    return dev if marathi == dev else f"{dev}{sep}{marathi}"           # a Marathi word is its own meaning


def _cards(items):
    en, mr = [], []
    for it in items:
        head = it['roman'] or it.get('query') or it['dhamma_lipi']
        if it['kind'] == 'name':
            en.append(f"{it['roman']} — {NAME_EN}"); mr.append(f"{it['devanagari']} — {NAME_MR}")
        elif it['status'] in ('found', 'variant'):
            en.append(f"{head} — {it['english']}")
            mr.append(_mr_line(it['devanagari'] or head, it['marathi']))
        elif it['status'] == 'ambiguous':
            # head = what was typed/read (its own reading, Devanagari on the Marathi card); each alternative names its
            # own spelling, since the alternatives differ (e.g. only in vowel length)
            q_rom, q_dev = _reading(it.get('query')) if it.get('query') else (head, it['devanagari'] or head)
            alts = it['alternatives']
            en.append(f"{q_rom or head} — " + ' / or / '.join(f"{x['roman']}: {x['english']}" for x in alts))
            mr.append(f"{q_dev or it['devanagari'] or head} — "
                      + ' / किंवा / '.join(_mr_line(x['devanagari'] or x['roman'], x['marathi'], ': ') for x in alts))
        elif it['status'] == 'no_match':
            en.append(f"{head} — {NO_MATCH_EN}"); mr.append(f"{it.get('devanagari') or head} — {NO_MATCH_MR}")
        else:
            en.append(f"{head} — {NOT_IN_LIST_EN}"); mr.append(f"{it.get('devanagari') or head} — {NOT_IN_LIST_MR}")
    return '\n'.join(en), '\n'.join(mr)


def _unknown_item(brahmi, query=None):
    from brahmi_transcript.script import brahmi_to_tokens, iast_display, devanagari_display
    toks = brahmi_to_tokens(brahmi)
    return dict(kind='word', status='not_found', entry_id='', dhamma_lipi=brahmi, roman=iast_display(toks),
                devanagari=devanagari_display(toks), english='', marathi='', query=query, note='')


def text_response(text, vocab=None):
    vocab = vocab or default_vocabulary()
    empty = dict(status='empty', message='Type or paste a Dhamma Lipi word.', items=[], english='', marathi='', diagnostics={})
    if not (text or '').strip():
        return empty
    res = vocab.lookup_text(text)
    if not res:                                    # only punctuation, danda or joiners: no word to look up
        return empty
    items, diag = [], []
    for r in res:
        if r['kind'] == 'name':
            items.append(name_item(r['name'], r['query'], r.get('variant', False)))
            diag.append(dict(query=r['query'], matched='name ' + r['name']['name_id'] + (' (vowel-length variant)' if r.get('variant') else '')))
            continue
        if r['status'] in ('found', 'variant'):
            items.append(entry_item(r['entries'][0], r['status'], r['query']))
        elif r['status'] == 'ambiguous':
            it = entry_item(r['entries'][0], 'ambiguous', r['query'])
            it['alternatives'] = [entry_item(e) for e in r['entries']]
            items.append(it)
        else:
            items.append(_unknown_item(r['query'], r['query']))
        diag.append(dict(query=r['query'], status=r['status'], entry_ids=[e['entry_id'] for e in r['entries']]))
    en, mr = _cards(items)
    found = any(i['status'] in ('found', 'variant', 'name', 'ambiguous') for i in items)
    msg = '' if found else ('This word is not in the 3,000-word list.' if len(items) == 1 else 'None of these words is in the 3,000-word list.')
    return dict(status='ok' if found else 'not_found', message=msg, items=items, english=en, marathi=mr, diagnostics=dict(lookup=diag))


def photo_response(result, vocab=None):
    """result: WordOCR.read() output -> response."""
    vocab = vocab or default_vocabulary()
    if result['status'] == 'no_text':
        return dict(status='no_text', message='No Dhamma Lipi word was found in this photo. Try a closer, sharper photo with the word '
                                               'filling most of the frame.', items=[], english='', marathi='',
                    diagnostics=dict(ocr=result.get('message'), seconds=result.get('seconds')))
    items = []
    if result.get('name'):
        n = result['name']; items.append(name_item(n, n['dhamma_lipi']))
    else:
        for w in result['words']:
            if w['status'] == 'match':
                items.append(entry_item(vocab.by_id[w['entry_ids'][0]], 'found', w['reading_brahmi']))
            elif w['status'] == 'ambiguous':
                it = entry_item(vocab.by_id[w['entry_ids'][0]], 'ambiguous', w['reading_brahmi'])
                it['alternatives'] = [entry_item(vocab.by_id[e]) for e in w['entry_ids']]
                items.append(it)
            elif w['status'] == 'not_in_list':
                items.append(dict(_unknown_item(w['reading_brahmi'], w['reading_brahmi']), status='no_match'))
            else:                                    # low-confidence letters: placeholder only; the raw reading
                items.append(dict(kind='word', status='unreadable', entry_id='', dhamma_lipi=UNREADABLE_MARK, roman='',
                                  devanagari='', english='', marathi='', query=w['reading_brahmi'],  # query: Diagnostics only
                                  note='not readable; the raw reading is in Diagnostics'))
    confirmed = [i for i in items if i['status'] in ('found', 'name')]
    en, mr = _cards(confirmed)
    if confirmed:
        status = 'ok'
        msg = 'Some words could not be confirmed. Try a clearer photo for those words.' if len(confirmed) < len(items) else ''
    elif any(i['status'] == 'ambiguous' for i in items):
        status, msg = 'unreadable', ('The photo could match more than one word. Try a closer, sharper photo '
                                     'with the word filling most of the frame.')
    elif all(i['status'] == 'unreadable' for i in items):
        status, msg = 'unreadable', ('The letters could not be read clearly enough to name a word. Try a sharper, well-lit photo, '
                                     'taken straight on.')
    else:
        # the reading may be an OCR misread of a list word: describe the letters read, not the word in the photo
        status, msg = 'not_found', ('The letters read in this photo do not match any word in the 3,000-word list. '
                                    'If the photo shows a list word, try a sharper, closer photo, taken straight on.')
    return dict(status=status, message=msg, items=items, english=en, marathi=mr,
                diagnostics=dict(ocr=result.get('diagnostics'), seconds=result.get('seconds')))
