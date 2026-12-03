"""Brahmi text box with live phonetic typing (Phase 6).

BrahmiEdit is a QPlainTextEdit. With phonetic typing ON, Latin keys are composed in place: the word being typed is
kept as a Latin buffer and its Brahmi rendering replaces itself on every keystroke, so editable Unicode Brahmi
appears immediately (before Translate). Backspace removes the last Latin key of the word being typed (k-i-r ->
ki -> k); outside a composition it deletes normally. Space, Enter, punctuation, arrow keys, mouse clicks and Translate
end the word (its trailing virama goes, as on the Lexilogos keyboard). Paste: Unicode Brahmi is inserted unchanged;
Latin/IAST text is converted when phonetic typing is on. Undo/redo use Qt's own stack (one step per keystroke).
With phonetic typing OFF the box is an ordinary Unicode text box (direct Brahmi paste or an OS keyboard).
Positions: QTextCursor counts UTF-16 code units and every Brahmi letter is outside the BMP (2 units), so lengths
are converted explicitly.
"""
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import QPlainTextEdit

from .phonetic import convert_word, convert_text, is_phonetic_key

COMMIT_KEYS = {Qt.Key_Space, Qt.Key_Return, Qt.Key_Enter, Qt.Key_Tab, Qt.Key_Left, Qt.Key_Right, Qt.Key_Up, Qt.Key_Down,
               Qt.Key_Home, Qt.Key_End, Qt.Key_PageUp, Qt.Key_PageDown, Qt.Key_Delete, Qt.Key_Escape}


def u16(s):
    return len(s.encode('utf-16-le')) // 2


def caps_lock_on():
    """Windows Caps Lock state (False elsewhere). With Caps Lock on, phonetic typing reads letters as if it were off,
    so 'ghar' stays ghar and capitals still need Shift (A = ā, T = ṭ)."""
    try:
        import ctypes
        return bool(ctypes.windll.user32.GetKeyState(0x14) & 1)
    except Exception:  # noqa: BLE001
        return False


class BrahmiEdit(QPlainTextEdit):
    compositionChanged = Signal(str)          # current Latin buffer ('' when no word is being composed)
    capsLockSeen = Signal(bool)               # a letter was typed with Caps Lock on (the UI shows a short note)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.phonetic = False
        self._comp = None                     # dict(start=int (utf16), length=int (utf16), latin=str)
        self._internal = False
        self.cursorPositionChanged.connect(self._cursor_moved)
        self.textChanged.connect(self._text_changed)

    # ---------------- state
    def set_phonetic(self, on):
        self.commit()
        self.phonetic = bool(on)

    def composing(self):
        return self._comp['latin'] if self._comp else ''

    def _render(self, final):
        c = self._comp
        new = convert_word(c['latin'], final) if c['latin'] else ''
        cur = self.textCursor()
        cur.setPosition(c['start']); cur.setPosition(c['start'] + c['length'], QTextCursor.KeepAnchor)
        self._internal = True
        try:
            # one undo step per composed word: the first edit opens a block, later keystrokes join it
            if c.get('first', True):
                cur.beginEditBlock(); c['first'] = False
            else:
                cur.joinPreviousEditBlock()
            cur.insertText(new)
            cur.endEditBlock()
            c['length'] = u16(new)
            cur.setPosition(c['start'] + c['length'])
            self.setTextCursor(cur)
        finally:
            self._internal = False
        self.compositionChanged.emit('' if final else c['latin'])

    def commit(self):
        """End the word being composed (trailing virama dropped). Called before Translate and on boundaries."""
        if self._comp is not None:
            c = self._comp
            if c['latin'] and convert_word(c['latin'], True) != convert_word(c['latin'], False):
                self._render(final=True)          # only when the trailing virama actually changes (keeps undo clean)
            self._comp = None
            self.compositionChanged.emit('')

    # ---------------- events
    MODIFIER_KEYS = {Qt.Key_Shift, Qt.Key_Control, Qt.Key_Alt, Qt.Key_Meta, Qt.Key_CapsLock, Qt.Key_AltGr, Qt.Key_NumLock}

    def keyPressEvent(self, e):
        if not self.phonetic:
            return super().keyPressEvent(e)
        if e.key() in self.MODIFIER_KEYS:
            return super().keyPressEvent(e)      # Shift for 'A', 'N', '&' ... must not end the word being typed
        mods = e.modifiers() & (Qt.ControlModifier | Qt.AltModifier | Qt.MetaModifier)
        if mods:
            self.commit()
            return super().keyPressEvent(e)
        if e.key() == Qt.Key_Backspace and self._comp is not None and self._comp['latin']:
            self._comp['latin'] = self._comp['latin'][:-1]
            if self._comp['latin']:
                self._render(final=False)
            else:
                self._render(final=True); self._comp = None
            return
        t = e.text()
        if t and len(t) == 1 and t.isalpha() and t.isascii() and caps_lock_on():
            t = t.swapcase()                     # Caps Lock inverts letters; the key scheme is case-sensitive (A = ā)
            self.capsLockSeen.emit(True)
        if t and is_phonetic_key(t):
            if self._comp is None:
                cur = self.textCursor()
                replaced = cur.hasSelection()
                if replaced:
                    self._internal = True
                    cur.beginEditBlock(); cur.removeSelectedText(); cur.endEditBlock()
                    self._internal = False
                self._comp = dict(start=self.textCursor().position(), length=0, latin='', first=not replaced)
            self._comp['latin'] += t
            self._render(final=False)
            return
        self.commit()
        super().keyPressEvent(e)

    def mousePressEvent(self, e):
        self.commit()
        super().mousePressEvent(e)

    def focusOutEvent(self, e):
        self.commit()
        super().focusOutEvent(e)

    def insertFromMimeData(self, src):
        self.commit()
        txt = src.text() if src.hasText() else ''
        if self.phonetic and txt and any('a' <= ch.lower() <= 'z' for ch in txt):
            self.insertPlainText(convert_text(txt, final=True))
            return
        super().insertFromMimeData(src)

    def _cursor_moved(self):
        if self._internal or self._comp is None:
            return
        c = self._comp
        if self.textCursor().position() != c['start'] + c['length']:
            # the user moved the caret (mouse, keyboard, programmatic): the word is finished where it stands
            pos = self.textCursor().position()
            self.blockSignals(True)
            try:
                if c['latin']:
                    new = convert_word(c['latin'], True)
                    cur = QTextCursor(self.document())
                    cur.setPosition(c['start']); cur.setPosition(c['start'] + c['length'], QTextCursor.KeepAnchor)
                    self._internal = True
                    cur.insertText(new)
                    self._internal = False
                    delta = u16(new) - c['length']
                    if pos > c['start']:
                        pos = max(c['start'], pos + delta)
                    tc = self.textCursor(); tc.setPosition(min(pos, self.document().characterCount() - 1)); self.setTextCursor(tc)
            finally:
                self.blockSignals(False)
            self._comp = None
            self.compositionChanged.emit('')

    def _text_changed(self):
        if not self._internal and self._comp is not None:
            # edited by undo/redo or programmatically: the composition no longer matches the text
            self._comp = None
            self.compositionChanged.emit('')
