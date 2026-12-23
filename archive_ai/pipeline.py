# -*- coding: utf-8 -*-
"""
خط المعالجة الكامل لمستند واحد: قراءة/OCR ← استخراج محلي ← تحقق ← كشف تكرار.
لا يحفظ شيئاً؛ الحفظ يتم من الواجهة بعد مراجعة المستخدم (store.save_reviewed).

عند تعذّر تشغيل النموذج اللغوي المحلي (Ollama غير مثبت أو النموذج غير موجود) لا يتوقف
البرنامج: يُعرض النص المقروء مع ما يجده المستخرج القاعدي (الرقم والتاريخ فقط) وتنبيه واضح.
"""

import os
import shutil
import sys
import threading
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional

from .arabic import normalize_for_search
from .extract import ExtractionOutcome, extract_fields
from .llm import OllamaClient
from .vision import VISION_MODEL
from .ocr import TesseractEngine
from .reader import ReaderOptions, read_document
from .heuristics import extract_heuristic, merge
from .schema import LLMExtraction
from .validate import DocumentReview, find_duplicates, review_extraction, sha256_file

# اختير بالقياس (docs/PHASE3_LLM_REPORT_AR.md): أعلى دقة إجمالية بذاكرة ~5.2GB. لأجهزة 8GB: qwen3.5:4b
DEFAULT_LOCAL_MODEL = "qwen2.5:7b"
DEFAULT_OLLAMA_URL = "http://127.0.0.1:11434"


@dataclass
class EngineSettings:
    model: str = DEFAULT_LOCAL_MODEL
    ollama_url: str = DEFAULT_OLLAMA_URL
    own_org_names: List[str] = field(default_factory=list)
    tesseract_cmd: Optional[str] = None
    tessdata_dir: Optional[str] = None
    ocr_langs: str = "ara+eng"
    read_mode: str = "auto"
    use_llm: bool = False             # الافتراضي: الاستخراج السريع بالقواعد فقط
    # القراءة البصرية المعمّقة للكتب الصعبة فقط (انظر archive_ai/vision.py)
    use_vision: bool = False
    vision_model: str = VISION_MODEL
    # محرك القراءة الضوئية: tesseract (المرفق) | windows (المدمج في ويندوز) | auto (ويندوز إن توفر)
    ocr_engine: str = "tesseract"
    auto_rotate: bool = True          # تصحيح الصفحات المقلوبة/المدوّرة آلياً
    # تدوير يختاره المستخدم من نافذة المراجعة {رقم الصفحة: 0|90|180|270}؛ لا يُحفظ في الإعدادات
    rotations: Dict[int, int] = field(default_factory=dict)

    @classmethod
    def from_config(cls, cfg: dict):
        names = cfg.get("own_org_names") or []
        if isinstance(names, str):
            names = [n.strip() for n in names.replace("،", "\n").splitlines() if n.strip()]
        return cls(model=cfg.get("local_model") or DEFAULT_LOCAL_MODEL,
                   ollama_url=cfg.get("ollama_url") or DEFAULT_OLLAMA_URL,
                   own_org_names=names, use_llm=bool(cfg.get("use_local_llm")),
                   use_vision=bool(cfg.get("use_vision")),
                   vision_model=cfg.get("vision_model") or VISION_MODEL,
                   tesseract_cmd=cfg.get("tesseract_cmd") or None,
                   tessdata_dir=cfg.get("tessdata_dir") or None,
                   ocr_engine=cfg.get("ocr_engine") or "tesseract",
                   auto_rotate=cfg.get("auto_rotate", True) is not False)


def make_ocr_engine(settings: "EngineSettings"):
    """يرجع (المحرك أو None، تحذيرات). عند تعذر المحرك المطلوب يُستخدم البديل مع تحذير صريح."""
    warnings = []
    want = settings.ocr_engine or "tesseract"
    if want in ("windows", "auto"):
        from .win_ocr import INSTALL_HINT, WindowsOcrEngine
        win = WindowsOcrEngine()
        if win.is_available():
            return win, warnings
        if want == "windows":
            warnings.append("قارئ ويندوز للعربية غير متاح، فاستُخدم Tesseract. " + INSTALL_HINT)
    cmd, tessdata = find_tesseract(settings)
    eng = TesseractEngine(langs=settings.ocr_langs, tesseract_cmd=cmd, tessdata_dir=tessdata)
    if not eng.is_available():
        warnings.append("محرك OCR (Tesseract) غير موجود: ستُقرأ ملفات PDF النصية فقط.")
        return None, warnings
    return eng, warnings


def app_base_dir():
    """مجلد البرنامج: بجانب ملف EXE عند التوزيع، أو جذر المستودع عند التطوير."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def find_tesseract(settings: EngineSettings):
    """يبحث عن tesseract والنماذج: الإعداد الصريح ← المجلد المرفق مع البرنامج ← PATH."""
    base = app_base_dir()
    exe = "tesseract.exe" if os.name == "nt" else "tesseract"
    cmd = settings.tesseract_cmd
    if not cmd:
        bundled = os.path.join(base, "tesseract", exe)
        cmd = bundled if os.path.exists(bundled) else shutil.which("tesseract")
    tessdata = settings.tessdata_dir
    if not tessdata:
        for cand in (os.path.join(base, "models", "tessdata"), os.path.join(base, "tessdata")):
            if os.path.exists(os.path.join(cand, "ara.traineddata")):
                tessdata = cand
                break
    return cmd, tessdata


@dataclass
class AnalysisResult:
    path: str
    sha256: str
    doc: object
    outcome: Optional[ExtractionOutcome]
    review: DocumentReview
    used_llm: bool
    warnings: List[str] = field(default_factory=list)


def _rules_only(text) -> LLMExtraction:
    """الاستخراج السريع: كل الحقول من تخطيط الكتاب بالقواعد (أجزاء من الثانية، بلا نموذج)."""
    return extract_heuristic(text)


def _model_present(client, model):
    try:
        names = set(client.list_models())
    except Exception:
        return True                    # نترك extract_fields يبلّغ عن الخطأ بدقة
    return model in names or (":" not in model and model + ":latest" in names)


def _vision_pass(path, doc, review, settings, warnings, report, cancel_event=None):
    """القراءة البصرية المعمّقة لما تركته القراءة الأساسية فارغاً أو مشكوكاً فيه (انظر vision.py)."""
    from . import vision
    need = vision.needs_vision(review)
    if not need or (cancel_event is not None and cancel_event.is_set()):
        return
    client = OllamaClient(settings.ollama_url, timeout=900)
    if not client.is_available():
        warnings.append("القراءة البصرية المعمّقة مفعّلة لكن خدمة النموذج المحلي لا تعمل؛ "
                        "اكتفى البرنامج بالقراءة الأساسية.")
        return
    if not _model_present(client, settings.vision_model):
        warnings.append(f"نموذج القراءة البصرية «{settings.vision_model}» غير مثبت؛ نزّله من الإعدادات.")
        return
    report("vision", 0, 1, "قراءة بصرية معمّقة لأعلى الكتاب (قد تستغرق دقيقة أو أكثر)")
    try:
        png = vision.header_png(path, getattr(doc.pages[0], "rotation", 0) or 0)
        text = vision.transcribe(client, settings.vision_model, png)
        changed = vision.apply(review, text, need)
    except Exception as e:
        warnings.append(f"تعذّرت القراءة البصرية المعمّقة: {e}")
        return
    if changed:
        warnings.append("أُكملت أو اقتُرحت بالقراءة البصرية المعمّقة (راجعها): " + "، ".join(
            {"document_number": "رقم الكتاب", "document_date": "التاريخ", "sender": "الجهة",
             "recipient": "الى", "subject": "عنوان الكتاب"}.get(f, f) for f in changed))


def analyze(path, settings: EngineSettings, existing=(), progress: Optional[Callable] = None,
            cancel_event: Optional[threading.Event] = None, client=None) -> AnalysisResult:
    """progress(stage, current, total, message)"""
    def report(stage, cur, total, msg):
        if progress:
            progress(stage, cur, total, msg)

    warnings = []
    report("hash", 0, 1, "حساب بصمة الملف")
    sha = sha256_file(path)

    engine, eng_warnings = make_ocr_engine(settings)
    warnings.extend(eng_warnings)
    doc = read_document(path, engine, ReaderOptions(mode=settings.read_mode,
                                                  auto_rotate=settings.auto_rotate,
                                                  rotations=dict(settings.rotations or {})),
                        progress=lambda i, n, st: report("read", i, n, f"قراءة الصفحة {i} من {n}"),
                        cancel_event=cancel_event)
    if doc.cancelled:
        raise InterruptedError("أُلغيت المعالجة")
    text = doc.text

    outcome, ext, used_llm = None, None, False
    if settings.use_llm and text.strip():
        report("llm", 0, 1, "استخراج الحقول بالنموذج المحلي")
        client = client or OllamaClient(settings.ollama_url)
        if not client.is_available():
            warnings.append("خدمة النموذج المحلي (Ollama) لا تعمل: استُخدم الاستخراج السريع "
                            "بالقواعد.")
        elif not _model_present(client, settings.model):
            warnings.append(f"النموذج المحلي «{settings.model}» غير مثبت: استُخدم الاستخراج "
                            "السريع بالقواعد.")
        else:
            outcome = extract_fields(text, settings.model, client=client)
            if outcome.error:
                warnings.append("تعذّر الاستخراج بالنموذج المحلي: " + outcome.error)
            else:
                # ما تركه النموذج فارغاً يُكمَّل من القواعد (قيم منسوخة حرفياً من النص)
                ext, used_llm = merge(outcome.data, _rules_only(text)), True
                warnings.extend(outcome.warnings)
    if cancel_event is not None and cancel_event.is_set():
        raise InterruptedError("أُلغيت المعالجة")
    if ext is None:
        ext = _rules_only(text)
    if not text.strip():
        warnings.append("لم يُستخرج أي نص من الملف.")

    report("validate", 0, 1, "التحقق من الحقول")
    review = review_extraction(ext, doc, settings.own_org_names)
    if settings.use_vision and doc.pages:
        _vision_pass(path, doc, review, settings, warnings, report, cancel_event)
    review.duplicates = find_duplicates(sha, review, normalize_for_search(text), existing)
    review.warnings.extend(warnings)
    report("done", 1, 1, "اكتمل")
    return AnalysisResult(path, sha, doc, outcome, review, used_llm, warnings)
