# -*- coding: utf-8 -*-
"""
برنامج أرشفة الكتب الرسمية — واجهة PySide6 (Qt 6) وقاعدة بيانات SQLite محلية.
كل القراءة والاستخراج يجري على هذا الجهاز دون إنترنت.

    python main.py                 تشغيل البرنامج
    python main.py --self-test     فحص ذاتي لمحرك القراءة (دون واجهة)
"""

import sys

SENDER_TYPES = ["وزارة", "هيئة", "مديرية", "قسم", "شعبة", "وحدة"]


def main():
    if len(sys.argv) >= 2 and sys.argv[1] == "--self-test":
        import selftest
        sys.exit(selftest.run(sys.argv[2] if len(sys.argv) > 2 else "selftest.json"))

    from PySide6.QtWidgets import QApplication

    import config as app_config
    from ui import theme
    from ui.main_window import MainWindow

    app = QApplication(sys.argv)
    app.setApplicationName("الأرشيف الرسمي")
    theme.setup_app(app, app_config.load_config().get("theme", "light"))
    window = MainWindow()
    window.show()
    sys.exit(app.exec())


def __getattr__(name):            # توافق: main.MainWindow كما في الإصدارات السابقة
    if name == "MainWindow":
        from ui.main_window import MainWindow
        return MainWindow
    raise AttributeError(name)


if __name__ == "__main__":
    main()
