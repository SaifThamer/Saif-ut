# -*- coding: utf-8 -*-
"""
تحويل التواريخ كما وردت في الكتب الرسمية إلى صيغة ISO (yyyy-mm-dd) — بالكود لا بالنموذج اللغوي.

يدعم: ١٥/٣/٢٠٢٦ ، 15-03-2026 ، 2026/03/15 ، 12 April 2026 ، April 12, 2026 ،
١٥ آذار ٢٠٢٦ ، 15 مارس 2026. التاريخ الهجري يُكتشف ولا يُحوَّل (يرجع None مع ملاحظة).
"""

import re
from datetime import date

from .arabic import clean_text, normalize_for_search, to_ascii_digits

_MONTHS = {
    # إنجليزي
    "january": 1, "jan": 1, "february": 2, "feb": 2, "march": 3, "mar": 3, "april": 4,
    "apr": 4, "may": 5, "june": 6, "jun": 6, "july": 7, "jul": 7, "august": 8, "aug": 8,
    "september": 9, "sep": 9, "sept": 9, "october": 10, "oct": 10, "november": 11, "nov": 11,
    "december": 12, "dec": 12,
}
_AR_MONTHS = [
    # (الصيغة، الشهر) — تُطبَّع بنفس normalize_for_search قبل المقارنة
    ("كانون الثاني", 1), ("كانون الاول", 12), ("كانون الأول", 12), ("تشرين الاول", 10),
    ("تشرين الأول", 10), ("تشرين الثاني", 11),
    ("يناير", 1), ("فبراير", 2), ("مارس", 3), ("ابريل", 4), ("أبريل", 4), ("إبريل", 4),
    ("مايو", 5), ("يونيو", 6), ("يونية", 6), ("يوليو", 7), ("يولية", 7), ("اغسطس", 8),
    ("أغسطس", 8), ("سبتمبر", 9), ("اكتوبر", 10), ("أكتوبر", 10), ("نوفمبر", 11),
    ("ديسمبر", 12), ("شباط", 2), ("آذار", 3), ("اذار", 3), ("نيسان", 4), ("أيار", 5),
    ("ايار", 5), ("حزيران", 6), ("تموز", 7), ("آب", 8), ("اب", 8), ("أيلول", 9), ("ايلول", 9),
]
_AR_MONTHS_NORM = sorted({(normalize_for_search(k), v) for k, v in _AR_MONTHS},
                         key=lambda kv: -len(kv[0]))
_HIJRI = re.compile(r"(هـ|هجري|هجرية|\bAH\b|محرم|صفر|ربيع|جمادى|رجب|شعبان|رمضان|شوال|ذو القعدة|ذو الحجة)")


def _mk(y, m, d):
    try:
        return date(int(y), int(m), int(d)).isoformat()
    except ValueError:
        return None


def parse_date(text):
    """
    يرجع (iso أو None، ملاحظة أو None).
    الترتيب الرقمي المعتمد للكتب العربية: يوم/شهر/سنة (أو سنة/شهر/يوم إذا بدأ بأربعة أرقام).
    """
    if not text:
        return None, None
    raw = clean_text(text)
    if _HIJRI.search(raw):
        return None, "تاريخ هجري — لم يُحوَّل تلقائياً"
    t = to_ascii_digits(raw)

    m = re.search(r"(\d{4})\s*[/\-.]\s*(\d{1,2})\s*[/\-.]\s*(\d{1,2})", t)
    if m:
        iso = _mk(m.group(1), m.group(2), m.group(3))
        return iso, None if iso else "تاريخ غير صالح"
    m = re.search(r"(\d{1,2})\s*[/\-.]\s*(\d{1,2})\s*[/\-.]\s*(\d{4})", t)
    if m:
        iso = _mk(m.group(3), m.group(2), m.group(1))
        return iso, None if iso else "تاريخ غير صالح"

    low = t.lower()
    m = re.search(r"(\d{1,2})(?:st|nd|rd|th)?\s+([a-z]+)\.?,?\s+(\d{4})", low)
    if m and m.group(2) in _MONTHS:
        iso = _mk(m.group(3), _MONTHS[m.group(2)], m.group(1))
        return iso, None if iso else "تاريخ غير صالح"
    m = re.search(r"([a-z]+)\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})", low)
    if m and m.group(1) in _MONTHS:
        iso = _mk(m.group(3), _MONTHS[m.group(1)], m.group(2))
        return iso, None if iso else "تاريخ غير صالح"

    norm = normalize_for_search(raw)
    for name, month in _AR_MONTHS_NORM:
        m = re.search(r"(\d{1,2})\s+" + re.escape(name) + r"\s+(?:سنه\s+|عام\s+)?(\d{4})", norm)
        if m:
            iso = _mk(m.group(2), month, m.group(1))
            return iso, None if iso else "تاريخ غير صالح"

    m = re.search(r"(\d{1,2})\s*[/\-.]\s*(\d{1,2})\s*[/\-.]\s*(\d{2})\b", t)
    if m:
        iso = _mk(2000 + int(m.group(3)), m.group(2), m.group(1))
        return iso, "سنة بخانتين — افتُرض القرن 2000" if iso else "تاريخ غير صالح"
    return None, "تعذر فهم صيغة التاريخ"


def plausible_date(text, min_year=1950):
    """تاريخ صالح بسنة معقولة لكتاب رسمي (من min_year إلى السنة القادمة) — للمفاضلة بين قراءات
    ضوئية؛ «1011/7/18» صالح شكلاً لكنه قراءة خاطئة لـ«٢٠٢٦/٢/١٨»."""
    iso, _ = parse_date(text)
    if not iso:
        return None
    from datetime import date
    return iso if min_year <= int(iso[:4]) <= date.today().year + 1 else None
