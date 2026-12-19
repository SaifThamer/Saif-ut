# -*- coding: utf-8 -*-
"""النافذة الرئيسية للواجهة الجديدة: شريط جانبي بأيقونات + صفحات + وضع فاتح/داكن."""

import os
import sys
import threading

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QShortcut, QKeySequence
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QHBoxLayout, QMainWindow, QPushButton, QStackedWidget,
    QVBoxLayout, QWidget,
)

import config as app_config
from archive_ai import ollama_runtime
from archive_ai import pipeline as ai_pipeline
from database import Database, get_db_path
from ui import theme
from ui.archive_pages import AddLetterPage, ArchivePage, BackupPage
from ui.dashboard_page import DashboardPage
from ui.settings_page import SettingsPage
from ui.smart_reader_page import FILE_FILTER, SmartReaderPage
from ui.widgets import label

try:
    from ui._version import VERSION as APP_VERSION      # يُكتب أثناء البناء
except ImportError:
    APP_VERSION = "3.0-dev"
SENDER_TYPES = ["وزارة", "دائرة", "قسم", "شعبة", "وحدة", "هيئة", "مديرية"]

# (المفتاح، النص، الأيقونة)
NAV = [
    ("home", "الرئيسية", "home"),
    ("reader", "القراءة الذكية للكتب", "scan"),
    ("add", "إضافة كتاب يدوياً", "add"),
    ("archive", "الأرشيف والبحث", "archive"),
    ("backup", "النسخ الاحتياطي", "backup"),
    ("settings", "الإعدادات", "settings"),
]


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("نظام أرشفة الكتب الرسمية")
        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.resize(1280, 780)
        self.setMinimumSize(1000, 640)
        self.db = Database()

        central = QWidget()
        main = QHBoxLayout(central)
        main.setContentsMargins(0, 0, 0, 0)
        main.setSpacing(0)

        # ---------------- الشريط الجانبي
        side = QWidget()
        side.setObjectName("SideBar")
        side.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        side.setFixedWidth(248)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(14, 22, 14, 16)
        sl.setSpacing(4)
        sl.addWidget(label("الأرشيف الرسمي", "Brand"))
        sl.addWidget(label("قراءة وأرشفة الكتب — دون إنترنت", "BrandSub"))
        sl.addSpacing(18)
        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        self.nav_buttons = []
        self.nav_keys = []
        for key, text, ic in NAV:
            b = QPushButton("  " + text)
            b.setObjectName("NavBtn")
            b.setIconSize(QSize(20, 20))
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setProperty("icon_name", ic)
            b.clicked.connect(lambda _=False, k=key: self.switch_page(k))
            self.nav_group.addButton(b)
            sl.addWidget(b)
            self.nav_buttons.append(b)
            self.nav_keys.append(key)
        sl.addStretch()
        self.theme_btn = QPushButton("")
        self.theme_btn.setObjectName("ThemeBtn")
        self.theme_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.theme_btn.clicked.connect(self.toggle_theme)
        sl.addWidget(self.theme_btn)
        sl.addSpacing(6)
        sl.addWidget(label(f"الإصدار {APP_VERSION}", "SideFoot"))
        main.addWidget(side)

        # ---------------- الصفحات
        self.stack = QStackedWidget()
        self.dashboard_page = DashboardPage(self.db, on_file=self.read_file,
                                            on_files=self.read_files,
                                            on_choose=self.choose_and_read,
                                            on_open_letter=self.go_to_edit,
                                            on_add=lambda: self.switch_page("add"))
        self.smart_page = SmartReaderPage(self.db, app_config.load_config, SENDER_TYPES,
                                          on_saved=self.refresh_data,
                                          save_config=app_config.save_config)
        self.add_page = AddLetterPage(self.db, SENDER_TYPES, on_saved=self.after_data_change,
                                      load_config=app_config.load_config,
                                      save_config=app_config.save_config)
        self.archive_page = ArchivePage(self.db, SENDER_TYPES, on_edit=self.go_to_edit)
        self.backup_page = BackupPage(self.db, on_restored=self.after_data_change)
        self.settings_page = SettingsPage()
        self.settings_page.theme_changed.connect(self.set_theme)
        self.pages = {"home": self.dashboard_page, "reader": self.smart_page,
                      "add": self.add_page, "archive": self.archive_page,
                      "backup": self.backup_page, "settings": self.settings_page}
        for key, _, _ in NAV:
            self.stack.addWidget(self.pages[key])
        main.addWidget(self.stack, 1)
        self.setCentralWidget(central)
        self.statusBar().showMessage(f"قاعدة البيانات: {get_db_path()}")

        QShortcut(QKeySequence("Ctrl+O"), self, activated=self.choose_and_read)
        QShortcut(QKeySequence("Ctrl+F"), self, activated=self._focus_search)

        self._refresh_chrome()
        self.switch_page("home")

        # تشغيل خادم النموذج المحلي المرفق (إن وُجد) في الخلفية دون تجميد الواجهة
        self.ollama = ollama_runtime.OllamaRuntime(ai_pipeline.app_base_dir())
        threading.Thread(target=self._start_ollama, daemon=True).start()

    # ---------------------------------------------------------------- التنقل
    def current_key(self):
        w = self.stack.currentWidget()
        return next(k for k, p in self.pages.items() if p is w)

    def switch_page(self, key):
        self.stack.setCurrentWidget(self.pages[key])
        for b, k in zip(self.nav_buttons, self.nav_keys):
            b.setChecked(k == key)
        if key == "archive":
            self.archive_page.refresh()
        elif key == "backup":
            self.backup_page.refresh_count()

    def read_file(self, path):
        self.switch_page("reader")
        self.smart_page.analyze(path)

    def read_files(self, paths):
        """عدة ملفات (أو مجلد مُفلَت): تُضاف إلى قائمة الانتظار ويُفتح أولها."""
        self.switch_page("reader")
        self.smart_page.add_files(paths)

    def choose_and_read(self):
        from PySide6.QtWidgets import QFileDialog
        paths, _ = QFileDialog.getOpenFileNames(self, "اختيار كتاب أو أكثر", "", FILE_FILTER)
        if paths:
            self.read_files(paths)

    def _focus_search(self):
        self.switch_page("archive")
        self.archive_page.keyword_edit.setFocus()

    def go_to_edit(self, row):
        self.add_page.load_for_edit(row)
        self.switch_page("add")

    def refresh_data(self):
        """تحديث الأرشيف واللوحة دون مغادرة الصفحة الحالية (حفظ دفعة الكتب)."""
        self.archive_page.refresh()
        self.backup_page.refresh_count()
        self.dashboard_page.refresh()

    def after_data_change(self):
        self.refresh_data()
        self.switch_page("archive")

    # ---------------------------------------------------------------- المظهر
    def set_theme(self, name):
        app = QApplication.instance()
        theme.apply_theme(app, name)
        cfg = app_config.load_config()
        cfg["theme"] = name
        app_config.save_config(cfg)
        self.settings_page.set_theme_radio(name)
        self._refresh_chrome()
        # إعادة رسم مؤشرات الحالة والألوان المحسوبة في الصفحات
        for row in self.smart_page.rows.values():
            row.set_status(row.kind, row.status.toolTip())
        self.smart_page.refresh_engine_status()
        self.backup_page.refresh_count()
        self.settings_page.refresh_win_status()

    def toggle_theme(self):
        self.set_theme("light" if theme.current_name() == "dark" else "dark")

    def _refresh_chrome(self):
        dark = theme.current_name() == "dark"
        p = theme.THEMES[theme.current_name()]
        for b in self.nav_buttons:
            ic = b.property("icon_name")
            b.setIcon(theme.icon(ic, p["sidebar_text"]))
        self.theme_btn.setIcon(theme.icon("sun" if dark else "moon", p["sidebar_text"]))
        self.theme_btn.setText("  " + ("الوضع الفاتح" if dark else "الوضع الداكن"))

    # ---------------------------------------------------------------- النموذج المحلي
    def _start_ollama(self):
        if os.environ.get("ARCHIVE_APP_NO_OLLAMA_AUTOSTART"):
            return
        try:
            installed = ollama_runtime.install_bundled_pack(ai_pipeline.app_base_dir())
            if installed:
                cfg = app_config.load_config()
                if not cfg.get("local_model"):
                    cfg["local_model"] = installed
                cfg["use_local_llm"] = True     # حزمة مرفقة بالمثبّت = رغبة صريحة في النموذج
                app_config.save_config(cfg)
        except Exception as e:
            print("تعذر تثبيت حزمة النموذج المرفقة:", e, file=sys.stderr)
        if not app_config.load_config().get("use_local_llm"):
            return                        # الوضع السريع: لا حاجة لتشغيل خادم النموذج
        try:
            self.ollama.ensure_running()
        except Exception:
            pass                          # تظهر الحالة في صفحة القراءة الذكية

    def closeEvent(self, event):
        try:
            self.ollama.stop()
        except Exception:
            pass
        super().closeEvent(event)
