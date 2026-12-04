"""Markdown tables for README_PHASE7.md from the saved reports (no models are loaded).

    .venv\\Scripts\\python.exe -I -X utf8 src\\recognition\\word_ocr_training\\report_tables.py

Reads results/phase7/test_<set>/report.json (photo battery) and results/phase7/<ui run>/ui_run.json.
OCR correctness (the raw reading equals the expected spelling) and meaning correctness (the English / Marathi card
lines are the expected word's) are separate columns; names have no dictionary meaning, so those cells are n/a.
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
R = ROOT / 'results' / 'word_ocr_training'
SETS = [('print', 'acceptance', 'Printed, every list word (Noto / Segoe)'),
        ('negatives', 'acceptance', 'Out-of-list words and text-free images'),
        ('lookalike', 'acceptance', 'Look-alike list words and near misses'),
        ('names_fresh', 'acceptance', 'Full names, fresh renders (blind)'),
        ('unseen_font', 'informational', 'Unseen font (Adinatha)'),
        ('handwriting', 'informational', 'Handwritten glyph composites'),
        ('robust', 'informational', 'Rotation, tilt, light, blur, inverted'),
        ('inscription', 'informational', 'Real inscription crops'),
        ('names', 'development', 'Names set seen during development')]
UI = [('ui_final', '1280x820, default scale'), ('ui_final_scale150', '1000x560, QT_SCALE_FACTOR=1.5'),
      ('ui_final_min', '720x540, default scale'), ('ui_final_scale150_min', '720x540, QT_SCALE_FACTOR=1.5'),
      ('after_p7app', 'before/after cases, Phase 7 app')]


def pct(x):
    return 'n/a' if x is None else f'{100 * x:.1f}%'


def main():
    print('| Group | Set | Role | Images | OCR exact | Correct word | EN correct | MR correct | Not found / unreadable / no text | Wrong word | False match (negatives) |')
    print('|---|---|---|---|---|---|---|---|---|---|---|')
    for s, role, label in SETS:
        p = R / f'test_{s}' / 'report.json'
        if not p.exists():
            print(f'| {label} | `{s}` | {role} | not run | | | | | | | |'); continue
        a = json.loads(p.read_text(encoding='utf-8'))['summary']['all']; o = a['outcomes']
        names = s.startswith('names'); nw = a['word_images']; nn = a['negative_images']
        rej = o.get('not_found', 0), o.get('unreadable', 0), o.get('no_text', 0)
        wrong = a['wrong_word'] + a['ambiguous_wrong']
        amb = o.get('ambiguous_incl_correct', 0)
        correct = f"{pct(a['word_correct_rate'])}" + (f' (+{amb} shown as two possible words)' if amb else '') if nw else 'n/a'
        print(f"| {label} | `{s}` | {role} | {a['images']} ({nw} words, {nn} negatives) | {pct(a['ocr_exact_rate']) if nw else 'n/a'} | {correct} | "
              f"{'n/a' if names or not nw else pct(a['en_correct_rate'])} | {'n/a' if names or not nw else pct(a['mr_correct_rate'])} | "
              f"{rej[0]} / {rej[1]} / {rej[2]} | {wrong} | {a['false_match']} of {nn} |")
    print()
    print('| UI run | Window | Cases | Passed | Acceptance passed | Failed cases | Wrong word |')
    print('|---|---|---|---|---|---|---|')
    for d, label in UI:
        p = R / d / 'ui_run.json'
        if not p.exists():
            print(f'| `{d}` | {label} | not run | | | | |'); continue
        j = json.loads(p.read_text(encoding='utf-8')); sm = j.get('summary') or {}
        al, ac = sm.get('all', {}), sm.get('acceptance', {})
        print(f"| `{d}` | {label} | {al.get('total')} | {al.get('passed')} | {ac.get('passed')} of {ac.get('total')} | "
              f"{', '.join(al.get('failed', [])) or 'none'} | {', '.join(sm.get('wrong_word', [])) or 'none'} |")


if __name__ == '__main__':
    main()
