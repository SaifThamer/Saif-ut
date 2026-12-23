# -*- coding: utf-8 -*-
"""
القراءة البصرية المعمّقة (اختيارية): نموذج رؤية محلي يقرأ صورة أعلى الكتاب كما يقرؤها الإنسان.

متى يُستدعى: فقط حين تترك القراءة الأساسية (Tesseract + القراءة المركّزة) حقلاً رئيسياً فارغاً أو
مشكوكاً فيه — رقم بلا مجموعة أرقام سليمة، تاريخ غير صالح، أو جهة/«الى»/«م/» فارغة. فالكتب الواضحة
تبقى سريعة، والنموذج (~دقيقة ونصف على معالج بأربع أنوية) يُصرف على الكتب الصعبة فقط.

كيف: يُقصّ الثلث الأعلى من الصفحة الأولى ويُطلب من النموذج **نسخه حرفياً سطراً سطراً** (لا استخراج
حقول): النسخ هو ما يجيده النموذج، وأما تعيين الحقول فتتولاه القواعد نفسها المستخدمة في البرنامج.

قيود الأمان (لا اختراع):
- القيمة البصرية تملأ حقلاً **فارغاً** أو تاريخاً **غير صالح** فقط، وتُعلَّم دائماً «قراءة بصرية — راجعها».
- رقم الكتاب الموجود لا يُستبدل أبداً: إن اختلفت القراءة البصرية يظهر اقتراح «اعتماد: …» فقط.
- تاريخ بسنة غير معقولة من النموذج يُرفض.
- كل شيء على 127.0.0.1 عبر Ollama المرفق؛ لا يُرسل شيء إلى الإنترنت.
"""

import base64
import os
import io
import re

from .dates import plausible_date
from .heuristics import extract_heuristic

VISION_MODEL = "qwen3-vl:8b-instruct"
HEADER_TOP = 0.33
IMAGE_WIDTH = 1000
PROMPT = ("انسخ النص العربي في الصورة حرفياً كما هو، سطراً سطراً، دون شرح ودون تشكيل "
          "ودون إضافة أي شيء غير موجود.")
TEXT_FIELDS = ("sender", "recipient", "subject")
FLAG = "vision_read"
FLAG_SUGGEST = "vision_suggestion"

_DIGITS = re.compile(r"[0-9٠-٩]{3,}")
_TASHKEEL = re.compile(r"[\u064B-\u0652\u0640]")


def _empty(v):
    return v is None or (isinstance(v, str) and not v.strip())


def _value(review, name):
    fr = review.fields.get(name)
    return fr.value if fr else None


def weak_number(value):
    """رقم بلا مجموعة أرقام سليمة (٣ خانات فأكثر من نظام واحد)، أو بحروف لاتينية بين العربية."""
    if _empty(value):
        return True
    v = str(value)
    if not _DIGITS.search(v):
        return True
    groups = _DIGITS.findall(v)
    if any(re.search(r"[0-9]", g) and re.search(r"[٠-٩]", g) for g in groups):
        return True                                  # أرقام مختلطة الأنظمة في مجموعة واحدة
    return bool(re.search(r"[\u0621-\u064A]", v) and re.search(r"[A-Za-z]", v))


def needs_vision(review):
    """الحقول التي تحتاج القراءة البصرية (قائمة فارغة = الكتاب مقروء جيداً ولا داعي للنموذج)."""
    need = []
    if weak_number(_value(review, "document_number")):
        need.append("document_number")
    d = review.fields.get("document_date")
    if d is None or _empty(d.value) or not plausible_date(str(d.value or "")):
        need.append("document_date")
    for f in TEXT_FIELDS:
        if _empty(_value(review, f)):
            need.append(f)
    return need


def header_png(path, rotation=0, page_index=0):
    """صورة الثلث الأعلى من الصفحة الأولى (PNG بعرض ثابت)، بعد التدوير الذي طُبّق في القراءة."""
    from PIL import Image
    if path.lower().endswith(".pdf"):
        import pymupdf
        with pymupdf.open(path) as doc:
            pix = doc[page_index].get_pixmap(dpi=200, colorspace=pymupdf.csRGB, alpha=False)
            img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    else:
        with Image.open(path) as im:
            im.seek(page_index)
            img = im.convert("RGB")
    if rotation:
        img = img.rotate(-int(rotation), expand=True)   # التدوير باتجاه عقارب الساعة كما في القراءة
    w, h = img.size
    img = img.crop((0, 0, w, int(h * HEADER_TOP)))
    img = img.resize((IMAGE_WIDTH, max(1, int(img.height * IMAGE_WIDTH / img.width))))
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def transcribe(client, model, png, timeout=600):
    """نسخ صورة أعلى الكتاب بالنموذج المحلي. يرجع النص (قد يكون فارغاً)."""
    payload = {
        "model": model, "stream": False, "think": False, "keep_alive": "15m",
        "options": {"temperature": 0, "num_ctx": 4096, "num_predict": 400, "repeat_penalty": 1.1,
                    "seed": 7},
        "messages": [{"role": "user", "content": PROMPT,
                      "images": [base64.b64encode(png).decode("ascii")]}],
    }
    out = client._request("/api/chat", payload, timeout=timeout)
    return _TASHKEEL.sub("", (out.get("message") or {}).get("content") or "")


def tidy_number(v):
    """
    ترتيب رقم الكتاب كما يُكتب: البادئة ثم الرقم. النموذج يكتب أحياناً الأرقام قبل البادئة أو يضيف «/»
    في الطرف بسبب اختلاط اتجاه الكتابة («٧٠٦٨٨/حس» ← «حس/٧٠٦٨٨»). لا تُضاف محارف ولا تُحذف أرقام.
    """
    if _empty(v):
        return v
    v = " ".join(str(v).split()).strip(" /")
    m = re.fullmatch(r"([0-9٠-٩]{3,})\s*/\s*([^\d٠-٩]+)", v)
    if m:
        return f"{m.group(2).strip()}/{m.group(1)}"
    m = re.fullmatch(r"([\u0621-\u064A][^\d٠-٩]*?)\s+([0-9٠-٩]{3,})", v)
    if m and "/" not in m.group(1):
        return f"{m.group(1).strip()}/{m.group(2)}"
    return v


def apply(review, text, need):
    """
    يدمج قراءة النموذج في المراجعة وفق قيود الأمان. يرجع أسماء الحقول التي تغيّرت.
    review.fields: {name: FieldReview}
    """
    from .validate import FieldReview
    ext = extract_heuristic(text or "")
    changed = []
    # النموذج استُدعي على أي حال: قراءته للرقم والتاريخ تُعرض اقتراحاً عند الاختلاف ولو لم يكونا ناقصين
    for name in ("document_number", "document_date"):
        if name in need:
            continue
        fr = review.fields.get(name)
        v = getattr(ext, name, None)
        if fr is None or _empty(v) or _empty(fr.value) or fr.suggestion:
            continue
        if name == "document_number":
            v = tidy_number(v)
            differs = re.sub(r"\s", "", str(v)) != re.sub(r"\s", "", str(fr.value))
        else:
            iso = plausible_date(str(v))
            differs = bool(iso) and iso != (fr.normalized or plausible_date(str(fr.value)))
        if differs:
            fr.suggestion = v
            fr.flags.append(FLAG_SUGGEST)
            changed.append(name)
    for name in need:
        v = getattr(ext, name, None)
        if _empty(v):
            continue
        fr = review.fields.get(name)
        if fr is None:
            fr = review.fields[name] = FieldReview(name=name, value=None)
        if name == "document_number":
            v = tidy_number(v)
            if _empty(fr.value):
                fr.value = v
                fr.flags = [f for f in fr.flags if f not in ("missing", "missing_number")] + [FLAG]
                changed.append(name)
            elif re.sub(r"\s", "", str(v)) != re.sub(r"\s", "", str(fr.value)):
                fr.suggestion = v                   # الرقم الموجود لا يُستبدل: اقتراح فقط
                fr.flags.append(FLAG_SUGGEST)
                changed.append(name)
        elif name == "document_date":
            iso = plausible_date(str(v))
            if not iso:
                continue                            # سنة غير معقولة من النموذج: تُرفض
            if fr.value and not _empty(fr.value):
                fr.notes.append(f"القراءة الأساسية كانت: {fr.value}")
            fr.value, fr.normalized = v, iso
            fr.flags = [f for f in fr.flags if f not in ("bad_date", "future_date", "old_date",
                                                         "missing")] + [FLAG]
            changed.append(name)
        elif _empty(fr.value):
            fr.value = v
            fr.flags = [f for f in fr.flags if f != "missing"] + [FLAG]
            changed.append(name)
    return changed


# ---------------------------------------------------------------- تجهيز النموذج
MIN_RAM_GB = 12          # ٨B يحتاج ~٧ GB في الذاكرة أثناء العمل، مع النظام والبرنامج


def total_ram_gb():
    """ذاكرة الجهاز الكلية بالـGB، أو None إن تعذر معرفتها."""
    try:
        if os.name == "nt":
            import ctypes

            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                            ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                            ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                            ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                            ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
            st = MEMORYSTATUSEX()
            st.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st)):
                return st.ullTotalPhys / 2 ** 30
            return None
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 2 ** 30
    except Exception:
        return None


def pull_model(client, model, progress=None, cancel=None):
    """
    تنزيل النموذج مرة واحدة من مكتبة Ollama الرسمية إلى مجلد نماذج البرنامج (عبر الخادم المحلي).
    هذا هو الاتصال الوحيد بالإنترنت: يُنزَّل ملف النموذج فقط، ولا يُرسل أي كتاب أو نص.
    """
    import json
    import urllib.request
    if "cloud" in model:
        raise ValueError("النماذج السحابية غير مسموحة.")
    req = urllib.request.Request(client.base_url + "/api/pull",
                                 data=json.dumps({"model": model, "stream": True}).encode(),
                                 headers={"Content-Type": "application/json"}, method="POST")
    with client._opener.open(req, timeout=3600) as resp:
        for raw in resp:
            if cancel is not None and cancel():
                raise InterruptedError("أُلغي التنزيل")
            try:
                ev = json.loads(raw.decode("utf-8"))
            except ValueError:
                continue
            if ev.get("error"):
                raise RuntimeError(ev["error"])
            if progress:
                tot, done = ev.get("total"), ev.get("completed")
                st = ev.get("status", "")
                if tot and done:
                    progress(f"تنزيل النموذج: {done / 1e9:.2f} من {tot / 1e9:.2f} GB ({done / tot:.0%})")
                elif st:
                    progress({"pulling manifest": "تجهيز التنزيل…", "verifying sha256 digest":
                              "التحقق من بصمة الملفات…", "success": "اكتمل التنزيل"}.get(st, st))
            if ev.get("status") == "success":
                return True
    return False
