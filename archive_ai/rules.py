# -*- coding: utf-8 -*-
"""
مستخرج قاعدي (regex) لرقم الكتاب وتاريخه من الترويسة.

ليس بديلاً عن النموذج اللغوي، بل **مرجع مستقل للمقارنة**: إذا اتفق الاثنان زادت الثقة،
وإذا اختلفا يُعلَّم الحقل للمراجعة. يبحث فقط بجانب التسميات الصريحة.
"""

import re

from .arabic import clean_text

# «Your Ref» رقم كتاب الطرف الآخر: مستبعد. التسميات الإنجليزية تتطلب «:» حتى لا تطابق كلمات المتن.
_NUM_LABELS = (r"(?:(?<![\w])(?:العدد|الرقم|رقمنا|رقم\s+الكتاب)"
               r"|(?<!Your\s)(?<![\w])(?:Our\s+Ref(?:erence)?|Ref(?:erence)?\.?\s*No\.?|Ref\.?|No\.)(?=\s*:))")
_DATE_LABELS = r"(?:(?<![\w])(?:التاريخ|تاريخ\s+الكتاب)|(?<![\w])Date(?=\s*:))"
_SEP = r"\s*[:：/]?\s*"
# قيمة الرقم: حتى نهاية السطر أو قبل تسمية أخرى (مثل «التاريخ» في نفس السطر)
_STOP = r"(?=\s{2,}|\s+(?:التاريخ|Date|الموافق)\b|$)"


def _lines(text):
    return [clean_text(l) for l in (text or "").split("\n") if l.strip()]


def find_number_candidates(text, max_lines=None):
    """يرجع قائمة (القيمة، رقم السطر) لكل رقم كتاب بجانب تسمية صريحة."""
    out = []
    lines = _lines(text)
    for i, line in enumerate(lines[:max_lines] if max_lines else lines):
        # لا نأخذ أرقام الكتب المشار إليها في المتن
        if re.search(r"(إشارة|اشارة|كتابكم|كتابنا|reference to|your letter)", line, re.I):
            continue
        for m in re.finditer(_NUM_LABELS + _SEP + r"(.+?)" + _STOP, line, re.I):
            val = m.group(1).strip(" .،,:")
            if re.search(r"\d", val) and len(val) <= 40:
                out.append((val, i))
    return out


def find_date_candidates(text, max_lines=None):
    out = []
    lines = _lines(text)
    for i, line in enumerate(lines[:max_lines] if max_lines else lines):
        for m in re.finditer(_DATE_LABELS + _SEP + r"(.+?)" + _STOP, line, re.I):
            val = m.group(1).strip(" .،,:")
            if re.search(r"\d", val):
                out.append((val[:40], i))
    return out
