# -*- coding: utf-8 -*-
import os

import pymupdf
import pytest

from archive_ai.pdf_text import assess_text_layer, extract_page_text, image_coverage
from conftest import AMIRI, NASKH, html_page

needs_naskh = pytest.mark.skipif(not (NASKH and os.path.exists(NASKH)), reason="خط Noto Naskh غير مثبت")


def _rtl(lines):
    return ('<div dir="rtl" style="font-family:F;font-size:14px">'
            + "".join(f"<p>{l}</p>" for l in lines) + "</div>")


@needs_naskh
def test_numbers_are_not_reversed():
    """PyMuPDF يخرج «٤/٣٢١» لهذا الملف؛ يجب أن نعيد «١٢٣/٤»."""
    doc = pymupdf.open()
    page = html_page(doc, _rtl(["العدد: ١٢٣/٤ التاريخ 2026/03/15 رقم 45/ب/2026"]), NASKH)
    assert "٤/٣٢١" in page.get_text()          # يثبت وجود المشكلة في الاستخراج العادي
    text, _ = extract_page_text(page)
    assert text == "العدد: ١٢٣/٤ التاريخ 2026/03/15 رقم 45/ب/2026"


@needs_naskh
def test_unmapped_glyphs_are_flagged_not_guessed(tmp_path):
    """
    كاتب PDF في MuPDF لا يربط شكل «لا» بنصه، فتظهر U+FFFD في طبقة النص.
    السلوك المطلوب: لا تخمين للحرف، بل تحذير صريح على الصفحة.
    """
    from archive_ai.ocr import OCREngine
    from archive_ai.reader import read_document

    class NoOCR(OCREngine):
        def recognize(self, gray):
            raise AssertionError("يجب ألا يُستدعى OCR لطبقة نص صالحة")

    doc = pymupdf.open()
    html_page(doc, _rtl(["وزارة الاتصالات - قسم تقنية المعلومات",
                         "نرجو التفضل بالموافقة على تخصيص مبلغ لصيانة المباني وفق الكشف المرفق",
                         "علماً أن الأعمال ستنفذ خلال مدة أقصاها تسعون يوماً من تاريخه",
                         "للتفضل بالاطلاع والموافقة مع التقدير"]), NASKH)
    path = tmp_path / "lam_alef.pdf"
    doc.save(str(path))
    res = read_document(str(path), engine=NoOCR())
    page = res.pages[0]
    assert page.method == "text_layer"
    assert "\ufffd" in page.text            # لم نخمّن
    assert any("غير قابلة للقراءة" in w for w in page.warnings)


@needs_naskh
def test_latin_phrase_and_brackets_inside_arabic_line():
    doc = pymupdf.open()
    page = html_page(doc, _rtl(["تجديد عقد Microsoft Office 365 لمدة (سنة) بمبلغ (1,250,000) دينار"]),
                     NASKH)
    text, _ = extract_page_text(page)
    assert text == "تجديد عقد Microsoft Office 365 لمدة (سنة) بمبلغ (1,250,000) دينار"


def test_english_page_left_to_right():
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 100), "Ref. No.: HR/2026/118  Date: 12 April 2026", fontsize=11)
    page.insert_text((72, 120), "Subject: Nomination of staff", fontsize=11)
    text, lines = extract_page_text(page)
    assert lines == ["Ref. No.: HR/2026/118 Date: 12 April 2026", "Subject: Nomination of staff"]


@pytest.mark.skipif(not (AMIRI and os.path.exists(AMIRI)), reason="خط Amiri غير مثبت")
def test_broken_text_layer_is_rejected():
    doc = pymupdf.open()
    page = html_page(doc, _rtl(["وزارة الماليّة العدد: ١٢٣/٤ التاريخ ١٥/٣/٢٠٢٦ الموضوع: طلب تخصيص"]),
                     AMIRI)
    text, _ = extract_page_text(page)
    ok, reason = assess_text_layer(text, image_coverage(page))
    assert not ok and "تالفة" in reason


def test_empty_and_scanned_pages_are_rejected():
    assert assess_text_layer("", 0.0)[0] is False
    ok, reason = assess_text_layer("نص طويل بما يكفي لتجاوز الحد الأدنى من المحارف هنا", 0.95)
    assert not ok and "ممسوحة" in reason
