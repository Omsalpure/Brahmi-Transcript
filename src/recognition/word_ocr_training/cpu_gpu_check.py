"""Photo mode gives the same decisions on GPU and CPU (the app falls back to the CPU after a CUDA out-of-memory error).

    .venv\Scripts\python.exe -I -X utf8 src\recognition\word_ocr_training\cpu_gpu_check.py --n 40
Reads the first N dev images (tests/p7_images/dev) with WordOCR on CUDA, then with WordOCR.to_cpu(), and compares the
response status, the matched entry ids / name and the raw reading. Writes results/phase7/cpu_gpu_check.json.
"""
import sys, csv, json, argparse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'src'))
from dhamma_lipi.vocab import default_vocabulary     # noqa: E402
from dhamma_lipi.word_ocr import WordOCR             # noqa: E402
from dhamma_lipi.respond import photo_response       # noqa: E402


def key(res, V):
    r = photo_response(res, V)
    return dict(status=r['status'], items=[(i['status'], i.get('entry_id')) for i in r['items']],
                reading=' '.join(w['reading_brahmi'] for w in res.get('words') or []))


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--n', type=int, default=40); a = ap.parse_args()
    d = ROOT / 'tests' / 'p7_images' / 'dev'
    rows = list(csv.DictReader(open(d / 'expected.csv', encoding='utf-8')))[::max(1, 410 // a.n)][:a.n]
    V = default_vocabulary(); o = WordOCR(V)
    gpu = [key(o.read(d / r['file']), V) for r in rows]
    o.to_cpu()
    cpu = [key(o.read(d / r['file']), V) for r in rows]
    diff = [dict(file=r['file'], gpu=g, cpu=c) for r, g, c in zip(rows, gpu, cpu) if (g['status'], g['items']) != (c['status'], c['items'])]
    rd = sum(g['reading'] != c['reading'] for g, c in zip(gpu, cpu))
    out = dict(images=len(rows), decision_differences=len(diff), reading_differences=rd, differences=diff)
    (ROOT / 'results' / 'word_ocr_training' / 'cpu_gpu_check.json').write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding='utf-8')
    print(json.dumps({k: v for k, v in out.items() if k != 'differences'}))


if __name__ == '__main__':
    main()
