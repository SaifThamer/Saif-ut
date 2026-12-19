# -*- coding: utf-8 -*-
"""
يجهّز مكونات التشغيل المحلي لنسخة ويندوز بجانب ملف EXE (يُستدعى في GitHub Actions):

    <dist>/tesseract/          محرك OCR (من مثبت UB-Mannheim، تثبيت صامت)
    <dist>/models/tessdata/    ara + eng من tessdata_best
    <dist>/ollama/             خادم Ollama المستقل (CPU فقط افتراضياً: تُحذف مكتبات CUDA)

كل ملف يُنزَّل يُطابَق مع بصمة SHA-256 المثبتة في models/MANIFEST.json؛ أي اختلاف يوقف البناء.
الاستخدام:
    python tools/fetch_windows_runtime.py --dist "dist/الأرشيف_الرسمي" [--cache build/cache] [--gpu]
"""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import urllib.request
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(8 << 20), b""):
            h.update(b)
    return h.hexdigest()


def fetch(url, expected, cache):
    os.makedirs(cache, exist_ok=True)
    target = os.path.join(cache, url.rsplit("/", 1)[-1])
    if not (os.path.exists(target) and sha256(target) == expected):
        print("تنزيل", url, flush=True)
        with urllib.request.urlopen(url) as r, open(target + ".part", "wb") as f:
            shutil.copyfileobj(r, f, 8 << 20)
        os.replace(target + ".part", target)
    actual = sha256(target)
    if actual != expected:
        sys.exit(f"بصمة غير مطابقة لـ {url}\n المتوقع {expected}\n الفعلي  {actual}")
    print("✔", os.path.basename(target), actual[:16], flush=True)
    return target


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dist", required=True)
    ap.add_argument("--cache", default=os.path.join(ROOT, "build", "cache"))
    ap.add_argument("--gpu", action="store_true", help="إبقاء مكتبات CUDA (حجم إضافي ~2.3GB)")
    ap.add_argument("--skip-tesseract-install", action="store_true")
    ap.add_argument("--skip-ollama", action="store_true", help="لأدوات القياس: Tesseract فقط")
    a = ap.parse_args()

    with open(os.path.join(ROOT, "models", "MANIFEST.json"), encoding="utf-8") as f:
        man = json.load(f)
    win = man["windows_runtime"]
    dist = os.path.abspath(a.dist)

    # 1) tessdata
    tdir = os.path.join(dist, "models", "tessdata")
    os.makedirs(tdir, exist_ok=True)
    for m in man["ocr"]["tesseract"]["models"]:
        src = fetch(m["url"], m["sha256"], a.cache)
        shutil.copyfile(src, os.path.join(tdir, m["file"]))

    # 2) Tesseract
    t = win["tesseract"]
    inst = fetch(t["url"], t["sha256"], a.cache)
    tess_dir = os.path.join(dist, "tesseract")
    if not a.skip_tesseract_install:
        # نستخرج ملفات مثبت NSIS بـ 7-Zip بدل تشغيله (لا تعديل للنظام ولا مسارات افتراضية)،
        # ثم نأخذ tesseract.exe ومكتباته اللازمة فقط (القائمة في MANIFEST).
        seven = shutil.which("7z") or r"C:\Program Files\7-Zip\7z.exe"
        if not os.path.exists(seven) and not shutil.which("7z"):
            sys.exit("7-Zip غير موجود")
        tmp_dir = os.path.join(os.path.abspath(a.cache), "tesseract_extract")
        shutil.rmtree(tmp_dir, ignore_errors=True)
        subprocess.run([seven, "x", "-y", f"-o{tmp_dir}", inst], check=True,
                       stdout=subprocess.DEVNULL)
        shutil.rmtree(tess_dir, ignore_errors=True)
        for rel in t["keep_files"]:
            src = os.path.join(tmp_dir, *rel.split("/"))
            if not os.path.exists(src):
                sys.exit(f"ملف Tesseract متوقع غير موجود: {rel}")
            dst = os.path.join(tess_dir, *rel.split("/"))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copyfile(src, dst)
        for rel in t.get("keep_dirs", []):
            shutil.copytree(os.path.join(tmp_dir, *rel.split("/")),
                            os.path.join(tess_dir, *rel.split("/")))
        size = sum(os.path.getsize(os.path.join(dp, f)) for dp, _, fs in os.walk(tess_dir) for f in fs)
        print(f"✔ Tesseract → {tess_dir} ({size / 1e6:.0f} MB)", flush=True)

    # 3) Ollama
    if a.skip_ollama:
        return
    o = win["ollama"]
    z = fetch(o["url"], o["sha256"], a.cache)
    odir = os.path.join(dist, "ollama")
    skipped = 0
    with zipfile.ZipFile(z) as zf:
        for info in zf.infolist():
            name = info.filename
            if not a.gpu and any(name.startswith(p) for p in o["cpu_only_exclude"]):
                skipped += info.file_size
                continue
            dest = os.path.normpath(os.path.join(odir, name))
            if not dest.startswith(odir + os.sep) and dest != odir:
                sys.exit(f"مسار غير آمن في الأرشيف: {name}")
            if name.endswith("/"):
                os.makedirs(dest, exist_ok=True)
                continue
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with zf.open(info) as src, open(dest, "wb") as out:
                shutil.copyfileobj(src, out)
    print(f"Ollama: استُبعد {skipped / 1e9:.2f} GB من مكتبات GPU" if skipped else "Ollama: نسخة كاملة")

    total = sum(os.path.getsize(os.path.join(dp, f)) for dp, _, fs in os.walk(dist) for f in fs)
    print(f"الحجم الكلي لمجلد البرنامج: {total / 1e6:.0f} MB")


if __name__ == "__main__":
    main()
