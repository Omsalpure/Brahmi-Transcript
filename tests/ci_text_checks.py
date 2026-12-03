"""Text-engine checks that need no model weights, no GPU and no display (CI-safe).

    python -I -X utf8 tests/ci_text_checks.py

Covers the translate engine (names, grammar, refusals), the 3,000-word lookup and Latin-key conversion with the
exact outputs the delivered build was verified with (docs/HANDOVER_DESKTOP.md). The OCR / photo / UI test suites
(tests/ui_run_unified.py, src/recognition/word_ocr_training/eval_word_images.py) are NOT run here: they need the model weights from
docs/MODELS_AND_DATA.md and, for the UI runs, an interactive desktop session.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / 'src'))

FAIL = []


def check(name, got, want):
    ok = got == want
    print(('PASS' if ok else 'FAIL'), name, '' if ok else f'\n  got:  {got!r}\n  want: {want!r}')
    if not ok:
        FAIL.append(name)


def main():
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    from brahmi_transcript.pipeline import translate_text
    from brahmi_transcript.translate import TranslationError
    from brahmi_transcript.phonetic import convert_text
    from dhamma_lipi.respond import text_response

    r = translate_text('𑀤𑁂𑀯𑀸𑀦𑀁𑀧𑀺𑀬𑁂 𑀧𑀺𑀬𑀤𑀲𑀺 𑀮𑀸𑀚𑀸 𑀳𑁂𑀯𑀁 𑀆𑀳𑀸')
    check('royal formula EN', r['english'], 'King Piyadasi, Beloved of the Gods, says thus.')
    check('royal formula MR', r['marathi'], 'देवानांप्रिय राजा प्रियदर्शी असे म्हणतो।')

    r = translate_text('𑀲𑀸𑀈 𑀲𑀸𑀮𑀧𑀼𑀭𑁂\n𑀲𑀩𑁂 𑀲𑀢𑁆𑀢𑀸 𑀲𑀼𑀔𑀺𑀢𑀸 𑀳𑁄𑀦𑁆𑀢𑀼\n𑀑𑀫 𑀲𑀸𑀮𑀧𑀼𑀭𑁂\n𑀲𑀩𑁂 𑀧𑀸𑀡𑀸 𑀦 𑀳𑀦𑁆𑀢𑀯𑀺𑀬𑀸')
    check('names + sentences EN', r['english'],
          'Sai Salpure\nMay all beings be happy.\nOm Salpure\nNo living being should be killed.')
    check('names + sentences MR', r['marathi'],
          'साई सालपुरे\nसर्व प्राणी सुखी होवोत।\nओम सालपुरे\nकोणत्याही प्राण्याला मारू नये।')

    r = translate_text(convert_text('sabe satta sukhita hontu'))
    check('typed satta = beings', r['english'], 'May all beings be happy.')

    r = translate_text('𑀔𑀕')
    check('two characters -> reading only', (r['kind'], r['english']), ('reading', None))

    try:
        translate_text('hello how are you today')
        check('English input refused', 'no error', 'TranslationError')
    except TranslationError as e:
        check('English input refused', 'looks like English' in str(e), True)

    check('typing dhaMma', convert_text('dhaMma'), '𑀥𑀁𑀫')
    check('typing jhAD', convert_text('jhAD'), '𑀛𑀸𑀟')

    for brahmi, en, mr in (('𑀛𑀸𑀟', 'jhāḍ — tree, plant', 'झाड'),
                           ('𑀧𑁃𑀲𑀸', 'paisā — paisa; money, wealth', 'पैसा'),
                           ('𑀓𑀸𑀭', 'kār — car', 'कार'),
                           ('𑀥𑀁𑀫', 'dhaṃma — Dhamma (moral law, righteousness)', 'धंम — धम्म')):
        res = text_response(brahmi)
        check(f'lookup {brahmi} EN', res['english'], en)
        check(f'lookup {brahmi} MR', res['marathi'], mr)
    res = text_response('𑀲𑀸𑀈 𑀲𑀸𑀮𑀧𑀼𑀭𑁂')
    check('lookup name', (res['english'], res['marathi']), ('Sai Salpure — name', 'साई सालपुरे — नाव'))
    res = text_response('𑀓𑀺𑀢𑀸𑀩𑁆')
    check('out-of-list word says so', res['status'], 'not_found')

    print(f'\n{len(FAIL)} failures' if FAIL else '\nall checks passed')
    sys.exit(1 if FAIL else 0)


if __name__ == '__main__':
    main()
