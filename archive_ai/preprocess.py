# -*- coding: utf-8 -*-
"""تحسين صورة الصفحة قبل OCR (OpenCV): تدرج رمادي، تكبير، تباين، إزالة ضوضاء، تصحيح الميلان."""

from dataclasses import dataclass

import cv2
import numpy as np


@dataclass
class PreprocessOptions:
    target_long_side: int = 3300     # ≈ A4 عند 280–300 نقطة/بوصة
    max_upscale: float = 3.0
    color_dropout: bool = False      # تفتيح الأختام الملونة؛ معطّل: لم يحسّن النتائج في القياس (المرحلة 2)
    denoise: bool = True
    clahe: bool = True
    deskew: bool = True
    max_skew_deg: float = 15.0
    binarize: bool = False           # Tesseract يجري Otsu داخلياً؛ متاح للتجربة
    # تسوية الإضاءة: قسمة الصورة على خلفيتها المقدّرة. تزيل الظل الرمادي المتدرج للنسخ المصورة
    # (الذي كان يجعل Tesseract يتجاهل ترويسة الكتاب بالكامل) والعلامات المائية الفاتحة.
    normalize_background: bool = True
    bg_kernel: int = 41              # عند ~3300 بكسل للضلع الطويل؛ يُقاس نسبياً


def to_gray(rgb, color_dropout=True):
    """
    color_dropout: أخذ أعلى قناة لكل بكسل. الأسود يبقى أسود (كل القنوات منخفضة)،
    بينما الأحمر/الأزرق المشبع (أختام، تواقيع) يصبح فاتحاً فلا يشوّش على النص.
    """
    if rgb.ndim == 2:
        return rgb
    if color_dropout:
        return rgb.max(axis=2).astype(np.uint8)
    return cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)


def estimate_skew(gray, max_deg=15.0):
    """تقدير زاوية الميلان بتحليل الإسقاط الأفقي (يصلح للنصوص العربية واللاتينية)."""
    h, w = gray.shape
    scale = 1000.0 / max(h, w)
    small = cv2.resize(gray, (max(1, int(w * scale)), max(1, int(h * scale))),
                       interpolation=cv2.INTER_AREA) if scale < 1 else gray
    _, bw = cv2.threshold(small, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    if bw.mean() < 1.0:  # صفحة شبه فارغة
        return 0.0
    center = (bw.shape[1] / 2, bw.shape[0] / 2)

    def score(angle):
        m = cv2.getRotationMatrix2D(center, angle, 1.0)
        rot = cv2.warpAffine(bw, m, (bw.shape[1], bw.shape[0]), flags=cv2.INTER_NEAREST)
        profile = rot.sum(axis=1, dtype=np.float64)
        return float(np.var(np.diff(profile)))

    coarse = np.arange(-max_deg, max_deg + 0.01, 1.0)
    best = max(coarse, key=score)
    fine = np.arange(best - 1.0, best + 1.01, 0.1)
    best = max(fine, key=score)
    return float(round(best, 2))


def rotate(gray, angle):
    if abs(angle) < 0.05:
        return gray
    h, w = gray.shape
    m = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    cos, sin = abs(m[0, 0]), abs(m[0, 1])
    nw, nh = int(h * sin + w * cos), int(h * cos + w * sin)
    m[0, 2] += nw / 2 - w / 2
    m[1, 2] += nh / 2 - h / 2
    return cv2.warpAffine(gray, m, (nw, nh), flags=cv2.INTER_CUBIC,
                          borderMode=cv2.BORDER_CONSTANT, borderValue=255)


def normalize_background(gray, kernel=41):
    k = max(15, int(kernel * max(gray.shape) / 3300) | 1)
    bg = cv2.morphologyEx(gray, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
    bg = cv2.GaussianBlur(bg, (0, 0), 5)
    return cv2.divide(gray, bg, scale=255)


def preprocess(rgb, opts=None):
    """يرجع (الصورة الرمادية المحسّنة، زاوية الميلان المصححة بالدرجات)."""
    opts = opts or PreprocessOptions()
    gray = to_gray(rgb, opts.color_dropout)

    long_side = max(gray.shape)
    if long_side < opts.target_long_side:
        f = min(opts.target_long_side / long_side, opts.max_upscale)
        if f > 1.1:
            gray = cv2.resize(gray, None, fx=f, fy=f, interpolation=cv2.INTER_CUBIC)

    if opts.denoise:
        gray = cv2.medianBlur(gray, 3)
    if opts.clahe:
        gray = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(gray)
    if opts.normalize_background:
        gray = normalize_background(gray, opts.bg_kernel)

    angle = 0.0
    if opts.deskew:
        angle = estimate_skew(gray, opts.max_skew_deg)
        gray = rotate(gray, angle)

    if opts.binarize:
        gray = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                                     cv2.THRESH_BINARY, 41, 15)
    return gray, angle
