# -*- coding: utf-8 -*-
"""
تجربة القارئ على ملف واحد من سطر الأوامر (دون واجهة):
    python tools/read_document_cli.py FILE [--tessdata-dir DIR] [--tesseract-cmd PATH] [--json]
"""

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from archive_ai.ocr import TesseractEngine  # noqa: E402
from archive_ai.reader import read_document  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("file")
    ap.add_argument("--tessdata-dir")
    ap.add_argument("--tesseract-cmd")
    ap.add_argument("--force-ocr", action="store_true")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    from archive_ai.reader import ReaderOptions
    eng = TesseractEngine(tesseract_cmd=a.tesseract_cmd, tessdata_dir=a.tessdata_dir)
    doc = read_document(a.file, engine=eng,
                        options=ReaderOptions(mode="force_ocr" if a.force_ocr else "auto"),
                        progress=lambda i, n, s: print(f"[{i}/{n}] {s}", file=sys.stderr))
    if a.json:
        print(doc.model_dump_json(indent=2))
        return
    for p in doc.pages:
        conf = f" ثقة OCR={p.ocr_confidence:.2f}" if p.ocr_confidence is not None else ""
        print(f"=== صفحة {p.page_no} | {p.method}{conf} | {p.seconds}ث ===")
        for w in p.warnings:
            print(f"! {w}")
        if p.error:
            print(f"خطأ: {p.error}")
        print(p.text)
    print(f"\nاللغة: {doc.language} | الصفحات: {doc.page_count} | الزمن: {doc.seconds}ث")


if __name__ == "__main__":
    main()
