# -*- coding: utf-8 -*-
"""
حزم النماذج دون إنترنت (Model Packs).

PyInstaller لا يضم النماذج تلقائياً، والنموذج اللغوي (عدة GB) لا يصلح داخل ملف EXE.
لذلك يُوزَّع كل نموذج كـ«حزمة» مجلد مستقل:

    <pack>/pack.json                      اسم النموذج، إصدار Ollama المختبر، قائمة الملفات وبصماتها
    <pack>/manifests/registry.ollama.ai/library/<name>/<tag>
    <pack>/blobs/sha256-<hex>             ملفات النموذج (اسم كل ملف هو بصمته)

التثبيت ينسخ الملفات إلى مجلد نماذج Ollama الخاص بالبرنامج بعد التحقق من بصمة
SHA-256 لكل ملف؛ أي ملف تالف يوقف التثبيت ولا يُترك ملف ناقص (نسخ إلى .part ثم إعادة تسمية).
"""

import hashlib
import json
import os
import shutil
from datetime import datetime
from typing import Callable, Optional

PACK_FORMAT = 1
REGISTRY = os.path.join("registry.ollama.ai", "library")


class PackError(Exception):
    pass


def _sha256(path, progress=None, chunk=8 << 20):
    h = hashlib.sha256()
    done = 0
    with open(path, "rb") as f:
        while True:
            b = f.read(chunk)
            if not b:
                break
            h.update(b)
            done += len(b)
            if progress:
                progress(done)
    return h.hexdigest()


def split_name(model):
    name, _, tag = model.partition(":")
    if not name or "/" in name or ".." in name or "/" in tag or ".." in tag:
        raise PackError(f"اسم نموذج غير صالح: {model}")
    return name, tag or "latest"


def manifest_path(models_dir, model):
    name, tag = split_name(model)
    return os.path.join(models_dir, "manifests", REGISTRY, name, tag)


def _digests(manifest):
    out = [manifest["config"]] if manifest.get("config") else []
    out += manifest.get("layers", [])
    return [(d["digest"], int(d.get("size", 0))) for d in out]


def _blob_name(digest):
    algo, _, hexd = digest.partition(":")
    if algo != "sha256" or len(hexd) != 64 or not all(c in "0123456789abcdef" for c in hexd):
        raise PackError(f"بصمة غير مدعومة: {digest}")
    return f"sha256-{hexd}", hexd


def create_pack(models_dir, model, out_dir, ollama_version=None, note=None,
                progress: Optional[Callable[[str], None]] = None):
    """ينشئ حزمة نموذج من مجلد نماذج Ollama مثبت (على جهاز التطوير)."""
    mpath = manifest_path(models_dir, model)
    if not os.path.isfile(mpath):
        raise PackError(f"النموذج غير موجود في {models_dir}: {model}")
    with open(mpath, "rb") as f:
        raw = f.read()
    manifest = json.loads(raw)
    name, tag = split_name(model)
    dst_manifest = os.path.join(out_dir, "manifests", REGISTRY, name, tag)
    os.makedirs(os.path.dirname(dst_manifest), exist_ok=True)
    os.makedirs(os.path.join(out_dir, "blobs"), exist_ok=True)
    files = []
    for digest, size in _digests(manifest):
        bname, hexd = _blob_name(digest)
        src = os.path.join(models_dir, "blobs", bname)
        if not os.path.isfile(src):
            raise PackError(f"ملف ناقص في مجلد النماذج: {bname}")
        if progress:
            progress(f"نسخ {bname} ({os.path.getsize(src) / 1e9:.2f} GB)")
        dst = os.path.join(out_dir, "blobs", bname)
        if not (os.path.exists(dst) and os.path.getsize(dst) == os.path.getsize(src)):
            shutil.copyfile(src, dst + ".part")
            os.replace(dst + ".part", dst)
        actual = _sha256(dst)
        if actual != hexd:
            raise PackError(f"بصمة {bname} لا تطابق محتواه")
        files.append({"path": f"blobs/{bname}", "sha256": hexd, "size": os.path.getsize(dst)})
    with open(dst_manifest, "wb") as f:
        f.write(raw)
    files.insert(0, {"path": "/".join(["manifests", "registry.ollama.ai", "library", name, tag]),
                     "sha256": hashlib.sha256(raw).hexdigest(), "size": len(raw)})
    meta = {"format": PACK_FORMAT, "model": f"{name}:{tag}", "ollama_version": ollama_version,
            "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "note": note,
            "total_bytes": sum(x["size"] for x in files), "files": files}
    with open(os.path.join(out_dir, "pack.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
    return meta


def read_pack(pack_dir):
    p = os.path.join(pack_dir, "pack.json")
    if not os.path.isfile(p):
        raise PackError("المجلد ليس حزمة نموذج (pack.json غير موجود)")
    with open(p, encoding="utf-8") as f:
        meta = json.load(f)
    if meta.get("format") != PACK_FORMAT:
        raise PackError(f"إصدار حزمة غير مدعوم: {meta.get('format')}")
    split_name(meta.get("model", ""))
    for item in meta.get("files", []):
        rel = item["path"]
        if rel.startswith(("/", "\\")) or ".." in rel.replace("\\", "/").split("/"):
            raise PackError(f"مسار غير آمن في الحزمة: {rel}")
    return meta


def install_pack(pack_dir, models_dir, progress: Optional[Callable[[str], None]] = None):
    """يتحقق من كل ملف ثم ينسخه. يرجع اسم النموذج المثبت."""
    meta = read_pack(pack_dir)
    # تحقق كامل قبل نسخ أي شيء
    for item in meta["files"]:
        src = os.path.join(pack_dir, *item["path"].split("/"))
        if not os.path.isfile(src):
            raise PackError(f"ملف ناقص في الحزمة: {item['path']}")
        if os.path.getsize(src) != item["size"]:
            raise PackError(f"حجم غير مطابق: {item['path']}")
        if progress:
            progress(f"التحقق من {item['path']}")
        if _sha256(src) != item["sha256"]:
            raise PackError(f"الملف تالف (البصمة لا تطابق): {item['path']}")
    # النسخ: الملفات الكبيرة أولاً، والبيان (manifest) أخيراً حتى لا يظهر النموذج قبل اكتماله
    items = sorted(meta["files"], key=lambda x: x["path"].startswith("manifests"))
    for item in items:
        src = os.path.join(pack_dir, *item["path"].split("/"))
        dst = os.path.join(models_dir, *item["path"].split("/"))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if os.path.exists(dst) and os.path.getsize(dst) == item["size"] \
                and item["path"].startswith("blobs/"):
            continue                       # الملف موجود (اسمه بصمته)
        if progress:
            progress(f"نسخ {item['path']}")
        shutil.copyfile(src, dst + ".part")
        os.replace(dst + ".part", dst)
    return meta["model"]


def verify_installed(models_dir, model, deep=False):
    """يتحقق أن النموذج مثبت بكل ملفاته (deep=True يعيد حساب البصمات)."""
    mpath = manifest_path(models_dir, model)
    if not os.path.isfile(mpath):
        return False, "البيان غير موجود"
    with open(mpath, encoding="utf-8") as f:
        manifest = json.load(f)
    for digest, size in _digests(manifest):
        bname, hexd = _blob_name(digest)
        p = os.path.join(models_dir, "blobs", bname)
        if not os.path.isfile(p):
            return False, f"ملف ناقص: {bname}"
        if size and os.path.getsize(p) != size:
            return False, f"حجم غير مطابق: {bname}"
        if deep and _sha256(p) != hexd:
            return False, f"ملف تالف: {bname}"
    return True, None
