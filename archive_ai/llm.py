# -*- coding: utf-8 -*-
"""
عميل Ollama المحلي (بلا اعتماديات خارجية).

ضمانات الخصوصية:
- يقبل عنواناً محلياً فقط (127.0.0.1 / localhost / ::1)؛ أي عنوان آخر يُرفض.
- يتجاوز إعدادات البروكسي في النظام (HTTP_PROXY…) حتى لا يخرج أي نص من الجهاز.
- لا يستدعي أي خدمة سحابية من Ollama (النماذج «cloud» مرفوضة بالاسم).
"""

import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from urllib.parse import urlparse

LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}
DEFAULT_URL = "http://127.0.0.1:11434"


class LLMError(Exception):
    pass


@dataclass
class LLMResult:
    content: str
    model: str
    seconds: float
    prompt_tokens: int
    output_tokens: int


class OllamaClient:
    def __init__(self, base_url=DEFAULT_URL, timeout=600):
        host = urlparse(base_url).hostname
        if host not in LOCAL_HOSTS:
            raise LLMError(f"عنوان Ollama يجب أن يكون محلياً فقط، والمعطى: {host}")
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        # ProxyHandler({}) = تجاهل أي بروكسي مضبوط في النظام
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def _request(self, path, payload=None, timeout=None):
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        req = urllib.request.Request(self.base_url + path, data=data,
                                     headers={"Content-Type": "application/json"},
                                     method="POST" if data else "GET")
        try:
            with self._opener.open(req, timeout=timeout or self.timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "ignore")
            raise LLMError(f"خطأ من Ollama ({e.code}): {body[:300]}")
        except (urllib.error.URLError, ConnectionError, TimeoutError) as e:
            raise LLMError(f"تعذر الاتصال بـ Ollama المحلي ({self.base_url}): {e}")

    def version(self):
        return self._request("/api/version", timeout=5).get("version")

    def list_models(self):
        return [m["name"] for m in self._request("/api/tags", timeout=10).get("models", [])]

    def is_available(self):
        try:
            self.version()
            return True
        except LLMError:
            return False

    def chat_json(self, model, system, user, schema, num_ctx=8192, keep_alive="10m",
                  num_predict=1024, seed=7):
        """محادثة واحدة بمخرجات مقيدة بـ JSON Schema (Structured Outputs)."""
        if "cloud" in model:
            raise LLMError("النماذج السحابية غير مسموحة.")
        payload = {
            "model": model,
            "messages": [{"role": "system", "content": system},
                         {"role": "user", "content": user}],
            "format": schema,
            "stream": False,
            "think": False,          # نماذج التفكير: لا نريد نص تفكير يستهلك الوقت
            "keep_alive": keep_alive,
            "options": {"temperature": 0, "seed": seed, "num_ctx": num_ctx,
                        "num_predict": num_predict},
        }
        t0 = time.perf_counter()
        try:
            out = self._request("/api/chat", payload)
        except LLMError as e:
            if "think" in str(e).lower():   # نموذج لا يدعم الخيار think
                payload.pop("think")
                out = self._request("/api/chat", payload)
            else:
                raise
        return LLMResult(content=out.get("message", {}).get("content", ""), model=model,
                         seconds=time.perf_counter() - t0,
                         prompt_tokens=out.get("prompt_eval_count", 0),
                         output_tokens=out.get("eval_count", 0))
