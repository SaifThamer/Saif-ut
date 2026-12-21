# -*- coding: utf-8 -*-
"""
الهيكل التنظيمي للجهة المرسلة: الوزارة ← الدائرة ← القسم ← الشعبة ← الوحدة.

- يوزّع اسم الجهة المستخرج من الكتاب («الهيأة العامة لتشغيل… - قسم التخطيط») على المستويات.
- يطابق كل جزء مع القوائم المحفوظة (تطبيع الهمزات والتاء المربوطة) ويرجع الاسم المحفوظ إن تطابقا،
  وإلا يبقي النص كما ورد في الكتاب.
- يركّب الاسم الكامل للحفظ في عمود sender_name («… - … - …») ونوع الجهة (أعمق مستوى).
لا يخترع مستوى غير موجود في النص؛ الوزارة الافتراضية تُعرض فقط وتُعلَّم كمستنتجة.
"""

import re
from difflib import SequenceMatcher

# (المفتاح، عنوان الحقل، نوع الجهة المحفوظ في sender_type)
LEVELS = [
    ("ministry", "الوزارة", "وزارة"),
    ("directorate", "الدائرة", "دائرة"),
    ("section", "القسم", "قسم"),
    ("division", "الشعبة", "شعبة"),
    ("unit", "الوحدة", "وحدة"),
]
LEVEL_KEYS = [k for k, _, _ in LEVELS]
DEFAULT_MINISTRY = "وزارة الموارد المائية"
SEPARATOR = " - "

_WORDS = {
    "ministry": r"وزا[رز][ةه]",               # «وزازة»: خطأ قراءة شائع (ر←ز)
    "directorate": r"(?:دائر[ةه]|هي[ئأا][ةه]|مدير[يب][ةه]|مكتب|مجلس|شرك[ةه]|مركز|جامع[ةه]|كلي[ةه]|"
                   r"محافظ[ةه]|رئاس[ةه]|إدار[ةه]|ادار[ةه]|مشروع|مؤسس[ةه])",
    "section": r"(?:قسم|أقسام|اقسام)",
    "division": r"شعب[ةه]",
    "unit": r"وحد[ةه]",
}
_LEVEL_RX = {k: re.compile(r"^(?:ال)?" + w + r"(?:\s|$)") for k, w in _WORDS.items()}


def normalize(s):
    s = re.sub(r"[\u064B-\u0652\u0640]", "", s or "")          # تشكيل وتطويل
    s = re.sub(r"[أإآ]", "ا", s).replace("ة", "ه").replace("ى", "ي").replace("ئ", "ي")
    s = re.sub(r"(^|\s)ال", r"\1", s)
    return re.sub(r"\s+", " ", s).strip()


def level_of(part):
    p = (part or "").strip()
    for k in LEVEL_KEYS:
        if _LEVEL_RX[k].match(p):
            return k
    return None


# كلمات قوية تبدأ مستوى أعمق حتى بلا فاصل: «دائرة … قسم …» ← دائرة | قسم
_INNER = {
    "directorate": r"(?:دائر[ةه]|مديري[ةه]|هي[ئأ][ةه])",
    "section": r"قسم",
    "division": r"شعب[ةه]",
    "unit": r"وحد[ةه]",
}
_INNER_RX = re.compile(r"\s(?=(?:ال)?(?:" + "|".join(_INNER.values()) + r")\s)")


def _split_inner(part):
    """يقسم الجزء عند كلمة مستوى أعمق من مستواه فقط (لا يقسم «قسم شؤون دائرة…» عكسياً)."""
    out = [part]
    while True:
        cur = out[-1]
        lvl = level_of(cur)
        if lvl is None:
            return out
        for m in _INNER_RX.finditer(cur):
            nxt = level_of(cur[m.end():])
            if nxt and LEVEL_KEYS.index(nxt) > LEVEL_KEYS.index(lvl):
                out[-1:] = [cur[:m.start()].strip(), cur[m.end():].strip()]
                break
        else:
            return out


def split_sender(text):
    """«وزارة … - الهيأة … - قسم …» ← {level: part}. الأجزاء غير المصنفة تذهب لأول مستوى فارغ بعد آخر مستوى."""
    out = {}
    last = -1
    parts = []
    for part in re.split(r"\s+[-–]\s+|\s*/\s*|\n|،", text or ""):
        part = part.strip(" -–،")
        if part:
            parts.extend(_split_inner(part))
    for part in parts:
        k = level_of(part)
        if k is None:
            free = [i for i in range(max(last + 1, 1), len(LEVEL_KEYS)) if LEVEL_KEYS[i] not in out]
            if not free:
                continue
            k = LEVEL_KEYS[free[0]]
        if k in out:                     # مستوى مكرر: نُلحقه بالموجود بدل إسقاطه
            out[k] = out[k] + " " + part
        else:
            out[k] = part
        last = max(last, LEVEL_KEYS.index(k))
    return out


def best_match(value, known, threshold=0.85):
    """الاسم المحفوظ المطابق (بعد التطبيع أو تشابه ≥ العتبة)، وإلا القيمة كما هي."""
    if not value:
        return value
    nv = normalize(value)
    best, score = None, 0.0
    for k in known or []:
        nk = normalize(k)
        if nk == nv:
            return k
        r = SequenceMatcher(None, nv, nk).ratio()
        if r > score:
            best, score = k, r
    return best if best is not None and score >= threshold else value


def match_levels(text, units):
    """توزيع النص المستخرج على المستويات مع مطابقة القوائم المحفوظة."""
    parts = split_sender(text)
    return {k: best_match(v, (units or {}).get(k, [])) for k, v in parts.items()}


def compose(levels):
    return SEPARATOR.join(levels[k].strip() for k in LEVEL_KEYS if (levels.get(k) or "").strip())


def sender_type(levels):
    """نوع الجهة = أعمق مستوى معبّأ."""
    for k, _, t in reversed(LEVELS):
        if (levels.get(k) or "").strip():
            return t
    return None


def default_units():
    return {k: ([DEFAULT_MINISTRY] if k == "ministry" else []) for k in LEVEL_KEYS}


def units_from_config(cfg):
    units = default_units()
    for k, v in ((cfg or {}).get("org_units") or {}).items():
        if k in units and isinstance(v, list):
            units[k] = [x for x in v if isinstance(x, str) and x.strip()]
    return units


def learn(units, levels):
    """يضيف الأسماء الجديدة إلى القوائم (يرجع True إن تغيّر شيء)."""
    changed = False
    for k in LEVEL_KEYS:
        v = (levels.get(k) or "").strip()
        if v and not any(normalize(v) == normalize(x) for x in units.get(k, [])):
            units.setdefault(k, []).append(v)
            changed = True
    return changed
