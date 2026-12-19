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


def _pdf(tmp_path):
    import pymupdf
    from conftest import html_page
    path = str(tmp_path / "letter.pdf")
    doc = pymupdf.open()
    html_page(doc, '<div dir="rtl" style="font-family:F"><p>وزارة التخطيط النموذجية</p>'
                   "<p>العدد: 45/ت/2026</p><p>التاريخ: 15/3/2026</p>"
                   "<p>م/ صيانة المباني</p></div>", NASKH)
    doc.save(path)
    return path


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
    assert page.e_sender.text() == "وزارة التخطيط النموذجية"
    assert page.e_sender_type.currentText() == "وزارة"
    assert page.save_btn.isEnabled()

    # رفض التأكيد ← لا حفظ ولا ترحيل
    monkeypatch.setattr(srp.ConfirmReviewDialog, "exec", lambda self: Rejected)
    page.save()
    assert w.db.count() == 0 and store.schema_version(w.db.db_path) == 0

    _accept_all(monkeypatch, srp)
    page.save()
    row = w.db.get_all()[0]
    assert row["subject"] == "صيانة المباني" and row["review_status"] == "reviewed"
    assert page.result is None                             # الصفحة فُرّغت بعد الحفظ
    assert w.current_key() == "archive" and w.archive_page.table.rowCount() == 1
    assert w.dashboard_page.t_total.value.text() == "1"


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
    from PySide6.QtCore import QDate
    from ui import archive_pages as ap_mod
    monkeypatch.setattr(ap_mod.ConfirmSaveDialog, "exec", lambda self: Accepted)
    monkeypatch.setattr(ap_mod.QMessageBox, "information", lambda *a, **k: None)
    add = w.add_page
    add.letter_number_edit.setText("77")
    add.sender_name_edit.setText("مديرية الاختبار")
    add.subject_edit.setText("كتاب يدوي")
    add.date_edit.setDate(QDate(2020, 5, 1))
    add.review_and_save()
    assert w.db.count() == 1
    rec = w.db.get_all()[0]
    w.go_to_edit(rec)
    assert w.current_key() == "add" and add.editing_id == rec["id"]
    add.subject_edit.setText("كتاب يدوي معدل")
    add.review_and_save()
    assert w.db.count() == 1 and w.db.get_all()[0]["subject"] == "كتاب يدوي معدل"
    # فترة التاريخ اختيارية: الكتاب القديم يظهر دونها ويختفي عند حصرها بهذه السنة
    ap = w.archive_page
    ap.reset()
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
