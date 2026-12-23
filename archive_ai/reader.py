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
from typing import Callable, Dict, Iterator, Optional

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
    fix_numbers: bool = True         # إعادة قراءة الأرقام الهندية المشوّهة (archive_ai/numfix.py)
    focus_fields: bool = True        # قراءة مركّزة لأسطر العدد/التاريخ/الموضوع (archive_ai/focus.py)
    auto_rotate: bool = True         # اكتشاف الصفحات المقلوبة/المدوّرة وتصحيحها (archive_ai/orient.py)
    # تدوير يحدده المستخدم لكل صفحة {رقم الصفحة: 0|90|180|270} باتجاه عقارب الساعة؛ يتقدم على الآلي
    rotations: Dict[int, int] = field(default_factory=dict)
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


def _header_pass(gray, engine, main_text, fix_nums=True):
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
            part = gray[:top, x0:x1]
            res = eng.recognize(part)
            if fix_nums:
                from .numfix import fix_numbers
                fix_numbers(part, res.lines)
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


def rotate_bbox(b, w, h, deg):
    """تحويل مستطيل (x0,y0,x1,y1) في إطار بعرض w وارتفاع h إلى إطار الصورة بعد تدويرها deg باتجاه
    عقارب الساعة."""
    if not b or not deg:
        return b
    x0, y0, x1, y1 = b
    if deg == 90:
        return (h - y1, x0, h - y0, x1)
    if deg == 180:
        return (w - x1, h - y1, w - x0, h - y0)
    if deg == 270:
        return (y0, w - x1, y1, w - x0)
    return b


def _ocr_page(rgb, page_no, engine, opts):
    from . import orient
    forced = opts.rotations.get(page_no) if opts.rotations else None
    rot = int(forced or 0) % 360
    if rot:
        rgb = orient.rotate_image(rgb, rot)
    gray, angle = preprocess(rgb, opts.preprocess)
    auto = forced is None and opts.auto_rotate
    if auto and orient.text_axis(gray) == "v":
        # أسطر عمودية: الصفحة مدوّرة ربع دورة — نختار الاتجاه الذي يُقرأ
        rot, _ = orient.best_of(gray, engine, (90, 270))
        rgb = orient.rotate_image(rgb, rot)
        gray, angle = preprocess(rgb, opts.preprocess)
        auto = False
    result = engine.recognize(gray)
    if auto and orient.looks_poor(result):
        best, sc = orient.best_of(gray, engine, (0, 180))
        if best == 180 and sc[180] >= max(12, 2 * sc[0] + 1):
            rgb2 = orient.rotate_image(rgb, 180)
            gray2, angle2 = preprocess(rgb2, opts.preprocess)
            result2 = engine.recognize(gray2)
            # لا نقلب الصفحة إلا إن كانت قراءتها كاملة مقلوبةً أفضل فعلاً
            if orient.read_score(result2) > orient.read_score(result):
                rot, rgb, gray, angle, result = 180, rgb2, gray2, angle2, result2
    if opts.fix_numbers:
        from .numfix import fix_numbers
        fix_numbers(gray, result.lines)
    lines = [TextLine(text=l.text, confidence=l.conf, bbox=l.bbox) for l in result.lines]
    text = result.text
    if page_no == 1 and opts.header_pass:
        extra = _header_pass(gray, engine, text, opts.fix_numbers)
        if extra:
            lines = extra + lines
            text = "\n".join(l.text for l in extra) + "\n" + text
    if page_no == 1 and opts.focus_fields:
        from .focus import refine, refine_letterhead
        try:
            lines, text, _ = refine_letterhead(gray, engine, lines, text)
        except Exception:
            pass
        try:
            lines, text, _ = refine(gray, engine, lines, text, opts.fix_numbers)
        except Exception:
            pass                      # القراءة المركّزة تحسين اختياري: لا تُفشل قراءة الصفحة
    return PageText(
        page_no=page_no, method="ocr", text=text, lines=lines,
        ocr_confidence=result.mean_conf, deskew_angle=angle, ocr_engine=engine.name,
        frame_size=(float(gray.shape[1]), float(gray.shape[0])), rotation=rot)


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

    if ftype == "pdf":
        try:
            doc = pymupdf.open(path)
        except Exception as e:
            raise ReaderError(f"تعذر فتح ملف PDF: {e}")
        with doc:
            if doc.needs_pass:
                raise ReaderError("ملف PDF محمي بكلمة مرور.")
            total = doc.page_count

            def pdf_tasks():
                # MuPDF يُستدعى هنا فقط (الخيط الرئيسي)؛ القراءة الضوئية وحدها تذهب للعمال
                for i in range(total):
                    if cancelled():
                        return
                    report(i + 1, total, "reading")
                    t0 = time.perf_counter()
                    try:
                        prep = _prepare_pdf_page(doc.load_page(i), i + 1, opts)
                    except Exception as e:      # صفحة تالفة لا توقف المستند
                        prep = PageText(page_no=i + 1, method="failed", error=str(e))
                    # ذاكرة MuPDF المؤقتة تكبر مع كل صفحة (قيس: 89→381MB لـ30 صفحة)؛
                    # تفريغها بعد كل صفحة يبقي الاستهلاك ثابتاً (~132MB).
                    pymupdf.TOOLS.store_shrink(100)
                    yield i + 1, t0, prep

            pages = _run_pages(pdf_tasks(), engine, opts, total, report)
    else:
        try:
            total = count_pages(path)
        except Exception as e:
            raise ReaderError(f"تعذر فتح الصورة: {e}")
        if opts.mode == "text_only":
            raise ReaderError("الصور لا تحتوي طبقة نص؛ يلزم OCR.")

        def image_tasks():
            for i, rgb in enumerate(_iter_image_frames(path)):
                if cancelled():
                    return
                report(i + 1, total, "ocr")
                yield i + 1, time.perf_counter(), (rgb, [])

        pages = _run_pages(image_tasks(), engine, opts, total, report)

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


def _prepare_pdf_page(page, page_no, opts):
    """يرجع PageText جاهزة (طبقة نص سليمة) أو (صورة الصفحة، تحذيرات) لتُقرأ ضوئياً."""
    warnings = []
    if opts.mode != "force_ocr":
        boxed = extract_page_lines(page)
        text = "\n".join(t for t, _ in boxed)
        ok, reason = assess_text_layer(text, image_coverage(page))
        if ok or opts.mode == "text_only":
            warns = [] if ok else [reason]
            if "\ufffd" in text:
                warns.append("بعض المحارف في طبقة النص غير قابلة للقراءة (�) — راجع النص أو أعد القراءة بـ OCR")
            rot = int((opts.rotations or {}).get(page_no) or 0) % 360
            pw, ph = page.rect.width, page.rect.height
            return PageText(page_no=page_no, method="text_layer", text=text,
                            lines=[TextLine(text=t, bbox=rotate_bbox(b, pw, ph, rot))
                                   for t, b in boxed], warnings=warns,
                            frame_size=(ph, pw) if rot in (90, 270) else (pw, ph),
                            rotation=rot)
        warnings.append(reason + " → استخدام OCR")
    rgb, _ = _render_pdf_page(page, opts.render_dpi, opts.max_render_pixels)
    return rgb, warnings


def _ocr_job(page_no, t0, prep, engine, opts):
    if isinstance(prep, PageText):
        pt = prep
    else:
        rgb, warnings = prep
        try:
            pt = _ocr_page(rgb, page_no, engine, opts)
            pt.warnings = warnings + pt.warnings
        except Exception as e:
            pt = PageText(page_no=page_no, method="failed", error=str(e))
    pt.seconds = round(time.perf_counter() - t0, 2)
    return pt


def _workers(engine, total):
    """عدد الصفحات التي تُقرأ معاً. Tesseract يعمل كعملية منفصلة بخيط واحد (OMP_THREAD_LIMIT=1)
    فيتوازى بأمان؛ المحركات الأخرى (قارئ ويندوز) تبقى صفحة بصفحة."""
    if total < 2 or not getattr(engine, "parallel_safe", False):
        return 1
    return max(1, min(total, (os.cpu_count() or 2) - 1, 4))


def _run_pages(tasks, engine, opts, total, report):
    """يقرأ الصفحات بالتوازي مع الحفاظ على ترتيبها، ولا يسبق القراءة بأكثر من نافذة صغيرة
    من الصفحات المحوّلة لصور (حتى لا تتضخم الذاكرة في الملفات الطويلة)."""
    n = _workers(engine, total)
    if n == 1:
        return [_ocr_job(no, t0, prep, engine, opts) for no, t0, prep in tasks]
    from collections import deque
    from concurrent.futures import ThreadPoolExecutor
    out, window = [], deque()
    with ThreadPoolExecutor(max_workers=n, thread_name_prefix="ocr") as pool:
        for no, t0, prep in tasks:
            window.append(pool.submit(_ocr_job, no, t0, prep, engine, opts))
            while len(window) > n:
                out.append(window.popleft().result())
        while window:
            out.append(window.popleft().result())
    return out
