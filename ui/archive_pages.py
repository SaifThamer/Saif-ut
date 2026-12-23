# -*- coding: utf-8 -*-
"""صفحات: إضافة/تعديل كتاب يدوياً، الأرشيف والبحث، النسخ الاحتياطي والاستعادة."""

from datetime import datetime

from PySide6.QtCore import QDate, Qt, QThread, QTimer, Signal
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QCheckBox, QComboBox, QDateEdit, QDialog,
    QDialogButtonBox, QFileDialog, QGridLayout, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
    QMessageBox, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

import ai_extract
import config as app_config
from archive_ai import org_units as ou
from archive_ai import store
from ui import theme
from ui.letter_form import LetterForm
from ui.widgets import PageHeader, card, label, page_layout

DIRECTION_LABELS = dict(store.DIRECTIONS)


def row_get(row, key):
    """قراءة عمود قد لا يوجد في قاعدة لم تُرحَّل بعد."""
    try:
        return row[key] if key in row.keys() else None
    except (AttributeError, IndexError, KeyError):
        return None


def field_label(text):
    lab = QLabel(text)
    lab.setProperty("role", "field")
    return lab


# ======================================================================
class ExtractWorker(QThread):
    """الاستخراج السحابي القديم — لا يعمل إلا إن فُعّل صراحة (cloud_ai_enabled) في config.json."""
    finished_ok = Signal(dict)
    failed = Signal(str)

    def __init__(self, api_key, file_path, model):
        super().__init__()
        self.api_key, self.file_path, self.model = api_key, file_path, model

    def run(self):
        try:
            self.finished_ok.emit(ai_extract.extract_letter_data(self.api_key, self.file_path,
                                                                  self.model))
        except ai_extract.ExtractionError as e:
            self.failed.emit(str(e))
        except Exception as e:
            self.failed.emit(f"خطأ غير متوقع: {e}")


class ConfirmSaveDialog(QDialog):
    def __init__(self, data, parent=None):
        super().__init__(parent)
        self.setWindowTitle("مراجعة بيانات الكتاب قبل الحفظ")
        self.setMinimumWidth(460)
        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        lay = QVBoxLayout(self)
        lay.addWidget(label("يرجى مراجعة البيانات التالية قبل التأكيد", "PageSubtitle"))
        c, cl = card(QGridLayout)
        fields = [("وارد / صادر / متفرقة", data.get("direction")),
                  ("رقم / عدد الكتاب", data.get("letter_number")),
                  ("تاريخ الكتاب", data.get("letter_date")), ("الجهة", data.get("sender_name")),
                  ("إلى", data.get("recipient")), ("عنوان الكتاب م/", data.get("subject")),
                  ("الملاحظات", data.get("notes"))]
        for i, (k, v) in enumerate(fields):
            cl.addWidget(field_label(k), i, 0, Qt.AlignmentFlag.AlignTop)
            val = label(v or "-", wrap=True)
            val.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            cl.addWidget(val, i, 1)
        cl.setColumnStretch(1, 1)
        lay.addWidget(c)
        bb = QDialogButtonBox()
        self.confirm_btn = QPushButton("تأكيد الحفظ")
        self.confirm_btn.setObjectName("PrimaryBtn")
        self.edit_btn = QPushButton("رجوع للتعديل")
        bb.addButton(self.confirm_btn, QDialogButtonBox.ButtonRole.AcceptRole)
        bb.addButton(self.edit_btn, QDialogButtonBox.ButtonRole.RejectRole)
        self.confirm_btn.clicked.connect(self.accept)
        self.edit_btn.clicked.connect(self.reject)
        lay.addWidget(bb)


# ======================================================================
class AddLetterPage(QWidget):
    """إدخال كتاب يدوياً (أو تعديل كتاب مؤرشف) بنفس حقول القراءة الذكية وترتيبها."""

    def __init__(self, db, sender_types=None, on_saved=None, load_config=None, save_config=None):
        super().__init__()
        self.db = db
        self.on_saved = on_saved
        self.load_config = load_config or app_config.load_config
        self.save_config = save_config or app_config.save_config
        self.editing_id = None
        self._build_ui()

    def _build_ui(self):
        root = page_layout(self)
        self.header = PageHeader("إضافة كتاب جديد",
                                 "أدخل تفاصيل الكتاب يدوياً — أو استخدم «القراءة الذكية» لاستخراجها "
                                 "تلقائياً من مجلد كتب على هذا الجهاز.")
        self.title_label = self.header.title
        root.addWidget(self.header)

        # الاستخراج السحابي القديم: مخفي ومعطّل ما لم يُفعَّل صراحة (لا إرسال للمستندات)
        self.ai_card, al = card(QHBoxLayout)
        al.addWidget(label("استخراج سحابي (مفعّل يدوياً في config.json): يُرسل الملف إلى خوادم "
                           "خارجية.", wrap=True), 1)
        self.extract_btn = QPushButton("اختيار ملف واستخراج البيانات")
        self.extract_btn.clicked.connect(self.import_from_file)
        al.addWidget(self.extract_btn)
        self.ai_card.setVisible(bool(self.load_config().get("cloud_ai_enabled")))
        root.addWidget(self.ai_card)

        c, cl = card(QVBoxLayout, (24, 22, 24, 22), 12)
        self.form = LetterForm(ou.units_from_config(self.load_config()))
        cl.addWidget(self.form)
        root.addWidget(c)

        btns = QHBoxLayout()
        btns.addStretch()
        self.clear_btn = QPushButton("تفريغ الحقول")
        self.clear_btn.clicked.connect(self.clear_form)
        self.save_btn = QPushButton("مراجعة وحفظ")
        self.save_btn.setObjectName("PrimaryBtn")
        self.save_btn.clicked.connect(self.review_and_save)
        btns.addWidget(self.clear_btn)
        btns.addWidget(self.save_btn)
        root.addLayout(btns)
        root.addStretch()

    def showEvent(self, e):
        super().showEvent(e)
        self.form.reload_units(ou.units_from_config(self.load_config()))

    def clear_form(self):
        self.editing_id = None
        self.title_label.setText("إضافة كتاب جديد")
        self.save_btn.setText("مراجعة وحفظ")
        self.form.clear()

    # ---------------- الاستخراج السحابي القديم (معطّل افتراضياً)
    def import_from_file(self):
        cfg = self.load_config()
        if not cfg.get("cloud_ai_enabled"):
            return                    # لا يُرسل أي ملف خارج الجهاز
        api_key = cfg.get("api_key", "").strip()
        if not api_key:
            QMessageBox.warning(self, "مفتاح API مطلوب", "أدخل مفتاح API أولاً من الإعدادات.")
            return
        path, _ = QFileDialog.getOpenFileName(self, "اختر صورة أو ملف PDF للكتاب", "",
                                              "ملفات مدعومة (*.pdf *.png *.jpg *.jpeg *.webp)")
        if not path:
            return
        self.extract_btn.setEnabled(False)
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        self._worker = ExtractWorker(api_key, path, cfg.get("model", "claude-sonnet-5"))
        self._worker.finished_ok.connect(self._on_extract_success)
        self._worker.failed.connect(self._on_extract_failed)
        self._worker.start()

    def _reset_extract(self):
        QApplication.restoreOverrideCursor()
        self.extract_btn.setEnabled(True)

    def _on_extract_success(self, data):
        self._reset_extract()
        self.form.set_values(number=data.get("letter_number"), date=data.get("letter_date"),
                             sender=data.get("sender_name"), subject=data.get("subject"),
                             notes=data.get("notes"))
        QMessageBox.information(self, "تم الاستخراج", "راجع كل حقل قبل الضغط على (مراجعة وحفظ).")

    def _on_extract_failed(self, msg):
        self._reset_extract()
        QMessageBox.critical(self, "تعذر الاستخراج", msg)

    # ---------------- تعبئة وتعديل
    def load_for_edit(self, row):
        self.editing_id = row["id"]
        self.title_label.setText(f"تعديل الكتاب رقم {row['id']}")
        self.save_btn.setText("مراجعة وحفظ التعديل")
        keys = row.keys()
        self.form.set_values(
            number=row["letter_number"], date=row["letter_date"], sender=row["sender_name"],
            recipient=row["recipient"] if "recipient" in keys else None,
            subject=row["subject"], notes=row["notes"],
            direction=row["direction"] if "direction" in keys else None)

    def review_and_save(self):
        v, err = self.form.validate()
        if err:
            QMessageBox.warning(self, "تنبيه", err)
            return
        data = {"direction": DIRECTION_LABELS.get(v["direction"], ""),
                "letter_number": v["letter_number"], "letter_date": v["letter_date"],
                "sender_name": v["sender_name"], "recipient": v["recipient"],
                "subject": v["subject"], "notes": v["notes"]}
        if ConfirmSaveDialog(data, self).exec() != QDialog.DialogCode.Accepted:
            return
        from ui.smart_reader_page import ensure_migrated
        if not ensure_migrated(self, self.db.db_path):
            return
        rec = store.ReviewedRecord(
            letter_number=v["letter_number"], letter_date=v["letter_date"],
            sender_name=v["sender_name"], sender_type=v["sender_type"], recipient=v["recipient"],
            subject=v["subject"], notes=v["notes"], direction=v["direction"])
        try:
            store.save_manual(self.db.db_path, rec, letter_id=self.editing_id, user_confirmed=True)
        except Exception as e:
            QMessageBox.critical(self, "لم يُحفظ", str(e))
            return
        cfg = self.load_config()
        units = ou.units_from_config(cfg)
        if ou.learn(units, v["levels"]):
            cfg["org_units"] = units
            self.save_config(cfg)
        QMessageBox.information(self, "تم", "تم تحديث الكتاب بنجاح." if self.editing_id
                                else "تم حفظ الكتاب في الأرشيف بنجاح.")
        self.clear_form()
        if self.on_saved:
            self.on_saved()


# ======================================================================
COLUMNS = ["م", "الاتجاه", "رقم الكتاب", "تاريخ الكتاب", "الجهة", "إلى", "عنوان الكتاب", "الملاحظات"]


class ArchivePage(QWidget):
    def __init__(self, db, sender_types, on_edit=None):
        super().__init__()
        self.db = db
        self.sender_types = sender_types
        self.on_edit = on_edit
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(300)
        self._timer.timeout.connect(self.do_search)
        self._build_ui()
        self.refresh()

    def _build_ui(self):
        root = page_layout(self)
        root.addWidget(PageHeader("الأرشيف والبحث",
                                  "ابحث في الجهة والموضوع والملاحظات ورقم الكتاب، وفي النص الكامل "
                                  "للكتب المقروءة."))
        c, g = card(QGridLayout, (18, 14, 18, 14), 10)
        self.keyword_edit = QLineEdit()
        self.keyword_edit.setPlaceholderText("ابحث… (يبدأ البحث أثناء الكتابة)")
        self.keyword_edit.setClearButtonEnabled(True)
        self.keyword_edit.textChanged.connect(lambda _: self._timer.start())
        self.keyword_edit.returnPressed.connect(self.do_search)
        g.addWidget(self.keyword_edit, 0, 0, 1, 6)

        g.addWidget(field_label("نوع الجهة"), 1, 0)
        self.filter_sender_type = QComboBox()
        self.filter_sender_type.setMinimumWidth(150)
        self.filter_sender_type.addItem("الكل")
        self.filter_sender_type.addItems(self.sender_types)
        self.filter_sender_type.currentIndexChanged.connect(lambda _: self.do_search())
        g.addWidget(self.filter_sender_type, 1, 1)
        g.addWidget(field_label("رقم الكتاب"), 1, 2)
        self.filter_number = QLineEdit()
        self.filter_number.textChanged.connect(lambda _: self._timer.start())
        g.addWidget(self.filter_number, 1, 3)
        self.filter_direction = QComboBox()
        self.filter_direction.addItem("وارد وصادر ومتفرقة", "")
        for key, text in DIRECTION_LABELS.items():
            self.filter_direction.addItem(text, key)
        self.filter_direction.currentIndexChanged.connect(lambda _: self.do_search())
        g.addWidget(self.filter_direction, 1, 4)

        self.date_check = QCheckBox("تحديد فترة التاريخ")
        self.date_check.toggled.connect(self._toggle_dates)
        self.date_from = QDateEdit()
        self.date_to = QDateEdit()
        self.date_from.setDate(QDate(QDate.currentDate().year(), 1, 1))
        self.date_to.setDate(QDate.currentDate())
        dates = QHBoxLayout()
        dates.setSpacing(8)
        dates.addWidget(self.date_check)
        dates.addSpacing(10)
        for cap, d in (("من", self.date_from), ("إلى", self.date_to)):
            d.setCalendarPopup(True)
            d.setDisplayFormat("yyyy-MM-dd")
            d.setMinimumWidth(130)
            d.dateChanged.connect(lambda _: self.do_search())
            dates.addWidget(field_label(cap))
            dates.addWidget(d)
        dates.addStretch()
        g.addLayout(dates, 2, 0, 1, 5)
        self._toggle_dates(False)

        self.search_btn = QPushButton("بحث")
        self.search_btn.setObjectName("PrimaryBtn")
        self.search_btn.clicked.connect(self.do_search)
        self.reset_btn = QPushButton("إظهار الكل")
        self.reset_btn.clicked.connect(self.reset)
        g.addWidget(self.search_btn, 1, 5)
        g.addWidget(self.reset_btn, 2, 5)
        g.setColumnStretch(3, 1)
        root.addWidget(c)

        self.table = QTableWidget(0, len(COLUMNS))
        self.table.setHorizontalHeaderLabels(COLUMNS)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.setSortingEnabled(True)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(6, QHeaderView.ResizeMode.Stretch)
        hh.setSectionResizeMode(7, QHeaderView.ResizeMode.Stretch)
        self.table.setColumnWidth(0, 56)
        self.table.setColumnWidth(1, 80)
        self.table.setColumnWidth(4, 240)
        self.table.cellDoubleClicked.connect(lambda *_: self.edit_selected())
        root.addWidget(self.table, 1)

        row = QHBoxLayout()
        self.result_count_label = label("", "Muted")
        row.addWidget(self.result_count_label)
        row.addStretch()
        self.edit_btn = QPushButton("تعديل المحدد")
        self.edit_btn.clicked.connect(self.edit_selected)
        self.delete_btn = QPushButton("حذف المحدد")
        self.delete_btn.setObjectName("DangerBtn")
        self.delete_btn.clicked.connect(self.delete_selected)
        row.addWidget(self.edit_btn)
        row.addWidget(self.delete_btn)
        root.addLayout(row)

    def _toggle_dates(self, on):
        self.date_from.setEnabled(on)
        self.date_to.setEnabled(on)
        if self.isVisible():
            self.do_search()

    def _fill_table(self, rows):
        want = self.filter_direction.currentData() if hasattr(self, "filter_direction") else ""
        if want:
            rows = [r for r in rows if row_get(r, "direction") == want]
        self.table.setSortingEnabled(False)
        self.table.setRowCount(0)
        for r in rows:
            i = self.table.rowCount()
            self.table.insertRow(i)
            vals = [r["id"], DIRECTION_LABELS.get(row_get(r, "direction") or "", ""),
                    r["letter_number"], r["letter_date"], r["sender_name"],
                    row_get(r, "recipient"), r["subject"], r["notes"]]
            for c, v in enumerate(vals):
                it = QTableWidgetItem()
                if c == 0:
                    it.setData(Qt.ItemDataRole.DisplayRole, int(v))
                else:
                    it.setText(v or "")
                    it.setToolTip(v or "")
                it.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.table.setItem(i, c, it)
        self.table.setSortingEnabled(True)
        self.result_count_label.setText(f"عدد النتائج: {len(rows)}")

    def refresh(self):
        if self.keyword_edit.text().strip() or self.filter_number.text().strip() \
                or self.filter_sender_type.currentIndex() > 0 or self.date_check.isChecked() \
                or self.filter_direction.currentIndex() > 0:
            self.do_search()
        else:
            self._fill_table(self.db.get_all())

    def reset(self):
        widgets = (self.keyword_edit, self.filter_number, self.filter_sender_type,
                   self.date_check, self.filter_direction)
        for w in widgets:
            w.blockSignals(True)
        self.filter_direction.setCurrentIndex(0)
        self.keyword_edit.clear()
        self.filter_number.clear()
        self.filter_sender_type.setCurrentIndex(0)
        self.date_check.setChecked(False)
        self.date_from.setEnabled(False)
        self.date_to.setEnabled(False)
        for w in widgets:
            w.blockSignals(False)
        self._fill_table(self.db.get_all())

    def do_search(self):
        self._timer.stop()
        sender_type = self.filter_sender_type.currentText()
        sender_type = "" if self.filter_sender_type.currentIndex() == 0 else sender_type
        keyword = self.keyword_edit.text().strip()
        filters = dict(sender_type=sender_type, letter_number=self.filter_number.text().strip())
        if self.date_check.isChecked():
            filters.update(date_from=self.date_from.date().toString("yyyy-MM-dd"),
                           date_to=self.date_to.date().toString("yyyy-MM-dd"))
        rows = self.db.search(keyword=keyword, **filters)
        # إضافة: البحث في النص الكامل المُطبَّع للكتب المقروءة (إن رُحّلت القاعدة)
        if keyword:
            try:
                if store.schema_version(self.db.db_path) >= store.SCHEMA_VERSION:
                    fts_ids = set(store.full_text_search(self.db.db_path, keyword))
                    seen = {r["id"] for r in rows}
                    extra = [r for r in self.db.search(**filters)
                             if r["id"] in fts_ids and r["id"] not in seen]
                    rows = sorted(list(rows) + extra, key=lambda r: -r["id"])
            except Exception:
                pass                      # البحث الأساسي يبقى يعمل
        self._fill_table(rows)

    def _get_selected_id(self):
        sel = self.table.selectedItems()
        if not sel:
            QMessageBox.warning(self, "تنبيه", "الرجاء اختيار كتاب من الجدول أولاً.")
            return None
        return int(self.table.item(sel[0].row(), 0).data(Qt.ItemDataRole.DisplayRole))

    def edit_selected(self):
        letter_id = self._get_selected_id()
        if letter_id is None:
            return
        row = self.db.get_by_id(letter_id)
        if row and self.on_edit:
            self.on_edit(row)

    def delete_selected(self):
        letter_id = self._get_selected_id()
        if letter_id is None:
            return
        ok = QMessageBox.question(
            self, "تأكيد الحذف",
            f"هل أنت متأكد من حذف الكتاب رقم {letter_id}؟\nلا يمكن التراجع عن هذا الإجراء.")
        if ok == QMessageBox.StandardButton.Yes:
            self.db.delete_letter(letter_id)
            self.refresh()


# ======================================================================
class BackupPage(QWidget):
    def __init__(self, db, on_restored=None):
        super().__init__()
        self.db = db
        self.on_restored = on_restored
        root = page_layout(self)
        root.addWidget(PageHeader("النسخ الاحتياطي والاستعادة",
                                  "احتفظ بنسخة احتياطية من الأرشيف بشكل دوري، ويمكنك استعادتها في أي وقت."))
        row = QHBoxLayout()
        row.setSpacing(14)
        b, bl = card(margins=(22, 20, 22, 20))
        bl.addWidget(label("إنشاء نسخة احتياطية", "SectionTitle"))
        self.count_label = label("", "Muted")
        bl.addWidget(self.count_label)
        bl.addStretch()
        backup_btn = QPushButton("إنشاء نسخة احتياطية الآن")
        backup_btn.setObjectName("PrimaryBtn")
        backup_btn.clicked.connect(self.do_backup)
        bl.addWidget(backup_btn)
        row.addWidget(b)

        r, rl = card(margins=(22, 20, 22, 20))
        rl.addWidget(label("استعادة من نسخة احتياطية", "SectionTitle"))
        warn = label("الاستعادة تستبدل كامل بيانات الأرشيف الحالية بالبيانات الموجودة في الملف "
                     "المختار.", wrap=True)
        warn.setStyleSheet(f"color:{theme.color('bad')}; font-size:12px;")
        self._warn = warn
        rl.addWidget(warn)
        rl.addStretch()
        restore_btn = QPushButton("استعادة من ملف…")
        restore_btn.setObjectName("DangerBtn")
        restore_btn.clicked.connect(self.do_restore)
        rl.addWidget(restore_btn)
        row.addWidget(r)
        root.addLayout(row)
        root.addStretch()
        self.refresh_count()

    def refresh_count(self):
        self.count_label.setText(f"عدد الكتب المؤرشفة حالياً: {self.db.count()}\n"
                                 f"ملف قاعدة البيانات: {self.db.db_path}")
        self._warn.setStyleSheet(f"color:{theme.color('bad')}; font-size:12px;")

    def do_backup(self):
        default = f"نسخة_احتياطية_{datetime.now().strftime('%Y-%m-%d_%H-%M')}.db"
        path, _ = QFileDialog.getSaveFileName(self, "حفظ النسخة الاحتياطية", default,
                                              "ملفات قاعدة البيانات (*.db)")
        if path:
            try:
                self.db.backup_to(path)
                QMessageBox.information(self, "تم", "تم إنشاء النسخة الاحتياطية بنجاح.")
            except Exception as e:
                QMessageBox.critical(self, "خطأ", f"حدث خطأ أثناء النسخ الاحتياطي:\n{e}")

    def do_restore(self):
        path, _ = QFileDialog.getOpenFileName(self, "اختيار ملف النسخة الاحتياطية", "",
                                              "ملفات قاعدة البيانات (*.db)")
        if not path:
            return
        ok = QMessageBox.question(self, "تأكيد الاستعادة",
                                  "سيتم استبدال جميع البيانات الحالية بالبيانات الموجودة في الملف "
                                  "المختار.\nهل تريد المتابعة؟")
        if ok != QMessageBox.StandardButton.Yes:
            return
        try:
            self.db.restore_from(path)
            QMessageBox.information(self, "تم", "تمت الاستعادة بنجاح.")
            self.refresh_count()
            if self.on_restored:
                self.on_restored()
        except Exception as e:
            QMessageBox.critical(self, "خطأ", f"حدث خطأ أثناء الاستعادة:\n{e}")
