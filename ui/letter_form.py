# -*- coding: utf-8 -*-
"""
نموذج إدخال الكتاب المشترك (القراءة الذكية + الإضافة اليدوية)، بالترتيب:
  الاتجاه (وارد / صادر / متفرقة) ← رقم الكتاب ← تاريخ الكتاب ← الجهة (قوائم منسدلة:
  الوزارة ← الدائرة ← القسم ← الشعبة ← الوحدة) ← إلى ← عنوان الكتاب م/ ← الملاحظات.
"""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QButtonGroup, QComboBox, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QRadioButton, QTextEdit,
    QVBoxLayout, QWidget,
)

from archive_ai import org_units as ou
from archive_ai.dates import parse_date

DIRECTIONS = [("incoming", "وارد"), ("outgoing", "صادر"), ("misc", "متفرقة")]
SENDER_LABEL = {"incoming": "الجهة الوارد منها الكتاب", "outgoing": "الجهة المُصدِرة",
                "misc": "الجهة", None: "الجهة الوارد منها الكتاب"}


def _label(text):
    lab = QLabel(text)
    lab.setProperty("role", "field")
    return lab


class LetterForm(QWidget):
    # مفاتيح الصفوف التي يمكن إرفاق مؤشر حالة بها
    ROW_KEYS = ["direction", "document_number", "document_date", "sender", "recipient", "subject",
                "notes"]

    def __init__(self, units=None):
        super().__init__()
        self.setObjectName("Plain")
        self.units = units or ou.default_units()
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setHorizontalSpacing(10)
        self.grid.setVerticalSpacing(6)
        self.labels = {}
        self.extra_rows = {}

        # الاتجاه
        dir_host = QWidget()
        dir_host.setObjectName("Plain")
        dl = QHBoxLayout(dir_host)
        dl.setContentsMargins(0, 0, 0, 0)
        dl.setSpacing(18)
        self.direction_group = QButtonGroup(self)
        self.direction_radios = {}
        for i, (key, text) in enumerate(DIRECTIONS):
            r = QRadioButton(text)
            self.direction_group.addButton(r, i)
            self.direction_radios[key] = r
            dl.addWidget(r)
        dl.addStretch()
        self.direction_group.idToggled.connect(self._direction_changed)

        self.e_number = QLineEdit()
        self.e_number.setPlaceholderText("كما ورد في الكتاب")
        self.e_date = QLineEdit()
        self.e_date.setPlaceholderText("yyyy-mm-dd")
        self.e_date_note = QLabel("")
        self.e_date_note.setObjectName("Muted")

        # الجهة: قوائم منسدلة قابلة للكتابة
        sender_host = QWidget()
        sender_host.setObjectName("Plain")
        sg = QGridLayout(sender_host)
        sg.setContentsMargins(0, 0, 0, 0)
        sg.setHorizontalSpacing(8)
        sg.setVerticalSpacing(4)
        self.levels = {}
        for i, (key, title, _) in enumerate(ou.LEVELS):
            cb = QComboBox()
            cb.setEditable(True)
            cb.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
            cb.lineEdit().setPlaceholderText(f"اختر أو اكتب {title}")
            cb.setMinimumContentsLength(18)
            self.levels[key] = cb
            lab = QLabel(title)
            lab.setObjectName("Muted")
            sg.addWidget(lab, i, 0)
            sg.addWidget(cb, i, 1)
        sg.setColumnStretch(1, 1)
        self.reload_units(self.units)

        self.e_recipient = QLineEdit()
        self.e_subject = QLineEdit()
        self.e_subject.setPlaceholderText("م/ …")
        self.e_notes = QTextEdit()
        self.e_notes.setFixedHeight(64)

        self.editors = {"direction": dir_host, "document_number": self.e_number,
                        "document_date": self.e_date, "sender": sender_host,
                        "recipient": self.e_recipient, "subject": self.e_subject,
                        "notes": self.e_notes}
        titles = {"direction": "وارد / صادر / متفرقة", "document_number": "رقم / عدد الكتاب",
                  "document_date": "تاريخ الكتاب", "sender": SENDER_LABEL[None],
                  "recipient": "إلى", "subject": "عنوان الكتاب م/", "notes": "الملاحظات"}
        for r, key in enumerate(self.ROW_KEYS):
            lab = _label(titles[key])
            self.labels[key] = lab
            self.grid.addWidget(lab, r * 2, 0, Qt.AlignmentFlag.AlignTop)
            self.grid.addWidget(self.editors[key], r * 2, 1)
            extra = QVBoxLayout()
            extra.setContentsMargins(0, 0, 0, 0)
            self.extra_rows[key] = extra
            self.grid.addLayout(extra, r * 2 + 1, 1)
        self.extra_rows["document_date"].addWidget(self.e_date_note)
        self.grid.setColumnStretch(1, 1)

    # ---------------------------------------------------------------- مؤشرات الحالة
    def attach_status(self, key, status_widget, suggest_btn=None):
        r = self.ROW_KEYS.index(key)
        self.grid.addWidget(status_widget, r * 2, 2, Qt.AlignmentFlag.AlignTop)
        if suggest_btn is not None:
            self.extra_rows[key].addWidget(suggest_btn)

    # ---------------------------------------------------------------- القوائم
    def reload_units(self, units):
        self.units = units
        for key, cb in self.levels.items():
            cur = cb.currentText()
            cb.blockSignals(True)
            cb.clear()
            cb.addItem("")
            cb.addItems(units.get(key, []))
            cb.setCurrentText(cur)
            cb.blockSignals(False)

    # ---------------------------------------------------------------- الاتجاه
    def _direction_changed(self, _id, checked):
        if checked:
            self.labels["sender"].setText(SENDER_LABEL[self.direction()])

    def direction(self):
        for key, r in self.direction_radios.items():
            if r.isChecked():
                return key
        return None

    def set_direction(self, key):
        if key in self.direction_radios:
            self.direction_radios[key].setChecked(True)
        else:
            self.direction_group.setExclusive(False)
            for r in self.direction_radios.values():
                r.setChecked(False)
            self.direction_group.setExclusive(True)
            self.labels["sender"].setText(SENDER_LABEL[None])

    # ---------------------------------------------------------------- الجهة
    def set_levels(self, levels):
        for key, cb in self.levels.items():
            cb.setCurrentText(levels.get(key) or "")

    def level_values(self):
        return {k: cb.currentText().strip() for k, cb in self.levels.items()}

    def sender_text(self):
        return ou.compose(self.level_values())

    def set_sender_text(self, text, default_ministry=None):
        """يوزّع اسم الجهة على المستويات. يرجع True إن وُضعت الوزارة الافتراضية (غير مذكورة في النص)."""
        lv = ou.match_levels(text, self.units)
        used_default = False
        if default_ministry and not lv.get("ministry") and lv:
            lv["ministry"] = default_ministry
            used_default = True
        self.set_levels(lv)
        return used_default

    # ---------------------------------------------------------------- القيم
    def set_values(self, number=None, date=None, sender=None, recipient=None, subject=None,
                   notes=None, direction=None):
        self.set_direction(direction)
        self.e_number.setText(number or "")
        self.e_date.setText(date or "")
        self.set_levels(ou.split_sender(sender or ""))
        self.e_recipient.setText(recipient or "")
        self.e_subject.setText(subject or "")
        self.e_notes.setPlainText(notes or "")

    def values(self):
        lv = self.level_values()
        return {
            "direction": self.direction(),
            "letter_number": self.e_number.text().strip() or None,
            "letter_date": self.e_date.text().strip() or None,
            "sender_name": ou.compose(lv) or None,
            "sender_type": ou.sender_type(lv),
            "recipient": self.e_recipient.text().strip() or None,
            "subject": self.e_subject.text().strip() or None,
            "notes": self.e_notes.toPlainText().strip() or None,
            "levels": lv,
        }

    def validate(self):
        """يرجع (القيم مع التاريخ بصيغة ISO، رسالة الخطأ أو None)."""
        v = self.values()
        if not v["direction"]:
            return v, "اختر نوع الكتاب: وارد أو صادر أو متفرقة."
        if v["letter_date"]:
            iso, _ = parse_date(v["letter_date"])
            if not iso:
                return v, "أدخل التاريخ بصيغة yyyy-mm-dd (أو كما ورد مثل 15/3/2026) أو اتركه فارغاً."
            v["letter_date"] = iso
        if not (v["letter_number"] or v["subject"] or v["sender_name"]):
            return v, "أدخل على الأقل رقم الكتاب أو عنوانه أو الجهة."
        return v, None

    def clear(self):
        self.set_values()
        self.e_date_note.clear()
