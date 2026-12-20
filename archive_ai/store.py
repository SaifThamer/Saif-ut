# -*- coding: utf-8 -*-
"""
ربط المحرك بقاعدة البيانات (المرحلة 5).

المبادئ:
- الترحيل **إضافي فقط**: أعمدة جديدة على letters (NULL للسجلات القديمة) وجداول جديدة.
  لا حذف ولا إعادة تسمية لأي عمود أو جدول قائم.
- قبل أول ترحيل تُؤخذ نسخة احتياطية كاملة من قاعدة البيانات (SQLite backup API)
  إلى مجلد backups بجانبها، ولا يُرحَّل شيء إن فشلت النسخة.
- لا يُستدعى الترحيل من البرنامج القديم تلقائياً؛ تستدعيه ميزة القراءة الذكية عند أول استخدام.
- الحفظ لا يحدث إلا باستدعاء صريح بعد مراجعة المستخدم (save_reviewed)، وفي معاملة واحدة:
  يُنسخ الملف الأصلي أولاً، وإن فشل الإدراج يُحذف النسخ الجديد فقط ولا يُمس الملف الأصلي.
"""

import json
import os
import shutil
import sqlite3
from contextlib import closing
from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Optional

from .arabic import normalize_for_search
from .validate import ExistingRecord, sha256_file

SCHEMA_VERSION = 2   # 2: عمود الاتجاه (وارد/صادر/متفرقة) — إضافة فقط

NEW_LETTER_COLUMNS = [
    ("document_type", "TEXT"),
    ("recipient", "TEXT"),
    ("registration_date", "TEXT"),
    ("summary", "TEXT"),
    ("department", "TEXT"),
    ("priority", "TEXT"),
    ("attachments", "TEXT"),
    ("related_document", "TEXT"),
    ("language", "TEXT"),
    ("review_status", "TEXT"),        # NULL = سجل يدوي قديم، 'reviewed' = راجعه المستخدم
    ("direction", "TEXT"),            # incoming | outgoing | misc (وارد/صادر/متفرقة)
]
DIRECTIONS = {"incoming": "وارد", "outgoing": "صادر", "misc": "متفرقة"}

NEW_TABLES = [
    """CREATE TABLE IF NOT EXISTS schema_meta (
        key TEXT PRIMARY KEY, value TEXT)""",
    """CREATE TABLE IF NOT EXISTS documents (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        letter_id INTEGER REFERENCES letters(id) ON DELETE SET NULL,
        original_name TEXT, stored_path TEXT, sha256 TEXT UNIQUE,
        file_type TEXT, pages INTEGER, size_bytes INTEGER,
        ocr_confidence REAL, added_at TEXT)""",
    """CREATE TABLE IF NOT EXISTS document_pages (
        document_id INTEGER REFERENCES documents(id) ON DELETE CASCADE,
        page_no INTEGER, method TEXT, text TEXT, text_norm TEXT,
        ocr_confidence REAL, ocr_engine TEXT,
        PRIMARY KEY (document_id, page_no))""",
    """CREATE TABLE IF NOT EXISTS extraction_fields (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        letter_id INTEGER REFERENCES letters(id) ON DELETE CASCADE,
        field TEXT, extracted_value TEXT, final_value TEXT,
        method TEXT,                 -- llm | rule | user
        page_no INTEGER, line_no INTEGER, source_snippet TEXT, match TEXT,
        ocr_confidence REAL, flags TEXT, model TEXT, created_at TEXT)""",
    """CREATE TABLE IF NOT EXISTS processing_jobs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        file_path TEXT, sha256 TEXT, status TEXT, last_page INTEGER,
        error TEXT, updated_at TEXT)""",
    "CREATE INDEX IF NOT EXISTS idx_documents_letter ON documents(letter_id)",
    "CREATE INDEX IF NOT EXISTS idx_fields_letter ON extraction_fields(letter_id)",
    "CREATE INDEX IF NOT EXISTS idx_letters_number ON letters(letter_number)",
]

FTS_TABLE = """CREATE VIRTUAL TABLE IF NOT EXISTS letters_fts USING fts5(
    content, tokenize='unicode61 remove_diacritics 2')"""


class StoreError(Exception):
    pass


def _now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _connect(db_path):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def schema_version(db_path) -> int:
    with closing(_connect(db_path)) as conn:
        if not conn.execute("SELECT 1 FROM sqlite_master WHERE name='schema_meta'").fetchone():
            return 0
        row = conn.execute("SELECT value FROM schema_meta WHERE key='version'").fetchone()
        return int(row["value"]) if row else 0


def backup_database(db_path, backup_dir=None, tag="pre_migration") -> str:
    """نسخة كاملة متسقة عبر SQLite backup API؛ يرجع مسار النسخة."""
    backup_dir = backup_dir or os.path.join(os.path.dirname(os.path.abspath(db_path)), "backups")
    os.makedirs(backup_dir, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    target = os.path.join(backup_dir, f"archive_{tag}_{stamp}.db")
    n = 1
    while os.path.exists(target):
        target = os.path.join(backup_dir, f"archive_{tag}_{stamp}_{n}.db")
        n += 1
    with closing(sqlite3.connect(db_path)) as src, closing(sqlite3.connect(target)) as dst:
        src.backup(dst)
    with closing(sqlite3.connect(target)) as chk:
        if chk.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise StoreError("فشل التحقق من سلامة النسخة الاحتياطية؛ أُلغي الترحيل")
    return target


BASE_LETTERS_TABLE = """
    CREATE TABLE IF NOT EXISTS letters (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        letter_number TEXT,
        sender_type TEXT,
        sender_name TEXT,
        letter_date TEXT,
        subject TEXT,
        notes TEXT,
        created_at TEXT,
        updated_at TEXT
    )
"""


BASE_COLUMNS = [("letter_number", "TEXT"), ("sender_type", "TEXT"), ("sender_name", "TEXT"),
                ("letter_date", "TEXT"), ("subject", "TEXT"), ("notes", "TEXT"),
                ("created_at", "TEXT"), ("updated_at", "TEXT")]


def letters_columns(db_path):
    """أعمدة جدول letters (بأي حالة أحرف: letters أو Letters…)، أو None إن لم يوجد."""
    with closing(_connect(db_path)) as conn:
        row = conn.execute("SELECT name FROM sqlite_master WHERE type='table' "
                           "AND lower(name)='letters'").fetchone()
        if not row:
            return None
        return [r["name"] for r in conn.execute("PRAGMA table_info(letters)")]


def ensure_letters_table(db_path, backup_dir=None) -> Optional[str]:
    """يتأكد من وجود جدول letters بأعمدته الأساسية — إضافةً فقط، دون حذف أو تعديل أي بيانات.
    قاعدة قديمة أو من برنامج آخر قد تحوي الجدول بأعمدة ناقصة: تُضاف الناقصة (NULL للسجلات
    الموجودة) بعد نسخة احتياطية كاملة. يرجع مسار النسخة الاحتياطية إن عُدِّل شيء."""
    cols = letters_columns(db_path)
    if cols is None:
        with closing(_connect(db_path)) as conn:
            conn.execute(BASE_LETTERS_TABLE)
            conn.commit()
        return None
    have = {c.lower() for c in cols}
    missing = [(c, t) for c, t in BASE_COLUMNS if c not in have]
    if not missing:
        return None
    backup = backup_database(db_path, backup_dir, tag="pre_repair")
    with closing(_connect(db_path)) as conn:
        try:
            conn.execute("BEGIN")
            for col, typ in missing:
                conn.execute(f"ALTER TABLE letters ADD COLUMN {col} {typ}")
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
    return backup


def migrate(db_path, backup_dir=None) -> Optional[str]:
    """يرحّل المخطط إلى SCHEMA_VERSION. يرجع مسار النسخة الاحتياطية إن تم ترحيل، وإلا None."""
    repaired = ensure_letters_table(db_path, backup_dir)
    if schema_version(db_path) >= SCHEMA_VERSION:
        return repaired
    backup = repaired or backup_database(db_path, backup_dir)
    with closing(_connect(db_path)) as conn:
        try:
            conn.execute("BEGIN")
            existing = {r["name"].lower() for r in conn.execute("PRAGMA table_info(letters)")}
            for col, typ in NEW_LETTER_COLUMNS:
                if col not in existing:
                    conn.execute(f"ALTER TABLE letters ADD COLUMN {col} {typ}")
            for sql in NEW_TABLES:
                conn.execute(sql)
            try:
                conn.execute(FTS_TABLE)
            except sqlite3.OperationalError:
                pass                     # FTS5 غير متاح في هذه النسخة من SQLite: البحث يرجع لـ LIKE
            conn.execute("INSERT OR REPLACE INTO schema_meta(key, value) VALUES ('version', ?)",
                         (str(SCHEMA_VERSION),))
            conn.execute("INSERT OR REPLACE INTO schema_meta(key, value) VALUES ('migrated_at', ?)",
                         (_now(),))
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
    return backup


def has_fts(db_path) -> bool:
    with closing(_connect(db_path)) as conn:
        return conn.execute("SELECT 1 FROM sqlite_master WHERE name='letters_fts'").fetchone() is not None


# ------------------------------------------------------------------ الحفظ
@dataclass
class ReviewedRecord:
    """القيم النهائية بعد مراجعة المستخدم (وليست مخرجات النموذج مباشرة)."""
    letter_number: Optional[str]
    letter_date: Optional[str]            # ISO yyyy-mm-dd أو NULL
    sender_name: Optional[str]
    sender_type: Optional[str] = None
    recipient: Optional[str] = None
    subject: Optional[str] = None
    summary: Optional[str] = None
    document_type: Optional[str] = None
    priority: Optional[str] = None
    department: Optional[str] = None
    attachments: Optional[str] = None
    related_document: Optional[str] = None
    language: Optional[str] = None
    notes: Optional[str] = None
    direction: Optional[str] = None       # incoming | outgoing | misc


# الحقل في المراجعة ← العمود في letters
FIELD_TO_COLUMN = {
    "document_number": "letter_number",
    "document_date": "letter_date",
    "sender": "sender_name",
    "recipient": "recipient",
    "subject": "subject",
    "summary": "summary",
    "document_kind": "document_type",
    "priority": "priority",
    "department": "department",
    "attachments": "attachments",
    "related_documents": "related_document",
}


def documents_dir(db_path):
    return os.path.join(os.path.dirname(os.path.abspath(db_path)), "Documents")


def _copy_original(src_path, sha, db_path):
    ext = os.path.splitext(src_path)[1].lower() or ".bin"
    folder = os.path.join(documents_dir(db_path), datetime.now().strftime("%Y"))
    os.makedirs(folder, exist_ok=True)
    target = os.path.join(folder, sha + ext)
    if os.path.exists(target):
        if sha256_file(target) == sha:
            return target, False      # موجود مسبقاً وسليم
        raise StoreError(f"ملف بنفس الاسم موجود ومختلف المحتوى: {target}")
    tmp = target + ".part"
    shutil.copy2(src_path, tmp)
    if sha256_file(tmp) != sha:
        os.remove(tmp)
        raise StoreError("فشل التحقق من نسخة الملف الأصلي")
    os.replace(tmp, target)
    return target, True


# أعمدة إلزامية (NOT NULL بلا قيمة افتراضية) قد توجد في جدول letters من برنامج سابق
_EXTRA_CONCEPTS = [
    ({"type", "kind", "lettertype", "letter_type", "doc_type", "category"}, "direction_label"),
    ({"number", "no", "num", "letterno", "letter_no", "doc_no"}, "letter_number"),
    ({"date", "letterdate", "doc_date"}, "letter_date"),
    ({"subject", "title"}, "subject"),
    ({"sender", "from", "source", "fromwho"}, "sender_name"),
    ({"to", "recipient", "receiver"}, "recipient"),
    ({"note", "notes", "remarks"}, "notes"),
]


def _insert_letter(conn, cols, vals):
    """INSERT في letters مع تعبئة الأعمدة الإلزامية الإضافية لجدول قديم (مثل Type):
    تُملأ بقيمة الحقل المقابل إن عُرف، وإلا بقيمة فارغة تناسب نوع العمود."""
    data = dict(zip(cols, vals))
    data["direction_label"] = DIRECTIONS.get(data.get("direction") or "", "")
    have = {c.lower() for c in cols}
    cols, vals = list(cols), list(vals)
    for r in conn.execute("PRAGMA table_info(letters)"):
        name, typ = r["name"], (r["type"] or "").upper()
        if not r["notnull"] or r["dflt_value"] is not None or r["pk"] or name.lower() in have:
            continue
        key = name.lower().replace(" ", "")
        value = None
        for names, concept in _EXTRA_CONCEPTS:
            if key in names:
                value = data.get(concept)
                break
        if value in (None, ""):
            value = 0 if any(t in typ for t in ("INT", "REAL", "NUM", "FLOA", "DOUB")) else ""
        cols.append(name)
        vals.append(value)
    quoted = ", ".join('"' + c.replace('"', '""') + '"' for c in cols)
    return conn.execute(f"INSERT INTO letters ({quoted}) VALUES ({', '.join('?' * len(cols))})", vals)


def save_reviewed(db_path, source_path, record: ReviewedRecord, doc, review=None,
                  model=None, user_confirmed=False) -> int:
    """يحفظ سجلاً واحداً بعد المراجعة. يرفض الحفظ إن لم يؤكد المستخدم."""
    if not user_confirmed:
        raise StoreError("لا يُحفظ المستند قبل مراجعة المستخدم وتأكيده")
    if schema_version(db_path) < SCHEMA_VERSION:
        raise StoreError("قاعدة البيانات غير مرحَّلة؛ استدعِ migrate أولاً")
    ensure_letters_table(db_path)            # إصلاح إضافي لقاعدة بأعمدة أساسية ناقصة
    sha = sha256_file(source_path)
    with closing(_connect(db_path)) as conn:
        # سجل ملف يتيم (كتابه حُذف من الأرشيف بإصدار سابق) لا يمنع إعادة الحفظ
        orphans = [r[0] for r in conn.execute(
            "SELECT d.id FROM documents d LEFT JOIN letters l ON l.id = d.letter_id "
            "WHERE d.sha256=? AND l.id IS NULL", (sha,))]
        for did in orphans:
            conn.execute("DELETE FROM document_pages WHERE document_id=?", (did,))
            conn.execute("DELETE FROM documents WHERE id=?", (did,))
        conn.commit()
        if conn.execute("SELECT 1 FROM documents WHERE sha256=?", (sha,)).fetchone():
            raise StoreError("هذا الملف محفوظ مسبقاً (نفس البصمة SHA-256)")
    stored, created = _copy_original(source_path, sha, db_path)
    now = _now()
    try:
        with closing(_connect(db_path)) as conn:
            conn.execute("BEGIN")
            cols = ["letter_number", "sender_type", "sender_name", "letter_date", "subject",
                    "notes", "created_at", "updated_at", "document_type", "recipient",
                    "registration_date", "summary", "department", "priority", "attachments",
                    "related_document", "language", "review_status", "direction"]
            vals = [record.letter_number, record.sender_type, record.sender_name,
                    record.letter_date, record.subject, record.notes, now, now,
                    record.document_type, record.recipient, now[:10], record.summary,
                    record.department, record.priority, record.attachments,
                    record.related_document, record.language, "reviewed", record.direction]
            cur = _insert_letter(conn, cols, vals)
            letter_id = cur.lastrowid
            cur = conn.execute(
                "INSERT INTO documents (letter_id, original_name, stored_path, sha256, file_type,"
                " pages, size_bytes, ocr_confidence, added_at) VALUES (?,?,?,?,?,?,?,?,?)",
                (letter_id, os.path.basename(source_path), stored, sha, doc.file_type,
                 doc.page_count, os.path.getsize(source_path), doc.ocr_confidence, now))
            doc_id = cur.lastrowid
            for p in doc.pages:
                conn.execute(
                    "INSERT INTO document_pages (document_id, page_no, method, text, text_norm,"
                    " ocr_confidence, ocr_engine) VALUES (?,?,?,?,?,?,?)",
                    (doc_id, p.page_no, p.method, p.text, normalize_for_search(p.text),
                     p.ocr_confidence, p.ocr_engine))
            if review is not None:
                final = record.__dict__
                for name, fr in review.fields.items():
                    col = FIELD_TO_COLUMN.get(name)
                    final_v = final.get(col) if col else None
                    ext_v = fr.value if not isinstance(fr.value, list) else "؛ ".join(fr.value)
                    changed = (final_v or None) != (fr.normalized or ext_v or None) and \
                        (final_v or None) != (ext_v or None)
                    s = fr.source
                    conn.execute(
                        "INSERT INTO extraction_fields (letter_id, field, extracted_value,"
                        " final_value, method, page_no, line_no, source_snippet, match,"
                        " ocr_confidence, flags, model, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (letter_id, name, ext_v, final_v, "user" if changed else "llm",
                         s.page_no if s else None, s.line_no if s else None,
                         s.line_text[:500] if s else None, s.match if s else None,
                         s.ocr_confidence if s else None, json.dumps(fr.flags), model, now))
            for pg in getattr(doc, "pages", None) or []:
                if getattr(pg, "rotation", 0):
                    _insert_rotation(conn, letter_id, pg.page_no, pg.rotation, now)
            if has_fts(db_path):
                conn.execute("INSERT INTO letters_fts (rowid, content) VALUES (?, ?)",
                             (letter_id, _fts_content(record, doc)))
            conn.execute("COMMIT")
            return letter_id
    except Exception:
        if created and os.path.exists(stored):
            os.remove(stored)          # نحذف النسخة الجديدة فقط؛ الملف الأصلي لم يُمس
        raise


def _fts_content(record, doc):
    parts = [record.letter_number, record.sender_name, record.recipient, record.subject,
             record.summary, record.attachments, record.related_document, record.notes,
             doc.text if doc is not None else None]
    return normalize_for_search("\n".join(p for p in parts if p))


MANUAL_COLUMNS = ["letter_number", "sender_type", "sender_name", "letter_date", "subject", "notes",
                  "recipient", "direction"]


def _letter_fts_text(conn, letter_id):
    r = conn.execute("SELECT * FROM letters WHERE id=?", (letter_id,)).fetchone()
    pages = conn.execute(
        "SELECT dp.text FROM document_pages dp JOIN documents d ON d.id = dp.document_id"
        " WHERE d.letter_id = ? ORDER BY dp.page_no", (letter_id,)).fetchall()
    parts = [r["letter_number"], r["sender_type"], r["sender_name"], r["subject"], r["notes"],
             r["recipient"], r["summary"], r["attachments"], r["related_document"],
             "\n".join(x["text"] or "" for x in pages)]
    return normalize_for_search("\n".join(p for p in parts if p))


def save_manual(db_path, record: ReviewedRecord, letter_id=None, user_confirmed=False) -> int:
    """
    إدخال يدوي (بلا ملف) أو تعديل سجل قائم بحقول الإدخال الجديدة. لا يمس الحقول الأخرى للسجل
    (الملف الأصلي، النص المقروء، سجل الاستخراج) عند التعديل.
    """
    if not user_confirmed:
        raise StoreError("لا يُحفظ قبل مراجعة المستخدم وتأكيده")
    if schema_version(db_path) < SCHEMA_VERSION:
        raise StoreError("قاعدة البيانات غير مرحَّلة؛ استدعِ migrate أولاً")
    ensure_letters_table(db_path)            # إصلاح إضافي لقاعدة بأعمدة أساسية ناقصة
    now = _now()
    vals = [getattr(record, c) for c in MANUAL_COLUMNS]
    with closing(_connect(db_path)) as conn:
        conn.execute("BEGIN")
        try:
            if letter_id is None:
                cols = MANUAL_COLUMNS + ["created_at", "updated_at", "registration_date"]
                cur = _insert_letter(conn, cols, vals + [now, now, now[:10]])
                letter_id = cur.lastrowid
            else:
                sets = ", ".join(f"{c}=?" for c in MANUAL_COLUMNS)
                cur = conn.execute(f"UPDATE letters SET {sets}, updated_at=? WHERE id=?",
                                   vals + [now, letter_id])
                if cur.rowcount != 1:
                    raise StoreError(f"السجل {letter_id} غير موجود")
            if has_fts(db_path):
                conn.execute("DELETE FROM letters_fts WHERE rowid=?", (letter_id,))
                conn.execute("INSERT INTO letters_fts (rowid, content) VALUES (?, ?)",
                             (letter_id, _letter_fts_text(conn, letter_id)))
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
    return letter_id


ROTATION_FIELD = "page_rotation"


def _insert_rotation(conn, letter_id, page_no, deg, now=None):
    conn.execute("INSERT INTO extraction_fields (letter_id, field, extracted_value, final_value,"
                 " method, page_no, created_at) VALUES (?,?,?,?,?,?,?)",
                 (letter_id, ROTATION_FIELD, str(int(deg)), str(int(deg)), "rotation",
                  int(page_no), now or _now()))


def page_rotations(db_path, letter_id):
    """تدوير صفحات كتاب محفوظ {رقم الصفحة: 90|180|270} (صفوف في extraction_fields، دون تغيير البنية)."""
    try:
        with closing(sqlite3.connect(db_path)) as c:
            rows = c.execute("SELECT page_no, final_value FROM extraction_fields WHERE letter_id=? "
                             "AND field=? ORDER BY id", (letter_id, ROTATION_FIELD)).fetchall()
    except sqlite3.Error:
        return {}
    out = {}
    for page, val in rows:
        try:
            deg = int(val) % 360
        except (TypeError, ValueError):
            continue
        if page and deg in (90, 180, 270):
            out[int(page)] = deg
        elif page:
            out.pop(int(page), None)
    return out


def set_page_rotation(db_path, letter_id, page_no, deg):
    """يحفظ تدوير صفحة لكتاب مؤرشف (لا يمس الملف الأصلي). يرجع الزاوية المحفوظة."""
    deg = int(deg) % 360
    with closing(_connect(db_path)) as conn:
        conn.execute("DELETE FROM extraction_fields WHERE letter_id=? AND field=? AND page_no=?",
                     (letter_id, ROTATION_FIELD, int(page_no)))
        if deg:
            _insert_rotation(conn, letter_id, page_no, deg)
        conn.commit()
    return deg


def delete_letter(db_path, letter_id):
    """حذف كتاب من الأرشيف مع سجلات ملفه (فيُسمح بإعادة إضافة الملف لاحقاً).
    نسخة الملف الأصلي في مجلد الأرشيف تبقى على القرص (لا يُحذف أي ملف)."""
    with closing(_connect(db_path)) as conn:
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        try:
            conn.execute("BEGIN")
            if "documents" in tables:
                ids = [r[0] for r in conn.execute("SELECT id FROM documents WHERE letter_id=?", (letter_id,))]
                for did in ids:
                    conn.execute("DELETE FROM document_pages WHERE document_id=?", (did,))
                conn.execute("DELETE FROM documents WHERE letter_id=?", (letter_id,))
            if "extraction_fields" in tables:
                conn.execute("DELETE FROM extraction_fields WHERE letter_id=?", (letter_id,))
            if "letters_fts" in tables:
                conn.execute("DELETE FROM letters_fts WHERE rowid=?", (letter_id,))
            conn.execute("DELETE FROM letters WHERE id=?", (letter_id,))
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise


def saved_hashes(db_path):
    """بصمات SHA-256 لكل الملفات المحفوظة في الأرشيف (لمنع التكرار)."""
    if schema_version(db_path) < 1:
        return set()
    with closing(_connect(db_path)) as conn:
        return {r[0] for r in conn.execute(
            "SELECT d.sha256 FROM documents d JOIN letters l ON l.id = d.letter_id") if r[0]}


def rebuild_fts(db_path) -> int:
    """يعيد بناء فهرس البحث من الحقول + النص المحفوظ (يشمل السجلات اليدوية القديمة)."""
    if not has_fts(db_path):
        return 0
    with closing(_connect(db_path)) as conn:
        conn.execute("BEGIN")
        conn.execute("DELETE FROM letters_fts")
        rows = conn.execute("SELECT * FROM letters").fetchall()
        for r in rows:
            pages = conn.execute(
                "SELECT dp.text FROM document_pages dp JOIN documents d ON d.id = dp.document_id"
                " WHERE d.letter_id = ? ORDER BY dp.page_no", (r["id"],)).fetchall()
            text = "\n".join(x["text"] or "" for x in pages)
            parts = [r["letter_number"], r["sender_type"], r["sender_name"], r["subject"],
                     r["notes"], r["recipient"], r["summary"], r["attachments"],
                     r["related_document"], text]
            conn.execute("INSERT INTO letters_fts (rowid, content) VALUES (?, ?)",
                         (r["id"], normalize_for_search("\n".join(p for p in parts if p))))
        conn.execute("COMMIT")
        return len(rows)


def full_text_search(db_path, query, limit=200) -> List[int]:
    """بحث في النص الكامل بعد التطبيع (همزات/ياء/تاء مربوطة/أرقام). يرجع معرّفات letters."""
    q = normalize_for_search(query or "").strip()
    if not q:
        return []
    with closing(_connect(db_path)) as conn:
        if has_fts(db_path):
            terms = " ".join('"' + t.replace('"', '') + '"' for t in q.split())
            rows = conn.execute("SELECT rowid FROM letters_fts WHERE letters_fts MATCH ?"
                                " ORDER BY rank LIMIT ?", (terms, limit)).fetchall()
            return [r[0] for r in rows]
        rows = conn.execute(
            "SELECT DISTINCT d.letter_id FROM document_pages dp JOIN documents d"
            " ON d.id = dp.document_id WHERE dp.text_norm LIKE ? LIMIT ?",
            (f"%{q}%", limit)).fetchall()
        return [r[0] for r in rows if r[0] is not None]


def existing_records(db_path) -> List[ExistingRecord]:
    """السجلات القائمة لكشف التكرار."""
    out = []
    with closing(_connect(db_path)) as conn:
        migrated = schema_version(db_path) >= SCHEMA_VERSION
        if migrated:
            rows = conn.execute(
                "SELECT l.id, l.letter_number, l.letter_date, l.sender_name, d.sha256,"
                " (SELECT group_concat(text_norm, ' ') FROM document_pages WHERE document_id=d.id)"
                " AS text_norm FROM letters l LEFT JOIN documents d ON d.letter_id = l.id").fetchall()
        else:
            rows = conn.execute("SELECT id, letter_number, letter_date, sender_name,"
                                " NULL AS sha256, NULL AS text_norm FROM letters").fetchall()
        for r in rows:
            out.append(ExistingRecord(r["id"], sha256=r["sha256"], document_number=r["letter_number"],
                                      document_date=r["letter_date"], sender=r["sender_name"],
                                      text_norm=r["text_norm"]))
    return out
