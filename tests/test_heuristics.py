# -*- coding: utf-8 -*-
"""مستخرج القواعد السريع: كل الحقول بلا نموذج لغوي، ولا اختراع لقيم غائبة."""
import json
import os
import time

import pytest

from archive_ai.heuristics import extract_heuristic, merge
from archive_ai.schema import LLMExtraction
from tools.eval_llm import score_case
from tools.heuristic_holdout_set import CASES as HOLDOUT
from tools.llm_eval_set import CASES as DEV


def _score(cases):
    ok = tot = inv = 0
    for c in cases:
        p = extract_heuristic(c["text"]).model_dump(mode="json")
        for r in score_case(p, c["truth"]).values():
            tot += 1
            ok += r["ok"]
            inv += r.get("invented", False)
    return ok, tot, inv


@pytest.mark.parametrize("cases", [DEV, HOLDOUT], ids=["dev", "holdout"])
def test_accuracy_and_no_invention(cases):
    ok, tot, inv = _score(cases)
    assert inv == 0
    assert ok / tot >= 0.97


def test_two_column_letterhead():
    text = ("=== صفحة 1 ===\nجمهورية النموذج العدد: ٤٥/ت/٢٠٢٦\n"
            "وزارة التخطيط النموذجية التاريخ: ١٥/٣/٢٠٢٦\nدائرة الشؤون الإدارية\n"
            "إلى/ مديرية الحسابات العامة\nم/ طلب تخصيص مبلغ لصيانة المباني\nتحية طيبة..\n"
            "إشارة إلى كتابكم المرقم ٣٣٠/ح في ٢/٢/٢٠٢٦، نرجو التفضل بالموافقة.\n"
            "المرفقات: كشف الكميات\nالمدير العام\nنسخة منه إلى/ قسم التدقيق الداخلي")
    e = extract_heuristic(text)
    assert e.document_number == "٤٥/ت/٢٠٢٦"
    assert e.document_date == "١٥/٣/٢٠٢٦"
    assert e.sender == "وزارة التخطيط النموذجية - دائرة الشؤون الإدارية"
    assert e.recipient == "مديرية الحسابات العامة"
    assert e.subject == "طلب تخصيص مبلغ لصيانة المباني"
    assert e.document_kind.value == "official_letter"
    assert e.attachments == "كشف الكميات"
    assert e.related_documents == ["٣٣٠/ح في ٢/٢/٢٠٢٦"]
    assert e.priority is None
    assert "نرجو التفضل" in e.summary


def test_empty_and_noise_give_nulls():
    for t in ("", "abc", "|| ©© ~~"):
        e = extract_heuristic(t)
        assert e.document_number is None and e.document_date is None
        assert e.recipient is None and e.subject is None and e.related_documents == []


def test_body_secret_word_is_not_priority():
    e = extract_heuristic("وزارة س\nالعدد: ١\nإلى/ ب\nإشارة إلى كتابكم السري ذي العدد ٥ في ١/١/٢٠٢٦، "
                          "نعلمكم بالموافقة على الطلب المقدم من قبلكم.")
    assert e.priority is None


def test_fast():
    t = time.perf_counter()
    for c in DEV + HOLDOUT:
        extract_heuristic(c["text"])
    assert (time.perf_counter() - t) / (len(DEV) + len(HOLDOUT)) < 0.05


def test_merge_fills_only_empty_llm_fields():
    llm = LLMExtraction(document_number="1", document_date=None, sender="أ", recipient=None,
                        subject=None, summary="", document_kind="other", priority=None,
                        department=None, attachments=None, related_documents=[])
    rules = LLMExtraction(document_number="2", document_date="1/1/2026", sender="ب",
                          recipient="ج", subject="د", summary="س", document_kind="circular",
                          priority=None, department=None, attachments=None,
                          related_documents=["5 في 1/1/2026"])
    m = merge(llm, rules)
    assert (m.document_number, m.sender) == ("1", "أ")          # قيم النموذج تبقى
    assert (m.document_date, m.recipient, m.subject) == ("1/1/2026", "ج", "د")
    assert m.related_documents == ["5 في 1/1/2026"]
