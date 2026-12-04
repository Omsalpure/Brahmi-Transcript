"""Brahmi Transcript command line (same inference path as the desktop app).

    .venv\\Scripts\\python.exe -I -X utf8 tools\\brahmi_cli.py text "<Unicode Brahmi or IAST>"
    .venv\\Scripts\\python.exe -I -X utf8 tools\\brahmi_cli.py image <photo.jpg> [--out results\\app_cli\\<name>]
"""
import sys, json, argparse, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from brahmi_transcript.pipeline import translate_text, translate_image
from brahmi_transcript.translate import TranslationError
from brahmi_transcript.page_ocr import OCRError


def main():
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='cmd', required=True)
    a1 = sub.add_parser('text'); a1.add_argument('text')
    a2 = sub.add_parser('image'); a2.add_argument('photo'); a2.add_argument('--out')
    a2.add_argument('--engine', choices=['phase3', 'phase4', 'phase5'], help='default: phase5 if its selected models exist')
    a = ap.parse_args()
    try:
        if a.cmd == 'text':
            r = translate_text(a.text)
            print('reading (Roman)     :', r['reading']['roman']); print('reading (Devanagari):', r['reading']['devanagari'])
            print('kind                :', r['kind'])
            print('English             :', r['english']); print('Marathi             :', r['marathi'])
            for n in r['notes']:
                print('note                :', n)
        else:
            out = Path(a.out) if a.out else Path('results') / 'app_cli' / f'{Path(a.photo).stem}_{time.strftime("%Y%m%d_%H%M%S")}'
            out.mkdir(parents=True, exist_ok=True)
            from brahmi_transcript.pipeline import make_ocr
            t = time.perf_counter(); ocr = make_ocr(a.engine); t_load = time.perf_counter() - t
            print('engine:', getattr(ocr, 'engine', 'phase3_classical'))
            r = translate_image(a.photo, ocr, log=lambda s: print('..', s), save_dir=out)
            for i, l in enumerate(r['ocr_lines'], 1):
                print(f'OCR line {i}:', l)
            if r.get('translation_error'):
                print('Translation not produced:', r['translation_error'])
            else:
                print('reading (Roman)     :', r['reading']['roman']); print('reading (Devanagari):', r['reading']['devanagari'])
                print('kind                :', r['kind'])
                print('English             :', r['english']); print('Marathi             :', r['marathi'])
            print(f"aksharas {r['n_aksharas']}, gaps {r['n_gaps']}, uncertain {r['n_uncertain']}; model load {t_load:.1f}s, "
                  f"run {r['seconds_total']:.1f}s; diagnostics: {out}")
    except (TranslationError, OCRError) as e:
        print('ERROR:', e); sys.exit(2)


if __name__ == '__main__':
    main()
