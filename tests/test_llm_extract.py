# -*- coding: utf-8 -*-
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from archive_ai.dates import parse_date
from archive_ai.extract import build_user_message, extract_fields, resolve_direction
from archive_ai.llm import LLMError, OllamaClient


class _Fake(BaseHTTPRequestHandler):
    reply = "{}"
    last_payload = None

    def do_POST(self):
        n = int(self.headers["Content-Length"])
        _Fake.last_payload = json.loads(self.rfile.read(n))
        body = json.dumps({"message": {"content": _Fake.reply}, "prompt_eval_count": 10,
                           "eval_count": 5}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


def _full(**kw):
    base = {k: None for k in ("document_number", "document_date", "sender", "recipient", "subject",
                              "priority", "department", "attachments")}
    base.update(summary="ملخص", document_kind="official_letter", related_documents=[])
    base.update(kw)
    return base


@pytest.fixture
def fake_ollama():
    srv = HTTPServer(("127.0.0.1", 0), _Fake)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{srv.server_port}"
    srv.shutdown()


def test_only_local_hosts_allowed():
    for bad in ["http://example.com:11434", "http://10.0.0.5:11434", "https://api.ollama.com"]:
        with pytest.raises(LLMError):
            OllamaClient(bad)
    OllamaClient("http://localhost:11434")


def test_system_proxy_is_ignored(fake_ollama, monkeypatch):
    # بروكسي وهمي غير موجود: لو استُخدم لفشل الطلب
    monkeypatch.setenv("HTTP_PROXY", "http://10.255.255.1:9")
    monkeypatch.setenv("http_proxy", "http://10.255.255.1:9")
    monkeypatch.delenv("NO_PROXY", raising=False)
    monkeypatch.delenv("no_proxy", raising=False)
    _Fake.reply = json.dumps(_full(document_kind="other"))
    out = extract_fields("نص", "m", OllamaClient(fake_ollama, timeout=5))
    assert out.error is None


def test_cloud_models_refused(fake_ollama):
    with pytest.raises(LLMError):
        OllamaClient(fake_ollama).chat_json("gemma4:31b-cloud", "s", "u", {})


def test_extract_sends_schema_and_deterministic_options(fake_ollama):
    _Fake.reply = json.dumps({
        "document_number": "٤٥/ت/٢٠٢٦", "document_date": "١٥/٣/٢٠٢٦", "sender": "وزارة",
        "recipient": "  ", "subject": "م/ طلب", "summary": "ملخص", "document_kind": "official_letter",
        "priority": None, "department": None, "attachments": "-", "related_documents": ["", "٣٣٠/ح"]})
    out = extract_fields("نص الكتاب", "qwen3.5:4b", OllamaClient(fake_ollama))
    p = _Fake.last_payload
    assert p["format"]["properties"]["document_kind"] and p["options"]["temperature"] == 0
    assert p["stream"] is False
    d = out.data
    assert d.document_number == "٤٥/ت/٢٠٢٦"          # لا تحويل للأرقام
    assert d.recipient is None and d.attachments is None   # قيم فارغة → null
    assert d.related_documents == ["٣٣٠/ح"]


def test_invalid_model_output_is_an_error_not_data(fake_ollama):
    _Fake.reply = "هذا ليس JSON"
    out = extract_fields("نص", "m", OllamaClient(fake_ollama))
    assert out.data is None and "لا يطابق" in out.error
    _Fake.reply = json.dumps(_full(document_kind="unknown_kind"))
    out = extract_fields("نص", "m", OllamaClient(fake_ollama))
    assert out.data is None
    _Fake.reply = json.dumps({"document_kind": "other", "summary": "x"})   # مفاتيح ناقصة
    out = extract_fields("نص", "m", OllamaClient(fake_ollama))
    assert out.data is None


def test_schema_requires_every_key():
    from archive_ai.schema import LLMExtraction
    req = set(LLMExtraction.model_json_schema()["required"])
    assert req == set(LLMExtraction.model_fields)


def test_unreachable_ollama_reports_error():
    out = extract_fields("نص", "m", OllamaClient("http://127.0.0.1:9", timeout=2))
    assert out.data is None and "تعذر الاتصال" in out.error


def test_long_text_is_truncated_keeping_head_and_tail():
    text = "رأس الكتاب " + "س" * 20000 + " التوقيع"
    msg, truncated = build_user_message(text, max_chars=9000)
    assert truncated and "رأس الكتاب" in msg and "التوقيع" in msg and len(msg) < 9200


def test_direction_from_own_org():
    own = ["وزارة التخطيط النموذجية"]
    assert resolve_direction("official_letter", "وزارة التخطيط النموذجية - دائرة الشؤون الإدارية",
                             "مديرية الحسابات العامة", own) == "outgoing_letter"
    assert resolve_direction("official_letter", "هيئة النزاهة", "وزارة التخطيط النموذجيه", own) \
        == "incoming_letter"
    assert resolve_direction("official_letter", "جهة أ", "جهة ب", own) == "official_letter"
    assert resolve_direction("circular", "وزارة التخطيط النموذجية", None, own) == "circular"
    assert resolve_direction("official_letter", "x", "y", []) == "official_letter"


@pytest.mark.parametrize("text,iso", [
    ("١٥/٣/٢٠٢٦", "2026-03-15"), ("2026/05/20", "2026-05-20"), ("12 April 2026", "2026-04-12"),
    ("November 3, 2026", "2026-11-03"), ("١٥ آذار ٢٠٢٦", "2026-03-15"),
    ("١٩ تشرين الثاني ٢٠٢٦", "2026-11-19"), ("٢ كانون الثاني ٢٠٢٦", "2026-01-02"),
    ("15 مارس 2026", "2026-03-15"), ("٣ / ١١ / ٢٠٢٦", "2026-11-03"),
])
def test_parse_date(text, iso):
    assert parse_date(text)[0] == iso


def test_parse_date_rejects_invalid_and_hijri():
    assert parse_date("31/2/2026")[0] is None
    iso, note = parse_date("١٤٤٧/٩/١ هـ")
    assert iso is None and "هجري" in note
