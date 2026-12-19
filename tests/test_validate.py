# -*- coding: utf-8 -*-
from datetime import date

from archive_ai.arabic import normalize_for_search
from archive_ai.models import DocumentText, PageText, TextLine
from archive_ai.rules import find_date_candidates, find_number_candidates
from archive_ai.schema import LLMExtraction
from archive_ai.validate import (ExistingRecord, find_duplicates, locate, review_extraction,
                                 sha256_file, text_similarity)

TODAY = date(2026, 12, 19)
LINES = ["جمهورية النموذج العدد: ٤٥/ت/٢٠٢٦",
         "وزارة التخطيط النموذجية التاريخ: ١٥/٣/٢٠٢٦",
         "دائرة الشؤون الإدارية",
         "إلى/ مديرية الحسابات العامة",
         "م/ طلب تخصيص مبلغ لصيانة المباني",
         "إشارة إلى كتابكم المرقم ٣٣٠/ح في ٢/٢/٢٠٢٦ نرجو الموافقة",
         "المرفقات: كشف الكميات"]


def _doc(lines=LINES, method="text_layer", conf=None):
    tl = [TextLine(text=l, confidence=conf, bbox=(0, i * 10, 100, i * 10 + 9))
          for i, l in enumerate(lines)]
    page = PageText(page_no=1, method=method, text="\n".join(lines), lines=tl,
                    ocr_confidence=conf, language="ar")
    return DocumentText(source_path="x.pdf", file_type="pdf", page_count=1, pages=[page],
                        language="ar")


def _ext(**kw):
    base = dict(document_number="٤٥/ت/٢٠٢٦", document_date="١٥/٣/٢٠٢٦",
                sender="وزارة التخطيط النموذجية - دائرة الشؤون الإدارية",
                recipient="مديرية الحسابات العامة", subject="طلب تخصيص مبلغ لصيانة المباني",
                summary="طلب تخصيص مبلغ", document_kind="official_letter", priority=None,
                department=None, attachments="كشف الكميات", related_documents=["٣٣٠/ح في ٢/٢/٢٠٢٦"])
    base.update(kw)
    return LLMExtraction.model_validate(base)


def test_rules_find_header_values_not_references():
    text = "\n".join(LINES)
    assert [v for v, _ in find_number_candidates(text)] == ["٤٥/ت/٢٠٢٦"]
    assert [v for v, _ in find_date_candidates(text)] == ["١٥/٣/٢٠٢٦"]
    assert find_number_candidates("Your Ref: SUP/88\nOur Ref: PO/1") == [("PO/1", 1)]
    assert find_date_candidates("we refer to the letter dated 2 May 2026") == []


def test_clean_extraction_needs_no_review():
    rv = review_extraction(_ext(), _doc(), ["وزارة التخطيط النموذجية"], today=TODAY)
    flagged = {k: f.flags for k, f in rv.fields.items() if f.flags}
    assert flagged == {}
    assert rv.fields["document_date"].normalized == "2026-03-15"
    src = rv.fields["document_number"].source
    assert (src.page_no, src.line_no, src.match) == (1, 1, "exact")
    assert rv.fields["sender"].source.line_no == 2        # قيمة من سطرين
    assert rv.document_type == "outgoing_letter"


def test_invented_value_is_flagged():
    rv = review_extraction(_ext(recipient="ديوان الرقابة المالية", attachments="صور العقود"),
                           _doc(), today=TODAY)
    assert "not_in_text" in rv.fields["recipient"].flags
    assert "not_in_text" in rv.fields["attachments"].flags


def test_invented_reference_and_priority_flagged():
    rv = review_extraction(_ext(related_documents=["٩٩٩/ب"], priority="urgent"), _doc(), today=TODAY)
    assert "not_in_text" in rv.fields["related_documents"].flags
    assert "priority_not_stated" in rv.fields["priority"].flags


def test_reference_number_taken_as_document_number():
    rv = review_extraction(_ext(document_number="٣٣٠/ح"), _doc(), today=TODAY)
    f = rv.fields["document_number"]
    assert "rule_mismatch" in f.flags and "number_is_reference" in f.flags
    assert f.suggestion == "٤٥/ت/٢٠٢٦"


def test_missing_number_with_rule_suggestion():
    rv = review_extraction(_ext(document_number=None), _doc(), today=TODAY)
    f = rv.fields["document_number"]
    assert "rule_suggestion" in f.flags and f.suggestion == "٤٥/ت/٢٠٢٦"


def test_wrong_date_vs_header_and_bad_dates():
    rv = review_extraction(_ext(document_date="٢/٢/٢٠٢٦"), _doc(), today=TODAY)
    assert "rule_mismatch" in rv.fields["document_date"].flags
    rv = review_extraction(_ext(document_date="٣١/٢/٢٠٢٦"), _doc(), today=TODAY)
    assert "bad_date" in rv.fields["document_date"].flags
    lines = LINES[:1] + ["التاريخ: ١٥/٣/٢٠٣٠"] + LINES[2:]
    rv = review_extraction(_ext(document_date="١٥/٣/٢٠٣٠"), _doc(lines), today=TODAY)
    assert "future_date" in rv.fields["document_date"].flags


def test_ocr_numbers_always_need_review():
    rv = review_extraction(_ext(), _doc(method="ocr", conf=0.95), today=TODAY)
    assert "ocr_digits" in rv.fields["document_number"].flags
    assert "ocr_digits" in rv.fields["document_date"].flags
    assert not rv.fields["subject"].flags                    # نص بلا أرقام وثقة عالية
    rv = review_extraction(_ext(), _doc(method="ocr", conf=0.6), today=TODAY)
    assert "low_ocr_confidence" in rv.fields["subject"].flags


def test_missing_key_fields_flagged():
    rv = review_extraction(_ext(subject=None, sender=None), _doc(), today=TODAY)
    assert "missing" in rv.fields["subject"].flags and "missing" in rv.fields["sender"].flags


def test_locate_approximate_and_none():
    doc = _doc()
    assert locate("مديرية الحسابات", doc).match == "exact"
    assert locate("طلب تخصيص مبالغ لصيانة المباني", doc).match == "approximate"
    assert locate("شيء غير موجود إطلاقاً", doc) is None


def test_duplicates(tmp_path):
    p = tmp_path / "a.pdf"
    p.write_bytes(b"%PDF-1.4 same")
    sha = sha256_file(str(p))
    rv = review_extraction(_ext(), _doc(), today=TODAY)
    norm = normalize_for_search("\n".join(LINES))
    recs = [ExistingRecord(1, sha256=sha),
            ExistingRecord(2, document_number="45/ت/2026", document_date="2026-03-15"),
            ExistingRecord(3, text_norm=norm),
            ExistingRecord(4, document_number="1/1", text_norm="نص مختلف تماما عن غيره")]
    kinds = {m.record_id: m.kind for m in find_duplicates(sha, rv, norm, recs)}
    assert kinds == {1: "same_file", 2: "same_number_date", 3: "similar_text"}


def test_text_similarity_bounds():
    assert text_similarity("", "abc") == 0.0
    assert text_similarity("وزارة المالية بغداد", "وزارة المالية بغداد") == 1.0


def test_locate_tolerates_unreadable_ligature():
    # طبقة نص فقدت ربط «لإ» فظهر مكانه �
    doc = _doc(["دائرة الشؤون ا\ufffdدارية", "مديرية \ufffd\ufffd\ufffd\ufffd\ufffd"])
    s = locate("دائرة الشؤون الإدارية", doc)
    assert s is not None and s.match == "normalized" and s.line_no == 1
    # سطر معظمه غير مقروء لا يُعدّ دليلاً على قيمة مختلفة
    assert locate("مديرية الحسابات", doc) is None or locate("مديرية الحسابات", doc).match == "approximate"


def test_priority_rule_detects_header_markers_only():
    from archive_ai.validate import detect_priority
    assert detect_priority(_doc(["سري وعاجل"] + LINES)) == "urgent_confidential"
    assert detect_priority(_doc(["عاجل"] + LINES)) == "urgent"
    # «سريان» و«يسري» ليست علامة سرية
    assert detect_priority(_doc(LINES + ["يسري هذا الأمر من تاريخه ويبدأ سريان العقد"])) is None
    rv = review_extraction(_ext(priority="urgent"), _doc(["سري وعاجل"] + LINES), today=TODAY)
    f = rv.fields["priority"]
    assert "priority_mismatch" in f.flags and f.suggestion == "urgent_confidential"
    rv = review_extraction(_ext(priority=None), _doc(["سري"] + LINES), today=TODAY)
    assert rv.fields["priority"].suggestion == "confidential"


def test_kind_and_summary_are_inferred_not_verified():
    rv = review_extraction(_ext(), _doc(), today=TODAY)
    assert rv.fields["document_kind"].inferred and rv.fields["summary"].inferred
    assert not rv.fields["document_kind"].needs_review       # لا يُحسب «يحتاج مراجعة» ولا ✔


def test_ocr_reference_numbers_flagged():
    rv = review_extraction(_ext(), _doc(method="ocr", conf=0.95), today=TODAY)
    assert "ocr_digits" in rv.fields["related_documents"].flags
    rv = review_extraction(_ext(), _doc(), today=TODAY)
    assert "ocr_digits" not in rv.fields["related_documents"].flags


def test_value_joined_with_arabic_comma_found_by_parts():
    s = locate("وزارة التخطيط النموذجية، دائرة الشؤون الإدارية", _doc())
    assert s is not None and s.match == "normalized"
