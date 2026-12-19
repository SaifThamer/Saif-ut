# -*- coding: utf-8 -*-
"""عناصر مشتركة للواجهة: بطاقة، رأس صفحة، بطاقة إحصاء، منطقة سحب وإفلات الملفات."""

import os

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from ui import theme

SUPPORTED_EXT = (".pdf", ".jpg", ".jpeg", ".png", ".tif", ".tiff")


def card(layout_cls=QVBoxLayout, margins=(20, 16, 20, 16), spacing=10):
    """بطاقة بيضاء بحواف دائرية؛ تعيد (البطاقة، تخطيطها)."""
    f = QFrame()
    f.setObjectName("Card")
    lay = layout_cls(f)
    lay.setContentsMargins(*margins)
    lay.setSpacing(spacing)
    return f, lay


def label(text, name=None, wrap=False):
    lab = QLabel(text)
    if name:
        lab.setObjectName(name)
    lab.setWordWrap(wrap)
    return lab


class PageHeader(QWidget):
    def __init__(self, title, subtitle="", right=None):
        super().__init__()
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 6)
        col = QVBoxLayout()
        col.setSpacing(2)
        self.title = label(title, "PageTitle")
        col.addWidget(self.title)
        self.subtitle = label(subtitle, "PageSubtitle", wrap=True)
        self.subtitle.setVisible(bool(subtitle))
        col.addWidget(self.subtitle)
        lay.addLayout(col, 1)
        if right is not None:
            lay.addWidget(right, 0, Qt.AlignmentFlag.AlignTop)


def page_layout(widget):
    lay = QVBoxLayout(widget)
    lay.setContentsMargins(28, 22, 28, 18)
    lay.setSpacing(14)
    return lay


class StatTile(QFrame):
    def __init__(self, caption, value="0", hint=""):
        super().__init__()
        self.setObjectName("Card")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 14, 18, 14)
        lay.setSpacing(2)
        self.caption = label(caption, "StatLabel")
        self.value = label(value, "StatValue")
        self.hint = label(hint, "Muted")
        lay.addWidget(self.caption)
        lay.addWidget(self.value)
        lay.addWidget(self.hint)

    def set(self, value, hint=None):
        self.value.setText(str(value))
        if hint is not None:
            self.hint.setText(hint)


def folder_documents(folder):
    """ملفات الكتب المدعومة داخل مجلد (دون المجلدات الفرعية)، مرتبة بالاسم."""
    try:
        names = sorted(os.listdir(folder))
    except OSError:
        return []
    return [os.path.normpath(os.path.join(folder, n)) for n in names
            if n.lower().endswith(SUPPORTED_EXT) and os.path.isfile(os.path.join(folder, n))]


def dropped_files(mime):
    """كل الملفات المدعومة في بيانات السحب؛ المجلد المُفلت يُستبدل بملفاته."""
    out = []
    if not mime.hasUrls():
        return out
    for url in mime.urls():
        p = url.toLocalFile()
        if not p:
            continue
        if os.path.isdir(p):
            out.extend(folder_documents(p))
        elif os.path.isfile(p) and p.lower().endswith(SUPPORTED_EXT):
            out.append(os.path.normpath(p))          # فواصل المسار الأصلية للنظام (\ في ويندوز)
    return out


def dropped_file(mime):
    """أول ملف مدعوم في بيانات السحب (أو None)."""
    files = dropped_files(mime)
    return files[0] if files else None


class DropZone(QFrame):
    """منطقة «اسحب الكتاب هنا» — تُصدر file_dropped عند إفلات ملف مدعوم، و clicked عند النقر."""
    file_dropped = Signal(str)
    files_dropped = Signal(list)
    clicked = Signal()

    def __init__(self, title="اسحب الكتاب وأفلته هنا", hint="PDF أو صورة (JPG / PNG / TIFF)",
                 compact=False):
        super().__init__()
        self.setObjectName("DropZone")
        self.setAcceptDrops(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        lay = QHBoxLayout(self) if compact else QVBoxLayout(self)
        lay.setContentsMargins(18, 12 if compact else 22, 18, 12 if compact else 22)
        lay.setSpacing(10 if compact else 6)
        self.icon_label = QLabel()
        self.icon_label.setPixmap(theme.icon("upload", theme.color("primary"),
                                             22 if compact else 34).pixmap(22 if compact else 34))
        self.title = label(title, "SectionTitle")
        self.hint = label(hint, "Muted")
        center = Qt.AlignmentFlag.AlignCenter
        if compact:
            lay.addWidget(self.icon_label)
            lay.addWidget(self.title)
            lay.addWidget(self.hint, 1)
        else:
            for w in (self.icon_label, self.title, self.hint):
                lay.addWidget(w, 0, center)
        self.setMinimumHeight(56 if compact else 150)

    def _hover(self, on):
        self.setProperty("hover", "true" if on else "false")
        self.style().unpolish(self)
        self.style().polish(self)

    def dragEnterEvent(self, e):
        if dropped_file(e.mimeData()):
            e.acceptProposedAction()
            self._hover(True)
        else:
            e.ignore()

    def dragLeaveEvent(self, e):
        self._hover(False)

    def dropEvent(self, e):
        self._hover(False)
        files = dropped_files(e.mimeData())
        if files:
            e.acceptProposedAction()
            self.files_dropped.emit(files)
            self.file_dropped.emit(files[0])

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mouseReleaseEvent(e)
