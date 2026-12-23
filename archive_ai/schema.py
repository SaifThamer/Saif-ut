# -*- coding: utf-8 -*-
"""
مخطط الاستخراج.

- LLMExtraction: ما يملؤه النموذج اللغوي فقط (يُرسل JSON Schema الخاص به إلى Ollama كـ format).
  القيم تُنسخ كما وردت؛ التحويل والتحقق يتمان بالكود.
- الحقول التي لا يحددها النموذج: archive_id (قاعدة البيانات)، registration_date (المستخدم/اليوم)،
  language (كشف آلي)، original_file، extracted_text، review_status، واتجاه الكتاب (وارد/صادر)
  الذي يُحسب من «اسم جهتنا» في الإعدادات.
"""

from enum import Enum
from typing import List, Optional

from pydantic import BaseModel, Field


class DocumentKind(str, Enum):
    official_letter = "official_letter"          # كتاب رسمي (يُحدَّد وارد/صادر بالكود)
    circular = "circular"                        # تعميم
    administrative_order = "administrative_order"  # أمر إداري
    internal_memo = "internal_memo"              # مذكرة داخلية
    report = "report"                            # تقرير
    request = "request"                          # طلب
    notification = "notification"                # إشعار / تبليغ
    other = "other"


class Priority(str, Enum):
    normal = "normal"
    urgent = "urgent"
    confidential = "confidential"
    urgent_confidential = "urgent_confidential"


KIND_LABELS_AR = {
    "incoming_letter": "كتاب وارد", "outgoing_letter": "كتاب صادر",
    "official_letter": "مراسلات رسمية", "circular": "تعميم",
    "administrative_order": "أمر إداري", "internal_memo": "مذكرة داخلية", "report": "تقرير",
    "request": "طلب", "notification": "إشعار", "other": "أخرى",
}
PRIORITY_LABELS_AR = {"normal": "عادي", "urgent": "عاجل", "confidential": "سري",
                      "urgent_confidential": "سري وعاجل"}


class LLMExtraction(BaseModel):
    # كل الحقول «مطلوبة» في المخطط (حتى القابلة لـ null): بدون ذلك يُسقط النموذج المفاتيح
    # بدل أن يقرر قيمتها، فتظهر null لحقول موجودة بوضوح في النص (قيس في المرحلة 3).
    document_number: Optional[str] = Field(
        ..., description="رقم الكتاب نفسه كما ورد حرفياً (بجانب العدد/الرقم/Ref. No.)، وليس أرقام الكتب المشار إليها")
    document_date: Optional[str] = Field(
        ..., description="تاريخ الكتاب نفسه كما ورد حرفياً (بجانب التاريخ/Date في الترويسة)")
    sender: Optional[str] = Field(
        ..., description="الجهة المرسلة/المصدرة للكتاب كما وردت")
    recipient: Optional[str] = Field(
        ..., description="الجهة الموجّه إليها الكتاب (بعد إلى/To)")
    subject: Optional[str] = Field(
        ..., description="موضوع الكتاب (بعد م/ أو الموضوع/Subject)")
    summary: str = Field(description="ملخص من جملة أو جملتين بلغة الكتاب")
    document_kind: DocumentKind = Field(description="شكل الوثيقة")
    priority: Optional[Priority] = Field(
        ..., description="فقط إذا ورد صراحة: عاجل/فوري/سري/شخصي؛ وإلا null")
    department: Optional[str] = Field(
        ..., description="القسم/الشعبة المعنية بالتنفيذ إن ذُكرت صراحة")
    attachments: Optional[str] = Field(
        ..., description="المرفقات كما وردت، أو null")
    related_documents: List[str] = Field(
        ..., description="الكتب المشار إليها: رقمها وتاريخها كما وردا")
