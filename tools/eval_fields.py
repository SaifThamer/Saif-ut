# -*- coding: utf-8 -*-
"""
قياس دقة الحقول المستخرجة فعلياً من الملفات (قراءة + OCR + استخراج القواعد) لمحرك OCR معيّن.

    python tools/eval_fields.py SAMPLES_DIR --engine tesseract|windows [--tessdata-dir DIR]
           [--tesseract-cmd EXE] [--out report.md] [--json out.json]

يستخدم قواعد المطابقة نفسها في tools/eval_llm.py (score_case).
"""

import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from archive_ai import pipeline  # noqa: E402
from tools.eval_llm import FIELDS, score_case  # noqa: E402


def truth_of(info):
    fl = info["fields"]
    rel = fl.get("related_document")
    return {"document_number": fl.get("document_number"), "document_date": fl.get("document_date"),
            "sender": fl.get("sender"), "recipient": fl.get("recipient"),
            "subject": fl.get("subject"), "document_kind": fl.get("document_kind"),
            "priority": fl.get("priority"), "attachments": fl.get("attachments"),
            "related_documents": [rel] if rel else []}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("samples_dir")
    ap.add_argument("--engine", default="tesseract", choices=["tesseract", "windows"])
    ap.add_argument("--tessdata-dir")
    ap.add_argument("--tesseract-cmd")
    ap.add_argument("--out")
    ap.add_argument("--json")
    ap.add_argument("--fields", help="قياس هذه الحقول فقط (مفصولة بفواصل)، مثل document_number,subject")
    ap.add_argument("--vision", action="store_true", help="تفعيل القراءة البصرية المعمّقة (Ollama محلي)")
    a = ap.parse_args()
    only = [f.strip() for f in a.fields.split(",")] if a.fields else None

    with open(os.path.join(a.samples_dir, "ground_truth.json"), encoding="utf-8") as f:
        gt = json.load(f)
    s = pipeline.EngineSettings(ocr_engine=a.engine, tessdata_dir=a.tessdata_dir,
                                tesseract_cmd=a.tesseract_cmd, use_vision=a.vision)
    eng, warns = pipeline.make_ocr_engine(s)
    if warns and a.engine == "windows":
        sys.exit("المحرك المطلوب غير متاح: " + " | ".join(warns))

    rows, per_field, by_sug = [], {f: [0, 0] for f in (only or FIELDS)}, {}
    for name in sorted(gt):
        t0 = time.time()
        r = pipeline.analyze(os.path.join(a.samples_dir, name), s)
        sec = time.time() - t0
        pred = {k: fr.value for k, fr in r.review.fields.items()}
        sc = score_case(pred, truth_of(gt[name]))
        # الحقول الخاطئة التي يصححها اقتراح «اعتماد: …» المعروض بجانبها (يحتاج نقرة من المستخدم)
        alt = {k: (fr.suggestion if fr.suggestion else fr.value) for k, fr in r.review.fields.items()}
        sc_alt = score_case(alt, truth_of(gt[name]))
        if only:
            sc = {f: v for f, v in sc.items() if f in only}
        ok = sum(v["ok"] for v in sc.values())
        inv = sum(v.get("invented", False) for v in sc.values())
        for f, v in sc.items():
            per_field[f][0] += 1
            per_field[f][1] += v["ok"]
            if not v["ok"] and sc_alt[f]["ok"]:
                by_sug[f] = by_sug.get(f, 0) + 1
        methods = ",".join(sorted({p.method for p in r.doc.pages}))
        rows.append({"file": name, "method": methods, "ok": ok, "total": len(sc), "invented": inv,
                     "seconds": round(sec, 1),
                     "wrong": {f: [str(pred.get(f))[:60], str(truth_of(gt[name]).get(f))[:60]]
                               for f, v in sc.items() if not v["ok"]}})

    tot = sum(r["total"] for r in rows)
    ok = sum(r["ok"] for r in rows)
    lines = [f"### الحقول — محرك {a.engine} ({eng.version() if eng and hasattr(eng, 'version') else '-'})", "",
             "| العينة | الطريقة | صحيح | مخترع | ث |", "|---|---|---|---|---|"]
    for r in rows:
        lines.append(f"| {r['file']} | {r['method']} | {r['ok']}/{r['total']} | {r['invented']} | {r['seconds']} |")
    lines.append(f"| **المجموع** | | **{ok}/{tot} ({ok / tot:.0%})** | "
                 f"{sum(r['invented'] for r in rows)} | {sum(r['seconds'] for r in rows):.0f} |")
    lines += ["", "| الحقل | صحيح |", "|---|---|"]
    lines += [f"| {f} | {v[1]}/{v[0]} |" for f, v in per_field.items()]
    if by_sug:
        lines += ["", "يصححها زر «اعتماد» (الاقتراح المعروض): " +
                  "، ".join(f"{f}: {n}" for f, n in by_sug.items()) + f" — المجموع {sum(by_sug.values())}"]
    lines += ["", "<details><summary>الأخطاء</summary>", ""]
    for r in rows:
        for f, (p, t) in r["wrong"].items():
            lines.append(f"- `{r['file']}` {f}: «{p}» ← الصحيح «{t}»")
    lines.append("</details>")
    md = "\n".join(lines)
    print(md)
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            f.write(md + "\n")
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump({"engine": a.engine, "rows": rows, "per_field": per_field}, f,
                      ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
