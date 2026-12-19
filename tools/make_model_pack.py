# -*- coding: utf-8 -*-
"""
إنشاء حزمة نموذج لغوي للتوزيع دون إنترنت (على جهاز فيه إنترنت و Ollama):

    ollama pull <model>
    python tools/make_model_pack.py <model> <مجلد الحزمة> [--models-dir <مجلد نماذج Ollama>]

مجلد نماذج Ollama الافتراضي: OLLAMA_MODELS إن عُيّن، وإلا ~/.ollama/models.
تُنسخ الحزمة (مجلد model_pack) إلى USB بجانب ملف التثبيت، أو تُثبّت من الإعدادات.
"""

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from archive_ai import model_pack  # noqa: E402
from archive_ai.llm import OllamaClient  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("model")
    ap.add_argument("out_dir")
    ap.add_argument("--models-dir", default=os.environ.get("OLLAMA_MODELS")
                    or os.path.join(os.path.expanduser("~"), ".ollama", "models"))
    ap.add_argument("--note")
    a = ap.parse_args()
    try:
        version = OllamaClient().version()
    except Exception:
        version = None
    meta = model_pack.create_pack(a.models_dir, a.model, a.out_dir, ollama_version=version,
                                  note=a.note, progress=print)
    print(f"✔ {meta['model']}: {len(meta['files'])} ملفات، {meta['total_bytes'] / 1e9:.2f} GB "
          f"(Ollama {version or 'غير معروف'})")


if __name__ == "__main__":
    main()
