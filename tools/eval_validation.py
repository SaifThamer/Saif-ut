# -*- coding: utf-8 -*-
"""
تقييم محرك التحقق: هل يلتقط أخطاء النموذج اللغوي؟

لكل حقل في نتائج tools/eval_llm.py يُصنَّف:
  - صحيح بلا علامة        (✔ صحيح)
  - صحيح عليه علامة       (إنذار زائد — يكلّف وقت مراجعة فقط)
  - خطأ عليه علامة        (التُقط — المستخدم سيُنبَّه)
  - خطأ بلا علامة         (**خطأ صامت** — يظهر ✔ وهو خطأ: أخطر حالة)
  - قيمة ناقصة بلا علامة  (حقل فارغ والصحيح موجود — أقل خطراً لأنه ظاهر للمستخدم كفراغ)

الاستخدام:
    python tools/eval_validation.py <مجلد نتائج eval_llm> --samples-dir <العينات> [--tessdata-dir ...]
"""

import argparse
import collections
import glob
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from archive_ai.models import DocumentText, PageText, TextLine  # noqa: E402
from archive_ai.ocr import TesseractEngine  # noqa: E402
from archive_ai.reader import read_document  # noqa: E402
from archive_ai.schema import LLMExtraction  # noqa: E402
from archive_ai.validate import review_extraction  # noqa: E402
from tools.eval_llm import FIELDS  # noqa: E402
from tools.llm_eval_set import CASES  # noqa: E402
from tools.llm_report import SHORT  # noqa: E402

CATS = ["ok_clean", "ok_flagged", "wrong_flagged", "wrong_inferred", "wrong_silent",
        "omitted_silent"]
CAT_AR = {"ok_clean": "صحيح ✔", "ok_flagged": "إنذار زائد", "wrong_flagged": "خطأ مُلتقط",
          "wrong_silent": "**خطأ صامت**", "wrong_inferred": "خطأ في قيمة مستنتجة ⓘ", "omitted_silent": "ناقص بلا علامة"}


def text_doc(text):
    lines = [ln for ln in text.splitlines() if ln.strip()]
    return DocumentText(source_path="synthetic", file_type="pdf", page_count=1,
                        pages=[PageText(page_no=1, method="text_layer", text="\n".join(lines),
                                        lines=[TextLine(text=ln) for ln in lines])])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("results_dir")
    ap.add_argument("--samples-dir", required=True)
    ap.add_argument("--tessdata-dir")
    ap.add_argument("--out")
    a = ap.parse_args()

    docs = {c["id"]: text_doc(c["text"]) for c in CASES}
    engine = TesseractEngine(tessdata_dir=a.tessdata_dir)
    for name in sorted(os.listdir(a.samples_dir)):
        if name.endswith(".json"):
            continue
        sid = os.path.splitext(name)[0]
        docs[sid] = read_document(os.path.join(a.samples_dir, name), engine)

    lines = ["| النموذج | " + " | ".join(CAT_AR[c] for c in CATS) + " |",
             "|" + "---|" * (len(CATS) + 1)]
    silent_detail = []
    for path in sorted(glob.glob(os.path.join(a.results_dir, "llm_*.json"))):
        if path.endswith("llm_cases_cache.json"):
            continue
        res = json.load(open(path, encoding="utf-8"))
        counts = collections.Counter()
        for row in res["rows"]:
            if row["error"] or not row.get("pred"):
                continue
            doc = docs.get(row["id"]) or docs.get(os.path.splitext(row["id"])[0])
            if doc is None:
                continue
            rv = review_extraction(LLMExtraction.model_validate(row["pred"]), doc)
            for f in FIELDS:
                sc = row["score"][f]
                fr = rv.fields.get(f)
                flagged = fr.needs_review if fr else False
                inferred = bool(fr and fr.inferred)
                pred = row["pred"].get(f)
                empty = pred in (None, "", [])
                if sc["ok"]:
                    cat = "ok_flagged" if flagged else "ok_clean"
                elif flagged:
                    cat = "wrong_flagged"
                elif inferred:
                    cat = "wrong_inferred"
                elif empty:
                    cat = "omitted_silent"
                else:
                    cat = "wrong_silent"
                    silent_detail.append(f"| {res['model']} | {row['id']} | {SHORT[f]} | "
                                         f"{str(pred)[:60]} | {str(row['truth'].get(f))[:60]} |")
                counts[cat] += 1
        total = sum(counts.values())
        lines.append(f"| {res['model']} | " + " | ".join(
            f"{counts[c]} ({counts[c] / total:.0%})" for c in CATS) + " |")
    md = "\n".join(lines) + "\n\n#### الأخطاء الصامتة بالتفصيل\n\n| النموذج | الحالة | الحقل | " \
         "المستخرج | الصحيح |\n|---|---|---|---|---|\n" + "\n".join(silent_detail) + "\n"
    print(md)
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            f.write(md)


if __name__ == "__main__":
    main()
