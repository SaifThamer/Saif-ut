# -*- coding: utf-8 -*-
"""أدوات النص العربي: التطبيع للبحث والمقارنة، تصنيف الحروف، وتحديد اللغة."""

import re
import unicodedata

# التشكيل وعلامات القرآن والتطويل
_DIACRITICS = re.compile(
    "[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06DC\u06DF-\u06E8\u06EA-\u06ED\u0640]")
_ALEF = re.compile("[\u0622\u0623\u0625\u0671]")  # آ أ إ ٱ → ا
_BIDI_CONTROLS = re.compile("[\u200e\u200f\u202a-\u202e\u2066-\u2069\u061c\ufeff]")
_SPACES = re.compile(r"[ \t\u00a0\u2000-\u200b\u202f\u205f\u3000]+")

_DIGITS = str.maketrans(
    "\u0660\u0661\u0662\u0663\u0664\u0665\u0666\u0667\u0668\u0669"
    "\u06f0\u06f1\u06f2\u06f3\u06f4\u06f5\u06f6\u06f7\u06f8\u06f9",
    "01234567890123456789")


def is_arabic_letter(ch):
    o = ord(ch)
    return (0x0620 <= o <= 0x064A or 0x066E <= o <= 0x06D3 or 0x06D5 == o
            or 0x06FA <= o <= 0x06FF or 0x0750 <= o <= 0x077F
            or 0xFB50 <= o <= 0xFDFF or 0xFE70 <= o <= 0xFEFC)


def is_arabic_mark(ch):
    return unicodedata.category(ch) == "Mn" and 0x0600 <= ord(ch) <= 0x06FF


def is_ltr_strong(ch):
    """
    حرف يُعرض من اليسار إلى اليمين: أي حرف اتجاهه L في Unicode (لاتيني، بما فيه
    الحروف المركبة مثل ﬃ) أو أي رقم (لاتيني EN أو هندي/عربي AN).
    """
    return ch.isdigit() or unicodedata.bidirectional(ch) in ("L", "EN", "AN")


def clean_text(text):
    """تنظيف آمن لا يغيّر المعنى: NFKC (يفك أشكال العرض العربية)، إزالة محارف الاتجاه."""
    if not text:
        return ""
    text = unicodedata.normalize("NFKC", text)
    text = _BIDI_CONTROLS.sub("", text)
    text = _SPACES.sub(" ", text)
    return "\n".join(line.strip() for line in text.split("\n")).strip()


def to_ascii_digits(text):
    return (text or "").translate(_DIGITS)


def normalize_for_search(text):
    """
    تطبيع قوي للبحث والمطابقة فقط (لا يُعرض للمستخدم ولا يُخزَّن مكان الأصل):
    إزالة التشكيل والتطويل، توحيد الألف، ى→ي، ة→ه، ؤ→و، ئ→ي، الأرقام → لاتينية، حروف صغيرة.
    """
    text = clean_text(text)
    text = _DIACRITICS.sub("", text)
    text = _ALEF.sub("\u0627", text)
    text = (text.replace("\u0649", "\u064a").replace("\u0629", "\u0647")
            .replace("\u0624", "\u0648").replace("\u0626", "\u064a"))
    text = to_ascii_digits(text).lower()
    return _SPACES.sub(" ", text).strip()


def detect_language(text):
    """يرجع 'ar' أو 'en' أو 'mixed' أو None حسب نسبة الحروف العربية واللاتينية."""
    ar = sum(1 for c in text if is_arabic_letter(c))
    en = sum(1 for c in text if c.isascii() and c.isalpha())
    total = ar + en
    if total < 5:
        return None
    share = ar / total
    if share >= 0.85:
        return "ar"
    if share <= 0.15:
        return "en"
    return "mixed"


_ALLOWED_SYMBOLS = set(" \n\t.,;:!?()[]{}<>/\\-_+=*&%$#@\"'`~|^«»“”‘’—–…°§•·،؛؟٪٫٬")


def unmapped_ratio(text):
    """نسبة محرف الاستبدال U+FFFD (شكل لم يُربط بنصه، مثل «لا» في بعض الملفات)."""
    counted = [c for c in (text or "") if not c.isspace()]
    return counted.count("\ufffd") / len(counted) if counted else 0.0


def junk_ratio(text):
    """
    نسبة المحارف «الغريبة» في نص طبقة PDF (خطوط بلا ToUnicode صحيح تنتج محارف من
    كتابات أخرى أو منطقة الاستخدام الخاص). تُحسب بعد NFKC.
    لا تشمل U+FFFD: هذا فقدٌ معلَن يُقاس منفصلاً بـ unmapped_ratio.
    """
    text = unicodedata.normalize("NFKC", text or "")
    counted = [c for c in text if not c.isspace()]
    if not counted:
        return 0.0
    bad = 0
    for c in counted:
        if is_arabic_letter(c) or is_arabic_mark(c) or c.isdigit():
            continue
        if c.isascii() or c in _ALLOWED_SYMBOLS:
            continue
        if 0x00C0 <= ord(c) <= 0x024F:  # لاتيني موسّع
            continue
        if 0x0600 <= ord(c) <= 0x06FF or c == "\ufffd":  # رموز عربية أخرى / فقد معلَن
            continue
        bad += 1
    return bad / len(counted)
