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



# نص OCR لكتاب بتخطيط شائع (كل الأسماء والأرقام خيالية): ترويسة ثلاثية (عربي | اسم الدولة |
# إنجليزي)، الرقم تحت التسمية، صف نجوم، «المرافقات» في سطر وحده — بأخطاء OCR فعلية لنسخة ممسوحة.
REAL_LAYOUT_OCR = """=== صفحة 1 ===
وزارة الموارد النموذجية
جمهورية النموذج
Ministry of Sample Resources
الهيئة العامة لتشغيل المشاريع النموذجية
State Commission for Sample Projects
قسم 4 . ل | / 7 . - ]| . 1 “-
Sample operation projects
DEP:
NO:
العدد : س ع/ص م /
التاريخ : 40417
2026/4/21
الى / المديريات النموذجية كافة + ادارة المشروع الأول + ادارة المشروع الثاني
م/ اعمام
3k dk ok 5k عد كد ok ok كاد كاد Ske vk ok ok كاد 3k ok ok ok كاد ok ok كاد عد ok 3k 3k 3k vk
ربطا كتاب الوزارة / دائرة المتابعة / قسم التنسيق المرقم 1171 في ٠071/1/7 المعطوف على
كتاب الوزارة النموذجية / دائرة العقود / قسم التدريب المرقم 1/0/1 في
Y-Y1/0/¥- , للعلم والعمل بموجبه .. لطفا
المرافقات
© صورة كتاب مع مرافقاته
اسم الموقع النموذجي
ر. القسم النموذجي"""


def test_real_layout_trilingual_header():
    e = extract_heuristic(REAL_LAYOUT_OCR)
    assert e.document_number == "س ع/ص م / 40417"          # الرقم تحت «العدد» لا بجانبها
    assert e.document_date == "2026/4/21"                   # وليس «40417» تحت «التاريخ»
    assert e.sender == "وزارة الموارد النموذجية - الهيئة العامة لتشغيل المشاريع النموذجية"
    assert e.recipient.startswith("المديريات النموذجية كافة")
    assert e.subject == "اعمام"
    assert e.document_kind.value == "circular"              # «اعمام» = تعميم
    assert e.attachments == "صورة كتاب مع مرافقاته"
    # الملخص بلا ضجيج صف النجوم ولا بقايا OCR اللاتينية
    assert e.summary.startswith("ربطا كتاب الوزارة")
    for junk in (" ok ", "3k", "¥", "Y-Y1"):
        assert junk not in e.summary


# ---------------------------------------------------------------- رقم الكتاب فوق التاريخ
@pytest.mark.parametrize("header,expected", [
    # تسمية «العدد» ضاعت في القراءة الضوئية: الرقم في السطر الذي فوق التاريخ
    ("وزارة التخطيط النموذجية\n45/ت/2026\n15/3/2026\n", "45/ت/2026"),
    # تسمية مشوهة («العدذ») والتاريخ تحتها
    ("مديرية الاختبار العامة\nالعدذ : ق/512\nالتاريخ : 2026/1/5\n", "ق/512"),
    # سطر فارغ من القيمة بين الرقم والتاريخ (سطران فوقه)
    ("هيئة المشاريع النموذجية\nس ع/ص م 40417\nقسم التخطيط\n2026/4/21\n", "س ع/ص م 40417"),
])
def test_number_above_date(header, expected):
    e = extract_heuristic("=== صفحة 1 ===\n" + header + "إلى/ قسم الحسابات\nم/ صيانة\nتحية طيبة.")
    assert e.document_number == expected


@pytest.mark.parametrize("header", [
    "مديرية الاختبار العامة\nهاتف 07701234567\n2026/5/1\n",          # رقم هاتف
    "تقرير اللجنة النموذجية\nالسنة المالية 2025\n2026/5/1\n",          # سنة منفردة
    "مديرية الاختبار العامة\nقسم التخطيط\n2026/5/1\n",                # لا رقم أصلاً
])
def test_number_above_date_does_not_invent(header):
    e = extract_heuristic("=== صفحة 1 ===\n" + header + "إلى/ قسم الحسابات\nم/ صيانة\nتحية طيبة.")
    assert e.document_number is None


def test_number_not_taken_from_body_after_header():
    text = ("=== صفحة 1 ===\nمديرية الاختبار العامة\nإلى/ قسم الحسابات\nم/ صيانة\n"
            "الكتاب 77/ب\n2026/5/1\nتحية طيبة.")
    assert extract_heuristic(text).document_number is None


def test_garbled_second_date_is_not_a_number():
    text = ("=== صفحة 1 ===\nمديرية الاختبار العامة\n٠/1/7077\n2026/7/7\n"
            "إلى/ قسم الحسابات\nم/ صيانة\nتحية طيبة.")
    assert extract_heuristic(text).document_number is None
