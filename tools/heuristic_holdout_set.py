# -*- coding: utf-8 -*-
"""
مجموعة اختبار «محجوزة» (اصطناعية) لمستخرج القواعد: كُتبت بصيغ وتخطيطات مختلفة عن
tools/llm_eval_set.py قبل تشغيل المستخرج عليها، لقياس التعميم بدل الحفظ.
كل الجهات والأسماء خيالية.
"""

CASES = [
    {"id": "H01_ministry_raqm_kitab", "text": """بسم الله الرحمن الرحيم
وزارة الزراعة النموذجية
دائرة الثروة الحيوانية
رقم الكتاب: ح ث/ ٨٨١٢
تاريخ الكتاب: ٢٠٢٦/٣/١٥
إلى / السادة مديرية البيطرة في المحافظة المحترمون
الموضوع / حملة التلقيح الربيعية
تحية طيبة ...
يرجى اتخاذ ما يلزم لبدء حملة التلقيح الربيعية اعتباراً من ١/٤/٢٠٢٦ وإعلامنا بالنتائج.
مع التقدير
المدير العام
نسخة منه إلى / قسم التخطيط""",
     "truth": {"document_number": "ح ث/ ٨٨١٢", "document_date": "2026-03-15",
               "sender": "وزارة الزراعة النموذجية دائرة الثروة الحيوانية",
               "recipient": "مديرية البيطرة في المحافظة", "subject": "حملة التلقيح الربيعية",
               "document_kind": "official_letter", "priority": None, "attachments": None,
               "related_documents": []}},
    {"id": "H02_kitabkum_almuraqqam", "text": """شركة المياه النموذجية
المكتب التجاري
العدد: ت/ 5521
التاريخ: 9/7/2026
إلى/ شركة الإنشاءات الحديثة
م/ تمديد مدة العقد
إشارة إلى كتابكم المرقم 140 في 1/7/2026 بخصوص طلب تمديد مدة العقد، نود إعلامكم بالموافقة على التمديد لمدة (30) يوماً فقط.
مع التقدير""",
     "truth": {"document_number": "ت/ 5521", "document_date": "2026-07-09",
               "sender": "شركة المياه النموذجية المكتب التجاري",
               "recipient": "شركة الإنشاءات الحديثة", "subject": "تمديد مدة العقد",
               "document_kind": "official_letter", "priority": None, "attachments": None,
               "related_documents": ["140 في 1/7/2026"]}},
    {"id": "H03_urgent_line_after_header", "text": """مجلس محافظة النموذج
الدائرة القانونية
عاجل
العدد: ق/٧٠٩
التاريخ: ٢٢ / ٤ / ٢٠٢٦
إلى/ قسم العقود
م/ إعادة النظر في الدعوى
نطلب تزويدنا بكافة أوليات الدعوى المرقمة ٦٦/ب/٢٠٢٥ خلال يومين.
المستشار القانوني""",
     "truth": {"document_number": "ق/٧٠٩", "document_date": "2026-04-22",
               "sender": "مجلس محافظة النموذج الدائرة القانونية",
               "recipient": "قسم العقود", "subject": "إعادة النظر في الدعوى",
               "document_kind": "official_letter", "priority": "urgent", "attachments": None,
               "related_documents": []}},
    {"id": "H04_english_ref_no", "text": """GLOBAL SAMPLE BANK
Compliance Department
Ref. No.: CMP/2026/118
Date: 14/08/2026
To: Branch Managers
Subject: Updated KYC procedures
Dear Colleagues,
Please apply the updated KYC procedures attached to this letter starting from 1 September 2026.
Regards,
Head of Compliance
Enclosure: KYC procedures v3""",
     "truth": {"document_number": "CMP/2026/118", "document_date": "2026-08-14",
               "sender": "GLOBAL SAMPLE BANK Compliance Department",
               "recipient": "Branch Managers", "subject": "Updated KYC procedures",
               "document_kind": "official_letter", "priority": None,
               "attachments": "KYC procedures v3", "related_documents": []}},
    {"id": "H05_circular_title_line", "text": """وزارة الصحة النموذجية
دائرة الصحة العامة
تعميم
العدد: ص ع/ ٣٣١٠
التاريخ: ٥/٢/٢٠٢٦
إلى/ كافة المستشفيات والمراكز الصحية
م/ الإبلاغ عن حالات الحصبة
يرجى الإبلاغ الفوري عن أي حالة اشتباه بالحصبة إلى قسم السيطرة على الأمراض الانتقالية.
المدير العام""",
     "truth": {"document_number": "ص ع/ ٣٣١٠", "document_date": "2026-02-05",
               "sender": "وزارة الصحة النموذجية دائرة الصحة العامة",
               "recipient": "كافة المستشفيات والمراكز الصحية",
               "subject": "الإبلاغ عن حالات الحصبة", "document_kind": "circular",
               "priority": None, "attachments": None, "related_documents": []}},
    {"id": "H06_admin_order_istinadan", "text": """جامعة الشمال النموذجية
كلية العلوم
أمر جامعي إداري
العدد: ١٢٠٤
التاريخ: ٢٠٢٦/١٠/١
استناداً إلى الصلاحيات المخولة لنا، تقرر تشكيل لجنة امتحانية برئاسة الدكتور (حسين علي) وعضوية كل من ... .
عميد الكلية
نسخة منه إلى/ رئاسة القسم""",
     "truth": {"document_number": "١٢٠٤", "document_date": "2026-10-01",
               "sender": "جامعة الشمال النموذجية كلية العلوم",
               "recipient": None, "subject": None, "document_kind": "administrative_order",
               "priority": None, "attachments": None, "related_documents": []}},
    {"id": "H07_request_employee", "text": """إلى/ السيد مدير قسم الموارد البشرية المحترم
م/ طلب إجازة اعتيادية
أرجو الموافقة على منحي إجازة اعتيادية لمدة (٥) أيام اعتباراً من ٢٠٢٦/٩/٢٠ لظروف عائلية.
مع التقدير
الموظف
سعد كريم ناصر
التاريخ: ٢٠٢٦/٩/١٤""",
     "truth": {"document_number": None, "document_date": "2026-09-14",
               "sender": "سعد كريم ناصر", "recipient": "مدير قسم الموارد البشرية",
               "subject": "طلب إجازة اعتيادية", "document_kind": "request",
               "priority": None, "attachments": None, "related_documents": []}},
    {"id": "H08_confidential_english", "text": """CONFIDENTIAL
SAMPLE ENERGY COMPANY
Legal Affairs
Our Ref: LA/77/2026
Date: 2 March 2026
To: External Audit Firm
Subject: Request for audit working papers
With reference to your letter No. EA/55 dated 20 February 2026, we hereby request copies of the audit working papers.
General Counsel""",
     "truth": {"document_number": "LA/77/2026", "document_date": "2026-03-02",
               "sender": "SAMPLE ENERGY COMPANY Legal Affairs",
               "recipient": "External Audit Firm",
               "subject": "Request for audit working papers",
               "document_kind": "official_letter", "priority": "confidential",
               "attachments": None, "related_documents": ["EA/55"]}},
    {"id": "H09_memo_from_to_arabic", "text": """مذكرة
من / مدير الحسابات
إلى / المدير المفوض
التاريخ: 3/12/2026
الموضوع: صرف رواتب شهر كانون الأول
نود إعلامكم بأن رواتب الشهر الحالي جاهزة للصرف بعد توقيعكم على الكشوفات المرفقة.
المرفقات: كشوفات الرواتب""",
     "truth": {"document_number": None, "document_date": "2026-12-03",
               "sender": "مدير الحسابات", "recipient": "المدير المفوض",
               "subject": "صرف رواتب شهر كانون الأول", "document_kind": "internal_memo",
               "priority": None, "attachments": "كشوفات الرواتب", "related_documents": []}},
    {"id": "H10_notice_tabligh", "text": """محكمة البداءة النموذجية
تبليغ
العدد: ٤٥٠/ب/٢٠٢٦
التاريخ: ١١/٦/٢٠٢٦
إلى/ المدعى عليه (كريم جاسم)
تبلغ بالحضور أمام هذه المحكمة يوم ٢٥/٦/٢٠٢٦ الساعة التاسعة صباحاً للنظر في الدعوى المقامة ضدك.
القاضي""",
     "truth": {"document_number": "٤٥٠/ب/٢٠٢٦", "document_date": "2026-06-11",
               "sender": "محكمة البداءة النموذجية",
               "recipient": "المدعى عليه (كريم جاسم)", "subject": None,
               "document_kind": "notification", "priority": None, "attachments": None,
               "related_documents": []}},
    {"id": "H11_three_line_header_hijri", "text": """جمهورية النموذج
وزارة النقل النموذجية
الشركة العامة للنقل البري
قسم الحركة
الرقم: ن ب/ ٩٩٠٣
التاريخ: ١٦/١/٢٠٢٦ م
السيد مدير شركة الأمل للنقل المحترم
الموضوع: تجديد إجازة النقل
تحية طيبة،
بناءً على طلبكم المؤرخ في ٢/١/٢٠٢٦، تقرر تجديد إجازة النقل الخاصة بشركتكم لمدة سنة واحدة.
مع التقدير""",
     "truth": {"document_number": "ن ب/ ٩٩٠٣", "document_date": "2026-01-16",
               "sender": "وزارة النقل النموذجية الشركة العامة للنقل البري قسم الحركة",
               "recipient": "مدير شركة الأمل للنقل", "subject": "تجديد إجازة النقل",
               "document_kind": "official_letter", "priority": None, "attachments": None,
               "related_documents": []}},
    {"id": "H12_report_title_dated", "text": """تقرير الأداء الفصلي
قسم المبيعات
للفترة من ١/٧/٢٠٢٦ ولغاية ٣٠/٩/٢٠٢٦
حقق القسم مبيعات إجمالية بلغت (٤٥٠) مليون دينار بزيادة (١٢٪) عن الفصل السابق.
مدير قسم المبيعات""",
     "truth": {"document_number": None, "document_date": None, "sender": "قسم المبيعات",
               "recipient": None, "subject": "تقرير الأداء الفصلي", "document_kind": "report",
               "priority": None, "attachments": None, "related_documents": []}},
]
