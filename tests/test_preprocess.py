# -*- coding: utf-8 -*-
import numpy as np
import pymupdf
import pytest

from archive_ai.preprocess import PreprocessOptions, estimate_skew, preprocess, rotate, to_gray


def _text_image():
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    for i in range(30):
        page.insert_text((60, 80 + i * 22), "The quick brown fox jumps over the lazy dog 12345",
                         fontsize=13)
    pix = page.get_pixmap(dpi=150, colorspace=pymupdf.csGRAY)
    return np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width).copy()


@pytest.mark.parametrize("angle", [-4.0, -1.5, 2.5, 6.0])
def test_deskew_recovers_rotation(angle):
    img = rotate(_text_image(), angle)
    assert estimate_skew(img) == pytest.approx(-angle, abs=0.3)


def test_color_dropout_lightens_red_keeps_black():
    rgb = np.zeros((2, 2, 3), np.uint8)
    rgb[0, 0] = (200, 30, 40)    # ختم أحمر
    rgb[0, 1] = (20, 20, 20)     # حبر أسود
    g = to_gray(rgb, color_dropout=True)
    assert g[0, 0] >= 200 and g[0, 1] <= 30


def test_preprocess_upscales_small_images():
    small = np.full((500, 350, 3), 255, np.uint8)
    out, _ = preprocess(small, PreprocessOptions(deskew=False))
    assert max(out.shape) >= 1400
