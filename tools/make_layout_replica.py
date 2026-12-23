# -*- coding: utf-8 -*-
"""
عينة اصطناعية صعبة (كل الأسماء والأرقام خيالية) تحاكي نسخة مصورة لكتاب رسمي حقيقي:
ترويسة ثلاثية (عربي | اسم الدولة | إنجليزي) على ظل رمادي متدرج، الرقم تحت «العدد»، صف نجوم،
علامة مائية مائلة كبيرة، «المرافقات» في سطر وحده. تُضاف إلى ground_truth.json للعينات.

    python tools/make_layout_replica.py SAMPLES_DIR
"""

import json
import os
import sys

import cv2
import numpy as np
import pymupdf

FONT_DIR = "/usr/share/fonts/truetype/noto"
NAME = "S12_ar_shaded_header.pdf"

HEADER_AR = "وزارة الموارد النموذجية<br>الهيئة العامة للمشاريع النموذجية<br>قسم التخطيط / شعبة الخطة"
HEADER_EN = "Ministry of Sample Resources<br>General Commission for Sample Projects<br>Planning Department<br>DEP :<br>NO:"
RECIPIENT = "المديريات النموذجية كافة + ادارة المشروع الأول + ادارة المشروع الثاني"
BODY = ("ربطـــا كتاب الــوزارة / دائرة المتابعة / قسـم التنسيق المـرقم ٤٢١٧ في ٢٠٢٦/٤/٢ المعطـوف علـى "
        "كتاب الوزارة النموذجية / دائرة العقـود / قسـم التدريـب المرقم ٥٥١/٣/٢ في ٢٠٢٦/٣/٢٠ ، "
        "للعلم والعمل بموجبه .. لطفا")


def _box(page, rect, html, bold=True, size=13):
    font = "NotoNaskhArabic-Bold.ttf" if bold else "NotoNaskhArabic-Regular.ttf"
    page.insert_htmlbox(pymupdf.Rect(*rect), f'<div style="font-family:F;font-size:{size}px">{html}</div>',
                        css="@font-face{font-family:F;src:url(%s);}" % font,
                        archive=pymupdf.Archive(FONT_DIR))


def build(out_dir, seed=12):
    doc = pymupdf.open()
    p = doc.new_page(width=595, height=842)
    _box(p, (350, 40, 570, 130), f'<div dir="rtl">{HEADER_AR}</div>')
    _box(p, (250, 40, 350, 70), '<div dir="rtl">جمهورية النموذج</div>')
    _box(p, (30, 40, 250, 140), f'<div style="font-family:serif">{HEADER_EN}</div>', bold=False)
    _box(p, (380, 130, 570, 175), '<div dir="rtl">العدد : س ع/ص م /<br>التاريخ :</div>')
    _box(p, (380, 147, 470, 170), '<div>40417</div>', size=15)
    _box(p, (380, 178, 500, 205), '<div>2026/4/21</div>', size=16)
    _box(p, (30, 215, 570, 265), f'<div dir="rtl" style="text-align:center">الى / {RECIPIENT}<br>م/ اعمام</div>')
    _box(p, (30, 262, 570, 280), '<div style="text-align:center">' + "*" * 70 + "</div>")
    _box(p, (30, 282, 570, 380), f'<div dir="rtl" style="text-align:justify">{BODY}</div>', bold=False, size=14)
    _box(p, (330, 395, 570, 440), '<div dir="rtl"><u>المرافقات</u><br>• صورة كتاب مع مرافقاته</div>', size=12)
    _box(p, (330, 520, 570, 580), '<div dir="rtl">الموقّع النموذجي<br>ر. قسم التخطيط</div>', size=12)

    pix = p.get_pixmap(dpi=300)
    img = np.frombuffer(pix.samples, np.uint8).reshape(pix.h, pix.w, pix.n)[:, :, :3].astype(np.float32)
    h, w = img.shape[:2]
    # ظل رمادي متدرج فوق الترويسة (أغمق في الزاوية العليا اليمنى) كما في النسخ المصورة
    yy, xx = np.mgrid[0:h, 0:w]
    shade = np.clip(1 - (yy / (0.2 * h)), 0, 1) * np.clip(0.35 + xx / w, 0, 1)
    img = img * (1 - 0.45 * shade[..., None])
    # علامة مائية مائلة كبيرة
    wm = np.full((h, w), 255, np.uint8)
    cv2.putText(wm, "S.A.M.P.L.E", (300, int(h * 0.75)), cv2.FONT_HERSHEY_SIMPLEX, 8, 190, 45)
    m = cv2.getRotationMatrix2D((w / 2, h / 2), 50, 1)
    wm = cv2.warpAffine(wm, m, (w, h), borderValue=255)
    img = np.minimum(img, wm[..., None].astype(np.float32))
    rng = np.random.default_rng(seed)
    img = np.clip(img + rng.normal(0, 10, img.shape), 0, 255).astype(np.uint8)
    m = cv2.getRotationMatrix2D((w / 2, h / 2), 0.5, 1)
    img = cv2.warpAffine(img, m, (w, h), borderValue=(255, 255, 255))
    ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 75])
    out = pymupdf.open()
    pg = out.new_page(width=595, height=842)
    pg.insert_image(pg.rect, stream=buf.tobytes())
    out.save(os.path.join(out_dir, NAME))

    gt_path = os.path.join(out_dir, "ground_truth.json")
    gt = {}
    if os.path.exists(gt_path):
        with open(gt_path, encoding="utf-8") as f:
            gt = json.load(f)
    page_text = "\n".join([
        "وزارة الموارد النموذجية", "الهيئة العامة للمشاريع النموذجية", "قسم التخطيط / شعبة الخطة",
        "جمهورية النموذج", "Ministry of Sample Resources", "General Commission for Sample Projects",
        "Planning Department", "العدد : س ع/ص م / 40417", "التاريخ : 2026/4/21",
        f"الى / {RECIPIENT}", "م/ اعمام", BODY.replace("ـ", ""), "المرافقات",
        "صورة كتاب مع مرافقاته", "الموقّع النموذجي", "ر. قسم التخطيط"])
    gt[NAME] = {
        "description": "نسخة مصورة بترويسة ثلاثية على ظل رمادي وعلامة مائية (تحاكي كتاباً حقيقياً)",
        "kind": "scan_pdf", "pages": 1, "synthetic": True, "page_texts": [page_text],
        "key_tokens": ["40417", "2026/4/21", "الهيئة العامة للمشاريع النموذجية", "المديريات النموذجية كافة"],
        "fields": {
            "document_number": "س ع/ص م / 40417", "document_date": "2026-04-21",
            "sender": "وزارة الموارد النموذجية - الهيئة العامة للمشاريع النموذجية",
            "recipient": RECIPIENT, "subject": "اعمام", "document_kind": "circular",
            "priority": None, "attachments": "صورة كتاب مع مرافقاته",
            "related_document": "٤٢١٧ في ٢٠٢٦/٤/٢", "language": "ar"}}
    with open(gt_path, "w", encoding="utf-8") as f:
        json.dump(gt, f, ensure_ascii=False, indent=2)
    return os.path.join(out_dir, NAME)


if __name__ == "__main__":
    print(build(sys.argv[1] if len(sys.argv) > 1 else "samples_synthetic"))
