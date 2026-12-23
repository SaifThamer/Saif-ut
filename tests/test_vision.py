# -*- coding: utf-8 -*-
"""القراءة البصرية المعمّقة: متى تُستدعى، وكيف تُدمج قراءتها دون اختراع (نموذج وهمي، بيانات وهمية)."""
import os
import sys

import numpy as np
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from archive_ai import pipeline, vision  # noqa: E402
from archive_ai.validate import DocumentReview, FieldReview  # noqa: E402


def _review(**vals):
    base = {"document_number": "ع/ص/12345", "document_date": "2026/3/15", "sender": "دائرة نموذجية",
            "recipient": "قسم نموذجي", "subject": "اعمام"}
    base.update(vals)
    rv = DocumentReview.__new__(DocumentReview)
    rv.fields = {k: FieldReview(name=k, value=v, normalized="2026-03-15" if k == "document_date" and v else None)
                 for k, v in base.items()}
    rv.warnings = []
    return rv


# ------------------------------------------------------------ متى يُستدعى النموذج
def test_clear_letter_does_not_call_the_model():
    assert vision.needs_vision(_review()) == []


@pytest.mark.parametrize("field,value", [
    ("document_number", None), ("document_number", "ع/ص"), ("document_number", "حس/09/14"),
    ("document_number", "ع/ص/12٣45"), ("document_number", "عص/rr/v 123"),
    ("document_date", None), ("document_date", "1/6/7017"),
    ("sender", None), ("recipient", ""), ("subject", None),
])
def test_missing_or_doubtful_fields_call_the_model(field, value):
    assert field in vision.needs_vision(_review(**{field: value}))


# ------------------------------------------------------------ ترتيب رقم الكتاب
@pytest.mark.parametrize("raw,tidy", [
    ("٧٠٦٨٨/حس", "حس/٧٠٦٨٨"), ("حس ٥٩٨١٤/", "حس/٥٩٨١٤"), ("تخ/قح/٩٤٨٣٨/", "تخ/قح/٩٤٨٣٨"),
    ("ع/ص / 29385", "ع/ص / 29385"), ("12345", "12345"),
])
def test_tidy_number_only_reorders(raw, tidy):
    assert vision.tidy_number(raw) == tidy


# ------------------------------------------------------------ الدمج الآمن
SEEN = "\n".join(["وزارة الموارد النموذجية", "دائرة الشؤون النموذجية", "العدد : ٧٠٦٨٨/حس",
                  "التاريخ : ٢٠٢٦/١١/٧", "الى / قسم الحسابات النموذجي", "م/ تزويد بمعلومات"])


def test_empty_fields_are_filled_and_flagged():
    rv = _review(document_number=None, document_date="7/11/7077", recipient=None, subject=None)
    need = vision.needs_vision(rv)
    changed = vision.apply(rv, SEEN, need)
    f = rv.fields
    assert set(changed) == {"document_number", "document_date", "recipient", "subject"}
    assert f["document_number"].value == "حس/٧٠٦٨٨" and vision.FLAG in f["document_number"].flags
    assert f["document_date"].normalized == "2026-11-07" and vision.FLAG in f["document_date"].flags
    assert "7/11/7077" in " ".join(f["document_date"].notes)
    assert f["recipient"].value == "قسم الحسابات النموذجي"
    assert f["subject"].value == "تزويد بمعلومات"
    assert f["sender"].value == "دائرة نموذجية"                 # لم يكن ناقصاً: لا يُمس


def test_existing_number_is_never_replaced_only_suggested():
    rv = _review(document_number="حس/09/14")
    vision.apply(rv, SEEN, vision.needs_vision(rv))
    n = rv.fields["document_number"]
    assert n.value == "حس/09/14" and n.suggestion == "حس/٧٠٦٨٨" and vision.FLAG_SUGGEST in n.flags


def test_valid_date_gets_only_a_suggestion_when_the_model_reads_another():
    rv = _review(document_number=None, document_date="٢٠٢٦/١/٧")
    rv.fields["document_date"].normalized = "2026-01-07"
    vision.apply(rv, SEEN, vision.needs_vision(rv))
    d = rv.fields["document_date"]
    assert d.value == "٢٠٢٦/١/٧" and d.suggestion == "٢٠٢٦/١١/٧"


def test_implausible_model_date_is_rejected():
    rv = _review(document_date=None)
    vision.apply(rv, "التاريخ : ٢٠٩٩/١/١\nالعدد : ١٢٣٤٥", ["document_date"])
    assert rv.fields["document_date"].value is None


def test_nothing_read_changes_nothing():
    rv = _review(document_number=None)
    assert vision.apply(rv, "", ["document_number"]) == []
    assert rv.fields["document_number"].value is None


# ------------------------------------------------------------ داخل القراءة الكاملة (نموذج وهمي)
class FakeClient:
    calls = []

    def __init__(self, *a, **k):
        self.base_url = "http://127.0.0.1:1"

    def is_available(self):
        return True

    def list_models(self):
        return [vision.VISION_MODEL]

    def _request(self, path, payload=None, timeout=None):
        FakeClient.calls.append((path, payload))
        assert payload["messages"][0]["images"]                   # الصورة تُرسل إلى الخادم المحلي فقط
        return {"message": {"content": SEEN}}


def _letter_png(path):
    import cv2
    img = np.full((1400, 1000, 3), 255, np.uint8)
    cv2.putText(img, "SYNTHETIC", (80, 200), cv2.FONT_HERSHEY_SIMPLEX, 2, (0, 0, 0), 3)
    cv2.imwrite(str(path), img)


def test_vision_pass_runs_only_for_doubtful_letters(tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline, "OllamaClient", FakeClient)
    FakeClient.calls = []
    p = tmp_path / "l.png"
    _letter_png(p)
    doc = type("D", (), {"pages": [type("P", (), {"rotation": 0})()]})()
    s = pipeline.EngineSettings(use_vision=True)
    warnings = []
    rv = _review()
    pipeline._vision_pass(str(p), doc, rv, s, warnings, lambda *a: None)
    assert FakeClient.calls == [] and warnings == []              # كتاب واضح: لا استدعاء
    rv = _review(document_number=None, subject=None)
    pipeline._vision_pass(str(p), doc, rv, s, warnings, lambda *a: None)
    assert len(FakeClient.calls) == 1 and FakeClient.calls[0][0] == "/api/chat"
    assert rv.fields["document_number"].value == "حس/٧٠٦٨٨"
    assert rv.fields["subject"].value == "تزويد بمعلومات"
    assert any("القراءة البصرية" in w for w in warnings)


def test_vision_pass_reports_missing_model(tmp_path, monkeypatch):
    class NoModel(FakeClient):
        def list_models(self):
            return []
    monkeypatch.setattr(pipeline, "OllamaClient", NoModel)
    p = tmp_path / "l.png"
    _letter_png(p)
    doc = type("D", (), {"pages": [type("P", (), {"rotation": 0})()]})()
    warnings, rv = [], _review(document_number=None)
    pipeline._vision_pass(str(p), doc, rv, pipeline.EngineSettings(use_vision=True), warnings,
                          lambda *a: None)
    assert rv.fields["document_number"].value is None and "غير مثبت" in warnings[0]


def test_header_crop_is_top_third_and_respects_rotation(tmp_path):
    from PIL import Image
    p = tmp_path / "r.png"
    Image.new("RGB", (600, 900), "white").save(p)
    import io
    im = Image.open(io.BytesIO(vision.header_png(str(p))))
    assert im.width == vision.IMAGE_WIDTH and abs(im.height - int(900 * 0.33) * vision.IMAGE_WIDTH / 600) <= 2
    im = Image.open(io.BytesIO(vision.header_png(str(p), rotation=90)))   # الصفحة عرضية بعد التدوير
    assert abs(im.height - int(600 * 0.33) * vision.IMAGE_WIDTH / 900) <= 2


def test_settings_from_config():
    s = pipeline.EngineSettings.from_config({"use_vision": True})
    assert s.use_vision and s.vision_model == vision.VISION_MODEL
    assert pipeline.EngineSettings.from_config({}).use_vision is False
