# -*- coding: utf-8 -*-
import json

import pymupdf
import pytest

from archive_ai import pipeline
from archive_ai.extract import ExtractionOutcome
from archive_ai.validate import ExistingRecord
from conftest import ARABIC_FONT as NASKH, html_page

pytestmark = pytest.mark.skipif(NASKH is None, reason="خط عربي غير متوفر")


def _pdf(tmp_path):
    path = str(tmp_path / "letter.pdf")
    doc = pymupdf.open()
    html_page(doc, '<div dir="rtl" style="font-family:F">' + "<p>وزارة التخطيط النموذجية</p><p>العدد: 45/ت/2026</p>"
                   "<p>التاريخ: 15/3/2026</p><p>إلى/ مديرية الحسابات العامة</p>"
                   "<p>م/ صيانة المباني</p><p>نرجو الموافقة على صيانة المباني الحكومية التابعة لنا.</p></div>", NASKH)
    doc.save(path)
    return path


class FakeClient:
    def __init__(self, up=True, models=("m:1",), reply=None):
        self.up, self.models, self.reply = up, list(models), reply

    def is_available(self):
        return self.up

    def list_models(self):
        return self.models


def test_falls_back_to_rules_when_ollama_down(tmp_path):
    path = _pdf(tmp_path)
    s = pipeline.EngineSettings(use_llm=True, model="m:1")
    r = pipeline.analyze(path, s, client=FakeClient(up=False))
    assert not r.used_llm
    assert any("Ollama" in w for w in r.review.warnings)
    assert r.review.fields["document_number"].value == "45/ت/2026"
    assert r.review.fields["document_date"].normalized == "2026-03-15"
    # الاستخراج السريع يملأ بقية الحقول من النص نفسه
    assert r.review.fields["subject"].value == "صيانة المباني"
    assert r.review.fields["recipient"].value == "مديرية الحسابات العامة"


def test_missing_model_warns(tmp_path):
    r = pipeline.analyze(_pdf(tmp_path), pipeline.EngineSettings(use_llm=True, model="absent:1"),
                         client=FakeClient(models=["other:1"]))
    assert not r.used_llm and any("غير مثبت" in w for w in r.review.warnings)


def test_llm_path_and_duplicates(tmp_path, monkeypatch):
    path = _pdf(tmp_path)
    data = dict(document_number="45/ت/2026", document_date="15/3/2026",
                sender="وزارة التخطيط النموذجية", recipient="مديرية الحسابات العامة",
                subject="صيانة المباني", summary="طلب صيانة", document_kind="official_letter",
                priority=None, department=None, attachments=None, related_documents=[])
    from archive_ai.schema import LLMExtraction

    def fake_extract(text, model, client=None, num_ctx=8192):
        return ExtractionOutcome(LLMExtraction.model_validate(data), model, 1.0)
    monkeypatch.setattr(pipeline, "extract_fields", fake_extract)
    s = pipeline.EngineSettings(use_llm=True, model="m:1", own_org_names=["وزارة التخطيط النموذجية"])
    existing = [ExistingRecord(9, document_number="45/ت/2026", document_date="2026-03-15")]
    stages = []
    r = pipeline.analyze(path, s, existing=existing, client=FakeClient(),
                         progress=lambda st, c, n, m: stages.append(st))
    assert r.used_llm and r.review.document_type == "outgoing_letter"
    assert r.review.fields["sender"].source.match == "exact"
    assert [d.record_id for d in r.review.duplicates] == [9]
    assert stages[0] == "hash" and stages[-1] == "done" and "llm" in stages


def test_settings_from_config():
    s = pipeline.EngineSettings.from_config({"own_org_names": "وزارة أ، وزارة ب", "local_model": "x"})
    assert s.own_org_names == ["وزارة أ", "وزارة ب"] and s.model == "x"


def test_default_fast_mode_fills_fields_without_llm(tmp_path):
    """الوضع الافتراضي: لا نموذج لغوي، ومع ذلك تُملأ الحقول من القواعد."""
    class NoCall:
        def __getattr__(self, name):
            raise AssertionError("يجب ألا يُستدعى النموذج في الوضع السريع")
    r = pipeline.analyze(_pdf(tmp_path), pipeline.EngineSettings(), client=NoCall())
    assert not r.used_llm
    f = r.review.fields
    assert f["recipient"].value and f["subject"].value
    assert r.review.warnings == [] or not any("Ollama" in w for w in r.review.warnings)
