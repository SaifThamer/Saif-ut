# -*- coding: utf-8 -*-
"""
تحديد مجلد بيانات البرنامج (قاعدة البيانات والإعدادات) بشكل دائم وآمن.

المشكلة التي يحلها هذا الملف:
في نسخة PyInstaller (--onefile) يشير __file__ إلى مجلد مؤقت (_MEIxxxx)
يُحذف عند إغلاق البرنامج، فكانت archive.db و config.json تُنشآن هناك وتضيعان.

الحل: حفظ البيانات في مجلد المستخدم الدائم:
  Windows : %LOCALAPPDATA%\\ArchiveApp
  macOS   : ~/Library/Application Support/ArchiveApp
  Linux   : $XDG_DATA_HOME/ArchiveApp  أو  ~/.local/share/ArchiveApp
ويمكن تجاوزه بمتغير البيئة ARCHIVE_APP_DATA_DIR (للتجربة أو النسخة المحمولة).

عند أول تشغيل تُنسخ (ولا تُنقل) أي archive.db / config.json قديمة موجودة
بجانب البرنامج إلى المجلد الجديد؛ الملف القديم يبقى كما هو دون أي تعديل.
"""

import json
import os
import sqlite3
import sys

APP_DIR_NAME = "ArchiveApp"
DB_NAME = "archive.db"
CONFIG_NAME = "config.json"
ENV_OVERRIDE = "ARCHIVE_APP_DATA_DIR"

_prepared_for = None  # آخر مجلد تم تجهيزه (لتجنب تكرار الترحيل في نفس التشغيل)


def is_frozen():
    return bool(getattr(sys, "frozen", False))


def _default_base_dir():
    if sys.platform.startswith("win"):
        return os.environ.get("LOCALAPPDATA") or os.path.join(
            os.path.expanduser("~"), "AppData", "Local")
    if sys.platform == "darwin":
        return os.path.join(os.path.expanduser("~"), "Library", "Application Support")
    return os.environ.get("XDG_DATA_HOME") or os.path.join(
        os.path.expanduser("~"), ".local", "share")


def get_data_dir():
    """يرجع مجلد البيانات الدائم بعد إنشائه وترحيل الملفات القديمة إليه (مرة واحدة)."""
    global _prepared_for
    override = os.environ.get(ENV_OVERRIDE)
    data_dir = os.path.abspath(override) if override else os.path.join(
        _default_base_dir(), APP_DIR_NAME)
    if _prepared_for != data_dir:
        os.makedirs(data_dir, exist_ok=True)
        migrate_legacy_files(data_dir)
        _prepared_for = data_dir
    return data_dir


def get_db_path():
    return os.path.join(get_data_dir(), DB_NAME)


def get_config_path():
    return os.path.join(get_data_dir(), CONFIG_NAME)


def legacy_dirs():
    """
    الأماكن التي كانت النسخ السابقة تحفظ فيها البيانات.
    - عند التشغيل من الكود المصدري: مجلد الكود نفسه.
    - في نسخة exe: مجلد ملف exe (إن نسخ المستخدم قاعدته بجانبه يدوياً).
    المجلد المؤقت _MEIPASS مستبعد لأنه يُحذف عند الإغلاق أصلاً.
    """
    dirs = []
    if is_frozen():
        dirs.append(os.path.dirname(os.path.abspath(sys.executable)))
    else:
        dirs.append(os.path.dirname(os.path.abspath(__file__)))
    meipass = getattr(sys, "_MEIPASS", None)
    result = []
    for d in dirs:
        if meipass and os.path.normcase(os.path.abspath(d)) == os.path.normcase(
                os.path.abspath(meipass)):
            continue
        if d not in result:
            result.append(d)
    return result


def _is_valid_sqlite(path):
    try:
        with open(path, "rb") as f:
            if f.read(16) != b"SQLite format 3\x00":
                return False
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        try:
            return conn.execute("PRAGMA quick_check").fetchone()[0] == "ok"
        finally:
            conn.close()
    except (OSError, sqlite3.Error):
        return False


def _copy_sqlite(src, dst):
    """نسخ آمن عبر واجهة النسخ الاحتياطي في SQLite ثم إعادة تسمية ذرية."""
    tmp = dst + ".migrating"
    if os.path.exists(tmp):
        os.remove(tmp)
    src_conn = sqlite3.connect(f"file:{src}?mode=ro", uri=True)
    dst_conn = sqlite3.connect(tmp)
    try:
        src_conn.backup(dst_conn)
    finally:
        dst_conn.close()
        src_conn.close()
    os.replace(tmp, dst)


def _copy_json(src, dst):
    with open(src, "r", encoding="utf-8") as f:
        data = json.load(f)  # يرفع خطأ إن كان الملف تالفاً → لا ننسخه
    tmp = dst + ".migrating"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, dst)


def migrate_legacy_files(data_dir):
    """
    ينسخ archive.db و config.json القديمة إلى data_dir إن لم تكن موجودة فيه.
    لا يحذف ولا يعدّل الملفات القديمة. يرجع قائمة بما تم نسخه.
    """
    migrated = []
    target_db = os.path.join(data_dir, DB_NAME)
    target_cfg = os.path.join(data_dir, CONFIG_NAME)
    same = lambda a, b: os.path.normcase(os.path.abspath(a)) == os.path.normcase(
        os.path.abspath(b))

    for d in legacy_dirs():
        if same(d, data_dir):
            continue
        old_db = os.path.join(d, DB_NAME)
        if not os.path.exists(target_db) and os.path.isfile(old_db) \
                and _is_valid_sqlite(old_db):
            try:
                _copy_sqlite(old_db, target_db)
                migrated.append(old_db)
            except (OSError, sqlite3.Error):
                pass
        old_cfg = os.path.join(d, CONFIG_NAME)
        if not os.path.exists(target_cfg) and os.path.isfile(old_cfg):
            try:
                _copy_json(old_cfg, target_cfg)
                migrated.append(old_cfg)
            except (OSError, ValueError):
                pass
    return migrated
