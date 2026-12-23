# -*- coding: utf-8 -*-
"""عرض كتاب مؤرشف وطباعته وتنزيل نسخة منه ومشاركته — محلياً بالكامل دون أي خدمة خارجية."""
import html
import os
import shutil
import sqlite3
from contextlib import closing

from PySide6.QtCore import QMarginsF, QRectF, Qt
from PySide6.QtGui import QPageLayout, QPageSize, QPainter, QTextDocument, QTextOption
from PySide6.QtPrintSupport import QPrinter

DETAIL_FIELDS = [("directionText", "النوع"), ("number", "رقم / عدد الكتاب"), ("date", "تاريخ الكتاب"),
                 ("sender", "الجهة"), ("recipient", "إلى"), ("subject", "عنوان الكتاب م/"),
                 ("notes", "ملاحظات"), ("createdAt", "تاريخ الأرشفة")]
FILE_TYPES = (".pdf", ".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp")


def letter_file(db_path, letter_id):
    """(مسار نسخة الملف الأصلي المحفوظة، اسمه الأصلي) أو (None, None) لإدخال يدوي بلا ملف."""
    try:
        with closing(sqlite3.connect(db_path)) as c:
            rows = c.execute("SELECT stored_path, original_name FROM documents WHERE letter_id=? "
                             "ORDER BY id DESC", (letter_id,)).fetchall()
    except sqlite3.Error:                    # قاعدة لم تُرحَّل بعد: لا جدول documents
        return None, None
    for stored, name in rows:
        if stored and os.path.isfile(stored):
            return stored, name or os.path.basename(stored)
    return None, None


def page_count(path):
    if not path:
        return 0
    if path.lower().endswith(".pdf"):
        import pymupdf
        with pymupdf.open(path) as d:
            return d.page_count
    from PIL import Image
    with Image.open(path) as im:
        return getattr(im, "n_frames", 1)


def details_html(row, family=""):
    """بطاقة بيانات الكتاب (للطباعة أو التصدير PDF) — اتجاه من اليمين لليسار."""
    cells = "".join(
        f'<tr><td class="k">{html.escape(label)}</td><td>{html.escape(str(row.get(key) or "—"))}</td></tr>'
        for key, label in DETAIL_FIELDS)
    font = f"font-family:'{family}';" if family else ""
    return (f'<html><body dir="rtl" style="{font}">'
            '<style>h2{color:#1B3E6F;margin:0 0 4px 0} .s{color:#777;font-size:9pt}'
            'table{border-collapse:collapse;width:100%;margin-top:14px}'
            'td{border:1px solid #C9CED8;padding:8px 10px;font-size:12pt;vertical-align:top}'
            'td.k{background:#F2F4F8;color:#1B3E6F;font-weight:bold;width:30%}</style>'
            f'<h2>بيانات كتاب مؤرشف — تسلسل {html.escape(str(row.get("id") or ""))}</h2>'
            '<div class="s">نظام الأرشيف الرسمي</div>'
            f'<table>{cells}</table></body></html>')


def _document(row, family):
    doc = QTextDocument()
    opt = QTextOption()
    opt.setTextDirection(Qt.LayoutDirection.RightToLeft)
    doc.setDefaultTextOption(opt)
    doc.setHtml(details_html(row, family))
    return doc


def print_details(printer, row, family=""):
    _document(row, family).print_(printer)


def print_file(printer, path, dpi=200, rotations=None):
    """يطبع كل صفحات الملف الأصلي (معتدلة بحسب التدوير المحفوظ)، كل صفحة مكبّرة لتملأ الورقة."""
    rotations = rotations or {}
    from ui_qml.providers import page_image
    n = page_count(path)
    painter = QPainter()
    if not painter.begin(printer):
        raise RuntimeError("تعذر بدء الطباعة على هذه الطابعة")
    try:
        for i in range(1, n + 1):
            if i > 1:
                printer.newPage()
            img = page_image(path, i, dpi=dpi, rotation=rotations.get(i, 0))
            area = QRectF(painter.viewport())
            scale = min(area.width() / img.width(), area.height() / img.height())
            w, h = img.width() * scale, img.height() * scale
            painter.drawImage(QRectF(area.x() + (area.width() - w) / 2, area.y() + (area.height() - h) / 2, w, h),
                              img)
    finally:
        painter.end()
    return n


def pdf_printer(out_path):
    p = QPrinter(QPrinter.PrinterMode.HighResolution)
    p.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
    p.setOutputFileName(out_path)
    p.setPageLayout(QPageLayout(QPageSize(QPageSize.PageSizeId.A4), QPageLayout.Orientation.Portrait,
                                QMarginsF(12, 12, 12, 12), QPageLayout.Unit.Millimeter))
    return p


def export_details_pdf(row, out_path, family=""):
    print_details(pdf_printer(out_path), row, family)
    return out_path


def save_copy(src, out_path):
    """نسخة مطابقة للملف الأصلي (لا تعديل على نسخة الأرشيف)."""
    if os.path.abspath(src) == os.path.abspath(out_path):
        return out_path
    shutil.copy2(src, out_path)
    return out_path


def rotated_copy(src, out_path, rotations):
    """
    نسخة معتدلة من الكتاب لمن يُرسَل إليه. PDF: يُضبط تدوير الصفحات فقط (لا إعادة ترميز ولا فقدان).
    الصور: تُدار الصورة نفسها. دون تدوير محفوظ ⇒ نسخة مطابقة للأصل.
    """
    rotations = {int(k): int(v) % 360 for k, v in (rotations or {}).items() if int(v) % 360}
    if not rotations:
        return save_copy(src, out_path)
    if src.lower().endswith(".pdf"):
        import pymupdf
        with pymupdf.open(src) as d:
            for no, deg in rotations.items():
                if 1 <= no <= d.page_count:
                    pg = d[no - 1]
                    pg.set_rotation((pg.rotation + deg) % 360)
            d.save(out_path, garbage=0, deflate=False)
        return out_path
    from PIL import Image
    trans = {90: Image.Transpose.ROTATE_270, 180: Image.Transpose.ROTATE_180,
             270: Image.Transpose.ROTATE_90}        # PIL يدير عكس عقارب الساعة
    with Image.open(src) as im:
        frames = []
        for i in range(getattr(im, "n_frames", 1)):
            im.seek(i)
            fr = im.copy()
            deg = rotations.get(i + 1, 0)
            frames.append(fr.transpose(trans[deg]) if deg else fr)
        fmt = im.format or None
    kw = {"quality": 95} if (fmt or "").upper() == "JPEG" else {}
    if len(frames) > 1:
        frames[0].save(out_path, format=fmt, save_all=True, append_images=frames[1:], **kw)
    else:
        frames[0].save(out_path, format=fmt, **kw)
    return out_path


def suggested_name(row, original=None):
    if original:
        return original
    base = (str(row.get("number") or "") or f"كتاب_{row.get('id')}").replace("/", "-").replace("\\", "-")
    return f"{base}.pdf"

