# -*- coding: utf-8 -*-
"""
تشغيل خادم Ollama المرفق مع البرنامج محلياً.

- يُشغَّل فقط على 127.0.0.1 (لا يُفتح للشبكة).
- OLLAMA_NO_CLOUD=1: يعطّل ميزات Ollama السحابية (تحققنا من رسالة السجل
  "Ollama cloud disabled: true" على الإصدار المختبر).
- مجلد النماذج خاص بالبرنامج داخل مجلد بيانات المستخدم، فلا يختلط بتثبيت Ollama آخر.
- إن كان Ollama يعمل مسبقاً على الجهاز نستخدمه كما هو (عميلنا يرفض النماذج السحابية ويتصل محلياً فقط).
- النسخة المرفقة هي الحزمة المستقلة (ollama-windows-amd64.zip) التي لا تحتوي برنامج التحديث التلقائي.
"""

import os
import shutil
import subprocess
import time

import paths

from .llm import OllamaClient

DEFAULT_PORT = 11434


def models_dir():
    return os.path.join(paths.get_data_dir(), "ollama_models")


def find_ollama(base_dir):
    exe = "ollama.exe" if os.name == "nt" else "ollama"
    for cand in (os.path.join(base_dir, "ollama", exe), os.path.join(base_dir, "ollama", "bin", exe)):
        if os.path.isfile(cand):
            return cand
    return shutil.which("ollama")


def server_env(port=DEFAULT_PORT, models=None):
    env = dict(os.environ)
    env.update({
        "OLLAMA_HOST": f"127.0.0.1:{port}",
        "OLLAMA_MODELS": os.path.abspath(models or models_dir()),   # Ollama يرفض المسار النسبي
        "OLLAMA_NO_CLOUD": "1",
        "OLLAMA_NOPRUNE": "1",           # لا يحذف ملفات النماذج عند البدء
        "OLLAMA_KEEP_ALIVE": "10m",
        "OLLAMA_MAX_LOADED_MODELS": "1",
        "OLLAMA_NUM_PARALLEL": "1",
    })
    for k in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy", "ALL_PROXY"):
        env.pop(k, None)                  # لا حاجة لأي اتصال خارجي
    return env


class OllamaRuntime:
    def __init__(self, base_dir, port=DEFAULT_PORT, models=None):
        self.base_dir = base_dir
        self.port = port
        self.models = os.path.abspath(models or models_dir())
        self.proc = None
        self.client = OllamaClient(f"http://127.0.0.1:{port}")

    def status(self):
        if self.client.is_available():
            return "running"
        return "stopped" if find_ollama(self.base_dir) else "missing"

    def ensure_running(self, timeout=30):
        """يرجع True إن كان الخادم يعمل (مسبقاً أو بعد تشغيله)."""
        if self.client.is_available():
            return True
        exe = find_ollama(self.base_dir)
        if not exe:
            return False
        os.makedirs(self.models, exist_ok=True)
        log = open(os.path.join(paths.get_data_dir(), "ollama_server.log"), "ab")
        kwargs = {}
        if os.name == "nt":
            kwargs["creationflags"] = 0x08000000      # CREATE_NO_WINDOW
        self.proc = subprocess.Popen([exe, "serve"], env=server_env(self.port, self.models),
                                     stdout=log, stderr=log, stdin=subprocess.DEVNULL, **kwargs)
        deadline = time.time() + timeout
        while time.time() < deadline:
            if self.proc.poll() is not None:
                return False
            if self.client.is_available():
                return True
            time.sleep(0.5)
        return False

    def stop(self):
        """يوقف الخادم إن كنا نحن من شغّله فقط."""
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(10)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        self.proc = None


_SHARED = {}


def shared(base_dir):
    """نسخة واحدة للبرنامج كله: من يشغّل الخادم (البدء أو الإعدادات) يوقفه البرنامج عند الإغلاق."""
    key = os.path.abspath(base_dir)
    if key not in _SHARED:
        _SHARED[key] = OllamaRuntime(base_dir)
    return _SHARED[key]


def install_bundled_pack(base_dir, models=None, progress=None):
    """إن وُجد مجلد model_pack بجانب البرنامج ولم يكن نموذجه مثبتاً: يتحقق منه ويثبته.
    يرجع اسم النموذج المثبت أو None."""
    from . import model_pack
    pack = os.path.join(base_dir, "model_pack")
    if not os.path.isfile(os.path.join(pack, "pack.json")):
        return None
    meta = model_pack.read_pack(pack)
    models = models or models_dir()
    if model_pack.verify_installed(models, meta["model"])[0]:
        return None
    return model_pack.install_pack(pack, models, progress=progress)
