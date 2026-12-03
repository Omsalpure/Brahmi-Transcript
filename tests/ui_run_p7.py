"""Drive the real Dhamma Lipi window (Qt key, mouse, clipboard and drag/drop events into the actual widgets), record every
card and judge each case against its expected fields (tests/ACCEPTANCE_P7.md).

    .venv\\Scripts\\python.exe -I -X utf8 tests\\ui_run_p7.py --cases tests\\ui_cases_p7.json --out results\\word_ocr_training\\ui
    (set QT_SCALE_FACTOR=1.5 for the increased-scaling run; --size 720x540 for the minimum window)

Case kinds (all take "id", "group": "acceptance"|"informational"):
  type     "keys", optional "edits", "caps"   type Latin keys (phonetic on); edits:
           ["backspace", n] | ["undo"] | ["left", n] | ["type", "keys"] | ["select_all_type", "keys"]
  text     "text"                             set the box text (phonetic off), press Look up
  paste    "text", "phonetic"                 QClipboard.setText + Ctrl+V into the box (clipboard restored), Look up
  copy     "text"                             look up, click English and Marathi Copy, compare clipboard (restored)
  dialogs  "text"                             look up, open Diagnostics / Keyboard help / About non-modally, close them
  min_size "text"                             window at its minimum size: widgets must fit on both tabs; look up
  photo    "image"                            choose a photo, press Read photo
  drop     "image"                            QDragEnterEvent + QDropEvent with a file URL on the drop area, Read photo
  stale    "image_a", "image_b"               read A, choose B at once: A's result must never appear
Expected fields: expect_status (str or list), expect_brahmi [list spellings], expect_name [Devanagari names],
expect_not_in_list [spellings], expect_reject (+ accept_brahmi), expect_typed, expect_caps_note, expect_dialog_text.
"""
import sys, json, time, argparse, hashlib, traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / 'src'))
from PySide6.QtWidgets import QApplication, QPushButton, QPlainTextEdit, QLabel
from PySide6.QtCore import Qt, QTimer, QMimeData, QUrl, QPoint, QPointF, QRect
from PySide6.QtGui import QIcon, QDragEnterEvent, QDropEvent
from PySide6.QtTest import QTest
from brahmi_transcript import paths
from brahmi_transcript.app import STYLE, font, UI_FONT
from dhamma_lipi import app as appmod
from dhamma_lipi import respond
from dhamma_lipi.vocab import default_vocabulary, exact_key

STALL_LIMIT_MS = 250
FOUND = ('found', 'variant')
EXPECT_KEYS = ('expect_brahmi', 'expect_name', 'expect_reject')
HASHED = ['dhamma_lipi/app.py', 'dhamma_lipi/respond.py', 'dhamma_lipi/vocab.py', 'dhamma_lipi/word_ocr.py',
          'brahmi_transcript/app.py', 'brahmi_transcript/typing.py', 'brahmi_transcript/phonetic.py',
          'data/dhamma_lipi_words.csv', 'data/dhamma_lipi_names.csv']


def sha1(rel):
    p = ROOT / rel
    return hashlib.sha1(p.read_bytes()).hexdigest() if p.exists() else None


# ---------- expectations: by Dhamma Lipi spelling / Devanagari name, never by entry_id
def list_row(v, spelling):
    ids = v.exact.get(exact_key(spelling)) or set()
    return v.by_id[sorted(ids)[0]] if len(ids) == 1 else None


def name_row(v, dev):
    return next((n for n in v.names if n['devanagari'] == dev), None)


def spec_errors(v, c):
    """Errors in the case file itself: a spelling that is not exactly one list word, an unknown name."""
    e = [f'not one list word: {s}' for s in c.get('expect_brahmi', []) + c.get('accept_brahmi', []) if list_row(v, s) is None]
    e += [f'unknown name: {n}' for n in c.get('expect_name', []) if name_row(v, n) is None]
    e += [f'is a list word: {s}' for s in c.get('expect_not_in_list', []) if v.lookup_word(s)['status'] != 'not_found']
    return e


def card_has(it, en_l, mr_l):
    """The cards show this item's meanings: '<roman> — <english>' and '<devanagari> — <marathi>' (respond's format)."""
    mr_head = it['devanagari'] or it['roman']
    mr_ok = {f"{mr_head} — {it['marathi']}"} | ({mr_head} if it['marathi'] == mr_head else set())   # respond's 2 formats
    return (f"{it['roman']} — {it['english']}" in en_l, any(l in mr_ok for l in mr_l))


def evaluate(v, c, res, en, mr):
    """-> (checks, summary) for the lookup result `res` and the card texts actually shown."""
    items = (res or {}).get('items', [])
    status = (res or {}).get('status') or c.get('_status')
    found = [i['dhamma_lipi'] for i in items if i['kind'] == 'word' and i['status'] in FOUND]
    names = [i['devanagari'] for i in items if i['kind'] == 'name']
    amb = [i['dhamma_lipi'] for i in items if i['status'] == 'ambiguous']
    nil = [i['dhamma_lipi'] for i in items if i['status'] == 'not_found']
    en_l, mr_l = [l for l in en.splitlines() if l.strip()], [l for l in mr.splitlines() if l.strip()]
    chk = {}
    if 'expect_status' in c:
        st = c['expect_status']; chk['status'] = status in (st if isinstance(st, list) else [st])
    accept = c.get('accept_brahmi', [])
    if c.get('expect_reject'):
        chk['no_word_claimed'] = not ([s for s in found if s not in accept] or names or amb)
        ok_heads = [list_row(v, s)['roman'] for s in found if s in accept]     # an accepted legend word may show its meaning
        no_en, no_mr = (respond.NOT_IN_LIST_EN, respond.NO_MATCH_EN), (respond.NOT_IN_LIST_MR, respond.NO_MATCH_MR)   # photo: no_match
        chk['cards_show_no_meaning'] = (all(l.endswith(no_en) or any(l.startswith(h) for h in ok_heads) for l in en_l)
                                        and all(l.endswith(no_mr) or bool(ok_heads) for l in mr_l))
    else:
        chk['words'] = found == c.get('expect_brahmi', []) and names == c.get('expect_name', []) and not amb
        exp = [respond.entry_item(list_row(v, s)) for s in c.get('expect_brahmi', []) if list_row(v, s)]
        exp += [respond.name_item(name_row(v, n)) for n in c.get('expect_name', []) if name_row(v, n)]
        hits = [card_has(it, en_l, mr_l) for it in exp]
        chk['english_card'] = all(h[0] for h in hits); chk['marathi_card'] = all(h[1] for h in hits)
    if 'expect_not_in_list' in c:
        chk['not_in_list'] = (sorted(nil) == sorted(c['expect_not_in_list'])
                              and sum(l.endswith(respond.NOT_IN_LIST_EN) for l in en_l) == len(nil))
    allowed = set(c.get('expect_brahmi', []) + accept)
    wrong = [s for s in found if s not in allowed] + [n for n in names if n not in c.get('expect_name', [])]
    outcome = ('correct' if all(chk.values()) else 'wrong_word' if wrong else 'ambiguous' if amb
               else 'rejected' if not (found or names) else 'incomplete')
    return chk, dict(found_brahmi=found, found_names=names, ambiguous=amb, not_in_list=nil, wrong_words=wrong, outcome=outcome)


def consistent(res, banner, en):
    """Main screen agrees with the result: 'ok' shows items and meanings; anything else shows a short message."""
    if not res:
        return bool(banner)                     # nothing was looked up (empty box): a message must say so
    if res.get('status') == 'ok':
        return bool(res.get('items')) and bool(en)
    return bool(banner)


# ---------- clipboard: keep the user's content (all formats) and put it back
def clip_save(cb):
    md, keep = cb.mimeData(), QMimeData()
    for f in (md.formats() if md is not None else []):
        try:
            keep.setData(f, md.data(f))
        except Exception:  # noqa: BLE001 - an odd native format is skipped, the text formats are kept
            pass
    return keep


def clip_restore(cb, keep):
    cb.setMimeData(keep); QApplication.processEvents()      # the clipboard takes ownership of `keep`


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--cases', required=True); ap.add_argument('--out', required=True)
    ap.add_argument('--size', default='1280x820')
    a = ap.parse_args(); out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    cases = json.loads(Path(a.cases).read_text(encoding='utf-8'))
    for c in cases:                                  # older case files: expect_brahmi (a string) was the typed box text
        if isinstance(c.get('expect_brahmi'), str):
            c['expect_typed'] = c.pop('expect_brahmi')
    v = default_vocabulary()
    import ctypes
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('DhammaLipi.Test.7')
    app = QApplication(sys.argv); app.setWindowIcon(QIcon(str(paths.ASSETS / 'logo.ico')))
    app.setFont(font(UI_FONT, 10)); app.setStyleSheet(STYLE)
    w = appmod.MainWindow(); W, H = map(int, a.size.split('x')); w.resize(W, H); w.show(); QTest.qWaitForWindowExposed(w)
    cb = QApplication.clipboard()
    log = dict(started=time.strftime('%Y-%m-%d %H:%M:%S'), version=appmod.__version__, size=a.size, scale=w.devicePixelRatioF(),
               cases=a.cases, stall_limit_ms=STALL_LIMIT_MS, hashes={p: sha1(p) for p in HASHED},
               case_file_errors={c['id']: e for c in cases if (e := spec_errors(v, c))}, runs=[])
    ticks = []
    timer = QTimer(); timer.timeout.connect(lambda: ticks.append(time.perf_counter())); timer.start(50)

    def wait_idle(mode, timeout=600):
        t = time.perf_counter()
        while any(x['mode'] == mode for x in w.active.values()):
            QApplication.processEvents(); time.sleep(0.005)
            if time.perf_counter() - t > timeout:
                return False
        QApplication.processEvents(); return True

    def shot(name, widget=None):
        QApplication.processEvents(); QTest.qWait(200)
        (widget or w).grab().save(str(out / f'{name}.png'))

    def cards(prefix):
        b = getattr(w, prefix + '_banner')
        return dict(words=getattr(w, prefix + '_words').body.text(), english=getattr(w, prefix + '_en').text(),
                    marathi=getattr(w, prefix + '_mr').text(), banner=b.text() if b.isVisible() else '')

    def set_text(text, phonetic=False):
        w.tabs.setCurrentIndex(0); w.phonetic.setChecked(phonetic); w.text_in.clear(); w.text_in.setFocus()
        w.text_in.setPlainText(text)

    def lookup(rec):
        sent = w.text_in.toPlainText()
        t = time.perf_counter(); QTest.mouseClick(w.text_go, Qt.LeftButton); wait_idle('text')
        res = w.last['text']
        rec.update(sent=sent, sent_equals_box=res.get('input') == sent if res else None,
                   status=res.get('status') if res else ('empty' if w.t_banner.isVisible() else None),
                   wall_seconds=round(time.perf_counter() - t, 3), **cards('t'))
        return res

    def read_photo(rec):
        ticks.clear()                                # stall = the longest gap between 50 ms ticks while reading
        t = time.perf_counter(); QTest.mouseClick(w.photo_go, Qt.LeftButton); ok = wait_idle('photo')
        gaps = [b - a_ for a_, b in zip(ticks, ticks[1:])]
        res = w.last['photo']
        rec.update(ok=ok, status=(res or {}).get('status'), wall_seconds=round(time.perf_counter() - t, 2),
                   ui_max_stall_ms=round(1000 * max(gaps), 1) if gaps else None, **cards('p'))
        return res

    def typed(rec, c, k):
        rec['typed_brahmi'] = w.text_in.toPlainText()
        rec['typed_ok'] = rec['typed_brahmi'] == c['expect_typed'] if 'expect_typed' in c else None
        shot(f'{k:02d}_{c["id"]}_typed')

    def fits(widgets):
        """Names of widgets that are hidden or not wholly inside the window."""
        bad = []
        for name in widgets:
            x = getattr(w, name)
            r = QRect(x.mapTo(w, QPoint(0, 0)), x.size())
            if not x.isVisible() or not w.rect().contains(r) or x.height() < 20:
                bad.append(name)
        return bad

    def open_dialogs(k, c):
        res, opened = {}, []
        real_exec = appmod.TextDialog.exec

        def fake_exec(d):                            # non-modal: the test keeps control and closes it itself
            d.setModal(False); d.show(); opened.append(d); return 0

        def close_modal():                           # safety net if the app shows a modal dialog another way
            m_ = QApplication.activeModalWidget()
            if m_ is not None:
                res['modal_fallback'] = True; m_.close()
        guard = QTimer(); guard.setSingleShot(True); guard.timeout.connect(close_modal)
        appmod.TextDialog.exec = fake_exec
        try:
            buttons = {b.text(): b for b in w.findChildren(QPushButton)}
            for name, label, fn in (('diagnostics', 'Diagnostics', w._diagnostics), ('keyboard_help', 'Keyboard help', w._key_help),
                                    ('about', 'About', w._about)):
                opened.clear(); guard.start(4000)
                b = buttons.get(label)
                if b is not None and b.isVisible():
                    QTest.mouseClick(b, Qt.LeftButton)
                else:
                    fn()
                guard.stop(); QApplication.processEvents()
                if not opened:
                    res[name] = dict(opened=False); continue
                d = opened[-1]; QTest.qWaitForWindowExposed(d); shot(f'{k:02d}_{c["id"]}_{name}', d)
                txt = '\n'.join([e.toPlainText() for e in d.findChildren(QPlainTextEdit)] + [l.text() for l in d.findChildren(QLabel)])
                d.close(); QApplication.processEvents()
                want = c.get('expect_dialog_text', {}).get(name, '')
                res[name] = dict(opened=True, modal=d.isModal(), closed=not d.isVisible(), text_chars=len(txt),
                                 has_expected_text=want in txt, text_head=txt[:160])
        finally:
            appmod.TextDialog.exec = real_exec; guard.stop()
        return res

    def save_log():
        ev = [r for r in log['runs'] if r.get('pass') is not None]

        def tally(rs):
            return dict(total=len(rs), passed=sum(bool(r['pass']) for r in rs), failed=[r['id'] for r in rs if not r['pass']])
        acc = tally([r for r in ev if r.get('group', 'acceptance') == 'acceptance'])
        log['summary'] = dict(all=tally(ev), acceptance=acc, informational=tally([r for r in ev if r.get('group') == 'informational']),
                              wrong_word=[r['id'] for r in log['runs'] if r.get('outcome') == 'wrong_word'],
                              not_specified=[r['id'] for r in log['runs'] if r.get('pass') is None],
                              acceptance_target_met=acc['total'] > 0 and acc['passed'] == acc['total']
                              and not log['case_file_errors'] and not any(r.get('outcome') == 'wrong_word' for r in log['runs']))
        (out / 'ui_run.json').write_text(json.dumps(log, indent=2, ensure_ascii=False, default=str), encoding='utf-8')

    for k, c in enumerate(cases, 1):
        m = c['mode']; rec = dict(c); ticks.clear(); res = None; chk = {}; prefix = 't'
        try:
            if m == 'type':
                w.tabs.setCurrentIndex(0); w.phonetic.setChecked(True); w.text_in.clear(); w.text_in.setFocus()
                import brahmi_transcript.typing as ty
                real_caps = ty.caps_lock_on
                try:
                    if c.get('caps'):
                        ty.caps_lock_on = lambda: True      # simulated Caps Lock: keys arrive with inverted case
                    for i, part in enumerate(c['keys'].split('\n')):
                        if i:
                            QTest.keyClick(w.text_in, Qt.Key_Return)
                        QTest.keyClicks(w.text_in, part, delay=5)
                    for e in c.get('edits', []):
                        if e[0] == 'backspace':
                            for _ in range(e[1]):
                                QTest.keyClick(w.text_in, Qt.Key_Backspace)
                        elif e[0] == 'undo':
                            w.text_in.commit(); QTest.keyClick(w.text_in, Qt.Key_Z, Qt.ControlModifier)
                        elif e[0] == 'left':
                            w.text_in.commit()
                            for _ in range(e[1]):
                                QTest.keyClick(w.text_in, Qt.Key_Left)
                        elif e[0] == 'type':
                            QTest.keyClicks(w.text_in, e[1], delay=5)
                        elif e[0] == 'select_all_type':
                            w.text_in.commit(); QTest.keyClick(w.text_in, Qt.Key_A, Qt.ControlModifier)
                            QTest.keyClicks(w.text_in, e[1], delay=5)
                    w.text_in.commit(); QApplication.processEvents()
                    rec['caps_note'] = w.caps.text()
                finally:
                    ty.caps_lock_on = real_caps
                typed(rec, c, k); res = lookup(rec)
                if c.get('expect_caps_note'):
                    chk['caps_note'] = bool(rec['caps_note'])
            elif m == 'text':
                set_text(c['text']); res = lookup(rec)
            elif m == 'paste':
                w.tabs.setCurrentIndex(0); w.phonetic.setChecked(bool(c.get('phonetic'))); w.text_in.clear(); w.text_in.setFocus()
                keep = clip_save(cb)
                try:
                    cb.setText(c['text']); QApplication.processEvents()
                    QTest.keyClick(w.text_in, Qt.Key_V, Qt.ControlModifier); QApplication.processEvents()
                finally:
                    clip_restore(cb, keep)
                rec['clipboard_restored'] = cb.text() != c['text'] or c['text'] == ''
                typed(rec, c, k); res = lookup(rec)
            elif m == 'copy':
                set_text(c['text']); res = lookup(rec)
                keep = clip_save(cb)
                try:
                    cb.setText('<unchanged>'); QApplication.processEvents()
                    QTest.mouseClick(w.t_en.copy, Qt.LeftButton); QApplication.processEvents(); en_clip = cb.text()
                    QTest.mouseClick(w.t_mr.copy, Qt.LeftButton); QApplication.processEvents(); mr_clip = cb.text()
                finally:
                    clip_restore(cb, keep)
                rec.update(copy_english=en_clip, copy_marathi=mr_clip)
                chk['copy'] = bool(rec['english']) and en_clip == w.t_en.text() and mr_clip == w.t_mr.text()
            elif m == 'dialogs':
                set_text(c['text']); res = lookup(rec)
                rec['dialogs'] = open_dialogs(k, c)
                chk['dialogs'] = all(d.get('opened') and d.get('closed') and d.get('text_chars') and d.get('has_expected_text')
                                     for n, d in rec['dialogs'].items() if n != 'modal_fallback')
                chk['dialogs_non_modal'] = not rec['dialogs'].get('modal_fallback')
            elif m == 'min_size':
                prev = w.size()
                try:
                    w.resize(w.minimumSize()); QTest.qWait(300)
                    rec.update(window=[w.width(), w.height()], minimum=[w.minimumWidth(), w.minimumHeight()])
                    set_text(c['text']); res = lookup(rec)
                    bad_t = fits(['text_in', 'text_go', 'phonetic', 't_words', 't_en', 't_mr', 'diag_btn']); shot(f'{k:02d}_{c["id"]}_text')
                    w.tabs.setCurrentIndex(1); QTest.qWait(150)
                    bad_p = fits(['drop', 'photo_go', 'p_words', 'p_en', 'p_mr']); shot(f'{k:02d}_{c["id"]}_photo')
                    w.tabs.setCurrentIndex(0)
                finally:
                    w.resize(prev); QTest.qWait(200)
                rec['not_fitting'] = bad_t + bad_p
                chk['at_minimum'] = rec['window'] == rec['minimum']; chk['fits'] = not rec['not_fitting']
            elif m in ('photo', 'drop'):
                prefix = 'p'; w.tabs.setCurrentIndex(1); path = ROOT / c['image']
                t0 = time.perf_counter()
                if m == 'photo':
                    w._set_photo(str(path))
                else:
                    md = QMimeData(); md.setUrls([QUrl.fromLocalFile(str(path))])
                    pos = w.drop.rect().center()
                    enter = QDragEnterEvent(pos, Qt.CopyAction, md, Qt.LeftButton, Qt.NoModifier)
                    QApplication.sendEvent(w.drop, enter); rec['drag_accepted'] = enter.isAccepted()
                    drop = QDropEvent(QPointF(pos), Qt.CopyAction, md, Qt.LeftButton, Qt.NoModifier)
                    QApplication.sendEvent(w.drop, drop); QApplication.processEvents()
                    rec['dropped_path'] = w.photo_path
                    chk['drop_accepted'] = bool(rec['drag_accepted'])
                    chk['drop_set_photo'] = bool(w.photo_path) and Path(w.photo_path).resolve() == path.resolve()
                rec['set_photo_ms'] = round(1000 * (time.perf_counter() - t0), 1)
                res = read_photo(rec)
                chk['finished'] = bool(rec['ok'])
                chk['ui_stall'] = rec['ui_max_stall_ms'] is not None and rec['ui_max_stall_ms'] < STALL_LIMIT_MS
            elif m == 'stale':
                prefix = None; w.tabs.setCurrentIndex(1)
                w._set_photo(str(ROOT / c['image_a'])); QTest.mouseClick(w.photo_go, Qt.LeftButton)
                QTest.qWait(150)
                w._set_photo(str(ROOT / c['image_b']))                    # change input while A is being read
                after_change = cards('p')
                t0 = time.perf_counter()
                while time.perf_counter() - t0 < 8:                        # give A's worker time to finish
                    QApplication.processEvents(); time.sleep(0.01)
                pool_done = w.pool.waitForDone(60000); QApplication.processEvents()
                rec.update(cards_right_after_change=after_change, cards_after_A_finished=cards('p'), pool_done=pool_done,
                           stale_shown=bool(cards('p')['english']) or bool(w.last['photo']))
                chk.update(cleared_at_once=not after_change['english'], no_stale_result=not rec['stale_shown'], pool_done=pool_done)
            else:
                raise ValueError(f'unknown mode {m}')
            if prefix:                                                     # a lookup ran: judge it
                if 'expect_typed' in c:
                    chk['typed'] = bool(rec.get('typed_ok'))
                chk['consistent_display'] = consistent(res, rec.get('banner'), rec.get('english'))
                if any(x in c for x in EXPECT_KEYS):
                    c2 = dict(c, _status=rec.get('status'))
                    ev_chk, summ = evaluate(v, c2, res, rec.get('english', ''), rec.get('marathi', ''))
                    chk.update(ev_chk); rec.update(summ)
            if c['id'] in log['case_file_errors']:
                chk['case_file'] = False
            specified = any(x in c for x in EXPECT_KEYS) or m == 'stale'     # older case files: recorded, not judged
            rec['checks'] = chk; rec['pass'] = all(chk.values()) if specified else None
            if rec['pass'] is not None and not rec.get('outcome'):
                rec['outcome'] = 'correct' if rec['pass'] else 'ui_failure'
        except Exception:  # noqa: BLE001 - one broken case must not stop the run
            rec.update(error=traceback.format_exc(), checks=chk); rec['pass'] = False
        log['runs'].append(rec)
        print(json.dumps({x: rec.get(x) for x in ('id', 'mode', 'status', 'pass', 'outcome', 'wall_seconds', 'ui_max_stall_ms', 'english')},
                         ensure_ascii=False)[:300], flush=True)
        if rec['pass'] is False and rec.get('checks'):
            print('   failed checks:', [n for n, ok in rec['checks'].items() if not ok], flush=True)
        shot(f'{k:02d}_{c["id"]}')
        save_log()                                                         # written after every case (crash-safe)
    save_log()
    s = log['summary']
    print(f"acceptance {s['acceptance']['passed']}/{s['acceptance']['total']}  informational {s['informational']['passed']}/"
          f"{s['informational']['total']}  wrong_word {s['wrong_word']}  case_file_errors {log['case_file_errors']}  "
          f"target met: {s['acceptance_target_met']}", flush=True)
    w.close()


if __name__ == '__main__':
    main()
