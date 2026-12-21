# -*- coding: utf-8 -*-
"""
محرك التحقق (Validation Engine).

لكل حقل استخرجه النموذج اللغوي:
  - أين ورد في المستند (رقم الصفحة، السطر، موقعه في الصورة، طريقة القراءة، ثقة OCR للسطر)؛
  - هل هو موجود حرفياً في النص؟ (إن لم يوجد → احتمال استنتاج أو اختراع)؛
  - هل صيغته صحيحة؟ (التواريخ تُحوَّل بالكود)؛
  - هل يتفق مع المستخرج القاعدي المستقل؟
  - هل يحتاج مراجعة إلزامية؟
ثم كشف التكرار مقابل السجلات الموجودة.

**مبدأ:** ثقة OCR رقم فعلي من محرك القراءة لكل سطر. أما «ثقة الاستخراج» فلا نأخذها من النموذج
اللغوي؛ نعرض بدلها مؤشرات قابلة للتحقق (موجود في النص؟ يتفق مع القواعد؟ صيغته صالحة؟).
"""

import hashlib
import re
from dataclasses import dataclass, field
from datetime import date
from typing import Iterable, List, Optional, Tuple

from .arabic import clean_text, normalize_for_search, to_ascii_digits
from .dates import parse_date
from .extract import resolve_direction
from .models import DocumentText
from .rules import find_date_candidates, find_number_candidates
from .schema import LLMExtraction

LOW_OCR_CONFIDENCE = 0.80
KEY_FIELDS = ("document_number", "document_date", "sender", "subject")
TEXT_FIELDS = ("document_number", "document_date", "sender", "recipient", "subject",
               "department", "attachments")

MESSAGES = {
    "missing": "لم يُعثر على قيمة لهذا الحقل",
    "missing_number": "لم يُعثر على رقم للكتاب — تأكد أن الكتاب فعلاً بلا رقم",
    "not_in_text": "القيمة غير موجودة في نص المستند — قد تكون مستنتجة أو مخترعة",
    "approximate_source": "القيمة تشبه نصاً في المستند لكنها لا تطابقه حرفياً",
    "ocr_digits": "رقم مقروء ضوئياً (OCR) — قارنه بالصورة الأصلية؛ قراءة الأرقام الهندية غير موثوقة",
    "low_ocr_confidence": "ثقة القراءة الضوئية لهذا السطر منخفضة",
    "bad_date": "تعذر تحويل التاريخ",
    "future_date": "التاريخ في المستقبل",
    "old_date": "التاريخ أقدم من 50 سنة",
    "rule_mismatch": "القيمة تختلف عمّا وُجد بجانب التسمية في الترويسة",
    "rule_suggestion": "لم يحدد النموذج قيمة، لكن وُجدت قيمة بجانب التسمية في الترويسة",
    "number_is_reference": "رقم الكتاب يطابق رقم كتاب مشار إليه — قد يكون رقم الكتاب السابق",
    "same_sender_recipient": "الجهة المرسلة والمستلمة متطابقتان",
    "unreadable_chars": "القيمة تحتوي محارف غير مقروءة (�)",
    "priority_not_stated": "الأولوية غير مذكورة صراحة في النص",
    "priority_mismatch": "الترويسة تذكر أولوية/سرية مختلفة عمّا استخرجه النموذج",
    "vision_read": "قُرئت بالقراءة البصرية المعمّقة (نموذج محلي) لأن القراءة الأساسية تركتها فارغة أو "
                   "غير صالحة — قارنها بصورة الكتاب قبل الحفظ",
    "vision_suggestion": "القراءة البصرية المعمّقة قرأت هذا الحقل بشكل مختلف — قارن الاقتراح بصورة الكتاب",
}

# علامات الأولوية/السرية كلمات مستقلة في رأس الكتاب (لا «سريان» ولا «يسري»)
_URGENT_RX = re.compile(r"(?<!\w)[وف]?(عاجل|فوري|urgent|immediate)(?!\w)", re.I)
_CONFIDENTIAL_RX = re.compile(r"(?<!\w)[وف]?(سري|سرّي|confidential|secret)(?!\w)", re.I)
HEADER_LINES = 12


def detect_priority(doc: DocumentText):
    """أولوية الكتاب من علامات صريحة في أول أسطر الصفحة الأولى، أو None إن لم توجد علامة."""
    if not doc.pages:
        return None
    head = "\n".join([ln for ln in doc.pages[0].text.splitlines() if ln.strip()][:HEADER_LINES])
    urgent, conf = bool(_URGENT_RX.search(head)), bool(_CONFIDENTIAL_RX.search(head))
    if urgent and conf:
        return "urgent_confidential"
    return "urgent" if urgent else ("confidential" if conf else None)


@dataclass
class Source:
    page_no: int
    line_no: int
    line_text: str
    method: str                       # text_layer | ocr
    match: str                        # exact | normalized | approximate
    bbox: Optional[Tuple[float, float, float, float]] = None
    ocr_confidence: Optional[float] = None


@dataclass
class FieldReview:
    name: str
    value: object
    normalized: Optional[str] = None       # مثل تاريخ ISO
    source: Optional[Source] = None
    flags: List[str] = field(default_factory=list)
    suggestion: Optional[str] = None
    notes: List[str] = field(default_factory=list)
    # قيمة مستنتجة من النموذج (تصنيف/ملخص) بلا مصدر حرفي يمكن التحقق منه آلياً:
    # لا تُعرض كـ«✔ متحقَّق منها» أبداً، بل «مستنتجة — راجعها».
    inferred: bool = False

    @property
    def needs_review(self):
        return bool(self.flags)

    @property
    def messages(self):
        return [MESSAGES.get(f, f) for f in self.flags] + self.notes


@dataclass
class DuplicateMatch:
    record_id: object
    kind: str                         # same_file | same_number_date | similar_text
    score: float
    message: str


@dataclass
class ExistingRecord:
    id: object
    sha256: Optional[str] = None
    document_number: Optional[str] = None
    document_date: Optional[str] = None   # ISO
    sender: Optional[str] = None
    text_norm: Optional[str] = None


@dataclass
class DocumentReview:
    fields: dict
    document_type: str
    language: Optional[str]
    ocr_confidence: Optional[float]
    duplicates: List[DuplicateMatch] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

    @property
    def review_count(self):
        return sum(1 for f in self.fields.values() if f.needs_review)


# ------------------------------------------------------------------ أدوات
def sha256_file(path, chunk=1 << 20):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(chunk), b""):
            h.update(block)
    return h.hexdigest()


def _squash(s):
    return re.sub(r"\s+", "", normalize_for_search(s or ""))


def _contains(line_sq, v_sq):
    """هل القيمة داخل السطر؟ المحرف � في السطر (محرف تعذّرت قراءته من طبقة النص،
    مثل ضياع ربط «لا/لإ») يُسمح بأن يقابل حرفاً أو حرفين من القيمة دون تخمين هويته.
    لا يُقبل التطابق إلا إذا بقيت معظم القيمة مطابقة حرفياً."""
    if v_sq in line_sq:
        return True
    if "\ufffd" not in line_sq or not v_sq:
        return False
    n, m = len(v_sq), len(line_sq)
    budget = max(1, n // 6)              # أقصى عدد من � داخل القيمة

    def match_from(j):
        # (i, j, used) حالات؛ i موضع في القيمة، j موضع في السطر
        states = {(0, j, 0)}
        while states:
            nxt = set()
            for i, jj, used in states:
                if i == n:
                    return True
                if jj >= m:
                    continue
                c = line_sq[jj]
                if c == v_sq[i]:
                    nxt.add((i + 1, jj + 1, used))
                elif c == "\ufffd" and used < budget:
                    nxt.add((i + 1, jj + 1, used + 1))
                    if i + 2 <= n:
                        nxt.add((i + 2, jj + 1, used + 1))
            states = nxt
        return False

    return any(match_from(j) for j in range(m))


def _words(s):
    return [w for w in re.sub(r"[^\w\s]", " ", normalize_for_search(s or "")).split() if w]


def _iter_lines(doc: DocumentText):
    for p in doc.pages:
        for i, l in enumerate(p.lines):
            yield p, i, l


def locate(value, doc: DocumentText) -> Optional[Source]:
    """يبحث عن القيمة في أسطر المستند: حرفياً، ثم بعد التطبيع، ثم بالأجزاء، ثم تقريبياً."""
    if not value:
        return None
    v_clean, v_sq = clean_text(value), _squash(value)
    if not v_sq:
        return None

    def src(p, i, l, match):
        return Source(p.page_no, i + 1, l.text, p.method, match, l.bbox, l.confidence)

    for p, i, l in _iter_lines(doc):
        if v_clean in clean_text(l.text):
            return src(p, i, l, "exact")
    for p, i, l in _iter_lines(doc):
        if _contains(_squash(l.text), v_sq):
            return src(p, i, l, "normalized")
    # القيمة قد تجمع سطرين (مثل «وزارة … - دائرة …»): كل جزء يجب أن يوجد
    parts = [x for x in re.split(r"\s*[،,؛;]\s*|\s+[-–/]\s+|\n", value) if _squash(x)]
    if len(parts) > 1:
        found = []
        for part in parts:
            hit = next(((p, i, l) for p, i, l in _iter_lines(doc) if _contains(_squash(l.text), _squash(part))),
                       None)
            if not hit:
                break
            found.append(hit)
        else:
            return src(*found[0], "normalized")
    vw = set(_words(value))
    best, best_score = None, 0.0
    for p, i, l in _iter_lines(doc):
        lw = set(_words(l.text))
        if not lw or not vw:
            continue
        score = len(vw & lw) / len(vw)
        if score > best_score:
            best, best_score = (p, i, l), score
    if best and best_score >= 0.6:
        return src(*best, "approximate")
    return None


def _ref_key(s):
    m = re.search(r"[A-Za-z]*\d[\w/\-]*", to_ascii_digits(s or ""))
    return _squash(m.group(0)) if m else None


# ------------------------------------------------------------------ التحقق
def review_extraction(ext: LLMExtraction, doc: DocumentText, own_org_names=(),
                      today: Optional[date] = None) -> DocumentReview:
    today = today or date.today()
    fields = {}
    full_text = "\n".join(p.text for p in doc.pages)

    for name in TEXT_FIELDS:
        value = getattr(ext, name)
        fr = FieldReview(name, value)
        fields[name] = fr
        if value is None:
            if name in KEY_FIELDS:
                fr.flags.append("missing_number" if name == "document_number" else "missing")
            continue
        if "\ufffd" in value:
            fr.flags.append("unreadable_chars")
        fr.source = locate(value, doc)
        if fr.source is None:
            fr.flags.append("not_in_text")
        else:
            if fr.source.match == "approximate":
                fr.flags.append("approximate_source")
            if fr.source.method == "ocr":
                if re.search(r"\d", value) and name in ("document_number", "document_date"):
                    fr.flags.append("ocr_digits")
                if fr.source.ocr_confidence is not None and \
                        fr.source.ocr_confidence < LOW_OCR_CONFIDENCE:
                    fr.flags.append("low_ocr_confidence")

    # التاريخ: تحويل بالكود + منطقية
    d = fields["document_date"]
    if d.value:
        iso, note = parse_date(d.value)
        d.normalized = iso
        if iso is None:
            d.flags.append("bad_date")
            if note:
                d.notes.append(note)
        else:
            dt = date.fromisoformat(iso)
            if dt > today:
                d.flags.append("future_date")
            elif dt.year < today.year - 50:
                d.flags.append("old_date")
        if note and iso:
            d.notes.append(note)

    # مقارنة بالمستخرج القاعدي المستقل — ترويسة الصفحة الأولى فقط (الصفحات التالية غالباً كتب
    # مرفقة لها أرقامها وتواريخها الخاصة)
    n = fields["document_number"]
    head_text = doc.pages[0].text if doc.pages else full_text
    num_cands = [c for c, _ in find_number_candidates(head_text)]
    if n.value and num_cands and _squash(n.value) not in {_squash(c) for c in num_cands}:
        n.flags.append("rule_mismatch")
        n.suggestion = num_cands[0]
    elif not n.value and num_cands:
        n.flags.append("rule_suggestion")
        n.suggestion = num_cands[0]
    date_cands = [c for c, _ in find_date_candidates(head_text)]
    if d.value and date_cands:
        cand_iso = {parse_date(c)[0] for c in date_cands} - {None}
        if d.normalized and cand_iso and d.normalized not in cand_iso:
            d.flags.append("rule_mismatch")
            d.suggestion = date_cands[0]
    elif not d.value and date_cands:
        d.flags.append("rule_suggestion")
        d.suggestion = date_cands[0]

    # رقم الكتاب = رقم كتاب مشار إليه؟
    refs = [r for r in ext.related_documents if r]
    if n.value and any(_ref_key(r) and _ref_key(r) == _ref_key(n.value) for r in refs):
        n.flags.append("number_is_reference")

    s, r = fields["sender"], fields["recipient"]
    if s.value and r.value and _squash(s.value) == _squash(r.value):
        r.flags.append("same_sender_recipient")

    # المراجع: كل مرجع يجب أن يكون رقمه موجوداً في النص
    rel = FieldReview("related_documents", refs)
    squashed_text = _squash(full_text)
    missing_refs = [x for x in refs if not (_ref_key(x) and _ref_key(x) in squashed_text)]
    if missing_refs:
        rel.flags.append("not_in_text")
        rel.notes.append("مراجع غير موجودة في النص: " + "، ".join(missing_refs))
    # أرقام المراجع المقروءة ضوئياً غير موثوقة مثل رقم الكتاب نفسه
    ocr_pages = [_squash(p.text) for p in doc.pages if p.method == "ocr"]
    if any(re.search(r"\d", x) and _ref_key(x) and any(_ref_key(x) in t for t in ocr_pages)
           for x in refs):
        rel.flags.append("ocr_digits")
    fields["related_documents"] = rel

    # الأولوية: يجب أن تكون مذكورة صراحة
    pr = FieldReview("priority", ext.priority.value if ext.priority else None)
    if ext.priority and ext.priority.value != "normal":
        words = {"urgent": r"عاجل|فوري|urgent|immediate",
                 "confidential": r"سري|شخصي|confidential|secret|personal",
                 "urgent_confidential": r"(عاجل|فوري|urgent).*(سري|confidential)|(سري|confidential).*(عاجل|فوري|urgent)"}
        if not re.search(words[ext.priority.value], full_text, re.I | re.S):
            pr.flags.append("priority_not_stated")
    detected = detect_priority(doc)
    model_pr = ext.priority.value if ext.priority and ext.priority.value != "normal" else None
    if detected and detected != model_pr:
        pr.flags.append("priority_mismatch")
        pr.suggestion = detected
    fields["priority"] = pr

    fields["document_kind"] = FieldReview(
        "document_kind", ext.document_kind.value, inferred=True,
        notes=["تصنيف مستنتج من النموذج — لا يمكن التحقق منه آلياً من النص"])
    fields["summary"] = FieldReview("summary", ext.summary, inferred=True,
                                    notes=["ملخص مولَّد من النموذج — ليس نصاً من المستند"])

    doc_type = resolve_direction(ext.document_kind.value, s.value, r.value, own_org_names)
    warnings = [w for p in doc.pages for w in p.warnings]
    failed = [p.page_no for p in doc.pages if p.method == "failed"]
    if failed:
        warnings.append("صفحات تعذرت قراءتها: " + "، ".join(map(str, failed)))
    return DocumentReview(fields=fields, document_type=doc_type, language=doc.language,
                          ocr_confidence=doc.ocr_confidence, warnings=warnings)


# ------------------------------------------------------------------ التكرار
def text_similarity(a_norm, b_norm):
    a = {w for w in (a_norm or "").split() if len(w) > 2}
    b = {w for w in (b_norm or "").split() if len(w) > 2}
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def find_duplicates(sha256, review: DocumentReview, text_norm,
                    records: Iterable[ExistingRecord], text_threshold=0.6):
    matches = []
    num = review.fields["document_number"].value
    iso = review.fields["document_date"].normalized
    for rec in records:
        if sha256 and rec.sha256 and sha256 == rec.sha256:
            matches.append(DuplicateMatch(rec.id, "same_file", 1.0, "نفس الملف مؤرشف سابقاً"))
            continue
        if num and rec.document_number and _squash(num) == _squash(rec.document_number) \
                and (not iso or not rec.document_date or iso == rec.document_date):
            matches.append(DuplicateMatch(rec.id, "same_number_date", 0.9,
                                          "كتاب بنفس الرقم" + (" والتاريخ" if iso and rec.document_date else "")
                                          + " مؤرشف سابقاً"))
            continue
        sim = text_similarity(text_norm, rec.text_norm)
        if sim >= text_threshold:
            matches.append(DuplicateMatch(rec.id, "similar_text", round(sim, 2),
                                          f"نص مشابه بنسبة {sim:.0%} لكتاب مؤرشف"))
    return sorted(matches, key=lambda m: -m.score)
