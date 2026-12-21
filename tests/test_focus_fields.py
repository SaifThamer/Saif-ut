# -*- coding: utf-8 -*-
"""القراءة المركّزة لحقول الترويسة (العدد/التاريخ/م/) وقواعد استخراجها — ببيانات وهمية فقط."""
import os
import shutil
import sys

import numpy as np
import pytest

cv2 = pytest.importorskip("cv2")

from archive_ai import focus, heuristics  # noqa: E402
from archive_ai.dates import plausible_date  # noqa: E402
from archive_ai.models import TextLine  # noqa: E402
from archive_ai.ocr import OCRLineResult, OCRPageResult, OCRWord  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


# ------------------------------------------------------------ قواعد الاستخراج
@pytest.mark.parametrize("line,expected", [
    ("م/ صيانة المولدات", "صيانة المولدات"),
    ("p / اجازة اعتيادية", "اجازة اعتيادية"),            # «م/» قُرئت «p /»
    ("/p طلب تخصيص مبلغ", "طلب تخصيص مبلغ"),            # انعكاس الاتجاه
    ("تشكيل لجنة / p", "تشكيل لجنة"),
    ("م/ تزويد بمعلومات 9", "تزويد بمعلومات"),          # رقم منفرد زائد في آخر السطر
    ("م / اعما م", "اعمام"),                            # حرف فُصل بعد ألف غير متصلة
    ("م/ طلب و تعميم", "طلب و تعميم"),                  # «و» العاطفة لا تُوصل
])
def test_subject_marker_variants(line, expected):
    assert heuristics.find_subject(["الى / قسم نموذجي", line]) == expected


def test_subject_ocr_marker_needs_arabic_text():
    assert heuristics.find_subject(["P/ project plan"]) is None
    assert heuristics.find_subject(["DEP :", "NO:"]) is None


def test_number_picks_cleanest_reading():
    # الترويسة تُقرأ مرتين (أعمدة + صفحة كاملة): تُختار القراءة السليمة لا الأولى
    text = "العدد : /48846 ع اص\nجهة نموذجية\nالعدد : ع/ص /48846\nالتاريخ : 2026/10/22"
    lines = text.split("\n")
    assert heuristics.find_number(text, lines) == "ع/ص /48846"


def test_implausible_year_is_not_a_date():
    assert plausible_date("2026/2/18") == "2026-02-18"
    assert plausible_date("1011/7/18") is None          # قراءة مشوّهة صالحة الشكل فقط
    lines = ["التاريخ : 1011/7/18", "التاريخ : ٢٠٢٦/٢/١٨"]
    assert heuristics.find_date("\n".join(lines), lines) == "٢٠٢٦/٢/١٨"


def test_number_above_date_checks_repeated_header_dates():
    lines = ["قسم الحسابات / شعبة نموذجية", "2026/1/3", "جهة نموذجية", "قم/شت/7862", "2026/1/3",
             "الى / قسم نموذجي", "م/ تزويد بمعلومات"]
    assert heuristics.find_number("\n".join(lines), lines) == "قم/شت/7862"


def test_garbled_value_above_date_gives_none_not_fragment():
    lines = ["جمهورية النموذج العدر: ذ)/ت/7 ٠١", "التاريخ : ١٥/٣/٢٠٢٦", "إلى/ قسم نموذجي"]
    assert heuristics.find_number("\n".join(lines), lines) is None


# ------------------------------------------------------------ اختيار الأسطر المستهدفة
def _tl(text, box):
    return TextLine(text=text, confidence=0.8, bbox=box)


def test_targets_by_label_position_and_subject_below_recipient():
    H, W = 2000, 1400
    lines = [_tl("وزارة نموذجية", (900, 80, 1350, 120)),
             _tl("DEP :", (60, 200, 160, 230)),
             _tl("العدب : ع/ص /", (1000, 300, 1350, 340)),
             _tl("التار : ٦٨٤٠٠", (1000, 350, 1350, 390)),
             _tl("rr/v/v-va", (1050, 400, 1250, 440)),
             _tl("الى / قسم نموذجي", (400, 500, 1000, 540)),
             _tl("ok ok عد", (300, 550, 1100, 590)),
             _tl("تحية طيبة", (900, 1500, 1300, 1540))]
    t = {i: k for i, _, k in focus.find_targets(lines, H, W)}
    assert t == {2: "num", 3: "num", 4: "numline", 5: "to", 6: "subj"}


def test_missing_subject_line_targets_region_under_recipient():
    lines = [_tl("الى / قسم نموذجي", (400, 500, 1000, 540)), _tl("تحية طيبة", (900, 900, 1300, 940))]
    (idx, box, kind), = [t for t in focus.find_targets(lines, 2000, 1400) if t[2] == "subj"]
    assert idx is None and kind == "subj" and box[1] >= 540 and box[3] <= 600


# ------------------------------------------------------------ الاستبدال بأدلة صريحة فقط
class FakeEngine:
    """يعيد قراءات مُعدّة مسبقاً بالترتيب (محاكاة المعالجات الثلاث للسطر)."""
    parallel_safe = False
    psm = 3
    langs = "ara+eng"

    def __init__(self, readings):
        self.readings = list(readings)

    def recognize(self, gray):
        t, c = self.readings.pop(0) if self.readings else ("", 0.0)
        h, w = gray.shape[:2]
        return OCRPageResult(lines=[OCRLineResult(t, c, (0, 0, w, h), [OCRWord(t, c, 0, 0, w, h)])],
                             mean_conf=c)


def test_refine_replaces_subject_only_when_marker_is_read():
    gray = np.full((800, 600), 255, np.uint8)
    lines = [_tl("الى / قسم نموذجي", (100, 300, 500, 330)), _tl("plac! / p", (200, 340, 400, 370))]
    text = "الى / قسم نموذجي\nplac! / p"
    same_to = [("الى / قسم نموذجي", 0.9)] * 3           # سطر «الى /» يُعاد قراءته أولاً (دون تغيير)
    eng = FakeEngine(same_to + [("م/ اعمام", 0.86)] * 3)
    new_lines, new_text, n = focus.refine(gray, eng, lines, text, fix_nums=False)
    assert n == 1 and new_lines[1].text == "م/ اعمام" and new_text.endswith("م/ اعمام")
    eng = FakeEngine(same_to + [("تحية طيبة", 0.95)] * 3)  # لم تظهر «م/»: لا تخمين
    _, same_text, n = focus.refine(gray, eng, lines, text, fix_nums=False)
    assert n == 0 and same_text == text


def test_garbled_recipient_line_above_subject_is_reread():
    gray = np.full((800, 600), 255, np.uint8)
    lines = [_tl("/ ىلا قسم نموذجي", (100, 300, 500, 330)), _tl("م/ اعمام", (200, 340, 400, 370))]
    text = "/ ىلا قسم نموذجي\nم/ اعمام"
    kinds = {i: k for i, _, k in focus.find_targets(lines, 800, 600)}
    assert kinds == {0: "to", 1: "subj"}
    eng = FakeEngine([("م/ اعمام", 0.9)] * 3 + [("الى / قسم نموذجي", 0.88)] * 3)  # الموضوع ثم ما فوقه
    new_lines, new_text, n = focus.refine(gray, eng, lines, text, fix_nums=False)
    assert n == 1 and new_lines[0].text == "الى / قسم نموذجي"
    assert heuristics.find_recipient(new_text.split("\n")) == "قسم نموذجي"
    # القراءة المركّزة لم تُظهر «الى /»: يبقى السطر كما هو
    eng = FakeEngine([("م/ اعمام", 0.9)] * 3 + [("قسم نموذجي", 0.95)] * 3)
    _, same, n = focus.refine(gray, eng, lines, text, fix_nums=False)
    assert n == 0 and same == text


def test_refine_keeps_better_original_reading():
    gray = np.full((800, 600), 255, np.uint8)
    lines = [_tl("العدد : 64924", (300, 100, 560, 130))]
    lines[0] = TextLine(text="العدد : 64924", confidence=0.95, bbox=(300, 100, 560, 130))
    eng = FakeEngine([("العدد : 6492", 0.5), ("العدد : 64?24", 0.6), ("العدد : 8492", 0.4)])
    _, text, n = focus.refine(gray, eng, lines, "العدد : 64924", fix_nums=False)
    assert n == 0 and text == "العدد : 64924"


def test_slash_read_as_alef_is_restored_from_shape():
    # «ع/ص»: الخط المائل بين الحرفين يُكتشف من ميله (الألف عمودية)
    img = np.full((60, 260), 255, np.uint8)
    cv2.rectangle(img, (20, 18), (40, 44), 0, -1)                # كتلة حرف
    cv2.line(img, (78, 48), (94, 12), 0, 3)                      # «/» مائل
    cv2.rectangle(img, (120, 18), (140, 44), 0, -1)              # كتلة حرف
    cv2.line(img, (178, 48), (194, 12), 0, 3)                    # «/» أخير
    fixed = focus._fix_number_value(img, "العدد : عاص /", [], 1, 0, 0, box=(0, 5, 260, 55))
    assert fixed == "العدد : ع/ص /"
    # ألف عمودية حقيقية: لا تغيير
    img2 = np.full((60, 260), 255, np.uint8)
    cv2.rectangle(img2, (20, 18), (40, 44), 0, -1)
    cv2.line(img2, (86, 48), (86, 12), 0, 3)
    cv2.line(img2, (178, 48), (194, 12), 0, 3)
    assert focus._fix_number_value(img2, "العدد : عاص /", [], 1, 0, 0, box=(0, 5, 260, 55)) is None


# ------------------------------------------------------------ تكامل: Tesseract حقيقي + عينات وهمية
NOTO = "/usr/share/fonts/truetype/noto/NotoNaskhArabic-Bold.ttf"


@pytest.mark.skipif(not shutil.which("tesseract") or not os.path.exists(NOTO),
                    reason="Tesseract أو خطوط Noto غير متوفرة")
def test_header_fields_on_synthetic_scans(tmp_path):
    sys.path.insert(0, ROOT)
    from archive_ai import pipeline
    from tools.make_header_set import build
    gt = build(str(tmp_path), n=6, seed=7)
    s = pipeline.EngineSettings(tessdata_dir=os.environ.get("TESSDATA_PREFIX") or None)
    good = 0
    for name, info in gt.items():
        if "_q0" not in name and "_q1" not in name:
            continue                                     # الجودة الجيدة والمتوسطة فقط
        r = pipeline.analyze(str(tmp_path / name), s)
        f = {k: v.value for k, v in r.review.fields.items()}
        truth = info["fields"]
        good += plausible_date(f["document_date"] or "") == truth["document_date"]
        good += (f["subject"] or "").replace(" ", "") == truth["subject"].replace(" ", "")
    assert good >= 5


# ------------------------------------------------------------ الترويسة (الجهة المرسلة)
def test_ocr_misreads_of_org_words_are_still_levels():
    from archive_ai import org_units as ou
    lv = ou.match_levels("وزازة الموارد النموذجية - المديربة العامة النموذجية - قسم التخطيط / شعبة الخطة",
                         {"ministry": ["وزارة الموارد النموذجية"]})
    assert lv == {"ministry": "وزارة الموارد النموذجية", "directorate": "المديربة العامة النموذجية",
                  "section": "قسم التخطيط", "division": "شعبة الخطة"}


def test_letterhead_box_skips_emblem_and_english_column():
    H, W = 2000, 1400
    g = np.full((H, W), 255, np.uint8)
    for y in (60, 110, 160):                                  # ثلاثة أسطر في أعلى اليمين على ظل رمادي
        g[y - 15:y + 35, 860:1380] = 200
        cv2.rectangle(g, (900, y), (1350, y + 22), 0, -1)
    cv2.circle(g, (700, 120), 60, 0, -1)                      # الشعار في الوسط
    for y in (60, 110):                                       # الترويسة الإنجليزية في اليسار
        cv2.rectangle(g, (40, y), (420, y + 22), 0, -1)
    x0, y0, x1, y1 = focus.letterhead_box(g)
    assert x0 >= 800 and x1 <= W and y0 <= 60 and 182 <= y1 < 260


class _HeadEngine:
    parallel_safe = False
    psm = 3
    langs = "ara+eng"

    def __init__(self, rows):
        self.rows = rows

    def recognize(self, img):
        h, w = img.shape[:2]
        n = len(self.rows)
        return OCRPageResult(lines=[OCRLineResult(t, c, (0, h * i // n, w, h * (i + 1) // n), [])
                                    for i, (t, c) in enumerate(self.rows)], mean_conf=0.9)


def test_refine_letterhead_puts_clean_reading_first_and_drops_garbled_lines():
    H, W = 2000, 1400
    g = np.full((H, W), 255, np.uint8)
    for y in (60, 110, 160):
        cv2.rectangle(g, (900, y), (1350, y + 22), 0, -1)
    box = focus.letterhead_box(g)
    lines = [_tl("ال#ببا(بطمم\"مي[يلج", (800, 0, 1400, 20)),           # بقايا حافة الظل
             _tl("و 8م النموذجية بمهورية", (650, 55, 1350, 85)),
             _tl("قسم 7 Zi شعبة الخطة", (900, 155, 1350, 185)),
             _tl("الى / قسم نموذجي", (300, 500, 1000, 540))]
    text = "\n".join(l.text for l in lines)
    eng = _HeadEngine([("وزارة الموارد النموذجية", 0.92), ("الهيئة العامة النموذجية", 0.9),
                       ("قسم التخطيط / شعبة الخطة", 0.9)])
    new_lines, new_text, changed = focus.refine_letterhead(g, eng, lines, text)
    assert box and changed
    assert [l.text for l in new_lines[:3]] == ["وزارة الموارد النموذجية", "الهيئة العامة النموذجية",
                                               "قسم التخطيط / شعبة الخطة"]
    assert "قسم 7 Zi" not in new_text and "الى / قسم نموذجي" in new_text
    sender = heuristics.find_sender(new_text.split("\n"))
    assert sender == "وزارة الموارد النموذجية - الهيئة العامة النموذجية - قسم التخطيط / شعبة الخطة"
    # قراءة معزولة أضعف (حروف لاتينية ورموز): لا تغيير
    eng = _HeadEngine([("Ministry ?? ##", 0.3)])
    assert focus.refine_letterhead(g, eng, lines, text)[2] is False


def test_letterhead_reading_stops_at_number_label_and_cleans_edges():
    g = np.full((2000, 1400), 255, np.uint8)
    for y in (60, 110, 160):
        cv2.rectangle(g, (900, y), (1350, y + 22), 0, -1)
    eng = _HeadEngine([("ا ٍ 2 ّ وزارة الموارد النموذجية", 0.6), ("قسم التخطيط", 0.9),
                       ("العدد : ع/ص / ١٢٣", 0.8), ("دائرة بعد العدد", 0.9)])
    assert [t for t, _, _ in focus.read_letterhead(g, eng)] == ["وزارة الموارد النموذجية", "قسم التخطيط"]
