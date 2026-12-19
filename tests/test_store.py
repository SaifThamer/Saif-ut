# -*- coding: utf-8 -*-
import os
import sqlite3

import pytest

from archive_ai import store
from archive_ai.models import DocumentText, PageText, TextLine
from database import Database


def _legacy_db(tmp_path):
    """قاعدة بيانات بمخطط البرنامج الأصلي وفيها سجلات يدوية."""
    path = str(tmp_path / "data" / "archive.db")
    os.makedirs(os.path.dirname(path))
    db = Database(path)
    db.add_letter("١٢/س", "وزارة", "وزارة المالية", "2025-01-05", "طلب قديم", "يدوي")
    db.add_letter("77", "هيئة", "هيئة النزاهة", "2025-02-01", "متابعة", "")
    return path, db


def _doc(path):
    page = PageText(page_no=1, method="ocr", text="العدد: ٤٥/ت\nم/ صيانة المباني الحكومية",
                    lines=[TextLine(text="العدد: ٤٥/ت", confidence=0.9)], ocr_confidence=0.9,
                    language="ar", ocr_engine="tesseract")
    return DocumentText(source_path=path, file_type="pdf", page_count=1, pages=[page], language="ar")


def _rec(**kw):
    base = dict(letter_number="٤٥/ت", letter_date="2026-03-15", sender_name="وزارة التخطيط",
                subject="صيانة المباني الحكومية", document_type="official_letter")
    base.update(kw)
    return store.ReviewedRecord(**base)


def test_migration_is_additive_and_backed_up(tmp_path):
    path, db = _legacy_db(tmp_path)
    before = [tuple(r) for r in db.get_all()]
    backup = store.migrate(path)
    assert backup and os.path.exists(backup)
    # النسخة الاحتياطية تطابق المخطط القديم والبيانات
    with sqlite3.connect(backup) as b:
        assert b.execute("SELECT COUNT(*) FROM letters").fetchone()[0] == 2
        assert not b.execute("SELECT 1 FROM sqlite_master WHERE name='documents'").fetchone()
    # السجلات القديمة لم تتغير، والأعمدة الجديدة NULL
    after = db.get_all()
    assert [tuple(r)[:9] for r in after] == before
    assert all(r["review_status"] is None for r in after)
    assert store.schema_version(path) == store.SCHEMA_VERSION
    # البرنامج الأصلي ما زال يعمل على القاعدة المرحَّلة
    db.add_letter("1", "قسم", "قسم الحسابات", "2026-01-01", "س", "")
    assert db.count() == 3
    assert db.search(keyword="النزاهة")[0]["letter_number"] == "77"
    # الترحيل مرة ثانية لا يفعل شيئاً
    assert store.migrate(path) is None


def test_save_requires_confirmation_and_migration(tmp_path):
    path, _ = _legacy_db(tmp_path)
    f = tmp_path / "in.pdf"
    f.write_bytes(b"%PDF-1.4 test")
    with pytest.raises(store.StoreError):
        store.save_reviewed(path, str(f), _rec(), _doc(str(f)), user_confirmed=True)
    store.migrate(path)
    with pytest.raises(store.StoreError):
        store.save_reviewed(path, str(f), _rec(), _doc(str(f)), user_confirmed=False)


def test_save_reviewed_and_search(tmp_path):
    path, db = _legacy_db(tmp_path)
    store.migrate(path)
    f = tmp_path / "in.pdf"
    f.write_bytes(b"%PDF-1.4 test")
    lid = store.save_reviewed(path, str(f), _rec(), _doc(str(f)), model="m", user_confirmed=True)
    row = db.get_by_id(lid)
    assert row["letter_number"] == "٤٥/ت" and row["review_status"] == "reviewed"
    with sqlite3.connect(path) as c:
        stored, sha = c.execute("SELECT stored_path, sha256 FROM documents WHERE letter_id=?",
                                (lid,)).fetchone()
        assert c.execute("SELECT COUNT(*) FROM document_pages").fetchone()[0] == 1
    assert os.path.exists(stored) and open(stored, "rb").read() == f.read_bytes()
    assert os.path.exists(str(f))                                # الأصل لم يُنقل
    # البحث بعد التطبيع: «الحكوميه» بالهاء و«المبانى» بالألف المقصورة
    assert lid in store.full_text_search(path, "المبانى الحكوميه")
    store.rebuild_fts(path)
    assert store.full_text_search(path, "النزاهة")              # السجلات اليدوية مفهرسة أيضاً
    # التكرار: نفس الملف يُرفض، ويظهر في السجلات القائمة
    with pytest.raises(store.StoreError):
        store.save_reviewed(path, str(f), _rec(), _doc(str(f)), user_confirmed=True)
    recs = {r.id: r for r in store.existing_records(path)}
    assert recs[lid].sha256 == sha and recs[1].sha256 is None


def test_failed_insert_removes_copy_only(tmp_path, monkeypatch):
    path, db = _legacy_db(tmp_path)
    store.migrate(path)
    f = tmp_path / "in.pdf"
    f.write_bytes(b"%PDF-1.4 other")
    monkeypatch.setattr(store, "_fts_content", lambda *a: 1 / 0)
    with pytest.raises(ZeroDivisionError):
        store.save_reviewed(path, str(f), _rec(), _doc(str(f)), user_confirmed=True)
    assert db.count() == 2                                       # لا سجل نصف محفوظ
    copies = [n for _, _, fs in os.walk(store.documents_dir(path)) for n in fs]
    assert copies == [] and f.exists()


def test_upgrade_v1_to_v2_adds_direction_only(tmp_path):
    """قاعدة مرحَّلة سابقاً (الإصدار 1) فيها كتاب محفوظ: الترقية تضيف عمود الاتجاه فقط، مع نسخة احتياطية."""
    path, db = _legacy_db(tmp_path)
    # قاعدة الإصدار 1 الحقيقية: أعمدته دون «direction»
    v1_cols = [c for c in store.NEW_LETTER_COLUMNS if c[0] != "direction"]
    orig = store.NEW_LETTER_COLUMNS
    store.NEW_LETTER_COLUMNS = v1_cols
    try:
        store.migrate(path)
    finally:
        store.NEW_LETTER_COLUMNS = orig
    with sqlite3.connect(path) as c:
        c.execute("UPDATE schema_meta SET value='1' WHERE key='version'")
        assert "direction" not in [r[1] for r in c.execute("PRAGMA table_info(letters)")]
    assert store.schema_version(path) == 1
    before = [tuple(r) for r in db.get_all()]
    backup = store.migrate(path)
    assert backup and os.path.exists(backup)
    assert store.schema_version(path) == 2
    after = db.get_all()
    assert [tuple(r)[:len(before[0])] for r in after] == before
    assert all(r["direction"] is None for r in after)


def test_save_manual_insert_update_and_search(tmp_path):
    path, db = _legacy_db(tmp_path)
    rec = store.ReviewedRecord(letter_number="88", letter_date="2026-05-01",
                               sender_name="وزارة الموارد النموذجية - دائرة الاختبار",
                               sender_type="دائرة", recipient="قسم الحسابات",
                               subject="صيانة القناطر", notes="", direction="incoming")
    with pytest.raises(store.StoreError):
        store.save_manual(path, rec, user_confirmed=True)      # قبل الترحيل
    store.migrate(path)
    with pytest.raises(store.StoreError):
        store.save_manual(path, rec)                             # دون تأكيد
    lid = store.save_manual(path, rec, user_confirmed=True)
    row = db.get_by_id(lid)
    assert row["direction"] == "incoming" and row["recipient"] == "قسم الحسابات"
    assert lid in store.full_text_search(path, "القناطر")
    rec.subject, rec.direction = "صيانة السدود", "outgoing"
    assert store.save_manual(path, rec, letter_id=lid, user_confirmed=True) == lid
    row = db.get_by_id(lid)
    assert row["subject"] == "صيانة السدود" and row["direction"] == "outgoing"
    assert store.full_text_search(path, "القناطر") == []
    assert lid in store.full_text_search(path, "السدود")
    assert db.count() == 3


def test_saved_hashes(tmp_path):
    path, _ = _legacy_db(tmp_path)
    assert store.saved_hashes(path) == set()
    store.migrate(path)
    f = tmp_path / "a.pdf"
    f.write_bytes(b"%PDF-1.4 a")
    store.save_reviewed(path, str(f), _rec(direction="incoming"), _doc(str(f)), user_confirmed=True)
    from archive_ai.validate import sha256_file
    assert store.saved_hashes(path) == {sha256_file(str(f))}


def test_migrate_creates_missing_letters_table(tmp_path):
    """قاعدة فارغة (دون جدول letters): الترحيل يُنشئ الجدول بدل إيقاف الحفظ."""
    path = str(tmp_path / "empty.db")
    sqlite3.connect(path).close()
    assert store.migrate(path)
    assert store.schema_version(path) == store.SCHEMA_VERSION
    with sqlite3.connect(path) as c:
        cols = {r[1] for r in c.execute("PRAGMA table_info(letters)")}
    assert {"letter_number", "sender_name", "direction"} <= cols


def _foreign_db(tmp_path):
    """قاعدة من برنامج آخر: جدول Letters (بحرف كبير) بأعمدة مختلفة وسجل قائم."""
    path = str(tmp_path / "foreign.db")
    with sqlite3.connect(path) as c:
        c.execute("CREATE TABLE Letters (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT)")
        c.execute("INSERT INTO Letters (title) VALUES ('سجل قديم')")
    return path


def test_foreign_letters_table_is_repaired_additively(tmp_path):
    path = _foreign_db(tmp_path)
    backup = store.migrate(path)
    assert backup and os.path.exists(backup)
    cols = store.letters_columns(path)
    assert {"title", "letter_number", "sender_name", "direction"} <= set(cols)
    with sqlite3.connect(path) as c:
        assert c.execute("SELECT title FROM letters").fetchall() == [("سجل قديم",)]   # لم يُمس
    with sqlite3.connect(backup) as c:                                           # النسخة = الأصل
        assert [r[1] for r in c.execute("PRAGMA table_info(Letters)")] == ["id", "title"]


def test_save_repairs_table_even_after_version_marked(tmp_path):
    """القاعدة رُحِّلت (الإصدار 2) لكن الأعمدة الأساسية ناقصة — كما حدث على جهاز فعلي."""
    path = _foreign_db(tmp_path)
    with sqlite3.connect(path) as c:
        for col, typ in store.NEW_LETTER_COLUMNS:
            c.execute(f"ALTER TABLE Letters ADD COLUMN {col} {typ}")
        for sql in store.NEW_TABLES:
            if "letter_number" not in sql:
                c.execute(sql)
        c.execute("INSERT INTO schema_meta VALUES ('version', ?)", (str(store.SCHEMA_VERSION),))
    lid = store.save_manual(path, store.ReviewedRecord(letter_number="7", letter_date="2026-01-01",
                                                       sender_name="جهة وهمية", subject="اختبار"),
                            user_confirmed=True)
    with sqlite3.connect(path) as c:
        assert c.execute("SELECT letter_number, subject FROM letters WHERE id=?",
                         (lid,)).fetchone() == ("7", "اختبار")
    from database import Database
    assert Database(path).count() == 2


def test_old_table_with_required_type_column(tmp_path):
    """جدول Letters قديم فيه أعمدة إلزامية (NOT NULL) لا يعرفها البرنامج مثل Type."""
    path = str(tmp_path / "old.db")
    with sqlite3.connect(path) as c:
        c.execute("CREATE TABLE Letters (ID INTEGER PRIMARY KEY AUTOINCREMENT, Type TEXT NOT NULL,"
                  " Pages INTEGER NOT NULL, Kept TEXT NOT NULL DEFAULT 'x')")
        c.execute("INSERT INTO Letters (Type, Pages) VALUES ('قديم', 1)")
    store.migrate(path)
    rec = store.ReviewedRecord(letter_number="9", letter_date="2026-02-02",
                               sender_name="جهة وهمية", subject="اختبار", direction="outgoing")
    lid = store.save_manual(path, rec, user_confirmed=True)
    with sqlite3.connect(path) as c:
        row = c.execute("SELECT Type, Pages, Kept, letter_number FROM letters WHERE id=?",
                        (lid,)).fetchone()
        assert row == ("صادر", 0, "x", "9")
        assert c.execute("SELECT Type FROM letters WHERE id=1").fetchone() == ("قديم",)
    f = tmp_path / "in.pdf"
    f.write_bytes(b"%PDF-1.4 test")
    lid2 = store.save_reviewed(path, str(f), _rec(), _doc(str(f)), user_confirmed=True)
    with sqlite3.connect(path) as c:
        assert c.execute("SELECT Type FROM letters WHERE id=?", (lid2,)).fetchone()[0] is not None
