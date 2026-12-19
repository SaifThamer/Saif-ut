# -*- coding: utf-8 -*-
"""
قارئ المستندات: PDF (نصي أو ممسوح) وصور JPG/PNG/TIFF (بما فيها TIFF متعدد الصفحات).

- يعالج صفحة واحدة في كل مرة (لا تُحمَّل كل الصفحات في الذاكرة).
- لكل صفحة يختار: طبقة النص (إن كانت صالحة) أو OCR.
- فشل صفحة لا يوقف المستند؛ تُسجَّل الصفحة كـ failed مع سبب الخطأ.
- يدعم الإلغاء (cancel_event) ومؤشر التقدم (progress).
"""

import copy
import os
import re
import threading
import time
from dataclasses import dataclass, field
from typing import Callable, Iterator, Optional

import numpy as np
import pymupdf
from PIL import Image, ImageOps

from .arabic import detect_language, normalize_for_search
from .models import DocumentText, PageText, TextLine
from .ocr import OCREngine, TesseractEngine
from .pdf_text import assess_text_layer, extract_page_lines, image_coverage
from .preprocess import PreprocessOptions, preprocess

Image.MAX_IMAGE_PIXELS = 250_000_000   # يسمح بالمسح الكبير ويمنع «قنابل» الصور

SUPPORTED_EXTENSIONS = (".pdf", ".jpg", ".jpeg", ".png", ".tif", ".tiff")


class ReaderError(Exception):
    pass


@dataclass
class ReaderOptions:
    mode: str = "auto"               # auto | force_ocr | text_only
    render_dpi: int = 300
    header_pass: bool = True         # قراءة إضافية لترويسة الصفحة الأولى (انظر _header_pass)
    max_render_pixels: int = 40_000_000
    preprocess: PreprocessOptions = field(default_factory=PreprocessOptions)


ProgressFn = Callable[[int, int, str], None]   # (رقم الصفحة، عدد الصفحات، المرحلة)


def detect_file_type(path):
    with open(path, "rb") as f:
        head = f.read(8)
    if head.startswith(b"%PDF"):
        return "pdf"
    if head.startswith(b"\x89PNG") or head.startswith(b"\xff\xd8\xff") \
            or head[:4] in (b"II*\x00", b"MM\x00*"):
        return "image"
    # بعض ملفات PDF فيها بادئة قبل %PDF
    with open(path, "rb") as f:
        if b"%PDF" in f.read(1024):
            return "pdf"
    raise ReaderError("صيغة الملف غير مدعومة أو الملف تالف. الصيغ المدعومة: PDF, JPG, PNG, TIFF")


def _pil_to_rgb_array(img):
    img = ImageOps.exif_transpose(img)
    if img.mode not in ("RGB", "L"):
        img = img.convert("RGB")
    return np.asarray(img)


def _render_pdf_page(page, dpi, max_pixels):
    w_in, h_in = page.rect.width / 72.0, page.rect.height / 72.0
    pixels = w_in * h_in * dpi * dpi
    if pixels > max_pixels:
        dpi = int(dpi * (max_pixels / pixels) ** 0.5)
    pix = page.get_pixmap(dpi=dpi, colorspace=pymupdf.csRGB, alpha=False)
    arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, 3).copy()
    return arr, dpi


def _iter_image_frames(path) -> Iterator[np.ndarray]:
    with Image.open(path) as img:
        n = getattr(img, "n_frames", 1)
        for i in range(n):
            img.seek(i)
            yield _pil_to_rgb_array(img.copy())


def count_pages(path):
    ftype = detect_file_type(path)
    if ftype == "pdf":
        with pymupdf.open(path) as doc:
            return doc.page_count
    with Image.open(path) as img:
        return getattr(img, "n_frames", 1)


_BODY_START = re.compile(r"^\s*(?:إلى|الى|إلي|To)\s*[:/]|^\s*(?:م|الموضوع|Subject)\s*[:/]", re.I)
HEADER_FRACTION = 0.22


def _header_pass(gray, engine, main_text):
    """
    قراءة إضافية لأعلى الصفحة الأولى كعمودين منفصلين (يمين/يسار) بوضع «كتلة نص واحدة».
    سببها: ترويسة الكتب الرسمية متعددة الأعمدة (عربي | شعار | إنجليزي) وغالباً على ظل رمادي في
    النسخ المصورة، فيتجاهلها تحليل تخطيط الصفحة الكامل. تُضاف فقط الأسطر التي لم يقرأها
    المرور الرئيسي، وتتوقف عند «إلى/» أو الموضوع.
    """
    eng = engine
    if hasattr(engine, "psm"):          # Tesseract: «كتلة نص واحدة» لكل عمود
        eng = copy.copy(engine)
        eng.psm = 6
    h, w = gray.shape
    top = int(h * HEADER_FRACTION)
    seen = normalize_for_search(main_text).replace(" ", "")
    out = []
    for x0, x1 in ((int(w * 0.45), w), (0, int(w * 0.55))):
        try:
            res = eng.recognize(gray[:top, x0:x1])
        except Exception:
            continue
        for ln in res.lines:
            if _BODY_START.match(ln.text):
                break
            key = normalize_for_search(ln.text).replace(" ", "")
            if len(key) < 4 or key in seen:
                continue
            seen += key
            bx = ln.bbox
            out.append(TextLine(text=ln.text, confidence=ln.conf,
                                bbox=(bx[0] + x0, bx[1], bx[2] + x0, bx[3]) if bx else None))
    return out


def _ocr_page(rgb, page_no, engine, opts):
    gray, angle = preprocess(rgb, opts.preprocess)
    result = engine.recognize(gray)
    lines = [TextLine(text=l.text, confidence=l.conf, bbox=l.bbox) for l in result.lines]
    text = result.text
    if page_no == 1 and opts.header_pass:
        extra = _header_pass(gray, engine, text)
        if extra:
            lines = extra + lines
            text = "\n".join(l.text for l in extra) + "\n" + text
    return PageText(
        page_no=page_no, method="ocr", text=text, lines=lines,
        ocr_confidence=result.mean_conf, deskew_angle=angle, ocr_engine=engine.name,
        frame_size=(float(gray.shape[1]), float(gray.shape[0])))


def read_document(path, engine: Optional[OCREngine] = None,
                  options: Optional[ReaderOptions] = None,
                  progress: Optional[ProgressFn] = None,
                  cancel_event: Optional[threading.Event] = None) -> DocumentText:
    if not os.path.isfile(path):
        raise ReaderError(f"الملف غير موجود: {path}")
    opts = options or ReaderOptions()
    engine = engine or TesseractEngine()
    ftype = detect_file_type(path)
    started = time.perf_counter()

    def report(i, total, stage):
        if progress:
            progress(i, total, stage)

    def cancelled():
        return cancel_event is not None and cancel_event.is_set()

    pages = []
    if ftype == "pdf":
        try:
            doc = pymupdf.open(path)
        except Exception as e:
            raise ReaderError(f"تعذر فتح ملف PDF: {e}")
        with doc:
            if doc.needs_pass:
                raise ReaderError("ملف PDF محمي بكلمة مرور.")
            total = doc.page_count
            for i in range(total):
                if cancelled():
                    break
                report(i + 1, total, "reading")
                t0 = time.perf_counter()
                try:
                    page = doc.load_page(i)
                    pt = _read_pdf_page(page, i + 1, engine, opts, lambda s: report(i + 1, total, s))
                except Exception as e:   # صفحة تالفة لا توقف المستند
                    pt = PageText(page_no=i + 1, method="failed", error=str(e))
                pt.seconds = round(time.perf_counter() - t0, 2)
                pages.append(pt)
                # ذاكرة MuPDF المؤقتة تكبر مع كل صفحة (قيس: 89→381MB لـ30 صفحة)؛
                # تفريغها بعد كل صفحة يبقي الاستهلاك ثابتاً (~132MB).
                pymupdf.TOOLS.store_shrink(100)
    else:
        try:
            total = count_pages(path)
        except Exception as e:
            raise ReaderError(f"تعذر فتح الصورة: {e}")
        if opts.mode == "text_only":
            raise ReaderError("الصور لا تحتوي طبقة نص؛ يلزم OCR.")
        for i, rgb in enumerate(_iter_image_frames(path)):
            if cancelled():
                break
            report(i + 1, total, "ocr")
            t0 = time.perf_counter()
            try:
                pt = _ocr_page(rgb, i + 1, engine, opts)
            except Exception as e:
                pt = PageText(page_no=i + 1, method="failed", error=str(e))
            pt.seconds = round(time.perf_counter() - t0, 2)
            pages.append(pt)
            del rgb

    for p in pages:
        p.language = detect_language(p.text)
        if p.method == "ocr" and not p.text.strip():
            p.warnings.append("لم يُعثر على نص في هذه الصفحة")
    full = "\n".join(p.text for p in pages)
    report(len(pages), total, "done")
    return DocumentText(source_path=os.path.abspath(path), file_type=ftype, page_count=total,
                        pages=pages, language=detect_language(full),
                        seconds=round(time.perf_counter() - started, 2),
                        cancelled=cancelled() and len(pages) < total)


def _read_pdf_page(page, page_no, engine, opts, stage):
    warnings = []
    if opts.mode != "force_ocr":
        boxed = extract_page_lines(page)
        text = "\n".join(t for t, _ in boxed)
        ok, reason = assess_text_layer(text, image_coverage(page))
        if ok or opts.mode == "text_only":
            warns = [] if ok else [reason]
            if "\ufffd" in text:
                warns.append("بعض المحارف في طبقة النص غير قابلة للقراءة (�) — راجع النص أو أعد القراءة بـ OCR")
            return PageText(page_no=page_no, method="text_layer", text=text,
                            lines=[TextLine(text=t, bbox=b) for t, b in boxed], warnings=warns,
                            frame_size=(page.rect.width, page.rect.height))
        warnings.append(reason + " → استخدام OCR")
    stage("ocr")
    rgb, _ = _render_pdf_page(page, opts.render_dpi, opts.max_render_pixels)
    pt = _ocr_page(rgb, page_no, engine, opts)
    pt.warnings = warnings + pt.warnings
    return pt
