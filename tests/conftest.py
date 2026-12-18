# -*- coding: utf-8 -*-
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

NASKH = "/usr/share/fonts/truetype/noto/NotoNaskhArabic-Regular.ttf"
AMIRI = "/usr/share/fonts/opentype/fonts-hosny-amiri/Amiri-Regular.ttf"


def html_page(doc, html, font_path, rect=(50, 50, 545, 400)):
    import pymupdf
    page = doc.new_page(width=595, height=842)
    page.insert_htmlbox(pymupdf.Rect(*rect), html,
                        css="@font-face{font-family:F;src:url(%s);}" % os.path.basename(font_path),
                        archive=pymupdf.Archive(os.path.dirname(font_path)))
    return page
