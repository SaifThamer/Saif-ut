# -*- coding: utf-8 -*-
"""
صفحة «القراءة الذكية للكتب» — تعمل محلياً بالكامل.

التدفق: اختيار ملف ← قراءة/OCR ← استخراج بالنموذج المحلي ← تحقق ← عرض للمراجعة
← حفظ فقط بعد تأكيد المستخدم. لا يُحفظ أي شيء تلقائياً.

بجانب كل حقل مؤشر حالة:
  ✔ أخضر  — القيمة موجودة حرفياً في المستند ولا ملاحظات عليها
  ⚠ برتقالي — تحتاج مراجعة (السبب في التلميح وفي لوحة التفاصيل)
  ✖ أحمر  — غير موجودة في النص / غير صالحة
  — رمادي — لا قيمة
  ⓘ أزرق — قيمة مستنتجة (نوع المستند، الملخص) لا يمكن التحقق منها آلياً: راجعها
النقر على المؤشر يظلل سطر المصدر في معاينة الصفحة.
"""

import os
import re
import threading

from PySide6.QtCore import QRectF, Qt, QThread, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFrame, QGridLayout,
    QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox,
    QPlainTextEdit, QProgressBar, QPushButton, QScrollArea, QSpinBox, QSplitter,
    QTabWidget, QTextEdit, QToolButton, QVBoxLayout, QWidget,
)

from archive_ai import pipeline, store
from archive_ai.dates import parse_date
from archive_ai.schema import KIND_LABELS_AR, PRIORITY_LABELS_AR
from ui import theme
from ui.widgets import DropZone, PageHeader, card, dropped_file, page_layout

FILE_FILTER = "مستندات (*.pdf *.jpg *.jpeg *.png *.tif *.tiff)"
MATCH_LABELS = {"exact": "مطابق حرفياً", "normalized": "مطابق بعد التطبيع",
                "approximate": "مشابه تقريبياً"}
METHOD_LABELS = {"text_layer": "طبقة نص PDF", "ocr": "قراءة ضوئية OCR", "failed": "فشلت"}
STAGE_LABELS = {"hash": "البصمة", "read": "القراءة", "llm": "الاستخراج", "validate": "التحقق",
                "done": "اكتمل"}
SEVERE = {"not_in_text", "bad_date", "future_date", "unreadable_chars", "same_sender_recipient"}

# رمز كل حالة ومفتاح لونها في الوضع الحالي (فاتح/داكن)
STATUS_STYLE = {"ok": ("✔", "ok"), "warn": ("⚠", "warn"), "bad": ("✖", "bad"),
                "empty": ("—", "empty"), "inferred": ("ⓘ", "info")}


# ======================================================================
def _sender_type(sender, types):
    """نوع الجهة من أول كلمة جهة في اسم المرسل: «الهيأة العامة…» ← «هيئة» (توحيد ال/أ/ئ/ة)."""
    def norm(w):
        w = re.sub(r"^ال", "", w)
        return w.replace("أ", "ئ").replace("ه", "ة") if w.endswith("ه") else w.replace("أ", "ئ")
    for word in (sender or "").split()[:6]:
        for t in types:
            if norm(word) == norm(t):
                return t
    return None


class AnalyzeWorker(QThread):
    progress = Signal(str, int, int, str)
    finished_ok = Signal(object)
    failed = Signal(str)

    def __init__(self, path, settings, existing):
        super().__init__()
        self.path, self.settings, self.existing = path, settings, existing
        self.cancel_event = threading.Event()

    def run(self):
        try:
            res = pipeline.analyze(self.path, self.settings, self.existing,
                                   progress=lambda *a: self.progress.emit(*a),
                                   cancel_event=self.cancel_event)
            self.finished_ok.emit(res)
        except InterruptedError:
            self.failed.emit("أُلغيت المعالجة بطلب المستخدم.")
        except Exception as e:                          # نعرض الخطأ ولا نُسقط البرنامج
            self.failed.emit(f"تعذرت معالجة الملف: {e}")


# ======================================================================
class PagePreview(QWidget):
    """معاينة صفحات الملف الأصلي مع تظليل سطر المصدر."""

    def __init__(self):
        super().__init__()
        self.path = None
        self.page_count = 0
        self.frames = {}              # page_no → (w, h) إطار إحداثيات الأسطر
        self.highlight = None         # (page_no, bbox)
        self._cache = {}
        self.setObjectName("TabPage")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        row = QHBoxLayout()
        row.addWidget(QLabel("الصفحة"))
        self.page_spin = QSpinBox()
        self.page_spin.setMinimum(1)
        self.page_spin.valueChanged.connect(lambda _: self._render())
        row.addWidget(self.page_spin)
        self.count_label = QLabel("")
        row.addWidget(self.count_label)
        row.addStretch()
        lay.addLayout(row)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(False)
        self.scroll.setAlignment(Qt.AlignCenter)
        self.image = QLabel("لا يوجد ملف")
        self.image.setAlignment(Qt.AlignCenter)
        self.scroll.setWidget(self.image)
        lay.addWidget(self.scroll, 1)

    def load(self, path, page_count, frames):
        self.path, self.page_count, self.frames = path, max(page_count, 1), frames
        self._cache.clear()
        self.highlight = None
        self.page_spin.blockSignals(True)
        self.page_spin.setMaximum(self.page_count)
        self.page_spin.setValue(1)
        self.page_spin.blockSignals(False)
        self.count_label.setText(f"من {self.page_count}")
        self._render()

    def clear(self):
        self.path = None
        self._cache.clear()
        self.image.setPixmap(QPixmap())
        self.image.setText("لا يوجد ملف")
        self.image.adjustSize()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._render()

    def show_source(self, page_no, bbox):
        self.highlight = (page_no, bbox)
        if self.page_spin.value() != page_no:
            self.page_spin.setValue(page_no)
        else:
            self._render()

    def _page_pixmap(self, page_no):
        if page_no in self._cache:
            return self._cache[page_no]
        pm = None
        try:
            if self.path.lower().endswith(".pdf"):
                import pymupdf
                with pymupdf.open(self.path) as d:
                    pix = d[page_no - 1].get_pixmap(dpi=110)
                    img = QImage(pix.samples, pix.width, pix.height, pix.stride,
                                 QImage.Format_RGB888 if pix.n == 3 else QImage.Format_RGBA8888)
                    pm = QPixmap.fromImage(img.copy())
            else:
                from PIL import Image
                with Image.open(self.path) as im:
                    im.seek(page_no - 1)
                    im = im.convert("RGB")
                    im.thumbnail((1100, 1500))
                    data = im.tobytes("raw", "RGB")
                    img = QImage(data, im.width, im.height, im.width * 3, QImage.Format_RGB888)
                    pm = QPixmap.fromImage(img.copy())
        except Exception as e:
            self.image.setText(f"تعذر عرض الصفحة: {e}")
        self._cache[page_no] = pm
        return pm

    def _render(self):
        if not self.path:
            return
        page_no = self.page_spin.value()
        pm = self._page_pixmap(page_no)
        if pm is None:
            return
        avail = max(200, self.scroll.viewport().width() - 4)
        pm = pm.scaledToWidth(avail, Qt.SmoothTransformation) if pm.width() > avail else pm.copy()
        if self.highlight and self.highlight[0] == page_no and self.highlight[1] \
                and self.frames.get(page_no):
            fw, fh = self.frames[page_no]
            x0, y0, x1, y1 = self.highlight[1]
            sx, sy = pm.width() / fw, pm.height() / fh
            p = QPainter(pm)
            accent = QColor(theme.color("accent"))
            p.setPen(QPen(accent, 3))
            accent.setAlpha(60)
            p.setBrush(accent)
            p.drawRect(QRectF(x0 * sx - 4, y0 * sy - 3, (x1 - x0) * sx + 8, (y1 - y0) * sy + 6))
            p.end()
            self.scroll.ensureVisible(int(x0 * sx), int(y0 * sy), 50, 120)
        self.image.setPixmap(pm)
        self.image.resize(pm.size())


# ======================================================================
class FieldRow:
    """سطر حقل: محرر + مؤشر حالة + زر اعتماد المقترح."""

    def __init__(self, page, key, label, editor):
        self.page, self.key, self.editor = page, key, editor
        self.review = None
        self.label = QLabel(label)
        self.label.setProperty("role", "field")
        self.status = QToolButton()
        self.status.setAutoRaise(True)
        self.status.setCursor(Qt.PointingHandCursor)
        self.status.clicked.connect(self.show_details)
        self.suggest_btn = QPushButton("")
        self.suggest_btn.setObjectName("LinkBtn")
        self.suggest_btn.setVisible(False)
        self.suggest_btn.clicked.connect(self.apply_suggestion)
        self.set_status("empty", "")

    def set_status(self, kind, tip):
        sym, color_key = STATUS_STYLE[kind]
        self.status.setText(sym)
        self.status.setStyleSheet(f"color:{theme.color(color_key)}; font-size:18px; font-weight:bold;"
                                  "background:transparent; border:none;")
        self.status.setToolTip(tip)
        self.kind = kind

    def set_review(self, fr):
        self.review = fr
        if fr is None:
            self.set_status("empty", "")
            self.suggest_btn.setVisible(False)
            return
        lines = list(fr.messages)
        if fr.source:
            s = fr.source
            loc = f"المصدر: صفحة {s.page_no}، سطر {s.line_no} — {METHOD_LABELS.get(s.method, s.method)}، " \
                  f"{MATCH_LABELS.get(s.match, s.match)}"
            if s.ocr_confidence is not None:
                loc += f"، ثقة OCR للسطر {s.ocr_confidence:.0%}"
            lines.append(loc)
        empty = fr.value in (None, "", [])
        if empty and not fr.flags:
            kind = "empty"
        elif fr.inferred and not fr.flags:
            kind = "inferred"
        elif set(fr.flags) & SEVERE:
            kind = "bad"
        elif fr.flags:
            kind = "warn"
        else:
            kind = "ok"
        self.set_status(kind, "\n".join(lines) or "لا ملاحظات")
        if fr.suggestion:
            shown = PRIORITY_LABELS_AR.get(fr.suggestion, fr.suggestion) \
                if self.key == "priority" else fr.suggestion
            self.suggest_btn.setText(f"اعتماد: {shown}")
            self.suggest_btn.setVisible(True)
        else:
            self.suggest_btn.setVisible(False)

    def apply_suggestion(self):
        if self.review and self.review.suggestion:
            self.page.set_editor_value(self.key, self.review.suggestion)
            self.suggest_btn.setVisible(False)

    def show_details(self):
        self.page.show_field_details(self.key)


# ======================================================================
class ConfirmReviewDialog(QDialog):
    def __init__(self, pending, duplicates, parent=None):
        super().__init__(parent)
        self.setWindowTitle("تأكيد الحفظ")
        self.setLayoutDirection(Qt.RightToLeft)
        self.setMinimumWidth(480)
        lay = QVBoxLayout(self)
        if pending:
            t = QLabel("الحقول التالية ما زالت عليها ملاحظات:")
            t.setStyleSheet(f"font-weight:bold; color:{theme.color('warn')};")
            lay.addWidget(t)
            lst = QListWidget()
            for name, msg in pending:
                lst.addItem(f"{name}: {msg}")
            lst.setMaximumHeight(160)
            lay.addWidget(lst)
        if duplicates:
            d = QLabel("⚠ يوجد تشابه مع سجلات مؤرشفة: " +
                       "، ".join(f"#{m.record_id} ({m.message})" for m in duplicates))
            d.setWordWrap(True)
            d.setStyleSheet(f"color:{theme.color('bad')};")
            lay.addWidget(d)
        self.check = QCheckBox("راجعتُ جميع الحقول وأؤكد صحة البيانات قبل الحفظ")
        lay.addWidget(self.check)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("حفظ")
        bb.button(QDialogButtonBox.Cancel).setText("رجوع")
        self.ok_btn = bb.button(QDialogButtonBox.Ok)
        self.ok_btn.setEnabled(False)
        self.check.toggled.connect(self.ok_btn.setEnabled)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)


# ======================================================================
class SmartReaderPage(QWidget):
    def __init__(self, db, load_config, sender_types, on_saved=None):
        super().__init__()
        self.db = db
        self.load_config = load_config
        self.sender_types = sender_types
        self.on_saved = on_saved
        self.result = None
        self.worker = None
        self.rows = {}
        self._build_ui()

    # ------------------------------------------------------------ البناء
    def _build_ui(self):
        self.setAcceptDrops(True)                 # إفلات ملف في أي مكان من الصفحة
        root = page_layout(self)
        self.engine_label = QLabel("")
        self.engine_label.setObjectName("Badge")
        root.addWidget(PageHeader(
            "القراءة الذكية للكتب",
            "يقرأ الكتاب ويستخرج بياناته على هذا الجهاز فقط — لا يُرسل أي ملف أو نص إلى الإنترنت. "
            "راجع الحقول ثم احفظ.", right=self.engine_label))

        # شريط الأوامر: منطقة إفلات مدمجة + الأزرار + التقدم
        bar, bl = card(QHBoxLayout, (14, 10, 14, 10))
        self.drop = DropZone("اسحب الكتاب هنا أو انقر للاختيار",
                             "PDF أو صورة — يُقرأ محلياً", compact=True)
        self.drop.file_dropped.connect(self.analyze)
        self.drop.clicked.connect(self.choose_file)
        bl.addWidget(self.drop, 1)
        col = QVBoxLayout()
        col.setSpacing(6)
        btn_row = QHBoxLayout()
        self.open_btn = QPushButton("اختيار ملف وقراءته")
        self.open_btn.setObjectName("PrimaryBtn")
        self.open_btn.clicked.connect(self.choose_file)
        btn_row.addWidget(self.open_btn)
        self.cancel_btn = QPushButton("إلغاء")
        self.cancel_btn.setEnabled(False)
        self.cancel_btn.clicked.connect(self.cancel)
        btn_row.addWidget(self.cancel_btn)
        col.addLayout(btn_row)
        self.file_label = QLabel("لم يُختر ملف")
        self.file_label.setObjectName("Muted")
        col.addWidget(self.file_label)
        self.progress = QProgressBar()
        self.progress.setMinimumWidth(240)
        self.progress.setTextVisible(True)
        self.progress.setVisible(False)
        col.addWidget(self.progress)
        bl.addLayout(col)
        root.addWidget(bar)

        split = QSplitter(Qt.Horizontal)
        split.setChildrenCollapsible(False)

        # ----- الحقول (يمين)
        form_card, fl = card(QVBoxLayout, (16, 12, 16, 12))
        self.summary_label = QLabel("")
        self.summary_label.setWordWrap(True)
        fl.addWidget(self.summary_label)
        grid_host = QWidget()
        grid_host.setObjectName("Plain")
        grid = QGridLayout(grid_host)
        grid.setSpacing(6)
        grid.setContentsMargins(0, 0, 0, 0)

        self.e_number = QLineEdit()
        self.e_date = QLineEdit()
        self.e_date.setPlaceholderText("yyyy-mm-dd")
        self.e_date_note = QLabel("")
        self.e_date_note.setObjectName("Muted")
        self.e_sender_type = QComboBox()
        self.e_sender_type.setEditable(True)
        self.e_sender_type.addItems([""] + list(self.sender_types))
        self.e_sender = QLineEdit()
        self.e_recipient = QLineEdit()
        self.e_subject = QLineEdit()
        self.e_kind = QComboBox()
        self.e_kind.addItem("", None)
        for k, v in KIND_LABELS_AR.items():
            self.e_kind.addItem(v, k)
        self.e_priority = QComboBox()
        self.e_priority.addItem("", None)
        for k, v in PRIORITY_LABELS_AR.items():
            self.e_priority.addItem(v, k)
        self.e_department = QLineEdit()
        self.e_attachments = QLineEdit()
        self.e_related = QLineEdit()
        self.e_summary = QTextEdit()
        self.e_summary.setFixedHeight(70)
        self.e_notes = QTextEdit()
        self.e_notes.setFixedHeight(55)

        spec = [
            ("document_number", "رقم الكتاب", self.e_number),
            ("document_date", "تاريخ الكتاب", self.e_date),
            ("sender_type", "نوع الجهة المرسلة", self.e_sender_type),
            ("sender", "الجهة المرسلة", self.e_sender),
            ("recipient", "الجهة المستلمة", self.e_recipient),
            ("subject", "الموضوع", self.e_subject),
            ("document_kind", "نوع المستند", self.e_kind),
            ("priority", "الأولوية / السرية", self.e_priority),
            ("department", "القسم المختص", self.e_department),
            ("attachments", "المرفقات", self.e_attachments),
            ("related_documents", "الكتب المشار إليها", self.e_related),
            ("summary", "الملخص", self.e_summary),
            ("notes", "الملاحظات", self.e_notes),
        ]
        for r, (key, label, editor) in enumerate(spec):
            row = FieldRow(self, key, label, editor)
            self.rows[key] = row
            grid.addWidget(row.label, r * 2, 0, Qt.AlignTop)
            grid.addWidget(editor, r * 2, 1)
            grid.addWidget(row.status, r * 2, 2, Qt.AlignTop)
            grid.addWidget(row.suggest_btn, r * 2 + 1, 1)
            if key in ("sender_type", "notes"):
                row.status.setVisible(False)
        grid.addWidget(self.e_date_note, 3, 1)
        grid.setColumnStretch(1, 1)
        fs = QScrollArea()
        fs.setWidgetResizable(True)
        fs.setFrameShape(QFrame.NoFrame)
        fs.setWidget(grid_host)
        fl.addWidget(fs, 1)
        split.addWidget(form_card)

        # ----- المعاينة والنص والتفاصيل (يسار)
        self.tabs = QTabWidget()
        self.preview = PagePreview()
        self.tabs.addTab(self.preview, "الصفحة الأصلية")
        self.text_view = QPlainTextEdit()
        self.text_view.setReadOnly(True)
        self.tabs.addTab(self.text_view, "النص المقروء")
        self.details = QListWidget()
        self.details.setWordWrap(True)
        self.tabs.addTab(self.details, "الملاحظات والتكرار")
        split.addWidget(self.tabs)
        split.setStretchFactor(0, 1)
        split.setStretchFactor(1, 1)
        split.setSizes([600, 600])
        root.addWidget(split, 1)

        btns = QHBoxLayout()
        btns.addStretch()
        self.clear_btn = QPushButton("تفريغ")
        self.clear_btn.clicked.connect(self.clear)
        self.save_btn = QPushButton("مراجعة وحفظ في الأرشيف")
        self.save_btn.setObjectName("PrimaryBtn")
        self.save_btn.setEnabled(False)
        self.save_btn.clicked.connect(self.save)
        btns.addWidget(self.clear_btn)
        btns.addWidget(self.save_btn)
        root.addLayout(btns)

    # ------------------------------------------------------------ حالة المحركات
    def settings(self):
        return pipeline.EngineSettings.from_config(self.load_config())

    def refresh_engine_status(self):
        s = self.settings()
        win_ok = False
        if s.ocr_engine in ("windows", "auto") and os.name == "nt":
            try:
                from archive_ai.win_ocr import WindowsOcrEngine
                win_ok = WindowsOcrEngine().is_available()
            except Exception:
                win_ok = False
        if win_ok:
            parts = [("قارئ ويندوز", True)]
        else:
            cmd, tessdata = pipeline.find_tesseract(s)
            parts = [("Tesseract", bool(cmd) and os.path.exists(cmd))]
        parts.append(("الاستخراج السريع", True))
        if s.use_llm:
            from archive_ai.llm import OllamaClient
            try:
                client = OllamaClient(s.ollama_url)
                llm_ok = client.is_available() and pipeline._model_present(client, s.model)
            except Exception:
                llm_ok = False
            parts.append((f"النموذج {s.model}", llm_ok))
        self.engine_label.setText("&nbsp;&nbsp;".join(
            f"<span style='color:{theme.color('ok' if ok else 'bad')}; font-size:15px'>●</span> {n}"
            for n, ok in parts))
        self.engine_label.setToolTip("الحالة الحالية للمحركات المحلية. الاستخراج السريع بالقواعد يعمل "
                                     "دائماً؛ النموذج اللغوي تحسين اختياري من الإعدادات.")

    def dragEnterEvent(self, e):
        if dropped_file(e.mimeData()) and not (self.worker and self.worker.isRunning()):
            e.acceptProposedAction()

    def dropEvent(self, e):
        p = dropped_file(e.mimeData())
        if p:
            e.acceptProposedAction()
            self.analyze(p)

    def showEvent(self, e):
        super().showEvent(e)
        self.refresh_engine_status()

    # ------------------------------------------------------------ المعالجة
    def choose_file(self):
        path, _ = QFileDialog.getOpenFileName(self, "اختيار كتاب", "", FILE_FILTER)
        if path:
            self.analyze(path)

    def analyze(self, path):
        if self.worker and self.worker.isRunning():
            return
        self.clear()
        self.file_label.setText(os.path.basename(path))
        try:
            existing = store.existing_records(self.db.db_path)
        except Exception:
            existing = []
        self.worker = AnalyzeWorker(path, self.settings(), existing)
        self.worker.progress.connect(self._on_progress)
        self.worker.finished_ok.connect(self._on_done)
        self.worker.failed.connect(self._on_failed)
        self.open_btn.setEnabled(False)
        self.cancel_btn.setEnabled(True)
        self.progress.setVisible(True)
        self.progress.setRange(0, 0)
        self.worker.start()

    def cancel(self):
        if self.worker:
            self.worker.cancel_event.set()
            self.cancel_btn.setEnabled(False)
            self.progress.setFormat("جارٍ الإلغاء…")

    def _on_progress(self, stage, cur, total, msg):
        if stage == "read" and total:
            self.progress.setRange(0, total)
            self.progress.setValue(cur)
        else:
            self.progress.setRange(0, 0)
        self.progress.setFormat(msg)
        self.progress.setToolTip(msg)
        self.file_label.setToolTip(msg)

    def _finish_run(self):
        self.open_btn.setEnabled(True)
        self.cancel_btn.setEnabled(False)
        self.progress.setVisible(False)

    def _on_failed(self, msg):
        self._finish_run()
        QMessageBox.warning(self, "تعذرت القراءة", msg)

    def _on_done(self, res):
        self._finish_run()
        self.result = res
        rv, doc = res.review, res.doc
        f = rv.fields

        def txt(k):
            v = f[k].value if k in f else None
            return v or ""

        self.e_number.setText(txt("document_number"))
        d = f["document_date"]
        self.e_date.setText(d.normalized or (d.value or ""))
        self.e_date_note.setText(f"كما ورد في الكتاب: {d.value}" if d.value else "")
        self.e_sender.setText(txt("sender"))
        self.e_recipient.setText(txt("recipient"))
        self.e_subject.setText(txt("subject"))
        self.e_department.setText(txt("department"))
        self.e_attachments.setText(txt("attachments"))
        self.e_related.setText("؛ ".join(f["related_documents"].value or []))
        self.e_summary.setPlainText(txt("summary"))
        kind = rv.document_type
        self.e_kind.setCurrentIndex(max(0, self.e_kind.findData(kind)))
        self.e_priority.setCurrentIndex(max(0, self.e_priority.findData(f["priority"].value)))
        self.e_sender_type.setCurrentIndex(0)
        st = _sender_type(txt("sender"), self.sender_types)
        if st:
            self.e_sender_type.setCurrentText(st)

        for key, row in self.rows.items():
            row.set_review(f.get(key))

        self.text_view.setPlainText(doc.text)
        frames = {p.page_no: p.frame_size for p in doc.pages}
        self.preview.load(res.path, doc.page_count, frames)
        self._fill_details()
        methods = sorted({METHOD_LABELS.get(p.method, p.method) for p in doc.pages})
        conf = f"، ثقة OCR {rv.ocr_confidence:.0%}" if rv.ocr_confidence is not None else ""
        model = f"، النموذج {res.outcome.model} ({res.outcome.seconds:.0f} ث)" \
            if res.used_llm and res.outcome else "، استخراج سريع بالقواعد"
        n = rv.review_count
        self.summary_label.setText(
            f"<b>{doc.page_count} صفحة</b> — {'، '.join(methods)}{conf}{model}<br>"
            + (f"<span style='color:{theme.color('warn')}'>{n} حقل يحتاج مراجعة</span>" if n else
               f"<span style='color:{theme.color('ok')}'>لا توجد ملاحظات على الحقول</span>")
            + (f" — <span style='color:{theme.color('bad')}'>تشابه مع {len(rv.duplicates)} سجل مؤرشف</span>"
               if rv.duplicates else ""))
        self.save_btn.setEnabled(True)
        if rv.duplicates and rv.duplicates[0].kind == "same_file":
            self.tabs.setCurrentWidget(self.details)

    def _fill_details(self):
        self.details.clear()
        rv = self.result.review
        for m in rv.duplicates:
            it = QListWidgetItem(f"⚠ تكرار محتمل — سجل #{m.record_id}: {m.message}")
            it.setForeground(QColor(theme.color("bad")))
            self.details.addItem(it)
        for w in rv.warnings:
            self.details.addItem(QListWidgetItem("• " + w))
        for key, row in self.rows.items():
            fr = row.review
            if fr and fr.flags:
                for msg in fr.messages:
                    self.details.addItem(QListWidgetItem(f"{row.label.text()}: {msg}"))
        if self.details.count() == 0:
            self.details.addItem("لا توجد ملاحظات.")

    def show_field_details(self, key):
        row = self.rows[key]
        fr = row.review
        if fr and fr.source:
            self.tabs.setCurrentWidget(self.preview)
            self.preview.show_source(fr.source.page_no, fr.source.bbox)
        elif fr and fr.messages:
            QMessageBox.information(self, row.label.text(), "\n".join(fr.messages))

    def set_editor_value(self, key, value):
        if key == "document_date":
            iso, _ = parse_date(value)
            self.e_date.setText(iso or value)
            self.e_date_note.setText(f"كما ورد في الكتاب: {value}")
        elif key == "document_number":
            self.e_number.setText(value)
        elif key == "priority":
            self.e_priority.setCurrentIndex(max(0, self.e_priority.findData(value)))

    # ------------------------------------------------------------ الحفظ
    def _collect(self):
        def v(w):
            t = w.toPlainText() if isinstance(w, QTextEdit) else w.text()
            return t.strip() or None
        return store.ReviewedRecord(
            letter_number=v(self.e_number), letter_date=v(self.e_date),
            sender_name=v(self.e_sender), sender_type=self.e_sender_type.currentText().strip() or None,
            recipient=v(self.e_recipient), subject=v(self.e_subject), summary=v(self.e_summary),
            document_type=self.e_kind.currentData(), priority=self.e_priority.currentData(),
            department=v(self.e_department), attachments=v(self.e_attachments),
            related_document=v(self.e_related), language=self.result.review.language,
            notes=v(self.e_notes))

    def save(self):
        if not self.result:
            return
        rec = self._collect()
        if rec.letter_date:
            iso, _ = parse_date(rec.letter_date)
            if not iso:
                QMessageBox.warning(self, "تاريخ غير صالح",
                                    "أدخل التاريخ بصيغة yyyy-mm-dd أو اتركه فارغاً.")
                return
            rec.letter_date = iso
        if not (rec.letter_number or rec.subject or rec.sender_name):
            QMessageBox.warning(self, "بيانات ناقصة", "أدخل على الأقل رقم الكتاب أو الموضوع أو الجهة.")
            return
        pending = [(row.label.text(), row.review.messages[0]) for row in self.rows.values()
                   if row.review and row.review.flags and row.kind in ("warn", "bad")]
        dlg = ConfirmReviewDialog(pending, self.result.review.duplicates, self)
        if dlg.exec() != QDialog.Accepted:
            return
        db_path = self.db.db_path
        try:
            if store.schema_version(db_path) < store.SCHEMA_VERSION:
                ok = QMessageBox.question(
                    self, "تحديث قاعدة البيانات",
                    "لأول مرة: ستُضاف أعمدة وجداول جديدة لقاعدة البيانات (دون حذف أو تعديل أي "
                    "بيانات موجودة)، وستُؤخذ نسخة احتياطية كاملة قبل ذلك.\nمتابعة؟")
                if ok != QMessageBox.Yes:
                    return
                backup = store.migrate(db_path)
                if backup:
                    QMessageBox.information(self, "تم", f"حُفظت نسخة احتياطية في:\n{backup}")
            model = self.result.outcome.model if self.result.used_llm and self.result.outcome else None
            new_id = store.save_reviewed(db_path, self.result.path, rec, self.result.doc,
                                         self.result.review, model=model, user_confirmed=True)
        except store.StoreError as e:
            QMessageBox.warning(self, "لم يُحفظ", str(e))
            return
        except Exception as e:
            QMessageBox.critical(self, "خطأ", f"تعذر الحفظ: {e}")
            return
        QMessageBox.information(self, "تم الحفظ", f"حُفظ الكتاب في الأرشيف برقم تسلسلي {new_id}.")
        self.clear()
        if self.on_saved:
            self.on_saved()

    def clear(self):
        self.result = None
        for w in (self.e_number, self.e_date, self.e_sender, self.e_recipient, self.e_subject,
                  self.e_department, self.e_attachments, self.e_related):
            w.clear()
        self.e_summary.clear()
        self.e_notes.clear()
        self.e_date_note.clear()
        self.e_kind.setCurrentIndex(0)
        self.e_priority.setCurrentIndex(0)
        self.e_sender_type.setCurrentIndex(0)
        for row in self.rows.values():
            row.set_review(None)
        self.text_view.clear()
        self.details.clear()
        self.summary_label.clear()
        self.preview.clear()
        self.file_label.setText("لم يُختر ملف")
        self.save_btn.setEnabled(False)
