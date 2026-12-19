# -*- coding: utf-8 -*-
from archive_ai.arabic import (clean_text, detect_language, junk_ratio, normalize_for_search,
                               to_ascii_digits, unmapped_ratio)


def test_normalize_removes_diacritics_and_unifies_letters():
    assert normalize_for_search("وزارةُ الماليّة") == normalize_for_search("وزارة المالية")
    assert normalize_for_search("إدارة") == normalize_for_search("ادارة")
    assert normalize_for_search("مستشفى") == normalize_for_search("مستشفي")
    assert normalize_for_search("التخطيـــط") == normalize_for_search("التخطيط")


def test_digits_unified():
    assert to_ascii_digits("١٢٣/٤") == "123/4"
    assert to_ascii_digits("۱۲۳") == "123"     # أرقام فارسية
    assert normalize_for_search("العدد ٤٥") == normalize_for_search("العدد 45")


def test_clean_text_unpacks_presentation_forms_and_bidi_marks():
    assert clean_text("\ufe8d\ufedf\ufecc\ufeaa\ufea9") == "العدد"
    assert clean_text("\u200fالعدد:\u200e 5") == "العدد: 5"


def test_detect_language():
    assert detect_language("كتاب رسمي صادر من الوزارة") == "ar"
    assert detect_language("Official letter from the ministry") == "en"
    assert detect_language("تجديد عقد Microsoft Office مع شركة Oracle") == "mixed"
    assert detect_language("12/3") is None


def test_junk_ratio_flags_broken_text_layers():
    assert junk_ratio("وزارة المالية العدد ١٢٣ Ministry") == 0
    assert junk_ratio("ﻭﺯﺍﺭﺓ ﺍ\u09caৎ؇ܳ٭ّ۰") > 0.2


def test_unmapped_glyphs_counted_separately():
    t = "ا\ufffdتصا\ufffdت"
    assert junk_ratio(t) == 0
    assert unmapped_ratio(t) == 2 / 7
