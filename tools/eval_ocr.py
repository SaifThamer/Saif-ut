# -*- coding: utf-8 -*-
"""
قياس دقة القراءة على العينات (الاصطناعية حالياً) مقابل ground_truth.json.

المقاييس لكل عينة:
- CER : معدل خطأ المحارف بعد التطبيع (أقل = أفضل). حساس لترتيب الكتل (أعمدة الترويسة).
- WR / WP : استدعاء/دقة الكلمات (bag of words) بعد التطبيع — لا يتأثر بترتيب الكتل.
- KEY : نسبة القيم المفتاحية (أرقام الكتب، التواريخ، الجهات) المقروءة حرفياً (exact)
        وبعد التطبيع (norm). هذا أهم مقياس لمرحلة الاستخراج.
الاستخدام:
    python tools/eval_ocr.py SAMPLES_DIR [--engine tesseract] [--out report.md] [--color-dropout] [--tessdata-dir DIR] ...
"""

import argparse
import json
import os
import sys
import time
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from archive_ai.arabic import clean_text, normalize_for_search  # noqa: E402
from archive_ai.ocr import TesseractEngine  # noqa: E402
from archive_ai.reader import ReaderOptions, read_document  # noqa: E402


def levenshtein(a, b):
    if len(a) < len(b):
        a, b = b, a
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def _norm_words(text):
    t = normalize_for_search(text)
    for ch in ".,:;()[]{}\"'!?،؛؟-":
        t = t.replace(ch, " ")
    return t.split()


def score(pred, truth_pages, key_tokens):
    truth = "\n".join(truth_pages)
    tn, pn = " ".join(_norm_words(truth)), " ".join(_norm_words(pred))
    cer = levenshtein(pn, tn) / max(len(tn), 1)
    tw, pw = Counter(_norm_words(truth)), Counter(_norm_words(pred))
    inter = sum((tw & pw).values())
    wr = inter / max(sum(tw.values()), 1)
    wp = inter / max(sum(pw.values()), 1)
    pc = clean_text(pred)
    pnorm = normalize_for_search(pred)
    exact = [k for k in key_tokens if clean_text(k) in pc]
    normd = [k for k in key_tokens if normalize_for_search(k) in pnorm]
    missing = [k for k in key_tokens if normalize_for_search(k) not in pnorm]
    return {"cer": cer, "word_recall": wr, "word_precision": wp,
            "key_exact": len(exact) / max(len(key_tokens), 1),
            "key_norm": len(normd) / max(len(key_tokens), 1), "key_missing": missing}


def run(samples_dir, engine, options, only=None):
    with open(os.path.join(samples_dir, "ground_truth.json"), encoding="utf-8") as f:
        gt = json.load(f)
    rows = []
    for name, info in gt.items():
        if only and name not in only:
            continue
        t0 = time.perf_counter()
        doc = read_document(os.path.join(samples_dir, name), engine=engine, options=options)
        secs = time.perf_counter() - t0
        pred = "\n".join(p.text for p in doc.pages)
        s = score(pred, info["page_texts"], info["key_tokens"])
        s.update({
            "sample": name, "description": info["description"], "seconds": secs,
            "pages": len(doc.pages), "methods": [p.method for p in doc.pages],
            "ocr_conf": doc.ocr_confidence, "language": doc.language,
            "expected_language": info["fields"].get("language"),
            "deskew": [p.deskew_angle for p in doc.pages],
            "warnings": [w for p in doc.pages for w in p.warnings],
            "errors": [p.error for p in doc.pages if p.error],
            "text": pred,
        })
        rows.append(s)
    return rows


def to_markdown(rows, title):
    out = [f"### {title}", "",
           "| العينة | الطريقة | CER | WR | WP | KEY exact | KEY norm | ثقة OCR | اللغة | الميلان | ث |",
           "|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        conf = f"{r['ocr_conf']:.2f}" if r["ocr_conf"] is not None else "—"
        meth = ",".join(sorted(set(r["methods"])))
        desk = ",".join(f"{a:+.1f}" for a in r["deskew"] if a is not None) or "—"
        lang = f"{r['language']}" + ("" if r["language"] == r["expected_language"]
                                     else f" (متوقع {r['expected_language']})")
        out.append(f"| {r['sample']} | {meth} | {r['cer']:.1%} | {r['word_recall']:.1%} | "
                   f"{r['word_precision']:.1%} | {r['key_exact']:.0%} | {r['key_norm']:.0%} | "
                   f"{conf} | {lang} | {desk} | {r['seconds']:.1f} |")
    n = len(rows)
    if n:
        out.append(f"| **المتوسط** | | {sum(r['cer'] for r in rows)/n:.1%} | "
                   f"{sum(r['word_recall'] for r in rows)/n:.1%} | "
                   f"{sum(r['word_precision'] for r in rows)/n:.1%} | "
                   f"{sum(r['key_exact'] for r in rows)/n:.0%} | "
                   f"{sum(r['key_norm'] for r in rows)/n:.0%} | | | | "
                   f"{sum(r['seconds'] for r in rows):.0f} |")
    out.append("")
    miss = [(r["sample"], r["key_missing"]) for r in rows if r["key_missing"]]
    if miss:
        out.append("القيم المفتاحية غير المقروءة:")
        for s, m in miss:
            out.append(f"- `{s}`: " + "، ".join(f"«{x}»" for x in m))
        out.append("")
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("samples_dir")
    ap.add_argument("--out")
    ap.add_argument("--json")
    ap.add_argument("--title", default="نتائج")
    ap.add_argument("--psm", type=int, default=3)
    ap.add_argument("--langs", default="ara+eng")
    ap.add_argument("--tessdata-dir")
    ap.add_argument("--tesseract-cmd")
    ap.add_argument("--engine", default="tesseract", choices=["tesseract", "paddle", "windows"])
    ap.add_argument("--paddle-det-dir")
    ap.add_argument("--paddle-rec-dir")
    ap.add_argument("--color-dropout", action="store_true")
    ap.add_argument("--no-deskew", action="store_true")
    ap.add_argument("--no-preprocess", action="store_true")
    ap.add_argument("--binarize", action="store_true")
    ap.add_argument("--force-ocr", action="store_true")
    ap.add_argument("--only", nargs="*")
    a = ap.parse_args()
    opts = ReaderOptions(mode="force_ocr" if a.force_ocr else "auto")
    p = opts.preprocess
    p.color_dropout = a.color_dropout
    p.deskew = not a.no_deskew
    p.binarize = a.binarize
    if a.no_preprocess:
        p.color_dropout = p.deskew = p.denoise = p.clahe = False
        p.target_long_side = 0
    if a.engine == "windows":
        from archive_ai.win_ocr import WindowsOcrEngine
        engine = WindowsOcrEngine()
        if not engine.is_available():
            sys.exit("قارئ ويندوز للعربية غير متاح على هذا الجهاز")
    elif a.engine == "paddle":
        from archive_ai.ocr import PaddleEngine
        engine = PaddleEngine(det_dir=a.paddle_det_dir, rec_dir=a.paddle_rec_dir)
    else:
        engine = TesseractEngine(langs=a.langs, psm=a.psm, tessdata_dir=a.tessdata_dir,
                                 tesseract_cmd=a.tesseract_cmd)
    rows = run(a.samples_dir, engine, opts, a.only)
    md = to_markdown(rows, a.title)
    print(md)
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            f.write(md)
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump(rows, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
