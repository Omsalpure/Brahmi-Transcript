"""Drive the real unified Brahmi Transcript window (desktop.app.MainWindow) with Qt key, mouse, clipboard and drop
events; record every card; judge each case against its expected fields.

    .venv\\Scripts\\python.exe -I -X utf8 tests\\ui_run_unified.py --cases tests\\ui_cases_unified.json --out results\\unified\\smoke

Case fields: id, group (acceptance | informational), workflow (translate | lookup), mode, and per mode:
  type       keys (Latin keys, phonetic on), edits (as tests/ui_run_p7.py), expect_typed
  text       text (box set directly, phonetic off)
  paste      text, phonetic (QClipboard + Ctrl+V; the clipboard is restored)
  copy       text: run it, click the English and Marathi Copy buttons, compare the clipboard (restored afterwards)
  photo      image (set through the window's own _set_photo, then the Translate / Read photo button)
  drop       image (QDragEnter + QDrop events on the drop area; Word Lookup)
  stale      image_a, image_b (read A, choose B at once; A's result must never appear) — either workflow
  shortcuts  text (Ctrl+T / Ctrl+L switch workflows, Ctrl+1 / Ctrl+2 the inner tabs, Ctrl+Enter runs the lookup)
  dialogs    text (run it, open Diagnostics / Help / About, close them)
  examples   (Translate: the Examples menu fills the box, Clear empties it and resets the cards)
  launcher   start BrahmiApp.pyw in a separate process (the real launch command) and wait for its window marker
Translate options: language (combo code: auto, prakrit, later_prakrit, old_tamil, sanskrit).
Expectations, Word Lookup: expect_brahmi, expect_name, expect_not_in_list, expect_reject (as tests/ACCEPTANCE_P7.md).
Expectations, Translate: expect_kind (translation | name | reading), expect_language, expect_english_contains [..],
  expect_marathi_contains [..], expect_notes_contains [..], expect_reading_nonempty, expect_error (the reading card shows
  an error message and no result is kept).
The demo-pack verdict (tools/make_demo_pack.py) uses the recognition checks (status, words, english_card, marathi_card,
consistent_display); the UI checks (finished, ui_stall, photo_loaded, drop_*) are reported next to it.
"""
import os, sys, json, time, argparse, hashlib, traceback, subprocess, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / 'src')); sys.path.insert(0, str(ROOT / 'tests'))
from PySide6.QtWidgets import QApplication, QPushButton, QPlainTextEdit, QLabel, QToolButton
from PySide6.QtCore import Qt, QTimer, QMimeData, QUrl, QPointF
from PySide6.QtGui import QIcon, QDragEnterEvent, QDropEvent, QShortcut
from PySide6.QtTest import QTest
from brahmi_transcript import paths
from desktop import app as ua
from dhamma_lipi import app as lookup_mod
from dhamma_lipi.vocab import default_vocabulary
from ui_run_p7 import evaluate, consistent, spec_errors, clip_save, clip_restore, STALL_LIMIT_MS, EXPECT_KEYS

HASHED = ['src/BrahmiApp.pyw', 'src/desktop/app.py', 'src/brahmi_transcript/app.py', 'src/brahmi_transcript/pipeline.py',
          'src/brahmi_transcript/typing.py', 'src/brahmi_transcript/phonetic.py', 'src/brahmi_transcript/translate.py', 'src/brahmi_transcript/compose.py',
          'src/brahmi_transcript/learned_ocr5.py', 'src/brahmi_transcript/page_ocr.py', 'src/dhamma_lipi/app.py', 'src/dhamma_lipi/respond.py',
          'src/dhamma_lipi/vocab.py', 'src/dhamma_lipi/word_ocr.py', 'data/dhamma_lipi_words.csv', 'data/dhamma_lipi_words_supplement.csv',
          'data/dhamma_lipi_names.csv', 'models/word_ocr/selected/selected.json', 'models/inscription_ocr/selected/selected.json']


def sha1(rel):
    p = ROOT / rel
    return hashlib.sha1(p.read_bytes()).hexdigest() if p.exists() else None


def launcher_case(rec, chk):
    """The real launch command in a separate process: BrahmiApp.pyw must show its window (it writes the marker file
    from main() right after show()); then the process is ended."""
    marker = Path(tempfile.mkdtemp(prefix='brahmi_app_smoke_')) / 'shown.txt'
    env = dict(os.environ, BRAHMI_APP_SMOKE_MARKER=str(marker), BRAHMI_APP_START='lookup')
    exe = Path(sys.executable).with_name('python.exe')
    p = subprocess.Popen([str(exe), '-I', str(ROOT / 'src' / 'BrahmiApp.pyw')], cwd=str(ROOT), env=env,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding='utf-8', errors='replace')
    t0 = time.perf_counter(); shown = False
    while time.perf_counter() - t0 < 90:
        if marker.exists():
            shown = True; break
        if p.poll() is not None:
            break
        time.sleep(0.2)
    rec['launcher_seconds_to_window'] = round(time.perf_counter() - t0, 2); rec['launcher_marker'] = marker.read_text(encoding='utf-8') if shown else ''
    if p.poll() is None:
        p.terminate()
        try:
            p.wait(10)
        except subprocess.TimeoutExpired:
            p.kill()
    out, err = p.communicate()
    rec['launcher_stderr_tail'] = (err or '')[-600:]; rec['launcher_returncode'] = p.returncode
    chk['launcher_window_shown'] = shown
    chk['launcher_no_traceback'] = 'Traceback' not in (err or '')


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--cases', required=True); ap.add_argument('--out', required=True)
    ap.add_argument('--size', default='1280x820')
    a = ap.parse_args(); out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    cases = json.loads(Path(a.cases).read_text(encoding='utf-8'))
    v = default_vocabulary()
    os.environ['BRAHMI_APP_START'] = 'lookup'            # the runner must never overwrite the user's saved workflow choice
    import ctypes
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('BrahmiTranscript.Test.8')
    app = QApplication(sys.argv); app.setWindowIcon(QIcon(str(paths.ASSETS / 'logo.ico')))
    app.setFont(ua.font(ua.UI_FONT, 10))                 # the window applies its own theme stylesheet
    w = ua.MainWindow(); W, H = map(int, a.size.split('x')); w.resize(W, H); w.show(); QTest.qWaitForWindowExposed(w)
    kept_stores = {st.path: (st.path.read_bytes() if st.path.exists() else None) for st in (w.history, w.favorites)}   # restored at the end
    w.raise_(); w.activateWindow(); QTest.qWaitForWindowActive(w, 5000)
    tr, lk = w.translate, w.lookup
    cb = QApplication.clipboard()
    log = dict(started=time.strftime('%Y-%m-%d %H:%M:%S'), app_version=ua.__version__, build_id=ua.build_id(), size=a.size, scale=w.devicePixelRatioF(),
               cases=a.cases, stall_limit_ms=STALL_LIMIT_MS, hashes={p: sha1(p) for p in HASHED},
               case_file_errors={c['id']: e for c in cases if c.get('workflow') == 'lookup' and (e := spec_errors(v, c))}, runs=[])
    ticks = []
    timer = QTimer(); timer.timeout.connect(lambda: ticks.append(time.perf_counter())); timer.start(50)

    def wait_idle(win, mode, timeout=900):
        t = time.perf_counter()
        while any(x['mode'] == mode and not x.get('cancel') for x in win.active.values()):
            QApplication.processEvents(); time.sleep(0.005)
            if time.perf_counter() - t > timeout:
                return False
        QApplication.processEvents(); return True

    def shot(name, widget=None):
        QApplication.processEvents(); QTest.qWait(200)
        (widget or w).grab().save(str(out / f'{name}.png'))

    def lookup_cards(prefix):
        b = getattr(lk, prefix + '_banner')
        return dict(words=getattr(lk, prefix + '_words').body.text(), english=getattr(lk, prefix + '_en').text(),
                    marathi=getattr(lk, prefix + '_mr').text(), banner=b.text() if not b.isHidden() else '')

    def translate_cards(image):
        rd, en, mr = (tr.img_rd, tr.img_en, tr.img_mr) if image else (tr.text_rd, tr.text_en, tr.text_mr)
        return dict(reading=rd.text(), english=en.text(), marathi=mr.text(),
                    note=(tr.img_note.text() if not tr.img_note.isHidden() else '') if image else tr.text_info.text(),
                    rd_state=rd.property('state') or '', en_state=en.property('state') or '',
                    rd_shown=rd.body.text(), english_shown=en.body.text(), marathi_shown=mr.body.text())

    def set_language(code):
        i = tr.language.findData(code or 'auto'); tr.language.setCurrentIndex(i if i >= 0 else 0)

    def type_keys(box, c):
        box.clear(); box.setFocus()
        for i, part in enumerate(c['keys'].split('\n')):
            if i:
                QTest.keyClick(box, Qt.Key_Return)
            QTest.keyClicks(box, part, delay=5)
        for e in c.get('edits', []):
            if e[0] == 'backspace':
                for _ in range(e[1]):
                    QTest.keyClick(box, Qt.Key_Backspace)
            elif e[0] == 'undo':
                box.commit(); QTest.keyClick(box, Qt.Key_Z, Qt.ControlModifier)
            elif e[0] == 'type':
                QTest.keyClicks(box, e[1], delay=5)
            elif e[0] == 'select_all_type':
                box.commit(); QTest.keyClick(box, Qt.Key_A, Qt.ControlModifier); QTest.keyClicks(box, e[1], delay=5)
        box.commit(); QApplication.processEvents()

    def paste(box, text):
        box.clear(); box.setFocus(); keep = clip_save(cb)
        try:
            cb.setText(text); QApplication.processEvents()
            QTest.keyClick(box, Qt.Key_V, Qt.ControlModifier); QApplication.processEvents()
        finally:
            clip_restore(cb, keep)
        box.commit(); QApplication.processEvents()
        return cb.text() != text or text == ''

    def read_clip(sentinel):
        """The Windows clipboard can answer the first read after a change with the old content or '': poll briefly."""
        t = time.perf_counter(); txt = cb.text()
        while txt in ('', sentinel) and time.perf_counter() - t < 1.0:
            QTest.qWait(20); txt = cb.text()
        return txt

    def reveal(widget):                                       # scroll a widget into view, as a user would, before clicking it
        from PySide6.QtWidgets import QScrollArea
        p = widget.parentWidget()
        while p is not None:
            if isinstance(p, QScrollArea):
                p.ensureWidgetVisible(widget, 10, 10)
            p = p.parentWidget()
        QApplication.processEvents()

    def copy_check(rec, chk, en_card, mr_card):
        keep = clip_save(cb)
        reveal(en_card.copy)
        try:
            cb.setText('<unchanged-1>'); QApplication.processEvents()
            QTest.mouseClick(en_card.copy, Qt.LeftButton); QApplication.processEvents(); en_clip = read_clip('<unchanged-1>'); en_label = en_card.copy.text()
            cb.setText('<unchanged-2>'); QApplication.processEvents(); reveal(mr_card.copy)
            QTest.mouseClick(mr_card.copy, Qt.LeftButton); QApplication.processEvents(); mr_clip = read_clip('<unchanged-2>')
        finally:
            clip_restore(cb, keep)
        rec.update(copy_english=en_clip, copy_marathi=mr_clip, copy_button_feedback=en_label)
        chk['copy_english'] = bool(en_card.text()) and en_clip == en_card.text()
        chk['copy_marathi'] = bool(mr_card.text()) and mr_clip == mr_card.text()

    # ---------- Word Lookup
    def lookup_text_run(rec, c, k):
        w.modes.setCurrentIndex(1); lk.tabs.setCurrentIndex(0)
        if c['mode'] == 'type':
            lk.phonetic.setChecked(True); type_keys(lk.text_in, c)
        elif c['mode'] == 'paste':
            lk.phonetic.setChecked(bool(c.get('phonetic'))); rec['clipboard_restored'] = paste(lk.text_in, c['text'])
        else:
            lk.phonetic.setChecked(False); lk.text_in.clear(); lk.text_in.setPlainText(c['text'])
        rec['typed_brahmi'] = lk.text_in.toPlainText(); shot(f'{k:02d}_{c["id"]}_typed')
        t = time.perf_counter(); QTest.mouseClick(lk.text_go, Qt.LeftButton); rec['finished'] = wait_idle(lk, 'text')
        res = lk.last['text']
        rec.update(status=res.get('status') if res else ('empty' if not lk.t_banner.isHidden() else None),
                   wall_seconds=round(time.perf_counter() - t, 3), **lookup_cards('t'))
        return res

    def lookup_photo_run(rec, c, k):
        w.modes.setCurrentIndex(1); path = ROOT / c['image']; chk = {}
        if c['mode'] == 'drop':
            lk.tabs.setCurrentIndex(1); md = QMimeData(); md.setUrls([QUrl.fromLocalFile(str(path))]); pos = lk.drop.rect().center()
            enter = QDragEnterEvent(pos, Qt.CopyAction, md, Qt.LeftButton, Qt.NoModifier); QApplication.sendEvent(lk.drop, enter)
            drop = QDropEvent(QPointF(pos), Qt.CopyAction, md, Qt.LeftButton, Qt.NoModifier); QApplication.sendEvent(lk.drop, drop)
            QApplication.processEvents(); chk['drop_accepted'] = enter.isAccepted()
            chk['drop_set_photo'] = bool(lk.photo_path) and Path(lk.photo_path).resolve() == path.resolve()
        else:
            lk._set_photo(str(path))
        shot(f'{k:02d}_{c["id"]}_selected')
        chk['photo_loaded'] = lk.photo_go.isEnabled()
        if not chk['photo_loaded']:
            rec.update(ok=False, status=None, wall_seconds=0.0, ui_max_stall_ms=None, **lookup_cards('p')); return None, chk
        ticks.clear(); t = time.perf_counter(); QTest.mouseClick(lk.photo_go, Qt.LeftButton); ok = wait_idle(lk, 'photo')
        gaps = [b - a_ for a_, b in zip(ticks, ticks[1:])]; res = lk.last['photo']
        rec.update(ok=ok, status=(res or {}).get('status'), wall_seconds=round(time.perf_counter() - t, 2),
                   ui_max_stall_ms=round(1000 * max(gaps), 1) if gaps else None, **lookup_cards('p'))
        chk['finished'] = bool(ok); chk['ui_stall'] = rec['ui_max_stall_ms'] is not None and rec['ui_max_stall_ms'] < STALL_LIMIT_MS
        return res, chk

    def judge_lookup(rec, c, res, chk):
        if 'expect_typed' in c:
            chk['typed'] = rec.get('typed_brahmi') == c['expect_typed']
        if 'finished' in rec:
            chk['finished'] = bool(rec['finished'])
        chk['consistent_display'] = consistent(res, rec.get('banner'), rec.get('english'))
        if any(x in c for x in EXPECT_KEYS):
            ev_chk, summ = evaluate(v, dict(c, _status=rec.get('status')), res, rec.get('english', ''), rec.get('marathi', ''))
            chk.update(ev_chk); rec.update(summ)

    # ---------- Translate
    def translate_text_run(rec, c, k):
        w.modes.setCurrentIndex(0); tr.tabs.setCurrentIndex(0); set_language(c.get('language'))
        if c['mode'] == 'type':
            tr.phonetic.setChecked(True); type_keys(tr.text_in, c)
        elif c['mode'] == 'paste':
            tr.phonetic.setChecked(bool(c.get('phonetic'))); rec['clipboard_restored'] = paste(tr.text_in, c['text'])
        else:
            tr.phonetic.setChecked(False); tr.text_in.clear(); tr.text_in.setPlainText(c['text'])
        rec['typed_brahmi'] = tr.text_in.toPlainText(); shot(f'{k:02d}_{c["id"]}_typed')
        t = time.perf_counter(); QTest.mouseClick(tr.text_go, Qt.LeftButton); rec['finished'] = wait_idle(tr, 'text')
        res = tr.last_result.get('text')                   # None if nothing ran; an error dict if the run failed
        rec.update(wall_seconds=round(time.perf_counter() - t, 3), **translate_cards(False))
        return res

    def translate_photo_run(rec, c, k):
        w.modes.setCurrentIndex(0); tr.tabs.setCurrentIndex(1); set_language(c.get('language')); path = ROOT / c['image']
        chk = {}
        if c['mode'] == 'drop':                             # the same drag-and-drop events a user's drop sends
            md = QMimeData(); md.setUrls([QUrl.fromLocalFile(str(path))]); pos = tr.drop.rect().center()
            enter = QDragEnterEvent(pos, Qt.CopyAction, md, Qt.LeftButton, Qt.NoModifier); QApplication.sendEvent(tr.drop, enter)
            drop = QDropEvent(QPointF(pos), Qt.CopyAction, md, Qt.LeftButton, Qt.NoModifier); QApplication.sendEvent(tr.drop, drop)
            QApplication.processEvents(); chk['drop_accepted'] = enter.isAccepted()
            chk['drop_set_photo'] = bool(tr.image_path) and Path(tr.image_path).resolve() == path.resolve()
        else:
            tr._set_photo(str(path))
        QApplication.processEvents(); shot(f'{k:02d}_{c["id"]}_selected')
        chk['photo_loaded'] = tr.img_go.isEnabled()
        if not chk['photo_loaded']:
            rec.update(ok=False, wall_seconds=0.0, ui_max_stall_ms=None, **translate_cards(True)); return None, chk
        ticks.clear(); t = time.perf_counter(); QTest.mouseClick(tr.img_go, Qt.LeftButton); ok = wait_idle(tr, 'image')
        gaps = [b - a_ for a_, b in zip(ticks, ticks[1:])]; res = tr.last_result.get('image')
        rec.update(ok=ok, wall_seconds=round(time.perf_counter() - t, 2), ui_max_stall_ms=round(1000 * max(gaps), 1) if gaps else None,
                   **translate_cards(True))
        if res:
            rec.update(ocr_lines_brahmi=res.get('ocr_lines_brahmi'), n_aksharas=res.get('n_aksharas'), n_uncertain=res.get('n_uncertain'),
                       diagnostics_dir=res.get('diagnostics_dir'), error=res.get('error'), route=res.get('route'),
                       word_route=res.get('word_route'), word_items=res.get('word_items'))
        chk.update(finished=bool(ok), ui_stall=rec['ui_max_stall_ms'] is not None and rec['ui_max_stall_ms'] < STALL_LIMIT_MS)
        return res, chk

    def judge_translate(rec, c, res, chk):
        res = res or {}
        rec.update(kind=res.get('kind'), language=res.get('language'), notes=res.get('notes'), names=res.get('names'),
                   unknown=res.get('unknown'), english_result=res.get('english'), marathi_result=res.get('marathi'),
                   run_error=res.get('error'))
        if 'expect_typed' in c:
            chk['typed'] = rec.get('typed_brahmi') == c['expect_typed']
        if 'finished' in rec:
            chk['finished'] = bool(rec['finished'])
        if c.get('expect_error'):
            chk['error_shown'] = rec.get('rd_state') == 'error' and 'kind' not in res
            chk['consistent_display'] = bool(rec.get('rd_shown', '').strip()); return
        chk['ran'] = 'kind' in res or bool(c.get('expect_no_translation'))   # a failed run records only its error
        if c.get('expect_no_translation') and 'kind' not in res:
            chk['rejected_with_message'] = rec.get('rd_state') == 'error' and bool((rec.get('rd_shown') or '').strip())
        if 'expect_kind' in c:
            kinds = c['expect_kind'] if isinstance(c['expect_kind'], list) else [c['expect_kind']]
            chk['kind'] = res.get('kind') in kinds
        if 'expect_language' in c:
            chk['language'] = res.get('language') == c['expect_language']
        for key, field in (('expect_english_contains', 'english'), ('expect_marathi_contains', 'marathi')):
            if key in c:
                chk[field + '_contains'] = all(s in (rec.get(field) or '') for s in c[key])
        if 'expect_notes_contains' in c:
            notes = ' '.join(res.get('notes') or [])
            chk['notes_contains'] = all(s in notes for s in c['expect_notes_contains'])
        if c.get('expect_reading_nonempty'):
            chk['reading'] = bool(rec.get('reading', '').strip())
        for key, field in (('expect_english_exact', 'english'), ('expect_marathi_exact', 'marathi')):
            if key in c:                                    # exact card text: line order and word boundaries
                chk[field + '_exact'] = (rec.get(field) or '').strip() == c[key]
        if c.get('expect_no_translation'):                  # unrelated / unreadable photo: no meaning invented
            chk['no_translation'] = not (rec.get('english') or '').strip() and not (rec.get('marathi') or '').strip()
        # consistent display: a translation shows English and Marathi text in the cards; a name / reading-only result
        # shows the reading and an explanation card (state 'info'); a failed run shows an error in the reading card
        if 'expect_reading_first_line' in c:                 # the Brahmi shown on the first line of the Reading card
            chk['reading_brahmi'] = (rec.get('reading') or '').split(chr(10))[0].strip() == c['expect_reading_first_line']
        if res.get('kind') in ('translation', 'name', 'word') and res.get('english'):
            chk['consistent_display'] = bool(rec.get('english')) and bool(rec.get('reading'))
        elif 'kind' in res:
            chk['consistent_display'] = bool(rec.get('reading')) and rec.get('en_state') == 'info'
        else:
            chk['consistent_display'] = rec.get('rd_state') == 'error'

    def shell_case(rec, chk):
        """The shell controls do something real: History, Favorites, Examples, Settings, theme, target emphasis, feature tiles,
        Clear All and the Latin-key toggle."""
        from PySide6.QtWidgets import QListWidget, QDialog, QComboBox
        got = {}
        set_language('auto')                                   # a previous case may have left a manual language selected

        def with_dialog(trigger, act):
            def handler():
                d = getattr(w, '_last_dialog', None)
                try:
                    act(d)
                finally:
                    if d is not None and d.isVisible():
                        d.reject()
            QTimer.singleShot(400, handler); trigger(); QApplication.processEvents()
        # History lists the results of this run (at least the text translations above) and opens one again
        def hist(d):
            lst = d.findChild(QListWidget); got['history_rows'] = lst.count()
            first = lst.item(0); got['history_first'] = first.text() if first else ''
            lst.setCurrentRow(0)
            fav = next(b for b in d.findChildren(QPushButton) if b.text() == 'Add to Favorites'); QTest.mouseClick(fav, Qt.LeftButton)
        before = w.favorites.load(); w.history.add(dict(workflow='translate', mode='text', input='𑀥𑀁𑀫', reading='dhaṃma',
                                                        english='The Dhamma.', marathi='धम्म।'))
        with_dialog(lambda: QTest.mouseClick(w.nav['history'], Qt.LeftButton), hist)
        got['favorite_added'] = len(w.favorites.load()) == len(before) + 1
        def favs(d):
            lst = d.findChild(QListWidget); got['favorites_rows'] = lst.count(); lst.setCurrentRow(0)
            op = next(b for b in d.findChildren(QPushButton) if b.text() == 'Open'); QTest.mouseClick(op, Qt.LeftButton)
        with_dialog(lambda: QTest.mouseClick(w.nav['favorites'], Qt.LeftButton), favs)
        got['favorite_opened'] = w.modes.currentIndex() == 0 and tr.text_in.toPlainText() == '𑀥𑀁𑀫'
        wait_idle(tr, 'text'); got['favorite_translated'] = 'Dhamma' in (tr.text_en.text() or '')
        w.favorites.save(before)                                  # leave the user's favorites as they were
        def ex(d):
            lst = d.findChild(QListWidget); got['examples_rows'] = lst.count()
            row = next(i for i in range(lst.count()) if 'Word · 𑀛𑀸𑀟' in lst.item(i).text()); lst.setCurrentRow(row)
            op = next(b for b in d.findChildren(QPushButton) if b.text() == 'Open'); QTest.mouseClick(op, Qt.LeftButton)
        with_dialog(lambda: QTest.mouseClick(w.nav['examples'], Qt.LeftButton), ex)
        wait_idle(lk, 'text'); got['example_opened'] = w.modes.currentIndex() == 1 and 'tree' in (lk.t_en.text() or '')
        def sett(d):
            got['settings_fields'] = len(d.findChildren(QComboBox))
        with_dialog(lambda: QTest.mouseClick(w.nav['settings'], Qt.LeftButton), sett)
        name0 = w.P['name']; QTest.mouseClick(w.theme_btn, Qt.LeftButton); QApplication.processEvents()
        got['theme_switched'] = w.P['name'] != name0 and w.P['name'] in QApplication.instance().styleSheet() or w.P['name'] != name0
        QTest.mouseClick(w.theme_btn, Qt.LeftButton); QApplication.processEvents(); got['theme_restored'] = w.P['name'] == name0
        w.modes.setCurrentIndex(0); tgt = w._targets[0]; old = tgt.currentData()
        tgt.setCurrentIndex(tgt.findData('marathi')); QApplication.processEvents()
        got['target_marathi_emphasis'] = bool(tr.text_mr.property('emph')) and not tr.text_en.property('emph') and tr.text_en.isVisible()
        tgt.setCurrentIndex(tgt.findData(old)); QApplication.processEvents()
        tile = next(t for t in w._tiles if t._icon_name == 'image'); QTest.mouseClick(tile, Qt.LeftButton); QApplication.processEvents()
        got['tile_image'] = w.modes.currentIndex() == 0 and tr.tabs.currentIndex() == 1
        tr.tabs.setCurrentIndex(0); tr.text_in.setPlainText('𑀥𑀁𑀫'); tr._translate_text(); wait_idle(tr, 'text')
        QTest.mouseClick(w.tr_clear, Qt.LeftButton); QApplication.processEvents()
        got['clear_all_translate'] = not tr.text_in.toPlainText() and not tr.text_en.text()
        was = tr.phonetic.isChecked(); QTest.mouseClick(w.tr_kb, Qt.LeftButton); QApplication.processEvents()
        got['keyboard_toggle'] = tr.phonetic.isChecked() != was and w.tr_kb.isChecked() == tr.phonetic.isChecked()
        QTest.mouseClick(w.tr_kb, Qt.LeftButton); QApplication.processEvents()
        rec['shell'] = got
        chk.update({k: bool(v) for k, v in got.items() if k not in ('history_first', 'examples_rows', 'history_rows', 'favorites_rows', 'settings_fields')})
        chk['history_lists'] = got.get('history_rows', 0) >= 1; chk['examples_listed'] = got.get('examples_rows', 0) >= 8
        chk['settings_dialog'] = got.get('settings_fields', 0) >= 3

    def open_dialogs(k, c):
        res, opened = {}, []
        real_exec = lookup_mod.TextDialog.exec

        def fake_exec(d):
            d.setModal(False); d.show(); opened.append(d); return 0
        lookup_mod.TextDialog.exec = fake_exec
        try:
            for name, label, fn in (('diagnostics', 'Diagnostics', w._diagnostics), ('help', 'Help', w._help), ('about', 'About', w._about)):
                opened.clear()
                names = {'Help': ('Help', 'Help & Guide')}.get(label, (label,))   # the shell's buttons are found by accessible name
                b = next((x for x in w.findChildren(QPushButton) if x.isVisible() and
                          ((x.accessibleName() or x.text().replace('&&', '&')) in names)), None)
                if b is not None:
                    QTest.mouseClick(b, Qt.LeftButton)
                else:
                    fn()
                QApplication.processEvents()
                if not opened:
                    res[name] = dict(opened=False); continue
                d = opened[-1]; QTest.qWaitForWindowExposed(d); shot(f'{k:02d}_{c["id"]}_{name}', d)
                txt = '\n'.join([e.toPlainText() for e in d.findChildren(QPlainTextEdit)] + [l.text() for l in d.findChildren(QLabel)])
                d.close(); QApplication.processEvents()
                want = c.get('expect_dialog_text', {}).get(name, '')
                res[name] = dict(opened=True, by_button=b is not None, modal=d.isModal(), closed=not d.isVisible(), text_chars=len(txt),
                                 has_expected_text=want in txt, text_head=txt[:160])
        finally:
            lookup_mod.TextDialog.exec = real_exec
        return res

    def save_log():
        ev = [r for r in log['runs'] if r.get('pass') is not None]

        def tally(rs):
            return dict(total=len(rs), passed=sum(bool(r['pass']) for r in rs), failed=[r['id'] for r in rs if not r['pass']])
        acc = tally([r for r in ev if r.get('group', 'acceptance') == 'acceptance'])
        log['summary'] = dict(all=tally(ev), acceptance=acc, informational=tally([r for r in ev if r.get('group') == 'informational']),
                              wrong_word=[r['id'] for r in log['runs'] if r.get('outcome') == 'wrong_word'],
                              acceptance_target_met=acc['total'] > 0 and acc['passed'] == acc['total'] and not log['case_file_errors']
                              and not any(r.get('outcome') == 'wrong_word' for r in log['runs']))
        (out / 'ui_run.json').write_text(json.dumps(log, indent=2, ensure_ascii=False, default=str), encoding='utf-8')

    for k, c in enumerate(cases, 1):
        m, wf = c['mode'], c.get('workflow'); rec = dict(c); chk = {}; res = None
        try:
            if wf == 'lookup' and m in ('type', 'text', 'paste'):
                res = lookup_text_run(rec, c, k); judge_lookup(rec, c, res, chk)
            elif wf == 'lookup' and m in ('photo', 'drop'):
                res, chk = lookup_photo_run(rec, c, k); judge_lookup(rec, c, res, chk)
            elif wf == 'translate' and m in ('type', 'text', 'paste'):
                res = translate_text_run(rec, c, k); judge_translate(rec, c, res, chk)
            elif wf == 'translate' and m in ('photo', 'drop'):
                res, chk = translate_photo_run(rec, c, k); judge_translate(rec, c, res, chk)
            elif m == 'copy':
                if wf == 'lookup':
                    res = lookup_text_run(rec, dict(c, mode='text'), k); judge_lookup(rec, c, res, chk); copy_check(rec, chk, lk.t_en, lk.t_mr)
                else:
                    res = translate_text_run(rec, dict(c, mode='text'), k); judge_translate(rec, c, res, chk); copy_check(rec, chk, tr.text_en, tr.text_mr)
            elif m == 'stale':
                if wf == 'translate':
                    w.modes.setCurrentIndex(0); tr.tabs.setCurrentIndex(1); set_language(c.get('language'))
                    win, go, cards_now, last = tr, tr.img_go, (lambda: translate_cards(True)), (lambda: tr.last_result.get('image'))
                    busy = lambda: any(x['mode'] == 'image' and not x['cancel'] for x in tr.active.values())  # noqa: E731
                else:
                    w.modes.setCurrentIndex(1)
                    win, go, cards_now, last = lk, lk.photo_go, (lambda: lookup_cards('p')), (lambda: lk.last['photo'])
                    busy = lambda: lk._photo_busy()  # noqa: E731
                win._set_photo(str(ROOT / c['image_a'])); QTest.mouseClick(go, Qt.LeftButton)
                QTest.qWait(150); win._set_photo(str(ROOT / c['image_b'])); after = cards_now()
                rec['busy_after_change'] = busy()
                t0 = time.perf_counter()
                while time.perf_counter() - t0 < 8:
                    QApplication.processEvents(); time.sleep(0.01)
                done = win.pool.waitForDone(120000); QApplication.processEvents()
                rec.update(cards_right_after_change=after, cards_after_A_finished=cards_now(), pool_done=done,
                           stale_shown=bool(cards_now()['english']) or bool(last()))
                chk.update(cleared_at_once=not after['english'], no_stale_result=not rec['stale_shown'], pool_done=done)
            elif m == 'shortcuts':
                w.raise_(); w.activateWindow(); QApplication.setActiveWindow(w); QTest.qWaitForWindowActive(w, 5000); QApplication.processEvents()
                rec['window_active'] = w.isActiveWindow()
                rec['shortcuts_enabled'] = sorted(s.key().toString() for s in w.findChildren(QShortcut) if s.isEnabled())
                rec['inner_shortcuts_disabled'] = all(not s.isEnabled() for win in (tr, lk) for s in win.findChildren(QShortcut))
                chk['inner_shortcuts_disabled'] = rec['inner_shortcuts_disabled']
                w.modes.setCurrentIndex(0); QTest.keyClick(w, Qt.Key_L, Qt.ControlModifier); QApplication.processEvents()
                chk['ctrl_l_lookup'] = w.modes.currentIndex() == 1
                QTest.keyClick(w, Qt.Key_2, Qt.ControlModifier); QApplication.processEvents(); chk['ctrl_2_photo_tab'] = lk.tabs.currentIndex() == 1
                QTest.keyClick(w, Qt.Key_1, Qt.ControlModifier); QApplication.processEvents(); chk['ctrl_1_text_tab'] = lk.tabs.currentIndex() == 0
                lk.phonetic.setChecked(False); lk.text_in.clear(); lk.text_in.setPlainText(c['text']); lk.text_in.setFocus()
                QTest.keyClick(lk.text_in, Qt.Key_Return, Qt.ControlModifier); rec['finished'] = wait_idle(lk, 'text')
                res = lk.last['text']; rec.update(status=(res or {}).get('status'), **lookup_cards('t'))
                chk['ctrl_enter_runs_lookup'] = bool(res) and res.get('input') == c['text']
                QTest.keyClick(w, Qt.Key_T, Qt.ControlModifier); QApplication.processEvents(); chk['ctrl_t_translate'] = w.modes.currentIndex() == 0
                judge_lookup(rec, c, res, chk)
            elif m == 'dialogs':
                if wf == 'lookup':
                    res = lookup_text_run(rec, dict(c, mode='text'), k); judge_lookup(rec, c, res, chk)
                else:
                    res = translate_text_run(rec, dict(c, mode='text'), k); judge_translate(rec, c, res, chk)
                rec['dialogs'] = open_dialogs(k, c)
                chk['dialogs'] = all(d.get('opened') and d.get('by_button') and d.get('closed') and d.get('text_chars') and d.get('has_expected_text')
                                     for d in rec['dialogs'].values())
            elif m == 'examples':
                w.modes.setCurrentIndex(0); tr.tabs.setCurrentIndex(0); tr.phonetic.setChecked(False); tr.text_in.clear()
                menu_btn = getattr(w, 'examples_btn', None) or next(b for b in tr.findChildren(QToolButton) if b.text() == 'Examples')
                acts = menu_btn.menu().actions(); rec['examples'] = [x.text() for x in acts]
                acts[0].trigger(); QApplication.processEvents(); filled = tr.text_in.toPlainText()
                rec['filled_chars'] = len(filled); chk['example_fills_box'] = len(filled) > 20
                set_language('auto'); QTest.mouseClick(tr.text_go, Qt.LeftButton); rec['finished'] = wait_idle(tr, 'text'); res = tr.last_result.get('text')
                rec.update(**translate_cards(False)); chk['example_translates'] = bool(rec['reading']) and (res or {}).get('kind') == 'translation'
                page = tr.tabs.widget(0)
                clear_btn = next(b for b in page.findChildren(QPushButton) if b.text() == 'Clear')
                QTest.mouseClick(clear_btn, Qt.LeftButton); QApplication.processEvents()
                chk['clear_empties_box'] = tr.text_in.toPlainText() == ''
                chk['clear_resets_cards'] = tr.text_en.text() == '' and tr.text_rd.text() == '' and tr.last_result.get('text') is None
            elif m == 'shell':
                shell_case(rec, chk)
            elif m == 'launcher':
                launcher_case(rec, chk)
            else:
                raise ValueError(f'unknown case {wf}/{m}')
            if c['id'] in log['case_file_errors']:
                chk['case_file'] = False
            rec['checks'] = chk; rec['pass'] = all(chk.values()) if chk else None
            if rec['pass'] is not None and not rec.get('outcome'):
                rec['outcome'] = 'correct' if rec['pass'] else 'ui_failure'
        except Exception:  # noqa: BLE001
            rec.update(error=traceback.format_exc(), checks=chk); rec['pass'] = False
        log['runs'].append(rec)
        print(json.dumps({x: rec.get(x) for x in ('id', 'workflow', 'mode', 'status', 'kind', 'pass', 'outcome', 'wall_seconds', 'ui_max_stall_ms', 'english')},
                         ensure_ascii=False)[:320], flush=True)
        if rec['pass'] is False:
            print('   failed checks:', [n for n, ok in rec.get('checks', {}).items() if not ok], (rec.get('error') or '')[-300:], flush=True)
        if m != 'launcher':
            shot(f'{k:02d}_{c["id"]}')
        save_log()
    save_log()
    s = log['summary']
    print(f"acceptance {s['acceptance']['passed']}/{s['acceptance']['total']}  informational {s['informational']['passed']}/"
          f"{s['informational']['total']}  wrong_word {s['wrong_word']}  target met: {s['acceptance_target_met']}", flush=True)
    w.close()
    for pth, data in kept_stores.items():                     # test runs must not change the user's History / Favorites
        if data is None:
            pth.unlink(missing_ok=True)
        else:
            pth.write_bytes(data)


if __name__ == '__main__':
    main()
