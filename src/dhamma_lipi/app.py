"""Dhamma Lipi — Windows desktop app (PySide6): Dhamma Lipi words -> English and Marathi meanings.

Text tab: paste Unicode Dhamma Lipi (or Devanagari) or type with Latin keys (live, editable); each word is looked up in
the 3,000-word list, results in input order. Photo tab: choose or drop a photo of a word; the same lookup runs on the
word read from the photo. Raw OCR, alternatives, scores and lookup keys are only in Diagnostics and the saved log.
Every run has an id; a result is shown only for the newest run of that tab, and editing the input or choosing another
photo clears the old result at once (a photo still being read is cancelled and its result discarded).
"""
import os, sys, json, time, threading, traceback
from html import escape as _esc
from pathlib import Path

from PySide6.QtCore import Qt, QSize, QTimer, QSettings
from PySide6.QtGui import QIcon, QPixmap, QKeySequence, QShortcut, QFont
from PySide6.QtWidgets import (QApplication, QWidget, QMainWindow, QLabel, QPushButton, QTabWidget, QVBoxLayout, QHBoxLayout,
                               QFrame, QFileDialog, QSizePolicy, QProgressBar, QSplitter, QCheckBox, QDialog, QPlainTextEdit,
                               QDialogButtonBox, QScrollArea)

from brahmi_transcript import paths
from brahmi_transcript.app import (STYLE, ResultCard, DropArea, WorkerSignals, Job, font, INK_SOFT, CARD, LINE, INDIGO, WARN_BG,
                                   results_column, responsive_splitter, relayout_splitters,
                                   ERR_BG, BRAHMI_FONT, MARATHI_FONT, UI_FONT)
from brahmi_transcript import typing as _typing          # _typing.caps_lock_on looked up at call time (tests patch it)
from brahmi_transcript.typing import BrahmiEdit

APP_NAME = 'Dhamma Lipi'
DROP_TEXT = 'Drop a photo of a Dhamma Lipi word here\nor press “Choose photo…”\n\nJPG or PNG'
MEMORY_MSG = {'photo': 'There was not enough free memory to read this photo. Close other programs (or use a smaller photo) '
                       'and press “Read photo” again.',
              'text': 'There was not enough free memory for this lookup. Close other programs and press “Look up” again.'}
# internal error: short text with retry guidance; the exception and traceback go only to the saved log / Diagnostics
INTERNAL_MSG = {'photo': 'Something went wrong while reading this photo. Press “Read photo” to try again; if it happens '
                         'again, try another photo or restart Dhamma Lipi.',
                'text': 'Something went wrong during this lookup. Press “Look up” to try again; if it happens again, '
                        'restart Dhamma Lipi.'}
__version__ = '7.0'
KEY_HELP_HTML = """<h3>Typing Dhamma Lipi with Latin keys</h3>
<p>Tick <b>Type with Latin keys</b>; letters turn into Dhamma Lipi as you type and stay editable.</p>
<table cellspacing="6">
<tr><td><b>Vowels</b></td><td>a &nbsp; aa or A (ā) &nbsp; i &nbsp; ii or I (ī) &nbsp; u &nbsp; uu or U (ū) &nbsp; e &nbsp; ai &nbsp; o &nbsp; au &nbsp; Ru (ṛ)</td></tr>
<tr><td><b>Consonants</b></td><td>k kh g gh G(ṅ) &nbsp; c ch j jh J(ñ) &nbsp; T Th D Dh N (ṭ ṭh ḍ ḍh ṇ) &nbsp; t th d dh n &nbsp; p ph b bh m</td></tr>
<tr><td></td><td>y r l v &nbsp; sh or z (ś) &nbsp; S (ṣ) &nbsp; s h &nbsp; L (ḷ, Marathi ळ)</td></tr>
<tr><td><b>Signs</b></td><td>M = anusvara (ṃ) &nbsp; H = visarga (ḥ) &nbsp; &amp; = virama (keep a dead consonant) &nbsp; x = no conjunct</td></tr>
</table>
<p>A consonant typed before another consonant joins it (kra, sta). A word ends with Space or Enter.
Capitals matter (A = ā, T = ṭ): use Shift for them. If Caps Lock is on, letters are read as if it were off.</p>
<p>Examples: <tt>ghar</tt> → 𑀖𑀭 &nbsp; <tt>pANI</tt> → 𑀧𑀸𑀡𑀻 &nbsp; <tt>sAI sAlapure</tt> → 𑀲𑀸𑀈 𑀲𑀸𑀮𑀧𑀼𑀭𑁂</p>
<p>You can also paste Dhamma Lipi (Unicode Brahmi) or Marathi Devanagari.</p>"""

_CORE = {}
_CORE_LOCK = threading.Lock()
READ_LOCK = threading.Lock()        # one word-OCR read at a time: the reader is shared by Word Lookup and Translate


def user_dir():
    d = paths.user_dir().parent / 'DhammaLipi'
    d.mkdir(parents=True, exist_ok=True)
    return d


def get_vocab():
    with _CORE_LOCK:
        if 'vocab' not in _CORE:
            from .vocab import default_vocabulary
            _CORE['vocab'] = default_vocabulary()
        return _CORE['vocab']


def get_word_ocr(progress):
    v = get_vocab()
    with _CORE_LOCK:
        if 'ocr' not in _CORE:
            progress('Loading the reading models (first photo only)…')
            from .word_ocr import WordOCR
            _CORE['ocr'] = WordOCR(v)
        return _CORE['ocr']


def save_log(kind, payload):
    try:
        d = user_dir() / 'logs'; d.mkdir(exist_ok=True)
        (d / f'last_{kind}.json').write_text(json.dumps(payload, indent=1, ensure_ascii=False, default=str), encoding='utf-8')
        with open(d / 'history.jsonl', 'a', encoding='utf-8') as fh:
            fh.write(json.dumps(dict(time=time.strftime('%Y-%m-%d %H:%M:%S'), kind=kind, status=payload.get('status'),
                                     input=payload.get('input')), ensure_ascii=False) + '\n')
    except OSError:
        pass


def save_error(tb):
    """Traceback -> logs/last_error.txt in this app's user dir; returns the path ('' if it could not be written)."""
    try:
        d = user_dir() / 'logs'; d.mkdir(exist_ok=True)
        (d / 'last_error.txt').write_text(time.strftime('%Y-%m-%d %H:%M:%S\n') + tb, encoding='utf-8')
        return str(d / 'last_error.txt')
    except OSError:
        return ''


def guarded(fn):
    """Wrap a job: an unexpected exception becomes an 'error' result (traceback saved here, not in Brahmi Transcript's
    folder). MemoryError and OCRError (incl. 'cancelled') still reach Job, which reports them as before."""
    def run(progress):
        try:
            return fn(progress)
        except MemoryError:
            raise
        except Exception as e:  # noqa: BLE001
            po = sys.modules.get('brahmi_transcript.page_ocr')
            if po is not None and isinstance(e, getattr(po, 'OCRError', ())):
                raise
            return dict(status='error', kind='internal', error=f'{type(e).__name__}: {e}', log=save_error(traceback.format_exc()))
    return run


TAG = {'soft': '#5A5F6E', 'warn': '#7A5B00', 'err': '#9B2C2C'}   # Word card tag colours (the shell sets them per theme)


class WordsCard(QFrame):
    """The words as written (Dhamma Lipi + Roman reading), in input order, each with a short status."""

    def __init__(self):
        super().__init__(); self.setObjectName('card')
        lay = QVBoxLayout(self); lay.setContentsMargins(16, 10, 16, 12); lay.setSpacing(6)
        head = QHBoxLayout(); t = QLabel('WORD'); t.setObjectName('cardTitle'); t.setAccessibleName('Word')
        sub = QLabel('as written · reading'); sub.setObjectName('hint'); head.addWidget(t); head.addWidget(sub); head.addStretch(1)
        lay.addLayout(head)
        self.body = QLabel(); self.body.setWordWrap(True); self.body.setTextFormat(Qt.RichText)
        self.body.setTextInteractionFlags(Qt.TextSelectableByMouse); self.body.setMinimumHeight(28)
        self.body.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        lay.addWidget(self.body)
        self.clear()

    def clear(self, msg='The word and its reading appear here.'):
        self._last = None
        self.body.setText(f'<span style="color:{TAG["soft"]}">{msg}</span>')

    def rerender(self):
        if getattr(self, '_last', None) is not None:
            self.show_items(self._last)

    def show_items(self, items):
        self._last = items
        S, W, E = TAG['soft'], TAG['warn'], TAG['err']
        rows = []
        for it in items:
            tag = {'found': '', 'variant': f' <span style="color:{W}">(spelling variant)</span>',
                   'ambiguous': f' <span style="color:{W}">(two possible words)</span>', 'name': f' <span style="color:{S}">(name)</span>',
                   'not_found': f' <span style="color:{E}">(not in the list)</span>',
                   'no_match': f' <span style="color:{E}">(no matching list word)</span>',
                   'unreadable': f' <span style="color:{E}">(not readable)</span>'}.get(it['status'], '')
            # the text is rich text: escape both fields (an unknown token is the user's raw input, e.g. '<u>z<')
            size = 22 if len(items) == 1 else 17          # several words: compact wrapping row (fits at 150 % scaling)
            if it['status'] == 'unreadable':              # never show low-confidence letters; they are in Diagnostics
                rows.append(f'<span style="font-size:{size}pt">—</span>{tag}'); continue
            hist = (it.get('status_hist') or '').lower()  # historical (attested) entry or a modern Marathi rendering
            if it['kind'] == 'word' and it['status'] in ('found', 'variant', 'ambiguous') and hist:
                origin = ('attested Ashokan Prakrit' if hist.startswith('historical') else
                          'modern rendering, spelling also attested' if 'attested' in hist else 'modern Marathi rendering')
                tag += f' <span style="color:{S}; font-size:9pt">({_esc(origin)})</span>'
            rows.append(f'<span style="font-family:\'{BRAHMI_FONT}\'; font-size:{size}pt">{_esc(str(it["dhamma_lipi"]))}</span>'
                        f'&nbsp;<span style="font-size:11pt">{_esc(str(it["roman"]))}</span>{tag}')
        self.body.setText(('<br>' if len(rows) == 1 else '&nbsp;&nbsp;&nbsp;·&nbsp;&nbsp;&nbsp; ').join(rows) if rows else '')


class TextDialog(QDialog):
    def __init__(self, parent, title, html=None, text=None):
        super().__init__(parent); self.setWindowTitle(title); self.resize(720, 520)
        v = QVBoxLayout(self)
        if html is not None:
            lab = QLabel(html); lab.setWordWrap(True); lab.setTextFormat(Qt.RichText); lab.setFont(font(UI_FONT, 10))
            lab.setTextInteractionFlags(Qt.TextSelectableByMouse)
            sc = QScrollArea(); sc.setWidgetResizable(True); sc.setWidget(lab); v.addWidget(sc, 1)
        else:
            ed = QPlainTextEdit(text or ''); ed.setReadOnly(True); ed.setFont(font('Consolas', 9.5)); v.addWidget(ed, 1)
        bb = QDialogButtonBox(QDialogButtonBox.Close); bb.rejected.connect(self.reject); bb.accepted.connect(self.accept); v.addWidget(bb)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_NAME); self.setWindowIcon(QIcon(str(paths.ASSETS / 'logo.ico')))
        self.resize(1120, 720); self.setMinimumSize(720, 540)
        self.pool = __import__('PySide6.QtCore', fromlist=['QThreadPool']).QThreadPool(); self.pool.setMaxThreadCount(1)
        self.signals = WorkerSignals()
        self.signals.progress.connect(self._on_progress); self.signals.done.connect(self._on_done); self.signals.failed.connect(self._on_failed)
        self.run_id = 0; self.active = {}; self.photo_path = None
        self.last = {'text': None, 'photo': None}
        root = QWidget(); root.setObjectName('root'); self.setCentralWidget(root)
        v = QVBoxLayout(root); v.setContentsMargins(24, 16, 24, 12); v.setSpacing(8)
        v.addLayout(self._header())
        self.tabs = QTabWidget(); self.tabs.setDocumentMode(True)
        self.tabs.addTab(self._text_tab(), 'Text'); self.tabs.addTab(self._photo_tab(), 'Photo')
        self.tabs.setTabToolTip(0, 'Look up typed or pasted words (Ctrl+1)'); self.tabs.setTabToolTip(1, 'Read a photo of a word (Ctrl+2)')
        v.addWidget(self.tabs, 1)
        self.status = QLabel('Ready.'); self.status.setObjectName('status'); v.addWidget(self.status)
        self._status_mode = None                            # which tab ('text'/'photo') wrote the shared status line
        QShortcut(QKeySequence('Ctrl+Return'), self, activated=self._go)
        QShortcut(QKeySequence('Ctrl+Enter'), self, activated=self._go)
        QShortcut(QKeySequence('Ctrl+O'), self, activated=self._choose_photo)
        QShortcut(QKeySequence('Ctrl+1'), self, activated=lambda: (self.tabs.setCurrentIndex(0), self.text_in.setFocus()))
        QShortcut(QKeySequence('Ctrl+2'), self, activated=lambda: self.tabs.setCurrentIndex(1))
        QShortcut(QKeySequence('F1'), self, activated=self._key_help)
        self.text_in.setFocus()

    # ---------- layout
    def _header(self):
        h = QHBoxLayout(); h.setSpacing(12)
        logo = QLabel(); pm = QPixmap(str(paths.ASSETS / 'logo_256.png')); dpr = self.devicePixelRatioF() or 1.0
        pm = pm.scaled(int(40 * dpr), int(40 * dpr), Qt.KeepAspectRatio, Qt.SmoothTransformation); pm.setDevicePixelRatio(dpr)
        logo.setPixmap(pm); logo.setAccessibleName('Dhamma Lipi logo')
        t = QVBoxLayout(); t.setSpacing(0)
        a = QLabel(APP_NAME); a.setObjectName('title')
        b = QLabel('Dhamma Lipi words → English and Marathi'); b.setObjectName('subtitle')
        t.addWidget(a); t.addWidget(b)
        self.diag_btn = QPushButton('Diagnostics'); self.diag_btn.setObjectName('ghost'); self.diag_btn.setToolTip('Raw reading, alternatives and scores of the last result')
        self.diag_btn.clicked.connect(self._diagnostics)
        about = QPushButton('About'); about.setObjectName('ghost'); about.clicked.connect(self._about)
        h.addWidget(logo); h.addLayout(t); h.addStretch(1); h.addWidget(self.diag_btn); h.addWidget(about)
        return h

    def _results(self, prefix):
        banner = QLabel(); banner.setObjectName('note'); banner.setWordWrap(True); banner.setVisible(False)
        words = WordsCard()
        en = ResultCard('English', font(UI_FONT, 12), 'The English meaning appears here.', 'Copy the English meaning')
        mr = ResultCard('मराठी · Marathi', font(MARATHI_FONT, 12.5), 'मराठी अर्थ येथे दिसेल.', 'Copy the Marathi meaning')
        col = results_column([banner, words, en, mr])
        setattr(self, prefix + '_banner', banner); setattr(self, prefix + '_words', words)
        setattr(self, prefix + '_en', en); setattr(self, prefix + '_mr', mr)
        return col

    def _split(self, left, right):
        return responsive_splitter(left, right, self)

    def resizeEvent(self, e):
        super().resizeEvent(e); relayout_splitters(self)

    def _text_tab(self):
        w = QWidget(); outer = QVBoxLayout(w); outer.setContentsMargins(0, 12, 0, 0)
        left = QWidget(); l = QVBoxLayout(left); l.setContentsMargins(0, 0, 0, 0); l.setSpacing(8)
        head = QHBoxLayout()
        t = QLabel('Dhamma Lipi word or words'); t.setObjectName('sectionTitle')
        clear = QPushButton('Clear'); clear.clicked.connect(lambda: (self.text_in.clear(), self.text_in.setFocus()))
        head.addWidget(t); head.addStretch(1); head.addWidget(clear)
        l.addLayout(head)
        opts = QHBoxLayout()
        self.phonetic = QCheckBox('Type with Latin keys'); self.phonetic.toggled.connect(self._phonetic_toggled)
        # saved only on a user click (clicked is not emitted by setChecked): the env override and test harnesses that call
        # setChecked must not overwrite the user's saved choice
        self.phonetic.clicked.connect(lambda on: QSettings('DhammaLipi', 'DhammaLipi').setValue('phonetic', bool(on)))
        self.phonetic.setAccessibleName('Phonetic typing: Latin keys produce Dhamma Lipi')
        self.typing_state = QLabel(''); self.typing_state.setObjectName('badge'); self.typing_state.hide()
        self.typing_state.setAccessibleName('Typing mode')
        helpb = QPushButton('Keys'); helpb.setObjectName('ghost'); helpb.setToolTip('Key list for Latin-key typing (F1)'); helpb.clicked.connect(self._key_help)
        self.key_help_btn = helpb
        opts.addWidget(self.phonetic); opts.addWidget(self.typing_state); opts.addStretch(1); opts.addWidget(helpb)
        l.addLayout(opts)
        self.text_in = BrahmiEdit(); self.text_in.setFont(font(BRAHMI_FONT, 22))
        self.text_in.setPlaceholderText('Paste Dhamma Lipi here, or tick “Type with Latin keys”')
        self.text_in.setAccessibleName('Dhamma Lipi input')
        self.text_in.textChanged.connect(self._text_changed); self.text_in.capsLockSeen.connect(self._caps_note)
        self.text_in.compositionChanged.connect(self._typing_badge)
        self.phonetic.toggled.connect(lambda on: self._typing_badge(''))
        self.text_in.installEventFilter(self)                  # Caps Lock key: re-check the Caps Lock note
        self.text_in.setMinimumHeight(96); self.text_in.setMaximumHeight(220)   # a word or a few: a compact box
        l.addWidget(self.text_in)
        self.caps = QLabel(''); self.caps.setObjectName('hint'); l.addWidget(self.caps)
        self.text_go = QPushButton('Look up'); self.text_go.setObjectName('primary'); self.text_go.setToolTip('Look up (Ctrl+Enter)')
        self.text_go.setMinimumWidth(150)
        self.text_go.clicked.connect(self._lookup_text)
        b = QHBoxLayout(); b.addWidget(self.text_go); b.addStretch(1); l.addLayout(b)
        l.addStretch(1)
        s = QSettings('DhammaLipi', 'DhammaLipi')
        on = os.environ.get('DHAMMA_PHONETIC_DEFAULT')         # one-off override for this run; never saved
        self.phonetic.setChecked(on == '1' if on is not None else s.value('phonetic', False, bool))
        self.t_left, self.t_col = left, self._results('t')
        outer.addWidget(self._split(left, self.t_col), 1)
        return w

    def _photo_tab(self):
        w = QWidget(); outer = QVBoxLayout(w); outer.setContentsMargins(0, 12, 0, 0)
        left = QWidget(); l = QVBoxLayout(left); l.setContentsMargins(0, 0, 0, 0); l.setSpacing(8)
        head = QHBoxLayout(); t = QLabel('Photo of a word'); t.setObjectName('sectionTitle')
        choose = QPushButton('Choose photo…'); choose.setToolTip('Ctrl+O'); choose.clicked.connect(self._choose_photo)
        head.addWidget(t); head.addStretch(1); head.addWidget(choose); l.addLayout(head)
        self.drop = DropArea(); self.drop.setText(DROP_TEXT)
        self.drop.fileDropped.connect(self._set_photo); self.drop.installEventFilter(self)
        l.addWidget(self.drop, 1)
        self.photo_name = QLabel(''); self.photo_name.setObjectName('hint'); l.addWidget(self.photo_name)
        self.photo_go = QPushButton('Read photo'); self.photo_go.setObjectName('primary'); self.photo_go.setEnabled(False)
        self.photo_go.setToolTip('Read photo (Ctrl+Enter)'); self.photo_go.clicked.connect(self._read_photo)
        self.photo_go.setMinimumWidth(150)
        self.bar = QProgressBar(); self.bar.setRange(0, 0); self.bar.setVisible(False); self.bar.setTextVisible(False)
        b = QHBoxLayout(); b.addWidget(self.photo_go); b.addStretch(1); l.addLayout(b); l.addWidget(self.bar)
        self.p_left, self.p_col = left, self._results('p')
        outer.addWidget(self._split(left, self.p_col), 1)
        return w

    def eventFilter(self, obj, ev):
        from PySide6.QtCore import QEvent
        # getattr: text_in receives events (reparenting) while the window is still being built, before self.drop exists
        if obj is getattr(self, 'text_in', None) and ev.type() == QEvent.KeyRelease and ev.key() == Qt.Key_CapsLock:
            QTimer.singleShot(0, self._caps_check)          # Caps Lock toggled while typing: the note may no longer apply
        elif obj is getattr(self, 'drop', None) and ev.type() == QEvent.KeyPress and ev.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self._choose_photo(); return True
        return super().eventFilter(obj, ev)

    # ---------- state
    def _clear_results(self, prefix, words_msg=None):
        getattr(self, prefix + '_banner').setVisible(False)
        getattr(self, prefix + '_words').clear(*( [words_msg] if words_msg else []))
        getattr(self, prefix + '_en').set_empty(); getattr(self, prefix + '_mr').set_empty()

    def _banner(self, prefix, msg, kind='warn'):
        b = getattr(self, prefix + '_banner')
        if not msg:
            b.setVisible(False); return
        b.setProperty('kind', 'error' if kind == 'error' else 'warn'); b.style().unpolish(b); b.style().polish(b)
        b.setText(msg); b.setVisible(True)

    def _cancel(self, mode):
        """Cancel every run of this mode; returns True if one was running or queued."""
        hit = False
        for rid, a in list(self.active.items()):
            if a['mode'] == mode:
                a['cancel'] = True; del self.active[rid]; hit = True
        if mode == 'photo':
            self.bar.setVisible(False)
        return hit

    def _photo_busy(self):
        return any(a['mode'] == 'photo' for a in self.active.values())

    def _say(self, mode, msg):
        self.status.setText(msg); self._status_mode = mode

    def _reset_status(self):
        # the status line is shared by both tabs: only a text-tab message is reset here, so a photo
        # message ('Photo ready…', 'Reading the photo…', a photo error) stays until the photo tab changes it
        if self._status_mode != 'photo':
            self._say(None, 'Reading the photo…' if self._photo_busy() else 'Ready.')

    def _text_changed(self):
        cancelled = self._cancel('text')
        if self.last['text'] is not None or self.t_banner.isVisible():
            self._clear_results('t'); self.last['text'] = None; cancelled = True
        if cancelled:                                       # 'Looking up…' / 'Done.' no longer describe the box
            self._reset_status()
        self._caps_check()

    def _caps_note(self, _):
        self.caps.setText('Caps Lock is on: letters are read as if it were off (use Shift for A, T, N …).')

    def _caps_check(self):
        """Drop the Caps Lock note once it no longer applies (box empty, phonetic typing off, or Caps Lock off)."""
        if self.caps.text() and (not self.text_in.toPlainText().strip() or not self.phonetic.isChecked()
                                 or not _typing.caps_lock_on()):
            self.caps.setText('')

    def _phonetic_toggled(self, on):
        self.text_in.set_phonetic(on)                       # saving the choice: see the clicked connection in _text_tab
        self._caps_check()
        self.text_in.setFocus()

    def _key_help(self):
        TextDialog(self, 'Keyboard help', html=KEY_HELP_HTML).exec()

    def _typing_badge(self, latin):
        if not self.phonetic.isChecked():
            self.typing_state.hide(); return
        self.typing_state.setText(f'Latin keys → Dhamma Lipi · typing: {latin}' if latin else 'Latin keys → Dhamma Lipi'); self.typing_state.show()

    def _choose_photo(self):
        f, _ = QFileDialog.getOpenFileName(self, 'Choose a photo of a word', str(Path.home() / 'Pictures'), 'Images (*.jpg *.jpeg *.png)')
        if f:
            self._set_photo(f)

    def _set_photo(self, f):
        self._cancel('photo'); self._clear_results('p'); self.last['photo'] = None
        self.tabs.setCurrentIndex(1)
        if not self.drop.show_image(f):
            # show_empty() restores the Brahmi Transcript placeholder: put this app's text back
            self.photo_path = None; self.photo_go.setEnabled(False); self.drop.show_empty(); self.drop.setText(DROP_TEXT)
            self.photo_name.setText(''); self._say('photo', 'The photo could not be opened.')
            self._banner('p', 'This file could not be opened as an image. Choose a JPG or PNG photo.', 'error'); return
        self.photo_path = f; self.photo_name.setText(Path(f).name); self.photo_go.setEnabled(True)
        self._say('photo', 'Photo ready. Press “Read photo” (Ctrl+Enter).')
        self.photo_go.setFocus()

    def _go(self):
        if self.tabs.currentIndex() == 0:
            self._lookup_text()
        elif self.photo_path and self.photo_go.isEnabled():   # Ctrl+Enter must not restart a read that is running
            self._read_photo()

    # ---------- runs
    def _start(self, mode, fn, key):
        self._cancel(mode)
        self.run_id += 1; rid = self.run_id
        self.active[rid] = dict(mode=mode, key=key, cancel=False, started=time.perf_counter())
        self.pool.start(Job(rid, guarded(fn), self.signals, MEMORY_MSG[mode]))
        return rid

    def _lookup_text(self):
        self.text_in.commit()
        text = self.text_in.toPlainText()
        self.last['text'] = None                            # Diagnostics must not show an older result meanwhile
        if not text.strip():
            self._clear_results('t'); self._banner('t', 'Type or paste a Dhamma Lipi word first.'); self.text_in.setFocus()
            self._reset_status(); return
        try:
            d = user_dir(); (d / 'last_text_input.json').write_text(json.dumps(dict(text=text), ensure_ascii=False), encoding='utf-8')
        except OSError:
            pass
        self._say('text', 'Looking up…')

        def work(progress):
            from .respond import text_response
            return text_response(text, get_vocab())
        self._start('text', work, text)

    def _read_photo(self):
        if not self.photo_path:
            self._banner('p', 'Choose or drop a photo first.'); return
        if self._photo_busy():                              # already reading (the button is disabled meanwhile)
            return
        path = self.photo_path; self.last['photo'] = None
        self._clear_results('p', 'Reading the photo…'); self.photo_go.setEnabled(False)
        self._say('photo', 'Reading the photo…')
        rid_box = {}

        def work(progress):
            ocr = get_word_ocr(progress)
            progress('Reading the photo…')
            from .respond import photo_response
            with READ_LOCK:
                res = ocr.read(path, cancelled=lambda: self.active.get(rid_box.get('rid'), {}).get('cancel', True))
            return photo_response(res, get_vocab())
        rid_box['rid'] = self._start('photo', work, path)
        self.bar.setVisible(True)                           # after _start: its _cancel('photo') hides the bar

    def _current(self, rid):
        a = self.active.get(rid)
        if a is None or a['cancel']:
            return None
        if a['mode'] == 'text' and a['key'] != self.text_in.toPlainText():
            return None
        if a['mode'] == 'photo' and a['key'] != self.photo_path:
            return None
        return a

    def _on_progress(self, rid, msg):
        a = self._current(rid)
        if a:
            self._say(a['mode'], msg)

    def _on_done(self, rid, res):
        a = self._current(rid)
        if a is None:
            return
        if res.get('status') == 'error':                    # internal error caught by guarded()
            self._fail(rid, a, res['kind'], '', res.get('error'), res.get('log')); return
        del self.active[rid]
        mode = a['mode']; prefix = 't' if mode == 'text' else 'p'
        if mode == 'photo':
            self.bar.setVisible(False); self.photo_go.setEnabled(True)
        res = dict(res, input=a['key'], seconds_wall=round(time.perf_counter() - a['started'], 2))
        self.last[mode] = res; save_log(mode, res)
        self._show(prefix, res)
        self._say(mode, {'ok': 'Done.', 'not_found': 'Done: not in the list.' if mode == 'text' else 'Done: no matching list word.', 'no_text': 'No word found.',
                             'unreadable': 'Not readable.', 'empty': 'Nothing to look up.'}.get(res['status'], 'Done.'))

    def _show(self, prefix, res):
        words, en, mr = getattr(self, prefix + '_words'), getattr(self, prefix + '_en'), getattr(self, prefix + '_mr')
        self._banner(prefix, res.get('message', ''), 'warn' if res['status'] in ('ok', 'not_found') else 'error')
        items = res['items']
        if prefix == 'p':
            items = [item for item in items if item['status'] in ('found', 'name')]
        if items:
            words.show_items(items)
        else:
            words.clear('—')
        if res['english']:
            en.set_text(res['english']); mr.set_text(res['marathi'])
        else:
            en.set_info('No meaning to show.'); mr.set_info('दाखवण्यासाठी अर्थ नाही.')

    def _on_failed(self, rid, kind, msg):
        a = self._current(rid)
        if a is None:
            return
        self._fail(rid, a, kind, msg)

    def _fail(self, rid, a, kind, msg, detail=None, log=None):
        del self.active[rid]
        prefix = 't' if a['mode'] == 'text' else 'p'
        if a['mode'] == 'photo':
            self.bar.setVisible(False); self.photo_go.setEnabled(True)
        if kind == 'internal':                              # Job's text ('Unexpected error (…). Details were saved to …')
            detail, msg = detail or msg, INTERNAL_MSG[a['mode']]   # goes to the log only
        self._clear_results(prefix, '—')
        self._banner(prefix, msg, 'error')
        self._say(a['mode'], {'memory': 'Not enough memory.', 'ocr': 'The photo could not be read.',
                             'translation': 'The lookup failed.'}.get(kind, 'Something went wrong.'))
        err = dict(status='error', kind=kind, message=msg, input=a['key'], items=[],
                   seconds_wall=round(time.perf_counter() - a['started'], 2),
                   **{k: v for k, v in (('error', detail), ('error_log', log)) if v})
        self.last[a['mode']] = err; save_log(a['mode'], err)   # Diagnostics shows this failure, not an older result

    def _diagnostics(self):
        mode = 'text' if self.tabs.currentIndex() == 0 else 'photo'
        res = self.last.get(mode)
        if not res:
            TextDialog(self, 'Diagnostics', text='No result yet on this tab.').exec(); return
        body = dict(status=res.get('status'), input=res.get('input'), seconds=res.get('seconds_wall'),
                    **{k: res[k] for k in ('kind', 'message', 'error', 'error_log') if res.get('status') == 'error' and k in res},
                    items=[{k: v for k, v in it.items() if k in ('kind', 'status', 'entry_id', 'dhamma_lipi', 'roman', 'query', 'note',
                                                                 'status_hist', 'source_language')}
                           for it in res.get('items', [])], diagnostics=res.get('diagnostics'))
        TextDialog(self, 'Diagnostics', text=json.dumps(body, indent=1, ensure_ascii=False, default=str)
                   + f'\n\nSaved log: {user_dir() / "logs"}').exec()

    def closeEvent(self, e):
        # cancel every run (the photo reader checks the flag while locating words) and drop queued jobs, so the process
        # does not stay alive reading photos nobody will see; main() waits briefly for the running job
        self._cancel('photo'); self._cancel('text'); self.pool.clear()
        super().closeEvent(e)

    def _about(self):
        TextDialog(self, 'About Dhamma Lipi', html=f"""<h3>Dhamma Lipi {__version__}</h3>
<p>Look up Dhamma Lipi (Brahmi script) words — typed, pasted or photographed — in a list of 3,000 simple words
with English and Marathi meanings. Full names are shown in Roman and Marathi spelling without a dictionary meaning.</p>
<p>Word list: data/dhamma_lipi_words.csv (historical Ashokan Prakrit words marked as attested; modern Marathi words
rendered in Dhamma Lipi are marked as modern renderings). Sources are listed per word.</p>
<p>Photo reading works best on a clear photo with the word filling most of the frame.</p>""").exec()


def main(argv=None):
    import ctypes
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('DhammaLipi.App.7')
    except Exception:  # noqa: BLE001
        pass
    app = QApplication(argv or sys.argv)
    app.setApplicationName(APP_NAME); app.setWindowIcon(QIcon(str(paths.ASSETS / 'logo.ico')))
    app.setFont(font(UI_FONT, 10)); app.setStyleSheet(STYLE)
    w = MainWindow(); w.show()
    code = app.exec()
    w.pool.clear()
    if not w.pool.waitForDone(3000):
        # a cancelled job that cannot stop yet (model loading, recognition between cancel checks) would keep the
        # process alive until it ends (~QThreadPool waits for it): end the process now; logs are already written
        os._exit(code)
    return code
