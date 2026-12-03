"""Headless check of the organized repository: which code, data and model files are actually loaded, plus one typed
translation, one vocabulary lookup and the same demo photo through Word Lookup -> Photo and Translate -> Image.

    .venv\\Scripts\\python.exe -I -X utf8 tests\\probe_clone_paths.py [image] [--out report.json]

Compares the photo outputs with data/demo/word50/expected.json. Exit code 1 if any check fails or if any loaded file
lies outside this repository.
"""
import json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
argv = sys.argv[1:]
out = None
if '--out' in argv:
    i = argv.index('--out'); out = argv[i + 1]; del argv[i:i + 2]
IMG = Path(argv[0]) if argv else ROOT / 'data' / 'demo' / 'word50' / 'images' / '09_jhāḍ.png'

from brahmi_transcript import paths, pipeline
from brahmi_transcript.phonetic import convert_text
from dhamma_lipi.respond import text_response, photo_response
from dhamma_lipi.vocab import default_vocabulary, VOCAB_CSV, NAMES_CSV, SUPPLEMENT_CSV
from dhamma_lipi.word_ocr import WordOCR, SELECTED
from dhamma_lipi import photo_route

rep, ok = dict(repo_root=str(ROOT), paths_ROOT=str(paths.ROOT)), True
v = default_vocabulary()
rep['vocabulary'] = dict(words_csv=str(VOCAB_CSV), names_csv=str(NAMES_CSV), supplement_csv=str(SUPPLEMENT_CSV))

# 1. typed translation (Latin keys -> Brahmi -> English/Marathi)
t = pipeline.translate_text(convert_text('sabe satta sukhita hontu'))
rep['text_translation'] = dict(input='sabe satta sukhita hontu', english=t.get('english'), marathi=t.get('marathi'))
ok &= t.get('english', '').strip() == 'May all beings be happy.'

# 2. typed vocabulary lookup
lk = text_response(convert_text('jhaaD'), v)
rep['vocabulary_lookup'] = dict(input='jhaaD', english=lk['english'], marathi=lk['marathi'], status=lk['status'])
ok &= lk['status'] == 'ok' and 'tree' in lk['english']

# 3. same photo, both photo workflows
exp = {e['file']: e for e in json.loads((ROOT / 'data/demo/word50/expected.json').read_text(encoding='utf-8'))}
e = exp.get('images/' + IMG.name)
wocr = WordOCR(v)
res = wocr.read(str(IMG))
wl = photo_response(res, v)
ocr = pipeline.make_ocr()
page = pipeline.translate_image(str(IMG), ocr)
tr, tr_diag = photo_route.word_result(str(IMG), wocr, v, page_res=page)          # same call as the Translate worker
shown = tr or page
rep['photo'] = dict(image=str(IMG),
                    expected=e and dict(brahmi=e['brahmi'], english=e['english_card_line'], marathi=e['marathi_card_line']),
                    word_lookup=dict(brahmi=[i.get('dhamma_lipi') for i in wl['items']], english=wl['english'], marathi=wl['marathi']),
                    translate_image=dict(route='word-photo route' if tr else 'page OCR', reading=shown.get('reading'),
                                         english=shown.get('english'), marathi=shown.get('marathi'), route_diag=tr_diag))
if e:
    ok &= e['brahmi'] in rep['photo']['word_lookup']['brahmi'] and e['english_card_line'] in wl['english'] and e['marathi_card_line'] in wl['marathi']
    ok &= bool(tr) and e['brahmi'] in str(tr['reading']['brahmi']) and e['english_card_line'] in str(tr.get('english')) \
        and e['marathi_card_line'] in str(tr.get('marathi'))

# 4. model files actually loaded (absolute paths) - all must be inside this repository
sel_w = json.loads(SELECTED.read_text(encoding='utf-8'))
sel_p = json.loads((ROOT / 'models/inscription_ocr/selected/selected.json').read_text(encoding='utf-8'))
loaded = [SELECTED, ROOT / 'models/inscription_ocr/selected/selected.json', ROOT / sel_w['recognizer'], ROOT / sel_p['detector']] + \
         [ROOT / r for r in sel_p['recognizer']]
rep['engine'] = pipeline.default_engine()
rep['model_files'] = [dict(path=str(p.resolve()), exists=p.exists(), bytes=p.stat().st_size if p.exists() else None) for p in loaded]
mods = sorted({str(Path(m.__file__).resolve()) for m in list(sys.modules.values()) if getattr(m, '__file__', None)
               and any(k in m.__file__ for k in ('recognition', 'brahmi_transcript', 'dhamma_lipi', 'desktop'))})
rep['project_modules_loaded'] = mods
outside = [p for p in [x['path'] for x in rep['model_files']] + mods if not p.lower().startswith(str(ROOT).lower())]
rep['loaded_outside_repo'] = outside
ok &= not outside and all(x['exists'] for x in rep['model_files'])
rep['all_ok'] = bool(ok)
txt = json.dumps(rep, indent=1, ensure_ascii=False)
print(txt)
if out:
    Path(out).write_text(txt, encoding='utf-8')
sys.exit(0 if ok else 1)
