# -*- coding: utf-8 -*-
"""
صفحة «القراءة الذكية للكتب» — تعمل محلياً بالكامل.

التدفق: اختيار مجلد (أو ملفات) ← تُجلب كل الكتب دفعة واحدة إلى «قائمة الانتظار» دون تكرار
← يُفتح كل كتاب بدوره فيُقرأ وتُملأ حقوله تلقائياً ← مراجعة ← حفظ بعد تأكيد المستخدم ← التالي.
لا يُحفظ أي شيء تلقائياً، ولا يدخل القائمة ملف مكرر (نفس البصمة SHA-256) أو محفوظ سابقاً.

الحقول بالترتيب: وارد/صادر/متفرقة ← رقم الكتاب ← التاريخ ← الجهة (الوزارة ← الدائرة ← القسم ←
الشعبة ← الوحدة) ← إلى ← عنوان الكتاب م/ ← الملاحظات.

بجانب كل حقل مؤشر حالة:
  ✔ أخضر  — القيمة موجودة حرفياً في المستند ولا ملاحظات عليها
  ⚠ برتقالي — تحتاج مراجعة (السبب في التلميح وفي لوحة التفاصيل)
  ✖ أحمر  — غير موجودة في النص / غير صالحة
  — رمادي — لا قيمة
  ⓘ أزرق — قيمة مستنتجة لا يمكن التحقق منها آلياً: راجعها
النقر على المؤشر يظلل سطر المصدر في معاينة الصفحة.
"""

import os
import threading

from PySide6.QtCore import QRectF, Qt, QThread, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QDialog, QDialogButtonBox, QFileDialog, QHBoxLayout, QLabel,
    QListWidget, QListWidgetItem, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton,
    QScrollArea, QSpinBox, QSplitter, QTabWidget, QToolButton, QVBoxLayout, QWidget,
)

from archive_ai import org_units as ou
from archive_ai import pipeline, store
from archive_ai.dates import parse_date
from archive_ai.validate import sha256_file
from ui import theme
from ui.letter_form import LetterForm
from ui.widgets import (
    DropZone, PageHeader, card, dropped_files, folder_documents, label, page_layout,
)

FILE_FILTER = "مستندات (*.pdf *.jpg *.jpeg *.png *.tif *.tiff)"
MATCH_LABELS = {"exact": "مطابق حرفياً", "normalized": "مطابق بعد التطبيع",
                "approximate": "مشابه تقريبياً"}
METHOD_LABELS = {"text_layer": "طبقة نص PDF", "ocr": "قراءة ضوئية OCR", "failed": "فشلت"}
SEVERE = {"not_in_text", "bad_date", "future_date", "unreadable_chars", "same_sender_recipient"}

# رمز كل حالة ومفتاح لونها في الوضع الحالي (فاتح/داكن)
STATUS_STYLE = {"ok": ("✔", "ok"), "warn": ("⚠", "warn"), "bad": ("✖", "bad"),
                "empty": ("—", "empty"), "inferred": ("ⓘ", "info")}

# حالات عناصر قائمة الانتظار
Q_PENDING, Q_CURRENT, Q_SAVED, Q_SKIPPED, Q_FAILED = "pending", "current", "saved", "skipped", "failed"
Q_SYMBOL = {Q_PENDING: "⏳", Q_CURRENT: "▶", Q_SAVED: "✔", Q_SKIPPED: "↷", Q_FAILED: "✖"}
Q_TEXT = {Q_PENDING: "بانتظار الحفظ", Q_CURRENT: "مفتوح الآن", Q_SAVED: "حُفظ",
          Q_SKIPPED: "تُخطّي", Q_FAILED: "تعذرت قراءته"}
DIRECTION_FROM_TYPE = {"incoming_letter": "incoming", "outgoing_letter": "outgoing"}


# ======================================================================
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

    def load(self, path, page_count, frames, rotations=None):
        self.path, self.page_count, self.frames = path, max(page_count, 1), frames
        self.rotations = dict(rotations or {})     # صفحات عُدّلت قبل قراءتها (archive_ai/orient.py)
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
        deg = getattr(self, "rotations", {}).get(page_no, 0)
        if pm is not None and deg:
            from PySide6.QtGui import QTransform
            pm = pm.transformed(QTransform().rotate(deg))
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
class FieldRow:
    """مؤشر حالة حقل + زر اعتماد المقترح (المحرر نفسه في LetterForm)."""

    def __init__(self, page, key, label_widget):
        self.page, self.key, self.label = page, key, label_widget
        self.review = None
        self.extra_tip = ""
        self.kind = "empty"
        self.status = QToolButton()
        self.status.setAutoRaise(True)
        self.status.setCursor(Qt.CursorShape.PointingHandCursor)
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

    def set_review(self, fr, extra_tip="", force_kind=None):
        self.review = fr
        self.extra_tip = extra_tip
        if fr is None:
            self.set_status(force_kind or "empty", extra_tip)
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
        if extra_tip:
            lines.append(extra_tip)
        empty = fr.value in (None, "", [])
        if empty and not fr.flags:
            kind = "empty"
        elif set(fr.flags) & SEVERE:
            kind = "bad"
        elif fr.flags:
            kind = "warn"
        elif fr.inferred or force_kind == "inferred":
            kind = "inferred"
        else:
            kind = "ok"
        self.set_status(kind, "\n".join(lines) or "لا ملاحظات")
        if fr.suggestion and self.key in ("document_number", "document_date"):
            self.suggest_btn.setText(f"اعتماد: {fr.suggestion}")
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
class SmartReaderPage(QWidget):
    def __init__(self, db, load_config, sender_types=None, on_saved=None, save_config=None):
        super().__init__()
        self.db = db
        self.load_config = load_config
        self.save_config = save_config
        self.sender_types = sender_types
        self.on_saved = on_saved
        self.result = None
        self.worker = None
        self.prefetch = None
        self.cache = {}                 # path → نتيجة قراءة جاهزة
        self.queue = []                 # [{"path", "sha", "status", "error"}]
        self.current = None             # فهرس العنصر المفتوح
        self.rows = {}
        self._build_ui()

    # ------------------------------------------------------------ البناء
    def _build_ui(self):
        self.setAcceptDrops(True)                 # إفلات ملفات أو مجلد في أي مكان من الصفحة
        root = page_layout(self)
        self.engine_label = QLabel("")
        self.engine_label.setObjectName("Badge")
        root.addWidget(PageHeader(
            "القراءة الذكية للكتب",
            "اختر الكتب (أو مجلداً كاملاً) فيُفتح كل كتاب في نافذة مراجعة بحقول مملوءة تلقائياً — "
            "على هذا الجهاز فقط. احفظ فتُغلق النافذة ويُفتح الكتاب التالي.",
            right=self.engine_label))

        bar, bl = card(QHBoxLayout, (14, 10, 14, 10))
        self.drop = DropZone("اسحب مجلداً أو كتباً هنا", "PDF أو صور — تُقرأ محلياً", compact=True)
        self.drop.files_dropped.connect(self.add_files)
        self.drop.clicked.connect(self.choose_folder)
        bl.addWidget(self.drop, 1)
        col = QVBoxLayout()
        col.setSpacing(6)
        row = QHBoxLayout()
        self.folder_btn = QPushButton("اختيار مجلد الكتب…")
        self.folder_btn.setObjectName("PrimaryBtn")
        self.folder_btn.clicked.connect(self.choose_folder)
        row.addWidget(self.folder_btn)
        self.open_btn = QPushButton("اختيار ملفات…")
        self.open_btn.clicked.connect(self.choose_file)
        row.addWidget(self.open_btn)
        self.cancel_btn = QPushButton("إلغاء القراءة")
        self.cancel_btn.setEnabled(False)
        self.cancel_btn.clicked.connect(self.cancel)
        row.addWidget(self.cancel_btn)
        col.addLayout(row)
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

        # ----- قائمة الكتب (الصفحة نفسها مختصرة: اختيار الكتب + القائمة فقط)
        qcard, ql = card(QVBoxLayout, (16, 12, 16, 12), 8)
        self.queue_title = label("قائمة الكتب", "SectionTitle", wrap=True)
        ql.addWidget(self.queue_title)
        ql.addWidget(label("يُفتح كل كتاب في نافذة مراجعة مستقلة؛ بعد الحفظ تُغلق النافذة ويُفتح الكتاب "
                           "التالي. اضغط على أي كتاب في القائمة لفتحه.", "Muted", wrap=True))
        self.queue_list = QListWidget()
        self.queue_list.setWordWrap(True)
        self.queue_list.itemActivated.connect(self._queue_item_activated)
        self.queue_list.itemClicked.connect(self._queue_item_activated)
        ql.addWidget(self.queue_list, 1)
        qb = QHBoxLayout()
        self.next_btn = QPushButton("فتح الكتاب التالي")
        self.next_btn.setObjectName("PrimaryBtn")
        self.next_btn.clicked.connect(self.open_next)
        self.remove_btn = QPushButton("إزالة من القائمة")
        self.remove_btn.setObjectName("LinkBtn")
        self.remove_btn.clicked.connect(self.remove_selected)
        qb.addWidget(self.next_btn)
        qb.addWidget(self.remove_btn)
        qb.addStretch()
        ql.addLayout(qb)
        root.addWidget(qcard, 1)

        self._build_review_dialog()
        self._refresh_queue()

    def _build_review_dialog(self):
        """نافذة المراجعة: الحقول + الصفحة الأصلية + حفظ. تظهر عند فتح كتاب وتختفي بعد حفظه."""
        dlg = self.review_dlg = QDialog(self)
        dlg.setObjectName("ReviewDialog")
        dlg.setWindowTitle("مراجعة الكتاب")
        dlg.setWindowModality(Qt.WindowModality.ApplicationModal)
        dlg.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        dlg.rejected.connect(self._review_closed)
        root = QVBoxLayout(dlg)
        root.setContentsMargins(18, 14, 18, 14)
        root.setSpacing(10)
        self.review_title = label("", "SectionTitle", wrap=True)
        root.addWidget(self.review_title)

        split = QSplitter(Qt.Orientation.Horizontal)
        split.setChildrenCollapsible(False)

        # ----- الحقول
        form_card, fl = card(QVBoxLayout, (16, 12, 16, 12))
        self.summary_label = QLabel("")
        self.summary_label.setWordWrap(True)
        fl.addWidget(self.summary_label)
        self.form = LetterForm(ou.units_from_config(self.load_config()))
        for key in ("direction", "document_number", "document_date", "sender", "recipient",
                    "subject"):
            fr = FieldRow(self, key, self.form.labels[key])
            self.rows[key] = fr
            self.form.attach_status(key, fr.status, fr.suggest_btn)
        # أسماء قديمة يعتمد عليها باقي البرنامج والاختبارات
        self.e_number, self.e_date, self.e_date_note = (self.form.e_number, self.form.e_date,
                                                        self.form.e_date_note)
        self.e_recipient, self.e_subject, self.e_notes = (self.form.e_recipient,
                                                          self.form.e_subject, self.form.e_notes)
        fs = QScrollArea()
        fs.setWidgetResizable(True)
        fs.setWidget(self.form)
        fl.addWidget(fs, 1)
        form_card.setMinimumWidth(520)
        split.addWidget(form_card)

        # ----- المعاينة والنص والتفاصيل
        self.tabs = QTabWidget()
        self.preview = PagePreview()
        self.tabs.addTab(self.preview, "الصفحة الأصلية")
        self.text_view = QPlainTextEdit()
        self.text_view.setReadOnly(True)
        self.tabs.addTab(self.text_view, "النص المقروء")
        self.details = QListWidget()
        self.details.setWordWrap(True)
        self.tabs.addTab(self.details, "الملاحظات والتكرار")
        self.tabs.setMinimumWidth(300)
        split.addWidget(self.tabs)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 2)
        split.setSizes([640, 460])
        root.addWidget(split, 1)

        btns = QHBoxLayout()
        self.close_btn = QPushButton("إغلاق دون حفظ")
        self.close_btn.clicked.connect(dlg.reject)
        self.skip_btn = QPushButton("تخطي هذا الكتاب")
        self.skip_btn.clicked.connect(self.skip_current)
        btns.addWidget(self.close_btn)
        btns.addWidget(self.skip_btn)
        btns.addStretch()
        self.save_btn = QPushButton("حفظ")
        self.save_btn.setObjectName("PrimaryBtn")
        self.save_btn.setMinimumWidth(160)
        self.save_btn.setEnabled(False)
        self.save_btn.clicked.connect(self.save)
        btns.addWidget(self.save_btn)
        root.addLayout(btns)

    def _show_review(self):
        dlg = self.review_dlg
        if not dlg.isVisible():
            geo = (self.screen() or QApplication.primaryScreen()).availableGeometry()
            dlg.resize(min(1280, int(geo.width() * 0.92)), min(860, int(geo.height() * 0.9)))
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()

    def _hide_review(self):
        if self.review_dlg.isVisible():
            self.review_dlg.blockSignals(True)
            self.review_dlg.hide()
            self.review_dlg.blockSignals(False)

    def _review_closed(self):
        """إغلاق النافذة دون حفظ: يبقى الكتاب في القائمة «بانتظار الحفظ» ويُفتح فوراً لاحقاً."""
        if self.current is not None and self.queue[self.current]["status"] == Q_CURRENT:
            self.queue[self.current]["status"] = Q_PENDING
            if self.result:
                self.cache[self.queue[self.current]["path"]] = self.result
        self.current = None
        self._clear_fields()
        self.file_label.setText("أُغلقت نافذة المراجعة دون حفظ")
        self._refresh_queue()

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
            cmd, _ = pipeline.find_tesseract(s)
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

    def showEvent(self, e):
        super().showEvent(e)
        self.refresh_engine_status()
        self.form.reload_units(ou.units_from_config(self.load_config()))

    def dragEnterEvent(self, e):
        if dropped_files(e.mimeData()):
            e.acceptProposedAction()

    def dropEvent(self, e):
        files = dropped_files(e.mimeData())
        if files:
            e.acceptProposedAction()
            self.add_files(files)

    # ------------------------------------------------------------ قائمة الانتظار
    def choose_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "اختيار مجلد الكتب")
        if folder:
            files = folder_documents(folder)
            if not files:
                QMessageBox.information(self, "لا توجد كتب", "لا توجد ملفات PDF أو صور في هذا المجلد.")
                return
            self.add_files(files)

    def choose_file(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "اختيار كتب", "", FILE_FILTER)
        if paths:
            self.add_files(paths)

    def add_files(self, paths, open_first=True):
        """يضيف الملفات إلى القائمة دون تكرار: نفس البصمة في القائمة أو في الأرشيف تُرفض."""
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        added, dup_queue, dup_saved, unreadable = 0, [], [], []
        try:
            try:
                saved = store.saved_hashes(self.db.db_path)
            except Exception:
                saved = set()
            in_queue = {it["sha"] for it in self.queue}
            for p in paths:
                p = os.path.normpath(p)
                try:
                    sha = sha256_file(p)
                except OSError:
                    unreadable.append(os.path.basename(p))
                    continue
                if sha in in_queue:
                    dup_queue.append(os.path.basename(p))
                    continue
                if sha in saved:
                    dup_saved.append(os.path.basename(p))
                    continue
                self.queue.append({"path": p, "sha": sha, "status": Q_PENDING, "error": ""})
                in_queue.add(sha)
                added += 1
        finally:
            QApplication.restoreOverrideCursor()
        self._refresh_queue()
        msgs = []
        if dup_queue:
            msgs.append(f"{len(dup_queue)} ملف مكرر (موجود في القائمة بالفعل): " + "، ".join(dup_queue[:8]))
        if dup_saved:
            msgs.append(f"{len(dup_saved)} ملف محفوظ في الأرشيف سابقاً: " + "، ".join(dup_saved[:8]))
        if unreadable:
            msgs.append("تعذر فتح: " + "، ".join(unreadable[:8]))
        if msgs:
            QMessageBox.information(self, "لم تُضف كل الملفات",
                                    f"أُضيف {added} كتاباً.\n\n" + "\n\n".join(msgs))
        if added and open_first and (self.current is None or
                                     self.queue[self.current]["status"] != Q_CURRENT):
            self.open_next()
        return added

    def _refresh_queue(self):
        self.queue_list.clear()
        for i, it in enumerate(self.queue):
            st = it["status"]
            text = f"{Q_SYMBOL[st]}  {os.path.basename(it['path'])}"
            item = QListWidgetItem(text)
            item.setData(Qt.ItemDataRole.UserRole, i)
            item.setToolTip(f"{Q_TEXT[st]}\n{it['path']}" + (f"\n{it['error']}" if it["error"] else ""))
            if st == Q_SAVED:
                item.setForeground(QColor(theme.color("ok")))
            elif st == Q_FAILED:
                item.setForeground(QColor(theme.color("bad")))
            elif st == Q_SKIPPED:
                item.setForeground(QColor(theme.color("muted")))
            self.queue_list.addItem(item)
            if st == Q_CURRENT:
                self.queue_list.setCurrentItem(item)
        pending = sum(1 for it in self.queue if it["status"] in (Q_PENDING, Q_CURRENT))
        saved = sum(1 for it in self.queue if it["status"] == Q_SAVED)
        self.queue_title.setText(f"قائمة الكتب — {pending} بانتظار الحفظ، {saved} حُفظ"
                                 if self.queue else "قائمة الكتب (فارغة)")
        busy = bool(self.worker and self.worker.isRunning())
        self.next_btn.setEnabled(bool(pending) and not busy)
        self.skip_btn.setEnabled(self.current is not None and not busy)

    def pending_indices(self):
        return [i for i, it in enumerate(self.queue) if it["status"] == Q_PENDING]

    def open_next(self):
        nxt = [i for i in self.pending_indices() if i != self.current]
        if not nxt and self.current is not None and self.queue[self.current]["status"] == Q_PENDING:
            nxt = [self.current]
        if nxt:
            self.open_index(nxt[0])
        elif self.queue:
            self.clear()
            self.file_label.setText("انتهت قائمة الكتب ✔")

    def open_index(self, i):
        if self.worker and self.worker.isRunning():
            return
        it = self.queue[i]
        if it["status"] == Q_SAVED:
            return
        if self.current is not None and self.current != i and \
                self.queue[self.current]["status"] == Q_CURRENT:
            self.queue[self.current]["status"] = Q_PENDING
        self.current = i
        it["status"] = Q_CURRENT
        it["error"] = ""
        self._refresh_queue()
        self.analyze(it["path"])

    def _queue_item_activated(self, item):
        i = item.data(Qt.ItemDataRole.UserRole)
        if i is not None and i != self.current:
            self.open_index(i)

    def skip_current(self):
        if self.current is not None and self.queue[self.current]["status"] == Q_CURRENT:
            self.queue[self.current]["status"] = Q_SKIPPED
            self._hide_review()
            self.open_next()
            self._refresh_queue()

    def remove_selected(self):
        item = self.queue_list.currentItem()
        if not item:
            return
        i = item.data(Qt.ItemDataRole.UserRole)
        if self.queue[i]["status"] == Q_CURRENT:
            self.clear()
            self.current = None
        self.cache.pop(self.queue[i]["path"], None)
        del self.queue[i]
        if self.current is not None and self.current > i:
            self.current -= 1
        self._refresh_queue()

    # ------------------------------------------------------------ القراءة
    def analyze(self, path):
        """يقرأ ملفاً واحداً ويملأ الحقول. ملف من خارج القائمة يُضاف إليها أولاً (منعاً للتكرار)."""
        if self.worker and self.worker.isRunning():
            return
        path = os.path.normpath(path)
        idx = next((i for i, it in enumerate(self.queue) if it["path"] == path), None)
        if idx is None:
            if not self.add_files([path], open_first=False):
                return
            idx = len(self.queue) - 1
            self.current = idx
            self.queue[idx]["status"] = Q_CURRENT
            self._refresh_queue()
        self._clear_fields()
        self.file_label.setText(os.path.basename(path))
        if path in self.cache:
            self._on_done(self.cache.pop(path))
            return
        self.worker = AnalyzeWorker(path, self.settings(), self._existing())
        self.worker.progress.connect(self._on_progress)
        self.worker.finished_ok.connect(self._on_done)
        self.worker.failed.connect(self._on_failed)
        self.cancel_btn.setEnabled(True)
        self.progress.setVisible(True)
        self.progress.setRange(0, 0)
        self.worker.start()
        self._refresh_queue()

    def _existing(self):
        try:
            return store.existing_records(self.db.db_path)
        except Exception:
            return []

    def _start_prefetch(self):
        """يقرأ الكتاب التالي في الخلفية بينما تراجع الحالي، ليُفتح فوراً."""
        if self.prefetch and self.prefetch.isRunning():
            return
        nxt = [i for i in self.pending_indices() if self.queue[i]["path"] not in self.cache]
        if not nxt:
            return
        path = self.queue[nxt[0]]["path"]
        w = AnalyzeWorker(path, self.settings(), self._existing())
        w.finished_ok.connect(lambda res, p=path: self.cache.__setitem__(p, res))
        self.prefetch = w
        w.start()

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

    def _finish_run(self):
        self.cancel_btn.setEnabled(False)
        self.progress.setVisible(False)

    def _on_failed(self, msg):
        self._finish_run()
        if self.current is not None:
            self.queue[self.current]["status"] = Q_FAILED
            self.queue[self.current]["error"] = msg
        self._refresh_queue()
        self.file_label.setText(msg)
        self.details.clear()
        self.details.addItem("✖ " + msg)
        self.tabs.setCurrentWidget(self.details)

    def _on_done(self, res):
        self._finish_run()
        self.result = res
        rv, doc = res.review, res.doc
        f = rv.fields
        cfg = self.load_config()
        self.form.reload_units(ou.units_from_config(cfg))

        def val(k):
            v = f[k].value if k in f else None
            return v or ""

        # الاتجاه: من «جهتنا» في الإعدادات إن أمكن، وإلا «وارد» افتراضياً (يُعلَّم كمستنتج)
        direction = DIRECTION_FROM_TYPE.get(rv.document_type)
        self.form.set_direction(direction or "incoming")
        self.rows["direction"].set_review(
            None, "حُدد من «أسماء جهتنا» في الإعدادات" if direction else
            "افتراضي: وارد — غيّره إن كان الكتاب صادراً أو متفرقة", force_kind="inferred")

        self.e_number.setText(val("document_number"))
        d = f["document_date"]
        self.e_date.setText(d.normalized or (d.value or ""))
        self.e_date_note.setText(f"كما ورد في الكتاب: {d.value}" if d.value else "")
        used_default = self.form.set_sender_text(val("sender"),
                                                 cfg.get("default_ministry") or ou.DEFAULT_MINISTRY)
        self.e_recipient.setText(val("recipient"))
        self.e_subject.setText(val("subject"))
        self.e_notes.clear()

        for key in ("document_number", "document_date", "recipient", "subject"):
            self.rows[key].set_review(f.get(key))
        self.rows["sender"].set_review(
            f.get("sender"),
            "الوزارة أُضيفت من الإعدادات (لم تُقرأ من الكتاب)" if used_default else "")

        self.text_view.setPlainText(doc.text)
        frames = {p.page_no: p.frame_size for p in doc.pages}
        self.preview.load(res.path, doc.page_count, frames,
                          {p.page_no: p.rotation for p in doc.pages if p.rotation})
        self._fill_details()
        methods = sorted({METHOD_LABELS.get(p.method, p.method) for p in doc.pages})
        conf = f"، ثقة OCR {rv.ocr_confidence:.0%}" if rv.ocr_confidence is not None else ""
        n = sum(1 for k in ("document_number", "document_date", "sender", "recipient", "subject")
                if self.rows[k].kind in ("warn", "bad"))
        self.summary_label.setText(
            f"<b>{doc.page_count} صفحة</b> — {'، '.join(methods)}{conf}<br>"
            + (f"<span style='color:{theme.color('warn')}'>{n} حقل يحتاج مراجعة</span>" if n else
               f"<span style='color:{theme.color('ok')}'>لا توجد ملاحظات على الحقول</span>")
            + (f" — <span style='color:{theme.color('bad')}'>تشابه مع {len(rv.duplicates)} سجل مؤرشف</span>"
               if rv.duplicates else ""))
        self.save_btn.setEnabled(True)
        if rv.duplicates and rv.duplicates[0].kind == "same_file":
            self.tabs.setCurrentWidget(self.details)
        self.review_title.setText(os.path.basename(res.path))
        self.review_dlg.setWindowTitle(f"مراجعة الكتاب — {os.path.basename(res.path)}")
        self._refresh_queue()
        self._show_review()
        self._start_prefetch()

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
        elif row.status.toolTip():
            QMessageBox.information(self.review_dlg, row.label.text(), row.status.toolTip())

    def set_editor_value(self, key, value):
        if key == "document_date":
            iso, _ = parse_date(value)
            self.e_date.setText(iso or value)
            self.e_date_note.setText(f"كما ورد في الكتاب: {value}")
        elif key == "document_number":
            self.e_number.setText(value)

    # ------------------------------------------------------------ الحفظ
    def save(self):
        if not self.result:
            return
        v, err = self.form.validate()
        if err:
            QMessageBox.warning(self.review_dlg, "راجع الحقول", err)
            return
        rec = store.ReviewedRecord(
            letter_number=v["letter_number"], letter_date=v["letter_date"],
            sender_name=v["sender_name"], sender_type=v["sender_type"], recipient=v["recipient"],
            subject=v["subject"], language=self.result.review.language, notes=v["notes"],
            direction=v["direction"])
        pending = [(row.label.text(), row.review.messages[0]) for row in self.rows.values()
                   if row.review and row.review.flags and row.kind in ("warn", "bad")]
        dlg = ConfirmReviewDialog(pending, self.result.review.duplicates, self.review_dlg)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        db_path = self.db.db_path
        try:
            if not ensure_migrated(self.review_dlg, db_path):
                return
            model = self.result.outcome.model if self.result.used_llm and self.result.outcome else None
            new_id = store.save_reviewed(db_path, self.result.path, rec, self.result.doc,
                                         self.result.review, model=model, user_confirmed=True)
        except store.StoreError as e:
            QMessageBox.warning(self.review_dlg, "لم يُحفظ", str(e))
            return
        except Exception as e:
            QMessageBox.critical(self.review_dlg, "خطأ", f"تعذر الحفظ: {e}")
            return
        self._learn_units(v["levels"])
        self._hide_review()                       # تختفي نافذة المراجعة بعد الحفظ
        if self.current is not None:
            self.queue[self.current]["status"] = Q_SAVED
        self.file_label.setText(f"حُفظ الكتاب برقم تسلسلي {new_id}")
        if self.on_saved:
            self.on_saved()
        self.open_next() if self.pending_indices() else self._finish_queue()

    def _finish_queue(self):
        self.clear()
        self.current = None
        self._refresh_queue()
        if self.queue:
            self.file_label.setText("حُفظت كل الكتب في القائمة ✔")

    def _learn_units(self, levels):
        cfg = self.load_config()
        units = ou.units_from_config(cfg)
        if ou.learn(units, levels) and self.save_config:
            cfg["org_units"] = units
            self.save_config(cfg)
            self.form.reload_units(units)

    def _clear_fields(self):
        self.result = None
        self.form.clear()
        for row in self.rows.values():
            row.set_review(None)
        self.text_view.clear()
        self.details.clear()
        self.summary_label.clear()
        self.preview.clear()
        self.save_btn.setEnabled(False)

    def clear(self):
        self._hide_review()
        self._clear_fields()
        self.file_label.setText("لم يُختر ملف")


def ensure_migrated(parent, db_path):
    """يرحّل قاعدة البيانات بعد موافقة المستخدم (إضافة فقط + نسخة احتياطية). يرجع False إن رفض."""
    if store.schema_version(db_path) >= store.SCHEMA_VERSION:
        return True
    ok = QMessageBox.question(
        parent, "تحديث قاعدة البيانات",
        "ستُضاف أعمدة وجداول جديدة لقاعدة البيانات (منها عمود «وارد/صادر/متفرقة») دون حذف أو "
        "تعديل أي بيانات موجودة، وستُؤخذ نسخة احتياطية كاملة قبل ذلك.\nمتابعة؟")
    if ok != QMessageBox.StandardButton.Yes:
        return False
    backup = store.migrate(db_path)
    if backup:
        QMessageBox.information(parent, "تم", f"حُفظت نسخة احتياطية في:\n{backup}")
    return True
