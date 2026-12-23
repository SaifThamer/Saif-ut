# -*- coding: utf-8 -*-
"""
فحص ذاتي لنسخة البرنامج المبنية (يُشغَّل في GitHub Actions على ويندوز بعد البناء، ويمكن
تشغيله على جهاز المستخدم للتشخيص):

    الأرشيف_الرسمي.exe --self-test <مسار ملف التقرير JSON>

يتحقق فعلياً — لا يفترض — من:
  1) استيراد مكتبات المحرك داخل الحزمة؛
  2) تشغيل Tesseract المرفق وقراءة صفحة عربية مولدة محلياً (OCR حقيقي)؛
  3) تشغيل خادم Ollama المرفق على 127.0.0.1 بمجلد نماذج مؤقت ثم إيقافه؛
  4) إنشاء قاعدة بيانات مؤقتة وترحيلها وحفظ سجل مُراجَع.
لا يتصل بأي خادم خارجي.
"""

import json
import os
import sys
import tempfile
import time
import traceback


_OUT = None


def _dump(report):
    """يكتب التقرير بعد كل فحص: إن انهار البرنامج انهياراً أصلياً يبقى ما سبقه ظاهراً."""
    if _OUT:
        with open(_OUT, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)


def _check(report, name, fn):
    t = time.time()
    report[name] = {"ok": False, "error": "بدأ ولم ينتهِ (انهيار؟)"}
    _dump(report)
    try:
        detail = fn()
        report[name] = {"ok": True, "detail": detail, "seconds": round(time.time() - t, 2)}
    except Exception as e:
        report[name] = {"ok": False, "error": f"{type(e).__name__}: {e}",
                        "trace": traceback.format_exc()[-2000:]}
    _dump(report)


def _arabic_font():
    for cand in (os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", "arial.ttf"),
                 "/usr/share/fonts/truetype/noto/NotoNaskhArabic-Regular.ttf"):
        if os.path.exists(cand):
            return cand
    raise RuntimeError("لا يوجد خط عربي للاختبار")


def run(out_path):
    global _OUT
    _OUT = out_path
    import faulthandler
    crash = open(out_path + ".crash.txt", "w", encoding="utf-8")
    faulthandler.enable(crash, all_threads=True)      # مكان أي انهيار أصلي (DLL/OpenCV)
    report = {"python": sys.version, "frozen": bool(getattr(sys, "frozen", False))}
    # مجلد عمل باسم عربي عمداً: يكشف مشاكل المسارات غير اللاتينية على ويندوز
    work = os.path.join(tempfile.mkdtemp(prefix="archive_selftest_"), "مجلد اختبار عربي")
    os.makedirs(work)
    os.environ["ARCHIVE_APP_DATA_DIR"] = os.path.join(work, "data")

    def imports():
        import cv2, numpy, pydantic, pymupdf          # noqa: F401
        from archive_ai import __version__, vision
        from PIL import Image
        import io
        img = Image.new("RGB", (600, 900), "white")
        p = os.path.join(work, "vision_probe.png")
        img.save(p)
        crop = Image.open(io.BytesIO(vision.header_png(p)))       # قصّ أعلى الكتاب للقراءة البصرية
        if crop.width != vision.IMAGE_WIDTH:
            raise RuntimeError("قصّ صورة القراءة البصرية غير صحيح")
        ram = vision.total_ram_gb()
        return {"archive_ai": __version__, "pymupdf": pymupdf.VersionBind,
                "opencv": cv2.__version__, "numpy": numpy.__version__,
                "vision_model": vision.VISION_MODEL, "ram_gb": round(ram, 1) if ram else None}
    _check(report, "imports", imports)

    def ocr():
        import pymupdf
        from archive_ai import pipeline
        from archive_ai.ocr import TesseractEngine
        from archive_ai.reader import ReaderOptions, read_document
        font = _arabic_font()
        pdf = os.path.join(work, "scan.pdf")
        doc = pymupdf.open()
        page = doc.new_page(width=595, height=842)
        page.insert_htmlbox(
            pymupdf.Rect(60, 60, 540, 400),
            '<div dir="rtl" style="font-family:F; font-size:16pt">'
            "<p>وزارة التخطيط</p><p>العدد: 45/ت/2026</p><p>م/ صيانة المباني</p></div>",
            css="@font-face{font-family:F;src:url(%s);}" % os.path.basename(font),
            archive=pymupdf.Archive(os.path.dirname(font)))
        doc.save(pdf)
        cmd, tessdata = pipeline.find_tesseract(pipeline.EngineSettings())
        eng = TesseractEngine(tesseract_cmd=cmd, tessdata_dir=tessdata)
        if not eng.is_available():
            raise RuntimeError(f"tesseract غير موجود (cmd={cmd})")
        d = read_document(pdf, eng, ReaderOptions(mode="force_ocr"))
        text = d.text
        found = [w for w in ("وزارة", "التخطيط", "العدد", "صيانة", "المباني") if w in text]
        if len(found) < 3:
            p = d.pages[0]
            raise RuntimeError(f"OCR لم يقرأ النص العربي: {text[:200]!r} — method={p.method} "
                               f"error={p.error!r} warnings={p.warnings!r}")
        return {"tesseract": eng.version(), "tessdata": tessdata, "found_words": found,
                "ocr_confidence": d.ocr_confidence}
    _check(report, "ocr", ocr)

    def smart_reading():
        # نموذج الأرقام الهندية (ONNX عبر onnxruntime) مرفق ويعمل، والصفحة المقلوبة تُكتشف وتُعدَّل
        import cv2
        import numpy as np
        import pymupdf
        from archive_ai import numfix, pipeline
        from archive_ai.ocr import TesseractEngine
        from archive_ai.reader import read_document
        rec = numfix.LineRecognizer.get()
        if rec is None:
            raise RuntimeError(f"نموذج الأرقام غير موجود (model_dir={numfix.model_dir()})")
        if rec.backend != "onnxruntime":
            raise RuntimeError(f"onnxruntime غير مرفق (المشغّل: {rec.backend})")
        font = _arabic_font()
        doc = pymupdf.open()
        page = doc.new_page(width=300, height=80)
        page.insert_htmlbox(pymupdf.Rect(10, 10, 290, 70),
                            '<div style="font-family:F; font-size:28pt">٢٠٢٦</div>',
                            css="@font-face{font-family:F;src:url(%s);}" % os.path.basename(font),
                            archive=pymupdf.Archive(os.path.dirname(font)))
        pix = page.get_pixmap(dpi=150, colorspace=pymupdf.csGRAY)
        gray = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width)
        ys, xs = np.nonzero(gray < 128)
        crop = gray[max(0, ys.min() - 8):ys.max() + 8, max(0, xs.min() - 8):xs.max() + 8]
        digits, conf = rec.recognize(crop)
        if sum(ch in numfix.AI_DIGITS for ch in digits) < 2:
            raise RuntimeError(f"نموذج الأرقام لم يقرأ أرقاماً هندية: {digits!r}")
        src = os.path.join(work, "scan.pdf")
        with pymupdf.open(src) as d:
            pix = d[0].get_pixmap(dpi=200)
        rgb = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, pix.n)[:, :, :3]
        upside = os.path.join(work, "مقلوب.png")
        ok, buf = cv2.imencode(".png", cv2.rotate(np.ascontiguousarray(rgb), cv2.ROTATE_180))
        with open(upside, "wb") as f:               # imwrite لا يقبل المسارات العربية على ويندوز
            f.write(buf.tobytes())
        cmd, tessdata = pipeline.find_tesseract(pipeline.EngineSettings())
        d = read_document(upside, TesseractEngine(tesseract_cmd=cmd, tessdata_dir=tessdata))
        found = [w for w in ("وزارة", "التخطيط", "العدد", "صيانة", "المباني") if w in d.text]
        if d.pages[0].rotation != 180 or len(found) < 3:
            raise RuntimeError(f"الصفحة المقلوبة لم تُصحَّح: rotation={d.pages[0].rotation} text={d.text[:120]!r}")
        return {"model_dir": numfix.model_dir(), "backend": rec.backend, "digits": digits, "digits_conf": round(conf, 2),
                "upside_down_rotation": d.pages[0].rotation, "found_words": found}
    _check(report, "smart_reading", smart_reading)

    def ollama():
        from archive_ai import ollama_runtime, pipeline
        rt = ollama_runtime.OllamaRuntime(pipeline.app_base_dir(), port=11499,
                                          models=os.path.join(work, "models"))
        exe = ollama_runtime.find_ollama(pipeline.app_base_dir())
        if not exe:
            raise RuntimeError("ollama غير مرفق")
        try:
            if not rt.ensure_running(timeout=60):
                raise RuntimeError("لم يبدأ خادم Ollama")
            return {"exe": exe, "version": rt.client.version(), "models": rt.client.list_models()}
        finally:
            rt.stop()
    _check(report, "ollama", ollama)

    def database():
        import paths
        from database import Database
        from archive_ai import store
        from archive_ai.models import DocumentText, PageText
        os.makedirs(paths.get_data_dir(), exist_ok=True)
        db = Database()
        db.add_letter("1", "وزارة", "وزارة المالية", "2026-01-01", "قديم", "")
        backup = store.migrate(db.db_path)
        src = os.path.join(work, "in.pdf")
        with open(src, "wb") as f:
            f.write(b"%PDF-1.4 selftest")
        doc = DocumentText(source_path=src, file_type="pdf", page_count=1,
                           pages=[PageText(page_no=1, method="text_layer", text="نص")])
        lid = store.save_reviewed(db.db_path, src, store.ReviewedRecord(
            letter_number="2", letter_date="2026-01-02", sender_name="جهة"), doc,
            user_confirmed=True)
        return {"db": db.db_path, "backup": os.path.basename(backup), "count": db.count(),
                "new_id": lid, "fts": store.has_fts(db.db_path)}
    _check(report, "database", database)

    def ui():
        # الواجهة كاملة دون شاشة: تكشف نقص ملحقات Qt أو الخط المرفق في النسخة المبنية
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        os.environ["ARCHIVE_APP_NO_OLLAMA_AUTOSTART"] = "1"
        from PySide6 import __version__ as pyside_version
        from PySide6.QtWidgets import QApplication
        from ui import theme
        from ui.main_window import MainWindow
        app = QApplication.instance() or QApplication([])
        theme.setup_app(app, "light")
        w = MainWindow()
        pages = list(w.pages)
        for k in pages:
            w.switch_page(k)
        w.toggle_theme()
        w.toggle_theme()
        font = app.font().family()
        w.close()
        if font != theme.FONT_FAMILY:
            raise RuntimeError(f"الخط العربي المرفق لم يُحمّل (الخط الحالي: {font}؛ "
                               f"المنصة: {app.platformName()}؛ التشخيص: {theme.font_report})")
        return {"pyside6": pyside_version, "pages": pages, "font": font}
    _check(report, "ui", ui)

    def qml_ui():
        # الواجهة الجديدة (Qt Quick): تكشف نقص ملفات QML أو ملحقات Qt Quick في النسخة المبنية
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        os.environ["ARCHIVE_APP_NO_OLLAMA_AUTOSTART"] = "1"
        from PySide6.QtQuick import QQuickWindow, QSGRendererInterface
        from PySide6.QtWidgets import QApplication
        from ui import theme
        from ui_qml.app import QmlApp, qml_dir
        QQuickWindow.setGraphicsApi(QSGRendererInterface.GraphicsApi.Software)
        app = QApplication.instance() or QApplication([])
        qa = QmlApp(app)
        try:
            w = qa.window
            if w is None or qa.errors:
                raise RuntimeError("تعذر تحميل الواجهة: " + " | ".join(qa.errors[:5]))
            pages = ["home", "reader", "add", "archive", "backup", "settings"]
            for k in pages:
                w.setProperty("page", k)
                app.processEvents()
            qa.app.toggleTheme()
            qa.app.toggleTheme()
            app.processEvents()
            if qa.errors:
                raise RuntimeError("أخطاء أثناء التنقل: " + " | ".join(qa.errors[:5]))
            font = qa.theme_map.value("font")
            if font != theme.FONT_FAMILY:
                raise RuntimeError(f"الخط العربي المرفق لم يُحمّل في الواجهة الجديدة ({font})")
            return {"qml_dir": qml_dir(), "pages": pages, "font": font}
        finally:
            qa.close()
    _check(report, "qml_ui", qml_ui)

    def printing():
        # الطباعة والتنزيل: طباعة كتاب PDF وبطاقة بيانات إلى ملف PDF (دون طابعة فعلية)
        import pymupdf
        from PySide6.QtWidgets import QApplication
        from ui_qml import letter_export as lx
        QApplication.instance() or QApplication([])
        src = os.path.join(work, "كتاب للطباعة.pdf")
        d = pymupdf.open()
        for _ in range(2):
            d.new_page().insert_text((72, 72), "Print test")
        d.save(src)
        out1, out2 = os.path.join(work, "طباعة.pdf"), os.path.join(work, "بطاقة.pdf")
        n = lx.print_file(lx.pdf_printer(out1), src, dpi=72)
        lx.export_details_pdf({"id": 1, "number": "1/ت", "subject": "اختبار الطباعة"}, out2)
        with pymupdf.open(out1) as a, pymupdf.open(out2) as b:
            if a.page_count != 2 or b.page_count < 1:
                raise RuntimeError("ناتج الطباعة غير صحيح")
        return {"pages": n, "card_bytes": os.path.getsize(out2)}
    _check(report, "printing", printing)

    def windows_ocr():
        # معلومة فقط (ليست شرطاً): قارئ ويندوز يحتاج تفعيل حزمة العربية على الجهاز
        if os.name != "nt":
            return {"available": False, "reason": "not windows"}
        from archive_ai.win_ocr import WindowsOcrEngine, available_languages
        return {"available": WindowsOcrEngine().is_available(), "languages": available_languages()}
    _check(report, "windows_ocr", windows_ocr)

    report["ok"] = all(v.get("ok") for k, v in report.items() if isinstance(v, dict))
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(run(sys.argv[1] if len(sys.argv) > 1 else "selftest.json"))
