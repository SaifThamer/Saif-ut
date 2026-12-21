# -*- coding: utf-8 -*-
"""
مجموعة اختبار **اصطناعية** لحقول الترويسة (رقم الكتاب والتاريخ والموضوع «م/»): كل الأسماء والأرقام خيالية.

تحاكي تخطيط الكتب الرسمية الشائع: اسم الجهة في أعلى اليمين، وتحته «العدد :» ثم «التاريخ :»
(رقم الكتاب فوق التاريخ، وأحياناً يُختم أو يُكتب بجوار «التاريخ :» تحت بادئة مطبوعة)، ثم «الى /»
و«م/» في الوسط. تتنوع جودة المسح (دقة منخفضة، ضبابية، ضجيج، ضغط JPEG، ظل رمادي، ميلان) ولون حبر
الرقم المختوم ونوع الخط.

    python tools/make_header_set.py OUTPUT_DIR [--n 24] [--seed 7]

ينتج الملفات + ground_truth.json بالصيغة التي يقرؤها tools/eval_fields.py.
"""

import argparse
import json
import os

import cv2
import numpy as np
import pymupdf

NOTO = "/usr/share/fonts/truetype/noto"
FONTS = {"naskh": ("NotoNaskhArabic-Regular.ttf", "NotoNaskhArabic-Bold.ttf"),
         "sans": ("NotoSansArabic-Regular.ttf", "NotoSansArabic-Bold.ttf"),
         "kufi": ("NotoKufiArabic-Regular.ttf", "NotoKufiArabic-Bold.ttf")}
AR_DIGITS = str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")

MINISTRIES = ["وزارة الموارد النموذجية", "وزارة التخطيط النموذجية", "وزارة الخدمات النموذجية",
              "وزارة النقل النموذجية"]
BODIES = ["الهيئة العامة للمشاريع النموذجية", "دائرة الشؤون الإدارية النموذجية",
          "المديرية العامة للصيانة النموذجية", "الهيئة العامة للتشغيل النموذجي"]
SECTIONS = ["قسم التخطيط / شعبة الخطة", "قسم الحسابات / شعبة الرواتب", "قسم الموارد البشرية",
            "قسم المتابعة / شعبة التنسيق"]
RECIPIENTS = ["المديريات النموذجية كافة", "مديرية الحسابات العامة", "قسم الشؤون القانونية",
              "الهيئة العامة للتدريب النموذجي", "ادارة المشروع الأول + ادارة المشروع الثاني"]
SUBJECTS = ["اعمام", "تعميم", "طلب تخصيص مبلغ لصيانة المباني", "تشكيل لجنة", "اجازة اعتيادية",
            "تزويد بمعلومات", "صيانة المولدات", "نقل موظف", "دعوة لحضور اجتماع",
            "تسوية مستحقات مالية", "استفسار", "تمديد عقد"]
PREFIXES = ["س ع/ص م", "ت خ/ق ح", "ق م/ش ت", "ح س", "م ش/ت", "ع/ص"]
BODY = ("إشارة إلى كتابكم المرقم {ref} في ٢٠٢٦/٣/٢ نرجو التفضل بالاطلاع واتخاذ ما يلزم بشأن "
        "الموضوع أعلاه وإعلامنا بالنتيجة لغرض المتابعة .. مع التقدير")


def _box(page, rect, html, font="naskh", bold=False, size=13, color="#000"):
    reg, bld = FONTS[font]
    css = ("@font-face{font-family:F;src:url(%s);}"
           "@font-face{font-family:F;src:url(%s);font-weight:bold;}" % (reg, bld))
    page.insert_htmlbox(pymupdf.Rect(*rect),
                        f'<div style="font-family:F;font-size:{size}px;color:{color};'
                        f'font-weight:{"bold" if bold else "normal"}">{html}</div>',
                        css=css, archive=pymupdf.Archive(NOTO))


def letter(rng, i, boxed=False):
    font = ["naskh", "sans", "naskh", "kufi"][i % 4]
    layout = ["split", "inline", "digits_only", "split", "inline", "unlabeled"][i % 6]
    latin = rng.random() < 0.6
    digits = str(int(rng.integers(120, 99999)))
    prefix = PREFIXES[int(rng.integers(len(PREFIXES)))]
    y, m, d = 2026, int(rng.integers(1, 13)), int(rng.integers(1, 29))
    date_txt = [f"{y}/{m}/{d}", f"{d}/{m}/{y}"][int(rng.integers(2))]
    if not latin:
        date_txt = date_txt.translate(AR_DIGITS)
    dig_txt = digits if latin else digits.translate(AR_DIGITS)
    subj = SUBJECTS[i % len(SUBJECTS)]
    recip = RECIPIENTS[int(rng.integers(len(RECIPIENTS)))]
    stamp = layout == "split" and rng.random() < 0.6
    ink = ["#1a237e", "#333", "#3949ab"][int(rng.integers(3))] if stamp else "#000"

    doc = pymupdf.open()
    p = doc.new_page(width=595, height=842)
    hdr = f'{MINISTRIES[i % 4]}<br>{BODIES[(i // 2) % 4]}<br>{SECTIONS[(i // 3) % 4]}'
    if boxed and i % 3 != 2:        # مستطيل رمادي خلف الترويسة كما في كثير من الكتب الرسمية الممسوحة
        g = [0.72, 0.8, 0.86][i % 3]
        p.draw_rect(pymupdf.Rect(322, 30, 578, 132), color=None, fill=(g, g, g))
    _box(p, (330, 36, 570, 128), f'<div dir="rtl">{hdr}</div>', font, True, 13)
    _box(p, (245, 36, 345, 60), '<div dir="rtl">جمهورية النموذج</div>', font, True, 12)
    p.draw_circle((295, 95), 26, color=(0.45, 0.45, 0.45), fill=(0.7, 0.7, 0.7))
    _box(p, (30, 36, 240, 130), '<div style="font-family:serif">Ministry of Sample Affairs<br>'
         'General Commission<br>Planning Department<br>DEP :<br>NO:</div>', "sans", True, 11)

    y0 = 132 + int(rng.integers(0, 14))
    if layout == "split":           # «العدد : بادئة /» والرقم بجوار «التاريخ :» ثم التاريخ تحته
        _box(p, (370, y0, 570, y0 + 46), f'<div dir="rtl">العدد : {prefix} /<br>التاريخ :</div>', font, True, 13)
        _box(p, (380, y0 + 18, 480, y0 + 42), f"<div>{dig_txt}</div>", "sans", True, 15, ink)
        _box(p, (380, y0 + 46, 520, y0 + 72), f'<div>{date_txt}</div>', "sans", True, 15)
        number = f"{prefix} / {dig_txt}"
    elif layout == "inline":
        code = f"{prefix.replace(' ', '')}/{dig_txt}"
        _box(p, (330, y0, 570, y0 + 50),
             f'<div dir="rtl">العدد : {code}<br>التاريخ : {date_txt}</div>', font, True, 13)
        number = code
    elif layout == "digits_only":
        _box(p, (330, y0, 570, y0 + 50),
             f'<div dir="rtl">العدد : {dig_txt}<br>التاريخ : {date_txt}</div>', font, True, 13)
        number = dig_txt
    else:                           # دون تسميات: الرقم فوق التاريخ مباشرة
        code = f"{prefix.replace(' ', '')}/{dig_txt}"
        _box(p, (380, y0, 570, y0 + 50), f'<div dir="rtl">{code}<br>{date_txt}</div>', font, True, 13)
        number = code
    y1 = y0 + 84
    sep = "م / " if rng.random() < 0.3 else "م/ "
    _box(p, (30, y1, 570, y1 + 52), f'<div dir="rtl" style="text-align:center">الى / {recip}<br>{sep}{subj}</div>',
         font, True, 14)
    if rng.random() < 0.6:
        _box(p, (30, y1 + 50, 570, y1 + 66), '<div style="text-align:center">' + "*" * 70 + "</div>", "sans", False, 10)
    ref = f"{int(rng.integers(100, 9999))}".translate(AR_DIGITS)
    _box(p, (40, y1 + 72, 560, y1 + 160), f'<div dir="rtl">{BODY.format(ref=ref)}</div>', font, False, 13)
    _box(p, (330, y1 + 240, 560, y1 + 290), '<div dir="rtl">المدير العام النموذجي</div>', font, True, 12)
    _box(p, (40, 805, 560, 830), '<div dir="rtl">عينة اصطناعية للاختبار - SYNTHETIC TEST SAMPLE</div>', "sans", False, 8)

    pix = p.get_pixmap(dpi=300)
    img = np.frombuffer(pix.samples, np.uint8).reshape(pix.h, pix.w, pix.n)[:, :, :3].astype(np.float32)
    h, w = img.shape[:2]
    if rng.random() < 0.5:          # ظل رمادي فوق الترويسة
        yy, xx = np.mgrid[0:h, 0:w]
        shade = np.clip(1 - yy / (0.22 * h), 0, 1) * np.clip(0.3 + xx / w, 0, 1)
        img = img * (1 - 0.4 * shade[..., None])
    q = i % 4                       # مستوى الجودة: 0 جيد ← 3 رديء
    scale = [1.0, 0.66, 0.5, 0.42][q]
    small = cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    if q >= 2:
        small = cv2.GaussianBlur(small, (3, 3), 0.8)
    small = np.clip(small + rng.normal(0, [5, 8, 11, 14][q], small.shape), 0, 255).astype(np.uint8)
    ang = float(rng.uniform(-1.2, 1.2))
    hh, ww = small.shape[:2]
    small = cv2.warpAffine(small, cv2.getRotationMatrix2D((ww / 2, hh / 2), ang, 1), (ww, hh),
                           borderValue=(255, 255, 255))
    ok, buf = cv2.imencode(".jpg", small, [cv2.IMWRITE_JPEG_QUALITY, [85, 75, 65, 55][q]])
    name = f"H{i + 1:02d}_{layout}_q{q}" + (".jpg" if i % 3 == 0 else ".pdf")
    if name.endswith(".pdf"):
        out = pymupdf.open()
        pg = out.new_page(width=595, height=842)
        pg.insert_image(pg.rect, stream=buf.tobytes())
        data = out.tobytes()
    else:
        data = buf.tobytes()
    iso = f"{y}-{m:02d}-{d:02d}"
    truth = {"description": f"تخطيط {layout}، جودة {q}، خط {font}" + ("، رقم مختوم" if stamp else ""),
             "kind": "scan", "pages": 1, "synthetic": True,
             "fields": {"document_number": number, "document_date": iso,
                        "sender": " - ".join([MINISTRIES[i % 4], BODIES[(i // 2) % 4], SECTIONS[(i // 3) % 4]]),
                        "recipient": recip, "subject": subj, "document_kind": None, "priority": None,
                        "attachments": None, "related_document": None, "language": "ar"}}
    return name, data, truth


def build(out_dir, n=24, seed=7, boxed=False):
    os.makedirs(out_dir, exist_ok=True)
    rng = np.random.default_rng(seed)
    gt = {}
    for i in range(n):
        name, data, truth = letter(rng, i, boxed)
        with open(os.path.join(out_dir, name), "wb") as f:
            f.write(data)
        gt[name] = truth
    with open(os.path.join(out_dir, "ground_truth.json"), "w", encoding="utf-8") as f:
        json.dump(gt, f, ensure_ascii=False, indent=1)
    return gt


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("out_dir")
    ap.add_argument("--n", type=int, default=24)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--boxed", action="store_true", help="مستطيل رمادي خلف الترويسة العربية")
    a = ap.parse_args()
    print(len(build(a.out_dir, a.n, a.seed, a.boxed)), "عينة في", a.out_dir)
