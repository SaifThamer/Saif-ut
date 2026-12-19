# -*- coding: utf-8 -*-
"""إدارة إعدادات البرنامج (مفتاح API والنموذج المستخدم) - تُحفظ محليًا في config.json"""

import json
import os

import paths

CONFIG_FILE = paths.CONFIG_NAME

DEFAULT_CONFIG = {
    "api_key": "",
    "model": "claude-sonnet-5",
    # الاستخراج السحابي (Anthropic) معطّل ومخفي افتراضياً؛ الكود باقٍ ولا يُستدعى إلا إن فُعّل صراحة
    "cloud_ai_enabled": False,
    # المحرك المحلي (archive_ai) — لا يتصل بأي خادم خارجي
    # الاستخراج السريع بالقواعد يعمل دائماً. النموذج اللغوي (أبطأ ويحتاج حزمة نموذج) تحسين اختياري.
    "use_local_llm": False,
    "local_model": "",            # فارغ = النموذج الافتراضي في archive_ai.pipeline
    "own_org_names": [],          # أسماء جهتنا: لتمييز الصادر عن الوارد
    "ollama_url": "http://127.0.0.1:11434",
    "tesseract_cmd": "",
    "tessdata_dir": "",
    # محرك القراءة الضوئية: auto (قارئ ويندوز إن كان مفعّلاً للعربية، وإلا Tesseract) | tesseract | windows
    # auto هو الافتراضي لأن قارئ ويندوز تفوّق في القياس (docs/FAST_EXTRACTION_AR.md)
    "ocr_engine": "auto",
    "theme": "light",             # مظهر الواجهة: light | dark
}


def get_config_path():
    """مسار الإعدادات في مجلد بيانات المستخدم الدائم (انظر paths.py)"""
    return paths.get_config_path()


def load_config():
    path = get_config_path()
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                cfg = json.load(f)
                merged = DEFAULT_CONFIG.copy()
                merged.update(cfg)
                return merged
        except Exception:
            return DEFAULT_CONFIG.copy()
    return DEFAULT_CONFIG.copy()


def save_config(cfg):
    path = get_config_path()
    with open(path, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
