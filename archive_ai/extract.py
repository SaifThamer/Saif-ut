# -*- coding: utf-8 -*-
"""
محرك الاستخراج: نص المستند → حقول الأرشفة عبر نموذج لغوي محلي.

يقتصر هنا (المرحلة 3) على: بناء التعليمات، الاستدعاء بمخرجات مقيدة بالمخطط، والتحقق من
مطابقة المخطط. التحقق من صحة القيم ومصدرها وكشف التكرار في Validation Engine (المرحلة 4).
"""

import json
from dataclasses import dataclass, field
from typing import List, Optional

from pydantic import ValidationError

from .arabic import clean_text, normalize_for_search
from .llm import LLMError, OllamaClient
from .schema import LLMExtraction

SYSTEM_PROMPT = """أنت أداة استخراج بيانات من الكتب والمراسلات الرسمية (عربية أو إنجليزية أو مختلطة).
أعد JSON مطابقاً للمخطط فقط.

قواعد صارمة:
1. لا تخترع أي معلومة. إذا لم تظهر المعلومة صراحة في النص فضع null (أو قائمة فارغة).
2. انسخ الأرقام والتواريخ حرفياً كما وردت (لا تحوّل الأرقام الهندية ١٢٣ إلى 123 ولا العكس، ولا تغيّر صيغة التاريخ).
3. document_number هو رقم هذا الكتاب نفسه (عادة في الترويسة بجانب «العدد» أو «الرقم» أو «Ref. No.»).
   لا تضع رقم كتاب مشار إليه في المتن (مثل «إشارة إلى كتابكم المرقم...») ولا أي رقم آخر (مبالغ، هواتف، مواد قانونية).
4. document_date هو تاريخ هذا الكتاب (عادة في الترويسة بجانب «التاريخ» أو «Date»)، وليس تواريخ الأحداث أو الكتب المشار إليها.
5. sender: الجهة التي أصدرت الكتاب (من الترويسة أو التوقيع)، مع الوحدة الفرعية إن وُجدت.
   recipient: الجهة الموجّه إليها الكتاب (بعد «إلى» أو «السيد» أو «To»). لا تخلط بينهما، ولا تضع جهات «نسخة منه إلى» في recipient.
6. subject: الموضوع بعد «م/» أو «الموضوع:» أو «Subject:» دون هذه البادئة.
7. related_documents: الكتب المشار إليها في المتن، برقمها وتاريخها كما وردا.
8. priority: فقط إذا ورد صراحة (عاجل، فوري، سري، سري للغاية، شخصي، Urgent, Confidential)؛ وإلا null.
9. document_kind: official_letter للكتاب الرسمي العادي بين جهتين، circular للتعميم الموجّه لعدة جهات،
   administrative_order للأمر الإداري، internal_memo للمذكرة الداخلية، report للتقرير، request لطلب مقدَّم من شخص أو جهة،
   notification للإشعار أو التبليغ، other لغير ذلك.
10. summary: جملة أو جملتان بلغة الكتاب تلخص المطلوب، دون إضافة معلومات غير موجودة.
11. النص قد يحتوي أخطاء قراءة ضوئية (OCR)؛ انسخ ما تراه ولا تصحّح الأرقام بالتخمين."""


@dataclass
class ExtractionOutcome:
    data: Optional[LLMExtraction]
    model: str
    seconds: float
    prompt_tokens: int = 0
    output_tokens: int = 0
    truncated: bool = False
    error: Optional[str] = None
    raw: str = ""
    warnings: List[str] = field(default_factory=list)


def build_user_message(text, max_chars=9000):
    text = clean_text(text)
    truncated = len(text) > max_chars
    if truncated:
        # الترويسة (الرقم، التاريخ، الجهات) في البداية عادة؛ نحتفظ بالبداية وجزء من النهاية (التوقيع)
        text = text[: max_chars - 1500] + "\n[...تم اختصار جزء من النص...]\n" + text[-1500:]
    return f"نص المستند:\n<<<\n{text}\n>>>", truncated


def extract_fields(text, model, client=None, num_ctx=8192):
    client = client or OllamaClient()
    user, truncated = build_user_message(text)
    schema = LLMExtraction.model_json_schema()
    try:
        res = client.chat_json(model, SYSTEM_PROMPT, user, schema, num_ctx=num_ctx)
    except LLMError as e:
        return ExtractionOutcome(None, model, 0.0, error=str(e))
    out = ExtractionOutcome(None, model, res.seconds, res.prompt_tokens, res.output_tokens,
                            truncated, raw=res.content)
    if truncated:
        out.warnings.append("النص طويل؛ أُرسل جزء منه فقط إلى النموذج")
    try:
        data = LLMExtraction.model_validate(json.loads(res.content))
    except (json.JSONDecodeError, ValidationError) as e:
        out.error = f"مخرج النموذج لا يطابق المخطط: {str(e)[:200]}"
        return out
    # تنظيف: نص فارغ → null
    for name in ("document_number", "document_date", "sender", "recipient", "subject",
                 "summary", "department", "attachments"):
        v = getattr(data, name)
        if v is not None and not clean_text(v).strip(" -/:"):
            setattr(data, name, None)
    data.related_documents = [r for r in data.related_documents if clean_text(r)]
    out.data = data
    return out


def resolve_direction(kind, sender, recipient, own_org_names):
    """
    وارد/صادر يُحسب بالكود: يعتمد على من نحن (own_org_names من الإعدادات).
    يرجع incoming_letter / outgoing_letter / نوع الوثيقة كما هو / official_letter عند الالتباس.
    """
    if kind != "official_letter" or not own_org_names:
        return kind

    def mentions(field_value):
        if not field_value:
            return False
        f = normalize_for_search(field_value)
        return any(normalize_for_search(n) in f for n in own_org_names if n.strip())

    s, r = mentions(sender), mentions(recipient)
    if s and not r:
        return "outgoing_letter"
    if r and not s:
        return "incoming_letter"
    return "official_letter"
