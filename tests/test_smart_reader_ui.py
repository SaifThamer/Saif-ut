# -*- coding: utf-8 -*-
"""اختبارات دخان للواجهة الجديدة (PySide6) دون شاشة (offscreen) ودون نموذج لغوي."""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QtWidgets = pytest.importorskip("PySide6.QtWidgets")

from conftest import ARABIC_FONT as NASKH  # noqa: E402

pytestmark = pytest.mark.skipif(NASKH is None, reason="خط عربي غير متوفر")
Accepted = QtWidgets.QDialog.DialogCode.Accepted
Rejected = QtWidgets.QDialog.DialogCode.Rejected
YES = QtWidgets.QMessageBox.StandardButton.Yes


@pytest.fixture
def app_env(tmp_path, monkeypatch):
    monkeypatch.setenv("ARCHIVE_APP_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("ARCHIVE_APP_NO_OLLAMA_AUTOSTART", "1")
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    import config
    cfg = config.load_config()
    cfg.update(ollama_url="http://127.0.0.1:1", own_org_names=["وزارة التخطيط النموذجية"])
    config.save_config(cfg)
    from ui import theme
    theme.setup_app(app, "light")
    import main
    w = main.MainWindow()
    yield app, w, tmp_path
    w.close()


def _pdf(tmp_path, name="letter.pdf", number="45/ت/2026", subject="صيانة المباني"):
    import pymupdf
    from conftest import html_page
    path = str(tmp_path / name)
    doc = pymupdf.open()
    html_page(doc, '<div dir="rtl" style="font-family:F"><p>وزارة التخطيط النموذجية</p>'
                   f"<p>العدد: {number}</p><p>التاريخ: 15/3/2026</p>"
                   f"<p>م/ {subject}</p></div>", NASKH)
    doc.save(path)
    return path


class _Sig:
    def __init__(self):
        self.slots = []

    def connect(self, fn):
        self.slots.append(fn)

    def emit(self, *a):
        for fn in self.slots:
            fn(*a)


class SyncWorker:
    """بديل متزامن لـ AnalyzeWorker داخل الاختبارات (نفس الاستخراج الحقيقي، دون خيوط)."""
    def __init__(self, path, settings, existing):
        import threading
        self.path, self.settings, self.existing = path, settings, existing
        self.progress, self.finished_ok, self.failed = _Sig(), _Sig(), _Sig()
        self.cancel_event = threading.Event()

    def start(self):
        from archive_ai import pipeline
        self.finished_ok.emit(pipeline.analyze(self.path, self.settings, self.existing))

    def isRunning(self):
        return False


def _accept_all(monkeypatch, srp):
    monkeypatch.setattr(srp.ConfirmReviewDialog, "exec", lambda self: Accepted)
    monkeypatch.setattr(srp.QMessageBox, "question", lambda *a, **k: YES)
    monkeypatch.setattr(srp.QMessageBox, "information", lambda *a, **k: None)


def test_navigation_and_cloud_hidden(app_env):
    app, w, _ = app_env
    assert w.current_key() == "home"
    assert [b.text().strip() for b in w.nav_buttons][:2] == ["الرئيسية", "القراءة الذكية للكتب"]
    w.switch_page("reader")
    assert w.stack.currentWidget() is w.smart_page and w.nav_buttons[1].isChecked()
    assert not w.nav_buttons[0].isChecked()
    assert not w.settings_page.cloud_box.isVisibleTo(w.settings_page)
    assert not w.add_page.ai_card.isVisibleTo(w.add_page)


def test_analyze_review_and_save(app_env, monkeypatch):
    app, w, tmp = app_env
    from archive_ai import pipeline, store
    from ui import smart_reader_page as srp
    page = w.smart_page
    res = pipeline.analyze(_pdf(tmp), page.settings(), [])
    page._on_done(res)
    assert page.e_number.text() == "45/ت/2026" and page.e_date.text() == "2026-03-15"
    assert page.rows["document_number"].kind == "ok"
    assert page.e_subject.text() == "صيانة المباني"       # الاستخراج السريع بلا نموذج
    assert page.rows["subject"].kind == "ok"
    assert page.form.level_values()["ministry"] == "وزارة التخطيط النموذجية"
    assert page.form.sender_text() == "وزارة التخطيط النموذجية"
    assert page.form.direction() in ("incoming", "outgoing")
    assert page.save_btn.isEnabled()

    # رفض التأكيد ← لا حفظ ولا ترحيل
    monkeypatch.setattr(srp.ConfirmReviewDialog, "exec", lambda self: Rejected)
    page.save()
    assert w.db.count() == 0 and store.schema_version(w.db.db_path) == 0

    _accept_all(monkeypatch, srp)
    page.save()
    row = w.db.get_all()[0]
    assert row["subject"] == "صيانة المباني" and row["review_status"] == "reviewed"
    assert row["sender_name"] == "وزارة التخطيط النموذجية" and row["sender_type"] == "وزارة"
    assert row["direction"] in ("incoming", "outgoing")
    assert page.result is None                             # الصفحة فُرّغت بعد الحفظ
    assert w.archive_page.table.rowCount() == 1            # الأرشيف حُدِّث دون مغادرة الصفحة
    assert w.dashboard_page.t_total.value.text() == "1"


def test_folder_batch_queue_no_duplicates(app_env, monkeypatch):
    import shutil
    app, w, tmp = app_env
    from archive_ai import store
    from ui import smart_reader_page as srp
    from ui.widgets import folder_documents
    monkeypatch.setattr(srp, "AnalyzeWorker", SyncWorker)
    infos = []
    _accept_all(monkeypatch, srp)
    monkeypatch.setattr(srp.QMessageBox, "information", lambda *a, **k: infos.append(a[2]))
    folder = tmp / "inbox"
    folder.mkdir()
    a = _pdf(folder, "a.pdf", "11/ت/2026", "الكتاب الأول")
    _pdf(folder, "b.pdf", "22/ت/2026", "الكتاب الثاني")
    shutil.copy(a, folder / "c_copy.pdf")                # نفس الملف باسم آخر
    (folder / "x.txt").write_text("x")
    w.switch_page("reader")
    page = w.smart_page
    files = folder_documents(str(folder))
    assert [os.path.basename(f) for f in files] == ["a.pdf", "b.pdf", "c_copy.pdf"]
    assert page.add_files(files) == 2
    assert infos and "مكرر" in infos[-1]
    assert page.e_number.text() == "11/ت/2026"           # فُتح الأول وملئت حقوله تلقائياً
    assert page.review_dlg.isVisible()                   # في نافذة مراجعة مستقلة
    assert page.add_files(files) == 0                    # لا يتكرر ما بانتظار الحفظ
    assert len(page.queue) == 2

    page.save()                                          # يحفظ ويفتح التالي تلقائياً
    assert w.current_key() == "reader"
    assert page.queue[0]["status"] == srp.Q_SAVED
    assert page.e_number.text() == "22/ت/2026" and page.review_dlg.isVisible()
    page.save()
    assert not page.review_dlg.isVisible()               # اختفت النافذة بعد حفظ الأخير
    assert w.db.count() == 2 and all(it["status"] == srp.Q_SAVED for it in page.queue)
    assert page.result is None

    # ملف محفوظ سابقاً لا يُضاف مرة أخرى (حتى في جلسة جديدة)
    page.queue.clear()
    assert page.add_files([a]) == 0 and "محفوظ" in infos[-1]
    assert len(store.saved_hashes(w.db.db_path)) == 2


def test_confirm_dialog_requires_checkbox(app_env):
    from ui.smart_reader_page import ConfirmReviewDialog
    d = ConfirmReviewDialog([("رقم الكتاب", "رسالة")], [])
    assert not d.ok_btn.isEnabled()
    d.check.setChecked(True)
    assert d.ok_btn.isEnabled()


def test_archive_search_uses_full_text(app_env, monkeypatch):
    app, w, tmp = app_env
    from archive_ai import pipeline
    from ui import smart_reader_page as srp
    page = w.smart_page
    page._on_done(pipeline.analyze(_pdf(tmp), page.settings(), []))
    page.e_subject.setText("موضوع مختصر")
    _accept_all(monkeypatch, srp)
    page.save()
    ap = w.archive_page
    ap.keyword_edit.setText("المبانى")          # موجودة في نص الكتاب فقط، وبألف مقصورة
    ap.do_search()
    assert ap.table.rowCount() == 1
    ap.keyword_edit.setText("لا يوجد إطلاقاً")
    ap.do_search()
    assert ap.table.rowCount() == 0
    ap.reset()
    assert ap.table.rowCount() == 1


def test_manual_add_edit_and_date_filter(app_env, monkeypatch):
    app, w, _ = app_env
    from ui import archive_pages as ap_mod
    monkeypatch.setattr(ap_mod.ConfirmSaveDialog, "exec", lambda self: Accepted)
    monkeypatch.setattr(ap_mod.QMessageBox, "information", lambda *a, **k: None)
    monkeypatch.setattr(ap_mod.QMessageBox, "warning", lambda *a, **k: None)
    from ui import smart_reader_page as srp
    monkeypatch.setattr(srp.QMessageBox, "question", lambda *a, **k: YES)
    import config
    add = w.add_page
    f = add.form
    # الترتيب المطلوب: الاتجاه، الرقم، التاريخ، الجهة، إلى، العنوان، الملاحظات
    assert f.ROW_KEYS == ["direction", "document_number", "document_date", "sender", "recipient",
                          "subject", "notes"]
    assert f.levels["ministry"].findText("وزارة الموارد المائية") >= 0
    f.e_number.setText("77")
    f.set_levels({"ministry": "وزارة الموارد المائية", "directorate": "دائرة الاختبار",
                  "section": "قسم التجربة"})
    f.e_subject.setText("كتاب يدوي")
    f.e_date.setText("1/5/2020")
    add.review_and_save()
    assert w.db.count() == 0                     # الاتجاه إجباري: لم يُحفظ شيء
    f.set_direction("outgoing")
    add.review_and_save()
    assert w.db.count() == 1
    rec = w.db.get_all()[0]
    assert rec["direction"] == "outgoing" and rec["letter_date"] == "2020-05-01"
    assert rec["sender_name"] == "وزارة الموارد المائية - دائرة الاختبار - قسم التجربة"
    assert rec["sender_type"] == "قسم"
    # تُضاف الأسماء الجديدة إلى القوائم المنسدلة
    units = config.load_config()["org_units"]
    assert "دائرة الاختبار" in units["directorate"] and "قسم التجربة" in units["section"]
    assert w.settings_page.unit_edits  # محرر القوائم موجود

    w.go_to_edit(rec)
    assert w.current_key() == "add" and add.editing_id == rec["id"]
    assert f.direction() == "outgoing" and f.level_values()["directorate"] == "دائرة الاختبار"
    f.e_subject.setText("كتاب يدوي معدل")
    f.e_recipient.setText("دائرة أخرى")
    add.review_and_save()
    rec = w.db.get_all()[0]
    assert w.db.count() == 1 and rec["subject"] == "كتاب يدوي معدل"
    assert rec["recipient"] == "دائرة أخرى"
    # أعمدة الأرشيف وفلتر الاتجاه
    ap = w.archive_page
    ap.reset()
    assert ap.table.rowCount() == 1
    hdr = [ap.table.horizontalHeaderItem(i).text() for i in range(ap.table.columnCount())]
    assert hdr[1] == "الاتجاه" and "إلى" in hdr
    assert ap.table.item(0, 1).text() == "صادر"
    ap.filter_direction.setCurrentIndex(ap.filter_direction.findData("incoming"))
    assert ap.table.rowCount() == 0
    ap.filter_direction.setCurrentIndex(ap.filter_direction.findData("outgoing"))
    assert ap.table.rowCount() == 1
    ap.reset()
    # فترة التاريخ اختيارية: الكتاب القديم يظهر دونها ويختفي عند حصرها بهذه السنة
    assert ap.table.rowCount() == 1
    ap.date_check.setChecked(True)
    ap.do_search()
    assert ap.table.rowCount() == 0


def test_bundled_arabic_font_loads(app_env):
    app, w, _ = app_env
    from ui import theme
    assert app.font().family() == theme.FONT_FAMILY, theme.font_report


def test_theme_toggle_persists(app_env):
    app, w, _ = app_env
    import config
    from ui import theme
    w.toggle_theme()
    assert theme.current_name() == "dark" and config.load_config()["theme"] == "dark"
    assert w.settings_page.dark_radio.isChecked()
    assert theme.color("bg") in app.styleSheet()
    w.toggle_theme()
    assert theme.current_name() == "light"


def test_drop_zone_accepts_only_documents(app_env, tmp_path):
    from PySide6.QtCore import QMimeData, QUrl
    from ui.widgets import dropped_file
    pdf = _pdf(tmp_path)
    txt = tmp_path / "x.txt"
    txt.write_text("x")
    m = QMimeData()
    m.setUrls([QUrl.fromLocalFile(str(txt)), QUrl.fromLocalFile(pdf)])
    assert dropped_file(m) == os.path.normpath(pdf)
    m2 = QMimeData()
    m2.setUrls([QUrl.fromLocalFile(str(txt))])
    assert dropped_file(m2) is None


def test_engine_compare_dialog_runs(app_env, tmp_path):
    """على غير ويندوز يُقرأ العمودان بـ Tesseract مع تنبيه صريح — المهم أن المسار يعمل دون حفظ."""
    from archive_ai import pipeline
    app, w, _ = app_env
    if not pipeline.make_ocr_engine(pipeline.EngineSettings())[0]:
        pytest.skip("Tesseract غير متوفر")
    import config
    from ui.settings_page import CompareWorker, EngineCompareDialog
    d = EngineCompareDialog(w)
    worker = CompareWorker(_pdf(tmp_path), config.load_config())
    out = {}
    worker.finished_ok.connect(out.update)
    worker.run()                                  # تزامنياً داخل الاختبار
    assert set(out) == {"tesseract", "windows"}
    d._done(out)
    assert d.table.rowCount() >= 9
    assert w.db.count() == 0


def test_dropping_a_folder_expands_to_its_documents(app_env, tmp_path):
    from PySide6.QtCore import QMimeData, QUrl
    from ui.widgets import dropped_files
    folder = tmp_path / "box"
    folder.mkdir()
    a = _pdf(folder, "a.pdf")
    (folder / "note.txt").write_text("x")
    m = QMimeData()
    m.setUrls([QUrl.fromLocalFile(str(folder))])
    assert dropped_files(m) == [os.path.normpath(a)]


def test_closing_review_window_keeps_book_pending(app_env, monkeypatch):
    app, w, tmp = app_env
    from ui import smart_reader_page as srp
    monkeypatch.setattr(srp, "AnalyzeWorker", SyncWorker)
    _accept_all(monkeypatch, srp)
    page = w.smart_page
    a = _pdf(tmp, "a.pdf", "11/ت/2026")
    page.add_files([a])
    assert page.review_dlg.isVisible()
    page.review_dlg.reject()                             # «إغلاق دون حفظ»
    assert not page.review_dlg.isVisible() and w.db.count() == 0
    assert page.queue[0]["status"] == srp.Q_PENDING and a in page.cache
    page.open_next()                                     # يُفتح فوراً من الذاكرة
    assert page.review_dlg.isVisible() and page.e_number.text() == "11/ت/2026"
    page.save()
    assert w.db.count() == 1 and not page.review_dlg.isVisible()
