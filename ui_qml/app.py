# -*- coding: utf-8 -*-
"""تشغيل الواجهة الجديدة (QML / Qt Quick): يبني الجسور ويحمّل qml/Main.qml."""

import os
import sys
import threading

from PySide6.QtCore import QUrl
from PySide6.QtGui import QFont
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuickControls2 import QQuickStyle

import config as app_config
from archive_ai import ollama_runtime
from archive_ai import pipeline as ai_pipeline
from database import Database
from ui import theme as widget_theme
from ui_qml import backend
from ui_qml.providers import IconProvider, PageProvider

try:
    from ui._version import VERSION as APP_VERSION      # يُكتب أثناء البناء
except ImportError:
    APP_VERSION = "3.0-dev"


def qml_dir():
    """مكان ملفات QML: بجانب الحزمة، أو داخل مجلد PyInstaller."""
    here = os.path.join(os.path.dirname(os.path.abspath(__file__)), "qml")
    cands = [here, os.path.join(getattr(sys, "_MEIPASS", ""), "ui_qml", "qml")]
    if getattr(sys, "frozen", False):
        exe = os.path.dirname(sys.executable)
        cands += [os.path.join(exe, "_internal", "ui_qml", "qml"), os.path.join(exe, "ui_qml", "qml")]
    for c in cands:
        if os.path.exists(os.path.join(c, "Main.qml")):
            return c
    return here


class QmlApp:
    """يجمع المحرك والجسور (يُستخدم في التشغيل والاختبارات والفحص الذاتي)."""

    def __init__(self, app, db=None, worker_cls=None, load=True):
        QQuickStyle.setStyle("Basic")
        family = widget_theme.load_fonts()
        app.setFont(QFont(family, 10))
        self.qt_app = app
        self.db = db or Database()
        self.engine = QQmlApplicationEngine()
        self.theme_map = backend.make_theme_map("light", family, widget_theme.load_display_font(family))
        self.app = backend.AppBridge(self.db, self.theme_map, APP_VERSION)
        self.page_provider = PageProvider()
        self.app.page_provider = self.page_provider
        self.dashboard = backend.DashboardBridge(self.app)
        self.reader = backend.ReaderBridge(self.app, worker_cls=worker_cls)
        self.editor = backend.EditorBridge(self.app)
        self.archive = backend.ArchiveBridge(self.app, self.editor)
        self.backup = backend.BackupBridge(self.app)
        self.settings = backend.SettingsBridge(self.app)
        self.settings.saved.connect(self.reader.refreshEngine)
        self.settings.saved.connect(self.reader.reloadUnits)
        self.settings.saved.connect(self.editor.reloadUnits)
        self.app.unitsUpdated.connect(self.reader.reloadUnits)
        self.app.unitsUpdated.connect(self.editor.reloadUnits)
        self.app.unitsUpdated.connect(self.settings.reload)
        self.engine.addImageProvider("icon", IconProvider())
        self.engine.addImageProvider("page", self.page_provider)
        ctx = self.engine.rootContext()
        for name, obj in (("Theme", self.theme_map), ("App", self.app), ("Dashboard", self.dashboard),
                          ("Reader", self.reader), ("Editor", self.editor), ("Archive", self.archive),
                          ("Backup", self.backup), ("Settings", self.settings)):
            ctx.setContextProperty(name, obj)
        self.errors = []
        self.engine.warnings.connect(lambda ws: self.errors.extend(w.toString() for w in ws))
        if load:
            self.engine.load(QUrl.fromLocalFile(os.path.join(qml_dir(), "Main.qml")))

    def close(self):
        """إغلاق منظم: يُحذف محرك QML قبل الجسور (تفادياً لأخطاء ربط عند الخروج)."""
        eng = getattr(self, "engine", None)
        if eng is None:
            return
        for w in eng.rootObjects():
            w.close()
        self.engine = None
        eng.deleteLater()
        from PySide6.QtCore import QCoreApplication, QEvent
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    @property
    def window(self):
        roots = self.engine.rootObjects() if self.engine else []
        return roots[0] if roots else None


def _start_ollama(ollama):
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
    cfg = app_config.load_config()
    if not (cfg.get("use_local_llm") or cfg.get("use_vision")):
        return
    try:
        ollama.ensure_running()
    except Exception:
        pass


def run(app):
    qa = QmlApp(app)
    if qa.window is None:
        raise RuntimeError("تعذر تحميل الواجهة:\n" + "\n".join(qa.errors))
    ollama = ollama_runtime.shared(ai_pipeline.app_base_dir())
    threading.Thread(target=_start_ollama, args=(ollama,), daemon=True).start()
    app.aboutToQuit.connect(lambda: _safe_stop(ollama))
    app.aboutToQuit.connect(qa.close)
    app._qml_app = qa              # إبقاء المراجع حية
    return app.exec()


def _safe_stop(ollama):
    try:
        ollama.stop()
    except Exception:
        pass
