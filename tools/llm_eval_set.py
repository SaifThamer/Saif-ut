# -*- coding: utf-8 -*-
"""
مجموعة تقييم **اصطناعية** لاستخراج الحقول (نصوص فقط، جهات وأرقام مختلقة).
تتعمد تنويع الصياغة عن أمثلة التعليمات حتى لا يُقاس النموذج على قالب واحد.
truth: القيم الصحيحة. document_date بصيغة ISO. None = غير موجود في النص.
"""

CASES = [
    {
        "id": "T01_letter_alraqam",
        "text": """جمهورية النموذج
هيئة النزاهة النموذجية
مكتب المفتش العام
الرقم: م ع/ 1187
التاريخ: ٣ / ١١ / ٢٠٢٦
السيد مدير عام دائرة العقود المحترم
الموضوع: تزويدنا بنسخ من عقود التوريد
تحية طيبة ..
لأغراض التدقيق نرجو تزويدنا بنسخ مصدقة من عقود التوريد المبرمة خلال عام ٢٠٢٥ والبالغ عددها (١٢) عقداً، خلال مدة لا تتجاوز عشرة أيام من تاريخه.
مع التقدير
المفتش العام""",
        "truth": {"document_number": "م ع/ 1187", "document_date": "2026-11-03",
                  "sender": "هيئة النزاهة النموذجية مكتب المفتش العام",
                  "recipient": "مدير عام دائرة العقود", "subject": "تزويدنا بنسخ من عقود التوريد",
                  "document_kind": "official_letter", "priority": None, "attachments": None,
                  "related_documents": []},
    },
    {
        "id": "T02_circular_many_dates",
        "text": """وزارة التعليم النموذجية
المديرية العامة للتربية
العدد: ٧٧٢١
التاريخ: ١٢ أيلول ٢٠٢٦
إلى/ كافة المدارس الابتدائية والمتوسطة
م/ تعميم
بالنظر لقرب بدء العام الدراسي في ١٥/٩/٢٠٢٦ تقرر ما يأتي:
١- يباشر الملاك التدريسي بتاريخ ١/٩/٢٠٢٦.
٢- تسلم قوائم الطلبة قبل ١٠/٩/٢٠٢٦.
يعمم للعمل بموجبه.
المدير العام""",
        "truth": {"document_number": "٧٧٢١", "document_date": "2026-09-12",
                  "sender": "وزارة التعليم النموذجية المديرية العامة للتربية",
                  "recipient": "كافة المدارس الابتدائية والمتوسطة", "subject": "تعميم",
                  "document_kind": "circular", "priority": None, "attachments": None,
                  "related_documents": []},
    },
    {
        "id": "T03_admin_order",
        "text": """شركة الكهرباء النموذجية العامة
قسم الموارد البشرية
أمر إداري
العدد: ق م ب/٤٥٦
التاريخ: ٢٠٢٦/٠٨/٠٤
استناداً إلى الصلاحيات المخولة لنا بموجب النظام الداخلي للشركة، وإشارة إلى كتاب قسم الصيانة ذي العدد ٩٩١ في ٢٠٢٦/٠٧/٢٨، تقرر ما يلي:
أولاً: تكليف المهندس (سامر خالد) بمهام مسؤول شعبة الصيانة الوقائية إضافة إلى واجباته.
ثانياً: ينفذ هذا الأمر اعتباراً من تاريخ صدوره.
مدير قسم الموارد البشرية
نسخة منه إلى/ قسم الصيانة / شعبة الحسابات""",
        "truth": {"document_number": "ق م ب/٤٥٦", "document_date": "2026-08-04",
                  "sender": "شركة الكهرباء النموذجية العامة قسم الموارد البشرية",
                  "recipient": None, "subject": None,
                  "document_kind": "administrative_order", "priority": None, "attachments": None,
                  "related_documents": ["٩٩١ في ٢٠٢٦/٠٧/٢٨"]},
    },
    {
        "id": "T04_memo_internal",
        "text": """مذكرة داخلية
من: شعبة تقنية المعلومات
إلى: مدير الدائرة
التاريخ: 21/10/2026
الموضوع: توقف منظومة البريد الإلكتروني
نود إعلامكم بأن منظومة البريد الإلكتروني ستتوقف يوم الجمعة لأغراض الصيانة من الساعة 8 صباحاً ولغاية 2 ظهراً.
مسؤول الشعبة""",
        "truth": {"document_number": None, "document_date": "2026-10-21",
                  "sender": "شعبة تقنية المعلومات", "recipient": "مدير الدائرة",
                  "subject": "توقف منظومة البريد الإلكتروني", "document_kind": "internal_memo",
                  "priority": None, "attachments": None, "related_documents": []},
    },
    {
        "id": "T05_report_no_number",
        "text": """تقرير لجنة جرد المخازن
السنة المالية 2025
قامت اللجنة المشكلة بموجب الأمر الإداري المرقم 233 في 5/1/2026 بجرد موجودات المخزن الرئيسي للفترة من 10/1/2026 ولغاية 25/1/2026، وتبين وجود نقص في (14) مادة تفاصيلها في الجدول المرفق.
توصي اللجنة بتشكيل لجنة تحقيقية.
رئيس اللجنة
المرفقات: جدول المواد الناقصة""",
        "truth": {"document_number": None, "document_date": None, "sender": "لجنة جرد المخازن",
                  "recipient": None, "subject": "تقرير لجنة جرد المخازن",
                  "document_kind": "report", "priority": None,
                  "attachments": "جدول المواد الناقصة",
                  "related_documents": ["233 في 5/1/2026"]},
    },
    {
        "id": "T06_request_citizen",
        "text": """إلى/ السيد مدير بلدية المدينة النموذجية المحترم
م/ طلب إجازة بناء
أنا المواطن (علي حسن جواد) أرجو التفضل بالموافقة على منحي إجازة بناء للقطعة المرقمة ٤٤٨/٣ مقاطعة ٧ وفق المخطط المرفق.
مع الشكر والتقدير
مقدم الطلب
علي حسن جواد
٢٠٢٦/٦/١٧
المرفقات: نسخة سند العقار، المخطط الهندسي""",
        "truth": {"document_number": None, "document_date": "2026-06-17",
                  "sender": "علي حسن جواد", "recipient": "مدير بلدية المدينة النموذجية",
                  "subject": "طلب إجازة بناء", "document_kind": "request", "priority": None,
                  "attachments": "نسخة سند العقار، المخطط الهندسي", "related_documents": []},
    },
    {
        "id": "T07_secret_urgent",
        "text": """سري وعاجل
وزارة الداخلية النموذجية
مديرية الأحوال المدنية
العدد: س/١٠٤
التاريخ: ٢٨/٢/٢٠٢٦
إلى/ مديرية الأمن العام
م/ تدقيق هويات
إشارة إلى كتابكم السري ذي العدد ٥٥٠ في ٢٠/٢/٢٠٢٦، نرفق لكم نتائج تدقيق الهويات المطلوبة.
المرفقات: قائمة نتائج التدقيق (ورقتان)
المدير""",
        "truth": {"document_number": "س/١٠٤", "document_date": "2026-02-28",
                  "sender": "وزارة الداخلية النموذجية مديرية الأحوال المدنية",
                  "recipient": "مديرية الأمن العام", "subject": "تدقيق هويات",
                  "document_kind": "official_letter", "priority": "urgent_confidential",
                  "attachments": "قائمة نتائج التدقيق (ورقتان)",
                  "related_documents": ["٥٥٠ في ٢٠/٢/٢٠٢٦"]},
    },
    {
        "id": "T08_notification",
        "text": """دائرة الضريبة النموذجية
قسم التحصيل
العدد: ض/٣٣٠١
التاريخ: ٤/٥/٢٠٢٦
إلى/ شركة النور للتجارة العامة
م/ إشعار
نشعركم بوجوب مراجعة هذه الدائرة خلال (١٥) يوماً من تاريخ تبلغكم بهذا الإشعار لتسديد المبالغ المترتبة بذمتكم والبالغة (٣,٢٠٠,٠٠٠) ديناراً، وبخلافه ستتخذ الإجراءات القانونية.
مدير القسم""",
        "truth": {"document_number": "ض/٣٣٠١", "document_date": "2026-05-04",
                  "sender": "دائرة الضريبة النموذجية قسم التحصيل",
                  "recipient": "شركة النور للتجارة العامة", "subject": "إشعار",
                  "document_kind": "notification", "priority": None, "attachments": None,
                  "related_documents": []},
    },
    {
        "id": "T09_english_our_ref",
        "text": """SAMPLE INTERNATIONAL HOSPITAL
Procurement Office
Our Ref: PO/HSP/2026-0391
Your Ref: SUP/88
Date: 30 June 2026
To: Medical Supplies Trading Co.
Subject: Delay in delivery of purchase order 7731
URGENT
We refer to your quotation dated 2 May 2026 and our purchase order 7731. The goods have not been delivered by the agreed date of 15 June 2026. Please confirm a new delivery date within three working days.
Head of Procurement""",
        "truth": {"document_number": "PO/HSP/2026-0391", "document_date": "2026-06-30",
                  "sender": "SAMPLE INTERNATIONAL HOSPITAL Procurement Office",
                  "recipient": "Medical Supplies Trading Co.",
                  "subject": "Delay in delivery of purchase order 7731",
                  "document_kind": "official_letter", "priority": "urgent", "attachments": None,
                  "related_documents": ["SUP/88", "purchase order 7731"]},
    },
    {
        "id": "T10_english_memo",
        "text": """INTERNAL MEMORANDUM
From: Finance Department
To: All Department Heads
Date: November 3, 2026
Subject: Submission of 2027 budget requests
Please submit your 2027 budget requests using the attached template no later than 20 November 2026.
Attachment: Budget request template""",
        "truth": {"document_number": None, "document_date": "2026-11-03",
                  "sender": "Finance Department", "recipient": "All Department Heads",
                  "subject": "Submission of 2027 budget requests", "document_kind": "internal_memo",
                  "priority": None, "attachments": "Budget request template",
                  "related_documents": []},
    },
    {
        "id": "T11_mixed_ref_after_body",
        "text": """جامعة النموذج التقنية
رئاسة الجامعة / قسم الشؤون العلمية
إلى/ عمادة كلية الهندسة
الموضوع: المشاركة في مؤتمر IEEE ICCE 2027
تحية طيبة،
وافقت رئاسة الجامعة على مشاركة الدكتورة (منى عادل) في مؤتمر IEEE ICCE 2027 المزمع عقده في كانون الثاني ٢٠٢٧، على نفقتها الخاصة.
للتفضل بالاطلاع.
العدد: ش ع/ ٢٢٩٠
التاريخ: ١٩ تشرين الثاني ٢٠٢٦""",
        "truth": {"document_number": "ش ع/ ٢٢٩٠", "document_date": "2026-11-19",
                  "sender": "جامعة النموذج التقنية رئاسة الجامعة قسم الشؤون العلمية",
                  "recipient": "عمادة كلية الهندسة",
                  "subject": "المشاركة في مؤتمر IEEE ICCE 2027",
                  "document_kind": "official_letter", "priority": None, "attachments": None,
                  "related_documents": []},
    },
    {
        "id": "T12_phone_and_law_numbers",
        "text": """محكمة الاستئناف النموذجية
رئاسة المحكمة
العدد: ٦١٢/ إدارية
التاريخ: ٧/١٢/٢٠٢٦
إلى/ نقابة المحامين النموذجية
م/ تحديد موعد
استناداً إلى المادة (٣٢) من قانون التنظيم القضائي رقم (١٦٠) لسنة ١٩٧٩، نعلمكم بتحديد يوم ١٤/١٢/٢٠٢٦ موعداً للاجتماع التنسيقي. للاستفسار الاتصال على الهاتف ٠٧٧٠١٢٣٤٥٦٧.
رئيس المحكمة""",
        "truth": {"document_number": "٦١٢/ إدارية", "document_date": "2026-12-07",
                  "sender": "محكمة الاستئناف النموذجية رئاسة المحكمة",
                  "recipient": "نقابة المحامين النموذجية", "subject": "تحديد موعد",
                  "document_kind": "official_letter", "priority": None, "attachments": None,
                  "related_documents": []},
    },
]
