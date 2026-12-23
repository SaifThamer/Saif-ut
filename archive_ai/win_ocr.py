# -*- coding: utf-8 -*-
"""
محرك OCR المدمج في ويندوز 10/11 (Windows.Media.Ocr) — مجاني ومحلي بالكامل، لا يتصل بالإنترنت.

- يتطلب حزمة «التعرف الضوئي» للغة العربية في ويندوز (تأتي مع حزمة اللغة العربية، أو بأمر
  المسؤول: Add-WindowsCapability -Online -Name "Language.OCR~~~ar-SA~0.0.1.0").
- لا يعطي درجة ثقة لكل كلمة: ocr_confidence = None (لا نخترع رقماً).
- يعمل فقط على ويندوز؛ على غيره is_available() = False.
"""

import asyncio
import re
import sys

import cv2
import numpy as np

from .arabic import is_arabic_letter
from .ocr import OCREngine, OCRError, OCRLineResult, OCRPageResult, OCRWord, order_words

ARABIC_CAPABILITY = "Language.OCR~~~ar-SA~0.0.1.0"
INSTALL_HINT = ("لتفعيل قارئ ويندوز للعربية: الإعدادات ← الوقت واللغة ← اللغة ← إضافة «العربية» "
                "(مع ميزة التعرف الضوئي)، أو من PowerShell كمسؤول:\n"
                f'Add-WindowsCapability -Online -Name "{ARABIC_CAPABILITY}"')


def _winrt():
    from winrt.windows.globalization import Language
    from winrt.windows.graphics.imaging import BitmapPixelFormat, SoftwareBitmap
    from winrt.windows.media.ocr import OcrEngine
    return Language, BitmapPixelFormat, SoftwareBitmap, OcrEngine


def available_languages():
    """رموز لغات التعرف المثبتة في ويندوز (مثل ['ar-SA', 'en-US'])، أو [] إن لم يتوفر."""
    if sys.platform != "win32":
        return []
    try:
        _, _, _, OcrEngine = _winrt()
        return [l.language_tag for l in OcrEngine.available_recognizer_languages]
    except Exception:
        return []


class WindowsOcrEngine(OCREngine):
    name = "windows"

    def __init__(self, languages=("ar", "en")):
        self.languages = languages
        self._engines = None

    def _load(self):
        if self._engines is None:
            self._engines = {}
            if sys.platform != "win32":
                return self._engines
            try:
                Language, _, _, OcrEngine = _winrt()
            except Exception:
                return self._engines
            for code in self.languages:
                try:
                    lang = Language(code)
                    if OcrEngine.is_language_supported(lang):
                        eng = OcrEngine.try_create_from_language(lang)
                        if eng is not None:
                            self._engines[code] = eng
                except Exception:
                    continue
        return self._engines

    def is_available(self):
        """متاح فقط إذا كانت العربية مثبتة (البرنامج مصمم للكتب العربية)."""
        return "ar" in self._load()

    def version(self):
        langs = available_languages()
        return "Windows.Media.Ocr (" + ", ".join(langs) + ")" if langs else None

    def recognize(self, gray):
        engines = self._load()
        if "ar" not in engines:
            raise OCRError("قارئ ويندوز للعربية غير مثبت. " + INSTALL_HINT)
        res = self._run(engines["ar"], gray)
        # صفحة إنجليزية في الغالب: قارئ الإنجليزية أدق للحروف اللاتينية
        text = " ".join(l.text for l in res.lines)
        ar = sum(1 for c in text if is_arabic_letter(c))
        la = len(re.findall(r"[A-Za-z]", text))
        if "en" in engines and la > 3 * max(ar, 1):
            res = self._run(engines["en"], gray)
        return res

    @staticmethod
    def _run(engine, gray):
        _, BitmapPixelFormat, SoftwareBitmap, OcrEngine = _winrt()
        img = gray
        limit = int(OcrEngine.max_image_dimension)
        scale = 1.0
        if max(img.shape) > limit:
            scale = limit / max(img.shape)
            img = cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        bgra = np.ascontiguousarray(cv2.cvtColor(img, cv2.COLOR_GRAY2BGRA))
        h, w = bgra.shape[:2]
        try:
            bitmap = SoftwareBitmap.create_copy_from_buffer(bgra.tobytes(), BitmapPixelFormat.BGRA8,
                                                            w, h)

            async def go():
                return await engine.recognize_async(bitmap)
            result = asyncio.run(go())
        except Exception as e:
            raise OCRError(f"فشل قارئ ويندوز: {e}")
        lines = []
        for line in result.lines:
            words = []
            for wd in line.words:
                r = wd.bounding_rect
                words.append(OCRWord(wd.text, None, r.x / scale, r.y / scale,
                                     (r.x + r.width) / scale, (r.y + r.height) / scale))
            if not words:
                continue
            ordered = order_words(words)
            bbox = (min(x.x0 for x in words), min(x.y0 for x in words),
                    max(x.x1 for x in words), max(x.y1 for x in words))
            lines.append(OCRLineResult(" ".join(x.text for x in ordered), None, bbox, ordered))
        lines.sort(key=lambda l: (round(l.bbox[1] / 12), -l.bbox[2]))
        return OCRPageResult(lines=lines, mean_conf=None)
