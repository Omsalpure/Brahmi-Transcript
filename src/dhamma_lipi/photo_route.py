"""One-word / name photos in Translate -> Image, using the same word reader and vocabulary as Word Lookup -> Photo.

Translate reads every photo with the general page OCR first (brahmi_transcript.pipeline.translate_image). For a photo
that holds a single short line (or where the page OCR found no text), word_result() also runs the Word Lookup reader
(WordOCR.read + respond.photo_response, the shared instance of dhamma_lipi.app.get_word_ocr) and its decision rules
(gap thresholds, margin, minimum reading probability: models/word_ocr/selected/selected.json). Only a confident
result is used: every word confirmed as a list word or a listed name, one line, at most MAX_WORDS words. Anything else
(unreadable, two possible words, not in the list, several lines) leaves the general Translate result unchanged, so the
3,000-word list never limits general translation and a fragment is never shown as an inscription's translation.

Source language: 'auto' uses every list entry; 'prakrit' only attested Ashokan Prakrit entries and names; Later Prakrit,
Old Tamil and Sanskrit never use the word list (it holds Marathi and Ashokan Prakrit words only).
"""
from .respond import photo_response, _cards

MAX_WORDS = 3               # a "word photo": one line of at most this many words
MAX_PAGE_AKSHARAS = 14      # ... and the general OCR found at most this many signs on that one line


def eligible(page_res):
    """page_res: translate_image() result, or None when the page OCR found no text."""
    if page_res is None:
        return True
    diag = page_res.get('diagnostics') or {}
    n_lines = diag.get('n_lines', len(page_res.get('ocr_lines') or []))
    return n_lines <= 1 and (page_res.get('n_aksharas') or 0) <= MAX_PAGE_AKSHARAS


def _language_ok(item, language):
    if language in (None, '', 'auto'):
        return True
    if language == 'prakrit':
        return item['kind'] == 'name' or (item.get('source_language') or '').startswith('Ashokan')
    return False


def word_result(path, word_ocr, vocab, language='auto', page_res=None, cancelled=lambda: False, lock=None):
    """-> (result dict for the Translate cards, or None, diagnostics dict). The result has kind 'word' or 'name'."""
    diag = dict(route='word_photo', eligible=eligible(page_res), language=language)
    if not diag['eligible'] or language not in (None, '', 'auto', 'prakrit'):
        diag['used'] = False; diag['why'] = 'not a one-line word photo' if not diag['eligible'] else 'language has no word list'
        return None, diag
    if lock is not None:
        with lock:
            res = word_ocr.read(path, cancelled=cancelled)
    else:
        res = word_ocr.read(path, cancelled=cancelled)
    pr = photo_response(res, vocab)
    items = pr.get('items') or []
    n_lines = ((res.get('diagnostics') or {}).get('n_lines')) or 0
    diag.update(lookup_status=pr.get('status'), lookup_items=[(i.get('entry_id'), i.get('dhamma_lipi'), i.get('status')) for i in items],
                n_lines=n_lines, words=[(w.get('reading_brahmi'), w.get('status')) for w in res.get('words', [])])
    confident = (pr.get('status') == 'ok' and items and len(items) <= MAX_WORDS and n_lines <= 1
                 and all(i['status'] in ('found', 'name') for i in items))
    if not confident:
        diag['used'] = False; diag['why'] = 'no confident list word or name'
        if any(i['status'] == 'ambiguous' for i in items):
            diag['ambiguous'] = [[a['roman'] for a in i.get('alternatives', [])] for i in items if i['status'] == 'ambiguous']
        return None, diag
    if not all(_language_ok(i, language) for i in items):
        diag['used'] = False; diag['why'] = 'the matched entry is not in the selected source language'
        return None, diag
    en, mr = _cards(items)
    names = [i for i in items if i['kind'] == 'name']
    kind = 'name' if names and len(names) == len(items) else 'word'
    reading = dict(brahmi=' '.join(i['dhamma_lipi'] for i in items), roman=' '.join(i.get('roman_iast') or i['roman'] for i in items),
                   devanagari=' '.join(i['devanagari'] for i in items))
    notes = []
    for i in items:
        if i['kind'] == 'name':
            notes.append(f"Name from the names list: {i['roman']} ({i['devanagari']}).")
        else:
            hist = (i.get('status_hist') or '').lower()
            origin = 'attested Ashokan Prakrit' if hist.startswith('historical') else 'modern Marathi word written in Brahmi'
            notes.append(f"Word from the 3,000-word list: {i['roman']} ({i['entry_id']}, {origin}).")
    diag['used'] = True
    out = dict(kind=kind, english=en, marathi=mr, reading=reading, reading_iast=reading['roman'], reading_devanagari=reading['devanagari'],
               notes=notes, language=language if language not in (None, '') else 'auto', route='word_photo',
               word_items=[{k: i.get(k) for k in ('kind', 'status', 'entry_id', 'dhamma_lipi', 'roman', 'devanagari', 'english', 'marathi',
                                                  'source_language', 'status_hist')} for i in items])
    return out, diag
