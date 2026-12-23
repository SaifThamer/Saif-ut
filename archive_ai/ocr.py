# -*- coding: utf-8 -*-
"""
محركات OCR محلية خلف واجهة واحدة (OCREngine) حتى يمكن تبديلها بعد قياس الدقة.

- TesseractEngine: يعمل الآن ومُختبر (tesseract 5 + ara/eng).
- PaddleEngine:    غلاف لـ PaddleOCR؛ يتطلب ملفات النموذج محلياً. لم يُختبر بعد
                   (خوادم النماذج محجوبة في بيئة التطوير) — لا يُستخدم افتراضياً.
"""

import csv
import io
import os
import shutil
import subprocess
from dataclasses import dataclass, field
from typing import List, Optional

import cv2

from .arabic import clean_text, is_arabic_letter, is_ltr_strong


class OCRError(Exception):
    pass


@dataclass
class OCRWord:
    text: str
    conf: float                     # 0..1
    x0: float
    y0: float
    x1: float
    y1: float


@dataclass
class OCRLineResult:
    text: str
    conf: Optional[float]
    bbox: tuple
    words: List["OCRWord"] = field(default_factory=list)   # بترتيب القراءة (لإعادة قراءة مقاطع)


@dataclass
class OCRPageResult:
    lines: List[OCRLineResult] = field(default_factory=list)
    mean_conf: Optional[float] = None

    @property
    def text(self):
        return "\n".join(l.text for l in self.lines)


def order_words(words):
    """
    ترتيب كلمات سطر واحد ترتيب قراءة منطقي:
    سطر فيه عربي → من اليمين لليسار، ومقاطع الكلمات اللاتينية/الرقمية المتتالية يساراً→يميناً.
    """
    if not words:
        return []
    rtl = any(any(is_arabic_letter(c) for c in w.text) for w in words)
    if not rtl:
        return sorted(words, key=lambda w: w.x0)
    seq = sorted(words, key=lambda w: -w.x1)

    def is_ltr_word(w):
        strong = [c for c in w.text if is_arabic_letter(c) or is_ltr_strong(c)]
        return bool(strong) and not any(is_arabic_letter(c) for c in strong)

    out, i = [], 0
    while i < len(seq):
        if is_ltr_word(seq[i]):
            j = i
            while j < len(seq) and is_ltr_word(seq[j]):
                j += 1
            out.extend(reversed(seq[i:j]))
            i = j
        else:
            out.append(seq[i])
            i += 1
    return out


def _mean_conf(words):
    weights = [max(len(w.text), 1) for w in words]
    if not weights:
        return None
    return sum(w.conf * k for w, k in zip(words, weights)) / sum(weights)


class OCREngine:
    name = "base"

    def recognize(self, gray) -> OCRPageResult:  # pragma: no cover - interface
        raise NotImplementedError


class TesseractEngine(OCREngine):
    name = "tesseract"

    parallel_safe = True          # كل قراءة عملية مستقلة: يمكن قراءة عدة صفحات معاً

    def __init__(self, langs="ara+eng", psm=3, tesseract_cmd=None, tessdata_dir=None,
                 timeout=180):
        self.langs = langs
        self.psm = psm
        self.cmd = tesseract_cmd or shutil.which("tesseract")
        self.tessdata_dir = tessdata_dir
        self.timeout = timeout

    def is_available(self):
        return bool(self.cmd) and os.path.exists(self.cmd)

    def version(self):
        if not self.is_available():
            return None
        out = subprocess.run([self.cmd, "--version"], capture_output=True, text=True,
                             timeout=30)
        return (out.stdout or out.stderr).splitlines()[0].strip()

    def recognize(self, gray):
        if not self.is_available():
            raise OCRError("محرك Tesseract غير مثبت أو مساره غير صحيح.")
        # الصورة تُمرَّر عبر stdin، ومجلد النماذج بمسار نسبي من مجلد العمل: Tesseract على ويندوز
        # لا يفتح المسارات غير اللاتينية (مثل مجلد تثبيت أو اسم مستخدم عربي)، وكذلك cv2.imwrite.
        ok, png = cv2.imencode(".png", gray)
        if not ok:
            raise OCRError("تعذر ترميز صورة الصفحة.")
        args = [self.cmd, "stdin", "stdout", "-l", self.langs, "--psm", str(self.psm),
                "--oem", "1", "-c", "tessedit_create_tsv=1"]
        cwd = None
        if self.tessdata_dir:
            td = os.path.abspath(self.tessdata_dir)
            cwd = os.path.dirname(td)
            args[1:1] = ["--tessdata-dir", os.path.basename(td)]
        env = dict(os.environ, OMP_THREAD_LIMIT=os.environ.get("OMP_THREAD_LIMIT", "1"))
        kwargs = {"creationflags": 0x08000000} if os.name == "nt" else {}   # بلا نافذة سوداء
        try:
            proc = subprocess.run(args, input=png.tobytes(), capture_output=True,
                                  timeout=self.timeout, env=env, cwd=cwd, **kwargs)
        except subprocess.TimeoutExpired:
            raise OCRError("انتهت مهلة OCR لهذه الصفحة.")
        out = proc.stdout.decode("utf-8", "ignore")
        err = proc.stderr.decode("utf-8", "ignore")
        if proc.returncode != 0 or not out.startswith("level\t"):
            # لا نقبل مخرجاً بلا ترويسة TSV: هذا فشل وليس «صفحة فارغة»
            raise OCRError("فشل Tesseract: " + (err.strip()[-300:] or "مخرج غير متوقع"))
        return self._parse_tsv(out)

    @staticmethod
    def _parse_tsv(tsv):
        reader = csv.DictReader(io.StringIO(tsv), delimiter="\t", quoting=csv.QUOTE_NONE)
        groups = {}
        for row in reader:
            if row.get("level") != "5":
                continue
            text = clean_text(row.get("text") or "")
            try:
                conf = float(row.get("conf", "-1"))
            except ValueError:
                continue
            if not text or conf < 0:
                continue
            x, y = int(row["left"]), int(row["top"])
            w, h = int(row["width"]), int(row["height"])
            key = (int(row["block_num"]), int(row["par_num"]), int(row["line_num"]))
            groups.setdefault(key, []).append(OCRWord(text, conf / 100.0, x, y, x + w, y + h))
        return _build_page(groups.values())


def _build_page(word_groups):
    lines, all_words = [], []
    for words in word_groups:
        ordered = order_words(words)
        all_words.extend(ordered)
        bbox = (min(w.x0 for w in words), min(w.y0 for w in words),
                max(w.x1 for w in words), max(w.y1 for w in words))
        lines.append(OCRLineResult(" ".join(w.text for w in ordered), _mean_conf(ordered), bbox, ordered))
    lines.sort(key=lambda l: (round(l.bbox[1] / 12), -l.bbox[2]))
    return OCRPageResult(lines=lines, mean_conf=_mean_conf(all_words))


class PaddleEngine(OCREngine):
    """
    غلاف PaddleOCR 3.x. **غير مُختبر بعد** — يحتاج نماذج arabic محلية.
    ملاحظة معروفة يجب التحقق منها: بعض إصدارات نموذج العربية تُخرج النص بترتيب مرئي معكوس.
    """
    name = "paddleocr"

    def __init__(self, det_dir, rec_dir, det_name=None,
                 rec_name="arabic_PP-OCRv5_mobile_rec", det_max_side=1600):
        try:
            from paddleocr import PaddleOCR  # استيراد كسول: اعتمادية اختيارية
        except ImportError as e:
            raise OCRError("PaddleOCR غير مثبت.") from e
        if det_name is None:   # اسم النموذج من اسم المجلد: <name>_infer
            det_name = os.path.basename(os.path.normpath(det_dir)).replace("_infer", "")
        # النماذج تُحمَّل من مجلدات محلية فقط (لا تنزيل). enable_mkldnn=False يتفادى
        # خطأ معروفاً في paddlepaddle 3.3 مع oneDNN.
        self._ocr = PaddleOCR(text_detection_model_name=det_name, text_detection_model_dir=det_dir,
                              text_recognition_model_name=rec_name,
                              text_recognition_model_dir=rec_dir,
                              use_doc_orientation_classify=False, use_doc_unwarping=False,
                              use_textline_orientation=False, enable_mkldnn=False,
                              text_det_limit_type="max", text_det_limit_side_len=det_max_side)

    def recognize(self, gray):
        rgb = cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR) if gray.ndim == 2 else gray
        result = self._ocr.predict(rgb)
        words = []
        for res in result:
            for text, score, poly in zip(res["rec_texts"], res["rec_scores"], res["rec_polys"]):
                xs, ys = [p[0] for p in poly], [p[1] for p in poly]
                words.append(OCRWord(clean_text(text), float(score),
                                     min(xs), min(ys), max(xs), max(ys)))
        # كل عنصر من Paddle سطر/مقطع؛ نجمّعها في أسطر حسب التداخل العمودي
        groups = []
        for w in sorted(words, key=lambda w: (w.y0 + w.y1) / 2):
            cy = (w.y0 + w.y1) / 2
            if groups and abs(groups[-1][0] - cy) < 0.5 * (w.y1 - w.y0):
                groups[-1][1].append(w)
            else:
                groups.append([cy, [w]])
        return _build_page([g for _, g in groups])
