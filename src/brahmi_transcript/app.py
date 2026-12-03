"""Brahmi Transcript — Windows desktop translator for Ashokan Brahmi (PySide6).

Text mode: Unicode Brahmi -> reading (Roman + Devanagari script conversion) -> English and Marathi.
Image mode: photo -> automatic text-line detection + recognition -> the same reading and translation backend.
OCR and translation run in a background worker; the recognition model is loaded once and reused.
Every run gets an id; a result is shown only if it belongs to the newest run and the input has not changed since.
"""
import os, sys, json, time, threading, traceback
from pathlib import Path

from PySide6.QtCore import Qt, QObject, QRunnable, QThreadPool, Signal, QSize, QUrl, QTimer
from PySide6.QtGui import QFont, QIcon, QPixmap, QKeySequence, QShortcut, QGuiApplication, QDesktopServices, QImageReader
from PySide6.QtWidgets import (QApplication, QWidget, QMainWindow, QLabel, QPushButton, QPlainTextEdit, QTabWidget,
                               QVBoxLayout, QHBoxLayout, QFrame, QFileDialog, QSizePolicy, QProgressBar, QToolButton,
                               QMenu, QScrollArea, QSplitter, QMessageBox, QCheckBox, QComboBox)

from . import paths, __version__
from .pipeline import translate_text, new_run_dir
from .translate import TranslationError
from .typing import BrahmiEdit
LANGUAGES = [('auto', 'Language: automatic'), ('prakrit', 'Ashokan / Pali Prakrit'), ('later_prakrit', 'Later Prakrit'),
             ('old_tamil', 'Old Tamil (Tamil-Brahmi)'), ('sanskrit', 'Sanskrit')]
KEY_HELP = ('Phonetic keys (Lexilogos style): a aa/A i ii/I u uu/U e ai o au · k kh g gh G c ch j jh J · T Th D Dh N (retroflex) · '
            't th d dh n · p ph b bh m · y r l v · sh/z = ś, S = ṣ, s, h · L = ḷ, zh = ḻ, R = ṟ, n2 = ṉ (Tamil-Brahmi) · '
            'M = ṃ, H = ḥ, & = virama, | = danda. A word ends with Space or Enter.')

APP_NAME = 'Brahmi Transcript'
BRAHMI_FONT = 'Segoe UI Historic'
MARATHI_FONT = 'Nirmala UI'
UI_FONT = 'Segoe UI'

INK = '#1F2433'; INK_SOFT = '#5A5F6E'; STONE = '#F3EEE4'; STONE_2 = '#E8E0D0'; CARD = '#FFFDF8'
LINE = '#D8CDB8'; INDIGO = '#3A3D99'; INDIGO_DARK = '#2E3180'; ERR = '#9B2C2C'; ERR_BG = '#FBEDEA'; WARN_BG = '#FFF6DF'
INDIGO_SOFT = '#ECEDFA'; FOCUS = '#9EA2F0'

# Design tokens (one place): an 8 px spacing system, one accent colour (INDIGO), two radii, a short type scale.
TOKENS = dict(space=8, space2=16, space3=24, radius=8, radius_lg=12,
              font_title=14, font_section=10.5, font_body=10, font_small=9, font_result=12, font_brahmi=20)

STYLE = f"""
QMainWindow, QWidget#root {{ background: {STONE}; }}
QLabel {{ color: {INK}; }}
QLabel#title {{ font-size: {TOKENS['font_title']}pt; font-weight: 600; color: {INK}; }}
QLabel#subtitle {{ font-size: {TOKENS['font_small']}pt; color: {INK_SOFT}; }}
QLabel#sectionTitle {{ font-size: {TOKENS['font_section']}pt; font-weight: 600; color: {INK}; }}
QLabel#cardTitle {{ font-size: {TOKENS['font_small']}pt; font-weight: 600; color: {INK_SOFT}; letter-spacing: 0.5px; }}
QLabel#hint {{ font-size: {TOKENS['font_small']}pt; color: {INK_SOFT}; }}
QLabel[tone="muted"] {{ color: {INK_SOFT}; }}
QLabel[tone="error"] {{ color: {ERR}; }}
QLabel#status {{ font-size: {TOKENS['font_small']}pt; color: {INK_SOFT}; }}
QLabel#badge {{ font-size: {TOKENS['font_small']}pt; color: {INDIGO_DARK}; background: {INDIGO_SOFT}; border: 1px solid #C9CBF2;
                border-radius: {TOKENS['radius']}px; padding: 2px 8px; }}
QLabel#note {{ font-size: {TOKENS['font_small']}pt; color: {INK}; background: {WARN_BG}; border: 1px solid #E9D49A;
               border-radius: {TOKENS['radius']}px; padding: 6px 10px; }}
QLabel#note[kind="error"] {{ background: {ERR_BG}; border: 1px solid #E3B5AE; }}
QTabWidget::pane {{ border: none; }}
QTabBar {{ background: {STONE}; }}
QTabWidget::tab-bar {{ left: 0px; }}
QSplitter::handle {{ background: {STONE}; }}
QTabBar::tab {{ background: transparent; color: {INK_SOFT}; padding: {TOKENS['space']}px {TOKENS['space2']}px; margin-right: 4px;
               font-size: {TOKENS['font_section']}pt; border-bottom: 2px solid transparent; }}
QTabBar::tab:hover {{ color: {INK}; }}
QTabBar::tab:selected {{ color: {INDIGO_DARK}; border-bottom: 2px solid {INDIGO}; font-weight: 600; }}
QTabBar::tab:focus {{ outline: none; text-decoration: underline; }}
QTabWidget#modes > QTabBar::tab {{ font-size: 11pt; padding: {TOKENS['space']}px {TOKENS['space3']}px; margin-right: 2px;
               border: 1px solid {LINE}; border-bottom: 1px solid {LINE}; background: {CARD}; border-radius: {TOKENS['radius']}px; }}
QTabWidget#modes > QTabBar::tab:selected {{ background: {INDIGO}; color: white; border: 1px solid {INDIGO}; }}
QTabWidget#modes > QTabBar::tab:hover:!selected {{ background: {STONE_2}; }}
QTabWidget#modes > QTabBar::tab:focus {{ text-decoration: none; border: 2px solid {FOCUS}; }}
QFrame#card {{ background: {CARD}; border: 1px solid {LINE}; border-radius: {TOKENS['radius_lg']}px; }}
QFrame#card[state="error"] {{ background: {ERR_BG}; border: 1px solid #E3B5AE; }}
QFrame#card[state="warn"] {{ background: {WARN_BG}; border: 1px solid #E9D49A; }}
QFrame#card[state="info"] {{ background: {CARD}; border: 1px dashed {LINE}; }}
QFrame#card[state="loading"] {{ background: {CARD}; border: 1px solid {FOCUS}; }}
QPlainTextEdit {{ background: {CARD}; color: {INK}; border: 1px solid {LINE}; border-radius: {TOKENS['radius_lg']}px; padding: 10px;
                 selection-background-color: #C9CBF2; }}
QPlainTextEdit:focus {{ border: 2px solid {INDIGO}; }}
QPushButton {{ background: {CARD}; color: {INK}; border: 1px solid {LINE}; border-radius: {TOKENS['radius']}px; padding: 6px 14px;
               font-size: {TOKENS['font_body']}pt; min-height: 20px; }}
QPushButton:hover {{ background: {STONE_2}; border-color: #BFB29A; }}
QPushButton:pressed {{ background: #DED4C0; }}
QPushButton:focus {{ border: 2px solid {INDIGO}; }}
QPushButton:disabled {{ color: #A39D90; background: #F7F3EB; }}
QPushButton#ghost {{ background: transparent; border: 1px solid transparent; color: {INK_SOFT}; }}
QPushButton#ghost:hover {{ background: {STONE_2}; color: {INK}; border: 1px solid {LINE}; }}
QPushButton#ghost:focus {{ border: 2px solid {INDIGO}; color: {INK}; }}
QPushButton#ghost:disabled {{ color: #BDB6A8; background: transparent; }}
QPushButton#primary {{ background: {INDIGO}; color: white; border: none; font-size: 11pt; font-weight: 600; padding: 10px 28px;
                       border-radius: {TOKENS['radius']}px; min-height: 24px; }}
QPushButton#primary:hover {{ background: {INDIGO_DARK}; }}
QPushButton#primary:pressed {{ background: #25276A; }}
QPushButton#primary:focus {{ border: 2px solid {FOCUS}; }}
QPushButton#primary:disabled {{ background: #9FA1C9; color: #EEEEF8; }}
QToolButton {{ background: {CARD}; color: {INK}; border: 1px solid {LINE}; border-radius: {TOKENS['radius']}px; padding: 6px 12px;
               font-size: {TOKENS['font_body']}pt; }}
QToolButton:hover {{ background: {STONE_2}; }}
QToolButton:focus {{ border: 2px solid {INDIGO}; }}
QToolButton::menu-indicator {{ subcontrol-position: right center; subcontrol-origin: padding; left: -4px; }}
QComboBox {{ background: {CARD}; color: {INK}; border: 1px solid {LINE}; border-radius: {TOKENS['radius']}px; padding: 5px 10px;
             font-size: {TOKENS['font_body']}pt; min-height: 20px; }}
QComboBox:hover {{ border-color: #BFB29A; }}
QComboBox:focus {{ border: 2px solid {INDIGO}; }}
QComboBox::drop-down {{ border: none; width: 24px; }}
QComboBox QAbstractItemView {{ background: {CARD}; color: {INK}; border: 1px solid {LINE}; selection-background-color: {INDIGO_SOFT};
                               selection-color: {INK}; padding: 4px; }}
QCheckBox {{ color: {INK}; spacing: 6px; font-size: {TOKENS['font_body']}pt; }}
QCheckBox:focus {{ outline: none; text-decoration: underline; }}
QProgressBar {{ border: none; background: {STONE_2}; height: 4px; border-radius: 2px; max-height: 4px; }}
QProgressBar::chunk {{ background: {INDIGO}; border-radius: 2px; }}
QScrollArea {{ border: none; background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {LINE}; border-radius: 3px; min-height: 28px; }}
QScrollBar::handle:vertical:hover {{ background: #BFB29A; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
QScrollBar:horizontal {{ height: 0px; }}
QMenu {{ background: {CARD}; color: {INK}; border: 1px solid {LINE}; padding: 4px; }}
QMenu::item {{ padding: 6px 18px; border-radius: 6px; }}
QMenu::item:selected {{ background: {INDIGO_SOFT}; }}
QDialog {{ background: {STONE}; }}
QToolTip {{ background: {INK}; color: white; border: none; padding: 4px 8px; }}
"""


# ------------------------------------------------------------------ background work
class WorkerSignals(QObject):
    progress = Signal(int, str)            # run_id, message
    done = Signal(int, object)             # run_id, result dict
    failed = Signal(int, str, str)         # run_id, kind, message


MEMORY_MSG = ('There was not enough free memory to read this photo. Close other programs (or use a smaller photo) '
              'and press Translate again.')


class Job(QRunnable):
    """Runs fn(progress) in the pool; always ends with exactly one done or failed signal.
    memory_msg: text shown on MemoryError (other apps sharing this class name their own buttons)."""

    def __init__(self, run_id, fn, signals, memory_msg=None):
        super().__init__()
        self.run_id, self.fn, self.signals = run_id, fn, signals
        self.memory_msg = memory_msg or MEMORY_MSG
        self.setAutoDelete(True)

    def run(self):
        try:
            res = self.fn(lambda m: self.signals.progress.emit(self.run_id, m))
            self.signals.done.emit(self.run_id, res)
        except TranslationError as e:
            self.signals.failed.emit(self.run_id, 'translation', str(e))
        except MemoryError:
            import gc
            gc.collect()
            self.signals.failed.emit(self.run_id, 'memory', self.memory_msg)
        except Exception as e:  # noqa: BLE001 - shown to the user, full trace in the log
            # an OCRError can only come from a loaded page_ocr; looking it up in sys.modules avoids importing the OCR stack
            # (cv2, recognizer) inside an error path, where a failing import would escape and leave the UI waiting
            po = sys.modules.get(__package__ + '.page_ocr')
            if po is not None and isinstance(e, getattr(po, 'OCRError', ())):
                self.signals.failed.emit(self.run_id, 'ocr', str(e))
            else:
                try:
                    where = paths.user_dir() / 'last_error.txt'
                    where.write_text(traceback.format_exc(), encoding='utf-8')
                    saved = f'Details were saved to {where}.'
                except OSError:                    # disk full / file locked: still report the error
                    saved = 'The details could not be saved.'
                self.signals.failed.emit(self.run_id, 'internal', f'Unexpected error ({type(e).__name__}: {e}). {saved}')


_OCR = None
_OCR_LOCK = threading.Lock()


def get_ocr(progress):
    """Load the recognition model once (first image run) and reuse it."""
    global _OCR
    with _OCR_LOCK:
        if _OCR is None:
            progress('Loading the recognition models (first image only)…')
            from .pipeline import make_ocr
            _OCR = make_ocr()
        return _OCR


# ------------------------------------------------------------------ widgets
def font(family, pt, weight=None):
    f = QFont(family); f.setPointSizeF(pt)
    if weight:
        f.setWeight(weight)
    return f


class ResultCard(QFrame):
    """Titled result panel with a Copy button and empty / loading / success / info / error states. The body is sized to
    its content (a one-line empty state, room for a long passage); the results column scrolls when needed."""

    def __init__(self, title, text_font, empty_text, copy_label, subtitle=None):
        super().__init__()
        self.setObjectName('card')
        self.empty_text = empty_text
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Minimum)
        lay = QVBoxLayout(self); lay.setContentsMargins(16, 10, 16, 12); lay.setSpacing(6)
        head = QHBoxLayout(); head.setSpacing(8)
        self.title = QLabel(title.upper()); self.title.setObjectName('cardTitle'); self.title.setAccessibleName(title)
        head.addWidget(self.title)
        if subtitle:
            sub = QLabel(subtitle); sub.setObjectName('hint'); head.addWidget(sub)
        head.addStretch(1)
        self.copy = QPushButton('Copy'); self.copy.setObjectName('ghost'); self.copy.setAccessibleName(copy_label); self.copy.setToolTip(copy_label)
        self.copy.setCursor(Qt.PointingHandCursor); self.copy.clicked.connect(self._copy)
        head.addWidget(self.copy)
        lay.addLayout(head)
        self.body = QLabel(); self.body.setWordWrap(True); self.body.setFont(text_font)
        self.body.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.TextSelectableByKeyboard)
        self.body.setAlignment(Qt.AlignTop | Qt.AlignLeft); self.body.setMinimumHeight(24)
        self.body.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Minimum)
        lay.addWidget(self.body)
        self.set_empty()

    def _set_state(self, state):
        self.setProperty('state', state); self.style().unpolish(self); self.style().polish(self)

    def _muted(self, tone):
        """'muted' = placeholder or progress text, 'error' = error text, '' = result text (colours come from the stylesheet)."""
        self.body.setProperty('tone', tone); self.body.style().unpolish(self.body); self.body.style().polish(self.body)

    def restyle(self, title, tone, badge=None, copy_icon=None, subtitle_visible=False):
        """Unified shell look: plain-case title, a tinted card ('reading' | 'english' | 'marathi' | 'word'), an icon badge."""
        self.title.setText(title); self.title.setObjectName('resultTitle'); self.title.setAccessibleName(title)
        self.setProperty('tone', tone); self.body.setObjectName('resultBody')
        head = self.layout().itemAt(0).layout()
        for i in range(head.count()):
            wdg = head.itemAt(i).widget()
            if wdg is not None and wdg.objectName() == 'hint' and not subtitle_visible:
                wdg.hide()
        if badge is not None:
            head.insertWidget(0, badge)
        self.copy.setObjectName('copyBtn')
        if copy_icon is not None:
            self.copy.setIcon(copy_icon)
        self.layout().setContentsMargins(16, 12, 16, 14)
        self.style().unpolish(self); self.style().polish(self)

    def set_empty(self):
        self._text = ''; self.body.setTextFormat(Qt.RichText)
        self.body.setText(self.empty_text); self.body.setTextFormat(Qt.PlainText); self._muted('muted')
        self.copy.setEnabled(False); self.copy.setText('Copy'); self._set_state('')

    def set_loading(self, msg):
        self._text = ''; self.body.setTextFormat(Qt.PlainText); self.body.setText(msg); self._muted('muted')
        self.copy.setEnabled(False); self.copy.setText('Copy'); self._set_state('loading')

    def set_info(self, msg):
        """Neutral message (no translation for a name or fragment): not an error, nothing to copy."""
        self._text = ''; self.body.setTextFormat(Qt.PlainText); self.body.setText(msg); self._muted('')
        self.copy.setEnabled(False); self.copy.setText('Copy'); self._set_state('info')

    def set_text(self, text, state=''):
        self._text = text; self.body.setTextFormat(Qt.PlainText); self.body.setText(text); self._muted('')
        self.copy.setEnabled(bool(text)); self.copy.setText('Copy'); self._set_state(state)

    def set_error(self, msg):
        self._text = ''; self.body.setTextFormat(Qt.RichText)
        self.body.setTextFormat(Qt.PlainText); self.body.setText(msg); self._muted('error')
        self.copy.setEnabled(False); self.copy.setText('Copy'); self._set_state('error')

    def text(self):
        return self._text

    def _copy(self):
        if self._text:
            QGuiApplication.clipboard().setText(self._text)
            self.copy.setText('Copied ✓'); QTimer.singleShot(1500, lambda: self.copy.setText('Copy'))
            w = self.window()
            if hasattr(w, 'status'):
                w.status.setText('Copied to the clipboard.')


def results_column(widgets):
    """Result cards stacked top to bottom, each sized to its content, in a scrolling column (long passages scroll; an
    empty state stays compact instead of inflating blank panels)."""
    col = QWidget(); col.setObjectName('resultsCol'); v = QVBoxLayout(col); v.setContentsMargins(0, 0, 4, 0); v.setSpacing(8)
    for w in widgets:
        v.addWidget(w)
    v.addStretch(1)
    sc = QScrollArea(); sc.setWidgetResizable(True); sc.setWidget(col); sc.setFrameShape(QFrame.NoFrame)
    sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    sc.setStyleSheet('QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; }')
    sc.setMinimumWidth(280)
    return sc


def responsive_splitter(left, right, parent):
    """Input panel and results side by side; stacked when the window is narrow (see MainWindow.resizeEvent)."""
    s = QSplitter(Qt.Horizontal); s.setChildrenCollapsible(False); s.setHandleWidth(16)
    s.addWidget(left); s.addWidget(right); s.setStretchFactor(0, 5); s.setStretchFactor(1, 6)
    parent._splitters = getattr(parent, '_splitters', []) + [s]
    return s


NARROW_WIDTH = 900          # below this window width the input and results panels stack vertically


def relayout_splitters(win):
    narrow = win.width() < NARROW_WIDTH
    for s in getattr(win, '_splitters', []):
        want = Qt.Vertical if narrow else Qt.Horizontal
        if s.orientation() != want:
            s.setOrientation(want)


class DropArea(QLabel):
    fileDropped = Signal(str)

    def __init__(self):
        super().__init__()
        self.setAcceptDrops(True); self.setAlignment(Qt.AlignCenter); self.setMinimumSize(320, 260)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setFocusPolicy(Qt.StrongFocus); self.setAccessibleName('Photo drop area. Press Enter to choose a photo.')
        self._pix = None
        self.show_empty()

    def show_empty(self):
        self._pix = None
        self.setProperty('hasImage', False); self.style().unpolish(self); self.style().polish(self)
        if getattr(self, 'themed', False):
            self.setText(getattr(self, 'empty_text', None) or chr(10).join(['Drop a photo here', '', 'JPG, JPEG or PNG'])); return
        self.setStyleSheet(f'QLabel {{ background: {CARD}; border: 2px dashed {LINE}; border-radius: 14px; color: {INK_SOFT}; font-size: 10.5pt; }}'
                           f'QLabel:focus {{ border: 2px dashed {INDIGO}; }}')
        self.setText('Drop a photo of an inscription here\n\nJPG, JPEG or PNG')

    def show_image(self, path):
        r = QImageReader(path); r.setAutoTransform(True)      # respect EXIF orientation in the preview
        img = r.read()
        if img.isNull():
            return False
        self._pix = QPixmap.fromImage(img)
        self.setProperty('hasImage', True); self.style().unpolish(self); self.style().polish(self)
        if getattr(self, 'themed', False):
            self._rescale(); return True
        self.setStyleSheet(f'QLabel {{ background: #2B2A28; border: 1px solid {LINE}; border-radius: 14px; }}'
                           f'QLabel:focus {{ border: 2px solid {INDIGO}; }}')
        self._rescale(); return True

    def _rescale(self):
        if self._pix is not None:
            self.setPixmap(self._pix.scaled(self.size() - QSize(16, 16), Qt.KeepAspectRatio, Qt.SmoothTransformation))

    def resizeEvent(self, e):
        super().resizeEvent(e); self._rescale()

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls() and any(u.toLocalFile().lower().endswith(('.jpg', '.jpeg', '.png')) for u in e.mimeData().urls()):
            e.acceptProposedAction()

    def dropEvent(self, e):
        for u in e.mimeData().urls():
            f = u.toLocalFile()
            if f.lower().endswith(('.jpg', '.jpeg', '.png')):
                self.fileDropped.emit(f); break


EXAMPLES = None


def examples():
    global EXAMPLES
    if EXAMPLES is None:
        try:
            refs = json.loads((paths.ROOT / 'tests' / 'reference_passages.json').read_text(encoding='utf-8'))
            EXAMPLES = [(refs[k]['title'], '\n'.join(refs[k]['brahmi_lines'])) for k in ('nigali_sagar', 'girnar_antiyoka', 'lumbini')]
        except Exception:  # noqa: BLE001
            EXAMPLES = []
    return EXAMPLES


# ------------------------------------------------------------------ main window
class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(QIcon(str(paths.ASSETS / 'logo.ico')))
        self.resize(1180, 760); self.setMinimumSize(760, 560)
        self.pool = QThreadPool(); self.pool.setMaxThreadCount(1)
        self.signals = WorkerSignals()
        self.signals.progress.connect(self._on_progress); self.signals.done.connect(self._on_done); self.signals.failed.connect(self._on_failed)
        self.run_id = 0; self.active = {}        # run_id -> dict(mode, input_key, started, cancel)
        self.image_path = None
        self.last_result = {}; self.runs_started = {'text': 0, 'image': 0}

        root = QWidget(); root.setObjectName('root'); self.setCentralWidget(root)
        v = QVBoxLayout(root); v.setContentsMargins(24, 16, 24, 12); v.setSpacing(8)
        v.addLayout(self._header())
        self.tabs = QTabWidget(); self.tabs.setDocumentMode(True)
        self.tabs.addTab(self._text_tab(), 'Text'); self.tabs.addTab(self._image_tab(), 'Image')
        self.tabs.setTabToolTip(0, 'Translate typed or pasted Brahmi text (Ctrl+1)')
        self.tabs.setTabToolTip(1, 'Translate a photo of an inscription (Ctrl+2)')
        v.addWidget(self.tabs, 1)
        self.status = QLabel('Ready.'); self.status.setObjectName('status'); v.addWidget(self.status)

        self.text_in.setFocus()
        QShortcut(QKeySequence('Ctrl+Return'), self, activated=self._translate_current)
        QShortcut(QKeySequence('Ctrl+Enter'), self, activated=self._translate_current)
        QShortcut(QKeySequence('Ctrl+O'), self, activated=self._choose_photo)
        QShortcut(QKeySequence('Ctrl+1'), self, activated=lambda: (self.tabs.setCurrentIndex(0), self.text_in.setFocus()))
        QShortcut(QKeySequence('Ctrl+2'), self, activated=lambda: self.tabs.setCurrentIndex(1))

    # ---------- layout
    def _header(self):
        h = QHBoxLayout(); h.setSpacing(12)
        logo = QLabel(); pm = QPixmap(str(paths.ASSETS / 'logo_256.png'))
        dpr = self.devicePixelRatioF() or 1.0
        pm = pm.scaled(int(40 * dpr), int(40 * dpr), Qt.KeepAspectRatio, Qt.SmoothTransformation); pm.setDevicePixelRatio(dpr)
        logo.setPixmap(pm); logo.setAccessibleName('Brahmi Transcript logo')
        t = QVBoxLayout(); t.setSpacing(0)
        a = QLabel(APP_NAME); a.setObjectName('title')
        b = QLabel('Brahmi text and photos → reading, English and Marathi'); b.setObjectName('subtitle')
        t.addWidget(a); t.addWidget(b)
        about = QPushButton('About'); about.setObjectName('ghost'); about.clicked.connect(self._about)
        h.addWidget(logo); h.addLayout(t); h.addStretch(1); h.addWidget(about)
        return h

    def _split(self, left, right):
        return responsive_splitter(left, right, self)

    def resizeEvent(self, e):
        super().resizeEvent(e); relayout_splitters(self)

    def _text_tab(self):
        w = QWidget(); lay = QVBoxLayout(w); lay.setContentsMargins(0, 12, 0, 0)
        left = QWidget(); l = QVBoxLayout(left); l.setContentsMargins(0, 0, 0, 0); l.setSpacing(8)
        head = QHBoxLayout(); head.setSpacing(8); lab = QLabel('Brahmi text'); lab.setObjectName('sectionTitle'); head.addWidget(lab); head.addStretch(1)
        ex = QToolButton(); ex.setText('Examples'); ex.setPopupMode(QToolButton.InstantPopup); ex.setAccessibleName('Insert an example passage')
        ex.setToolTip('Insert an example passage')
        m = QMenu(ex)
        for title, txt in examples():
            m.addAction(title, lambda t=txt: self.text_in.setPlainText(t))
        ex.setMenu(m); head.addWidget(ex)
        clear = QPushButton('Clear'); clear.setToolTip('Empty the box and the results'); clear.clicked.connect(lambda: (self.text_in.clear(), self.text_in.setFocus()))
        head.addWidget(clear)
        l.addLayout(head)
        opts = QHBoxLayout(); opts.setSpacing(8)
        self.phonetic = QCheckBox('Type Brahmi with Latin keys'); self.phonetic.setToolTip(KEY_HELP)
        self.phonetic.setAccessibleName('Phonetic typing: Latin keys produce Brahmi')
        self.phonetic.toggled.connect(self._phonetic_toggled); opts.addWidget(self.phonetic)
        # the choice is saved only on a user click (clicked is not emitted by setChecked): the env override and test
        # harnesses that call setChecked must not overwrite the user's saved choice
        self.phonetic.clicked.connect(lambda on: self._settings.setValue('phonetic', bool(on)))
        from PySide6.QtCore import QSettings
        self._settings = QSettings('BrahmiTranscript', 'BrahmiTranscript')
        want = os.environ.get('BRAHMI_PHONETIC_DEFAULT')
        start_on = (want == '1') if want in ('0', '1') else self._settings.value('phonetic', False, type=bool)
        self.typing_state = QLabel(''); self.typing_state.setObjectName('badge'); self.typing_state.hide()
        self.typing_state.setAccessibleName('Typing mode'); opts.addWidget(self.typing_state); opts.addStretch(1)
        self.language = QComboBox(); self.language.setAccessibleName('Source language')
        for code, label in LANGUAGES:
            self.language.addItem(label, code)
        self.language.setToolTip('The script is Brahmi; this chooses how the underlying language is interpreted. '
                                 'Automatic detection is used when unsure.')
        opts.addWidget(self.language)
        l.addLayout(opts)
        self.text_in = BrahmiEdit(); self.text_in.setFont(font(BRAHMI_FONT, 20))
        if start_on:
            self.phonetic.setChecked(True); self.text_in.set_phonetic(True)
        self.text_in.compositionChanged.connect(self._typing_badge)
        self.phonetic.toggled.connect(lambda on: self._typing_badge(''))
        self.text_in.setPlaceholderText('Type or paste Unicode Brahmi, e.g. 𑀤𑁂𑀯𑀸𑀦𑀁𑀧𑀺𑀬𑁂𑀦 … or tick "Type Brahmi with Latin keys" and type dhaMma')
        self.text_in.setAccessibleName('Brahmi text input'); self.text_in.setTabChangesFocus(True)
        self.text_in.textChanged.connect(self._text_changed)
        l.addWidget(self.text_in, 1)
        self.key_help = QLabel(KEY_HELP); self.key_help.setObjectName('hint'); self.key_help.setWordWrap(True)
        self.key_help.setVisible(self.phonetic.isChecked())
        l.addWidget(self.key_help)
        row = QHBoxLayout(); row.setSpacing(12); self.text_go = QPushButton('Translate'); self.text_go.setObjectName('primary')
        self.text_go.setToolTip('Translate (Ctrl+Enter)'); self.text_go.clicked.connect(self._translate_text)
        self.text_prog = QProgressBar(); self.text_prog.setRange(0, 0); self.text_prog.setTextVisible(False); self.text_prog.hide()
        self.text_go.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        row.addWidget(self.text_go); row.addWidget(self.text_prog, 1); row.addStretch(0); l.addLayout(row)

        right = QWidget(); r = QVBoxLayout(right); r.setContentsMargins(0, 0, 0, 0); r.setSpacing(10)
        self.text_rd = ResultCard('Reading', font(UI_FONT, 11.5), 'Roman letters and Devanagari appear here.', 'Copy the reading',
                                  subtitle='script conversion · Roman and Devanagari')
        self.text_en = ResultCard('English', font(UI_FONT, 12.5), 'The English translation appears here.', 'Copy English translation')
        self.text_mr = ResultCard('मराठी · Marathi', font(MARATHI_FONT, 12.5), 'मराठी भाषांतर येथे दिसेल.', 'Copy Marathi translation')
        self.text_info = QLabel(''); self.text_info.setObjectName('hint'); self.text_info.setWordWrap(True); self.text_info.hide()
        self.text_info.setTextInteractionFlags(Qt.TextSelectableByMouse); self.text_info.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        self.text_info.setAccessibleName('Notes on the translation')
        r.addWidget(results_column([self.text_rd, self.text_en, self.text_mr, self.text_info]), 1)
        self.text_left, self.text_right = left, right
        lay.addWidget(self._split(left, right), 1)
        return w

    def _typing_badge(self, latin):
        if not self.phonetic.isChecked():
            self.typing_state.hide(); return
        self.typing_state.setText(f'Latin keys → Brahmi · typing: {latin}' if latin else 'Latin keys → Brahmi'); self.typing_state.show()

    def _image_tab(self):
        w = QWidget(); lay = QVBoxLayout(w); lay.setContentsMargins(0, 12, 0, 0)
        left = QWidget(); l = QVBoxLayout(left); l.setContentsMargins(0, 0, 0, 0); l.setSpacing(8)
        head = QHBoxLayout(); head.setSpacing(8); lab = QLabel('Inscription photo'); lab.setObjectName('sectionTitle'); head.addWidget(lab); head.addStretch(1)
        choose = QPushButton('Choose photo…'); choose.setToolTip('Choose a JPG or PNG photo (Ctrl+O)'); choose.clicked.connect(self._choose_photo); head.addWidget(choose)
        l.addLayout(head)
        self.drop = DropArea(); self.drop.fileDropped.connect(self._set_photo)
        self.drop.installEventFilter(self)
        l.addWidget(self.drop, 1)
        self.photo_name = QLabel('No photo selected.'); self.photo_name.setObjectName('hint'); self.photo_name.setWordWrap(True)
        l.addWidget(self.photo_name)
        row = QHBoxLayout(); self.img_go = QPushButton('Translate'); self.img_go.setObjectName('primary'); self.img_go.setEnabled(False)
        self.img_go.setToolTip('Translate (Ctrl+Enter)'); self.img_go.clicked.connect(self._translate_image)
        self.img_prog = QProgressBar(); self.img_prog.setRange(0, 0); self.img_prog.setTextVisible(False); self.img_prog.hide()
        self.img_go.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        row.addWidget(self.img_go); row.addWidget(self.img_prog, 1); row.addStretch(0); l.addLayout(row)

        right = QWidget(); r = QVBoxLayout(right); r.setContentsMargins(0, 0, 0, 0); r.setSpacing(10)
        self.img_note = QLabel(''); self.img_note.setObjectName('note'); self.img_note.setWordWrap(True); self.img_note.hide()
        self.img_rd = ResultCard('Reading', font(UI_FONT, 11.5), 'The letters read from the photo appear here, in Roman letters and Devanagari.',
                                 'Copy the reading', subtitle='script conversion · Roman and Devanagari')
        self.img_en = ResultCard('English', font(UI_FONT, 12), 'The English translation appears here.', 'Copy English translation')
        self.img_mr = ResultCard('मराठी · Marathi', font(MARATHI_FONT, 12.5), 'मराठी भाषांतर येथे दिसेल.', 'Copy Marathi translation')
        self.img_reading = QLabel(''); self.img_reading.setObjectName('hint'); self.img_reading.setWordWrap(True); self.img_reading.hide()
        self.img_reading.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.LinksAccessibleByMouse)
        self.img_reading.setOpenExternalLinks(False); self.img_reading.linkActivated.connect(self._open_link)
        self.img_reading.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        r.addWidget(results_column([self.img_note, self.img_rd, self.img_en, self.img_mr, self.img_reading]), 1)
        self.img_left, self.img_right = left, right
        lay.addWidget(self._split(left, right), 1)
        return w

    def eventFilter(self, obj, ev):
        if obj is self.drop and ev.type() == ev.Type.KeyPress and ev.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self._choose_photo(); return True
        return super().eventFilter(obj, ev)

    # ---------- input changes invalidate results
    def _text_changed(self):
        if self.text_en.text() or self.text_rd.text() or self.text_rd.property('state') in ('error', 'info') \
                or self.text_en.property('state') in ('error', 'info') or self.text_info.text():
            self.text_rd.set_empty(); self.text_en.set_empty(); self.text_mr.set_empty(); self.text_info.setText(''); self.text_info.hide()
        self.last_result.pop('text', None)                # the result no longer describes the box (Diagnostics agrees)
        self._cancel_mode('text')

    def _choose_photo(self):
        self.tabs.setCurrentIndex(1)
        f, _ = QFileDialog.getOpenFileName(self, 'Choose an inscription photo', str(paths.ROOT / 'data' / 'photos'),
                                           'Images (*.jpg *.jpeg *.png)')
        if f:
            self._set_photo(f)

    def _set_photo(self, f):
        self._cancel_mode('image')                       # a run for the previous photo must not show its result
        self.last_result.pop('image', None)               # Diagnostics must not show the previous photo's result either
        self.image_path = f
        self._clear_image_results()
        ok = self.drop.show_image(f)
        self.photo_name.setText(Path(f).name if ok else f'{Path(f).name} — preview not available')
        self.img_go.setEnabled(True)
        if not ok:
            self.img_rd.set_error('This file could not be opened as an image. Choose a JPG, JPEG or PNG photo.')
            self.img_go.setEnabled(False)
        self.status.setText('Photo selected. Press Translate.' if ok else 'The selected file is not a readable image.')

    def _clear_image_results(self):
        self.img_rd.set_empty(); self.img_en.set_empty(); self.img_mr.set_empty(); self.img_note.hide(); self.img_reading.setText(''); self.img_reading.hide()

    def _cancel_mode(self, mode):
        for rid, a in self.active.items():
            if a['mode'] == mode:
                a['cancel'] = True
        busy = any(not a['cancel'] for a in self.active.values() if a['mode'] == mode)
        if mode == 'text' and not busy:
            self.text_prog.hide(); self.text_go.setEnabled(True); self.text_go.setText('Translate')
        if mode == 'image' and not busy:
            self.img_prog.hide(); self.img_go.setText('Translate')

    # ---------- runs
    def _translate_current(self):
        (self._translate_text if self.tabs.currentIndex() == 0 else self._translate_image)()

    def _start(self, mode, input_key, fn):
        self.run_id += 1; rid = self.run_id
        self.active[rid] = dict(mode=mode, input_key=input_key, started=time.perf_counter(), cancel=False)
        self.runs_started[mode] += 1
        self.pool.start(Job(rid, fn, self.signals))
        return rid

    def _phonetic_toggled(self, on):
        if hasattr(self, 'text_in'):
            self.text_in.set_phonetic(on)
            self.text_in.setFocus()
        if hasattr(self, 'key_help'):
            self.key_help.setVisible(on)

    def _translate_text(self):
        if any(a['mode'] == 'text' and not a['cancel'] for a in self.active.values()):
            return                                           # repeated click while running: ignored
        self.text_in.commit()                                # a word still being typed is finished first
        txt = self.text_in.toPlainText()
        if not txt.strip():
            self.last_result.pop('text', None)
            self.text_rd.set_error('Type or paste Brahmi text first.'); self.text_in.setFocus(); return
        self.text_go.setEnabled(False); self.text_go.setText('Translating…'); self.text_prog.show()
        self.text_rd.set_loading('Reading…'); self.text_en.set_loading('Translating…'); self.text_mr.set_loading('…'); self.text_info.setText(''); self.text_info.hide()
        self.last_result.pop('text', None)               # last_result = the result of the current input only
        lang = self.language.currentData() or 'auto'
        self._start('text', txt, lambda progress: translate_text(txt, language=lang))

    def _translate_image(self):
        if not self.image_path:
            self.img_rd.set_error('Choose or drop a photo first.'); return
        if any(a['mode'] == 'image' and not a['cancel'] for a in self.active.values()):
            return                                           # repeated click while running: ignored
        path = self.image_path
        self.img_go.setEnabled(False); self.img_go.setText('Reading the inscription…'); self.img_prog.show()
        self._clear_image_results(); self.last_result.pop('image', None)
        self.img_rd.set_loading('Reading the inscription… this usually takes 10–30 seconds.')
        self.img_en.set_loading('…')
        self.img_mr.set_loading('…')
        rid_holder = {}
        lang = self.language.currentData() or 'auto'       # the source-language choice applies to photos as to text

        def work(progress):
            from .pipeline import translate_image
            from .page_ocr import OCRError
            ocr = get_ocr(progress)
            progress('Finding text lines and reading the letters…')
            save = new_run_dir('image')
            rid = rid_holder['rid']
            cancelled = lambda: self.active.get(rid, {}).get('cancel', True)  # noqa: E731
            page_err, res = None, None
            try:
                res = translate_image(path, ocr, log=progress, save_dir=save, cancelled=cancelled, language=lang)
            except OCRError as e:
                if str(e) == 'cancelled':
                    raise
                page_err = e
            # a one-word or name photo: the Word Lookup reader and list decide, with their own confidence rules
            word, wdiag = None, None
            try:
                from dhamma_lipi import app as lookup_app
                from dhamma_lipi.photo_route import word_result, eligible
                if eligible(res) and lang in ('auto', 'prakrit'):
                    progress('Checking the word list and the names list…')
                    word, wdiag = word_result(path, lookup_app.get_word_ocr(progress), lookup_app.get_vocab(), language=lang,
                                              page_res=res, cancelled=cancelled, lock=lookup_app.READ_LOCK)
            except OCRError as e:
                if str(e) == 'cancelled':
                    raise
                wdiag = dict(route='word_photo', used=False, why=f'word reader: {e}')
            if cancelled():
                raise OCRError('cancelled')
            if word is not None:
                base = res or {}
                word.update(mode='image', input_image=str(path), raw_iast=base.get('raw_iast'), raw_brahmi=base.get('raw_brahmi'),
                            ocr_lines=base.get('ocr_lines') or [], ocr_lines_brahmi=base.get('ocr_lines_brahmi') or [],
                            n_aksharas=base.get('n_aksharas', 0), n_uncertain=base.get('n_uncertain', 0), n_gaps=base.get('n_gaps', 0),
                            diagnostics=base.get('diagnostics') or {}, page_result=dict(kind=base.get('kind'), english=base.get('english'),
                                                                                     error=str(page_err) if page_err else None))
                res = word
            elif res is None:
                raise page_err
            res['word_route'] = wdiag
            res['diagnostics_dir'] = str(save)
            return res
        rid_holder['rid'] = self._start('image', path, work)

    # ---------- results (main thread)
    def _current(self, rid):
        a = self.active.get(rid)
        if a is None or a['cancel'] or rid != max(k for k, v in self.active.items() if v['mode'] == a['mode']):
            return None
        if a['mode'] == 'text' and a['input_key'] != self.text_in.toPlainText():
            return None
        if a['mode'] == 'image' and a['input_key'] != self.image_path:
            return None
        return a

    def _on_progress(self, rid, msg):
        a = self._current(rid)
        if a:
            self.status.setText(msg)
            if a['mode'] == 'image':
                self.img_rd.set_loading(msg)

    def _finish(self, rid):
        a = self.active.pop(rid, None)
        mode = a['mode'] if a else None
        if mode and not any(v['mode'] == mode and not v['cancel'] for v in self.active.values()):
            if mode == 'text':
                self.text_prog.hide(); self.text_go.setEnabled(True); self.text_go.setText('Translate')
            else:
                self.img_prog.hide(); self.img_go.setText('Translate'); self.img_go.setEnabled(bool(self.image_path))
        return a

    def _on_done(self, rid, res):
        a = self._current(rid)
        elapsed = time.perf_counter() - self.active[rid]['started'] if rid in self.active else 0
        self._finish(rid)
        if a is None:
            return                                          # stale: input changed or a newer run exists
        res['ui_seconds'] = round(elapsed, 2)
        self.last_result[a['mode']] = res
        if a['mode'] == 'text':
            try:                                    # record of exactly what was translated (for tests and support)
                (paths.user_dir() / 'last_text_input.json').write_text(json.dumps(dict(
                    text=res.get('input_text'), language=res.get('language'), english=res.get('english'), marathi=res.get('marathi'),
                    at=time.strftime('%Y-%m-%d %H:%M:%S')), ensure_ascii=False, indent=1), encoding='utf-8')
            except OSError:
                pass
            self._show(res, self.text_rd, self.text_en, self.text_mr, image=False)
            info = list(res.get('notes') or [])           # user-facing notes only; timing and scores are in Diagnostics
            self.text_info.setText('  '.join(info)); self.text_info.setVisible(bool(info))
            self.status.setText({'translation': 'Translated.', 'name': 'Read as a name (no sentence meaning).',
                                 'reading': 'Read (no known word, so no translation).'}.get(res.get('kind'), 'Done.'))
        else:
            link = QUrl.fromLocalFile(res['diagnostics_dir']).toString()
            reading = '<br>'.join(res.get('ocr_lines_brahmi') or [])
            self.img_reading.setText(
                f'<b>Brahmi as read</b> ({res["n_aksharas"]} signs, {res["n_uncertain"]} uncertain): '
                f'<span style="font-family:\'{BRAHMI_FONT}\'; font-size:13pt">{reading}</span><br>'
                f'<a href="{link}">diagnostics (boxes and scores)</a>'); self.img_reading.setVisible(getattr(self, 'show_raw_reading', True))
            if res.get('translation_error'):
                self.img_rd.set_text(self._reading_text(res)); self.img_en.set_info(res['translation_error']); self.img_mr.set_info('')
                self.status.setText('Text was found; see the reading.')
            else:
                self._show(res, self.img_rd, self.img_en, self.img_mr, image=True)
                notes = [n for n in (res.get('notes') or [])]
                if not getattr(self, 'show_raw_reading', True) and res.get('route') != 'word_photo':
                    # the unified shell keeps OCR detail (fragment lists, sign counts) in Diagnostics: one plain status line
                    unc = res.get('n_uncertain') or 0
                    if res.get('kind') == 'translation':
                        notes = ['Partial translation: only words read with confidence are translated; unread or uncertain parts '
                                 'are shown as …' + (f' ({unc} uncertain signs, marked ? in the reading).' if unc else '.')
                                 + ' Details: Diagnostics.']
                    elif res.get('kind') == 'reading':
                        notes = ['Reading only: no word was read with enough confidence to translate.'
                                 + (f' {unc} signs are uncertain (marked ?).' if unc else '') + ' Details: Diagnostics.']
                    elif res.get('kind') == 'name':
                        notes = [n for n in notes if n.startswith(('Recognised as a name', 'Name from'))][:1]
                if notes:
                    self.img_note.setText('  '.join(notes)); self.img_note.show()
                self.status.setText({'translation': 'Translated (unread or uncertain parts are marked).', 'name': 'Read as a name.',
                                     'word': 'Read as one word of the 3,000-word list.',
                                     'reading': 'Read (no word could be recognised reliably, so no translation).'}.get(res.get('kind'), 'Done.'))

    @staticmethod
    def _reading_text(res):
        rd = res.get('reading') or {}
        return f"{rd.get('roman') or res.get('raw_iast', '')}\n\n{rd.get('devanagari', '')}"

    def _show(self, res, rd_card, en_card, mr_card, image=False):
        rd_card.set_text(self._reading_text(res))
        kind = res.get('kind')
        if res.get('route') == 'word_photo':                 # a confident list word or listed name (Word Lookup reader)
            rd = res.get('reading') or {}
            rd_card.set_text(chr(10).join(rd.get(k, '') for k in ('brahmi', 'roman', 'devanagari')))
            en_card.set_text(res.get('english') or ''); mr_card.set_text(res.get('marathi') or '')
            return
        if kind == 'translation' and res.get('english'):
            en_card.set_text(res['english']); mr_card.set_text(res['marathi'] or '')
        elif kind == 'name' and res.get('english'):          # a name of the names list: its listed spellings
            en_card.set_text(res['english']); mr_card.set_text(res.get('marathi') or '')
        elif kind == 'name':
            en_card.set_info('A name has no sentence meaning to translate. '
                             + ' '.join(n for n in res.get('notes', []) if n.startswith('Recognised')))
            mr_card.set_info('हे नाव आहे; वरचे वाचन (देवनागरी लिपीत) पाहा.')
        elif image:
            en_card.set_info('No word could be read reliably enough to translate, so only the reading is given (above). '
                             'Signs marked ? are uncertain; a name or a weathered inscription often reads this way.')
            mr_card.set_info('भाषांतरासाठी पुरेसा खात्रीने वाचलेला शब्द नाही; वरचे वाचन (देवनागरी लिपीत) पाहा. ? = अनिश्चित अक्षर.')
        else:
            en_card.set_info('No known word was recognised, so there is no translation. Names, single letters and short '
                             'fragments are given as a reading only (above).')
            mr_card.set_info('ओळखीचा शब्द सापडला नाही; वरचे वाचन (देवनागरी लिपीत) पाहा.')

    def _on_failed(self, rid, kind, msg):
        a = self._current(rid)
        self._finish(rid)
        if a is None:
            return
        self.last_result[a['mode']] = dict(mode=a['mode'], error=msg, error_kind=kind,      # Diagnostics shows this failure
                                           **({'input_text': a['input_key']} if a['mode'] == 'text' else {'image_path': a['input_key']}))
        if a['mode'] == 'text':
            self.text_rd.set_error(msg); self.text_en.set_empty(); self.text_mr.set_empty()
            self.status.setText('No translation: see the message in the Reading card.')
        else:
            self.img_rd.set_error(msg); self.img_en.set_empty(); self.img_mr.set_empty()
            self.status.setText('No translation: ' + ('the image could not be read.' if kind == 'ocr' else 'see message.'))

    def _open_link(self, url):
        QDesktopServices.openUrl(QUrl(url))

    def _about(self):
        QMessageBox.about(self, f'About {APP_NAME}', (
            f'<b>{APP_NAME}</b> {__version__}<br><br>'
            'Reads Brahmi from typed text or from a photo and gives the reading in Roman letters and Devanagari '
            '(script conversion). Words recognised as Ashokan Prakrit are translated into English and Marathi with an '
            'offline, grammar-aware gloss engine; unknown words stay as read, unreadable parts are marked, never filled in. '
            'Character identities, glosses and Marathi are proposals pending expert review.<br><br>'
            f'Recognition engine: {__import__("brahmi_transcript.pipeline", fromlist=["x"]).default_engine()} '
            '(Phase 4 and Phase 3 engines are kept as comparison baselines: set BRAHMI_ENGINE=phase4 or phase3)<br>'
            f'Lexicon: brahmi_transcript/data/prakrit_stems.tsv (with citations)<br>Diagnostics: {paths.user_dir()}'))


def main(argv=None):
    if sys.platform == 'win32':
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('BrahmiTranscript.App.1')   # own taskbar icon
        except Exception:  # noqa: BLE001
            pass
    app = QApplication(argv or sys.argv)
    app.setApplicationName(APP_NAME); app.setWindowIcon(QIcon(str(paths.ASSETS / 'logo.ico')))
    app.setFont(font(UI_FONT, 10)); app.setStyleSheet(STYLE)
    w = MainWindow(); w.show()
    return app.exec()
