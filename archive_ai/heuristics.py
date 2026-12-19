# -*- coding: utf-8 -*-
"""
مستخرج سريع لكل الحقول من تخطيط الكتاب الرسمي — بدون نموذج لغوي ولا تنزيل ولا إنترنت.

يعمل بالقواعد (تسميات صريحة + موضع السطر في الترويسة) في أجزاء من الثانية، لذا هو المسار
الافتراضي في البرنامج. النموذج اللغوي المحلي (إن ثُبّت) اختياري ويُستخدم لتحسين النتيجة فقط.

المبدأ: كل قيمة تُنسخ حرفياً من سطر في النص (لا اختراع). إن لم يوجد دليل صريح تبقى null.
أما «نوع المستند» و«الملخص» فهما استنتاج (يُعلَّمان ⓘ في الواجهة).
"""

import re

from .arabic import clean_text
from .dates import parse_date
from .rules import find_date_candidates, find_number_candidates
from .schema import LLMExtraction

# ---------------------------------------------------------------- تسميات
_A = r"(?<![\w])"
_TO = re.compile(_A + r"(?:إلى|الى|إلي|الي|To)\s*[:/：]\s*(.+)$", re.I)
_TO_SIR = re.compile(r"^(?:إلى\s+|الى\s+)?(?:السيد(?:ة)?|السادة|الأخ|الاخ|حضرة|معالي|سيادة|الدكتور|د\.)\s+(.+?)"
                     r"(?:\s+(?:المحترم(?:ة|ون|ين)?|الموقر(?:ة)?))?\s*[.،,]?$")
_FROM = re.compile(_A + r"(?:من|From)\s*[:/：]\s*(.+)$", re.I)
_SUBJ = re.compile(r"^(?:الموضوع|موضوع|م|Subject|Subj|Re)\s*[:/：]\s*(.+)$", re.I)
_ATT = re.compile(r"^(?:المرفقات|المرفق|مرفقات|Attachments?|Enclosures?|Encl)\.?\s*[:/：]\s*(.+)$", re.I)
_CC = re.compile(r"^(?:نسخة\s+منه|نسخه\s+منه|صورة\s+منه|CC|C\.C\.)", re.I)
_DEPT = re.compile(r"^(?:القسم|الشعبة|الجهة)\s+(?:المعني(?:ة)?|المختص(?:ة)?)\s*[:/：]\s*(.+)$")

# أسطر لا تُعدّ جهة مرسلة رغم وجودها في الترويسة
_NOT_SENDER = re.compile(
    r"^(?:بسم\s+الله|جمهورية|الجمهورية|المملكة|دولة|حكومة|سري|عاجل|فوري|شخصي|سري\s+و|"
    r"مذكرة|مذكره|أمر\s+إداري|امر\s+اداري|تعميم|إشعار|اشعار|تقرير|طلب|"
    r"Republic|Kingdom|State\s+of|URGENT|CONFIDENTIAL|SECRET|INTERNAL\s+MEMO|MEMORANDUM|"
    r"CIRCULAR|NOTICE)", re.I)
_SALUTATION = re.compile(r"^(?:تحية\s+طيبة|تحيه\s+طيبه|السلام\s+عليكم|بعد\s+التحية|Dear\b|Greetings)", re.I)
_SIGN_OFF = re.compile(r"^(?:مع\s+(?:التقدير|الشكر|الاحترام)|وتقبلوا|Sincerely|Regards|Best\s+regards|"
                       r"Yours)", re.I)

_KIND_TITLES = [
    ("administrative_order", re.compile(r"(?<![\w])(?:أمر|امر)\s+(?:\w+\s+)?(?:إداري|اداري)(?![\w])")),
    ("circular", re.compile(r"(?<![\w])(?:تعميم|Circular)(?![\w])", re.I)),
    ("internal_memo", re.compile(r"(?<![\w])(?:مذكرة|مذكره|Memorandum|Memo)(?![\w])", re.I)),
    ("report", re.compile(r"^(?:تقرير|Report)(?![\w])", re.I)),
    ("notification", re.compile(r"(?<![\w])(?:إشعار|اشعار|تبليغ|Notice|Notification)(?![\w])", re.I)),
    ("request", re.compile(r"(?<![\w])(?:طلب|Request|Application)(?![\w])", re.I)),
]
_REQUEST_BODY = re.compile(r"(?:أنا\s+المواطن|انا\s+المواطن|أرجو\s+التفضل|ارجو\s+التفضل|مقدم\s+الطلب|"
                           r"I\s+kindly\s+request|I\s+would\s+like\s+to\s+request)", re.I)
_NOTIFY_BODY = re.compile(r"^(?:نشعركم|نبلغكم|نحيطكم\s+علماً\s+بوجوب)")
_CIRCULAR_BODY = re.compile(r"(?:يعمم\s+للعمل|يُعمم|للتعميم|يعمم\s+على)")
_ORDER_BODY = re.compile(r"(?:استناداً|استنادا)\s+(?:إلى|الى)\s+(?:الصلاحيات|الصلاحية).{0,80}(?:تقرر|نقرر|قررنا)")

# كتب مشار إليها: «ذي العدد 550 في 20/2/2026»، «المرقم 233 في 5/1/2026»، «Your Ref: SUP/88»
_REF_RX = re.compile(
    r"(?:ذي|ذو|ذات|بالعدد|بالرقم)?\s*(?:العدد|المرقم(?:ة)?|المرقّم(?:ة)?|المرقمة|رقم|بعدد)\s*[:(]?\s*"
    r"([\w\-/\\.]*\d[\w\-/\\.]*(?:\s*/\s*[\w]+)?)\s*\)?\s*(?:في|بتاريخ|والمؤرخ\s+في|المؤرخ\s+في)\s*"
    r"([\d٠-٩]{1,4}\s*[/\-.]\s*[\d٠-٩]{1,2}\s*[/\-.]\s*[\d٠-٩]{1,4})")
_YOUR_REF = re.compile(r"(?<![\w])(?:Your\s+Ref(?:erence)?|رقمكم|كتابكم\s+رقم)\s*[:/：]\s*(\S+)", re.I)
_EN_REF = re.compile(r"(?:your|our)\s+(?:letter|memo|message)\s+(?:No\.?|Ref\.?|number)\s*:?\s*"
                     r"([A-Za-z0-9][\w\-/.]*\d[\w\-/]*)", re.I)


_PAGE_MARK = re.compile(r"^=+\s*(?:صفحة|Page)\s*\d+\s*=+$", re.I)


_HEADER_LABEL = re.compile(
    r"(?<![\w])(?:العدد|الرقم|رقمنا|رقم\s+الكتاب|التاريخ|تاريخ\s+الكتاب|Our\s+Ref(?:erence)?|"
    r"Your\s+Ref(?:erence)?|Ref(?:erence)?\.?\s*No\.?|Ref\.?|No\.|Date)\s*[:：/]", re.I)


def _lines(text):
    out = [clean_text(l).strip() for l in (text or "").split("\n")]
    return [l for l in out if l and not _PAGE_MARK.match(l)]


def _strip(v):
    v = (v or "").strip(" .،,:؛;-–/")
    v = re.sub(r"\s+(?:المحترم(?:ة|ون|ين)?|الموقر(?:ة)?)\s*[.،,]?$", "", v)
    v = re.sub(r"^(?:السيد(?:ة)?|السادة|حضرة)\s+", "", v)
    return v.strip(" .،,:؛;") or None


def _noisy(line):
    """سطر OCR مشوّه: رموز غريبة أو كلمات قصيرة متقطعة."""
    toks = line.split()
    if not toks or re.search(r"[|©®«»{}\[\]<>~^*_=\\]", line):
        return True
    good = [t for t in toks if re.fullmatch(r"[\w\u0600-\u06FF\ufffd().،,'-]{2,}", t)]
    if len(good) / len(toks) < 0.75:
        return True
    # خليط كلمات عربية ولاتينية قصيرة بلا معنى («العدب ror alto»)
    latin = [t for t in toks if re.fullmatch(r"[A-Za-z]+", t)]
    arabic = [t for t in toks if re.search(r"[\u0600-\u06FF]", t)]
    return bool(latin and arabic and all(len(t) <= 4 for t in latin))


def _is_label_line(line):
    return bool(find_number_candidates(line) or find_date_candidates(line) or _TO.search(line)
                or _SUBJ.match(line) or _FROM.match(line) or _TO_SIR.match(line)
                or _SALUTATION.match(line) or _YOUR_REF.search(line))


def _looks_like_body(line):
    # المتن: سطر طويل أو جملة فعلية تنتهي بنقطة
    return len(line) > 70 or bool(re.search(r"[.!؟?]$", line) and len(line.split()) > 6)


def _date_only(line):
    """سطر يحوي تاريخاً فقط (مثل توقيع الطلبات)."""
    if len(line) > 30 or re.search(r"[A-Za-z\u0621-\u064A]{4,}", re.sub(
            r"(كانون|شباط|آذار|اذار|نيسان|أيار|ايار|حزيران|تموز|آب|اب|أيلول|ايلول|تشرين|الأول|الثاني|"
            r"الاول|يناير|فبراير|مارس|أبريل|ابريل|مايو|يونيو|يوليو|أغسطس|اغسطس|سبتمبر|أكتوبر|اكتوبر|"
            r"نوفمبر|ديسمبر|January|February|March|April|May|June|July|August|September|October|"
            r"November|December)", "", line, flags=re.I)):
        return False
    iso, _ = parse_date(line)
    return bool(iso)


# ---------------------------------------------------------------- الحقول
def find_recipient(lines):
    for ln in lines[:25]:
        if _CC.match(ln):
            continue
        m = _TO.search(ln)
        if m and not re.match(r"^(?:من|From)\b", ln, re.I):
            return _strip(m.group(1))
    for ln in lines[:15]:
        m = _TO_SIR.match(ln)
        if m and len(ln) < 90:
            return _strip(m.group(1))
    return None


def find_subject(lines):
    for ln in lines[:30]:
        m = _SUBJ.match(ln)
        if m:
            return _strip(m.group(1))
    return None


def find_attachments(lines):
    for ln in lines:
        m = _ATT.match(ln)
        if m:
            return m.group(1).strip(" .:") or None
    return None


def find_department(lines):
    for ln in lines:
        m = _DEPT.match(ln)
        if m:
            return _strip(m.group(1))
    return None


def find_related(lines):
    out = []
    for ln in lines:
        for m in _REF_RX.finditer(ln):
            num, dt = m.group(1).strip(), m.group(2).strip()
            # لا نأخذ رقم الكتاب نفسه من الترويسة («العدد: 123»): المرجع داخل جملة فقط
            if ln.startswith(("العدد", "الرقم", "رقمنا")):
                continue
            out.append(f"{num} في {dt}")
        for m in _EN_REF.finditer(ln):
            out.append(m.group(1).strip(" .,"))
        for m in _YOUR_REF.finditer(ln):
            out.append(m.group(1).strip(" .،,"))
    seen, res = set(), []
    for r in out:
        if r not in seen:
            seen.add(r)
            res.append(r)
    return res


def find_sender(lines, kind=None):
    for ln in lines[:15]:
        m = _FROM.match(ln)
        if m:
            return _strip(m.group(1))
    # طلب مواطن: الاسم بعد «مقدم الطلب» أو بين قوسين بعد «أنا المواطن»
    for i, ln in enumerate(lines):
        if re.match(r"^(?:مقدم\s+الطلب|المستدعي|الطالب)\s*[:/]?\s*$", ln) and i + 1 < len(lines):
            nxt = lines[i + 1]
            if len(nxt.split()) <= 5 and not re.search(r"\d", nxt):
                return nxt
        m = re.search(r"(?:أنا|انا)\s+(?:المواطن|الموظف|المواطنة)\s*\(([^)]+)\)", ln)
        if m:
            return m.group(1).strip()
    # طلب بلا ترويسة يبدأ بـ«إلى/»: الموقّع = سطر اسم قصير بعد عبارة الختام وصفة الموقّع
    if lines and (_TO.search(lines[0]) or _TO_SIR.match(lines[0])):
        for i, ln in enumerate(lines):
            if _SIGN_OFF.match(ln):
                for nxt in lines[i + 1:i + 4]:
                    if re.match(r"^(?:الموظف|الموظفة|المواطن|مقدم\s+الطلب|المستدعي|الطالب|التوقيع)\s*[:/]?\s*$", nxt):
                        continue
                    if 2 <= len(nxt.split()) <= 5 and not re.search(r"[\d٠-٩:]", nxt):
                        return nxt
                    break
                break
    # تقرير لجنة: «تقرير لجنة جرد المخازن» → «لجنة جرد المخازن»
    if lines and re.match(r"^تقرير\s+(لجنة|اللجنة)", lines[0]):
        return lines[0].split(None, 1)[1]
    # الترويسة: الأسطر الأولى قبل «إلى/» أو الموضوع أو المتن. في الترويسة ذات العمودين يقع
    # «العدد/التاريخ» على نفس سطر اسم الجهة، فنأخذ الجزء الذي يسبق التسمية.
    parts = []
    for ln in lines[:8]:
        if (_TO.search(ln) or _TO_SIR.match(ln) or _SUBJ.match(ln) or _SALUTATION.match(ln)
                or _looks_like_body(ln)):
            break
        # التسمية قد تُقرأ خطأً بالـOCR (التاريج): أي «كلمة: رقم» في السطر تُعدّ تسمية
        m = _HEADER_LABEL.search(ln) or re.search(r"(?<=\s)\S+\s*[:：]\s*[\d٠-٩]", ln)
        if m:
            ln = ln[:m.start()].strip(" -–/|")
            if not ln:
                continue
        if _NOT_SENDER.match(ln):
            if parts:
                break
            continue
        if re.search(r"\d{3,}|[٠-٩]{3,}", ln) or len(ln) > 60 or _noisy(ln):
            continue
        parts.append(ln)
        if len(parts) == 3:
            break
    return " - ".join(parts) or None


def detect_priority_text(lines):
    head = "\n".join(lines[:12])
    urgent = re.search(r"(?<!\w)[وف]?(عاجل|فوري|urgent|immediate)(?!\w)", head, re.I)
    conf = re.search(r"(?<!\w)[وف]?(سري|سرّي|confidential|secret)(?!\w)", head, re.I)
    # «كتابكم السري ذي العدد…» في المتن ليس علامة أولوية: نشترط أن تكون العلامة سطراً قصيراً
    def short_line(m):
        if not m:
            return False
        start = head.rfind("\n", 0, m.start()) + 1
        end = head.find("\n", m.end())
        line = head[start:end if end != -1 else None]
        return len(line.split()) <= 4
    u, c = short_line(urgent), short_line(conf)
    if u and c:
        return "urgent_confidential"
    return "urgent" if u else ("confidential" if c else None)


def classify(lines, subject, recipient, number):
    title_zone = lines[:6]
    for kind, rx in _KIND_TITLES:
        for ln in title_zone:
            # عنوان مستقل (سطر قصير) أو كلمة الموضوع نفسها
            if len(ln.split()) <= 4 and rx.search(ln) and not _TO.search(ln):
                if kind == "report" and not re.match(r"^(?:تقرير|Report)", ln, re.I):
                    continue
                return kind
    if subject:
        for kind, rx in _KIND_TITLES:
            # «طلب …» في موضوع كتاب رسمي ذي رقم لا يجعله «طلباً» (الطلب: من فرد، بلا رقم صادر)
            if kind == "report" or (kind == "request" and number):
                continue
            # «تعميم» أو «تعميم بشأن …» أو «طلب …»: كلمة النوع في أول الموضوع
            first = subject.split()[0] if subject.split() else ""
            if rx.search(subject) and (len(subject.split()) <= 4 or rx.fullmatch(first)):
                return kind
    body = "\n".join(lines)
    if _CIRCULAR_BODY.search(body):
        return "circular"
    if _ORDER_BODY.search(body) and not recipient:
        return "administrative_order"
    if _REQUEST_BODY.search(body) and not number:
        return "request"
    if any(_NOTIFY_BODY.match(ln) for ln in lines):
        return "notification"
    if number or recipient or subject:
        return "official_letter"
    return "other"


def summarize(lines, max_chars=220):
    """ملخص استخراجي: أول جملة/جملتين من المتن (منسوخة من النص، لا مُولّدة)."""
    body = []
    started = False
    for ln in lines:
        if _SUBJ.match(ln) or _SALUTATION.match(ln):
            started = True
            continue
        if not started and _looks_like_body(ln):
            started = True
        if started:
            if _SIGN_OFF.match(ln) or _ATT.match(ln) or _CC.match(ln):
                break
            if _is_label_line(ln):
                continue
            body.append(ln)
            if sum(len(b) for b in body) >= max_chars:
                break
    s = " ".join(body).strip()
    if len(s) > max_chars:
        cut = s.rfind(" ", 0, max_chars)
        s = s[:cut if cut > 0 else max_chars].rstrip("،, ") + "…"
    return s


def extract_heuristic(text) -> LLMExtraction:
    lines = _lines(text)
    nums = find_number_candidates(text)
    dates = find_date_candidates(text)
    number = nums[0][0] if nums else None
    date = dates[0][0] if dates else None
    if date is None:
        for ln in lines[-8:] + lines[:8]:
            if _date_only(ln):
                date = ln
                break
    recipient = find_recipient(lines)
    subject = find_subject(lines)
    kind = classify(lines, subject, recipient, number)
    if subject is None and kind == "report" and lines:
        subject = lines[0]
    return LLMExtraction(
        document_number=number, document_date=date,
        sender=find_sender(lines, kind), recipient=recipient, subject=subject,
        summary=summarize(lines), document_kind=kind, priority=detect_priority_text(lines),
        department=find_department(lines), attachments=find_attachments(lines),
        related_documents=find_related(lines))


def merge(llm: LLMExtraction, rules: LLMExtraction) -> LLMExtraction:
    """قيم النموذج أولاً؛ الحقول التي تركها فارغة تُكمَّل من القواعد (المنسوخة حرفياً من النص)."""
    data = llm.model_dump()
    for k, v in rules.model_dump().items():
        if data.get(k) in (None, "", []) and v not in (None, "", []):
            data[k] = v
    return LLMExtraction(**data)
