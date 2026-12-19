# -*- coding: utf-8 -*-
import pytest

from archive_ai.ocr import OCRWord, TesseractEngine, order_words


def _w(text, x0, x1):
    return OCRWord(text, 0.9, x0, 0, x1, 10)


def test_order_words_rtl_with_latin_run():
    # مرئياً (يسار→يمين): Oracle Database عقد تجديد
    words = [_w("Database", 120, 200), _w("Oracle", 50, 110), _w("عقد", 210, 250),
             _w("تجديد", 260, 320)]
    assert [w.text for w in order_words(words)] == ["تجديد", "عقد", "Oracle", "Database"]


def test_order_words_ltr():
    words = [_w("World", 60, 100), _w("Hello", 0, 50)]
    assert [w.text for w in order_words(words)] == ["Hello", "World"]


def test_parse_tsv_groups_lines_and_confidence():
    tsv = ("level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n"
           "5\t1\t1\t1\t1\t1\t300\t10\t50\t20\t90\tالعدد\n"
           "5\t1\t1\t1\t1\t2\t200\t10\t60\t20\t70\t45/ب\n"
           "5\t1\t1\t1\t2\t1\t10\t50\t80\t20\t-1\t\n"
           "5\t1\t1\t1\t2\t2\t10\t50\t80\t20\t95\tMinistry\n")
    page = TesseractEngine._parse_tsv(tsv)
    assert [l.text for l in page.lines] == ["العدد 45/ب", "Ministry"]
    assert 0.7 < page.mean_conf < 0.95


def test_missing_tesseract_raises():
    from archive_ai.ocr import OCRError
    import numpy as np
    eng = TesseractEngine(tesseract_cmd="/nonexistent/tesseract")
    with pytest.raises(OCRError):
        eng.recognize(np.full((10, 10), 255, np.uint8))
