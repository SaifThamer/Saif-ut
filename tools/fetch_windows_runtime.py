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
import time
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
        if os.name != "nt":
            sys.exit("تثبيت Tesseract الصامت يتطلب ويندوز")
        # مثبت NSIS: نثبت في مسار ASCII مؤقت (المسار العربي/المسافات تُفشل /D)، ثم ننسخ
        tmp_dir = os.path.join(os.path.abspath(a.cache), "tesseract_install")
        shutil.rmtree(tmp_dir, ignore_errors=True)
        subprocess.run([inst, "/S", f"/D={tmp_dir}"], check=True)
        exe = os.path.join(tmp_dir, "tesseract.exe")
        for _ in range(240):                      # قد يعيد المثبت تشغيل نفسه ويعود فوراً
            if os.path.exists(exe) and os.path.exists(os.path.join(tmp_dir, "tessdata")):
                break
            time.sleep(0.5)
        else:
            for dp, _, fs in os.walk(os.path.dirname(tmp_dir)):
                print(dp, fs[:10])
            sys.exit("لم يُعثر على tesseract.exe بعد التثبيت الصامت")
        time.sleep(3)                             # انتظار انتهاء النسخ
        shutil.rmtree(tess_dir, ignore_errors=True)
        shutil.copytree(tmp_dir, tess_dir, ignore=shutil.ignore_patterns(
            "*.traineddata", "tesseract-uninstall.exe", "*.html", "doc"))
        print("✔ Tesseract →", tess_dir, flush=True)

    # 3) Ollama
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
