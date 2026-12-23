# -*- coding: utf-8 -*-
"""
توليد عينات اختبار **اصطناعية** (ليست وثائق حقيقية) مع القيم الصحيحة لكل عينة.

كل الجهات والأسماء والأرقام مُختلقة، وكل صفحة تحمل عبارة «عينة اصطناعية للاختبار».
الاستخدام:
    python tools/make_synthetic_samples.py OUTPUT_DIR
ينتج ملفات العينات + ground_truth.json
"""

import json
import os
import sys

import cv2
import numpy as np
import pymupdf
from PIL import Image, ImageDraw, ImageFont

FONT_DIRS = {
    "naskh": ("/usr/share/fonts/truetype/noto", "NotoNaskhArabic-Regular.ttf",
              "NotoNaskhArabic-Bold.ttf"),
    "amiri": ("/usr/share/fonts/opentype/fonts-hosny-amiri", "Amiri-Regular.ttf",
              "Amiri-Bold.ttf"),
}
MARK = "عينة اصطناعية للاختبار - SYNTHETIC TEST SAMPLE"

# ---------------------------------------------------------------- المحتوى
LETTERS = {
    "ar_main": {
        "dir": "rtl",
        "header_right": ["جمهورية النموذج", "وزارة التخطيط النموذجية", "دائرة الشؤون الإدارية"],
        "header_left": ["العدد: ٤٥/ت/٢٠٢٦", "التاريخ: ١٥/٣/٢٠٢٦"],
        "body": [
            "إلى/ مديرية الحسابات العامة",
            "م/ طلب تخصيص مبلغ لصيانة المباني",
            "تحية طيبة..",
            "إشارة إلى كتابكم المرقم ٣٣٠/ح في ٢/٢/٢٠٢٦، نرجو التفضل بالموافقة على تخصيص "
            "مبلغ قدره (250,000,000) دينار لصيانة مباني الدائرة وفق الكشف المرفق، "
            "علماً أن الأعمال ستنفذ خلال مدة أقصاها تسعون يوماً.",
            "للتفضل بالاطلاع والموافقة.. مع التقدير.",
            "المرفقات: كشف الكميات (٣ أوراق) - جدول زمني",
            "المدير العام",
            "نسخة منه إلى/ قسم التدقيق الداخلي",
        ],
        "fields": {
            "document_number": "٤٥/ت/٢٠٢٦", "document_date": "2026-03-15",
            "sender": "وزارة التخطيط النموذجية - دائرة الشؤون الإدارية",
            "recipient": "مديرية الحسابات العامة",
            "subject": "طلب تخصيص مبلغ لصيانة المباني",
            "attachments": "كشف الكميات (٣ أوراق) - جدول زمني",
            "related_document": "٣٣٠/ح في ٢/٢/٢٠٢٦", "language": "ar",
            "document_kind": "official_letter", "priority": None,
        },
        "key_tokens": ["٤٥/ت/٢٠٢٦", "١٥/٣/٢٠٢٦", "٣٣٠/ح", "250,000,000",
                       "مديرية الحسابات العامة", "طلب تخصيص مبلغ لصيانة المباني"],
    },
    "en_main": {
        "dir": "ltr",
        "header_right": ["Ref. No.: HR/2026/118", "Date: 12 April 2026"],
        "header_left": ["Republic of Sample", "Ministry of Sample Planning",
                        "Human Resources Department"],
        "body": [
            "To: Directorate of Training",
            "Subject: Nomination of staff for the data management course",
            "With reference to your letter No. TR/77 dated 1 March 2026, we are pleased "
            "to nominate the employees listed in the attached table for the data "
            "management course scheduled to start on 4 May 2026.",
            "Attachments: list of nominees (1 page)",
            "Director General",
        ],
        "fields": {
            "document_number": "HR/2026/118", "document_date": "2026-04-12",
            "sender": "Ministry of Sample Planning - Human Resources Department",
            "recipient": "Directorate of Training",
            "subject": "Nomination of staff for the data management course",
            "attachments": "list of nominees (1 page)",
            "related_document": "TR/77 dated 1 March 2026", "language": "en",
            "document_kind": "official_letter", "priority": None,
        },
        "key_tokens": ["HR/2026/118", "12 April 2026", "TR/77", "4 May 2026",
                       "Directorate of Training"],
    },
    "mixed": {
        "dir": "rtl",
        "header_right": ["وزارة الاتصالات النموذجية", "قسم تقنية المعلومات"],
        "header_left": ["العدد: IT/912", "التاريخ: 2026/05/20"],
        "body": [
            "إلى/ شركة الحلول الرقمية المحدودة",
            "م/ تجديد عقد خدمة Microsoft 365 و Oracle Database",
            "نود إعلامكم بالموافقة على تجديد العقد رقم CNT-2025-044 لمدة سنة واحدة "
            "اعتباراً من 2026/06/01، على أن يشمل الدعم الفني (Technical Support) "
            "على مدار الساعة.",
            "مع التقدير.",
            "رئيس القسم",
        ],
        "fields": {
            "document_number": "IT/912", "document_date": "2026-05-20",
            "sender": "وزارة الاتصالات النموذجية - قسم تقنية المعلومات",
            "recipient": "شركة الحلول الرقمية المحدودة",
            "subject": "تجديد عقد خدمة Microsoft 365 و Oracle Database",
            "attachments": None, "related_document": "CNT-2025-044", "language": "mixed",
            "document_kind": "official_letter", "priority": None,
        },
        "key_tokens": ["IT/912", "2026/05/20", "CNT-2025-044", "Microsoft 365",
                       "Oracle Database", "2026/06/01"],
    },
    "no_number": {
        "dir": "rtl",
        "header_right": ["هيئة الإحصاء النموذجية", "شعبة المتابعة"],
        "header_left": ["التاريخ: ٧/٧/٢٠٢٦"],
        "body": [
            "إلى/ جميع الأقسام",
            "م/ تعميم بشأن موعد الاجتماع الدوري",
            "تقرر عقد الاجتماع الدوري يوم ٢٠/٧/٢٠٢٦ بدلاً من الموعد السابق المحدد في "
            "١٠/٧/٢٠٢٦ وذلك في قاعة الاجتماعات الرئيسية، ويرجى تزويدنا بالتقارير "
            "الشهرية قبل ١٨/٧/٢٠٢٦.",
            "للعلم والعمل بموجبه.",
            "مسؤول الشعبة",
        ],
        "fields": {
            "document_number": None, "document_date": "2026-07-07",
            "sender": "هيئة الإحصاء النموذجية - شعبة المتابعة",
            "recipient": "جميع الأقسام", "subject": "تعميم بشأن موعد الاجتماع الدوري",
            "attachments": None, "related_document": None, "language": "ar",
            "document_kind": "circular", "priority": None,
        },
        "key_tokens": ["٧/٧/٢٠٢٦", "٢٠/٧/٢٠٢٦", "١٠/٧/٢٠٢٦", "١٨/٧/٢٠٢٦", "جميع الأقسام"],
    },
    "page2": {
        "dir": "rtl", "header_right": [], "header_left": ["الصفحة ٢"],
        "body": [
            "تابع الكتاب المرقم ٤٥/ت/٢٠٢٦",
            "ثانياً: تلتزم الجهة المنفذة بتقديم تقرير أسبوعي عن نسب الإنجاز، "
            "وفي حال التأخير تفرض غرامة قدرها (500,000) دينار عن كل يوم تأخير.",
            "ثالثاً: تشكل لجنة استلام من ثلاثة أعضاء برئاسة معاون المدير العام.",
        ],
        "fields": {}, "key_tokens": ["٤٥/ت/٢٠٢٦", "500,000"],
    },
    "page3": {
        "dir": "rtl", "header_right": [], "header_left": ["الصفحة ٣"],
        "body": [
            "كشف المرفقات",
            "١- كشف الكميات التفصيلي",
            "٢- الجدول الزمني للتنفيذ",
            "٣- صور المباني المشمولة بالصيانة",
        ],
        "fields": {}, "key_tokens": ["كشف المرفقات", "الجدول الزمني للتنفيذ"],
    },
}


# ---------------------------------------------------------------- رسم PDF نصي
def _html_lines(lines, direction, size, bold=False):
    align = "left" if direction == "rtl" else "left"   # MuPDF يعكس المحاذاة مع dir=rtl
    weight = "bold" if bold else "normal"
    ps = "".join(f'<p style="margin:0 0 6px 0">{_esc(l)}</p>' for l in lines)
    return (f'<div dir="{direction}" style="font-family:F;font-size:{size}px;'
            f'text-align:{align};font-weight:{weight}">{ps}</div>')


def _esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def add_letter_page(doc, letter, font="naskh"):
    fdir, reg, bold = FONT_DIRS[font]
    css = ("@font-face{font-family:F;src:url(%s);}"
           "@font-face{font-family:F;src:url(%s);font-weight:bold;}" % (reg, bold))
    arch = pymupdf.Archive(fdir)
    d = letter["dir"]
    page = doc.new_page(width=595, height=842)
    if letter["header_right"]:
        page.insert_htmlbox(pymupdf.Rect(330, 40, 555, 130),
                            _html_lines(letter["header_right"], d, 13, True), css=css, archive=arch)
    if letter["header_left"]:
        page.insert_htmlbox(pymupdf.Rect(40, 40, 260, 130),
                            _html_lines(letter["header_left"], d, 12), css=css, archive=arch)
    page.draw_line((40, 140), (555, 140), width=0.8)
    page.insert_htmlbox(pymupdf.Rect(50, 155, 545, 760), _html_lines(letter["body"], d, 13),
                        css=css, archive=arch)
    page.insert_htmlbox(pymupdf.Rect(40, 795, 555, 830),
                        _html_lines([MARK], "rtl", 8), css=css, archive=arch)
    return page


def text_pdf(path, letters, font="naskh"):
    doc = pymupdf.open()
    for lt in letters:
        add_letter_page(doc, lt, font)
    doc.save(path)
    doc.close()


# ---------------------------------------------------------------- محاكاة المسح الضوئي
def _font(size):
    return ImageFont.truetype(os.path.join(FONT_DIRS["naskh"][0], FONT_DIRS["naskh"][2]), size)


def _stamp(img, cx, cy, r, rng):
    """ختم دائري أحمر شبه شفاف بنص عربي."""
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    dr = ImageDraw.Draw(layer)
    col = (200, 30, 40, 150)
    dr.ellipse([cx - r, cy - r, cx + r, cy + r], outline=col, width=max(3, r // 25))
    dr.ellipse([cx - r * 0.8, cy - r * 0.8, cx + r * 0.8, cy + r * 0.8], outline=col,
               width=max(2, r // 40))
    dr.text((cx, cy), "ختم اصطناعي", font=_font(int(r * 0.28)), fill=col, anchor="mm",
            direction="rtl", features=["-liga"] if False else None)
    layer = layer.rotate(rng.uniform(-25, 25), center=(cx, cy))
    return Image.alpha_composite(img.convert("RGBA"), layer).convert("RGB")


def _signature(img, x, y, w, rng):
    arr = np.array(img)
    pts = []
    for _ in range(5):
        t = np.linspace(0, 1, 60)
        p0, p1, p2, p3 = (np.array([x + rng.uniform(0, w), y + rng.uniform(-w * .15, w * .15)])
                          for _ in range(4))
        curve = ((1 - t) ** 3)[:, None] * p0 + (3 * (1 - t) ** 2 * t)[:, None] * p1 \
            + (3 * (1 - t) * t ** 2)[:, None] * p2 + (t ** 3)[:, None] * p3
        pts.append(curve.astype(np.int32))
    for c in pts:
        cv2.polylines(arr, [c], False, (20, 40, 160), thickness=max(2, w // 120),
                      lineType=cv2.LINE_AA)
    return Image.fromarray(arr)


def scan_page(page, dpi, skew, noise, blur, jpeg_q, rng, stamp=True, tint=(250, 246, 236)):
    pix = page.get_pixmap(dpi=dpi, colorspace=pymupdf.csRGB, alpha=False)
    img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    s = dpi / 72.0
    if stamp:
        img = _signature(img, int(80 * s), int(560 * s), int(140 * s), rng)
        img = _stamp(img, int(150 * s), int(600 * s), int(55 * s), rng)
    arr = np.array(img).astype(np.float32)
    arr = arr / 255.0 * np.array(tint, dtype=np.float32)          # لون الورق
    arr += rng.normal(0, noise, arr.shape)
    arr = np.clip(arr, 0, 255).astype(np.uint8)
    if blur:
        arr = cv2.GaussianBlur(arr, (0, 0), blur)
    h, w = arr.shape[:2]
    m = cv2.getRotationMatrix2D((w / 2, h / 2), skew, 1.0)
    arr = cv2.warpAffine(arr, m, (w, h), borderMode=cv2.BORDER_CONSTANT,
                         borderValue=tuple(int(t) for t in tint))
    ok, enc = cv2.imencode(".jpg", cv2.cvtColor(arr, cv2.COLOR_RGB2BGR),
                           [cv2.IMWRITE_JPEG_QUALITY, jpeg_q])
    return cv2.cvtColor(cv2.imdecode(enc, cv2.IMREAD_COLOR), cv2.COLOR_BGR2RGB)


def images_to_pdf(path, arrays, dpi):
    doc = pymupdf.open()
    for arr in arrays:
        h, w = arr.shape[:2]
        page = doc.new_page(width=w * 72 / dpi, height=h * 72 / dpi)
        ok, enc = cv2.imencode(".jpg", cv2.cvtColor(arr, cv2.COLOR_RGB2BGR),
                               [cv2.IMWRITE_JPEG_QUALITY, 85])
        page.insert_image(page.rect, stream=enc.tobytes())
    doc.save(path)
    doc.close()


def letter_doc(letters, font="naskh"):
    doc = pymupdf.open()
    for lt in letters:
        add_letter_page(doc, lt, font)
    return doc


# ---------------------------------------------------------------- العينات
def build(out_dir, seed=2026):
    os.makedirs(out_dir, exist_ok=True)
    rng = np.random.default_rng(seed)
    L = LETTERS
    truth = {}

    def record(name, desc, pages, letters_used, kind):
        truth[name] = {
            "description": desc, "kind": kind, "synthetic": True, "pages": pages,
            "page_texts": ["\n".join(l["header_right"] + l["header_left"] + l["body"] + [MARK])
                            for l in letters_used],
            "key_tokens": [t for l in letters_used for t in l["key_tokens"]],
            "fields": letters_used[0]["fields"],
        }

    # 1–3: PDF نصي
    for name, key, desc in [("S01_ar_text.pdf", "ar_main", "كتاب عربي واضح — PDF نصي"),
                            ("S02_en_text.pdf", "en_main", "كتاب إنجليزي واضح — PDF نصي"),
                            ("S03_mixed_text.pdf", "mixed", "كتاب عربي وإنجليزي — PDF نصي")]:
        text_pdf(os.path.join(out_dir, name), [L[key]])
        record(name, desc, 1, [L[key]], "text_pdf")

    # 4: PDF نصي بطبقة نص تالفة (خط Amiri بلا ToUnicode صحيح) → يجب التحول إلى OCR
    text_pdf(os.path.join(out_dir, "S04_ar_broken_textlayer.pdf"), [L["ar_main"]], font="amiri")
    record("S04_ar_broken_textlayer.pdf", "PDF نصي طبقة نصه تالفة (يجب اكتشافها والتحول لـ OCR)",
           1, [L["ar_main"]], "text_pdf_broken")

    # 5: PDF ممسوح ضوئياً مع ختم وتوقيع وميلان
    d = letter_doc([L["ar_main"]])
    img = scan_page(d[0], 200, skew=2.0, noise=6, blur=0.6, jpeg_q=70, rng=rng)
    images_to_pdf(os.path.join(out_dir, "S05_ar_scan_stamp.pdf"), [img], 200)
    record("S05_ar_scan_stamp.pdf", "PDF مصور 200dpi، ميلان 2°، ختم أحمر وتوقيع أزرق",
           1, [L["ar_main"]], "scan_pdf")

    # 6: صورة منخفضة الجودة
    img = scan_page(d[0], 110, skew=-3.5, noise=12, blur=0.9, jpeg_q=30, rng=rng)
    cv2.imwrite(os.path.join(out_dir, "S06_ar_lowq.jpg"), cv2.cvtColor(img, cv2.COLOR_RGB2BGR),
                [cv2.IMWRITE_JPEG_QUALITY, 30])
    record("S06_ar_lowq.jpg", "صورة JPG منخفضة الجودة (~110dpi، ضبابية، ضوضاء، ميلان -3.5°، ضغط 30)",
           1, [L["ar_main"]], "image")
    d.close()

    # 7–8: متعدد الصفحات (PDF مصور + TIFF)
    letters3 = [L["ar_main"], L["page2"], L["page3"]]
    d = letter_doc(letters3)
    imgs = [scan_page(d[i], 200, skew=s, noise=5, blur=0.5, jpeg_q=75, rng=rng, stamp=(i == 0))
            for i, s in enumerate([1.2, -0.8, 0.5])]
    images_to_pdf(os.path.join(out_dir, "S07_ar_multipage_scan.pdf"), imgs, 200)
    record("S07_ar_multipage_scan.pdf", "PDF مصور من 3 صفحات (كتاب + تابع + كشف مرفقات)",
           3, letters3, "scan_pdf")
    Image.fromarray(imgs[0]).save(os.path.join(out_dir, "S08_ar_multipage.tiff"),
                                  save_all=True, append_images=[Image.fromarray(a) for a in imgs[1:]],
                                  compression="tiff_lzw", dpi=(200, 200))
    record("S08_ar_multipage.tiff", "TIFF متعدد الإطارات (3 صفحات)", 3, letters3, "image")
    d.close()

    # 9: إنجليزي ممسوح PNG
    d = letter_doc([L["en_main"]])
    img = scan_page(d[0], 200, skew=1.5, noise=5, blur=0.5, jpeg_q=80, rng=rng)
    Image.fromarray(img).save(os.path.join(out_dir, "S09_en_scan.png"))
    record("S09_en_scan.png", "كتاب إنجليزي ممسوح PNG مع ختم", 1, [L["en_main"]], "image")
    d.close()

    # 10: بلا رقم + عدة تواريخ (مصور)
    d = letter_doc([L["no_number"]])
    img = scan_page(d[0], 200, skew=-1.0, noise=5, blur=0.5, jpeg_q=75, rng=rng)
    images_to_pdf(os.path.join(out_dir, "S10_ar_no_number_scan.pdf"), [img], 200)
    record("S10_ar_no_number_scan.pdf", "تعميم بلا رقم كتاب ويحتوي 4 تواريخ — PDF مصور",
           1, [L["no_number"]], "scan_pdf")
    d.close()

    # 11: نسخة مكررة من S05 بمسح مختلف (لاختبار كشف التكرار لاحقاً)
    d = letter_doc([L["ar_main"]])
    img = scan_page(d[0], 200, skew=-1.7, noise=7, blur=0.6, jpeg_q=65, rng=rng)
    cv2.imwrite(os.path.join(out_dir, "S11_ar_duplicate_rescan.jpg"),
                cv2.cvtColor(img, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, 85])
    record("S11_ar_duplicate_rescan.jpg", "مسح ثانٍ لنفس كتاب S01 (مكرر بمحتوى مطابق وملف مختلف)",
           1, [L["ar_main"]], "image")
    d.close()

    with open(os.path.join(out_dir, "ground_truth.json"), "w", encoding="utf-8") as f:
        json.dump(truth, f, ensure_ascii=False, indent=2)
    return truth


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "samples_synthetic"
    t = build(out)
    print(f"تم توليد {len(t)} عينة اصطناعية في {out}")
