"""
اكتشاف الصفحات المقلوبة أو المدوّرة ٩٠° وتدويرها قبل القراءة — محلياً بالكامل.

لا يعتمد على osd.traineddata (غير مرفق). الطريقة:
١) اتجاه الأسطر (أفقي/عمودي) من شكل كتل الحبر بعد تمديدها: سريع (أجزاء من الثانية).
   أسطر عمودية ⇒ الصفحة مدوّرة ٩٠° أو ٢٧٠°.
٢) التمييز بين اتجاهين متعاكسين (٠/١٨٠ أو ٩٠/٢٧٠) بقراءة شريط صغير من أكثف منطقة نص
   بالاتجاهين ومقارنة «درجة القراءة» (عدد حروف الكلمات المقروءة بثقة).
   لا تُجرى مقارنة ٠/١٨٠ إلا إذا بدت القراءة الأولى ضعيفة، فلا تتباطأ الصفحات السليمة.

الزاوية دائماً باتجاه عقارب الساعة وتُطبَّق على الأصل ليصبح معتدلاً: 0 | 90 | 180 | 270.
"""
import re

import cv2
import numpy as np

ROTATIONS = (0, 90, 180, 270)
_WORD = re.compile(r"[\u0621-\u064Aa-zA-Z]{2,}")
_ROT = {90: cv2.ROTATE_90_CLOCKWISE, 180: cv2.ROTATE_180, 270: cv2.ROTATE_90_COUNTERCLOCKWISE}


def rotate_image(img, deg):
    """تدوير باتجاه عقارب الساعة بمضاعفات ٩٠ (دون فقدان)."""
    deg = int(deg) % 360
    return img if deg == 0 else cv2.rotate(img, _ROT[deg])


def _small_bw(gray, long_side=1000):
    h, w = gray.shape[:2]
    s = long_side / max(h, w)
    if s < 1:
        gray = cv2.resize(gray, (int(w * s), int(h * s)), interpolation=cv2.INTER_AREA)
    _, bw = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    return bw


def text_axis(gray):
    """
    'h' إن كانت الأسطر أفقية، 'v' إن كانت عمودية، None إن لم يتضح (صفحة شبه فارغة).
    تمديد الحبر بمستطيل أفقي يدمج كلمات السطر في كتل عريضة؛ وكذلك عمودياً. الاتجاه الذي
    يُنتج كتلاً طويلة رفيعة أكثر هو اتجاه الأسطر.
    """
    bw = _small_bw(gray)
    if bw.mean() < 255 * 0.004:
        return None

    def elongated(kernel, horizontal):
        m = cv2.morphologyEx(bw, cv2.MORPH_CLOSE, kernel)
        n, _, st, _ = cv2.connectedComponentsWithStats(m, 8)
        score = 0
        for x, y, w, h, a in st[1:]:
            if a < 30:
                continue
            ln, th = (w, h) if horizontal else (h, w)
            if ln >= 4 * th and ln >= 25:
                score += ln
        return score

    hs = elongated(cv2.getStructuringElement(cv2.MORPH_RECT, (15, 3)), True)
    vs = elongated(cv2.getStructuringElement(cv2.MORPH_RECT, (3, 15)), False)
    if hs == vs == 0:
        return None
    if vs > 1.6 * hs:
        return "v"
    if hs > 1.6 * vs:
        return "h"
    return None


def read_score(result):
    """درجة القراءة: مجموع أطوال الكلمات الحقيقية المقروءة بثقة ≥ ٦٠٪."""
    score = 0
    for ln in result.lines:
        words = getattr(ln, "words", None)
        if words:
            for w in words:
                if (w.conf or 0) >= 0.6 and _WORD.search(w.text or ""):
                    score += len(w.text)
        elif (ln.conf or 0) >= 0.6:
            score += sum(len(m) for m in _WORD.findall(ln.text or ""))
    return score


def looks_poor(result):
    """قراءة ضعيفة تستحق تجربة القلب: ثقة متوسطة منخفضة أو كلمات حقيقية قليلة جداً."""
    mc = result.mean_conf
    return (mc is not None and mc < 0.55) or read_score(result) < 60


def _dense_band(gray, frac=0.22):
    """أكثف شريط أفقي من الصفحة (بعرضها كاملاً) — نقرأه بدل الصفحة كلها للسرعة."""
    h = gray.shape[0]
    bw = _small_bw(gray)
    rows = bw.sum(1).astype(np.float64)
    k = max(1, int(len(rows) * frac))
    csum = np.concatenate([[0], np.cumsum(rows)])
    best = int(np.argmax(csum[k:] - csum[:-k]))
    s = h / len(rows)
    y0, y1 = int(best * s), int(min(h, (best + k) * s))
    return gray[y0:y1]


def best_of(gray, engine, candidates):
    """يقرأ أكثف شريط بكل زاوية مرشحة ويرجع (أفضل زاوية، {زاوية: درجة})."""
    scores = {}
    for deg in candidates:
        band = _dense_band(rotate_image(gray, deg))
        try:
            scores[deg] = read_score(engine.recognize(band))
        except Exception:
            scores[deg] = -1
    best = max(scores, key=lambda d: scores[d])
    return best, scores
