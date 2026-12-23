# -*- coding: utf-8 -*-
"""
قياس دقة استخراج الحقول لكل نموذج لغوي محلي، حقلاً بحقل.

الحالات: (1) نصوص اصطناعية متنوعة (tools/llm_eval_set.py) و(2) النص الذي أخرجه القارئ فعلياً
من عينات المرحلة 2 (طبقة نص أو OCR بأخطائه) — مخزن مؤقتاً في ملف cache.

قواعد المطابقة:
- document_number: تطابق بعد توحيد الأرقام وحذف المسافات.
- document_date: تحويل قيمة النموذج بـ parse_date ومقارنتها بتاريخ ISO الصحيح.
- sender / recipient / subject: تشابه كلمات F1 ≥ 0.7 بعد التطبيع.
- document_kind / priority: تطابق تام (priority: null و normal متكافئان عند غياب الأولوية).
- attachments: وجود/غياب صحيح. related_documents: كل مرجع صحيح موجود رقمه في مخرج النموذج.
- «اختراع»: قيمة لحقل غائب فعلاً عن النص (الرقم، التاريخ، المستلم، المرفقات، الأولوية، المراجع).
"""

import argparse
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from archive_ai.arabic import normalize_for_search, to_ascii_digits  # noqa: E402
from archive_ai.dates import parse_date  # noqa: E402
from archive_ai.extract import extract_fields  # noqa: E402
from archive_ai.llm import OllamaClient  # noqa: E402

FIELDS = ["document_number", "document_date", "sender", "recipient", "subject",
          "document_kind", "priority", "attachments", "related_documents"]
_STOP = {"الى", "السيد", "المحترم", "المحترمون", "الساده", "م", "الموضوع", "to", "subject", "the",
         "من", "from"}


def _words(s):
    t = normalize_for_search(s or "")
    t = re.sub(r"[^\w\s]", " ", t)
    return [w for w in t.split() if w not in _STOP]


def token_f1(pred, truth):
    p, t = _words(pred), _words(truth)
    if not p or not t:
        return 0.0
    common = sum(min(p.count(w), t.count(w)) for w in set(p))
    if not common:
        return 0.0
    prec, rec = common / len(p), common / len(t)
    return 2 * prec * rec / (prec + rec)


def _num(s):
    return re.sub(r"\s+", "", normalize_for_search(s or ""))


def _ref_key(r):
    """الجزء الرقمي الأول المميِّز في المرجع (رقم الكتاب المشار إليه)."""
    m = re.search(r"[A-Za-z]*\d[\w/\-]*", to_ascii_digits(r))
    return m.group(0).lower() if m else normalize_for_search(r)


def score_case(pred, truth):
    res = {}
    for f in FIELDS:
        t = truth.get(f)
        p = pred.get(f) if pred else None
        if f == "related_documents":
            t = t or []
            p = p or []
            pj = to_ascii_digits(" ".join(p)).lower()
            ok = all(_ref_key(r) in pj for r in t) and (bool(p) == bool(t))
            res[f] = {"ok": ok, "invented": (not t) and bool(p)}
            continue
        if f == "priority":
            p_n = None if p in (None, "normal") else p
            res[f] = {"ok": p_n == t, "invented": t is None and p_n is not None}
            continue
        if t is None:
            res[f] = {"ok": p is None, "invented": p is not None}
            continue
        if p is None:
            res[f] = {"ok": False, "invented": False, "missing": True}
            continue
        if f == "document_number":
            ok = _num(p) == _num(t)
        elif f == "document_date":
            ok = parse_date(p)[0] == t
        elif f in ("sender", "recipient", "subject"):
            f1 = token_f1(p, t)
            ok = f1 >= 0.7
            res[f] = {"ok": ok, "invented": False, "f1": round(f1, 2)}
            continue
        elif f == "attachments":
            ok = True
        else:
            ok = p == t
        res[f] = {"ok": ok, "invented": False}
    return res


def sample_cases(samples_dir, tessdata_dir, cache_path):
    if cache_path and os.path.exists(cache_path):
        with open(cache_path, encoding="utf-8") as f:
            return json.load(f)
    from archive_ai.ocr import TesseractEngine
    from archive_ai.reader import read_document
    with open(os.path.join(samples_dir, "ground_truth.json"), encoding="utf-8") as f:
        gt = json.load(f)
    cases = []
    eng = TesseractEngine(tessdata_dir=tessdata_dir)
    for name, info in gt.items():
        doc = read_document(os.path.join(samples_dir, name), engine=eng)
        fl = info["fields"]
        rel = fl.get("related_document")
        cases.append({"id": name, "source": ",".join(sorted({p.method for p in doc.pages})),
                      "text": doc.text, "truth": {
                          "document_number": fl.get("document_number"),
                          "document_date": fl.get("document_date"),
                          "sender": fl.get("sender"), "recipient": fl.get("recipient"),
                          "subject": fl.get("subject"), "document_kind": fl.get("document_kind"),
                          "priority": fl.get("priority"), "attachments": fl.get("attachments"),
                          "related_documents": [rel] if rel else []}})
    if cache_path:
        with open(cache_path, "w", encoding="utf-8") as f:
            json.dump(cases, f, ensure_ascii=False, indent=1)
    return cases


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", nargs="+", required=True)
    ap.add_argument("--samples-dir")
    ap.add_argument("--tessdata-dir")
    ap.add_argument("--cache", default="llm_cases_cache.json")
    ap.add_argument("--out-dir", default=".")
    ap.add_argument("--only", nargs="*")
    a = ap.parse_args()

    from tools.llm_eval_set import CASES
    cases = [dict(c, source="synthetic_text") for c in CASES]
    if a.samples_dir:
        cases += sample_cases(a.samples_dir, a.tessdata_dir, a.cache)
    if a.only:
        cases = [c for c in cases if c["id"] in a.only]

    client = OllamaClient()
    for model in a.models:
        rows = []
        t_model = time.perf_counter()
        for c in cases:
            out = extract_fields(c["text"], model, client)
            pred = out.data.model_dump(mode="json") if out.data else None
            rows.append({"id": c["id"], "source": c["source"], "seconds": round(out.seconds, 1),
                         "prompt_tokens": out.prompt_tokens, "output_tokens": out.output_tokens,
                         "error": out.error, "pred": pred, "truth": c["truth"],
                         "score": score_case(pred, c["truth"])})
            ok = sum(v["ok"] for v in rows[-1]["score"].values())
            print(f"{model} {c['id']}: {ok}/{len(FIELDS)} {out.seconds:.0f}s"
                  + (f" ERR {out.error[:80]}" if out.error else ""), flush=True)
        path = os.path.join(a.out_dir, f"llm_{model.replace(':', '_')}.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"model": model, "total_seconds": time.perf_counter() - t_model,
                       "rows": rows}, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
