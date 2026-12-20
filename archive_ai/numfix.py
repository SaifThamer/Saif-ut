# -*- coding: utf-8 -*-
"""
إعادة قراءة الأرقام الهندية (٠١٢٣٤٥٦٧٨٩) بنموذج مخصص، محلياً ودون إنترنت.

المشكلة (مقيسة في docs/PHASE2_OCR_REPORT_AR.md): Tesseract يقرأ الأرقام الهندية خطأً في الكتب
الممسوحة («٤٥/ت/٢٠٢٦» ← «0)/ت/71١٠»)، فيضيع رقم الكتاب وتاريخه رغم وضوحهما.

الحل: بعد قراءة الصفحة، تُقصّ الكلمات «الرقمية» المشكوك فيها من صورة الصفحة وتُقرأ بنموذج
التعرّف العربي PP-OCRv5 (PaddleOCR، رخصة Apache-2.0) محوّلاً إلى ONNX ويعمل عبر OpenCV
الموجود أصلاً (لا اعتماديات جديدة). النموذج يخلط «/» بالرقم «١»، لذا تُكتشف الخطوط المائلة
هندسياً ويُقسم الرقم عندها ويُقرأ كل جزء وحده ثم يُعاد الترتيب المنطقي (اتجاه النص).

قواعد السلامة (لا اختراع):
- يُستبدل المقطع فقط إن قرأ النموذج أرقاماً هندية بثقة كافية، وكانت قراءة Tesseract مشوّهة
  (حروف لاتينية أو رموز غريبة أو أرقام لاتينية حيث الصورة أرقام هندية).
- الأرقام الهندية السليمة أصلاً، والأرقام اللاتينية التي يؤكدها النموذج، تبقى كما هي.
"""

import math
import os
import re
import sys
import threading

import cv2
import numpy as np

from .ocr import OCRWord

AI_DIGITS = "٠١٢٣٤٥٦٧٨٩"
_AR_LETTERS = re.compile(r"[\u0621-\u064A]")
_AR_WORD = re.compile(r"[\u0621-\u064A]{2,}")
_GOOD_AI = re.compile(r"^[٠-٩]+(?:[/\-.][٠-٩\u0621-\u064A]+)*$")
_RESULT_OK = re.compile(r"^[٠-٩\u0621-\u064A/\-.]+$")
# جزء الرقم الحرفي قصير دائماً (مثل ت، ح، هـ): أكثر من ٣ أحرف متتالية
# يعني أن القصّ التهم كلمة مجاورة.
_LONG_LETTERS = re.compile(r"[\u0621-\u064A]{4,}")
# كل جزء بين الشرطات إما أرقام فقط أو رمز حرفي قصير فقط (لا خلط مثل «٣٣٠قرع»)
_PART_OK = re.compile(r"^(?:[٠-٩]+(?:[\-.][٠-٩]+)*|[\u0621-\u064A][\u0621-\u064A.]{0,3})$")


def _well_formed(text):
    return all(_PART_OK.match(p) for p in text.split("/"))


_YEAR = re.compile(r"^[١٢][٠-٩]{3}$")


def _plausible_years(text):
    """جزء من ٤ أرقام يبدأ بـ١ أو ٢ هو سنة: سنة بعد العام القادم قراءة خاطئة (مثل ٢٠٢٦ ← ٢٠٣٦)."""
    import datetime
    limit = datetime.date.today().year + 1
    for p in text.split("/"):
        if _YEAR.match(p) and int(p.translate(_TO_LATIN)) > limit:
            return False
    return True
MIN_CONF = 0.5
MAX_GROUPS_PER_PAGE = 40


def model_dir():
    """مجلد النموذج: models/ocr بجانب البرنامج، أو داخل حزمة PyInstaller."""
    cands = []
    if getattr(sys, "frozen", False):
        base = os.path.dirname(sys.executable)
        cands += [os.path.join(base, "models", "ocr"), os.path.join(base, "_internal", "models", "ocr")]
        if getattr(sys, "_MEIPASS", None):
            cands.append(os.path.join(sys._MEIPASS, "models", "ocr"))
    cands.append(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "models", "ocr"))
    for c in cands:
        if os.path.isfile(os.path.join(c, "arabic_rec.onnx")):
            return c
    return None


class LineRecognizer:
    """
    مُعرِّف سطر/كلمة واحدة بنموذج PP-OCRv5 العربي (ONNX).
    المشغّل: onnxruntime (CPU فقط) — وإن لم يتوفر فـ cv2.dnn. ملاحظة مقيسة: cv2.dnn في OpenCV 5.1
    انهار انهياراً أصلياً (0xC0000409) عند تشغيل هذا النموذج في نسخة ويندوز المبنية، بينما يعمل على Linux.
    """
    _lock = threading.Lock()
    _shared = None

    def __init__(self, folder, backend=None):
        # نقرأ الملف بايتات: بعض المشغّلات لا تفتح المسارات غير اللاتينية على ويندوز
        with open(os.path.join(folder, "arabic_rec.onnx"), "rb") as f:
            data = f.read()
        self.sess = self.net = None
        if backend in (None, "onnxruntime"):
            try:
                import onnxruntime as ort
                so = ort.SessionOptions()
                so.intra_op_num_threads = 1          # الصفحات تُقرأ بالتوازي أصلاً
                so.log_severity_level = 3
                # CPU فقط صراحةً: لا مزوّد بعيد ولا GPU
                self.sess = ort.InferenceSession(data, so, providers=["CPUExecutionProvider"])
                self.input_name = self.sess.get_inputs()[0].name
            except ImportError:
                if backend == "onnxruntime":
                    raise
        if self.sess is None:
            self.net = cv2.dnn.readNetFromONNX(np.frombuffer(data, np.uint8))
        self.backend = "onnxruntime" if self.sess is not None else "cv2.dnn"
        with open(os.path.join(folder, "arabic_dict.txt"), encoding="utf-8") as f:
            chars = [ln.rstrip("\n") for ln in f]
        self.chars = ["<blank>"] + chars + [" "]

    @classmethod
    def get(cls):
        """نسخة مشتركة (تحميل النموذج مرة واحدة)؛ None إن لم يتوفر النموذج."""
        with cls._lock:
            if cls._shared is None:
                folder = model_dir()
                if folder is None:
                    cls._shared = False
                else:
                    try:
                        cls._shared = cls(folder)
                    except Exception:
                        cls._shared = False
            return cls._shared or None

    def recognize(self, gray):
        h, w = gray.shape[:2]
        if h < 4 or w < 4:
            return "", 0.0
        nw = max(16, min(3200, int(round(w * 48 / h))))
        img = cv2.resize(gray, (nw, 48), interpolation=cv2.INTER_CUBIC if h < 48 else cv2.INTER_AREA)
        img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR).astype(np.float32)
        blob = ((img / 255.0 - 0.5) / 0.5).transpose(2, 0, 1)[None]
        if self.sess is not None:                # جلسة onnxruntime آمنة بين الخيوط
            out = self.sess.run(None, {self.input_name: np.ascontiguousarray(blob)})[0][0]
        else:
            with self._lock:                     # cv2.dnn.Net ليس آمناً بين الخيوط
                self.net.setInput(blob)
                out = self.net.forward()[0]
        idx, prob = out.argmax(1), out.max(1)
        res, ps, prev = [], [], -1
        for i, p in zip(idx, prob):
            if i != prev and i != 0 and i < len(self.chars):
                res.append(self.chars[i])
                ps.append(float(p))
            prev = i
        return "".join(res).strip(), (float(np.mean(ps)) if ps else 0.0)


def _slash_spans(bw):
    """مواضع x للخطوط المائلة «/» داخل صورة مقطع ثنائية (حبر = 255)."""
    n, lab, st, _ = cv2.connectedComponentsWithStats(bw, 8)
    if n <= 1:
        return []
    hs = sorted(int(v) for v in st[1:, 3])
    med = hs[len(hs) // 2]
    out = []
    for i in range(1, n):
        x, y, w, h, area = (int(v) for v in st[i])
        if h < 0.7 * max(med, 1) or area < 10:
            continue
        ys, xs = np.nonzero(lab[y:y + h, x:x + w] == i)
        if len(xs) < 10:
            continue
        ev, evec = np.linalg.eigh(np.cov(np.vstack([xs, ys])))
        if ev[0] <= 0 or ev[1] / max(ev[0], 1e-6) < 6:          # ليس خطاً رفيعاً
            continue
        vx, vy = evec[:, 1]
        tilt = math.degrees(math.atan2(abs(vx), abs(vy)))        # 0 = عمودي (مثل «١»)
        if 14 <= tilt <= 60 and vx * vy < 0:                     # مائل نحو اليمين مثل «/»
            out.append((x, x + w))
    return sorted(out)


# حروف لاتينية تشبه الأرقام الهندية (النموذج يعرف الحرفين): تُحوَّل فقط داخل جزء رقمي
_LOOKALIKE = str.maketrans({"l": "١", "I": "١", "|": "١", "o": "٥", "O": "٥"})
# الأرقام الفارسية (۰–۹) لها قيم الأرقام الهندية نفسها
_PERSIAN = str.maketrans("۰۱۲۳۴۵۶۷۸۹", "٠١٢٣٤٥٦٧٨٩")
_TO_LATIN = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")


def _digits_part(t):
    """يوحّد الأرقام الفارسية، ويحوّل الأشباه اللاتينية إلى أرقام هندية إن كان الجزء رقمياً بالكامل."""
    t = t.translate(_PERSIAN)
    m = t.translate(_LOOKALIKE)
    return m if m != t and all(ch in AI_DIGITS for ch in m) else t


def _pieces(crop, bw):
    """أجزاء المقطع بين الخطوط المائلة (إحداثيات x)."""
    cols = np.nonzero(bw.sum(0))[0]
    if len(cols) == 0:
        return []
    bounds, start = [], int(cols[0])
    for a, b in _slash_spans(bw):
        bounds.append((start, a))
        start = b
    bounds.append((start, int(cols[-1]) + 1))
    return [(a, b) for a, b in bounds if b - a >= 3]


def _logical(parts):
    parts = [_digits_part(t) for t in parts if t]
    # الصورة تُقرأ من اليسار؛ مقطع فيه حرف عربي (مثل «ت») يجعل الأجزاء بترتيب من اليمين لليسار
    if any(_AR_LETTERS.search(t) for t in parts):
        parts = parts[::-1]
    return "/".join(parts)


def _read_parts(crop, bounds, rec):
    """قراءة كل جزء وحده."""
    texts, confs = [], []
    for a, b in bounds:
        seg = cv2.copyMakeBorder(crop[:, max(0, a - 2):b + 2], 8, 8, 12, 12,
                                 cv2.BORDER_CONSTANT, value=255)
        t, p = rec.recognize(seg)
        if t.replace(" ", ""):
            texts.append(t.replace(" ", ""))
            confs.append(p)
    return _logical(texts), (float(np.mean(confs)) if confs else 0.0)


def read_numeric(crop, rec):
    """
    يقرأ مقطعاً رقمياً (مثل ٤٥/ت/٢٠٢٦) جزءاً جزءاً بين الخطوط المائلة ويرجع (النص بالترتيب
    المنطقي، متوسط ثقة الأجزاء). جُرّبت قراءة المقطع كاملاً مع استبدال «/» بفراغ، واشتراط اتفاق
    الطريقتين: أضاع التحسن كله على العينات الممسوحة (عادت الحقول الصحيحة من ٩٢ إلى ٨٣ من ١٠٨)، فلم تُعتمد.
    """
    _, bw = cv2.threshold(crop, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    bounds = _pieces(crop, bw)
    if not bounds:
        return "", 0.0
    return _read_parts(crop, bounds, rec)


def _suspicious(text):
    """هل قراءة Tesseract لهذه الكلمة مرشحة لإعادة القراءة؟"""
    t = text.strip()
    if not t or _AR_WORD.search(t):
        return False
    if _GOOD_AI.match(t):
        return False                       # أرقام هندية سليمة الشكل: تبقى
    return bool(re.search(r"[0-9٠-٩]", t)) or bool(re.search(r"[A-Za-z(){}\[\]*\"'”“|]", t))


def _groups(words):
    """تجميع الكلمات المشكوك فيها المتجاورة في السطر (الرقم قد يُقسم إلى عدة كلمات)."""
    out, cur = [], []
    for i, w in enumerate(words):
        if _suspicious(w.text):
            if cur:
                prev = words[cur[-1]]
                gap = min(abs(w.x0 - prev.x1), abs(prev.x0 - w.x1))
                if gap > 1.2 * max(w.y1 - w.y0, prev.y1 - prev.y0):
                    out.append(cur)
                    cur = []
            cur.append(i)
        elif cur:
            out.append(cur)
            cur = []
    if cur:
        out.append(cur)
    return out


def _extend_span(gray, x0, x1, y0, y1):
    """يمدّ حدود المقطع أفقياً ليشمل الحبر الملاصق حتى أول فراغ بين كلمتين
    (Tesseract أحياناً يقص جزءاً من الرقم)."""
    H, W = gray.shape[:2]
    hh = max(4, y1 - y0)
    strip = gray[max(0, int(y0)):min(H, int(y1)), :]
    if strip.size == 0:
        return x0, x1
    _, bw = cv2.threshold(strip, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    ink = bw.sum(0) > 0
    gap = max(3, int(0.35 * hh))
    a, b = int(x0), int(x1)
    lo, hi = max(0, a - int(1.5 * hh)), min(W - 1, b + int(1.5 * hh))
    blank = 0
    while a > lo and blank < gap:
        a -= 1
        blank = 0 if ink[a] else blank + 1
    a += blank
    blank = 0
    while b < hi and blank < gap:
        b += 1
        blank = 0 if ink[b] else blank + 1
    b -= blank
    return a, b


def fix_numbers(gray, lines, rec=None):
    """
    يصحح المقاطع الرقمية في أسطر صفحة OCR (يعدّل lines في مكانها). يرجع عدد المقاطع المصححة.
    gray: صورة الصفحة نفسها التي قُرئت (إحداثيات الكلمات عليها).
    """
    rec = rec or LineRecognizer.get()
    if rec is None:
        return 0
    fixed = budget = 0
    H, W = gray.shape[:2]
    for ln in lines:
        words = list(getattr(ln, "words", None) or [])
        if not words or not _AR_LETTERS.search(ln.text):
            continue                       # الأسطر غير العربية: Tesseract جيد بالأرقام اللاتينية
        changed = False
        for grp in reversed(_groups(words)):
            if budget >= MAX_GROUPS_PER_PAGE:
                break
            budget += 1
            ws = [words[i] for i in grp]
            x0, y0 = min(w.x0 for w in ws), min(w.y0 for w in ws)
            x1, y1 = max(w.x1 for w in ws), max(w.y1 for w in ws)
            hh = max(4, y1 - y0)
            x0, x1 = _extend_span(gray, x0, x1, y0, y1)
            crop = gray[max(0, int(y0 - hh / 4)):min(H, int(y1 + hh / 4)),
                        max(0, int(x0 - hh / 3)):min(W, int(x1 + hh / 3))]
            if crop.size == 0:
                continue
            text, conf = read_numeric(crop, rec)
            orig_slashes = sum(w.text.count("/") for w in ws)
            if orig_slashes and text.count("/") != orig_slashes:
                continue                   # Tesseract يلتقط «/» جيداً: اختلاف عددها يعني قراءة خاطئة
            n_ai = sum(ch in AI_DIGITS for ch in text)
            if (conf < MIN_CONF or n_ai < 2 or not _RESULT_OK.match(text)
                    or _LONG_LETTERS.search(text) or not _well_formed(text)
                    or not _plausible_years(text)):
                continue                   # النموذج غير متأكد أو قرأ أرقاماً لاتينية: نُبقي الأصل
            merged = OCRWord(text, conf, x0, y0, x1, y1)
            words[grp[0]:grp[-1] + 1] = [merged]
            changed = True
            fixed += 1
        if changed:
            ln.words = words
            ln.text = " ".join(w.text for w in words)
    return fixed
