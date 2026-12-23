# -*- coding: utf-8 -*-
import os
import shutil
import threading

import numpy as np
import pymupdf
import pytest
from PIL import Image

from archive_ai.ocr import OCREngine, OCRLineResult, OCRPageResult, TesseractEngine
from archive_ai.reader import ReaderError, ReaderOptions, count_pages, detect_file_type, read_document


class FakeEngine(OCREngine):
    """محرك وهمي لاختبار المسار دون الاعتماد على Tesseract."""
    name = "fake"

    def __init__(self, fail_on_call=None):
        self.calls = 0
        self.fail_on_call = fail_on_call

    def recognize(self, gray):
        self.calls += 1
        if self.calls == self.fail_on_call:
            raise RuntimeError("صفحة تالفة")
        return OCRPageResult([OCRLineResult(f"صفحة {self.calls}", 0.8, (0, 0, 1, 1))], 0.8)


def _img(path, n=1, fmt=None):
    frames = [Image.new("RGB", (400, 560), (255, 255, 255)) for _ in range(n)]
    frames[0].save(path, format=fmt, save_all=n > 1, append_images=frames[1:])


def test_detect_file_type_by_content(tmp_path):
    pdf = tmp_path / "a.jpg"          # امتداد مضلل: المحتوى PDF
    doc = pymupdf.open()
    doc.new_page()
    doc.save(str(pdf))
    assert detect_file_type(str(pdf)) == "pdf"
    bad = tmp_path / "x.pdf"
    bad.write_bytes(b"hello world")
    with pytest.raises(ReaderError):
        detect_file_type(str(bad))


def test_text_pdf_uses_text_layer_without_ocr(tmp_path):
    path = tmp_path / "t.pdf"
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 100), "Ref. No.: HR/2026/118 dated 12 April 2026 Subject: course nomination")
    doc.save(str(path))
    eng = FakeEngine()
    res = read_document(str(path), engine=eng)
    assert res.pages[0].method == "text_layer" and eng.calls == 0
    assert "HR/2026/118" in res.text and res.language == "en"


def test_force_ocr_mode(tmp_path):
    path = tmp_path / "t.pdf"
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 100), "Some selectable text that is long enough to pass")
    doc.save(str(path))
    res = read_document(str(path), engine=FakeEngine(), options=ReaderOptions(mode="force_ocr"))
    assert res.pages[0].method == "ocr"


def test_multipage_tiff_order_progress_and_page_failure(tmp_path):
    path = tmp_path / "m.tiff"
    _img(str(path), n=3, fmt="TIFF")
    assert count_pages(str(path)) == 3
    events = []
    res = read_document(str(path), engine=FakeEngine(fail_on_call=2),
                        options=ReaderOptions(header_pass=False, auto_rotate=False),
                        progress=lambda i, n, s: events.append((i, n, s)))
    assert [p.page_no for p in res.pages] == [1, 2, 3]
    assert [p.method for p in res.pages] == ["ocr", "failed", "ocr"]
    assert "صفحة تالفة" in res.pages[1].error
    assert res.pages[2].text == "صفحة 3"
    assert events[-1] == (3, 3, "done")


def test_cancel_stops_processing(tmp_path):
    path = tmp_path / "m.tiff"
    _img(str(path), n=3, fmt="TIFF")
    ev = threading.Event()

    def progress(i, n, stage):
        if i == 2:
            ev.set()

    res = read_document(str(path), engine=FakeEngine(), progress=progress, cancel_event=ev)
    assert res.cancelled and len(res.pages) < 3


def test_missing_file(tmp_path):
    with pytest.raises(ReaderError):
        read_document(str(tmp_path / "none.pdf"), engine=FakeEngine())


@pytest.mark.skipif(not shutil.which("tesseract"), reason="Tesseract غير مثبت")
def test_tesseract_reads_scanned_english(tmp_path):
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 100), "Ref. No.: HR/2026/118", fontsize=14)
    page.insert_text((72, 130), "Subject: Nomination of staff for training", fontsize=14)
    pix = page.get_pixmap(dpi=200)
    path = tmp_path / "scan.png"
    pix.save(str(path))
    res = read_document(str(path), engine=TesseractEngine(langs="eng"))
    assert res.pages[0].method == "ocr"
    assert "HR/2026/118" in res.text
    assert res.pages[0].ocr_confidence > 0.8
