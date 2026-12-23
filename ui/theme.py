# -*- coding: utf-8 -*-
"""
الهوية البصرية للواجهة الجديدة (PySide6): ألوان الوضعين الفاتح والداكن، الخط العربي
المرفق (Noto Sans Arabic — ترخيص OFL، انظر ui/fonts/OFL.txt)، وأيقونات خطّية مرسومة بـ SVG.
لا يُحمَّل أي شيء من الإنترنت.
"""

import os
import sys

from PySide6.QtCore import QByteArray, QSize, Qt
from PySide6.QtGui import QFont, QFontDatabase, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

LIGHT = {
    "bg": "#F3F5F9", "surface": "#FFFFFF", "surface2": "#F7F9FC", "border": "#E1E6EF",
    "text": "#1B2437", "muted": "#66738A", "primary": "#1D4E89", "primary_hover": "#173F70",
    "primary_text": "#FFFFFF", "accent": "#C59D3F", "sidebar": "#13203A",
    "sidebar_text": "#C9D2E3", "sidebar_hover": "#1C2D4F", "sidebar_active": "#C59D3F",
    "sidebar_active_text": "#13203A", "input": "#FFFFFF", "selection": "#DCE8F7",
    "ok": "#1E7B45", "warn": "#B86E00", "bad": "#B3332A", "info": "#2B6CB0", "empty": "#8A94A6",
    "danger": "#B3332A", "danger_hover": "#962920", "drop": "#EEF3FA",
}
DARK = {
    "bg": "#0F141D", "surface": "#171F2C", "surface2": "#1C2535", "border": "#2A3447",
    "text": "#E4E9F2", "muted": "#8E9AB0", "primary": "#4C8BD6", "primary_hover": "#5E9AE0",
    "primary_text": "#0B111B", "accent": "#D4AF5A", "sidebar": "#0A0F17",
    "sidebar_text": "#AEB9CC", "sidebar_hover": "#151E2D", "sidebar_active": "#D4AF5A",
    "sidebar_active_text": "#0A0F17", "input": "#121926", "selection": "#25406A",
    "ok": "#4CC27E", "warn": "#F0A440", "bad": "#F06A5F", "info": "#6AA8F0", "empty": "#7A869B",
    "danger": "#D9534A", "danger_hover": "#E66A61", "drop": "#162236",
}
THEMES = {"light": LIGHT, "dark": DARK}
FONT_FAMILY = "Noto Sans Arabic"

_current = dict(LIGHT)
_current_name = "light"


def color(key):
    """لون من الوضع الحالي (يُستخدم داخل الصفحات للنصوص الملونة ومؤشرات الحالة)."""
    return _current[key]


def current_name():
    return _current_name


def _base_dir():
    return getattr(sys, "_MEIPASS", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


FONT_FILES = ("NotoSansArabic-Regular.ttf", "NotoSansArabic-Bold.ttf")
font_report = {}          # تشخيص التحميل (يظهر في الفحص الذاتي)


def font_dirs():
    """أماكن البحث عن الخط المرفق: بجانب الحزمة، ومجلد PyInstaller الداخلي، وبجانب ملف exe."""
    here = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts")
    dirs = [here, os.path.join(_base_dir(), "ui", "fonts")]
    if getattr(sys, "frozen", False):
        exe_dir = os.path.dirname(sys.executable)
        dirs += [os.path.join(exe_dir, "_internal", "ui", "fonts"), os.path.join(exe_dir, "ui", "fonts")]
    seen, out = set(), []
    for d in dirs:
        if d not in seen:
            seen.add(d)
            out.append(d)
    return out


def load_fonts():
    """يسجّل الخط العربي المرفق؛ يعيد اسم العائلة المتاحة (أو خط النظام إن تعذر)."""
    loaded = False
    font_report.clear()
    for name in FONT_FILES:
        for d in font_dirs():
            p = os.path.join(d, name)
            if not os.path.exists(p):
                continue
            fid = QFontDatabase.addApplicationFont(p)
            if fid < 0:                       # بعض منصات Qt لا تقبل المسار: نحمّل من الذاكرة
                with open(p, "rb") as f:
                    fid = QFontDatabase.addApplicationFontFromData(QByteArray(f.read()))
            fams = QFontDatabase.applicationFontFamilies(fid) if fid >= 0 else []
            font_report[name] = {"path": p, "id": fid, "families": list(fams)}
            if FONT_FAMILY in fams:
                loaded = True
                break
        else:
            font_report.setdefault(name, {"searched": font_dirs()})
    if loaded:
        return FONT_FAMILY
    return "Segoe UI" if sys.platform == "win32" else "Sans Serif"


DISPLAY_FAMILY = "Amiri"
DISPLAY_FILE = "Amiri-Bold.ttf"


def load_display_font(fallback):
    """خط العناوين الرسمي (Amiri — OFL، انظر ui/fonts/Amiri-OFL.txt)؛ يعيد fallback إن تعذر تحميله."""
    for d in font_dirs():
        p = os.path.join(d, DISPLAY_FILE)
        if not os.path.exists(p):
            continue
        with open(p, "rb") as f:
            fid = QFontDatabase.addApplicationFontFromData(QByteArray(f.read()))
        fams = QFontDatabase.applicationFontFamilies(fid) if fid >= 0 else []
        font_report[DISPLAY_FILE] = {"path": p, "id": fid, "families": list(fams)}
        if fams:
            return fams[0]
    return fallback


def build_qss(p):
    return f"""
QWidget {{ background:{p['bg']}; color:{p['text']}; font-size:14px; }}
QMainWindow, QDialog {{ background:{p['bg']}; }}
QToolTip {{ background:{p['surface']}; color:{p['text']}; border:1px solid {p['border']};
            padding:6px; border-radius:6px; }}

/* الشريط الجانبي */
#SideBar {{ background:{p['sidebar']}; }}
#SideBar QWidget {{ background:transparent; }}
#Brand {{ color:#FFFFFF; font-size:19px; font-weight:700; }}
#BrandSub {{ color:{p['sidebar_text']}; font-size:12px; }}
#NavBtn {{ background:transparent; color:{p['sidebar_text']}; text-align:right;
           padding:11px 14px; border:none; border-radius:10px; font-size:14px; font-weight:600; }}
#NavBtn:hover {{ background:{p['sidebar_hover']}; color:#FFFFFF; }}
#NavBtn:checked {{ background:{p['sidebar_active']}; color:{p['sidebar_active_text']}; }}
#SideFoot {{ color:{p['sidebar_text']}; font-size:11px; }}
#ThemeBtn {{ background:{p['sidebar_hover']}; color:{p['sidebar_text']}; border:none;
             border-radius:10px; padding:8px 12px; }}
#ThemeBtn:hover {{ color:#FFFFFF; }}

/* العناوين والبطاقات */
#PageTitle {{ font-size:24px; font-weight:700; color:{p['text']}; background:transparent; }}
#PageSubtitle {{ font-size:13px; color:{p['muted']}; background:transparent; }}
#Card {{ background:{p['surface']}; border:1px solid {p['border']}; border-radius:14px; }}
#Card QLabel, #Card QCheckBox, #Card QRadioButton {{ background:transparent; }}
#Card QWidget#Plain {{ background:transparent; }}
#SectionTitle {{ font-size:15px; font-weight:700; background:transparent; }}
#Muted {{ color:{p['muted']}; font-size:12px; background:transparent; }}
QLabel[role="field"] {{ color:{p['muted']}; font-weight:600; background:transparent; }}
#StatValue {{ font-size:28px; font-weight:700; color:{p['text']}; background:transparent; }}
#StatLabel {{ font-size:12px; color:{p['muted']}; background:transparent; }}
#Badge {{ background:{p['surface2']}; border:1px solid {p['border']}; border-radius:9px;
          padding:2px 8px; font-size:12px; color:{p['muted']}; }}

/* منطقة الإفلات */
#DropZone {{ background:{p['drop']}; border:2px dashed {p['border']}; border-radius:14px; }}
#DropZone[hover="true"] {{ border-color:{p['primary']}; }}
#DropZone QLabel {{ background:transparent; }}

/* الحقول */
QLineEdit, QTextEdit, QPlainTextEdit, QComboBox, QDateEdit, QSpinBox {{
    background:{p['input']}; color:{p['text']}; border:1px solid {p['border']};
    border-radius:8px; padding:6px 10px; selection-background-color:{p['selection']};
    selection-color:{p['text']}; }}
QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QDateEdit:focus,
QSpinBox:focus {{ border:1px solid {p['primary']}; }}
QComboBox QAbstractItemView {{ background:{p['surface']}; color:{p['text']};
    selection-background-color:{p['selection']}; selection-color:{p['text']}; }}
QComboBox::drop-down, QDateEdit::drop-down {{ border:none; width:22px; }}

/* الأزرار */
QPushButton {{ background:{p['surface']}; color:{p['text']}; border:1px solid {p['border']};
               border-radius:9px; padding:8px 16px; font-weight:600; }}
QPushButton:hover {{ border-color:{p['primary']}; }}
QPushButton:disabled {{ color:{p['muted']}; background:{p['surface2']}; }}
QPushButton#PrimaryBtn {{ background:{p['primary']}; color:{p['primary_text']}; border:none; }}
QPushButton#PrimaryBtn:hover {{ background:{p['primary_hover']}; }}
QPushButton#PrimaryBtn:disabled {{ background:{p['border']}; color:{p['muted']}; }}
QPushButton#DangerBtn {{ background:transparent; color:{p['danger']}; border:1px solid {p['danger']}; }}
QPushButton#DangerBtn:hover {{ background:{p['danger']}; color:#FFFFFF; }}
QPushButton#LinkBtn {{ background:transparent; border:none; color:{p['primary']}; padding:4px; }}
QToolButton {{ background:transparent; border:none; }}

/* الجداول والقوائم */
QTableWidget, QListWidget {{ background:{p['surface']}; alternate-background-color:{p['surface2']};
    border:1px solid {p['border']}; border-radius:10px; gridline-color:{p['border']};
    selection-background-color:{p['selection']}; selection-color:{p['text']}; }}
QTableWidget::item {{ padding:6px; }}
QHeaderView::section {{ background:{p['surface2']}; color:{p['muted']}; border:none;
    border-bottom:1px solid {p['border']}; padding:8px; font-weight:700; }}
QTableCornerButton::section {{ background:{p['surface2']}; border:none; }}

QTabWidget::pane {{ border:1px solid {p['border']}; border-radius:10px; background:{p['surface']};
                    top:-1px; }}
QTabBar::tab {{ background:transparent; color:{p['muted']}; padding:8px 16px; border:none;
                border-bottom:2px solid transparent; font-weight:600; }}
QTabBar::tab:selected {{ color:{p['primary']}; border-bottom:2px solid {p['primary']}; }}

QProgressBar {{ background:{p['surface2']}; border:1px solid {p['border']}; border-radius:8px;
                text-align:center; color:{p['text']}; min-height:18px; }}
QProgressBar::chunk {{ background:{p['primary']}; border-radius:7px; }}

QScrollArea {{ background:transparent; border:none; }}
QScrollArea > QWidget > QWidget {{ background:transparent; }}
QScrollBar:vertical {{ background:transparent; width:10px; margin:2px; }}
QScrollBar::handle:vertical {{ background:{p['border']}; border-radius:4px; min-height:30px; }}
QScrollBar:horizontal {{ background:transparent; height:10px; margin:2px; }}
QScrollBar::handle:horizontal {{ background:{p['border']}; border-radius:4px; min-width:30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width:0; height:0; }}
QSplitter::handle {{ background:transparent; width:8px; }}
QStatusBar {{ background:{p['surface']}; color:{p['muted']}; border-top:1px solid {p['border']}; }}
QCheckBox, QRadioButton {{ background:transparent; spacing:8px; }}
QCheckBox::indicator, QRadioButton::indicator {{ width:16px; height:16px; background:{p['input']};
    border:1.5px solid {p['muted']}; }}
QCheckBox::indicator {{ border-radius:4px; }}
QRadioButton::indicator {{ border-radius:9px; }}
QCheckBox::indicator:checked, QRadioButton::indicator:checked {{ background:{p['primary']};
    border-color:{p['primary']}; }}
QCheckBox::indicator:hover, QRadioButton::indicator:hover {{ border-color:{p['primary']}; }}
#TabPage, #TabPage QLabel, #TabPage QScrollArea, #TabPage QScrollArea > QWidget {{
    background:{p['surface']}; }}
#TabPage QSpinBox {{ background:{p['input']}; }}
QMessageBox QLabel {{ background:transparent; }}
"""


def apply_theme(app, name="light"):
    """يطبق الوضع (light/dark) على التطبيق كاملاً."""
    global _current_name
    name = name if name in THEMES else "light"
    _current.clear()
    _current.update(THEMES[name])
    _current_name = name
    app.setStyleSheet(build_qss(_current))


def setup_app(app, theme="light"):
    app.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
    family = load_fonts()
    f = QFont(family, 10)
    f.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    app.setFont(f)
    apply_theme(app, theme)


# ---------------------------------------------------------------- الأيقونات (خطّية، 24×24)
_ICONS = {
    "home": '<path d="M3 10.5 12 3l9 7.5V20a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z"/>',
    "scan": '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/>'
            '<path d="M14 2v6h6"/><circle cx="11.5" cy="14.5" r="2.5"/><path d="m13.3 16.3 1.9 1.9"/>',
    "add": '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/>'
           '<path d="M14 2v6h6"/><path d="M12 12v6M9 15h6"/>',
    "archive": '<rect x="2" y="3" width="20" height="5" rx="1"/>'
               '<path d="M4 8v11a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8"/><path d="M10 12h4"/>',
    "backup": '<ellipse cx="12" cy="5" rx="9" ry="3"/><path d="M3 5v14c0 1.7 4 3 9 3s9-1.3 9-3V5"/>'
              '<path d="M3 12c0 1.7 4 3 9 3s9-1.3 9-3"/>',
    "settings": '<path d="M4 6h9M17 6h3M4 12h3M11 12h9M4 18h11M19 18h1"/>'
                '<circle cx="15" cy="6" r="2"/><circle cx="9" cy="12" r="2"/><circle cx="17" cy="18" r="2"/>',
    "moon": '<path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9z"/>',
    "sun": '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4'
           'M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
    "upload": '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><path d="m17 8-5-5-5 5M12 3v12"/>',
    "compare": '<path d="M8 3v18M16 3v18"/><path d="m4 7 4-4 4 4M12 17l4 4 4-4"/>',
}


def icon(name, color_hex=None, size=20):
    body = _ICONS[name]
    c = color_hex or _current["text"]
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" '
           f'fill="none" stroke="{c}" stroke-width="1.8" stroke-linecap="round" '
           f'stroke-linejoin="round">{body}</svg>')
    renderer = QSvgRenderer(QByteArray(svg.encode()))
    ic = QIcon()
    for scale in (1, 2):
        pm = QPixmap(QSize(size * scale, size * scale))
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        renderer.render(p)
        p.end()
        pm.setDevicePixelRatio(scale)
        ic.addPixmap(pm)
    return ic
