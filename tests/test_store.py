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
