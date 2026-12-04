"""One inference path for the desktop app and the CLI.

    translate_text(text)                      Text mode: Unicode Brahmi (or IAST) -> English (+ Marathi)
    translate_image(path, ocr=PageOCR())      Image mode: full photo -> OCR reading -> English + Marathi

Both return a plain dict (JSON-serialisable) with the same keys from translate.translate_tokens: 'reading' (Roman and
Devanagari script conversion, always present), 'kind' ('translation' | 'name' | 'reading'), 'english' / 'marathi'
(only for kind 'translation'), 'notes', 'words', and diagnostics such as 'coverage' (never shown as a percentage in
the app). Image mode also returns the OCR lines and diagnostics.
"""
import json, time
from pathlib import Path

from . import paths
from .script import text_to_tokens, iast_display, brahmi_display
from .translate import translate_tokens, TranslationError


def translate_text(text, language='auto'):
    t = time.perf_counter()
    text = (text or '').strip()
    if not text:
        raise TranslationError('Type or paste Brahmi text first.')
    looks_english = _english_words(text)
    if looks_english:
        raise TranslationError('This looks like English, not Brahmi: ' + ', '.join(looks_english[:4]) + '. '
                               'Paste Unicode Brahmi (𑀥𑀁𑀫), type Devanagari or IAST, or tick "Type Brahmi with Latin keys" '
                               'and type the sounds (dhaMma).')
    toks = text_to_tokens(text)
    res = translate_tokens(toks, mode='text', language=language)
    for k, line in enumerate(text.split('\n')):   # one English line inside Brahmi input: read as letters, but said so
        eng = _english_words(line)
        if eng:
            res.setdefault('notes', []).append(f'Line {k + 1} looks like English ({", ".join(eng[:3])}): it was read letter by '
                                               'letter and is not a Brahmi word.')
    res.update(mode='text', input_text=text, seconds=round(time.perf_counter() - t, 3))
    return res


def _english_words(text):
    """Words of a Latin-letter input that are everyday English (frequent in English, no Prakrit analysis, no IAST
    diacritics). Returns them when they make up most of the input (at least two, at least half of the words of three or
    more letters): such an input is an English sentence, not a transliteration, and is refused instead of being
    'read' letter by letter as Prakrit."""
    import re
    if re.search(r'[\U00011000-\U0001107Fऀ-ॿ]', text):
        return []
    words = [w for w in re.findall(r"[A-Za-z]+", text) if len(w) >= 3]
    if len(words) < 2:
        return []
    try:
        from wordfreq import zipf_frequency
    except ImportError:
        return []
    from .prakrit import analyse
    eng = [w for w in words if zipf_frequency(w.lower(), 'en') >= 4.5 and not analyse(w.lower())]
    return eng if len(eng) >= 2 and len(eng) * 2 >= len(words) else []


def translate_image(path, ocr, log=lambda s: None, save_dir=None, cancelled=lambda: False, language='auto'):
    """Raises page_ocr.OCRError when no text can be found; otherwise returns a result dict."""
    t = time.perf_counter()
    toks, diag = ocr.run(path, log=log, save_dir=save_dir, cancelled=cancelled)
    res = dict(mode='image', input_image=str(path), raw_iast=iast_display(toks), raw_brahmi=brahmi_display(toks),
               ocr_lines=[l['raw_iast'] for l in diag['lines']], ocr_lines_brahmi=[l['raw_brahmi'] for l in diag['lines']],
               n_aksharas=diag['n_aksharas'], n_gaps=diag['n_gaps'], n_uncertain=diag['n_uncertain'])
    t_tr = time.perf_counter()
    try:
        tr = translate_tokens(toks, mode='image', language=language)
        res.update(tr)
        res['translation_error'] = None
    except TranslationError as e:
        res.update(english=None, marathi=None, translation_error=str(e))
    res['seconds_translate'] = round(time.perf_counter() - t_tr, 3)
    res['seconds_total'] = round(time.perf_counter() - t, 3)
    res['ocr_timing_seconds'] = diag['timing_seconds']
    res['diagnostics'] = diag
    if save_dir:
        out = {k: v for k, v in res.items() if k != 'diagnostics'}
        Path(save_dir, 'result.json').write_text(json.dumps(out, indent=2, ensure_ascii=False, default=list), encoding='utf-8')
    return res


def new_run_dir(prefix='run'):
    d = paths.user_dir() / 'runs' / f'{prefix}_{time.strftime("%Y%m%d_%H%M%S")}_{int(time.perf_counter() * 1000) % 1000:03d}'
    d.mkdir(parents=True, exist_ok=True)
    return d


def default_engine():
    """'phase6' when models/inscription_ocr/selected/selected.json exists, else 'phase5', 'phase4', 'phase3'.
    Override with BRAHMI_ENGINE=phase3|phase4|phase5|phase6 (older engines are kept for comparison)."""
    import os
    e = os.environ.get('BRAHMI_ENGINE', '').strip().lower()
    if e in ('phase3', 'phase4', 'phase5', 'phase6'):
        return e
    model_dirs = {'phase6': 'inscription_ocr', 'phase5': 'page_ocr', 'phase4': 'glyph_detector'}
    for name in ('phase6', 'phase5', 'phase4'):
        if (paths.ROOT / 'models' / model_dirs[name] / 'selected' / 'selected.json').exists():
            return name
    return 'phase3'


def make_ocr(engine=None):
    engine = engine or default_engine()
    if engine in ('phase5', 'phase6'):
        from .learned_ocr5 import LearnedOCR5
        model_dir = 'page_ocr' if engine == 'phase5' else 'inscription_ocr'
        return LearnedOCR5(f'models/{model_dir}/selected')
    if engine == 'phase4':
        from .learned_ocr import LearnedOCR
        return LearnedOCR()
    from .page_ocr import PageOCR
    return PageOCR()
