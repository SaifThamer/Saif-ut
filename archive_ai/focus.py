# -*- coding: utf-8 -*-
"""
القراءة المركّزة لحقول الترويسة في الصفحة الأولى: رقم الكتاب (العدد) والتاريخ والموضوع (م/).

لماذا: قراءة الصفحة كاملة دفعة واحدة تخطئ كثيراً في هذه الأسطر بالذات في النسخ المصورة الضعيفة —
الأرقام الهندية تُقرأ حروفاً لاتينية («rr/v/v-va»)، و«م/» تُقرأ «p /»، وسطر الموضوع القصير في الوسط
قد يسقط كلياً. هنا يُحدَّد كل سطر من هذه الأسطر بموضعه في الصفحة (تحت الترويسة، بجوار «العدد/التاريخ»،
وتحت «الى /» مباشرة)، ثم يُقصّ وحده ويُكبَّر ويُقرأ بعدة معالجات (تكبير ×٢ و×٣، تحويل ثنائي Otsu)
بوضع «سطر واحد» وبالعربية فقط، ثم تُصحَّح أرقامه بنموذج الأرقام (numfix)، وتُختار أفضل قراءة.

لا تُخترع أي قيمة: القراءة الجديدة لا تحلّ محل الأصلية إلا إذا كانت أوضح بمقياس صريح (ثقة المحرك
مع خصم للحروف اللاتينية والرموز الشاذة، وتفضيل الرقم/التاريخ سليم الشكل). كل شيء محلي على الجهاز.
"""

import copy
import re
from concurrent.futures import ThreadPoolExecutor

import cv2

from .dates import plausible_date
from .models import TextLine

FOCUS_TOP = 0.55               # الحقول المستهدفة في النصف الأعلى من الصفحة
MAX_TARGETS = 10
_AR = re.compile(r"[\u0621-\u064A]")
_LATIN = re.compile(r"[A-Za-z]")
_JUNK = re.compile(r"[?؟@!{}\[\]\"“”#$%^&*_=~<>©®»«]")
# تسميات مشوّهة شائعة في القراءة الضوئية: «العدب/العدر/العذد…» و«التاريج/التار…»
NUM_LABEL = re.compile(r"(?<![\u0621-\u064A])(?:ال[عغحج][دذرز][دذبرهةو]|الرقم|رقمنا)\s*[:：]?")
DATE_LABEL = re.compile(r"(?<![\u0621-\u064A])(?:الت[اأ]ر[يى]?[خحج]|التار\b)\s*[:：]?")
# «م/» وتشوّهاتها: «p /» أو «/p» (انعكاس اتجاه)، «ح/»، «ج/» …
SUBJ_MARK = re.compile(r"^\s*(?:الموضوع\s*[/|:：]|(?:م|ﻡ|p|P)\s*[/|])\s*\S|^\s*[/|]\s*[pP]\s+[\u0621-\u064A]")
SUBJ_MARK_END = re.compile(r"[\u0621-\u064A].*[/|]\s*[pP]\s*$")
TO_LINE = re.compile(r"^\s*(?:الى|إلى|الي|إلي|اﻟﻰ)\s*[/:：]")
# سطر رقمي مشوّه (أرقام هندية قُرئت لاتينية): قصير، فيه «/» أو «-» وبلا حروف عربية
GARBLED_NUM = re.compile(r"^[\sA-Za-z0-9٠-٩/\\\-.|:*£]{4,24}$")
_DATE_SHAPE = re.compile(r"[\d٠-٩]{1,4}\s*[/\-.]\s*[\d٠-٩]{1,2}\s*[/\-.]\s*[\d٠-٩]{1,4}")


def _focus_engine(engine):
    """نسخة من المحرك لقراءة سطر واحد بالعربية (Tesseract)؛ المحركات الأخرى كما هي."""
    eng = engine
    if hasattr(engine, "psm"):
        eng = copy.copy(engine)
        eng.psm = 7
        if "ara" in (getattr(engine, "langs", "") or ""):
            eng.langs = "ara"
    return eng


def quality(text, conf):
    """مقياس وضوح قراءة سطر: ثقة المحرك مخصوماً منها الحروف اللاتينية والرموز الشاذة."""
    t = re.sub(r"\s", "", text or "")
    if not t:
        return -1.0
    lat = len(_LATIN.findall(t)) / len(t)
    junk = len(_JUNK.findall(t))
    return float(conf or 0) - 0.8 * lat - 0.15 * junk


def _field_bonus(kind, text):
    """تفضيل القراءة التي يظهر فيها الحقل سليماً (رقم بعد «العدد»، تاريخ صالح، «م/» واضحة)."""
    if kind == "subj":
        return 0.15 if re.match(r"^\s*(?:م|الموضوع)\s*/", text) else 0.0
    b = 0.0
    m = NUM_LABEL.search(text)
    if m:
        rest = text[m.end():]
        if re.search(r"[\d٠-٩]{2,}", rest) and not _LATIN.search(rest):
            b += 0.1
    for d in _DATE_SHAPE.finditer(text):
        if plausible_date(d.group(0)):
            b += 0.1
            break
    return b


def _variants(crop):
    for scale, binar in ((2, False), (2, True), (3, True)):
        up = cv2.resize(crop, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
        if binar:
            _, up = cv2.threshold(cv2.GaussianBlur(up, (3, 3), 0), 0, 255,
                                  cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        yield up, scale


def _read_once(eng, img, fix_nums):
    """قراءة صورة سطر: (النص، الثقة، كلمات المحرك بإحداثيات الصورة نفسها)."""
    try:
        res = eng.recognize(img)
    except Exception:
        return "", 0.0, []
    if fix_nums:
        try:
            from .numfix import fix_numbers
            fix_numbers(img, res.lines)
        except Exception:
            pass
    lines = [l for l in res.lines if l.text.strip()]
    if not lines:
        return "", 0.0, []
    text = " ".join(l.text.strip() for l in lines)
    confs = [l.conf for l in lines if l.conf is not None]
    words = [w for l in lines for w in (getattr(l, "words", None) or [])]
    return text, (sum(confs) / len(confs) if confs else (res.mean_conf or 0.0)), words


# أشكال لاتينية شائعة للأرقام الهندية في القراءة الضوئية (تُستعمل داخل سياق رقمي فقط)
_AI_LOOKALIKE = str.maketrans({"v": "٧", "V": "٧", "r": "٢", "l": "١", "I": "١", "|": "١",
                               "o": "٥", "O": "٥", "E": "٤", "£": "٤", "Y": "٢"})


def _numeric_only(gray, box, want_date=False):
    """
    سطر رقمي بلا حروف (مثل تاريخ منفرد بأرقام هندية): نموذج الأرقام مباشرة على السطر كله بهوامش
    مختلفة، وعلى أجزائه بين «/». لا يُقبل إلا ما صار تاريخاً صالحاً أو رقماً سليم الشكل.
    """
    try:
        from .numfix import LineRecognizer, _plausible_years, _well_formed, read_numeric
    except Exception:
        return "", 0.0
    rec = LineRecognizer.get()
    if rec is None:
        return "", 0.0
    H, W = gray.shape[:2]
    x0, y0, x1, y1 = [int(v) for v in box]
    h = max(6, y1 - y0)
    cands = []
    for padx, pady in ((0.6, 0.35), (1.5, 0.35), (3.0, 0.35), (0.8, 0.15)):
        crop = gray[max(0, y0 - int(pady * h)):min(H, y1 + int(pady * h)),
                    max(0, x0 - int(padx * h)):min(W, x1 + int(padx * h))]
        if crop.size == 0:
            continue
        for t, c in (rec.recognize(crop), read_numeric(crop, rec)):
            t = re.sub(r"\s", "", (t or "").translate(_AI_LOOKALIKE))
            if t and re.fullmatch(r"[٠-٩0-9/\-.]+", t):
                cands.append((t, c))
    best = ("", 0.0, -1.0)
    for t, c in cands:
        if plausible_date(t):
            sc = c + 0.3                       # تاريخ صالح: تحقق قوي
        elif not want_date and _well_formed(t) and _plausible_years(t) and re.search(r"[٠-٩0-9]{2,}", t):
            sc = c
        else:
            continue
        if sc > best[2]:
            best = (t, c, sc)
    return best[0], best[1]


def _key(t):
    return re.sub(r"\s", "", t or "")


def read_line(eng, gray, box, kind, fix_nums=True):
    """
    أفضل قراءة مركّزة لمستطيل سطر واحد: (النص، الثقة، المقياس، عدد القراءات المتفقة).
    اتفاق القراءات المستقلة (معالجات مختلفة للصورة) دليل أقوى من ثقة المحرك وحدها.
    """
    H, W = gray.shape[:2]
    x0, y0, x1, y1 = [int(v) for v in box]
    h = max(6, y1 - y0)
    crop = gray[max(0, y0 - int(0.35 * h)):min(H, y1 + int(0.35 * h)),
                max(0, x0 - int(0.6 * h)):min(W, x1 + int(0.6 * h))]
    if crop.size == 0 or crop.shape[0] < 6 or crop.shape[1] < 6:
        return "", 0.0, -1.0, 0
    if kind == "numline":
        t, c = _numeric_only(gray, box)
        if t:
            q = c + _field_bonus(kind, t) + (0.2 if plausible_date(t) else 0.0)
            return t, c, q, 2                  # تحقق شكلي صريح (تاريخ صالح/رقم سليم)
    cx0, cy0 = max(0, x0 - int(0.6 * h)), max(0, y0 - int(0.35 * h))
    reads = []
    for img, scale in _variants(crop):
        t, c, words = _read_once(eng, img, fix_nums)
        if not t.strip():
            continue
        if kind == "num":                      # «/» قُرئت ألفاً داخل الاختصار: تحقق من الشكل (رخيص)
            t = _fix_number_value(gray, t, words, scale, cx0, cy0) or t
        reads.append((t, c, quality(t, c) + _field_bonus(kind, t), words, scale))
    if not reads:
        return "", 0.0, -1.0, 0
    votes = {}
    for r in reads:
        votes[_key(r[0])] = votes.get(_key(r[0]), 0) + 1
    t, c, q, words, scale = max(reads, key=lambda r: (r[2] + 0.08 * (votes[_key(r[0])] - 1)))
    agree = votes[_key(t)]
    if kind == "num":
        fixed = _fix_date_value(gray, t, words, scale, cx0, cy0)
        if fixed:
            return fixed, c, q + 0.25, max(agree, 2)
    return t, c, q, agree


def _fix_number_value(gray, text, words, scale, cx0, cy0, box=None):
    """
    «العدد : <بادئة مختصرة>/…»: يقرأ Tesseract الخط المائل «/» بين حرفين عربيين ألفاً («ع/ص» ← «عاص»،
    «م ش/ت» ← «م شات»). الألف عمودية والخط المائل مائل، فتُعدّ الخطوط المائلة في صورة القيمة من شكلها
    (numfix._slash_spans)؛ وإن زادت على ما قرأه Tesseract تُعاد الألف داخل الاختصارات القصيرة (٤ حروف
    فأقل) خطاً مائلاً، بعدد الفرق فقط ومن اليمين. لا يُغيَّر أي حرف آخر.
    """
    try:
        from .numfix import _slash_spans
    except Exception:
        return None
    m = NUM_LABEL.search(text)
    if m and DATE_LABEL.search(text[m.end():]):
        return None
    if not m and (DATE_LABEL.search(text) or not re.search(r"[\d٠-٩]{2,}", text)):
        return None
    head = text[:m.end()] if m else ""
    rest = text[len(head):].strip(" :：")
    if "ا" not in rest:
        return None
    H, W = gray.shape[:2]
    if box is not None:                       # السطر كله (التسمية «العدد :» لا خطوط مائلة فيها)
        x0, y0, x1, y1 = box
    else:
        label = set(head.split())
        vals = [w for w in words if w.text.strip(" :：") and w.text not in label
                and not NUM_LABEL.fullmatch(w.text.strip(" :："))]
        if not vals:
            return None
        x0, y0 = min(w.x0 for w in vals) / scale + cx0, min(w.y0 for w in vals) / scale + cy0
        x1, y1 = max(w.x1 for w in vals) / scale + cx0, max(w.y1 for w in vals) / scale + cy0
    h = max(6, y1 - y0)
    crop = gray[max(0, int(y0 - 0.15 * h)):min(H, int(y1 + 0.15 * h)),
                max(0, int(x0 - 0.2 * h)):min(W, int(x1 + 0.2 * h))]
    if crop.size == 0:
        return None
    up = cv2.resize(crop, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
    _, bw = cv2.threshold(up, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    deficit = len(_slash_spans(bw)) - rest.count("/")
    if deficit <= 0:
        return None
    toks = rest.split(" ")
    for i in range(len(toks)):                 # من اليمين (أول الاختصار)
        t = toks[i]
        if deficit <= 0:
            break
        core = t.split("/")[0] if "/" in t and re.search(r"[\d٠-٩]", t) else t
        if 2 <= len(core) <= 5 and re.fullmatch(r"[\u0621-\u064A]+", core) and "ا" in core:
            n = min(deficit, core.count("ا"))
            toks[i] = core.replace("ا", "/", n) + t[len(core):]
            deficit -= n
            continue
        if 2 <= len(t) <= 4 and re.fullmatch(r"[\u0621-\u064A]+", t) and "ا" in t:
            n = min(deficit, t.count("ا"))
            toks[i] = t.replace("ا", "/", n)
            deficit -= n
    new = " ".join(toks)
    if new == rest:
        return None
    return (head.rstrip(" :：") + " : " + new) if head else new


def _fix_date_value(gray, text, words, scale, cx0, cy0):
    """
    «التاريخ : <قيمة>» والقيمة ليست تاريخاً صالحاً (أرقام هندية قُرئت خطأ): تُقصّ القيمة وحدها
    وتُقرأ بنموذج الأرقام؛ تُقبل فقط إن صارت تاريخاً صالحاً.
    """
    m = DATE_LABEL.search(text)
    if not m:
        return None
    rest = text[m.end():].strip(" :：")
    if not rest or any(plausible_date(d.group(0)) for d in _DATE_SHAPE.finditer(rest)):
        return None
    vals = [w for w in words if re.search(r"[\d٠-٩]", w.text) and not _AR.search(w.text)]
    if not vals:
        return None
    box = (min(w.x0 for w in vals) / scale + cx0, min(w.y0 for w in vals) / scale + cy0,
           max(w.x1 for w in vals) / scale + cx0, max(w.y1 for w in vals) / scale + cy0)
    val, _ = _numeric_only(gray, box, want_date=True)
    if not val or not plausible_date(val):
        return None
    return text[:m.end()].rstrip(" :：") + " : " + val


def _overlap_x(a, b):
    return min(a[2], b[2]) - max(a[0], b[0])


def find_targets(lines, H, W):
    """
    الأسطر المستهدفة: [(فهرس السطر أو None لسطر جديد، المستطيل، النوع)].
    النوع: num (العدد/التاريخ)، numline (سطر رقمي مشوّه)، subj (الموضوع).
    """
    out, to_line = [], None
    for i, ln in enumerate(lines):
        b = ln.bbox
        if not b or b[1] > H * FOCUS_TOP:
            continue
        t = ln.text or ""
        if NUM_LABEL.search(t) or DATE_LABEL.search(t):
            out.append((i, b, "num"))
        elif SUBJ_MARK.match(t) or SUBJ_MARK_END.search(t):
            out.append((i, b, "subj"))
        elif TO_LINE.match(t):
            if to_line is None:
                to_line = (i, b)
        elif not _AR.search(t) and GARBLED_NUM.match(t) and b[0] > W * 0.3 \
                and (re.search(r"[/\-]", t) or len(re.findall(r"[\d٠-٩]", t)) >= 4):
            out.append((i, b, "numline"))       # تاريخ/رقم منفرد في الترويسة قُرئ مشوّهاً
        elif b[0] > W * 0.45 and len(t) <= 26 and len(re.findall(r"[\d٠-٩]", t)) >= 2 \
                and b[1] < H * 0.35:
            out.append((i, b, "num"))           # رقم دون تسمية في يمين الترويسة (فوق التاريخ)
    if to_line is not None and not any(k == "subj" for _, _, k in out):
        # الموضوع يأتي غالباً تحت «الى /» مباشرة: السطر التالي هندسياً، أو منطقته إن سقط من القراءة
        ti, tb = to_line
        th = max(8, tb[3] - tb[1])
        below = [(i, ln.bbox) for i, ln in enumerate(lines)
                 if ln.bbox and tb[3] - 0.3 * th < ln.bbox[1] < tb[3] + 1.6 * th and i != ti]
        if below:
            i, b = min(below, key=lambda x: x[1][1])
            out.append((i, b, "subj"))
        else:
            out.append((None, (int(W * 0.12), int(tb[3] + 0.1 * th), int(W * 0.88),
                               int(tb[3] + 1.25 * th)), "subj"))
    return out[:MAX_TARGETS]


def refine(gray, engine, lines, text, fix_nums=True):
    """
    يعيد قراءة أسطر الحقول ويستبدل الأصلية بالأوضح. يرجع (lines, text, عدد الأسطر المحسّنة).
    lines: أسطر TextLine بإحداثيات على gray نفسها.
    """
    H, W = gray.shape[:2]
    targets = find_targets(lines, H, W)
    if not targets:
        return lines, text, 0
    eng = _focus_engine(engine)
    workers = 4 if getattr(engine, "parallel_safe", False) else 1
    with ThreadPoolExecutor(max_workers=workers) as ex:
        results = list(ex.map(lambda t: read_line(eng, gray, t[1], t[2], fix_nums), targets))
    lines = list(lines)
    targets_old = {i: lines[i].text for i, _, _ in targets if i is not None}
    changed, inserts = 0, []
    for (idx, box, kind), (new, conf, q, agree) in zip(targets, results):
        new = new.strip()
        if not new:
            continue
        if idx is None:                       # سطر موضوع سقط من القراءة الكاملة
            if SUBJ_MARK.match(new) and _AR.search(new) and q > 0.45:
                inserts.append((box, new, conf))
            continue
        old = lines[idx]
        if kind == "num" and old.bbox:
            fixed_old = _fix_number_value(gray, old.text, [], 1, 0, 0, box=old.bbox)
            if fixed_old:                     # الأصل نفسه بعد إعادة «/» التي قُرئت ألفاً
                old = TextLine(text=fixed_old, confidence=old.confidence, bbox=old.bbox)
                lines[idx] = old
                text = _replace_line(text, targets_old[idx], fixed_old)
                changed += 1
        q_old = quality(old.text, old.confidence) + _field_bonus(kind, old.text)
        if kind == "subj" and not (SUBJ_MARK.match(new) or SUBJ_MARK_END.search(new)):
            continue                          # لم تظهر «م/» في القراءة المركّزة: لا نخمّن
        if _key(new) == _key(old.text):
            continue
        if kind == "numline" and not plausible_date(new) \
                and new.count("/") < min(2, len(re.findall(r"[/\-]", old.text))):
            continue                          # أسقطت القراءة فواصل التاريخ: الأصل أصدق دلالة
        # تُستبدل إن كانت أوضح، أو إن اتفقت عليها قراءتان مستقلتان على الأقل ولم تكن أضعف بوضوح
        if not (q > q_old + 0.02 or (agree >= 2 and q >= q_old - 0.05)):
            continue
        lines[idx] = TextLine(text=new, confidence=conf, bbox=old.bbox)
        text = _replace_line(text, old.text, new)
        changed += 1
    for box, new, conf in inserts:
        # يُدرج بعد سطر «الى /» في النص (ترتيب القراءة)
        to_i = next((i for i, ln in enumerate(lines) if TO_LINE.match(ln.text or "")), None)
        nl = TextLine(text=new, confidence=conf, bbox=tuple(float(v) for v in box))
        if to_i is None:
            lines.append(nl)
            text = text.rstrip("\n") + "\n" + new
        else:
            to_txt = lines[to_i].text
            lines.insert(to_i + 1, nl)
            text = _replace_line(text, to_txt, to_txt + "\n" + new)
        changed += 1
    return lines, text, changed


def _replace_line(text, old, new):
    """استبدال سطر كامل (أول تطابق كسطر مستقل)."""
    parts = text.split("\n")
    for i, p in enumerate(parts):
        if p == old:
            parts[i] = new
            return "\n".join(parts)
    pos = text.find(old)
    return text if pos < 0 else text[:pos] + new + text[pos + len(old):]
