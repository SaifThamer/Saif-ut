# -*- coding: utf-8 -*-
"""
مستخرج سريع لكل الحقول من تخطيط الكتاب الرسمي — بدون نموذج لغوي ولا تنزيل ولا إنترنت.

يعمل بالقواعد (تسميات صريحة + موضع السطر في الترويسة) في أجزاء من الثانية، لذا هو المسار
الافتراضي في البرنامج. النموذج اللغوي المحلي (إن ثُبّت) اختياري ويُستخدم لتحسين النتيجة فقط.

المبدأ: كل قيمة تُنسخ حرفياً من سطر في النص (لا اختراع). إن لم يوجد دليل صريح تبقى null.
أما «نوع المستند» و«الملخص» فهما استنتاج (يُعلَّمان ⓘ في الواجهة).
"""

import re
from difflib import SequenceMatcher

from .arabic import clean_text
from .dates import parse_date, plausible_date
from .rules import find_date_candidates, find_number_candidates
from .schema import LLMExtraction

# ---------------------------------------------------------------- تسميات
_A = r"(?<![\w])"
_TO = re.compile(_A + r"(?:إلى|الى|إلي|الي|To)\s*[:/：]\s*(.+)$", re.I)
_TO_SIR = re.compile(r"^(?:إلى\s+|الى\s+)?(?:السيد(?:ة)?|السادة|الأخ|الاخ|حضرة|معالي|سيادة|الدكتور|د\.)\s+(.+?)"
                     r"(?:\s+(?:المحترم(?:ة|ون|ين)?|الموقر(?:ة)?))?\s*[.،,]?$")
_FROM = re.compile(_A + r"(?:من|From)\s*[:/：]\s*(.+)$", re.I)
_SUBJ = re.compile(r"^(?:الموضوع|موضوع|م|Subject|Subj|Re)\s*[:/：]\s*(.+)$", re.I)
# «م/» كما تشوّهها القراءة الضوئية في الكتب العربية: «p /» أو «/p» (انعكاس الاتجاه) أو «… / p» في آخر السطر.
# تُقبل فقط إذا كان بعدها نص عربي، فلا تطابق سطراً إنجليزياً.
_SUBJ_OCR = re.compile(r"^(?:[pP]\s*[/|]|[/|]\s*[pP](?=\s))\s*([\u0621-\u064A].*)$")
_SUBJ_OCR_END = re.compile(r"^([\u0621-\u064A][^/|]*?)\s*[/|]\s*[pP]$")
_ATT_WORD = r"(?:المر\s?ا?فقات|المرفق|مرفقات|Attachments?|Enclosures?|Encl)"
_ATT = re.compile(r"^" + _ATT_WORD + r"\.?\s*[:/：]\s*(.+)$", re.I)
# «المرافقات» وحدها، أو يتبعها ضجيج OCR بلا كلمة عربية حقيقية («المرافقات - ج 3»)
_ATT_ALONE = re.compile(r"^" + _ATT_WORD + r"\.?\s*[:/：]?(?:[^\u0621-\u064A]*|.*?\s[\u0621-\u064A]\s.*)$", re.I)
_BULLET = re.compile(r"^(?:[•·●▪◦○©®*\-–]|[oO0ه](?=\s)|LJ|[\d٠-٩]{1,2}\s*[-.)])\s*")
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
    ("circular", re.compile(r"(?<![\w])(?:تعميم|اعمام|إعمام|Circular)(?![\w])", re.I)),
    ("internal_memo", re.compile(r"(?<![\w])(?:مذكرة|مذكره|Memorandum|Memo)(?![\w])", re.I)),
    ("report", re.compile(r"^(?:تقرير|Report)(?![\w])", re.I)),
    ("notification", re.compile(r"(?<![\w])(?:إشعار|اشعار|تبليغ|Notice|Notification)(?![\w])", re.I)),
    ("request", re.compile(r"(?<![\w])(?:طلب|Request|Application)(?![\w])", re.I)),
]
_REQUEST_BODY = re.compile(r"(?:أنا\s+المواطن|انا\s+المواطن|أرجو\s+التفضل|ارجو\s+التفضل|مقدم\s+الطلب|"
                           r"I\s+kindly\s+request|I\s+would\s+like\s+to\s+request)", re.I)
_NOTIFY_BODY = re.compile(r"^(?:نشعركم|نبلغكم|نحيطكم\s+علماً\s+بوجوب)")
_CIRCULAR_BODY = re.compile(r"(?:يعمم\s+للعمل|يُعمم|للتعميم|يعمم\s+على|للإعمام|للاعمام)")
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
    # صف نجوم/زخرفة يقرؤه OCR كلمات قصيرة مكررة («ok ok عد مد ok …»)
    if len(toks) >= 6:
        short = sum(1 for t in toks if len(t) <= 3)
        if short / len(toks) >= 0.6 or len(set(toks)) / len(toks) < 0.5:
            return True
    # خليط كلمات عربية ولاتينية قصيرة بلا معنى («العدب ror alto»)
    latin = [t for t in toks if re.fullmatch(r"[A-Za-z]+", t)]
    arabic = [t for t in toks if re.search(r"[\u0600-\u06FF]", t)]
    return bool(latin and arabic and all(len(t) <= 4 for t in latin))


def _arabic_doc(lines):
    text = " ".join(lines)
    ar = len(re.findall(r"[\u0621-\u064A]", text))
    la = len(re.findall(r"[A-Za-z]", text))
    return ar > 2 * la


_JUNK_TOKEN = re.compile(r"^(?:[A-Za-z!?.()]{1,5}|[^\w\u0600-\u06FF\d٠-٩()/+\-]+|"
                         r".*[¥“”‘’™§¶£€$%&@#].*)$")


def _trim_junk(v):
    """حذف ذيل ضجيج OCR: رموز وحروف مفردة وأرقام منفردة في آخر القيمة."""
    toks = (v or "").split()
    while toks and (len(toks[-1]) <= 1 or re.fullmatch(r"[\d٠-٩=~—\-|.:]+", toks[-1])):
        toks.pop()
    return " ".join(toks).strip(" .:-")


_ORG_WORD = re.compile(
    # أخطاء قراءة شائعة مقبولة في كلمة الجهة فقط: «وزازة» (ر←ز) و«مديربة» (ي←ب)
    r"(?<![\w])(?:ال)?(?:وزا[رز][ةه]|هيئ[ةه]|هيأ[ةه]|دائر[ةه]|مدير[يب][ةه]|مديريات|قسم|شعب[ةه]|شرك[ةه]|جامع[ةه]|"
    r"كلي[ةه]|مكتب|مجلس|محكم[ةه]|مصرف|مستشفى|رئاس[ةه]|ديوان|لجن[ةه]|مركز|معهد|إدار[ةه]|ادار[ةه]|"
    r"أمان[ةه]|امان[ةه]|محافظ[ةه]|بلدي[ةه]|نقاب[ةه]|اتحاد|مؤسس[ةه]|جهاز|وحد[ةه]|فرع|عماد[ةه]|مدرس[ةه]|"
    r"سفار[ةه]|قنصلي[ةه]|منظم[ةه]|صندوق|بنك|مختبر|مصلح[ةه]|ادار[ةه]|الدائر[ةه]|القسم|الشعب[ةه])"
    r"(?![\w])")


def _drop_latin_junk(line):
    """في سطر عربي: حذف بقايا OCR اللاتينية القصيرة («ABS»، «hl»، «Y-Y1/0/¥-») — لا تُضاف كلمات."""
    toks = line.split()
    ar = sum(1 for t in toks if re.search(r"[\u0621-\u064A]", t))
    lettered = sum(1 for t in toks if re.search(r"[A-Za-z\u0621-\u064A]", t))
    if not toks or not lettered or ar / lettered < 0.6:
        return line
    return " ".join(t for t in toks if not _JUNK_TOKEN.match(t)).strip()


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


_NON_CONNECTING = "اأإآدذرزوؤة"


def _join_split_letters(v):
    """
    القراءة الضوئية تفصل الكلمة عند الفراغ الطبيعي بعد الحروف التي لا تتصل بما بعدها
    («اعمام» ← «اعما م»). حرف عربي منفرد (غير «و» العاطفة) بعد كلمة تنتهي بأحدها يُعاد وصله.
    """
    toks = v.split(" ")
    out = []
    for t in toks:
        if (out and len(t) == 1 and _AR_LETTER.match(t) and t != "و"
                and out[-1] and out[-1][-1] in _NON_CONNECTING):
            out[-1] += t
        else:
            out.append(t)
    return " ".join(out)


def _clean_subject(v):
    v = _strip(v)
    if v and _AR_LETTER.search(v):
        # بقايا قراءة ضوئية في آخر الموضوع العربي: رقم أو رمز منفرد («… بمعلومات 9»)
        v = re.sub(r"(?:\s+(?:[0-9٠-٩]|[^\w\s]{1,3}|-{2,}))+$", "", v).strip() or None
        v = _join_split_letters(v) if v else v
    return v


_AR_LETTER = re.compile(r"[\u0621-\u064A]")


def find_subject(lines):
    for ln in lines[:30]:
        m = _SUBJ.match(ln) or _SUBJ_OCR.match(ln) or _SUBJ_OCR_END.match(ln)
        if m:
            return _clean_subject(m.group(1))
    return None


def find_attachments(lines):
    for i, ln in enumerate(lines):
        m = _ATT.match(ln)
        if m:
            return m.group(1).strip(" .:") or None
        if _ATT_ALONE.match(ln):
            # «المرفقات» وحدها في سطر: البنود في الأسطر التالية (غالباً بنقاط •)
            items = []
            for nxt in lines[i + 1:i + 6]:
                bullet = _BULLET.match(nxt)
                item = _trim_junk(_drop_latin_junk(_BULLET.sub("", nxt)))
                if not item or _noisy(item) or (items and not bullet) or len(item) > 80:
                    break
                items.append(item)
                if not bullet:
                    break
            return "، ".join(items) or None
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


def find_sender(lines, kind=None, recipient=None):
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
    arabic = _arabic_doc(lines)
    for ln in lines[:14]:
        if (_TO.search(ln) or _TO_SIR.match(ln) or _SUBJ.match(ln) or _SALUTATION.match(ln)
                or _looks_like_body(ln)):
            break
        # التسمية قد تُقرأ خطأً بالـOCR (التاريج): أي «كلمة: رقم» في السطر تُعدّ تسمية
        m = _HEADER_LABEL.search(ln) or re.search(r"(?<=\s)\S+\s*[:：]\s*[\d٠-٩]", ln)
        if m:
            ln = ln[:m.start()].strip(" -–/|")
            if not ln:
                continue
        if arabic:
            # كتاب عربي بترويسة إنجليزية موازية: العمود الإنجليزي ترجمة لا جهة ثانية
            ln = " ".join(t for t in ln.split() if not re.fullmatch(r"[A-Za-z.&,:'()\-]+", t)).strip()
            if not ln:
                continue
        # «جمهورية العراق» (وأخطاء OCR فيها مثل «جمهوزية») تُحذف ويبقى ما بجانبها في السطر
        ln = re.sub(r"(?:^|\s)\S{0,4}(?:مهورية|المملكة)\s+\S+(?:\s+\S+ية)?", " ", ln).strip()
        ln = _trim_junk(ln)
        if not ln or _NOT_SENDER.match(ln):
            continue
        if (re.search(r"\d{3,}|[٠-٩]{3,}", ln) or len(ln) > 60 or _noisy(ln)
                or len(ln.split()) < 2):
            continue
        # في الكتاب العربي: جزء الترويسة يجب أن يحوي كلمة جهة (وزارة، هيئة، دائرة، قسم…)؛
        # هذا يستبعد بقايا OCR («رية العراق»، «قم التخطيط») ولا يخترع شيئاً
        if arabic and not _ORG_WORD.search(ln):
            continue
        key = re.sub(r"\s+", "", ln)
        # سطر الجهة المستلمة مقطوعاً (من القراءة الإضافية للترويسة) ليس جزءاً من المرسل
        if recipient and len(key) >= 8 and key in re.sub(r"\s+", "", recipient):
            continue
        # التكرار: القراءة الإضافية للترويسة قد تعيد السطر نفسه بأخطاء OCR مختلفة
        if any(SequenceMatcher(None, key, re.sub(r"\s+", "", p)).ratio() > 0.75
               or key in re.sub(r"\s+", "", p) or re.sub(r"\s+", "", p) in key for p in parts):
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
            if _is_label_line(ln) or _noisy(ln):
                continue
            ln = _drop_latin_junk(ln)
            if len(ln.split()) < 2:
                continue
            body.append(ln)
            if sum(len(b) for b in body) >= max_chars:
                break
    s = " ".join(body).strip()
    if len(s) > max_chars:
        cut = s.rfind(" ", 0, max_chars)
        s = s[:cut if cut > 0 else max_chars].rstrip("،, ") + "…"
    return s


_NUM_LABEL_LINE = re.compile(r"^(?:العدد|الرقم|رقمنا|رقم\s+الكتاب|No\.?|Ref(?:erence)?\.?\s*No\.?|Our\s+Ref)"
                             r"\s*[:：/]?\s*(.*)$", re.I)
_ANY_LABEL_PREFIX = re.compile(r"^(?:التاريخ|تاريخ\s+الكتاب|Date|DEP|الموافق)\s*[:：/]?\s*", re.I)


def _number_quality(val):
    """
    وضوح قراءة رقم كتاب (للمفاضلة بين قراءات متعددة للسطر نفسه: الترويسة/الصفحة/القراءة المركّزة).
    يُخصم: حروف لاتينية مع عربية، خلط أرقام لاتينية بهندية، رموز شاذة، «/» فارغة الجانب.
    """
    v = val or ""
    q = 0.0
    if _AR_LETTER.search(v) and re.search(r"[A-Za-z]", v):
        q -= 1.0
    if re.search(r"[0-9]", v) and re.search(r"[٠-٩]", v):
        q -= 1.0
    q -= 0.5 * len(re.findall(r"[?؟@!()\[\]{}|\"'“”*#=~]", v))
    if re.match(r"^\s*/", v):
        q -= 0.3
    return q


def find_number(text, lines):
    nums = find_number_candidates(text)
    if nums:
        # أوضح قراءة؛ عند التساوي الأولى في الصفحة
        return max(enumerate(nums), key=lambda e: (_number_quality(e[1][0]), -e[0]))[1][0]
    # «العدد : هـ ت/ت خ /» والرقم نفسه في السطر التالي (ترويسة يكون فيها الرقم تحت التسمية)
    for i, ln in enumerate(lines[:20]):
        m = _NUM_LABEL_LINE.match(ln)
        if not m or re.search(r"[\d٠-٩]", m.group(1)):
            continue
        prefix = m.group(1).strip()
        for nxt in lines[i + 1:i + 3]:
            if _TO.search(nxt) or _SUBJ.match(nxt) or _NUM_LABEL_LINE.match(nxt):
                break                 # «NO:» الإنجليزية يليها «العدد:» العربية: نترك الحكم لها
            rest = _ANY_LABEL_PREFIX.sub("", nxt).strip()
            m2 = re.match(r"([\d٠-٩][\d٠-٩/\-]{1,15})(?:\s|$)", rest)
            if m2 and not parse_date(m2.group(1))[0]:
                prefix = re.sub(r"[\s=~|—]+$", "", prefix)
                return (prefix + " " + m2.group(1)).strip()
    return _number_above_date(lines)


_DATE_TOKEN = re.compile(r"[\d٠-٩]{1,4}\s*[/\-.]\s*[\d٠-٩]{1,2}\s*[/\-.]\s*[\d٠-٩]{1,4}")
_NUM_TOKEN = re.compile(r"[\w\u0600-\u06FF٠-٩./\-]*[\d٠-٩][\w\u0600-\u06FF٠-٩./\-]*")
_PHONE_LINE = re.compile(r"(هاتف|موبايل|جوال|تلفون|Tel|Phone|Mobile|Fax|فاكس|ص\.?\s*ب)", re.I)


def _header_end(lines):
    """نهاية الترويسة: أول سطر «إلى/» أو «الموضوع/ م/» (أو 12 سطراً إن لم يوجد)."""
    for i, ln in enumerate(lines[:30]):
        if _TO.search(ln) or _SUBJ.match(ln) or _TO_SIR.match(ln):
            return i
    return min(len(lines), 12)


def _has_date(line):
    if _date_only(line):
        return True
    return any(parse_date(m.group(0))[0] for m in _DATE_TOKEN.finditer(line))


def _number_above_date(lines):
    """
    في الكتب الرسمية يأتي رقم الكتاب غالباً فوق التاريخ مباشرة. عند غياب تسمية «العدد» (أو تشوهها
    في القراءة الضوئية) نأخذ رمزاً رقمياً من السطر الذي فوق التاريخ — داخل الترويسة فقط، ومن غير
    التواريخ وأرقام الهواتف. القيمة كما ظهرت حرفياً في المستند.
    """
    end = _header_end(lines)
    dates_seen = 0
    for i in range(1, end):
        if len(lines[i]) > 45 or not _has_date(lines[i]):
            continue                  # تاريخ الترويسة في سطر قصير، لا في المتن
        dates_seen += 1
        if dates_seen > 3:
            break                     # الترويسة قد تُقرأ مرتين (قراءة الأعمدة + الصفحة كاملة)
        for j in (i - 1, i - 2):
            if j < 0:
                break
            ln = lines[j]
            if len(ln) > 45 or _PHONE_LINE.search(ln) or _has_date(ln) or _DATE_TOKEN.search(ln):
                continue              # شكل تاريخ (ولو مشوهاً) ليس رقم كتاب
            rest = _ANY_LABEL_PREFIX.sub("", _NUM_LABEL_LINE.sub(r"\1", ln)).strip()
            rest = re.sub(r"^[^\d٠-٩:：]{2,12}\s*[:：]\s*", "", rest)   # تسمية مشوهة «العدذ :»
            if re.search(r"[()؟?!@{}\[\]]", rest):
                continue              # قيمة مشوّهة: جزء منها ليس رقم الكتاب (فراغ أصدق من رقم خاطئ)
            # القيمة كلها رموز مختصرة وأرقام (مثل «س ع/ص م 40417») ← تؤخذ كاملة كما وردت
            if re.search(r"[\d٠-٩]{2,}", rest) and not re.search(r"[A-Za-z\u0621-\u064A]{4,}", rest) \
                    and not re.search(r"[\d٠-٩]{9,}", rest) \
                    and not re.fullmatch(r"(?:19|20|١٩|٢٠)[\d٠-٩]{2}", rest):
                return rest.strip(" ./-")
            for m in _NUM_TOKEN.finditer(rest):
                tok = m.group(0).strip("./-")
                digits = re.findall(r"[\d٠-٩]", tok)
                if len(digits) < 2 or re.search(r"[\d٠-٩]{9,}", tok) \
                        or re.fullmatch(r"(?:19|20|١٩|٢٠)[\d٠-٩]{2}", tok):
                    continue          # هاتف أو سنة منفردة ليست رقم كتاب
                return tok
    return None


def find_date(text, lines, number=None):
    raw = []
    num_digits = re.findall(r"[\d٠-٩]{3,}", number or "")
    for val, _ in find_date_candidates(text):
        if plausible_date(val):
            return val
        if any(d in val for d in num_digits):
            continue                  # قيمة تحت «التاريخ:» هي في الحقيقة تتمة رقم الكتاب
        raw.append(val)
    # تاريخ منفرد في سطر: الترويسة أولاً ثم أسفل الكتاب (توقيع الطلبات)
    later = None
    for ln in lines[:30] + lines[-8:]:
        if _date_only(ln):
            if plausible_date(ln):
                return ln
            later = later or ln
    if later and not raw:
        return later
    return raw[0] if raw else None   # قيمة غير صالحة تُعرض مُعلَّمة للمراجعة


def _first_page(text):
    parts = re.split(r"(?m)^=+\s*(?:صفحة|Page)\s*\d+\s*=+\s*$", text or "")
    parts = [p for p in parts if p.strip()]
    return parts[0] if parts else (text or "")


def extract_heuristic(text) -> LLMExtraction:
    all_lines = _lines(text)
    # حقول الترويسة من الصفحة الأولى فقط: الصفحات التالية غالباً كتب مرفقة لها أرقامها وجهاتها
    page1 = _first_page(text)
    lines = _lines(page1) or all_lines
    number = find_number(page1, lines)
    date = find_date(page1, lines, number)
    recipient = find_recipient(lines) or find_recipient(all_lines)
    subject = find_subject(lines) or find_subject(all_lines)
    if _arabic_doc(lines):
        recipient = _drop_latin_junk(recipient) if recipient else recipient
        subject = _drop_latin_junk(subject) if subject else subject
    kind = classify(lines, subject, recipient, number)
    if subject is None and kind == "report" and lines:
        subject = lines[0]
    return LLMExtraction(
        document_number=number, document_date=date,
        sender=find_sender(lines, kind, recipient), recipient=recipient, subject=subject,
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
