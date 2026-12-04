"""Design system for the unified desktop shell: icons, light and dark palettes, the stylesheet, and the History /
Favorites stores. Visual reference: the owner's desktop design (dark violet navigation rail, lavender workspace, two
rounded white panels, tinted Reading / English / Marathi result cards, Key Features strip)."""
import json, time
from pathlib import Path

from PySide6.QtCore import Qt, QByteArray, QRectF
from PySide6.QtGui import QIcon, QPixmap, QPainter
from PySide6.QtSvg import QSvgRenderer

from brahmi_transcript import paths

# ------------------------------------------------------------------ icons (24 x 24 stroke icons drawn for this app)
_ICON = {
    'home': '<path d="M3.5 10.5 12 3.5l8.5 7"/><path d="M5.5 9.5V20h4.5v-5.5h4V20h4.5V9.5"/>',
    'search': '<circle cx="10.5" cy="10.5" r="6.5"/><path d="m20 20-4.8-4.8"/>',
    'examples': '<rect x="3.5" y="3.5" width="17" height="17" rx="4"/><path d="M12 7.5l1.2 3.3 3.3 1.2-3.3 1.2L12 16.5l-1.2-3.3L7.5 12l3.3-1.2z"/>',
    'history': '<path d="M3.8 12a8.2 8.2 0 1 0 2.4-5.8"/><path d="M3.5 3.8v4.6h4.6"/><path d="M12 7.5V12l3 2"/>',
    'star': '<path d="M12 3.5l2.6 5.3 5.9.9-4.3 4.1 1 5.8L12 16.9l-5.2 2.7 1-5.8-4.3-4.1 5.9-.9z"/>',
    'help': '<circle cx="12" cy="12" r="9"/><path d="M9.6 9.6a2.5 2.5 0 1 1 3.4 2.3c-.6.3-1 .9-1 1.6v.5"/><path d="M12 17h.01"/>',
    'settings': '<circle cx="12" cy="12" r="3.1"/><path d="M19.4 13.4a7.6 7.6 0 0 0 0-2.8l2-1.6-2-3.4-2.4 1a7.6 7.6 0 0 0-2.4-1.4L14.2 2.6h-4.4l-.4 2.6A7.6 7.6 0 0 0 7 6.6l-2.4-1-2 3.4 2 1.6a7.6 7.6 0 0 0 0 2.8l-2 1.6 2 3.4 2.4-1a7.6 7.6 0 0 0 2.4 1.4l.4 2.6h4.4l.4-2.6a7.6 7.6 0 0 0 2.4-1.4l2.4 1 2-3.4z"/>',
    'text': '<path d="M5 6.5V4.5h14v2"/><path d="M12 4.5v15"/><path d="M9 19.5h6"/>',
    'image': '<rect x="3" y="4" width="18" height="16" rx="2.5"/><circle cx="9" cy="9.5" r="1.8"/><path d="m4 18.5 5.5-5.5L13 16.5l3-3 4 4"/>',
    'copy': '<rect x="8.5" y="8.5" width="11.5" height="11.5" rx="2"/><path d="M15.5 8.5V6a1.5 1.5 0 0 0-1.5-1.5H6A1.5 1.5 0 0 0 4.5 6v8A1.5 1.5 0 0 0 6 15.5h2.5"/>',
    'translate': '<path d="M3.5 5.5h9M8 3.5v2M5.5 5.5c.8 3.3 2.9 5.8 5.8 7.2M10.5 5.5c-.8 3.4-3 6-6.5 7.8"/><path d="m12.5 20.5 4-9 4 9M14 17.3h5"/>',
    'pencil': '<path d="M4.5 19.5l1-4.2L16 4.8l3.2 3.2L8.7 18.5z"/><path d="M13.8 7l3.2 3.2"/>',
    'moon': '<path d="M19.8 14.6A8 8 0 0 1 9.4 4.2a8.2 8.2 0 1 0 10.4 10.4z"/>',
    'sun': '<circle cx="12" cy="12" r="4"/><path d="M12 2.5v2M12 19.5v2M2.5 12h2M19.5 12h2M5.3 5.3l1.4 1.4M17.3 17.3l1.4 1.4M5.3 18.7l1.4-1.4M17.3 6.7l1.4-1.4"/>',
    'info': '<circle cx="12" cy="12" r="9"/><path d="M12 11v6"/><path d="M12 7.8h.01"/>',
    'diagnostics': '<rect x="3" y="5" width="18" height="14" rx="2.5"/><path d="M3 9.5h18"/><path d="M7 14h4"/>',
    'keyboard': '<rect x="2.5" y="6" width="19" height="12" rx="2.2"/><path d="M6.5 10h.01M10 10h.01M13.5 10h.01M17 10h.01M7.5 14h9"/>',
    'bolt': '<path d="M13 2.5 5 13.5h6l-1 8 8-11h-6z"/>',
    'book': '<path d="M3 5.5c3-1.5 6-1.5 9 .6 3-2.1 6-2.1 9-.6V19c-3-1.5-6-1.5-9 .6-3-2.1-6-2.1-9-.6z"/><path d="M12 6.1v13.5"/>',
    'results': '<rect x="4" y="3.5" width="16" height="17" rx="2.5"/><path d="M8 8.5h8M8 12h8M8 15.5h5"/>',
    'features': '<circle cx="12" cy="12" r="8.5"/><circle cx="12" cy="12" r="3"/>',
    'reading': '<path d="M3 18l4.5-12L12 18M4.7 14h5.6"/><path d="M14 9.5h6.5M18 7l2.5 2.5L18 12"/>',
    'upload': '<path d="M12 15V4M7.5 8.5 12 4l4.5 4.5"/><path d="M4 15v3.5A1.5 1.5 0 0 0 5.5 20h13a1.5 1.5 0 0 0 1.5-1.5V15"/>',
    'trash': '<path d="M4.5 7h15M9.5 7V4.5h5V7M6.5 7l1 13h9l1-13"/>',
}


def icon_pixmap(name, color, size=20, dpr=1.0):
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{c}" stroke-width="1.8" '
           'stroke-linecap="round" stroke-linejoin="round">' + _ICON[name] + '</svg>').format(c=color)
    r = QSvgRenderer(QByteArray(svg.encode()))
    px = int(round(size * dpr))
    pm = QPixmap(px, px); pm.fill(Qt.transparent)
    p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing); r.render(p, QRectF(0, 0, px, px)); p.end()
    pm.setDevicePixelRatio(dpr)
    return pm


def icon(name, color, size=20, dpr=2.0, active_color=None):
    ic = QIcon(icon_pixmap(name, color, size, dpr))
    if active_color:
        ic.addPixmap(icon_pixmap(name, active_color, size, dpr), QIcon.Normal, QIcon.On)
    return ic


# ------------------------------------------------------------------ palettes
LIGHT = dict(
    name='light',
    rail_top='#2B1C55', rail_bottom='#1B1239', rail_sel_a='#6E52E8', rail_sel_b='#5039BE', rail_text='#ECE8FB', rail_soft='#C3BAE8',
    rail_line='#4A3D7A', bg_a='#F5F2FC', bg_b='#ECE7FA', panel='#FFFFFF', border='#E4DEF4', ink='#1E1A33', ink_soft='#5D5878',
    accent='#6B4EE6', accent_b='#4B34B4', accent_soft='#EEE9FD', accent_line='#D7CCFA', focus='#8F78F2',
    read_bg='#F7F3FF', read_line='#E3DAFB', read_badge='#E8DFFD', en_bg='#EEF4FF', en_line='#D5E2FB', en_badge='#DCE7FD',
    mr_bg='#FFF6EA', mr_line='#F2E1C4', mr_badge='#FBE5C4', ok='#1E9B54', ok_bg='#E2F5E9', warn='#9A6A00', warn_bg='#FFF4DA',
    err='#A8322E', err_bg='#FCEDEC', tag_warn='#8A6200', tag_err='#A8322E', input='#FFFFFF', title_bar=0x00551C2B, title_text=0x00FFFFFF)
DARK = dict(
    name='dark',
    rail_top='#150F2B', rail_bottom='#0E0A1E', rail_sel_a='#7B62F0', rail_sel_b='#5A43C9', rail_text='#ECE8FB', rail_soft='#A9A0D4',
    rail_line='#2E2650', bg_a='#17131F', bg_b='#1B1629', panel='#221D31', border='#352D4C', ink='#EDEAF7', ink_soft='#ADA7C6',
    accent='#8C76F5', accent_b='#6A52DA', accent_soft='#2E2652', accent_line='#4A3F78', focus='#A996FA',
    read_bg='#2A2343', read_line='#3E3463', read_badge='#3A3060', en_bg='#1F2A41', en_line='#2F3E5E', en_badge='#2B3B5C',
    mr_bg='#352B22', mr_line='#4E3F2E', mr_badge='#4A3A28', ok='#5BD08F', ok_bg='#1F3A2C', warn='#E8C06A', warn_bg='#3A3120',
    err='#F08A84', err_bg='#3D2224', tag_warn='#E8C06A', tag_err='#F08A84', input='#1C1829', title_bar=0x002B0F15, title_text=0x00FFFFFF)


def stylesheet(P):
    return f"""
* {{ font-family: 'Segoe UI'; }}
QMainWindow, QWidget#root {{ background: {P['bg_a']}; }}
QWidget#workspace {{ background: transparent; }}
QLabel {{ color: {P['ink']}; }}
QToolTip {{ background: {P['ink']}; color: {P['panel']}; border: none; padding: 4px 8px; }}
/* navigation rail */
QLabel#railTitle {{ color: {P['rail_text']}; font-size: 17pt; font-weight: 700; }}
QPushButton#navBtn {{ color: {P['rail_text']}; background: transparent; border: none; border-radius: 10px; text-align: left;
                      padding: 10px 14px; font-size: 11.5pt; }}
QPushButton#navBtn:hover {{ background: rgba(255,255,255,0.08); }}
QPushButton#navBtn:checked {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 {P['rail_sel_a']}, stop:1 {P['rail_sel_b']});
                              font-weight: 600; border: 1px solid rgba(255,255,255,0.18); }}
QPushButton#navBtn:focus {{ border: 2px solid {P['focus']}; }}
QFrame#railLine {{ background: {P['rail_line']}; max-height: 1px; min-height: 1px; border: none; }}
/* header */
QLabel#appTitle {{ font-size: 21pt; font-weight: 700; color: {P['ink']}; }}
QLabel#appSubtitle {{ font-size: 10.5pt; color: {P['ink_soft']}; }}
QLabel#headerIcon {{ background: {P['accent_soft']}; border: 1px solid {P['accent_line']}; border-radius: 16px; }}
QLabel#statusPill {{ background: {P['ok_bg']}; color: {P['ok']}; border-radius: 15px; padding: 5px 14px; font-size: 10.5pt; font-weight: 600; }}
QLabel#statusPill[state="busy"] {{ background: {P['warn_bg']}; color: {P['warn']}; }}
QLabel#statusPill[state="error"] {{ background: {P['err_bg']}; color: {P['err']}; }}
QPushButton#utilBtn {{ background: {P['panel']}; border: 1px solid {P['border']}; border-radius: 12px; min-width: 42px; min-height: 42px;
                       max-width: 42px; max-height: 42px; padding: 0; }}
QPushButton#utilBtn:hover {{ background: {P['accent_soft']}; border-color: {P['accent_line']}; }}
QPushButton#utilBtn:focus {{ border: 2px solid {P['focus']}; }}
/* panels */
QFrame#panel {{ background: {P['panel']}; border: 1px solid {P['border']}; border-radius: 18px; }}
QLabel#panelTitle {{ font-size: 14pt; font-weight: 700; color: {P['ink']}; }}
QLabel#fieldLabel {{ font-size: 11pt; font-weight: 600; color: {P['ink']}; }}
QLabel#hint, QLabel#status, QLabel#counter {{ font-size: 9.5pt; color: {P['ink_soft']}; }}
QLabel#badge {{ font-size: 9pt; color: {P['accent_b']}; background: {P['accent_soft']}; border: 1px solid {P['accent_line']};
                border-radius: 8px; padding: 2px 8px; }}
QLabel#note {{ font-size: 9.5pt; color: {P['ink']}; background: {P['warn_bg']}; border: 1px solid {P['mr_line']}; border-radius: 10px; padding: 7px 10px; }}
QLabel#note[kind="error"] {{ background: {P['err_bg']}; border: 1px solid {P['err']}; }}
QFrame#segment {{ background: {P['accent_soft']}; border-radius: 12px; }}
QPushButton#segBtn {{ background: transparent; color: {P['ink']}; border: none; border-radius: 10px; padding: 9px 20px; font-size: 11.5pt; }}
QPushButton#segBtn:hover {{ background: rgba(107,78,230,0.08); }}
QPushButton#segBtn:checked {{ background: {P['panel']}; color: {P['accent_b']}; font-weight: 600; border-bottom: 3px solid {P['accent']}; }}
QPushButton#segBtn:focus {{ border: 2px solid {P['focus']}; }}
QPlainTextEdit {{ background: {P['input']}; color: {P['ink']}; border: 1px solid {P['border']}; border-radius: 12px; padding: 10px;
                 selection-background-color: {P['accent_line']}; }}
QPlainTextEdit:focus {{ border: 2px solid {P['accent']}; }}
QComboBox {{ background: {P['input']}; color: {P['ink']}; border: 1px solid {P['border']}; border-radius: 10px; padding: 8px 12px;
             font-size: 11pt; min-height: 22px; }}
QComboBox:hover {{ border-color: {P['accent_line']}; }}
QComboBox:focus {{ border: 2px solid {P['accent']}; }}
QComboBox::drop-down {{ border: none; width: 28px; }}
QComboBox QAbstractItemView {{ background: {P['panel']}; color: {P['ink']}; border: 1px solid {P['border']}; selection-background-color: {P['accent_soft']};
                               selection-color: {P['ink']}; padding: 4px; }}
QPushButton {{ background: {P['panel']}; color: {P['ink']}; border: 1px solid {P['border']}; border-radius: 10px; padding: 7px 14px; font-size: 10.5pt; }}
QPushButton:hover {{ background: {P['accent_soft']}; border-color: {P['accent_line']}; }}
QPushButton:pressed {{ background: {P['accent_line']}; }}
QPushButton:focus {{ border: 2px solid {P['focus']}; }}
QPushButton:disabled {{ color: {P['ink_soft']}; background: {P['bg_a']}; }}
QPushButton#iconBtn {{ min-width: 40px; max-width: 40px; min-height: 40px; max-height: 40px; padding: 0; border-radius: 10px; }}
QPushButton#iconBtn:checked {{ background: {P['accent_soft']}; border: 2px solid {P['accent']}; }}
QPushButton#primary, QPushButton#primaryBig {{ color: white; border: none; border-radius: 12px; font-size: 13pt; font-weight: 600; padding: 12px 28px;
                       background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 {P['accent']}, stop:1 {P['accent_b']}); }}
QPushButton#primary:hover, QPushButton#primaryBig:hover {{ background: {P['accent_b']}; }}
QPushButton#primary:focus, QPushButton#primaryBig:focus {{ border: 3px solid {P['focus']}; }}
QPushButton#primary:disabled, QPushButton#primaryBig:disabled {{ background: {P['accent_line']}; color: {P['panel']}; }}
QPushButton#copyBtn {{ background: {P['panel']}; border: 1px solid {P['border']}; border-radius: 9px; padding: 5px 12px; font-size: 10pt; }}
QPushButton#copyBtn:hover {{ border-color: {P['accent']}; }}
QPushButton#copyBtn:disabled {{ color: {P['ink_soft']}; background: {P['panel']}; }}
QPushButton#ghost {{ background: transparent; border: 1px solid transparent; color: {P['ink_soft']}; }}
QPushButton#ghost:hover {{ background: {P['accent_soft']}; color: {P['ink']}; }}
QToolButton {{ background: {P['panel']}; color: {P['ink']}; border: 1px solid {P['border']}; border-radius: 10px; padding: 7px 14px; font-size: 10.5pt; }}
QToolButton:hover {{ border-color: {P['accent_line']}; background: {P['accent_soft']}; }}
QToolButton:focus {{ border: 2px solid {P['focus']}; }}
QToolButton[popupMode="2"] {{ padding-right: 30px; }}
QToolButton::menu-indicator {{ subcontrol-position: right center; subcontrol-origin: padding; right: 10px; }}
QCheckBox {{ color: {P['ink']}; spacing: 7px; font-size: 10.5pt; }}
QCheckBox:focus {{ text-decoration: underline; }}
/* result cards */
QFrame#card {{ background: {P['panel']}; border: 1px solid {P['border']}; border-radius: 14px; }}
QFrame#card[tone="reading"], QFrame#card[tone="word"] {{ background: {P['read_bg']}; border: 1px solid {P['read_line']}; }}
QFrame#card[tone="english"] {{ background: {P['en_bg']}; border: 1px solid {P['en_line']}; }}
QFrame#card[tone="marathi"] {{ background: {P['mr_bg']}; border: 1px solid {P['mr_line']}; }}
QFrame#card[emph="true"] {{ border: 2px solid {P['accent']}; }}
QFrame#card[state="error"] {{ background: {P['err_bg']}; border: 1px solid {P['err']}; }}
QFrame#card[state="loading"] {{ border: 1px dashed {P['accent']}; }}
QLabel#resultTitle, QLabel#cardTitle {{ font-size: 12.5pt; font-weight: 600; color: {P['ink']}; letter-spacing: 0px; }}
QLabel#resultBody {{ color: {P['ink']}; }}
QLabel[tone="muted"] {{ color: {P['ink_soft']}; }}
QLabel[tone="error"] {{ color: {P['err']}; }}
QLabel#cardBadge {{ border-radius: 8px; min-width: 34px; max-width: 34px; min-height: 30px; max-height: 30px; font-weight: 700; font-size: 11pt; }}
QLabel#cardBadge[tone="reading"] {{ background: {P['read_badge']}; color: {P['accent_b']}; }}
QLabel#cardBadge[tone="english"] {{ background: {P['en_badge']}; color: #2F5BBF; }}
QLabel#cardBadge[tone="marathi"] {{ background: {P['mr_badge']}; color: #9A5B12; font-family: 'Nirmala UI'; }}
QLabel#dropArea {{ background: {P['read_bg']}; border: 2px dashed {P['accent_line']}; border-radius: 14px; color: {P['ink_soft']}; font-size: 11pt; }}
QLabel#dropArea[hasImage="true"] {{ background: #2A2538; border: 1px solid {P['border']}; }}
QLabel#dropArea:focus {{ border: 2px dashed {P['accent']}; }}
/* key features */
QFrame#featureStrip {{ background: {P['panel']}; border: 1px solid {P['border']}; border-radius: 18px; }}
QLabel#featureTitle {{ font-size: 13pt; font-weight: 700; color: {P['ink']}; }}
QFrame#featureTiles {{ background: {P['bg_a']}; border-radius: 12px; }}
QToolButton#featureTile {{ background: transparent; border: none; color: {P['ink']}; font-size: 10.5pt; padding: 6px 10px; }}
QToolButton#featureTile:hover {{ background: {P['accent_soft']}; }}
QToolButton#featureTile:focus {{ border: 2px solid {P['focus']}; }}
/* misc */
QProgressBar {{ border: none; background: {P['accent_soft']}; height: 4px; border-radius: 2px; max-height: 4px; }}
QProgressBar::chunk {{ background: {P['accent']}; border-radius: 2px; }}
QScrollArea {{ border: none; background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {P['accent_line']}; border-radius: 4px; min-height: 28px; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
QScrollBar:horizontal {{ height: 0px; }}
QMenu {{ background: {P['panel']}; color: {P['ink']}; border: 1px solid {P['border']}; padding: 4px; }}
QMenu::item {{ padding: 7px 20px; border-radius: 6px; }}
QMenu::item:selected {{ background: {P['accent_soft']}; }}
QDialog {{ background: {P['bg_a']}; }}
QListWidget {{ background: {P['panel']}; color: {P['ink']}; border: 1px solid {P['border']}; border-radius: 10px; padding: 4px; font-size: 10.5pt; }}
QListWidget::item {{ padding: 8px; border-radius: 6px; }}
QListWidget::item:selected {{ background: {P['accent_soft']}; color: {P['ink']}; }}
QTabWidget::pane {{ border: none; }}
"""


def set_title_bar(win, P):
    """Windows 11: caption and caption-text colours (DWMWA_CAPTION_COLOR 35, DWMWA_TEXT_COLOR 36). Ignored elsewhere."""
    try:
        import ctypes
        hwnd = int(win.winId())
        for attr, val in ((35, P['title_bar']), (36, P['title_text'])):
            v = ctypes.c_uint(val)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(v), ctypes.sizeof(v))
    except Exception:  # noqa: BLE001 - cosmetic only
        pass


# ------------------------------------------------------------------ History and Favorites
class Store:
    """Completed results of both workflows (newest last), kept in the per-user folder."""

    def __init__(self, name, limit=200):
        self.path = Path(paths.user_dir()) / name; self.limit = limit

    def load(self):
        try:
            return json.loads(self.path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return []

    def save(self, items):
        try:
            self.path.write_text(json.dumps(items[-self.limit:], ensure_ascii=False, indent=1), encoding='utf-8')
        except OSError:
            pass

    def add(self, entry):
        items = self.load()
        entry = dict(entry, time=time.strftime('%Y-%m-%d %H:%M'))
        if items and all(items[-1].get(k) == entry.get(k) for k in ('workflow', 'mode', 'input', 'english')):
            return                                    # the same result again (e.g. pressing Translate twice)
        items.append(entry); self.save(items)

    def remove(self, index):
        items = self.load()
        if 0 <= index < len(items):
            del items[index]; self.save(items)

    def clear(self):
        self.save([])
