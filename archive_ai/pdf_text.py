# -*- coding: utf-8 -*-
"""
استخراج طبقة النص من PDF مع إعادة بناء ترتيب القراءة للعربية.

لماذا لا نستخدم page.get_text() مباشرة؟
كثير من ملفات PDF العربية تخزن المحارف بالترتيب «المرئي» (من اليمين لليسار)،
فتخرج الأرقام معكوسة: «١٢٣/٤» تصبح «٤/٣٢١». هذا كارثي لرقم الكتاب.
الحل: نجمع كل محرف بموقعه، ونبني الأسطر المرئية حسب خط الأساس، ثم نرتب:
  - السطر الذي فيه عربي: من اليمين لليسار، مع قلب مقاطع الأرقام/اللاتيني لتُقرأ يساراً→يميناً.
  - السطر اللاتيني: من اليسار لليمين.
النتيجة مستقلة عن ترتيب التخزين داخل الملف.
"""

import unicodedata

import pymupdf

from .arabic import (clean_text, is_arabic_letter, is_arabic_mark, is_ltr_strong, junk_ratio,
                     unmapped_ratio)

# محارف محايدة تلتحق بمقطع أرقام/لاتيني إذا كان ما قبلها وما بعدها كذلك
_NEUTRAL_JOINERS = set(" /\\-.:,_+()%")
# في السياق من اليمين لليسار يُرسم القوس بشكله المعكوس، فيُخزَّن «)» مكان «(»
_MIRROR = str.maketrans("()[]{}<>«»", ")(][}{><»«")


class _Glyph:
    __slots__ = ("c", "x0", "x1", "y", "size", "marks", "idx")

    def __init__(self, c, x0, x1, y, size, idx=0):
        self.c, self.x0, self.x1, self.y, self.size = c, x0, x1, y, size
        self.marks = ""
        self.idx = idx      # ترتيب التخزين: يكسر التعادل بين محارف بنفس الموقع (ﬃ → f f i)


def _collect_glyphs(page):
    glyphs = []
    # TEXT_PRESERVE_LIGATURES ضروري: بدونه يتحول «ﻻ» (لام-ألف) إلى U+FFFD.
    # الحروف المركبة اللاتينية (ﬃ) نفكها نحن أدناه بتقسيم عرضها.
    raw = page.get_text("rawdict", flags=pymupdf.TEXT_PRESERVE_WHITESPACE
                        | pymupdf.TEXT_PRESERVE_LIGATURES | pymupdf.TEXT_MEDIABOX_CLIP)
    for block in raw.get("blocks", []):
        for line in block.get("lines", []):
            if abs(line["dir"][1]) > 0.2:      # نص عمودي/مائل بشدة: نتجاهله هنا
                continue
            for span in line.get("spans", []):
                size = span.get("size", 10.0)
                for ch in span.get("chars", []):
                    c = ch["c"]
                    x0, _, x1, _ = ch["bbox"]
                    g_y = ch["origin"][1]
                    if is_arabic_mark(c) and glyphs:
                        glyphs[-1].marks += c      # الحركة تتبع حرفها في ترتيب التخزين
                        continue
                    parts = unicodedata.normalize("NFKC", c)
                    if len(parts) > 1 and all(is_ltr_strong(p) for p in parts):
                        w = (x1 - x0) / len(parts)     # ﬃ → f f i بمواقع متتالية
                        for k, pc in enumerate(parts):
                            glyphs.append(_Glyph(pc, x0 + k * w, x0 + (k + 1) * w, g_y, size,
                                                 len(glyphs)))
                        continue
                    glyphs.append(_Glyph(c, x0, x1, g_y, size, len(glyphs)))
    return glyphs


def _group_lines(glyphs):
    """تجميع المحارف في أسطر مرئية حسب خط الأساس."""
    lines = []
    for g in sorted(glyphs, key=lambda g: g.y):
        if lines and abs(lines[-1][0] - g.y) <= 0.35 * max(g.size, 1.0):
            lines[-1][1].append(g)
        else:
            lines.append([g.y, [g]])
    return [items for _, items in lines]


def _with_gap_spaces(seq, rtl):
    """
    يدرج «مسافة» اصطناعية حيث توجد فجوة مرئية بين محرفين متجاورين بصرياً.
    الفجوة تُقاس من أبعد حافة بلغتها المحارف السابقة (لا من آخر محرف فقط)،
    لأن بعض المحارف عرضها صفر (أجزاء الحروف المركبة).
    """
    out = []
    edge = None
    for g in seq:
        if edge is not None:
            gap = (edge - g.x1) if rtl else (g.x0 - edge)
            if gap > 0.25 * g.size and not out[-1].c.isspace() and not g.c.isspace():
                mid = (edge + g.x1) / 2 if rtl else (edge + g.x0) / 2
                out.append(_Glyph(" ", mid, mid, g.y, g.size, g.idx - 0.5))
        out.append(g)
        if rtl:
            edge = g.x0 if edge is None else min(edge, g.x0)
        else:
            edge = g.x1 if edge is None else max(edge, g.x1)
    return out


def _is_neutral_joiner(c):
    return c.isspace() or c in _NEUTRAL_JOINERS


def _order_line(items):
    rtl = any(is_arabic_letter(g.c) for g in items)
    if not rtl:
        return _join(_with_gap_spaces(sorted(items, key=lambda g: (g.x0, g.idx)), rtl=False))

    seq = _with_gap_spaces(sorted(items, key=lambda g: (-g.x1, g.idx)), rtl=True)  # يمين→يسار
    kinds = []
    for g in seq:
        if is_ltr_strong(g.c):
            kinds.append("L")
        elif is_arabic_letter(g.c):
            kinds.append("R")
        else:
            kinds.append("N")
    # المحايد يلتحق بمقطع L إذا كان أقرب حرف قوي قبله وبعده L (قاعدة N1 في خوارزمية bidi)
    resolved = kinds[:]
    for i, k in enumerate(kinds):
        if k != "N" or not _is_neutral_joiner(seq[i].c):
            continue
        prev = next((kinds[j] for j in range(i - 1, -1, -1) if kinds[j] != "N"), None)
        nxt = next((kinds[j] for j in range(i + 1, len(kinds)) if kinds[j] != "N"), None)
        if prev == "L" and nxt == "L":
            resolved[i] = "L"
    out, i = [], 0
    while i < len(seq):
        if resolved[i] == "L":
            j = i
            while j < len(seq) and resolved[j] == "L":
                j += 1
            out.extend(sorted(seq[i:j], key=lambda g: (g.x0, g.idx)))  # يُقرأ يساراً→يميناً
            i = j
        else:
            g = seq[i]
            g.c = g.c.translate(_MIRROR)
            out.append(g)
            i += 1
    return _join(out)


def _join(seq):
    return "".join(g.c + g.marks for g in seq)


def extract_page_lines(page):
    """يرجع [(نص السطر، (x0, y0, x1, y1) بنقاط الصفحة)] من طبقة النص فقط."""
    out = []
    for items in _group_lines(_collect_glyphs(page)):
        text = clean_text(_order_line(items))
        if text:
            size = max(g.size for g in items)
            y = items[0].y
            out.append((text, (min(g.x0 for g in items), y - size, max(g.x1 for g in items),
                               y + 0.3 * size)))
    return out


def extract_page_text(page):
    """يرجع (النص، قائمة الأسطر) لصفحة PDF من طبقة النص فقط."""
    lines = [t for t, _ in extract_page_lines(page)]
    return "\n".join(lines), lines


def image_coverage(page):
    """نسبة مساحة الصفحة المغطاة بصور (للتعرف على الصفحات الممسوحة ضوئياً)."""
    area = abs(page.rect)
    if not area:
        return 0.0
    covered = 0.0
    for info in page.get_image_info():
        r = pymupdf.Rect(info["bbox"]) & page.rect
        covered += abs(r)
    return min(covered / area, 1.0)


def assess_text_layer(text, coverage, min_chars=25, max_junk=0.03, max_unmapped=0.15,
                      scan_coverage=0.6):
    """
    يقرر هل طبقة النص صالحة للاستخدام. يرجع (صالحة؟، سبب الرفض أو None).

    - محارف من كتابات غريبة (max_junk=3%): ربط خاطئ صامت → الطبقة تالفة.
    - U+FFFD (max_unmapped=15%): فقد معلَن لأشكال قليلة (غالباً «لا»). نتسامح معه أكثر
      لأن بقية الطبقة دقيقة 100% (خصوصاً الأرقام)، بينما OCR يخطئ في الأرقام الهندية
      دون إعلان. القارئ يضيف تحذيراً للصفحة في هذه الحالة.
    """
    if text.strip():
        jr = junk_ratio(text)
        if jr > max_junk:
            return False, f"طبقة النص تالفة (محارف غير صالحة {jr:.0%})"
        ur = unmapped_ratio(text)
        if ur > max_unmapped:
            return False, f"طبقة النص تالفة (محارف غير مقروءة {ur:.0%})"
    letters = sum(1 for c in text if c.isalnum())
    if letters < min_chars:
        return False, "طبقة النص فارغة أو قصيرة جداً"
    if coverage >= scan_coverage:
        return False, "الصفحة صورة ممسوحة تغطي معظم المساحة؛ طبقة النص المرافقة لا يُعتمد عليها"
    return True, None
