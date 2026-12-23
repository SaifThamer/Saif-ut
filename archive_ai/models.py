# -*- coding: utf-8 -*-
"""نماذج البيانات (Pydantic) لنتائج القراءة."""

from typing import List, Literal, Optional, Tuple

from pydantic import BaseModel, Field

PageMethod = Literal["text_layer", "ocr", "failed"]


class TextLine(BaseModel):
    text: str
    # ثقة OCR الفعلية من المحرك (0..1). None للنص المستخرج من طبقة PDF مباشرة.
    confidence: Optional[float] = None
    bbox: Optional[Tuple[float, float, float, float]] = None  # x0,y0,x1,y1 بإحداثيات الصفحة/الصورة


class PageText(BaseModel):
    page_no: int                      # يبدأ من 1
    method: PageMethod
    text: str = ""
    lines: List[TextLine] = Field(default_factory=list)
    ocr_confidence: Optional[float] = None   # متوسط ثقة الكلمات (OCR فقط)
    language: Optional[str] = None
    deskew_angle: Optional[float] = None     # الزاوية المصححة بالدرجات
    ocr_engine: Optional[str] = None
    # أبعاد الإطار الذي تُقاس به bbox للأسطر: نقاط الصفحة (طبقة النص) أو بكسلات الصورة
    # بعد المعالجة (OCR). تُستخدم لتظليل مصدر الحقل على معاينة الصفحة (تقريبياً عند التدوير).
    frame_size: Optional[Tuple[float, float]] = None
    # تدوير الصفحة (باتجاه عقارب الساعة) قبل قراءتها: آلياً أو بطلب المستخدم. المعاينة تُدار به
    rotation: int = 0
    seconds: float = 0.0
    warnings: List[str] = Field(default_factory=list)
    error: Optional[str] = None


class DocumentText(BaseModel):
    source_path: str
    file_type: str                    # pdf | image
    page_count: int
    pages: List[PageText] = Field(default_factory=list)
    language: Optional[str] = None
    seconds: float = 0.0
    cancelled: bool = False

    @property
    def text(self):
        """النص الكامل مع فواصل صفحات واضحة يمكن للمستخرج الإشارة إليها."""
        parts = []
        for p in self.pages:
            parts.append(f"=== صفحة {p.page_no} ===\n{p.text}")
        return "\n\n".join(parts)

    @property
    def ocr_confidence(self):
        vals = [p.ocr_confidence for p in self.pages if p.ocr_confidence is not None]
        return sum(vals) / len(vals) if vals else None
