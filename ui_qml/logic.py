# -*- coding: utf-8 -*-
"""
منطق الواجهة الخالص (دون عناصر رسومية) — مشترك بين الواجهة الجديدة (QML) والاختبارات.
ينقل حرفياً قواعد الواجهة السابقة: التحقق من الحقول، حالة كل حقل، توزيع الجهة على المستويات.
"""

from collections import Counter
from datetime import datetime

from archive_ai import org_units as ou
from archive_ai import store
from archive_ai.dates import parse_date

DIRECTIONS = [("incoming", "وارد"), ("outgoing", "صادر"), ("misc", "متفرقة")]
DIRECTION_LABELS = dict(DIRECTIONS)
DIRECTION_FROM_TYPE = {"incoming_letter": "incoming", "outgoing_letter": "outgoing"}
SENDER_LABEL = {"incoming": "الجهة الوارد منها الكتاب", "outgoing": "الجهة المُصدِرة",
                "misc": "الجهة", None: "الجهة الوارد منها الكتاب", "": "الجهة الوارد منها الكتاب"}
SENDER_TYPES = ["وزارة", "دائرة", "قسم", "شعبة", "وحدة", "هيئة", "مديرية"]

MATCH_LABELS = {"exact": "مطابق حرفياً", "normalized": "مطابق بعد التطبيع",
                "approximate": "مشابه تقريبياً"}
METHOD_LABELS = {"text_layer": "طبقة نص PDF", "ocr": "قراءة ضوئية OCR", "failed": "فشلت"}
SEVERE = {"not_in_text", "bad_date", "future_date", "unreadable_chars", "same_sender_recipient"}
STATUS_KEYS = ("direction", "document_number", "document_date", "sender", "recipient", "subject")


def empty_form():
    return {"direction": "", "number": "", "date": "", "dateNote": "",
            "levels": {k: "" for k in ou.LEVEL_KEYS}, "recipient": "", "subject": "", "notes": ""}


def form_values(form):
    """نموذج QML ← القيم بأسماء أعمدة قاعدة البيانات (كما في LetterForm.values)."""
    lv = {k: " ".join(str((form.get("levels") or {}).get(k) or "").split()) for k in ou.LEVEL_KEYS}

    def t(key):
        return str(form.get(key) or "").strip() or None

    return {
        "direction": t("direction"),
        "letter_number": t("number"),
        "letter_date": t("date"),
        "sender_name": ou.compose(lv) or None,
        "sender_type": ou.sender_type(lv),
        "recipient": t("recipient"),
        "subject": t("subject"),
        "notes": t("notes"),
        "levels": lv,
    }


def validate(form):
    """(القيم مع التاريخ بصيغة ISO، رسالة الخطأ أو None) — نفس قواعد LetterForm.validate."""
    v = form_values(form)
    if v["direction"] not in DIRECTION_LABELS:
        return v, "اختر نوع الكتاب: وارد أو صادر أو متفرقة."
    if v["letter_date"]:
        iso, _ = parse_date(v["letter_date"])
        if not iso:
            return v, "أدخل التاريخ بصيغة yyyy-mm-dd (أو كما ورد مثل 15/3/2026) أو اتركه فارغاً."
        v["letter_date"] = iso
    if not (v["letter_number"] or v["subject"] or v["sender_name"]):
        return v, "أدخل على الأقل رقم الكتاب أو عنوانه أو الجهة."
    return v, None


def record_from(v, language=None):
    return store.ReviewedRecord(
        letter_number=v["letter_number"], letter_date=v["letter_date"],
        sender_name=v["sender_name"], sender_type=v["sender_type"], recipient=v["recipient"],
        subject=v["subject"], language=language, notes=v["notes"], direction=v["direction"])


def display_data(v):
    """صفوف شاشة «تأكيد الحفظ» للإدخال اليدوي."""
    return [
        {"label": "وارد / صادر / متفرقة", "value": DIRECTION_LABELS.get(v.get("direction") or "", "")},
        {"label": "رقم / عدد الكتاب", "value": v.get("letter_number") or ""},
        {"label": "تاريخ الكتاب", "value": v.get("letter_date") or ""},
        {"label": "الجهة", "value": v.get("sender_name") or ""},
        {"label": "إلى", "value": v.get("recipient") or ""},
        {"label": "عنوان الكتاب م/", "value": v.get("subject") or ""},
        {"label": "الملاحظات", "value": v.get("notes") or ""},
    ]


def split_levels(text, units, default_ministry=None):
    """يوزّع الجهة على المستويات مع مطابقة القوائم. يرجع (المستويات، هل أُضيفت الوزارة الافتراضية)."""
    lv = ou.match_levels(text or "", units)
    used_default = False
    if default_ministry and not lv.get("ministry") and lv:
        lv["ministry"] = default_ministry
        used_default = True
    return {k: lv.get(k) or "" for k in ou.LEVEL_KEYS}, used_default


def field_status(fr, extra_tip="", force_kind=None):
    """حالة مؤشر الحقل: {kind, tip, suggestion, suggestionIso, page, bbox} (كما في FieldRow)."""
    out = {"kind": force_kind or "empty", "tip": extra_tip, "suggestion": "", "suggestionIso": "",
           "hasSource": False}
    if fr is None:
        return out
    lines = list(fr.messages)
    if fr.source:
        s = fr.source
        loc = (f"المصدر: صفحة {s.page_no}، سطر {s.line_no} — {METHOD_LABELS.get(s.method, s.method)}، "
               f"{MATCH_LABELS.get(s.match, s.match)}")
        if s.ocr_confidence is not None:
            loc += f"، ثقة OCR للسطر {s.ocr_confidence:.0%}"
        lines.append(loc)
        out["hasSource"] = bool(s.bbox)
    if extra_tip:
        lines.append(extra_tip)
    empty = fr.value in (None, "", [])
    if empty and not fr.flags:
        kind = "empty"
    elif set(fr.flags) & SEVERE:
        kind = "bad"
    elif fr.flags:
        kind = "warn"
    elif fr.inferred or force_kind == "inferred":
        kind = "inferred"
    else:
        kind = "ok"
    out["kind"] = kind
    out["tip"] = "\n".join(lines) or "لا ملاحظات"
    if fr.suggestion:
        out["suggestion"] = str(fr.suggestion)
        iso, _ = parse_date(str(fr.suggestion))
        out["suggestionIso"] = iso or ""
    return out


def row_get(row, key):
    try:
        return row[key] if key in row.keys() else None
    except (AttributeError, IndexError, KeyError):
        return None


def row_dict(r):
    d = row_get(r, "direction") or ""
    return {
        "id": int(r["id"]), "direction": d, "directionText": DIRECTION_LABELS.get(d, ""),
        "number": r["letter_number"] or "", "date": r["letter_date"] or "",
        "senderType": r["sender_type"] or "", "sender": r["sender_name"] or "",
        "recipient": row_get(r, "recipient") or "", "subject": r["subject"] or "",
        "notes": r["notes"] or "", "createdAt": row_get(r, "created_at") or "",
    }


def dashboard_stats(rows, now=None):
    now = now or datetime.now()
    month_key = now.strftime("%Y-%m")
    types = Counter((r["sender_type"] or "").strip() for r in rows
                    if (r["sender_type"] or "").strip())
    dirs = Counter(row_get(r, "direction") or "" for r in rows)
    top = types.most_common(1)[0] if types else ("—", 0)
    most = max(types.values()) if types else 1
    return {
        "greeting": "صباح الخير" if now.hour < 12 else "مساء الخير",
        "today": now.strftime("%Y-%m-%d"),
        "total": len(rows),
        "month": sum(1 for r in rows if (row_get(r, "created_at") or "").startswith(month_key)),
        "monthKey": month_key,
        "year": sum(1 for r in rows if (r["letter_date"] or "").startswith(str(now.year))),
        "yearKey": str(now.year),
        "topType": top[0], "topCount": top[1],
        "incoming": dirs.get("incoming", 0), "outgoing": dirs.get("outgoing", 0),
        "misc": dirs.get("misc", 0),
        "distribution": [{"name": t, "count": n, "frac": n / most} for t, n in types.most_common(7)],
    }
