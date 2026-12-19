# -*- coding: utf-8 -*-
"""تجميع نتائج tools/eval_llm.py في جداول Markdown: دقة كل حقل لكل نموذج، والاختراع، والزمن."""

import argparse
import glob
import json
import os
import statistics
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tools.eval_llm import FIELDS  # noqa: E402

SHORT = {"document_number": "الرقم", "document_date": "التاريخ", "sender": "المرسل",
         "recipient": "المستلم", "subject": "الموضوع", "document_kind": "النوع",
         "priority": "الأولوية", "attachments": "المرفقات", "related_documents": "المراجع"}


def _group(src):
    if src == "synthetic_text":
        return "نصوص اصطناعية متنوعة"
    if "ocr" in src:
        return "مخرجات OCR (عينات ممسوحة)"
    return "طبقة نص PDF"


def table(results, rows_filter=None, title=""):
    head = "| النموذج | " + " | ".join(SHORT[f] for f in FIELDS) + " | الإجمالي | اختراع | ث/وثيقة |"
    out = [f"#### {title}", "", head, "|" + "---|" * (len(FIELDS) + 4)]
    for res in results:
        rows = [r for r in res["rows"] if not rows_filter or rows_filter(r)]
        if not rows:
            continue
        cells, ok_all, n_all = [], 0, 0
        for f in FIELDS:
            ok = sum(r["score"][f]["ok"] for r in rows)
            ok_all += ok
            n_all += len(rows)
            cells.append(f"{ok}/{len(rows)}")
        inv = sum(v.get("invented", False) for r in rows for v in r["score"].values())
        secs = [r["seconds"] for r in rows if not r["error"]]
        errs = sum(1 for r in rows if r["error"])
        out.append(f"| {res['model']} | " + " | ".join(cells)
                   + f" | **{ok_all / n_all:.0%}** | {inv} | "
                   + (f"{statistics.mean(secs):.0f}" if secs else "—")
                   + (f" ({errs} خطأ)" if errs else "") + " |")
    return "\n".join(out) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("results_dir")
    ap.add_argument("--out")
    a = ap.parse_args()
    results = [json.load(open(p, encoding="utf-8"))
               for p in sorted(glob.glob(os.path.join(a.results_dir, "llm_*.json")))
               if not p.endswith("llm_cases_cache.json")]
    parts = [table(results, None, "كل الحالات")]
    for g in ["نصوص اصطناعية متنوعة", "طبقة نص PDF", "مخرجات OCR (عينات ممسوحة)"]:
        parts.append(table(results, lambda r, g=g: _group(r["source"]) == g, g))
    md = "\n".join(parts)
    print(md)
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            f.write(md)


if __name__ == "__main__":
    main()
