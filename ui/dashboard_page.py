# -*- coding: utf-8 -*-
"""الصفحة الرئيسية: إحصاءات الأرشيف، آخر الكتب، ومنطقة إفلات لقراءة كتاب جديد مباشرة."""

from collections import Counter
from datetime import datetime

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QGridLayout, QHBoxLayout, QHeaderView, QPushButton, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget,
)

from ui import theme
from ui.widgets import DropZone, PageHeader, StatTile, card, label, page_layout

RECENT = 8


class DashboardPage(QWidget):
    def __init__(self, db, on_file=None, on_choose=None, on_open_letter=None, on_add=None,
                 on_files=None):
        super().__init__()
        self.db = db
        self.on_file, self.on_choose = on_file, on_choose
        self.on_files = on_files
        self.on_open_letter, self.on_add = on_open_letter, on_add
        self._build_ui()
        self.refresh()

    def _build_ui(self):
        root = page_layout(self)
        self.greeting = PageHeader("الرئيسية", "")
        root.addWidget(self.greeting)

        tiles = QGridLayout()
        tiles.setSpacing(14)
        self.t_total = StatTile("إجمالي الكتب المؤرشفة")
        self.t_month = StatTile("أُضيفت هذا الشهر")
        self.t_year = StatTile("كتب بتاريخ هذه السنة")
        self.t_top = StatTile("أكثر نوع جهة مرسلة", "—")
        for i, t in enumerate((self.t_total, self.t_month, self.t_year, self.t_top)):
            tiles.addWidget(t, 0, i)
        root.addLayout(tiles)

        mid = QHBoxLayout()
        mid.setSpacing(14)
        # ---- قراءة كتاب جديد
        quick, ql = card()
        ql.addWidget(label("قراءة كتاب جديد", "SectionTitle"))
        ql.addWidget(label("يُقرأ الكتاب وتُملأ حقوله على هذا الجهاز، ثم تراجعها وتحفظها.",
                           "Muted", wrap=True))
        self.drop = DropZone()
        self.drop.files_dropped.connect(self._dropped)
        self.drop.clicked.connect(lambda: self.on_choose and self.on_choose())
        ql.addWidget(self.drop, 1)
        add_btn = QPushButton("إضافة كتاب يدوياً")
        add_btn.clicked.connect(lambda: self.on_add and self.on_add())
        ql.addWidget(add_btn)
        mid.addWidget(quick, 2)

        # ---- آخر الكتب
        recent, rl = card()
        rl.addWidget(label("آخر الكتب المؤرشفة", "SectionTitle"))
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["رقم الكتاب", "الجهة", "التاريخ", "الموضوع"])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.table.cellDoubleClicked.connect(self._open_row)
        rl.addWidget(self.table, 1)
        self.empty_hint = label("لا توجد كتب بعد — ابدأ بقراءة أول كتاب.", "Muted")
        rl.addWidget(self.empty_hint)
        mid.addWidget(recent, 3)
        root.addLayout(mid, 1)

        # ---- توزيع أنواع الجهات
        dist, dl = card(QHBoxLayout)
        dl.addWidget(label("حسب نوع الجهة:", "SectionTitle"))
        self.dist_host = QHBoxLayout()
        self.dist_host.setSpacing(8)
        dl.addLayout(self.dist_host, 1)
        root.addWidget(dist)

    def _dropped(self, paths):
        if self.on_files:
            self.on_files(paths)
        elif self.on_file and paths:
            self.on_file(paths[0])

    def refresh(self):
        rows = self.db.get_all()
        now = datetime.now()
        h = now.hour
        greet = "صباح الخير" if h < 12 else "مساء الخير"
        self.greeting.title.setText(greet)
        self.greeting.subtitle.setText(f"اليوم {now:%Y-%m-%d} — كل القراءة والاستخراج يجري على هذا "
                                       "الجهاز دون إنترنت.")
        self.greeting.subtitle.setVisible(True)

        month_key = now.strftime("%Y-%m")
        added_month = sum(1 for r in rows if (r["created_at"] or "").startswith(month_key))
        this_year = sum(1 for r in rows if (r["letter_date"] or "").startswith(str(now.year)))
        types = Counter((r["sender_type"] or "").strip() for r in rows if (r["sender_type"] or "").strip())
        self.t_total.set(len(rows))
        self.t_month.set(added_month, now.strftime("%Y-%m"))
        self.t_year.set(this_year, str(now.year))
        if types:
            top, n = types.most_common(1)[0]
            self.t_top.set(top, f"{n} كتاب")
        else:
            self.t_top.set("—", "")

        self.table.setRowCount(0)
        for r in rows[:RECENT]:
            i = self.table.rowCount()
            self.table.insertRow(i)
            for c, v in enumerate((r["letter_number"], r["sender_name"], r["letter_date"],
                                   r["subject"])):
                it = QTableWidgetItem(v or "")
                it.setData(Qt.ItemDataRole.UserRole, r["id"])
                self.table.setItem(i, c, it)
        self.table.resizeColumnsToContents()
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.empty_hint.setVisible(not rows)

        while self.dist_host.count():
            w = self.dist_host.takeAt(0).widget()
            if w:
                w.deleteLater()
        for t, n in types.most_common(6):
            b = label(f"{t}  {n}", "Badge")
            self.dist_host.addWidget(b)
        if not types:
            self.dist_host.addWidget(label("—", "Muted"))
        self.dist_host.addStretch()

    def _open_row(self, row, _col):
        it = self.table.item(row, 0)
        if it and self.on_open_letter:
            rec = self.db.get_by_id(it.data(Qt.ItemDataRole.UserRole))
            if rec:
                self.on_open_letter(rec)

    def showEvent(self, e):
        super().showEvent(e)
        self.refresh()
        self.drop.icon_label.setPixmap(theme.icon("upload", theme.color("primary"), 34).pixmap(34))
