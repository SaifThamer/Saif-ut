# -*- coding: utf-8 -*-
"""اختبارات الواجهة الجديدة (Qt Quick / QML) دون شاشة وببيانات وهمية فقط."""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_BACKEND", "software")
QtWidgets = pytest.importorskip("PySide6.QtWidgets")
pytest.importorskip("PySide6.QtQuick")

from conftest import ARABIC_FONT as NASKH  # noqa: E402
from test_smart_reader_ui import SyncWorker, _pdf  # noqa: E402

pytestmark = pytest.mark.skipif(NASKH is None, reason="خط عربي غير متوفر")
PAGES = ["home", "reader", "add", "archive", "backup", "settings"]


@pytest.fixture
def qa(tmp_path, monkeypatch):
    monkeypatch.setenv("ARCHIVE_APP_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("ARCHIVE_APP_NO_OLLAMA_AUTOSTART", "1")
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    import config
    cfg = config.load_config()
    cfg.update(ollama_url="http://127.0.0.1:1", own_org_names=["وزارة التخطيط النموذجية"])
    config.save_config(cfg)
    from ui_qml.app import QmlApp
    q = QmlApp(app, worker_cls=SyncWorker)
    q.tmp = tmp_path
    q.toasts = []
    q.app.notify.connect(lambda kind, title, text: q.toasts.append((kind, title)))
    yield q
    q.close()


def _form(**kw):
    from ui_qml import logic
    f = logic.empty_form()
    f.update(direction="incoming", number="12/ت/2026", date="2026-03-15", subject="صيانة المباني")
    f["levels"] = dict(f["levels"], ministry="وزارة التخطيط النموذجية", directorate="دائرة الخدمات")
    f.update(kw)
    return f


# ------------------------------------------------------------ التحميل والتنقل
def test_qml_loads_all_pages_without_errors(qa):
    app = QtWidgets.QApplication.instance()
    w = qa.window
    assert w is not None and qa.errors == []
    assert w.objectName() == "mainWindow"
    for k in PAGES:
        w.setProperty("page", k)
        app.processEvents()
        assert w.property("page") == k
    qa.app.toggleTheme()
    app.processEvents()
    assert qa.theme_map.value("dark") is True
    qa.app.toggleTheme()
    assert qa.errors == []


def test_theme_choice_persists(qa):
    import config
    qa.app.setTheme("dark")
    assert config.load_config()["theme"] == "dark"
    assert qa.theme_map.value("bg") == qa.theme_map.value("bg")   # الخريطة قابلة للقراءة
    qa.app.setTheme("light")
    assert config.load_config()["theme"] == "light"


# ------------------------------------------------------------ منطق النماذج
def test_validate_rules():
    from ui_qml import logic
    _, err = logic.validate(_form(direction=""))
    assert err and "وارد" in err
    _, err = logic.validate(_form(date="99/99/2026"))
    assert err
    v, err = logic.validate(_form(date="15/3/2026"))
    assert err is None and v["letter_date"] == "2026-03-15"
    empty = logic.empty_form()
    empty["direction"] = "misc"
    _, err = logic.validate(empty)
    assert err                                              # لا رقم ولا عنوان ولا جهة


def test_dashboard_stats_counts():
    from datetime import datetime
    from ui_qml import logic
    rows = [{"sender_type": "وزارة", "direction": "incoming", "letter_date": "2026-01-02",
             "created_at": "2026-12-01 10:00"},
            {"sender_type": "وزارة", "direction": "outgoing", "letter_date": "2025-05-05",
             "created_at": "2026-11-01 10:00"},
            {"sender_type": "قسم", "direction": "incoming", "letter_date": "2026-07-07",
             "created_at": "2026-12-03 10:00"}]
    s = logic.dashboard_stats(rows, now=datetime(2026, 12, 19, 9))
    assert (s["total"], s["month"], s["year"]) == (3, 2, 2)
    assert (s["incoming"], s["outgoing"], s["misc"]) == (2, 1, 0)
    assert s["topType"] == "وزارة" and s["topCount"] == 2
    assert s["greeting"] == "صباح الخير"


# ------------------------------------------------------------ القراءة الذكية
def test_reader_queue_review_and_save_flow(qa):
    from archive_ai import store
    r = qa.reader
    a = _pdf(qa.tmp, "a.pdf", number="45/ت/2026", subject="صيانة المباني")
    b = _pdf(qa.tmp, "b.pdf", number="46/ت/2026", subject="تجهيز القرطاسية")
    assert r.add_files([a, b]) == 2
    assert r.reviewOpen and r.counts["pending"] == 2
    form = r.form
    assert form["number"] == "45/ت/2026" and form["date"] == "2026-03-15"
    assert form["subject"] == "صيانة المباني"
    assert form["levels"]["ministry"] == "وزارة التخطيط النموذجية"
    assert r.fieldStatus["document_number"]["kind"] == "ok"
    assert r.showSource("document_number") is True and 0 <= r.highlight["y"] <= 1

    # التكرار داخل القائمة مرفوض
    assert r.add_files([a]) == 0 and r.counts["total"] == 2

    # لا حفظ قبل الضغط على «حفظ»
    assert qa.db.count() == 0
    prep = r.prepareSave(form)
    assert prep["error"] == "" and prep["needsMigration"] is True
    assert store.schema_version(qa.db.db_path) == 0         # لا ترحيل قبل الموافقة
    res = r.commitSave(form)
    assert res["ok"], res
    row = qa.db.get_all()[0]
    assert row["subject"] == "صيانة المباني" and row["review_status"] == "reviewed"
    assert row["direction"] == form["direction"] == "outgoing"   # الجهة من «أسماء جهتنا»

    # فُتح الكتاب التالي تلقائياً
    assert r.reviewOpen and r.form["number"] == "46/ت/2026"
    assert [it["status"] for it in r.queueItems] == ["saved", "current"]
    assert qa.dashboard.stats["total"] == 1 and len(qa.archive.rows) == 1

    # الملف المحفوظ لا يُضاف مجدداً
    r.removeIndex(0)
    assert r.add_files([a]) == 0
    assert any(kind == "warn" for kind, _ in qa.toasts)


def test_closing_review_keeps_book_pending_and_skip(qa):
    r = qa.reader
    a = _pdf(qa.tmp, "a.pdf", number="45/ت/2026")
    b = _pdf(qa.tmp, "b.pdf", number="46/ت/2026")
    r.add_files([a, b])
    r.closeReview()
    assert not r.reviewOpen and qa.db.count() == 0
    assert [it["status"] for it in r.queueItems] == ["pending", "pending"]
    r.openNext()
    assert r.reviewOpen and r.form["number"] == "45/ت/2026"     # من الذاكرة دون إعادة قراءة
    r.skipCurrent()
    assert r.form["number"] == "46/ت/2026"
    assert [it["status"] for it in r.queueItems] == ["skipped", "current"]
    r.clearFinished()
    assert [it["status"] for it in r.queueItems] == ["current"]
    assert qa.db.count() == 0


def test_reader_rejects_invalid_form(qa):
    r = qa.reader
    r.add_files([_pdf(qa.tmp)])
    assert r.prepareSave(dict(r.form, direction=""))["error"]
    assert r.commitSave(dict(r.form, date="xx"))["ok"] is False
    assert qa.db.count() == 0


# ------------------------------------------------------------ الإضافة والتعديل والأرشيف
def test_editor_insert_edit_and_learn_units(qa):
    import config
    e = qa.editor
    loaded = []
    e.formLoaded.connect(loaded.append)
    assert e.prepareSave(_form())["error"] == ""
    assert e.commitSave(_form())["ok"]
    assert qa.db.count() == 1
    row = qa.db.get_all()[0]
    assert row["sender_name"] == "وزارة التخطيط النموذجية - دائرة الخدمات"
    assert "دائرة الخدمات" in config.load_config()["org_units"]["directorate"]

    qa.archive.edit(int(row["id"]))
    assert e.editingId == int(row["id"]) and loaded[-1]["subject"] == "صيانة المباني"
    assert e.commitSave(dict(loaded[-1], subject="صيانة محدثة"))["ok"]
    assert qa.db.count() == 1 and qa.db.get_all()[0]["subject"] == "صيانة محدثة"
    assert e.editingId == -1


def test_archive_search_filter_sort_delete(qa):
    e, a = qa.editor, qa.archive
    e.commitSave(_form(number="1", subject="طلب صيانة", date="2026-01-10"))
    e.commitSave(_form(number="2", subject="تقرير شهري", direction="outgoing", date="2026-02-10"))
    e.commitSave(_form(number="3", subject="تعميم", direction="misc", date="2026-03-10"))
    assert len(a.rows) == 3 and a.rows[0]["number"] == "3"        # الأحدث أولاً
    a.search({"keyword": "صيانة"})
    assert [r["number"] for r in a.rows] == ["1"]
    a.search({"direction": "outgoing"})
    assert [r["directionText"] for r in a.rows] == ["صادر"]
    a.search({"useDates": True, "dateFrom": "2026-02-01", "dateTo": "2026-12-31"})
    assert sorted(r["number"] for r in a.rows) == ["2", "3"]
    a.search({})
    a.sortBy("date")
    assert a.sortKey == "date" and a.rows[0]["date"] == "2026-03-10"
    a.sortBy("date")
    assert a.rows[0]["date"] == "2026-01-10"
    a.deleteLetter(int(a.rows[0]["id"]))
    assert qa.db.count() == 2 and len(a.rows) == 2


def test_settings_save_merges_config(qa):
    import config
    s = qa.settings
    d = dict(s.data)
    d["ownNames"] = "دائرة الاختبار\nقسم التجربة"
    d["levels"] = {"section": "قسم أ\nقسم أ\nقسم ب"}
    d["defaultMinistry"] = "  وزارة   وهمية "
    assert s.save(d)
    cfg = config.load_config()
    assert cfg["own_org_names"] == ["دائرة الاختبار", "قسم التجربة"]
    assert cfg["org_units"]["section"] == ["قسم أ", "قسم ب"]
    assert cfg["default_ministry"] == "وزارة وهمية"
    assert cfg["ollama_url"] == "http://127.0.0.1:1"               # بقية الإعدادات لم تُفقد
    assert "قسم ب" in qa.reader.units["section"]                  # الجسور تحدّثت بعد الحفظ


def test_save_has_no_confirmation_dialogs(qa):
    """الحفظ مباشرة بعد الضغط على «حفظ»: لا نافذة تأكيد ولا نافذة تحديث القاعدة."""
    import sqlite3
    from PySide6.QtCore import QObject
    w = qa.window
    assert w.findChild(QObject, "confirmSave") is None
    # قاعدة بلا جدول letters (حذفُه هنا في ملف اختبار مؤقت فقط) — الحفظ ينجح
    with sqlite3.connect(qa.db.db_path) as c:
        c.execute("DROP TABLE letters")
    r = qa.reader
    r.add_files([_pdf(qa.tmp)])
    res = r.commitSave(r.form)
    assert res["ok"], res
    assert qa.db.count() == 1


def test_typed_level_name_is_added_to_dropdown(qa):
    import config
    assert qa.app.addUnit("section", "  قسم   التجربة ")
    assert not qa.app.addUnit("section", "قسم التجربة")          # لا تكرار
    assert not qa.app.addUnit("bogus", "x")
    assert "قسم التجربة" in config.load_config()["org_units"]["section"]
    assert "قسم التجربة" in qa.reader.units["section"]
    assert "قسم التجربة" in qa.editor.units["section"]
    assert any(lv["key"] == "section" and "قسم التجربة" in lv["text"] for lv in qa.settings.data["levels"])


# ------------------------------------------------------------ العرض والطباعة والتنزيل والمشاركة
def test_view_print_download_share_saved_letter(qa, monkeypatch):
    import pymupdf
    from ui_qml import backend, letter_export as lx
    r = qa.reader
    r.add_files([_pdf(qa.tmp, "a.pdf")])
    assert r.commitSave(r.form)["ok"]
    lid = int(qa.archive.rows[0]["id"])

    qa.archive.viewLetter(lid)
    v = qa.archive.viewer
    assert v["hasFile"] and v["pageCount"] == 1 and v["fileName"] == "a.pdf"
    assert v["token"] in qa.page_provider.paths
    assert any(f["value"] == "صيانة المباني" for f in v["fields"])

    # الطباعة: تُوجَّه إلى ملف PDF بدل الطابعة
    out = str(qa.tmp / "printed.pdf")
    monkeypatch.setattr(backend, "_ask_printer", lambda title: lx.pdf_printer(out))
    assert qa.archive.printLetter(lid)
    with pymupdf.open(out) as d:
        assert d.page_count == 1

    # التنزيل: نسخة مطابقة للأصل
    dl = str(qa.tmp / "نسخة.pdf")
    monkeypatch.setattr(backend, "_ask_save_path", lambda *a: dl)
    assert qa.archive.downloadLetter(lid) == dl
    path, _ = lx.letter_file(qa.db.db_path, lid)
    assert open(dl, "rb").read() == open(path, "rb").read()

    # المشاركة: الملف في الحافظة
    assert qa.archive.copyLetterFile(lid)
    urls = QtWidgets.QApplication.clipboard().mimeData().urls()
    assert [os.path.normpath(u.toLocalFile()) for u in urls] == [os.path.normpath(path)]
    QtWidgets.QApplication.clipboard().clear()      # تفادي إفراغ الحافظة عند خروج المفسّر (ويندوز)


def test_manual_letter_uses_details_card(qa, monkeypatch):
    import pymupdf
    from ui_qml import backend
    assert qa.editor.commitSave(_form())["ok"]
    lid = int(qa.archive.rows[0]["id"])
    qa.archive.viewLetter(lid)
    assert qa.archive.viewer["hasFile"] is False
    dl = str(qa.tmp / "بطاقة.pdf")
    monkeypatch.setattr(backend, "_ask_save_path", lambda *a: dl)
    assert qa.archive.downloadLetter(lid) == dl
    with pymupdf.open(dl) as d:
        import unicodedata
        text = unicodedata.normalize("NFKC", d[0].get_text())
        assert d.page_count == 1 and "صيانة المباني" in text and "بيانات كتاب" in text
    assert qa.archive.copyLetterFile(lid)
    shared = QtWidgets.QApplication.clipboard().mimeData().urls()[0].toLocalFile()
    assert shared.endswith(".pdf") and os.path.exists(shared)
    QtWidgets.QApplication.clipboard().clear()


def test_queue_remove_and_clear_all(qa):
    r = qa.reader
    a, b, c = (_pdf(qa.tmp, f"{n}.pdf", number=f"{i}/ت/2026") for i, n in enumerate("abc", 1))
    r.add_files([a, b, c])
    assert r.reviewOpen and [it["status"] for it in r.queueItems] == ["current", "pending", "pending"]
    r.removeIndex(1)                                    # حذف كتاب بانتظار الحفظ
    assert [it["name"] for it in r.queueItems] == ["a.pdf", "c.pdf"]
    r.removeIndex(0)                                    # حذف الكتاب المفتوح يغلق نافذة المراجعة
    assert not r.reviewOpen and [it["name"] for it in r.queueItems] == ["c.pdf"]
    r.add_files([a, b])
    r.clearAll()
    assert r.queueItems == [] and not r.reviewOpen and r.counts["total"] == 0
    assert qa.db.count() == 0                           # الأرشيف لم يُمس
    assert r.add_files([a]) == 1                        # يمكن إضافتها من جديد


def test_queue_delete_button_is_clickable(qa):
    """زر الحذف في القائمة لم يعد مغطّى بمنطقة فتح الكتاب (اتجاه RTL)."""
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtTest import QTest
    app = QtWidgets.QApplication.instance()
    w = qa.window
    w.setProperty("page", "reader")
    qa.reader.add_files([_pdf(qa.tmp, "a.pdf"), _pdf(qa.tmp, "b.pdf", number="2/ت/2026")], open_first=False)
    QTest.qWait(300)

    def walk(it):
        yield it
        for ch in it.childItems():
            yield from walk(ch)
    btns = [o for o in walk(w.contentItem()) if o.objectName() == "queueRemove" and o.isVisible()]
    assert len(btns) == 2
    p = btns[1].mapToScene(QPointF(btns[1].width() / 2, btns[1].height() / 2)).toPoint()
    QTest.mouseClick(w, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, p)
    app.processEvents()
    assert [it["name"] for it in qa.reader.queueItems] == ["a.pdf"]
    assert not qa.reader.reviewOpen                     # لم يُفتح كتاب بدل الحذف


def test_archive_delete_allows_readding_file(qa):
    r = qa.reader
    a = _pdf(qa.tmp, "a.pdf")
    r.add_files([a])
    assert r.commitSave(r.form)["ok"]
    lid = int(qa.archive.rows[0]["id"])
    qa.archive.deleteLetter(lid)
    assert qa.db.count() == 0 and qa.archive.rows == []
    r.clearAll()
    assert r.add_files([a]) == 1                        # الملف لم يعد «محفوظاً سابقاً»
    assert r.commitSave(r.form)["ok"] and qa.db.count() == 1


def test_review_rotate_rereads_and_rotation_is_saved(qa):
    from archive_ai import store
    r = qa.reader
    r.add_files([_pdf(qa.tmp, "rot.pdf")])
    assert r.reviewOpen and r.result.doc.pages[0].rotation == 0
    token = r.docToken
    assert r.rotatePage(1, 90)                       # إعادة قراءة بالتدوير المطلوب
    assert r.reviewOpen and r.result.doc.pages[0].rotation == 90
    assert r.docToken != token
    assert qa.page_provider.rotations[r.docToken] == {1: 90}
    img = qa.page_provider.requestImage(r.docToken + "/1", None, None)
    assert img.width() > img.height()                # الصفحة A4 الطولية صارت عرضية في المعاينة
    assert r.rotatePage(1, -90) and r.result.doc.pages[0].rotation == 0
    assert r.rotatePage(1, 180)
    assert r.commitSave(r.form)["ok"]
    lid = int(qa.archive.rows[0]["id"])
    assert store.page_rotations(qa.db.db_path, lid) == {1: 180}


def test_viewer_rotation_applies_to_print_download_share(qa, monkeypatch):
    import pymupdf
    from archive_ai import store
    from ui_qml import backend, letter_export as lx
    r = qa.reader
    r.add_files([_pdf(qa.tmp, "v.pdf")])
    assert r.commitSave(r.form)["ok"]
    lid = int(qa.archive.rows[0]["id"])
    qa.archive.viewLetter(lid)
    assert qa.archive.rotateViewerPage(1, 90) == 90
    assert qa.archive.rotateViewerPage(1, 90) == 180
    assert store.page_rotations(qa.db.db_path, lid) == {1: 180}
    assert qa.page_provider.rotations[qa.archive.viewer["token"]] == {1: 180}

    dl = str(qa.tmp / "معتدل.pdf")
    monkeypatch.setattr(backend, "_ask_save_path", lambda *a: dl)
    assert qa.archive.downloadLetter(lid) == dl
    with pymupdf.open(dl) as d:
        assert d[0].rotation == 180                  # تدوير بلا فقدان
    path, _ = lx.letter_file(qa.db.db_path, lid)
    with pymupdf.open(path) as d:
        assert d[0].rotation == 0                    # نسخة الأرشيف الأصلية لم تُمس

    out = str(qa.tmp / "printed.pdf")
    monkeypatch.setattr(backend, "_ask_printer", lambda title: lx.pdf_printer(out))
    assert qa.archive.printLetter(lid)

    assert qa.archive.copyLetterFile(lid)
    urls = QtWidgets.QApplication.clipboard().mimeData().urls()
    shared = urls[0].toLocalFile()
    assert os.path.normpath(shared) != os.path.normpath(path)
    with pymupdf.open(shared) as d:
        assert d[0].rotation == 180
    QtWidgets.QApplication.clipboard().clear()

    assert qa.archive.rotateViewerPage(1, 180) == 0  # العودة للوضع الأصلي تحذف الصف
    assert store.page_rotations(qa.db.db_path, lid) == {}
    assert qa.errors == []


def test_rotated_copy_of_image(tmp_path):
    from PIL import Image
    from ui_qml import letter_export as lx
    src = str(tmp_path / "a.png")
    Image.new("RGB", (40, 20), "white").save(src)
    out = lx.rotated_copy(src, str(tmp_path / "b.png"), {1: 90})
    with Image.open(out) as im:
        assert im.size == (20, 40)
    same = lx.rotated_copy(src, str(tmp_path / "c.png"), {})
    assert open(same, "rb").read() == open(src, "rb").read()


def test_settings_vision_section_and_toggle_persist(qa):
    import config
    from PySide6.QtCore import QObject
    app = QtWidgets.QApplication.instance()
    w = qa.window
    w.setProperty("page", "settings")
    app.processEvents()
    assert w.findChild(QObject, "visionSection") is not None
    d = dict(qa.settings.data)
    assert d["visionInstalled"] is False and d["useVision"] is False
    assert w.findChild(QObject, "visionDownload").property("visible") is True
    d["useVision"] = True
    d["levels"] = {lv["key"]: lv["text"] for lv in d["levels"]}   # كما يرسلها نموذج الواجهة
    assert qa.settings.save(d)
    assert config.load_config()["use_vision"] is True
    from archive_ai import pipeline
    assert pipeline.EngineSettings.from_config(config.load_config()).use_vision is True
    assert qa.errors == []
