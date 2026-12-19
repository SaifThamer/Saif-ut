# -*- coding: utf-8 -*-
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

def _first_existing(*paths):
    return next((p for p in paths if os.path.exists(p)), None)


_WIN_FONTS = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
# خط عربي متاح على النظام (None إن لم يوجد: الاختبارات المعتمدة عليه تُتخطى)
NASKH = _first_existing("/usr/share/fonts/truetype/noto/NotoNaskhArabic-Regular.ttf")
# أي خط يدعم العربية (لاختبارات خط المعالجة والواجهة التي لا تعتمد على خط بعينه)
ARABIC_FONT = NASKH or _first_existing(os.path.join(_WIN_FONTS, "arial.ttf"))
AMIRI = _first_existing("/usr/share/fonts/opentype/fonts-hosny-amiri/Amiri-Regular.ttf")


def html_page(doc, html, font_path, rect=(50, 50, 545, 400)):
    import pymupdf
    page = doc.new_page(width=595, height=842)
    page.insert_htmlbox(pymupdf.Rect(*rect), html,
                        css="@font-face{font-family:F;src:url(%s);}" % os.path.basename(font_path),
                        archive=pymupdf.Archive(os.path.dirname(font_path)))
    return page
