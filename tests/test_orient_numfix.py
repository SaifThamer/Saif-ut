# -*- coding: utf-8 -*-
"""اكتشاف الصفحات المقلوبة، إعادة قراءة الأرقام الهندية، القراءة المتوازية — ببيانات وهمية فقط."""
import os
import shutil

import numpy as np
import pytest

cv2 = pytest.importorskip("cv2")
pymupdf = pytest.importorskip("pymupdf")
from PIL import Image, ImageDraw, ImageFont  # noqa: E402

from archive_ai import numfix, orient  # noqa: E402
from archive_ai.ocr import OCRLineResult, OCRPageResult, OCRWord  # noqa: E402
from archive_ai.reader import ReaderOptions, read_document, rotate_bbox  # noqa: E402
from conftest import NASKH, html_page  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONT = os.path.join(ROOT, "ui", "fonts", "NotoSansArabic-Regular.ttf")
LETTER = ('<div dir="rtl" style="font-family:F;font-size:15pt">'
          + "".join(f"<p>سطر تجريبي رقم {i} من كتاب وهمي لاختبار اتجاه الصفحة والقراءة</p>"
                    for i in range(1, 14)) + "</div>")


def _page_rgb(html=LETTER, dpi=150):
    doc = pymupdf.open()
    html_page(doc, html, FONT, rect=(50, 50, 545, 790))
    pix = doc[0].get_pixmap(dpi=dpi)
    return np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, pix.n)[:, :, :3].copy()


# ------------------------------------------------------------ التدوير
def test_rotate_bbox_matches_image_rotation():
    w, h = 40, 20
    img = np.zeros((h, w), np.uint8)
    box = (5, 3, 12, 8)
    img[box[1]:box[3], box[0]:box[2]] = 255
    for deg in (0, 90, 180, 270):
        r = orient.rotate_image(img, deg)
        ys, xs = np.nonzero(r)
        assert rotate_bbox(box, w, h, deg) == (xs.min(), ys.min(), xs.max() + 1, ys.max() + 1)


def test_text_axis_detects_quarter_turns():
    gray = cv2.cvtColor(_page_rgb(), cv2.COLOR_RGB2GRAY)
    assert orient.text_axis(gray) == "h"
    assert orient.text_axis(orient.rotate_image(gray, 180)) == "h"
    assert orient.text_axis(orient.rotate_image(gray, 90)) == "v"
    assert orient.text_axis(orient.rotate_image(gray, 270)) == "v"
    assert orient.text_axis(np.full((800, 600), 255, np.uint8)) is None     # صفحة فارغة


class ScoreEngine:
    """محرك وهمي: يقرأ «جيداً» فقط إن كانت الصورة بالاتجاه الصحيح (علامات بداية الأسطر يساراً)."""
    name = "fake"
    parallel_safe = False

    def __init__(self):
        self.calls = 0

    def recognize(self, gray):
        self.calls += 1
        w = gray.shape[1]
        top = gray[:, : w // 6].mean() < gray[:, -(w // 6):].mean()
        word = OCRWord("كلمة", 0.95 if top else 0.2, 0, 0, 10, 10)
        lines = [OCRLineResult("كلمة " * 20, word.conf, (0, 0, 10, 10), [word] * 20)] * 5
        return OCRPageResult(lines=lines, mean_conf=word.conf)


def _marked_page():
    """صفحة اصطناعية: أسطر أفقية تبدأ كل منها بكتلة سوداء يساراً (تحدد الاتجاه للمحرك الوهمي)."""
    img = np.full((1100, 800, 3), 255, np.uint8)
    for y in range(120, 1000, 40):
        img[y:y + 12, 200:720] = 0
        img[y - 6:y + 18, 30:120] = 0
    return img


def test_upside_down_page_is_turned_before_reading(tmp_path):
    p = str(tmp_path / "upside.png")
    Image.fromarray(orient.rotate_image(_marked_page(), 180)).save(p)
    doc = read_document(p, ScoreEngine(), ReaderOptions(header_pass=False, fix_numbers=False))
    assert doc.pages[0].rotation == 180 and doc.pages[0].ocr_confidence > 0.9

    p0 = str(tmp_path / "upright.png")
    Image.fromarray(_marked_page()).save(p0)
    eng = ScoreEngine()
    doc = read_document(p0, eng, ReaderOptions(header_pass=False, fix_numbers=False))
    assert doc.pages[0].rotation == 0 and eng.calls == 1        # الصفحة السليمة لا تُقرأ مرتين


def test_forced_rotation_overrides_auto(tmp_path):
    p = str(tmp_path / "upright.png")
    Image.fromarray(_marked_page()).save(p)
    opts = ReaderOptions(header_pass=False, fix_numbers=False, rotations={1: 180})
    doc = read_document(p, ScoreEngine(), opts)
    assert doc.pages[0].rotation == 180


def test_text_layer_rotation_turns_boxes(tmp_path):
    path = str(tmp_path / "t.pdf")
    doc = pymupdf.open()
    doc.new_page(width=595, height=842).insert_text((72, 100), "Reference HR/2026/118 dated 12 April 2026")
    doc.save(path)
    d0 = read_document(path, ScoreEngine())
    d1 = read_document(path, ScoreEngine(), ReaderOptions(rotations={1: 90}))
    assert d1.pages[0].method == "text_layer" and d1.pages[0].rotation == 90
    assert d1.pages[0].frame_size == (842, 595)
    assert d1.pages[0].lines[0].bbox == rotate_bbox(d0.pages[0].lines[0].bbox, 595, 842, 90)


@pytest.mark.skipif(not shutil.which("tesseract"), reason="Tesseract غير مثبت")
def test_real_tesseract_reads_upside_down_page(tmp_path):
    from archive_ai.ocr import TesseractEngine
    eng = TesseractEngine(tessdata_dir=os.environ.get("TESSDATA_PREFIX") or None)
    rgb = _page_rgb(dpi=200)
    p = str(tmp_path / "upside.png")
    Image.fromarray(orient.rotate_image(rgb, 180)).save(p)
    doc = read_document(p, eng)
    assert doc.pages[0].rotation == 180
    assert "كتاب وهمي" in doc.text
    p90 = str(tmp_path / "side.png")
    Image.fromarray(orient.rotate_image(rgb, 90)).save(p90)
    doc = read_document(p90, eng)
    assert doc.pages[0].rotation == 270 and "كتاب وهمي" in doc.text


# ------------------------------------------------------------ القراءة المتوازية
class SlowFake(ScoreEngine):
    parallel_safe = True

    def recognize(self, gray):
        import time
        time.sleep(0.05)
        return super().recognize(gray)


def test_parallel_pages_keep_order(tmp_path):
    p = str(tmp_path / "m.tiff")
    frames = [Image.fromarray(_marked_page()) for _ in range(5)]
    frames[0].save(p, save_all=True, append_images=frames[1:])
    doc = read_document(p, SlowFake(), ReaderOptions(header_pass=False, fix_numbers=False))
    assert [pg.page_no for pg in doc.pages] == [1, 2, 3, 4, 5]
    assert all(pg.method == "ocr" for pg in doc.pages)


# ------------------------------------------------------------ الأرقام الهندية
def test_suspicious_and_well_formed_rules():
    assert numfix._suspicious("0)/ت/71١٠") and numfix._suspicious("19/7/7077")
    assert not numfix._suspicious("٤٥/ت/٢٠٢٦") and not numfix._suspicious("وزارة")
    assert numfix._well_formed("٤٥/ت/٢٠٢٦") and numfix._well_formed("١٥/٣/٢٠٢٦")
    assert not numfix._well_formed("٣٣٠قرع/ح") and not numfix._well_formed("٤٥/كتابكم")


def _number_image(visual, font_path=None):
    """يرسم رقماً هندياً بترتيبه المرئي (كما يظهر في كتاب عربي) على خلفية بيضاء.
    تُرسم الشرطة المائلة خطاً (بعض الخطوط العربية لا تحويها)."""
    font = ImageFont.truetype(font_path or NASKH, 46)
    im = Image.new("L", (60 + 32 * len(visual), 90), 255)
    d = ImageDraw.Draw(im)
    x = 20
    for i, part in enumerate(visual.split("/")):
        if i:
            d.line((x + 2, 76, x + 16, 22), fill=0, width=4)
            x += 26
        d.text((x, 12), part, font=font, fill=0)
        x += int(d.textlength(part, font=font)) + 6
    return np.array(im)


def _line(gray, garbled):
    h, w = gray.shape
    words = [OCRWord(garbled, 0.5, 15, 14, w - 20, h - 14), OCRWord("العدد:", 0.9, w - 5, 14, w, h - 14)]
    return OCRLineResult("العدد: " + garbled, 0.6, (0, 0, w, h), words)


needs_model = pytest.mark.skipif(NASKH is None or numfix.LineRecognizer.get() is None,
                                 reason="خط النسخ أو نموذج قراءة الأرقام غير متوفر")


@needs_model
def test_number_with_letter_is_read_in_logical_order():
    # «٤٥/ت/٢٠٢٦» داخل سطر عربي يظهر مرئياً «٢٠٢٦/ت/٤٥»
    gray = _number_image("٢٠٢٦/ت/٤٥")
    text, conf = numfix.read_numeric(gray, numfix.LineRecognizer.get())
    assert text == "٤٥/ت/٢٠٢٦" and conf >= numfix.MIN_CONF
    line = _line(gray, "0)/ت/71١٠")
    assert numfix.fix_numbers(gray, [line]) == 1
    assert line.text == "٤٥/ت/٢٠٢٦ العدد:"


@pytest.mark.skipif(numfix.LineRecognizer.get() is None, reason="نموذج قراءة الأرقام غير متوفر")
def test_numeral_model_runs_without_fonts():
    """تشغيل النموذج فعلاً على كل نظام (لا يعتمد على خط): كشف انهيار المشغّل في ويندوز مبكراً."""
    rec = numfix.LineRecognizer.get()
    img = np.full((48, 200), 255, np.uint8)
    for x in range(20, 180, 30):
        img[10:38, x:x + 6] = 0
    text, conf = rec.recognize(img)
    assert isinstance(text, str) and 0.0 <= conf <= 1.0
    try:
        import onnxruntime  # noqa: F401
        assert rec.backend == "onnxruntime"
    except ImportError:
        assert rec.backend == "cv2.dnn"


def test_implausible_year_is_rejected():
    assert numfix._plausible_years("٤٥/ت/٢٠٢٦") and numfix._plausible_years("٢/٢/١٩٩٨")
    assert not numfix._plausible_years("٢/٢/٢٩٣٦")


@needs_model
def test_wrong_separator_count_keeps_original():
    gray = _number_image("٢٠٢٦/ت/٤٥")
    line = _line(gray, "0)/71١٠")          # Tesseract رأى شرطة واحدة؛ النموذج يرى اثنتين
    assert numfix.fix_numbers(gray, [line]) == 0 and "0)/71١٠" in line.text


def test_lookalike_latin_mapped_only_in_numeric_parts():
    assert numfix._digits_part("lo") == "١٥" and numfix._digits_part("٢٠l٦") == "٢٠١٦"
    assert numfix._digits_part("۲/") == "٢/" and numfix._digits_part("ت") == "ت"
    assert numfix._digits_part("ol rivan") == "ol rivan"
