# -*- coding: utf-8 -*-
"""اختبارات مسار البيانات الدائم وترحيل الملفات القديمة (paths.py)."""
import json
import os
import sqlite3
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import paths  # noqa: E402


@pytest.fixture(autouse=True)
def _reset(monkeypatch):
    monkeypatch.setattr(paths, "_prepared_for", None)
    monkeypatch.delenv(paths.ENV_OVERRIDE, raising=False)


def _make_db(path, rows):
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE letters (id INTEGER PRIMARY KEY, subject TEXT)")
    conn.executemany("INSERT INTO letters (subject) VALUES (?)", [(r,) for r in rows])
    conn.commit()
    conn.close()


def _count(path):
    conn = sqlite3.connect(path)
    try:
        return conn.execute("SELECT COUNT(*) FROM letters").fetchone()[0]
    finally:
        conn.close()


def test_env_override_is_used_and_created(tmp_path, monkeypatch):
    target = tmp_path / "data"
    monkeypatch.setenv(paths.ENV_OVERRIDE, str(target))
    monkeypatch.setattr(paths, "legacy_dirs", lambda: [])
    assert paths.get_db_path() == str(target / "archive.db")
    assert paths.get_config_path() == str(target / "config.json")
    assert target.is_dir()


def test_windows_default_is_localappdata(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local"))
    monkeypatch.setattr(paths, "legacy_dirs", lambda: [])
    assert paths.get_data_dir() == str(tmp_path / "Local" / "ArchiveApp")


def test_frozen_never_uses_meipass(tmp_path, monkeypatch):
    """النسخة المجمّدة يجب ألا تحفظ في مجلد _MEIPASS المؤقت أبداً."""
    meipass = tmp_path / "_MEI123"
    meipass.mkdir()
    exe_dir = tmp_path / "Program"
    exe_dir.mkdir()
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(meipass), raising=False)
    monkeypatch.setattr(sys, "executable", str(exe_dir / "app.exe"))
    monkeypatch.setenv(paths.ENV_OVERRIDE, str(tmp_path / "data"))
    db = paths.get_db_path()
    assert not db.startswith(str(meipass))
    assert paths.legacy_dirs() == [str(exe_dir)]


def test_legacy_db_and_config_are_copied_not_moved(tmp_path, monkeypatch):
    legacy = tmp_path / "old"
    legacy.mkdir()
    _make_db(str(legacy / "archive.db"), ["أ", "ب", "ج"])
    (legacy / "config.json").write_text(
        json.dumps({"model": "x", "api_key": ""}, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(paths, "legacy_dirs", lambda: [str(legacy)])
    monkeypatch.setenv(paths.ENV_OVERRIDE, str(tmp_path / "data"))

    new_db = paths.get_db_path()
    assert _count(new_db) == 3
    assert json.loads(open(paths.get_config_path(), encoding="utf-8").read())["model"] == "x"
    # الأصل باقٍ دون تعديل
    assert _count(str(legacy / "archive.db")) == 3
    assert (legacy / "config.json").exists()
    assert not os.path.exists(new_db + ".migrating")


def test_existing_target_is_never_overwritten(tmp_path, monkeypatch):
    legacy = tmp_path / "old"
    legacy.mkdir()
    _make_db(str(legacy / "archive.db"), ["قديم"])
    data = tmp_path / "data"
    data.mkdir()
    _make_db(str(data / "archive.db"), ["جديد1", "جديد2"])
    monkeypatch.setattr(paths, "legacy_dirs", lambda: [str(legacy)])
    monkeypatch.setenv(paths.ENV_OVERRIDE, str(data))
    assert _count(paths.get_db_path()) == 2


def test_corrupt_legacy_files_are_skipped(tmp_path, monkeypatch):
    legacy = tmp_path / "old"
    legacy.mkdir()
    (legacy / "archive.db").write_bytes(b"not a database")
    (legacy / "config.json").write_text("{broken", encoding="utf-8")
    monkeypatch.setattr(paths, "legacy_dirs", lambda: [str(legacy)])
    monkeypatch.setenv(paths.ENV_OVERRIDE, str(tmp_path / "data"))
    assert not os.path.exists(paths.get_db_path())
    assert not os.path.exists(paths.get_config_path())


def test_database_and_config_modules_use_data_dir(tmp_path, monkeypatch):
    monkeypatch.setenv(paths.ENV_OVERRIDE, str(tmp_path / "data"))
    monkeypatch.setattr(paths, "legacy_dirs", lambda: [])
    import config
    import database
    db = database.Database()
    db.add_letter("1/2", "وزارة", "وزارة المالية", "2026-01-01", "موضوع", "")
    assert db.db_path == str(tmp_path / "data" / "archive.db")
    assert database.Database().count() == 1  # يبقى بعد إعادة الفتح
    config.save_config({"model": "m", "api_key": ""})
    assert os.path.exists(tmp_path / "data" / "config.json")
    assert config.load_config()["model"] == "m"
