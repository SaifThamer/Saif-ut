# -*- coding: utf-8 -*-
"""اختبار دخان لصفحة «القراءة الذكية للكتب» دون شاشة (offscreen) ودون نموذج لغوي."""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QtWidgets = pytest.importorskip("PyQt5.QtWidgets")

from conftest import ARABIC_FONT as NASKH  # noqa: E402

pytestmark = pytest.mark.skipif(NASKH is None, reason="خط عربي غير متوفر")


@pytest.fixture
def app_env(tmp_path, monkeypatch):
    monkeypatch.setenv("ARCHIVE_APP_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("ARCHIVE_APP_NO_OLLAMA_AUTOSTART", "1")
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    import config
    cfg = config.load_config()
    cfg.update(ollama_url="http://127.0.0.1:1", own_org_names=["وزارة التخطيط النموذجية"])
    config.save_config(cfg)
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


def test_cloud_feature_hidden_and_nav(app_env):
    app, w, _ = app_env
    assert w.nav_buttons[0].text() == "القراءة الذكية للكتب"
    w.switch_page(4)
    assert w.stack.currentWidget() is w.smart_page and w.nav_buttons[0].isChecked()
    assert not w.settings_page.cloud_box.isVisibleTo(w.settings_page)


def test_analyze_review_and_save(app_env, monkeypatch):
    app, w, tmp = app_env
    from archive_ai import pipeline, store
    from ui import smart_reader_page as srp
    page = w.smart_page
    path = _pdf(tmp)
    res = pipeline.analyze(path, page.settings(), [])
    page._on_done(res)
    assert page.e_number.text() == "45/ت/2026" and page.e_date.text() == "2026-03-15"
    assert page.rows["document_number"].kind == "ok"
    assert page.e_subject.text() == "صيانة المباني"       # الاستخراج السريع بلا نموذج
    assert page.rows["subject"].kind == "ok"
    assert page.e_sender.text() == "وزارة التخطيط النموذجية"
    assert page.save_btn.isEnabled()

    # رفض التأكيد ← لا حفظ
    monkeypatch.setattr(srp.ConfirmReviewDialog, "exec_", lambda self: QtWidgets.QDialog.Rejected)
    page.save()
    assert w.db.count() == 0 and store.schema_version(w.db.db_path) == 0

    page.e_subject.setText("صيانة المباني")
    monkeypatch.setattr(srp.ConfirmReviewDialog, "exec_", lambda self: QtWidgets.QDialog.Accepted)
    monkeypatch.setattr(srp.QMessageBox, "question", lambda *a, **k: srp.QMessageBox.Yes)
    monkeypatch.setattr(srp.QMessageBox, "information", lambda *a, **k: None)
    page.save()
    row = w.db.get_all()[0]
    assert row["subject"] == "صيانة المباني" and row["review_status"] == "reviewed"
    assert page.result is None                             # الصفحة فُرّغت بعد الحفظ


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
    res = pipeline.analyze(_pdf(tmp), page.settings(), [])
    page._on_done(res)
    page.e_subject.setText("موضوع مختصر")
    monkeypatch.setattr(srp.ConfirmReviewDialog, "exec_", lambda self: QtWidgets.QDialog.Accepted)
    monkeypatch.setattr(srp.QMessageBox, "question", lambda *a, **k: srp.QMessageBox.Yes)
    monkeypatch.setattr(srp.QMessageBox, "information", lambda *a, **k: None)
    page.save()
    ap = w.archive_page
    ap.date_from.setDate(ap.date_from.minimumDate())
    ap.date_to.setDate(ap.date_to.maximumDate())
    ap.keyword_edit.setText("المبانى")          # موجودة في نص الكتاب فقط، وبألف مقصورة
    ap.do_search()
    assert ap.table.rowCount() == 1
