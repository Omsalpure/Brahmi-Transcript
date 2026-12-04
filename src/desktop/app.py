"""Brahmi Transcript — the unified Windows desktop app (PySide6): Translate + Word Lookup in one window.

Translate   = brahmi_transcript.app.MainWindow: typed text, pasted Unicode, Latin-key typing and photos -> reading (Roman
              and Devanagari), English and Marathi. Passages and inscriptions use the general translator, which never
              consults the 3,000-word list. A one-line word or name photo is also read by the Word Lookup reader
              (dhamma_lipi.photo_route), so Translate -> Image gives the same confident bilingual result as Word Lookup.
Word Lookup = dhamma_lipi.app.MainWindow: one word (typed, pasted or photographed) -> its entry in the 3,000-word list,
              or a listed name.

The shell follows the owner's design reference: a dark violet navigation rail (Translate, Word Lookup, Examples,
History, Favorites, Help & Guide, Settings), a lavender workspace with a header (status pill, Diagnostics, theme and
About buttons), two rounded panels (input on the left, Results on the right), tinted Reading / English / मराठी cards and a
Key Features strip. The two existing windows are kept alive (hidden) and their input, button and result widgets are
re-parented into the shell, so every behaviour (typing, paste, stale-result guard, progress, copy) stays the tested code.
"""
import os, sys, json
from pathlib import Path

from PySide6.QtCore import Qt, QSettings, QTimer, QSize
from PySide6.QtGui import (QIcon, QPixmap, QKeySequence, QShortcut, QPainter, QLinearGradient, QColor, QFont, QGuiApplication)
from PySide6.QtWidgets import (QApplication, QWidget, QMainWindow, QLabel, QPushButton, QVBoxLayout, QHBoxLayout, QGridLayout,
                               QScrollArea, QFrame, QStackedWidget, QToolButton, QMenu, QComboBox, QButtonGroup, QSizePolicy,
                               QDialog, QListWidget, QListWidgetItem, QDialogButtonBox, QCheckBox, QFormLayout, QBoxLayout)

from brahmi_transcript import paths, __version__ as TRANSLATE_VERSION
from brahmi_transcript.app import font, UI_FONT, MainWindow as TranslateWindow, examples as translate_examples
from dhamma_lipi import app as lookup_app
from dhamma_lipi.app import (MainWindow as LookupWindow, TextDialog, KEY_HELP_HTML, __version__ as LOOKUP_VERSION,
                             user_dir as lookup_user_dir, DROP_TEXT)
from . import ui_kit as K

APP_NAME = 'Brahmi Transcript'
__version__ = '8.2'
BUILD_FILES = ['src/BrahmiApp.pyw', 'src/desktop/app.py', 'src/desktop/ui_kit.py', 'src/brahmi_transcript/app.py', 'src/brahmi_transcript/pipeline.py',
               'src/brahmi_transcript/typing.py', 'src/brahmi_transcript/phonetic.py', 'src/brahmi_transcript/translate.py', 'src/brahmi_transcript/compose.py',
               'src/brahmi_transcript/learned_ocr5.py', 'src/brahmi_transcript/page_ocr.py', 'src/brahmi_transcript/prakrit.py',
               'src/brahmi_transcript/languages.py', 'src/dhamma_lipi/app.py', 'src/dhamma_lipi/respond.py', 'src/dhamma_lipi/vocab.py',
               'src/dhamma_lipi/word_ocr.py', 'src/dhamma_lipi/photo_route.py', 'data/dhamma_lipi_words.csv', 'data/dhamma_lipi_words_supplement.csv',
               'data/dhamma_lipi_names.csv', 'models/word_ocr/selected/selected.json', 'models/inscription_ocr/selected/selected.json']
ASSETS = Path(__file__).resolve().parent / 'assets'
SUBTITLE = 'Transcribe Brahmi text, get Devanagari transliteration and English/Marathi translation.'


def build_id():
    """Short identifier of the exact build: SHA-1 over the code, vocabulary and model-selection files (in this order)."""
    import hashlib
    h = hashlib.sha1()
    for rel in BUILD_FILES:
        p = paths.ROOT / rel
        h.update(rel.encode()); h.update(p.read_bytes() if p.exists() else b'-')
    return h.hexdigest()[:12]


HELP_HTML = """<h3>Brahmi Transcript — how to use it</h3>
<p><b>Translate</b> (Ctrl+T). <i>Text Input</i>: type or paste Brahmi, Devanagari or a Roman transliteration (IAST), from two
letters to a full passage, or switch on Latin-key typing (keyboard button) and type the sounds. <i>Image Input</i>: choose
or drop a photo. A photo of one word or a listed name is read with the Word Lookup reader and shows the word with its
English and Marathi meaning; any other photo (several lines, an inscription) is read and translated line by line, with
unreadable signs marked and never filled in. The reading card is a script conversion (Roman and Devanagari); words
recognised as Ashokan Prakrit are translated. <i>Source Language</i> applies to typed text and photos: automatic, or
choose Ashokan / Pali Prakrit, Later Prakrit, Old Tamil (reading and English only) or Sanskrit (reading only).
<i>Target Translation</i> highlights the English or the मराठी card; both cards are always shown.</p>
<p><b>Word Lookup</b> (Ctrl+L): one Dhamma Lipi word (or a few words), typed, pasted or photographed, looked up in the
3,000-word list with English and Marathi meanings. Historical Ashokan Prakrit entries are marked as attested; modern
Marathi words written in Brahmi are marked as modern renderings. Listed names are shown as names. A photo that is
unreadable, matches two words or matches no list word says so; uncertain matches are never shown as a result.</p>
<p><b>History</b> keeps your recent results (open one again, or add it to <b>Favorites</b>). <b>Examples</b> loads sample
passages, words, names and photos. <b>Settings</b>: theme, start page, Latin-key typing. The status pill shows when a
photo is being read. <b>Diagnostics</b> (window button at the top right) shows the raw reading, alternatives, scores
and timing of the last result on the open page.</p>
<p><b>Keys</b>: Ctrl+Enter = Translate / Look up / Read photo · Ctrl+O = choose a photo · Ctrl+1 / Ctrl+2 = Text / Image
input · Ctrl+T / Ctrl+L = Translate / Word Lookup · Ctrl+H = History · F1 = this help.</p>
""" + KEY_HELP_HTML.replace('<h3>Typing Dhamma Lipi with Latin keys</h3>', '<h3>Typing Brahmi with Latin keys (both workflows)</h3>') + """
<p>Translate also accepts the Tamil-Brahmi keys zh (ḻ), R (ṟ), n2 (ṉ) and | (danda).</p>"""


def _embed(win):
    """Keep a standalone window alive as a hidden logic holder: no shortcuts of its own (they would collide)."""
    win.setWindowFlags(Qt.Widget)
    for s in win.findChildren(QShortcut):
        s.setEnabled(False)
    win.setMinimumSize(0, 0)
    return win


def _detach(w):
    """Take a widget out of whatever layout holds it (it is re-parented into the shell by the caller)."""
    p = w.parentWidget()
    if p is not None and p.layout() is not None:
        p.layout().removeWidget(w)
    return w


# ------------------------------------------------------------------ painted backgrounds
class Rail(QFrame):
    def __init__(self, shell):
        super().__init__(); self.shell = shell; self.setObjectName('navRail')
        self.stone = QPixmap(str(ASSETS / 'stone_rail.png'))

    def paintEvent(self, e):
        P = self.shell.P; p = QPainter(self); p.setRenderHint(QPainter.SmoothPixmapTransform)
        g = QLinearGradient(0, 0, 0, self.height()); g.setColorAt(0, QColor(P['rail_top'])); g.setColorAt(1, QColor(P['rail_bottom']))
        p.fillRect(self.rect(), g)
        if not self.stone.isNull() and self.height() > 640:
            w = self.width(); h = int(self.stone.height() * w / self.stone.width())
            p.drawPixmap(0, self.height() - h, w, h, self.stone)
        p.end()


class Workspace(QWidget):
    def __init__(self, shell):
        super().__init__(); self.shell = shell; self.setObjectName('workspace')
        self.stone = QPixmap(str(ASSETS / 'stone_corner.png'))

    def paintEvent(self, e):
        P = self.shell.P; p = QPainter(self); p.setRenderHint(QPainter.SmoothPixmapTransform)
        g = QLinearGradient(0, 0, self.width(), self.height()); g.setColorAt(0, QColor(P['bg_a'])); g.setColorAt(1, QColor(P['bg_b']))
        p.fillRect(self.rect(), g)
        strip = getattr(self.shell, 'strip', None)
        if not self.stone.isNull() and strip is not None and strip.isVisible():
            h = min(300, int(self.height() * 0.34)); w = int(self.stone.width() * h / self.stone.height())
            if P['name'] == 'dark':
                p.setOpacity(0.55)
            p.drawPixmap(self.width() - w, self.height() - h, w, h, self.stone)
        p.end()


def _panel():
    f = QFrame(); f.setObjectName('panel'); f.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
    return f


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_NAME); self.setWindowIcon(QIcon(str(paths.ASSETS / 'logo.ico')))
        self.settings = QSettings('BrahmiTranscript', 'Unified')
        self.P = K.DARK if self.settings.value('theme', 'light') == 'dark' else K.LIGHT
        self.history, self.favorites = K.Store('history_unified.json'), K.Store('favorites_unified.json', limit=500)
        self._recorded = {}
        self._icon_labels, self._icon_buttons, self._targets, self._primaries, self._badges = [], [], [], [], []
        self.translate = _embed(TranslateWindow())
        self.lookup = _embed(LookupWindow())
        self.translate.show_raw_reading = False               # the raw OCR letters are in Diagnostics, not on the main screen
        for w in (self.translate, self.lookup):
            w.setParent(self); w.hide()

        root = QWidget(); root.setObjectName('root'); self.setCentralWidget(root)
        h = QHBoxLayout(root); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(0)
        self.rail = self._rail(); h.addWidget(self.rail)
        self.work = Workspace(self); h.addWidget(self.work, 1)
        wv = QVBoxLayout(self.work); wv.setContentsMargins(26, 18, 22, 18); wv.setSpacing(16)
        wv.addLayout(self._header())
        self.modes = QStackedWidget()                         # 0 = Translate, 1 = Word Lookup (the tests drive this)
        self.modes.addWidget(self._translate_page()); self.modes.addWidget(self._lookup_page())
        self.content = QScrollArea(); self.content.setWidgetResizable(True); self.content.setFrameShape(QFrame.NoFrame)
        self.content.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.content.setStyleSheet('QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; }')
        self.content.setWidget(self.modes)
        wv.addWidget(self.content, 1)
        self.strip = self._features(); srow = QHBoxLayout(); srow.setContentsMargins(0, 0, 0, 0)
        srow.addWidget(self.strip, 82); srow.addStretch(18); wv.addLayout(srow)
        self._restyle_cards()
        self._wire()
        self._shortcuts()
        start = os.environ.get('BRAHMI_APP_START')         # 'translate' | 'lookup': one-off override (tests); never saved
        self._save_workflow = start not in ('translate', 'lookup')
        pref = self.settings.value('start_page', 'last')
        idx = {'translate': 0, 'lookup': 1}.get(start, {'translate': 0, 'lookup': 1}.get(pref, self.settings.value('workflow', 0, int)))
        self.modes.setCurrentIndex(idx if idx in (0, 1) else 0)
        self._sync_nav(); self._focus_active()
        self.modes.currentChanged.connect(self._mode_changed)
        self.resize(1600, 900); self.setMinimumSize(760, 600)
        self.apply_theme(self.P)
        self._status_timer = QTimer(self); self._status_timer.timeout.connect(self._update_status); self._status_timer.start(250)

    # ================================================================== layout
    def _rail(self):
        rail = Rail(self); rail.setFixedWidth(250)
        v = QVBoxLayout(rail); v.setContentsMargins(14, 24, 14, 20); v.setSpacing(6)
        top = QHBoxLayout(); top.setSpacing(12)
        self.rail_logo = QLabel(); self.rail_logo.setFixedSize(58, 58); self.rail_logo.setAccessibleName('Brahmi Transcript logo')
        self.rail_logo.setScaledContents(True)
        pm = QPixmap(str(paths.ASSETS / 'logo_256.png')).scaled(116, 116, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.rail_logo.setPixmap(pm)
        self.rail_title = QLabel('Brahmi\nTranscript'); self.rail_title.setObjectName('railTitle')
        top.addWidget(self.rail_logo); top.addWidget(self.rail_title, 1); v.addLayout(top); v.addSpacing(26)
        self.nav = {}
        group = QButtonGroup(self); group.setExclusive(True)
        for key, label, ic, tip in (('translate', 'Translate', 'home', 'Translate text and photos (Ctrl+T)'),
                                    ('lookup', 'Word Lookup', 'search', 'Look up words in the 3,000-word list (Ctrl+L)'),
                                    ('examples', 'Examples', 'examples', 'Sample passages, words, names and photos'),
                                    ('history', 'History', 'history', 'Recent results (Ctrl+H)'),
                                    ('favorites', 'Favorites', 'star', 'Saved results'),
                                    (None, None, None, None),
                                    ('help', 'Help && Guide', 'help', 'How to use the app (F1)'),
                                    ('settings', 'Settings', 'settings', 'Theme, start page, typing')):
            if key is None:
                line = QFrame(); line.setObjectName('railLine'); v.addSpacing(10); v.addWidget(line); v.addSpacing(10); continue
            b = QPushButton(label); b.setObjectName('navBtn'); b.setToolTip(tip); b.setAccessibleName(label.replace('&&', '&'))
            b.setIconSize(QSize(22, 22)); b.setCursor(Qt.PointingHandCursor); b.setMinimumHeight(48)
            b._icon_name = ic; b._label = label
            if key in ('translate', 'lookup'):
                b.setCheckable(True); group.addButton(b)
            self.nav[key] = b; v.addWidget(b)
        v.addStretch(1)
        self.nav['translate'].clicked.connect(lambda: self.modes.setCurrentIndex(0))
        self.nav['lookup'].clicked.connect(lambda: self.modes.setCurrentIndex(1))
        self.nav['examples'].clicked.connect(self._examples)
        self.nav['history'].clicked.connect(self._history)
        self.nav['favorites'].clicked.connect(self._favorites)
        self.nav['help'].clicked.connect(self._help)
        self.nav['settings'].clicked.connect(self._settings)
        return rail

    def _header(self):
        h = QHBoxLayout(); h.setSpacing(16)
        self.head_icon = QLabel(); self.head_icon.setObjectName('headerIcon'); self.head_icon.setFixedSize(70, 70)
        self.head_icon.setAlignment(Qt.AlignCenter)
        t = QVBoxLayout(); t.setSpacing(2)
        a = QLabel(APP_NAME); a.setObjectName('appTitle')
        b = QLabel(SUBTITLE); b.setObjectName('appSubtitle'); b.setWordWrap(True)
        t.addStretch(1); t.addWidget(a); t.addWidget(b); t.addStretch(1)
        self.pill = QLabel('●  Ready'); self.pill.setObjectName('statusPill'); self.pill.setAccessibleName('Status')
        self.diag_btn = QPushButton(); self.diag_btn.setObjectName('utilBtn')
        self.diag_btn.setToolTip('Diagnostics: raw reading, alternatives, scores and timing of the last result'); self.diag_btn.setAccessibleName('Diagnostics')
        self.theme_btn = QPushButton(); self.theme_btn.setObjectName('utilBtn'); self.theme_btn.setAccessibleName('Switch light or dark theme')
        self.info_btn = QPushButton(); self.info_btn.setObjectName('utilBtn'); self.info_btn.setToolTip('About'); self.info_btn.setAccessibleName('About')
        for bt in (self.diag_btn, self.theme_btn, self.info_btn):
            bt.setIconSize(QSize(22, 22)); bt.setCursor(Qt.PointingHandCursor)
        self.diag_btn.clicked.connect(self._diagnostics); self.theme_btn.clicked.connect(self._toggle_theme); self.info_btn.clicked.connect(self._about)
        h.addWidget(self.head_icon); h.addLayout(t, 1); h.addWidget(self.pill, 0, Qt.AlignVCenter)
        h.addSpacing(8); h.addWidget(self.diag_btn); h.addWidget(self.theme_btn); h.addWidget(self.info_btn)
        return h

    def _segment(self, labels, icons, on_select):
        f = QFrame(); f.setObjectName('segment'); hl = QHBoxLayout(f); hl.setContentsMargins(4, 4, 4, 4); hl.setSpacing(4)
        grp = QButtonGroup(f); grp.setExclusive(True); btns = []
        for i, (lab, ic) in enumerate(zip(labels, icons)):
            b = QPushButton(lab); b.setObjectName('segBtn'); b.setCheckable(True); b.setIconSize(QSize(22, 22)); b._icon_name = ic
            b.setCursor(Qt.PointingHandCursor); b.setMinimumHeight(42)
            b.clicked.connect(lambda _=False, i=i: on_select(i)); grp.addButton(b); hl.addWidget(b); btns.append(b)
        return f, btns

    def _results_panel(self, stack, clear_fn):
        panel = _panel(); v = QVBoxLayout(panel); v.setContentsMargins(22, 20, 22, 18); v.setSpacing(14)
        hd = QHBoxLayout(); ic = QLabel(); ic._icon_name = 'results'; ic.setFixedSize(30, 30); ic.setScaledContents(True)
        self._icon_labels.append(ic)
        t = QLabel('Results'); t.setObjectName('panelTitle')
        clr = QPushButton('Clear All'); clr.setToolTip('Empty the input and the results of the open tab'); clr._icon_name = 'pencil'
        clr.setIconSize(QSize(18, 18)); clr.clicked.connect(clear_fn); self._icon_buttons.append(clr)
        hd.addWidget(ic); hd.addWidget(t); hd.addStretch(1); hd.addWidget(clr)
        v.addLayout(hd); v.addWidget(stack, 1)
        return panel, clr

    def _language_block(self, page_key):
        """Source Language | typing toggle | Target Translation, aligned as in the design reference."""
        g = QGridLayout(); g.setHorizontalSpacing(14); g.setVerticalSpacing(6)
        tr, lk = self.translate, self.lookup
        if page_key == 'translate':
            src_lab = QLabel('Source Language'); src = _detach(tr.language); src.setMinimumWidth(150)
            src.setItemText(0, 'Auto Detect')
            src.setToolTip('The script is Brahmi; this chooses how the language written in it is read. Auto Detect finds '
                           'Ashokan / Pali Prakrit, Old Tamil or Sanskrit; choose one when the detection is unsure. '
                           'Old Tamil gives a reading and English only; Sanskrit a reading only.')
            phon = tr.phonetic
        else:
            src_lab = QLabel('Look up in'); src = QLabel('3,000-word list and names'); src.setObjectName('hint'); src.setMinimumWidth(150)
            phon = lk.phonetic
        src_lab.setObjectName('fieldLabel')
        kb = QPushButton(); kb.setObjectName('iconBtn'); kb.setCheckable(True); kb._icon_name = 'keyboard'; kb.setIconSize(QSize(22, 22))
        kb.setToolTip('Type Brahmi with Latin keys (the key list is in Help, F1)'); kb.setAccessibleName('Type Brahmi with Latin keys')
        kb.setChecked(phon.isChecked()); kb.clicked.connect(lambda on, phon=phon: phon.click() if phon.isChecked() != on else None)
        phon.toggled.connect(lambda on, kb=kb: kb.setChecked(on))
        self._icon_buttons.append(kb)
        tgt_lab = QLabel('Target Translation'); tgt_lab.setObjectName('fieldLabel')
        tgt = QComboBox(); tgt.addItem('English', 'english'); tgt.addItem('मराठी (Marathi)', 'marathi'); tgt.addItem('Both', 'both')
        tgt.setToolTip('Highlights the chosen result card. Both the English and the मराठी card are always shown.')
        tgt.setAccessibleName('Target translation to highlight'); tgt.setMinimumWidth(150)
        self._targets.append(tgt); tgt.currentIndexChanged.connect(lambda _=0, tgt=tgt: self._set_target(tgt.currentData()))
        g.addWidget(src_lab, 0, 0); g.addWidget(tgt_lab, 0, 2)
        g.addWidget(src, 1, 0); g.addWidget(kb, 1, 1); g.addWidget(tgt, 1, 2)
        g.setColumnStretch(0, 1); g.setColumnStretch(2, 1)
        return g, kb

    def _translate_page(self):
        tr = self.translate
        page = QWidget(); row = QBoxLayout(QBoxLayout.LeftToRight, page); row.setContentsMargins(0, 0, 0, 0); row.setSpacing(18)
        self.tr_row = row
        left = _panel(); lv = QVBoxLayout(left); lv.setContentsMargins(22, 20, 22, 20); lv.setSpacing(14)
        seg, self.tr_seg = self._segment(['Text Input', 'Image Input'], ['text', 'image'], lambda i: tr.tabs.setCurrentIndex(i))
        sr = QHBoxLayout(); sr.addWidget(seg); sr.addStretch(1); lv.addLayout(sr)
        # --- text input
        tpage = QWidget(); tv = QVBoxLayout(tpage); tv.setContentsMargins(0, 0, 0, 0); tv.setSpacing(10)
        hd = QHBoxLayout(); lab = QLabel('Input Text (Brahmi / Devanagari / Roman)'); lab.setObjectName('fieldLabel')
        self.examples_btn = QToolButton(); self.examples_btn.setText('Examples'); self.examples_btn.setPopupMode(QToolButton.InstantPopup)
        self.examples_btn.setAccessibleName('Insert an example passage'); self.examples_btn.setToolTip('Insert an example passage')
        m = QMenu(self.examples_btn)
        for title, txt in translate_examples():
            m.addAction(title, lambda t=txt: (tr.tabs.setCurrentIndex(0), tr.text_in.setPlainText(t)))
        self.examples_btn.setMenu(m)
        hd.addWidget(lab); hd.addStretch(1); hd.addWidget(self.examples_btn); tv.addLayout(hd)
        box = _detach(tr.text_in)
        box.setPlaceholderText('Enter Brahmi text, Devanagari text or Roman text…\n(e.g., 𑀥𑀁𑀫, धम्म, or dhamma)')
        box.setMinimumHeight(140); box.setFont(font('Segoe UI Historic', 15)); tv.addWidget(box, 1)
        foot = QHBoxLayout(); badge = _detach(tr.typing_state); self.tr_counter = QLabel('0 characters'); self.tr_counter.setObjectName('counter')
        foot.addWidget(badge); foot.addStretch(1); foot.addWidget(self.tr_counter); tv.addLayout(foot)
        tr.text_in.textChanged.connect(lambda: self.tr_counter.setText(f'{len(tr.text_in.toPlainText())} characters'))
        # --- image input
        ipage = QWidget(); iv = QVBoxLayout(ipage); iv.setContentsMargins(0, 0, 0, 0); iv.setSpacing(10)
        hd = QHBoxLayout(); lab = QLabel('Photo of a word, name or inscription'); lab.setObjectName('fieldLabel')
        ch = QPushButton('Choose photo…'); ch._icon_name = 'upload'; ch.setIconSize(QSize(18, 18)); ch.setToolTip('Choose a JPG or PNG photo (Ctrl+O)')
        ch.clicked.connect(tr._choose_photo); self._icon_buttons.append(ch)
        hd.addWidget(lab); hd.addStretch(1); hd.addWidget(ch); iv.addLayout(hd)
        drop = _detach(tr.drop); drop.setObjectName('dropArea'); drop.themed = True
        drop.empty_text = ('Drop a photo here or press “Choose photo…”\n\nOne word or name: its meaning · an inscription: '
                           'a line-by-line reading\n\nJPG, JPEG or PNG')
        drop.setStyleSheet(''); drop.show_empty(); drop.setMinimumSize(200, 140); iv.addWidget(drop, 1)
        iv.addWidget(_detach(tr.photo_name))
        self.tr_inputs = QStackedWidget(); self.tr_inputs.addWidget(tpage); self.tr_inputs.addWidget(ipage)
        lv.addWidget(self.tr_inputs, 1)
        lg, self.tr_kb = self._language_block('translate'); lv.addLayout(lg)
        # --- the two Translate buttons (text / photo), each with its progress bar
        self.tr_go = QStackedWidget()
        for btn, prog in ((tr.text_go, tr.text_prog), (tr.img_go, tr.img_prog)):
            w = QWidget(); wl = QVBoxLayout(w); wl.setContentsMargins(0, 0, 0, 0); wl.setSpacing(4)
            _detach(btn); _detach(prog); btn.setObjectName('primaryBig'); btn._icon_name = 'translate'; btn.setIconSize(QSize(24, 24))
            btn.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed); btn.setMinimumHeight(52); self._primaries.append(btn)
            wl.addWidget(btn); wl.addWidget(prog); self.tr_go.addWidget(w)
        self.tr_go.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        lv.addWidget(self.tr_go)
        lv.addWidget(_detach(tr.status))
        # --- results
        self.tr_results = QStackedWidget()
        self.tr_results.addWidget(_detach(tr.text_right)); self.tr_results.addWidget(_detach(tr.img_right))
        right, self.tr_clear = self._results_panel(self.tr_results, self._clear_translate)
        row.addWidget(left, 51); row.addWidget(right, 49)
        tr.tabs.currentChanged.connect(self._tr_tab_changed); self._tr_tab_changed(tr.tabs.currentIndex())
        kh = getattr(tr, 'key_help', None)                    # the key map lives in Help (F1), not inline
        if kh is not None:
            kh.hide(); del tr.key_help
        return page

    def _lookup_page(self):
        lk = self.lookup
        page = QWidget(); row = QBoxLayout(QBoxLayout.LeftToRight, page); row.setContentsMargins(0, 0, 0, 0); row.setSpacing(18)
        self.lk_row = row
        left = _panel(); lv = QVBoxLayout(left); lv.setContentsMargins(22, 20, 22, 20); lv.setSpacing(14)
        seg, self.lk_seg = self._segment(['Text Input', 'Image Input'], ['text', 'image'], lambda i: lk.tabs.setCurrentIndex(i))
        sr = QHBoxLayout(); sr.addWidget(seg); sr.addStretch(1); lv.addLayout(sr)
        tpage = QWidget(); tv = QVBoxLayout(tpage); tv.setContentsMargins(0, 0, 0, 0); tv.setSpacing(10)
        hd = QHBoxLayout(); lab = QLabel('Dhamma Lipi word or words'); lab.setObjectName('fieldLabel')
        keys = _detach(lk.key_help_btn); keys.setObjectName(''); keys.setText('Keys')
        hd.addWidget(lab); hd.addStretch(1); hd.addWidget(keys); tv.addLayout(hd)
        box = _detach(lk.text_in); box.setMaximumHeight(16777215); box.setMinimumHeight(140); box.setFont(font('Segoe UI Historic', 18))
        box.setPlaceholderText('Paste a Dhamma Lipi word (e.g. 𑀛𑀸𑀟), or switch on Latin-key typing and type jhAD')
        tv.addWidget(box, 1)
        foot = QHBoxLayout(); foot.addWidget(_detach(lk.typing_state)); foot.addWidget(_detach(lk.caps)); foot.addStretch(1)
        self.lk_counter = QLabel('0 characters'); self.lk_counter.setObjectName('counter'); foot.addWidget(self.lk_counter); tv.addLayout(foot)
        lk.text_in.textChanged.connect(lambda: self.lk_counter.setText(f'{len(lk.text_in.toPlainText())} characters'))
        ipage = QWidget(); iv = QVBoxLayout(ipage); iv.setContentsMargins(0, 0, 0, 0); iv.setSpacing(10)
        hd = QHBoxLayout(); lab = QLabel('Photo of a word or name'); lab.setObjectName('fieldLabel')
        ch = QPushButton('Choose photo…'); ch._icon_name = 'upload'; ch.setIconSize(QSize(18, 18)); ch.setToolTip('Choose a JPG or PNG photo (Ctrl+O)')
        ch.clicked.connect(lk._choose_photo); self._icon_buttons.append(ch)
        hd.addWidget(lab); hd.addStretch(1); hd.addWidget(ch); iv.addLayout(hd)
        drop = _detach(lk.drop); drop.setObjectName('dropArea'); drop.themed = True; drop.empty_text = DROP_TEXT
        drop.setStyleSheet(''); drop.setMinimumSize(200, 140); drop.setProperty('hasImage', False); iv.addWidget(drop, 1)
        iv.addWidget(_detach(lk.photo_name))
        self.lk_inputs = QStackedWidget(); self.lk_inputs.addWidget(tpage); self.lk_inputs.addWidget(ipage)
        lv.addWidget(self.lk_inputs, 1)
        lg, self.lk_kb = self._language_block('lookup'); lv.addLayout(lg)
        self.lk_go = QStackedWidget()
        for btn, prog in ((lk.text_go, None), (lk.photo_go, lk.bar)):
            w = QWidget(); wl = QVBoxLayout(w); wl.setContentsMargins(0, 0, 0, 0); wl.setSpacing(4)
            _detach(btn); btn.setObjectName('primaryBig'); btn._icon_name = 'search'; btn.setIconSize(QSize(22, 22))
            btn.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed); btn.setMinimumHeight(52); btn.setMinimumWidth(0)
            self._primaries.append(btn); wl.addWidget(btn)
            if prog is not None:
                wl.addWidget(_detach(prog))
            self.lk_go.addWidget(w)
        self.lk_go.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        lv.addWidget(self.lk_go)
        lv.addWidget(_detach(lk.status))
        self.lk_results = QStackedWidget()
        self.lk_results.addWidget(_detach(lk.t_col)); self.lk_results.addWidget(_detach(lk.p_col))
        right, self.lk_clear = self._results_panel(self.lk_results, self._clear_lookup)
        row.addWidget(left, 51); row.addWidget(right, 49)
        lk.tabs.currentChanged.connect(self._lk_tab_changed); self._lk_tab_changed(lk.tabs.currentIndex())
        return page

    def _features(self):
        f = QFrame(); f.setObjectName('featureStrip'); h = QHBoxLayout(f); h.setContentsMargins(22, 14, 14, 14); h.setSpacing(18)
        t = QHBoxLayout(); t.setSpacing(8); ic = QLabel(); ic._icon_name = 'features'; ic.setFixedSize(26, 26); ic.setScaledContents(True)
        self._icon_labels.append(ic)
        lab = QLabel('Key Features'); lab.setObjectName('featureTitle'); t.addWidget(ic); t.addWidget(lab)
        h.addLayout(t); h.addSpacing(10)
        tiles = QFrame(); tiles.setObjectName('featureTiles'); tl = QHBoxLayout(tiles); tl.setContentsMargins(8, 6, 8, 6); tl.setSpacing(4)
        self._tiles = []
        for ic_name, text, act, tip in (('bolt', 'Brahmi\nTranscription', lambda: self._go_translate(0), 'Translate typed Brahmi text'),
                                        ('devanagari', 'Devanagari\nTransliteration', lambda: self._go_translate(0), 'The Reading card gives Roman and Devanagari'),
                                        ('translate', 'Multilingual Translation\n(English / Marathi)', lambda: self._go_translate(0), 'English and मराठी cards'),
                                        ('image', 'Image to Text\n(OCR)', lambda: self._go_translate(1), 'Translate → Image Input'),
                                        ('book', 'Examples &&\nWord Lookup', lambda: self.modes.setCurrentIndex(1), 'Open Word Lookup')):
            b = QToolButton(); b.setObjectName('featureTile'); b.setText(text); b.setToolTip(tip); b._icon_name = ic_name
            b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon); b.setIconSize(QSize(30, 30)); b.setCursor(Qt.PointingHandCursor)
            b.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred); b.clicked.connect(act); tl.addWidget(b); self._tiles.append(b)
        h.addWidget(tiles, 1)
        return f

    # ================================================================== result cards
    def _badge(self, tone):
        b = QLabel(); b.setObjectName('cardBadge'); b.setProperty('tone', tone); b.setAlignment(Qt.AlignCenter); b._tone = tone
        if tone == 'marathi':
            b.setText('म')
        else:
            b._icon_name = 'reading' if tone == 'reading' else 'translate'
        self._badges.append(b)
        return b

    def _restyle_cards(self):
        tr, lk = self.translate, self.lookup
        for rd, en, mr in ((tr.text_rd, tr.text_en, tr.text_mr), (tr.img_rd, tr.img_en, tr.img_mr)):
            rd.restyle('Reading (Transliteration)', 'reading', self._badge('reading'))
            en.restyle('English Translation', 'english', self._badge('english'))
            mr.restyle('मराठी Translation', 'marathi', self._badge('marathi'))
        for p in ('t', 'p'):
            getattr(lk, p + '_en').restyle('English Meaning', 'english', self._badge('english'))
            getattr(lk, p + '_mr').restyle('मराठी Meaning', 'marathi', self._badge('marathi'))
            wc = getattr(lk, p + '_words'); wc.setProperty('tone', 'word')
            head = wc.layout().itemAt(0).layout()
            for i in range(head.count()):
                x = head.itemAt(i).widget()
                if x is None:
                    continue
                if x.objectName() == 'cardTitle':
                    x.setText('Word (Reading)'); x.setObjectName('resultTitle')
                elif x.objectName() == 'hint':
                    x.hide()
            head.insertWidget(0, self._badge('reading'))
        self._cards_en = [tr.text_en, tr.img_en, lk.t_en, lk.p_en]
        self._cards_mr = [tr.text_mr, tr.img_mr, lk.t_mr, lk.p_mr]

    def _set_target(self, which):
        for tg in self._targets:
            if tg.currentData() != which:
                tg.blockSignals(True); tg.setCurrentIndex(max(0, tg.findData(which))); tg.blockSignals(False)
        for c in self._cards_en + self._cards_mr:
            on = (which == 'english' and c in self._cards_en) or (which == 'marathi' and c in self._cards_mr)
            c.setProperty('emph', bool(on)); c.style().unpolish(c); c.style().polish(c)
        self.settings.setValue('target', which)

    # ================================================================== theme and icons
    def apply_theme(self, P):
        self.P = P
        QApplication.instance().setStyleSheet(K.stylesheet(P))
        lookup_app.TAG.update(soft=P['ink_soft'], warn=P['tag_warn'], err=P['tag_err'])
        for p in ('t', 'p'):
            getattr(self.lookup, p + '_words').rerender()
        dpr = 2.0
        for b in self.nav.values():
            b.setIcon(K.icon(b._icon_name, P['rail_text'], 22, dpr))
        for b in self._icon_buttons:
            b.setIcon(K.icon(b._icon_name, P['accent_b'] if P['name'] == 'light' else P['ink'], 22, dpr, active_color=P['accent']))
        for b in self._primaries:
            b.setIcon(K.icon(b._icon_name, '#FFFFFF', 22, dpr))
        for b in self.tr_seg + self.lk_seg:
            b.setIcon(K.icon(b._icon_name, P['ink'], 22, dpr, active_color=P['accent_b']))
        for lab in self._icon_labels:
            lab.setPixmap(K.icon_pixmap(lab._icon_name, P['accent'], 24, dpr))
        for b in self._badges:
            if getattr(b, '_icon_name', None):
                col = P['accent_b'] if b._tone == 'reading' else ('#2F5BBF' if P['name'] == 'light' else '#9DB8F5')
                b.setPixmap(K.icon_pixmap(b._icon_name, col, 20, dpr))
        for t in self._tiles:
            t.setIcon(QIcon(self._glyph_pixmap('अ', P['accent'], 30, dpr)) if t._icon_name == 'devanagari'
                      else K.icon(t._icon_name, P['accent'], 30, dpr))
        tr, lk = self.translate, self.lookup
        for card in (tr.text_rd, tr.text_en, tr.text_mr, tr.img_rd, tr.img_en, tr.img_mr, lk.t_en, lk.t_mr, lk.p_en, lk.p_mr):
            card.copy.setIcon(K.icon('copy', P['ink'], 16, dpr)); card.copy.setIconSize(QSize(16, 16))
        lang_ic = K.icon('translate', P['accent_b'] if P['name'] == 'light' else P['ink'], 18, dpr)
        for i in range(tr.language.count()):
            tr.language.setItemIcon(i, lang_ic)
        for tg in self._targets:
            for i in range(tg.count()):
                tg.setItemIcon(i, lang_ic)
        self.diag_btn.setIcon(K.icon('diagnostics', P['ink'], 22, dpr))
        self.theme_btn.setIcon(K.icon('sun' if P['name'] == 'dark' else 'moon', P['ink'], 22, dpr))
        self.theme_btn.setToolTip('Switch to the light theme' if P['name'] == 'dark' else 'Switch to the dark theme')
        self.info_btn.setIcon(K.icon('info', P['ink'], 22, dpr))
        pm = QPixmap(str(paths.ASSETS / 'logo_256.png')).scaled(88, 88, Qt.KeepAspectRatio, Qt.SmoothTransformation); pm.setDevicePixelRatio(2.0)
        self.head_icon.setPixmap(pm)
        self._set_target(self.settings.value('target', 'english'))
        K.set_title_bar(self, P)
        self.rail.update(); self.work.update()

    @staticmethod
    def _glyph_pixmap(ch, color, size, dpr):
        px = int(size * dpr); pm = QPixmap(px, px); pm.fill(Qt.transparent)
        p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing); f = QFont('Nirmala UI'); f.setPixelSize(int(px * 0.78)); f.setBold(True)
        p.setFont(f); p.setPen(QColor(color)); p.drawText(pm.rect(), Qt.AlignCenter, ch); p.end(); pm.setDevicePixelRatio(dpr)
        return pm

    def _toggle_theme(self):
        P = K.LIGHT if self.P['name'] == 'dark' else K.DARK
        self.settings.setValue('theme', P['name']); self.apply_theme(P)

    def showEvent(self, e):
        super().showEvent(e); K.set_title_bar(self, self.P)

    # ================================================================== responsive layout
    def resizeEvent(self, e):
        super().resizeEvent(e)
        W, H = self.width(), self.height()
        compact = W < 1180
        self.rail.setFixedWidth(78 if compact else 250)
        self.rail_title.setVisible(not compact); self.rail_logo.setFixedSize(46 if compact else 58, 46 if compact else 58)
        for b in self.nav.values():
            b.setText('' if compact else b._label)
        stacked = W < 960
        for row in (self.tr_row, self.lk_row):
            row.setDirection(QBoxLayout.TopToBottom if stacked else QBoxLayout.LeftToRight)
        self.modes.setMinimumHeight(1150 if stacked else 0)
        self.strip.setVisible(H >= 860 and W >= 1180)

    # ================================================================== wiring
    def _tr_tab_changed(self, i):
        self.tr_seg[i].setChecked(True); self.tr_inputs.setCurrentIndex(i); self.tr_go.setCurrentIndex(i); self.tr_results.setCurrentIndex(i)

    def _lk_tab_changed(self, i):
        self.lk_seg[i].setChecked(True); self.lk_inputs.setCurrentIndex(i); self.lk_go.setCurrentIndex(i); self.lk_results.setCurrentIndex(i)

    def _wire(self):
        self.translate.signals.done.connect(self._record_translate)
        self.lookup.signals.done.connect(self._record_lookup)
        for sig in (self.translate.signals.done, self.lookup.signals.done):
            sig.connect(lambda *a: setattr(self, '_err_flag', 0))
        self.translate.signals.failed.connect(lambda *a: self._flash_error())
        self.lookup.signals.failed.connect(lambda *a: self._flash_error())

    def _flash_error(self):
        self._err_flag = 12                                   # about 3 s of the error pill (12 timer ticks)

    def _update_status(self):
        busy = any(not a['cancel'] for a in self.translate.active.values()) or bool(self.lookup.active)
        err = getattr(self, '_err_flag', 0)
        if err:
            self._err_flag = err - 1
        state = 'busy' if busy else 'error' if err else ''
        text = '●  Working…' if busy else '●  See the message' if err else '●  Ready'
        if self.pill.text() != text:
            self.pill.setText(text); self.pill.setProperty('state', state); self.pill.style().unpolish(self.pill); self.pill.style().polish(self.pill)

    def _record_translate(self, rid, res):
        tr = self.translate
        for mode in ('text', 'image'):
            r = tr.last_result.get(mode)
            if r is res and r.get('kind'):
                rd = r.get('reading') or {}
                self.history.add(dict(workflow='translate', mode=mode, input=r.get('input_text') if mode == 'text' else r.get('input_image'),
                                      reading=(rd.get('brahmi') if r.get('route') == 'word_photo' else rd.get('roman')) or '',
                                      english=(r.get('english') or '')[:300], marathi=(r.get('marathi') or '')[:300]))

    def _record_lookup(self, rid, res):
        lk = self.lookup
        for mode in ('text', 'photo'):
            r = lk.last.get(mode)
            if r and id(r) != self._recorded.get(mode) and r.get('status') not in ('error',):
                self._recorded[mode] = id(r)
                if r.get('english'):
                    self.history.add(dict(workflow='lookup', mode=mode, input=r.get('input'), reading=' '.join(
                        i.get('dhamma_lipi', '') for i in r.get('items', []) if i.get('status') in ('found', 'name')),
                        english=r.get('english', '')[:300], marathi=r.get('marathi', '')[:300]))

    def _shortcuts(self):
        for seq, fn in (('Ctrl+Return', self._go), ('Ctrl+Enter', self._go), ('Ctrl+O', self._choose_photo),
                        ('Ctrl+1', lambda: self._inner_tab(0)), ('Ctrl+2', lambda: self._inner_tab(1)),
                        ('Ctrl+T', lambda: self.modes.setCurrentIndex(0)), ('Ctrl+L', lambda: self.modes.setCurrentIndex(1)),
                        ('Ctrl+H', self._history), ('F1', self._help)):
            QShortcut(QKeySequence(seq), self, activated=fn)

    def _sync_nav(self):
        self.nav['translate' if self.modes.currentIndex() == 0 else 'lookup'].setChecked(True)

    def _active(self):
        return self.translate if self.modes.currentIndex() == 0 else self.lookup

    def _focus_active(self):
        win = self._active()
        if win.tabs.currentIndex() == 0:
            win.text_in.setFocus()

    def _mode_changed(self, idx):
        if self._save_workflow:
            self.settings.setValue('workflow', int(idx))
        self._sync_nav(); self._focus_active()

    def _inner_tab(self, i):
        win = self._active(); win.tabs.setCurrentIndex(i)
        if i == 0:
            win.text_in.setFocus()

    def _go_translate(self, tab):
        self.modes.setCurrentIndex(0); self.translate.tabs.setCurrentIndex(tab)
        if tab == 0:
            self.translate.text_in.setFocus()

    def _go(self):
        (self.translate._translate_current if self._active() is self.translate else self.lookup._go)()

    def _choose_photo(self):
        self._active()._choose_photo()

    def _clear_translate(self):
        tr = self.translate
        if tr.tabs.currentIndex() == 0:
            tr.text_in.clear(); tr.text_in.setFocus(); return
        tr._cancel_mode('image'); tr.last_result.pop('image', None); tr.image_path = None
        tr._clear_image_results(); tr.drop.show_empty(); tr.photo_name.setText('No photo selected.'); tr.img_go.setEnabled(False)
        tr.status.setText('Cleared.')

    def _clear_lookup(self):
        lk = self.lookup
        if lk.tabs.currentIndex() == 0:
            lk.text_in.clear(); lk.text_in.setFocus(); return
        lk._cancel('photo'); lk._clear_results('p'); lk.last['photo'] = None; lk.photo_path = None
        lk.drop.show_empty(); lk.drop.setText(DROP_TEXT); lk.photo_go.setEnabled(False); lk.photo_name.setText(''); lk._say('photo', 'Cleared.')

    # ================================================================== dialogs
    def _list_dialog(self, title, entries, buttons, empty):
        d = QDialog(self); d.setWindowTitle(title); d.resize(760, 520); v = QVBoxLayout(d)
        lst = QListWidget(); v.addWidget(lst, 1)

        def fill():
            lst.clear()
            for e in entries():
                it = QListWidgetItem(e['label']); it.setData(Qt.UserRole, e); lst.addItem(it)
            if lst.count() == 0:
                it = QListWidgetItem(empty); it.setFlags(Qt.NoItemFlags); lst.addItem(it)
        fill()
        row = QHBoxLayout()
        for text, fn, close in buttons:
            b = QPushButton(text)

            def run(_=False, fn=fn, close=close):
                it = lst.currentItem(); e = it.data(Qt.UserRole) if it else None
                if fn(e) is not False:
                    d.accept() if close else fill()
            b.clicked.connect(run); row.addWidget(b)
        row.addStretch(1); cb = QPushButton('Close'); cb.clicked.connect(d.reject); row.addWidget(cb); v.addLayout(row)

        def dbl(it):
            e = it.data(Qt.UserRole)
            if e and buttons[0][1](e) is not False:
                d.accept()
        lst.itemDoubleClicked.connect(dbl)
        self._last_dialog = d
        d.exec()

    @staticmethod
    def _label(e):
        wf = 'Translate' if e.get('workflow') == 'translate' else 'Word Lookup'
        inp = e.get('input') or ''
        inp = Path(inp).name if e.get('mode') in ('image', 'photo') else inp.replace('\n', ' / ')
        en = (e.get('english') or '').replace('\n', ' / ')
        return f"{e.get('time', '')}   {wf} · {'photo' if e.get('mode') in ('image', 'photo') else 'text'}   {inp[:50]}   →   {en[:70]}"

    def _open_entry(self, e):
        if not e:
            return False
        photo = e.get('mode') in ('image', 'photo')
        if photo and not Path(e.get('input') or '').exists():
            return False
        if e.get('workflow') == 'translate':
            self.modes.setCurrentIndex(0); tr = self.translate
            if photo:
                tr.tabs.setCurrentIndex(1); tr._set_photo(e['input']); tr._translate_image()
            else:
                tr.tabs.setCurrentIndex(0); tr.text_in.setPlainText(e.get('input') or ''); tr._translate_text()
        else:
            self.modes.setCurrentIndex(1); lk = self.lookup
            if photo:
                lk._set_photo(e['input']); lk._read_photo()
            else:
                lk.tabs.setCurrentIndex(0); lk.text_in.setPlainText(e.get('input') or ''); lk._lookup_text()

    def _history(self):
        def entries():
            return [dict(e, label=self._label(e), _i=i) for i, e in reversed(list(enumerate(self.history.load())))]

        def fav(e):
            if not e:
                return False
            self.favorites.add({k: v for k, v in e.items() if k not in ('label', '_i', 'time')})
        self._list_dialog('History', entries, [('Open', self._open_entry, True), ('Add to Favorites', fav, False),
                                               ('Delete', lambda e: self.history.remove(e['_i']) if e else False, False),
                                               ('Clear history', lambda e: self.history.clear(), False)],
                          'No results yet. Every translation and lookup you run is listed here.')

    def _favorites(self):
        def entries():
            return [dict(e, label=self._label(e), _i=i) for i, e in reversed(list(enumerate(self.favorites.load())))]
        self._list_dialog('Favorites', entries, [('Open', self._open_entry, True),
                                                 ('Remove', lambda e: self.favorites.remove(e['_i']) if e else False, False)],
                          'No favorites yet. Open History and choose “Add to Favorites”.')

    def _examples(self):
        demo = paths.ROOT / 'data' / 'demo' / 'word50' / 'images'
        items = [dict(workflow='translate', mode='text', input=t, label=f'Passage · {title}   (Translate)') for title, t in translate_examples()]
        items.append(dict(workflow='translate', mode='text', input='𑀲𑀸𑀈 𑀲𑀸𑀮𑀧𑀼𑀭𑁂\n𑀲𑀩𑁂 𑀲𑀢𑁆𑀢𑀸 𑀲𑀼𑀔𑀺𑀢𑀸 𑀳𑁄𑀦𑁆𑀢𑀼',
                          label='Name and sentence · 𑀲𑀸𑀈 𑀲𑀸𑀮𑀧𑀼𑀭𑁂 / 𑀲𑀩𑁂 𑀲𑀢𑁆𑀢𑀸 𑀲𑀼𑀔𑀺𑀢𑀸 𑀳𑁄𑀦𑁆𑀢𑀼   (Translate)'))
        for b, gloss in (('𑀛𑀸𑀟', 'tree'), ('𑀧𑁃𑀲𑀸', 'money'), ('𑀓𑀸𑀭', 'car'), ('𑀧𑀸𑀡𑀻', 'water'), ('𑀲𑀸𑀈 𑀲𑀸𑀮𑀧𑀼𑀭𑁂', 'name')):
            items.append(dict(workflow='lookup', mode='text', input=b, label=f'Word · {b} ({gloss})   (Word Lookup)'))
        for f, what in (('09_jhāḍ.png', 'tree'), ('10_paisā.png', 'money'), ('11_kār.png', 'car'), ('03_Asoka.png', 'Asoka, Maski edict')):
            if (demo / f).exists():
                items.append(dict(workflow='translate', mode='image', input=str(demo / f), label=f'Photo · {what}   (Translate → Image)'))
        lum = paths.ROOT / 'data' / 'photos' / 'lumbini_commons' / 'Lumbini_inscription_(complete).jpg'
        if lum.exists():
            items.append(dict(workflow='translate', mode='image', input=str(lum), label='Photo · Lumbini pillar inscription   (Translate → Image)'))
        self._list_dialog('Examples', lambda: items, [('Open', self._open_entry, True)], '')

    def _settings(self):
        d = QDialog(self); d.setWindowTitle('Settings'); d.resize(460, 280); f = QFormLayout(d)
        theme = QComboBox(); theme.addItem('Light', 'light'); theme.addItem('Dark', 'dark'); theme.setCurrentIndex(theme.findData(self.P['name']))
        start = QComboBox(); start.addItem('Last used page', 'last'); start.addItem('Translate', 'translate'); start.addItem('Word Lookup', 'lookup')
        start.setCurrentIndex(max(0, start.findData(self.settings.value('start_page', 'last'))))
        ph_tr = QCheckBox('Translate'); ph_tr.setChecked(self.translate.phonetic.isChecked())
        ph_lk = QCheckBox('Word Lookup'); ph_lk.setChecked(self.lookup.phonetic.isChecked())
        tgt = QComboBox(); tgt.addItem('English', 'english'); tgt.addItem('मराठी (Marathi)', 'marathi'); tgt.addItem('Both', 'both')
        tgt.setCurrentIndex(max(0, tgt.findData(self.settings.value('target', 'english'))))
        f.addRow('Theme', theme); f.addRow('Start page', start); f.addRow('Latin-key typing on', ph_tr); f.addRow('', ph_lk)
        f.addRow('Highlighted result', tgt)
        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel); f.addRow(bb)
        bb.rejected.connect(d.reject); bb.accepted.connect(d.accept)
        self._last_dialog = d
        if d.exec() == QDialog.Accepted:
            self.settings.setValue('start_page', start.currentData())
            for box, chk in ((self.translate.phonetic, ph_tr), (self.lookup.phonetic, ph_lk)):
                if box.isChecked() != chk.isChecked():
                    box.click()                               # a user click: the app saves the choice itself
            self._set_target(tgt.currentData())
            if theme.currentData() != self.P['name']:
                self._toggle_theme()

    def _diagnostics(self):
        if self._active() is self.lookup:
            self.lookup._diagnostics(); return
        tr = self.translate; mode = 'text' if tr.tabs.currentIndex() == 0 else 'image'
        res = tr.last_result.get(mode)
        if not res:
            TextDialog(self, 'Diagnostics', text='No result yet on this tab.').exec(); return
        keys = ('kind', 'route', 'language', 'input_text', 'error', 'error_kind', 'image_path', 'input_image', 'reading', 'raw_iast',
                'ocr_lines_brahmi', 'n_aksharas', 'n_uncertain', 'n_gaps', 'coverage', 'n_words', 'n_unknown_aksharas', 'notes',
                'english', 'marathi', 'word_items', 'word_route', 'page_result', 'gloss_en', 'gloss_mr', 'words', 'unknown', 'names',
                'known_names', 'partial_lines', 'segments', 'translation_error', 'diagnostics_dir', 'ui_seconds', 'seconds',
                'seconds_total', 'seconds_translate', 'ocr_timing_seconds')
        body = {k: res[k] for k in keys if k in res}
        diag = res.get('diagnostics') or {}
        if diag.get('lines'):
            body['ocr'] = [dict(line=l.get('line'), raw_iast=l.get('raw_iast'), n_candidates=l.get('n_candidates'),
                                glyphs=[dict(status=g.get('status'), p_glyph=g.get('p_glyph'), top3=g.get('top3'), second_reader=g.get('second'))
                                        for g in l.get('glyphs', [])])
                           for l in diag['lines']]
            body['models'] = dict(page=diag.get('models'), second_reader=diag.get('second_opinion'), padded_border_px=diag.get('padded_border_px'))
        body['other_fields'] = sorted(k for k in res if k not in keys and k != 'diagnostics')
        TextDialog(self, 'Diagnostics — Translate', text=json.dumps(body, indent=1, ensure_ascii=False, default=str)
                   + f'\n\nTranslate run folders: {paths.user_dir()}').exec()

    def _help(self):
        TextDialog(self, 'Help & Guide', html=HELP_HTML).exec()

    def _about(self):
        TextDialog(self, f'About {APP_NAME}', html=f"""<h3>{APP_NAME} {__version__}</h3><p>Build {build_id()}</p>
<p><b>Translate</b> (engine {TRANSLATE_VERSION}): Brahmi passages and inscription photos → reading in Roman letters and
Devanagari (script conversion), English and Marathi for words recognised as Ashokan Prakrit; unknown words stay as
read, unreadable parts are marked, never filled in. A one-line word or name photo is also read by the Word Lookup
reader. Lexicon: brahmi_transcript/data/prakrit_stems.tsv.</p>
<p><b>Word Lookup</b> (Dhamma Lipi {LOOKUP_VERSION}): 3,000 simple words with English and Marathi meanings
(data/dhamma_lipi_words.csv), 6 verified additions (data/dhamma_lipi_words_supplement.csv) and the names list
(data/dhamma_lipi_names.csv).</p>
<p>Shell images: Kondana caves sculpture, photo by Shishirdasika, CC BY-SA 4.0 (desktop/assets/README.md).<br>
Character identities, glosses and Marathi are proposals pending expert review.<br>
Diagnostics and logs: {paths.user_dir()} (Translate), {lookup_user_dir()} (Word Lookup).</p>""").exec()

    def closeEvent(self, e):
        self._status_timer.stop()
        self.lookup._cancel('photo'); self.lookup._cancel('text'); self.lookup.pool.clear()
        self.translate._cancel_mode('text'); self.translate._cancel_mode('image'); self.translate.pool.clear()
        super().closeEvent(e)


def main(argv=None):
    if sys.platform == 'win32':
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('BrahmiTranscript.App.8')
        except Exception:  # noqa: BLE001
            pass
    app = QApplication(argv or sys.argv)
    app.setApplicationName(APP_NAME); app.setWindowIcon(QIcon(str(paths.ASSETS / 'logo.ico')))
    app.setFont(font(UI_FONT, 10))
    w = MainWindow()
    avail = QGuiApplication.primaryScreen().availableGeometry()
    if avail.width() < 1600 or avail.height() < 900:         # the restored (un-maximized) size must fit the work area too
        rw, rh = min(1600, avail.width() - 40), min(900, avail.height() - 70)     # client size; the title bar adds ~32 px
        w.resize(rw, rh); w.move(avail.x() + (avail.width() - rw) // 2, avail.y() + 8)
    if avail.width() < 1640 and not os.environ.get('BRAHMI_APP_SMOKE_MARKER'):
        w.showMaximized()                                     # a screen narrower than the 1600 px design: use all of it
    else:
        w.show()
    marker = os.environ.get('BRAHMI_APP_SMOKE_MARKER')      # launcher smoke test: prove the window came up, then it is closed
    if marker:
        try:
            Path(marker).write_text(f'{APP_NAME} {__version__} build {build_id()} shown', encoding='utf-8')
        except OSError:
            pass
    code = app.exec()
    for pool in (w.lookup.pool, w.translate.pool):
        pool.clear()
    if not all(pool.waitForDone(3000) for pool in (w.lookup.pool, w.translate.pool)):
        os._exit(code)                                       # a job between cancel checks would keep the process alive
    return code
