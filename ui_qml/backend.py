# -*- coding: utf-8 -*-
"""
جسر Python ↔ QML: كائنات تعرض حالة البرنامج للواجهة الجديدة وتنفّذ أوامرها.

لا منطق عمل جديد هنا: القراءة والاستخراج (archive_ai.pipeline)، الحفظ (archive_ai.store)،
قاعدة البيانات (database.Database) والإعدادات (config) هي نفسها التي تستخدمها الواجهة السابقة.
لا يُحفظ أي كتاب قبل تأكيد المستخدم، ولا تُرحَّل قاعدة البيانات قبل موافقته.
"""

import os
import uuid

from PySide6.QtCore import Property, QObject, QThread, QUrl, Signal, Slot
from PySide6.QtQml import QQmlPropertyMap
from PySide6.QtWidgets import QFileDialog

import config as app_config
from archive_ai import org_units as ou
from archive_ai import pipeline, store
from archive_ai.validate import sha256_file
from ui.widgets import SUPPORTED_EXT, folder_documents
from ui_qml import letter_export as lx
from ui_qml import logic

FILE_FILTER = "مستندات (*.pdf *.jpg *.jpeg *.png *.tif *.tiff)"

# ---------------------------------------------------------------------------- الألوان
# هوية «رسمية»: شريط جانبي كحلي داكن، لمسات ذهبية، بطاقات بيضاء حادّة الحواف على خلفية ورقية هادئة
LIGHT = {
    "bg": "#F4F5F7", "surface": "#FFFFFF", "surfaceAlt": "#FAFAFB", "sunken": "#EEF0F3",
    "border": "#E1E4E9", "borderStrong": "#C9CED6", "text": "#0F1B2D", "textSoft": "#2E3A4D",
    "muted": "#5F6B7C", "primary": "#173A63", "primaryHover": "#0F2A4A", "primarySoft": "#E9EEF5",
    "onPrimary": "#FFFFFF", "gold": "#A67C1F", "goldBright": "#C9A227", "goldSoft": "#FBF4E2",
    "onGold": "#0F2A4A",
    "sidebar": "#0F2A4A", "sidebar2": "#0B2240", "sidebarText": "#C3CEDC", "sidebarMuted": "#8496AD",
    "sidebarHover": "#173658", "sidebarActive": "#1C3F66", "sidebarActiveText": "#FFFFFF",
    "sidebarBorder": "#1E3B5E", "sidebarGold": "#D4AF37",
    "ok": "#0A7A47", "okSoft": "#E7F5EE", "warn": "#A8550A", "warnSoft": "#FDF3E4",
    "bad": "#B42318", "badSoft": "#FDECEA", "info": "#1D5FA8", "infoSoft": "#EAF1FA",
    "empty": "#98A2B3", "shadow": "#0F1B2D", "input": "#FFFFFF", "inputBorder": "#D3D8DF",
    "focus": "#1D5FA8", "selection": "#D9E4F2", "rowAlt": "#FAFBFC", "rowHover": "#F2F5F9",
    "scrim": "#0F1B2D",
}
DARK = {
    "bg": "#0A1220", "surface": "#111C2D", "surfaceAlt": "#152235", "sunken": "#0D1726",
    "border": "#22314A", "borderStrong": "#31445F", "text": "#E8EDF4", "textSoft": "#C4CEDB",
    "muted": "#8D9AAD", "primary": "#6FA3E0", "primaryHover": "#8AB6EA", "primarySoft": "#16294A",
    "onPrimary": "#07111F", "gold": "#D4AF37", "goldBright": "#E3C25A", "goldSoft": "#2B2412",
    "onGold": "#0A1220",
    "sidebar": "#07101D", "sidebar2": "#060E1A", "sidebarText": "#B3C0D1", "sidebarMuted": "#7486A0",
    "sidebarHover": "#111E31", "sidebarActive": "#16273F", "sidebarActiveText": "#FFFFFF",
    "sidebarBorder": "#16243A", "sidebarGold": "#D4AF37",
    "ok": "#3DBE7F", "okSoft": "#0F2E1F", "warn": "#F0A24A", "warnSoft": "#33240F",
    "bad": "#F07167", "badSoft": "#3A1715", "info": "#6AA9F2", "infoSoft": "#13263F",
    "empty": "#6E7B8B", "shadow": "#000000", "input": "#0D1726", "inputBorder": "#2A3A52",
    "focus": "#8AB6EA", "selection": "#1E3A5C", "rowAlt": "#122035", "rowHover": "#17263C",
    "scrim": "#000000",
}
PALETTES = {"light": LIGHT, "dark": DARK}


def make_theme_map(name, font_family, display_family=None):
    m = QQmlPropertyMap()
    apply_palette(m, name)
    m.insert("font", font_family)
    m.insert("display", display_family or font_family)      # خط العناوين (نسخ)
    return m


def apply_palette(m, name):
    for k, v in PALETTES.get(name, LIGHT).items():
        m.insert(k, v)
    m.insert("dark", name == "dark")


def _schema_hint(db_path):
    """أعمدة جدول letters تُعرض مع خطأ الحفظ (للتشخيص؛ أسماء أعمدة فقط بلا بيانات)."""
    try:
        cols = store.letters_columns(db_path)
        return "\n\nأعمدة جدول الكتب: " + "، ".join(cols) if cols else ""
    except Exception:
        return ""


def _local_paths(urls):
    """روابط QML (file:///…) أو مسارات ← ملفات الكتب المدعومة؛ المجلد يُستبدل بملفاته."""
    out = []
    for u in urls or []:
        s = str(u)
        p = QUrl(s).toLocalFile() if s.startswith("file:") else s
        if not p:
            continue
        if os.path.isdir(p):
            out.extend(folder_documents(p))
        elif os.path.isfile(p) and p.lower().endswith(SUPPORTED_EXT):
            out.append(os.path.normpath(p))
    return out


# ============================================================================ التطبيق
class AppBridge(QObject):
    themeChanged = Signal()
    notify = Signal(str, str, str)            # النوع (ok/info/warn/bad)، العنوان، النص
    dataChanged = Signal()
    navigateRequested = Signal(str)
    unitsUpdated = Signal()

    def __init__(self, db, theme_map, version, load_config=None, save_config=None):
        super().__init__()
        self.db = db
        self.theme_map = theme_map
        self.load_config = load_config or app_config.load_config
        self.save_config = save_config or app_config.save_config
        self._theme = self.load_config().get("theme", "light")
        if self._theme not in PALETTES:
            self._theme = "light"
        apply_palette(self.theme_map, self._theme)
        self._version = version
        self.messages = []                    # آخر الرسائل (للاختبارات والتشخيص)
        self.notify.connect(lambda k, t, m: self.messages.append((k, t, m)))

    def _get_theme(self):
        return self._theme

    theme = Property(str, _get_theme, notify=themeChanged)

    @Slot(str)
    def setTheme(self, name):
        if name not in PALETTES or name == self._theme:
            return
        self._theme = name
        apply_palette(self.theme_map, name)
        cfg = self.load_config()
        cfg["theme"] = name
        self.save_config(cfg)
        self.themeChanged.emit()

    @Slot(str, str, result=bool)
    def addUnit(self, level, name):
        """يضيف اسماً جديداً إلى قائمة مستوى (وزارة/دائرة/قسم/شعبة/وحدة) ويحفظه فوراً."""
        name = " ".join(str(name or "").split())
        if level not in ou.LEVEL_KEYS or not name:
            return False
        cfg = self.load_config()
        units = ou.units_from_config(cfg)
        if not ou.learn(units, {level: name}):
            return False
        cfg["org_units"] = units
        self.save_config(cfg)
        self.unitsUpdated.emit()
        return True

    @Slot()
    def toggleTheme(self):
        self.setTheme("light" if self._theme == "dark" else "dark")

    def _get_version(self):
        return self._version

    version = Property(str, _get_version, constant=True)

    def _get_db_path(self):
        return str(self.db.db_path)

    dbPath = Property(str, _get_db_path, constant=True)


# ============================================================================ الرئيسية
class DashboardBridge(QObject):
    changed = Signal()

    def __init__(self, app):
        super().__init__()
        self.app = app
        self._stats = {}
        self._recent = []
        app.dataChanged.connect(self.refresh)
        self.refresh()

    @Slot()
    def refresh(self):
        rows = self.app.db.get_all()
        self._stats = logic.dashboard_stats(rows)
        self._recent = [logic.row_dict(r) for r in rows[:8]]
        self.changed.emit()

    stats = Property("QVariantMap", lambda self: self._stats, notify=changed)
    recent = Property("QVariantList", lambda self: self._recent, notify=changed)


# ============================================================================ القراءة الذكية
Q_PENDING, Q_CURRENT, Q_SAVED, Q_SKIPPED, Q_FAILED = "pending", "current", "saved", "skipped", "failed"
Q_TEXT = {Q_PENDING: "بانتظار الحفظ", Q_CURRENT: "مفتوح الآن", Q_SAVED: "حُفظ",
          Q_SKIPPED: "تُخطّي", Q_FAILED: "تعذرت قراءته"}
FIELD_TITLES = {"direction": "وارد / صادر / متفرقة", "document_number": "رقم / عدد الكتاب",
                "document_date": "تاريخ الكتاب", "sender": "الجهة", "recipient": "إلى",
                "subject": "عنوان الكتاب م/"}


class ReaderBridge(QObject):
    queueChanged = Signal()
    stateChanged = Signal()
    reviewChanged = Signal()
    formLoaded = Signal("QVariantMap")
    engineChanged = Signal()
    unitsChanged = Signal()
    highlightChanged = Signal()

    def __init__(self, app, worker_cls=None):
        super().__init__()
        self.app = app
        if worker_cls is None:
            from ui.smart_reader_page import AnalyzeWorker as worker_cls
        self.worker_cls = worker_cls
        self.queue = []
        self.current = None
        self.cache = {}
        self.result = None
        self.worker = None
        self.prefetch = None
        self._old_workers = []
        self._busy = False
        self._progress_text = ""
        self._progress_value = -1.0
        self._status = "لم يُختر ملف"
        self._review_open = False
        self._form = logic.empty_form()
        self._field_status = {k: logic.field_status(None) for k in logic.STATUS_KEYS}
        self._details = []
        self._summary = {}
        self._doc_text = ""
        self._page_count = 0
        self._doc_token = ""
        self._highlight = {}
        self._frames = {}
        self._engine = []
        self._units = ou.units_from_config(self.app.load_config())
        self.refreshEngine()

    # ------------------------------------------------------------ خصائص
    def _queue_view(self):
        out = []
        for i, it in enumerate(self.queue):
            out.append({"index": i, "name": os.path.basename(it["path"]), "path": it["path"],
                        "status": it["status"], "statusText": Q_TEXT[it["status"]],
                        "error": it["error"]})
        return out

    queueItems = Property("QVariantList", _queue_view, notify=queueChanged)

    def _counts(self):
        pending = sum(1 for it in self.queue if it["status"] in (Q_PENDING, Q_CURRENT))
        saved = sum(1 for it in self.queue if it["status"] == Q_SAVED)
        return {"total": len(self.queue), "pending": pending, "saved": saved,
                "skipped": sum(1 for it in self.queue if it["status"] == Q_SKIPPED),
                "failed": sum(1 for it in self.queue if it["status"] == Q_FAILED)}

    counts = Property("QVariantMap", _counts, notify=queueChanged)
    busy = Property(bool, lambda self: self._busy, notify=stateChanged)
    progressText = Property(str, lambda self: self._progress_text, notify=stateChanged)
    progressValue = Property(float, lambda self: self._progress_value, notify=stateChanged)
    statusText = Property(str, lambda self: self._status, notify=stateChanged)
    reviewOpen = Property(bool, lambda self: self._review_open, notify=reviewChanged)
    form = Property("QVariantMap", lambda self: self._form, notify=reviewChanged)
    fieldStatus = Property("QVariantMap", lambda self: self._field_status, notify=reviewChanged)
    details = Property("QVariantList", lambda self: self._details, notify=reviewChanged)
    summary = Property("QVariantMap", lambda self: self._summary, notify=reviewChanged)
    docText = Property(str, lambda self: self._doc_text, notify=reviewChanged)
    pageCount = Property(int, lambda self: self._page_count, notify=reviewChanged)
    docToken = Property(str, lambda self: self._doc_token, notify=reviewChanged)
    highlight = Property("QVariantMap", lambda self: self._highlight, notify=highlightChanged)
    engineStatus = Property("QVariantList", lambda self: self._engine, notify=engineChanged)
    units = Property("QVariantMap", lambda self: self._units, notify=unitsChanged)

    def _set_state(self, **kw):
        for k, v in kw.items():
            setattr(self, "_" + k, v)
        self.stateChanged.emit()

    # ------------------------------------------------------------ المحركات
    def settings(self):
        return pipeline.EngineSettings.from_config(self.app.load_config())

    @Slot()
    def refreshEngine(self):
        s = self.settings()
        win_ok = False
        if s.ocr_engine in ("windows", "auto") and os.name == "nt":
            try:
                from archive_ai.win_ocr import WindowsOcrEngine
                win_ok = WindowsOcrEngine().is_available()
            except Exception:
                win_ok = False
        if win_ok:
            parts = [{"name": "قارئ ويندوز", "ok": True}]
        else:
            cmd, _ = pipeline.find_tesseract(s)
            parts = [{"name": "Tesseract", "ok": bool(cmd) and os.path.exists(cmd)}]
        parts.append({"name": "الاستخراج السريع", "ok": True})
        if s.use_llm:
            from archive_ai.llm import OllamaClient
            try:
                client = OllamaClient(s.ollama_url)
                llm_ok = client.is_available() and pipeline._model_present(client, s.model)
            except Exception:
                llm_ok = False
            parts.append({"name": f"النموذج {s.model}", "ok": llm_ok})
        self._engine = parts
        self.engineChanged.emit()

    @Slot()
    def reloadUnits(self):
        self._units = ou.units_from_config(self.app.load_config())
        self.unitsChanged.emit()

    # ------------------------------------------------------------ اختيار الكتب
    @Slot()
    def chooseFolder(self):
        folder = QFileDialog.getExistingDirectory(None, "اختيار مجلد الكتب")
        if folder:
            files = folder_documents(folder)
            if not files:
                self.app.notify.emit("info", "لا توجد كتب", "لا توجد ملفات PDF أو صور في هذا المجلد.")
                return
            self.add_files(files)

    @Slot()
    def chooseFiles(self):
        paths, _ = QFileDialog.getOpenFileNames(None, "اختيار كتب", "", FILE_FILTER)
        if paths:
            self.add_files(paths)

    @Slot("QVariantList", result=int)
    def addUrls(self, urls):
        files = _local_paths(urls)
        if not files:
            self.app.notify.emit("warn", "لا توجد كتب", "الملفات المُفلتة ليست PDF أو صوراً.")
            return 0
        return self.add_files(files)

    def add_files(self, paths, open_first=True):
        """يضيف الملفات دون تكرار: نفس البصمة في القائمة أو في الأرشيف تُرفض (كما في الواجهة السابقة)."""
        added, dup_queue, dup_saved, unreadable = 0, [], [], []
        try:
            saved = store.saved_hashes(self.app.db.db_path)
        except Exception:
            saved = set()
        in_queue = {it["sha"] for it in self.queue}
        for p in paths:
            p = os.path.normpath(p)
            try:
                sha = sha256_file(p)
            except OSError:
                unreadable.append(os.path.basename(p))
                continue
            if sha in in_queue:
                dup_queue.append(os.path.basename(p))
                continue
            if sha in saved:
                dup_saved.append(os.path.basename(p))
                continue
            self.queue.append({"path": p, "sha": sha, "status": Q_PENDING, "error": ""})
            in_queue.add(sha)
            added += 1
        self.queueChanged.emit()
        msgs = []
        if dup_queue:
            msgs.append(f"{len(dup_queue)} ملف مكرر (موجود في القائمة بالفعل): " + "، ".join(dup_queue[:8]))
        if dup_saved:
            msgs.append(f"{len(dup_saved)} ملف محفوظ في الأرشيف سابقاً: " + "، ".join(dup_saved[:8]))
        if unreadable:
            msgs.append("تعذر فتح: " + "، ".join(unreadable[:8]))
        if msgs:
            self.app.notify.emit("warn", "لم تُضف كل الملفات",
                                 f"أُضيف {added} كتاباً.\n\n" + "\n\n".join(msgs))
        elif added:
            self.app.notify.emit("ok", "أُضيفت الكتب", f"أُضيف {added} كتاباً إلى القائمة.")
        if added and open_first and not self._review_open and not self._running():
            self.openNext()
        return added

    # ------------------------------------------------------------ القائمة
    def _running(self):
        return bool(self.worker and self.worker.isRunning())

    def pending_indices(self):
        return [i for i, it in enumerate(self.queue) if it["status"] == Q_PENDING]

    @Slot()
    def openNext(self):
        nxt = self.pending_indices()
        if nxt:
            self.openIndex(nxt[0])
        elif self.queue:
            self._set_state(status="انتهت قائمة الكتب ✔")

    @Slot(int)
    def openIndex(self, i):
        if self._running() or not (0 <= i < len(self.queue)):
            return
        it = self.queue[i]
        if it["status"] == Q_SAVED:
            return
        if self.current is not None and self.current != i and \
                self.queue[self.current]["status"] == Q_CURRENT:
            self.queue[self.current]["status"] = Q_PENDING
        self.current = i
        it["status"] = Q_CURRENT
        it["error"] = ""
        self.queueChanged.emit()
        self._analyze(it["path"])

    @Slot()
    def skipCurrent(self):
        if self.current is not None and self.queue[self.current]["status"] == Q_CURRENT:
            self.queue[self.current]["status"] = Q_SKIPPED
            self.current = None
            self._close_review()
            self.queueChanged.emit()
            self.openNext()

    @Slot(int)
    def removeIndex(self, i):
        if not (0 <= i < len(self.queue)):
            return
        if i == self.current:
            if self._running():
                return
            self.current = None
            self._close_review()
        self.cache.pop(self.queue[i]["path"], None)
        del self.queue[i]
        if self.current is not None and self.current > i:
            self.current -= 1
        self.queueChanged.emit()

    @Slot()
    def clearAll(self):
        """حذف كل الكتب من قائمة القراءة (لا يمس الأرشيف ولا الملفات الأصلية)."""
        if self._running():
            self.worker.cancel_event.set()
        n = len(self.queue)
        self.queue = []
        self.cache = {}
        self.current = None
        self._close_review()
        self._set_state(busy=False, progress_text="", status="القائمة فارغة")
        self.queueChanged.emit()
        if n:
            self.app.notify.emit("ok", "حُذفت الكتب", f"حُذف {n} كتاباً من القائمة.")

    @Slot()
    def clearFinished(self):
        """إزالة الكتب المحفوظة والمتخطاة من القائمة (لا تمس الأرشيف)."""
        keep = [it for it in self.queue if it["status"] in (Q_PENDING, Q_CURRENT, Q_FAILED)]
        cur = self.queue[self.current] if self.current is not None else None
        self.queue = keep
        self.current = keep.index(cur) if cur in keep else None
        self.queueChanged.emit()

    @Slot()
    def closeReview(self):
        """إغلاق نافذة المراجعة دون حفظ: يبقى الكتاب «بانتظار الحفظ» ويُفتح فوراً لاحقاً."""
        if self.current is not None and self.queue[self.current]["status"] == Q_CURRENT:
            self.queue[self.current]["status"] = Q_PENDING
            if self.result:
                self.cache[self.queue[self.current]["path"]] = self.result
        self.current = None
        self._close_review()
        self._set_state(status="أُغلقت نافذة المراجعة دون حفظ")
        self.queueChanged.emit()

    def _close_review(self):
        self.result = None
        self._review_open = False
        self._form = logic.empty_form()
        self._field_status = {k: logic.field_status(None) for k in logic.STATUS_KEYS}
        self._details, self._summary, self._doc_text = [], {}, ""
        self._page_count, self._doc_token = 0, ""
        self._highlight = {}
        self.reviewChanged.emit()
        self.highlightChanged.emit()

    # ------------------------------------------------------------ القراءة
    def _existing(self):
        try:
            return store.existing_records(self.app.db.db_path)
        except Exception:
            return []

    def _analyze(self, path, rotations=None):
        self._set_state(status=os.path.basename(path))
        if rotations is None and path in self.cache:
            self._on_done(self.cache.pop(path))
            return
        settings = self.settings()
        if rotations:
            settings.rotations = dict(rotations)
        w = self.worker_cls(path, settings, self._existing())
        self.worker = w
        w.progress.connect(self._on_progress)
        w.finished_ok.connect(self._on_done)
        w.failed.connect(self._on_failed)
        self._set_state(busy=True, progress_text="جارٍ القراءة…", progress_value=-1.0)
        w.start()

    @Slot()
    def cancel(self):
        if self._running():
            self.worker.cancel_event.set()
            self._set_state(progress_text="جارٍ الإلغاء…")

    def _on_progress(self, stage, cur, total, msg):
        val = (cur / total) if (stage == "read" and total) else -1.0
        self._set_state(progress_text=msg, progress_value=float(val))

    def _on_failed(self, msg):
        self._set_state(busy=False, progress_text="", status=msg)
        if self.current is not None:
            self.queue[self.current]["status"] = Q_FAILED
            self.queue[self.current]["error"] = msg
            self.current = None
        self.queueChanged.emit()
        self.app.notify.emit("bad", "تعذرت القراءة", msg)

    def _on_done(self, res):
        self._set_state(busy=False, progress_text="")
        if self.current is None or self.queue[self.current]["path"] != res.path:
            return                      # حُذف الكتاب من القائمة أثناء قراءته
        self.result = res
        rv, doc = res.review, res.doc
        f = rv.fields
        cfg = self.app.load_config()
        self._units = ou.units_from_config(cfg)
        self.unitsChanged.emit()

        def val(k):
            v = f[k].value if k in f else None
            return v or ""

        direction = logic.DIRECTION_FROM_TYPE.get(rv.document_type)
        d = f.get("document_date")
        levels, used_default = logic.split_levels(
            val("sender"), self._units, cfg.get("default_ministry") or ou.DEFAULT_MINISTRY)
        self._form = {
            "direction": direction or "incoming",
            "number": val("document_number"),
            "date": (d.normalized or (d.value or "")) if d else "",
            "dateNote": f"كما ورد في الكتاب: {d.value}" if d and d.value else "",
            "levels": levels, "recipient": val("recipient"), "subject": val("subject"), "notes": "",
        }
        st = {"direction": logic.field_status(
            None, "حُدد من «أسماء جهتنا» في الإعدادات" if direction else
            "افتراضي: وارد — غيّره إن كان الكتاب صادراً أو متفرقة", force_kind="inferred")}
        for key in ("document_number", "document_date", "recipient", "subject"):
            st[key] = logic.field_status(f.get(key))
        st["sender"] = logic.field_status(
            f.get("sender"), "الوزارة أُضيفت من الإعدادات (لم تُقرأ من الكتاب)" if used_default else "")
        self._field_status = st

        details = [{"kind": "bad", "text": f"تكرار محتمل — سجل #{m.record_id}: {m.message}"}
                   for m in rv.duplicates]
        details += [{"kind": "info", "text": w} for w in rv.warnings]
        turned = [p.page_no for p in doc.pages if p.rotation]
        if turned:
            details.append({"kind": "info", "text": "صُحّح اتجاه الصفحة " + "، ".join(map(str, turned))
                            + " قبل قراءتها (كانت مقلوبة أو مدوّرة). استخدم زرّي التدوير إن لزم."})
        for key, s in st.items():
            fr = f.get(key)
            if fr and fr.flags:
                for msg in fr.messages:
                    details.append({"kind": s["kind"], "text": f"{FIELD_TITLES[key]}: {msg}"})
        self._details = details
        methods = sorted({logic.METHOD_LABELS.get(p.method, p.method) for p in doc.pages})
        self._summary = {
            "name": os.path.basename(res.path), "pages": doc.page_count,
            "methods": "، ".join(methods),
            "ocr": f"{rv.ocr_confidence:.0%}" if rv.ocr_confidence is not None else "",
            "review": sum(1 for k in ("document_number", "document_date", "sender", "recipient",
                                      "subject") if st[k]["kind"] in ("warn", "bad")),
            "duplicates": len(rv.duplicates),
            "sameFile": bool(rv.duplicates and rv.duplicates[0].kind == "same_file"),
        }
        self._doc_text = doc.text
        self._frames = {p.page_no: p.frame_size for p in doc.pages}
        self._page_count = max(doc.page_count, 1)
        self._doc_token = uuid.uuid4().hex[:12]
        provider = getattr(self.app, "page_provider", None)
        if provider is not None:
            provider.register(self._doc_token, res.path,
                              {p.page_no: p.rotation for p in doc.pages if p.rotation})
        self._highlight = {}
        self._review_open = True
        self.reviewChanged.emit()
        self.highlightChanged.emit()
        self.formLoaded.emit(self._form)
        self.queueChanged.emit()
        self._start_prefetch()

    def _start_prefetch(self):
        """يقرأ الكتاب التالي في الخلفية بينما تراجع الحالي، ليُفتح فوراً."""
        if self.prefetch and self.prefetch.isRunning():
            return
        nxt = [i for i in self.pending_indices() if self.queue[i]["path"] not in self.cache]
        if not nxt:
            return
        path = self.queue[nxt[0]]["path"]
        w = self.worker_cls(path, self.settings(), self._existing())
        w.finished_ok.connect(lambda res, p=path: self.cache.__setitem__(p, res))
        if self.prefetch is not None:
            self._old_workers.append(self.prefetch)
        self.prefetch = w
        w.start()

    @Slot(int, int, result=bool)
    def rotatePage(self, page_no, delta):
        """يدير صفحة الكتاب المفتوح ربع دورة (delta = 90 أو -90) ويعيد قراءته معتدلاً.
        التدوير يُحفظ مع الكتاب عند الحفظ ويُستخدم في العرض والطباعة والتنزيل."""
        if not self.result or self._running() or self.current is None:
            return False
        rot = {p.page_no: p.rotation for p in self.result.doc.pages}
        rot[int(page_no)] = (rot.get(int(page_no), 0) + int(delta)) % 360
        self._analyze(self.result.path, rot)
        return True

    @Slot(str, result=bool)
    def showSource(self, key):
        """يظلل سطر مصدر الحقل على صورة الصفحة."""
        if not self.result:
            return False
        fr = self.result.review.fields.get(key)
        if not (fr and fr.source and fr.source.bbox and self._frames.get(fr.source.page_no)):
            return False
        fw, fh = self._frames[fr.source.page_no]
        x0, y0, x1, y1 = fr.source.bbox
        self._highlight = {"page": fr.source.page_no, "x": x0 / fw, "y": y0 / fh,
                           "w": (x1 - x0) / fw, "h": (y1 - y0) / fh}
        self.highlightChanged.emit()
        return True

    # ------------------------------------------------------------ الحفظ
    @Slot("QVariantMap", result="QVariantMap")
    def prepareSave(self, form):
        if not self.result:
            return {"error": "لا يوجد كتاب مفتوح."}
        v, err = logic.validate(form)
        if err:
            return {"error": err}
        pending = [{"label": FIELD_TITLES[k], "message": self.result.review.fields[k].messages[0]}
                   for k, s in self._field_status.items()
                   if s["kind"] in ("warn", "bad") and k in self.result.review.fields
                   and self.result.review.fields[k].flags]
        dups = [f"#{m.record_id} ({m.message})" for m in self.result.review.duplicates]
        return {"error": "", "pending": pending, "duplicates": dups,
                "needsMigration": store.schema_version(self.app.db.db_path) < store.SCHEMA_VERSION}

    @Slot("QVariantMap", result="QVariantMap")
    def commitSave(self, form):
        """يحفظ بعد تأكيد المستخدم (وموافقته على ترحيل القاعدة إن لزم — تُطلب في QML قبل الاستدعاء)."""
        if not self.result:
            return {"ok": False, "message": "لا يوجد كتاب مفتوح."}
        v, err = logic.validate(form)
        if err:
            return {"ok": False, "message": err}
        db_path = self.app.db.db_path
        backup = ""
        try:
            if store.schema_version(db_path) < store.SCHEMA_VERSION:
                backup = store.migrate(db_path) or ""
            res = self.result
            model = res.outcome.model if res.used_llm and res.outcome else None
            new_id = store.save_reviewed(db_path, res.path, logic.record_from(v, res.review.language),
                                         res.doc, res.review, model=model, user_confirmed=True)
        except store.StoreError as e:
            return {"ok": False, "message": str(e)}
        except Exception as e:
            return {"ok": False, "message": f"تعذر الحفظ: {e}" + _schema_hint(db_path)}
        self._learn_units(v["levels"])
        if self.current is not None:
            self.queue[self.current]["status"] = Q_SAVED
        self.current = None
        self._close_review()
        self._set_state(status=f"حُفظ الكتاب برقم تسلسلي {new_id}")
        self.queueChanged.emit()
        self.app.dataChanged.emit()
        if self.pending_indices():
            self.openNext()
        elif self.queue:
            self._set_state(status="حُفظت كل الكتب في القائمة ✔")
        return {"ok": True, "message": f"حُفظ الكتاب برقم تسلسلي {new_id}", "id": new_id,
                "backup": backup}

    def _learn_units(self, levels):
        cfg = self.app.load_config()
        units = ou.units_from_config(cfg)
        if ou.learn(units, levels):
            cfg["org_units"] = units
            self.app.save_config(cfg)
            self._units = units
            self.unitsChanged.emit()


# ============================================================================ الإضافة اليدوية
class EditorBridge(QObject):
    changed = Signal()
    formLoaded = Signal("QVariantMap")
    unitsChanged = Signal()

    def __init__(self, app):
        super().__init__()
        self.app = app
        self.editing_id = -1
        self._units = ou.units_from_config(app.load_config())
        self._worker = None

    editingId = Property(int, lambda self: self.editing_id, notify=changed)
    units = Property("QVariantMap", lambda self: self._units, notify=unitsChanged)
    cloudEnabled = Property(bool, lambda self: bool(self.app.load_config().get("cloud_ai_enabled")),
                            notify=changed)

    @Slot()
    def reloadUnits(self):
        self._units = ou.units_from_config(self.app.load_config())
        self.unitsChanged.emit()

    @Slot()
    def clear(self):
        self.editing_id = -1
        self.changed.emit()
        self.formLoaded.emit(logic.empty_form())

    @Slot(int)
    def loadForEdit(self, letter_id):
        row = self.app.db.get_by_id(letter_id)
        if not row:
            return
        self.editing_id = int(row["id"])
        lv = ou.split_sender(row["sender_name"] or "")
        form = {"direction": logic.row_get(row, "direction") or "", "number": row["letter_number"] or "",
                "date": row["letter_date"] or "", "dateNote": "",
                "levels": {k: lv.get(k) or "" for k in ou.LEVEL_KEYS},
                "recipient": logic.row_get(row, "recipient") or "", "subject": row["subject"] or "",
                "notes": row["notes"] or ""}
        self.changed.emit()
        self.formLoaded.emit(form)

    @Slot("QVariantMap", result="QVariantMap")
    def prepareSave(self, form):
        v, err = logic.validate(form)
        if err:
            return {"error": err}
        return {"error": "", "rows": logic.display_data(v),
                "needsMigration": store.schema_version(self.app.db.db_path) < store.SCHEMA_VERSION}

    @Slot("QVariantMap", result="QVariantMap")
    def commitSave(self, form):
        v, err = logic.validate(form)
        if err:
            return {"ok": False, "message": err}
        db_path = self.app.db.db_path
        backup = ""
        try:
            if store.schema_version(db_path) < store.SCHEMA_VERSION:
                backup = store.migrate(db_path) or ""
            store.save_manual(db_path, logic.record_from(v),
                              letter_id=self.editing_id if self.editing_id >= 0 else None,
                              user_confirmed=True)
        except Exception as e:
            return {"ok": False, "message": f"تعذر الحفظ: {e}" + _schema_hint(db_path)}
        cfg = self.app.load_config()
        units = ou.units_from_config(cfg)
        if ou.learn(units, v["levels"]):
            cfg["org_units"] = units
            self.app.save_config(cfg)
            self._units = units
            self.unitsChanged.emit()
        msg = "تم تحديث الكتاب بنجاح." if self.editing_id >= 0 else "تم حفظ الكتاب في الأرشيف بنجاح."
        self.clear()
        self.app.dataChanged.emit()
        return {"ok": True, "message": msg, "backup": backup}

    # الاستخراج السحابي القديم: معطّل ومخفي ما لم يُفعَّل صراحة في config.json
    @Slot()
    def cloudExtract(self):
        cfg = self.app.load_config()
        if not cfg.get("cloud_ai_enabled"):
            return
        api_key = cfg.get("api_key", "").strip()
        if not api_key:
            self.app.notify.emit("warn", "مفتاح API مطلوب", "أدخل مفتاح API أولاً من الإعدادات.")
            return
        path, _ = QFileDialog.getOpenFileName(None, "اختر صورة أو ملف PDF للكتاب", "",
                                              "ملفات مدعومة (*.pdf *.png *.jpg *.jpeg *.webp)")
        if not path:
            return
        from ui.archive_pages import ExtractWorker
        self._worker = ExtractWorker(api_key, path, cfg.get("model", "claude-sonnet-5"))
        self._worker.finished_ok.connect(self._cloud_done)
        self._worker.failed.connect(lambda m: self.app.notify.emit("bad", "تعذر الاستخراج", m))
        self._worker.start()

    def _cloud_done(self, data):
        lv = ou.split_sender(data.get("sender_name") or "")
        self.formLoaded.emit({"direction": "", "number": data.get("letter_number") or "",
                              "date": data.get("letter_date") or "", "dateNote": "",
                              "levels": {k: lv.get(k) or "" for k in ou.LEVEL_KEYS},
                              "recipient": "", "subject": data.get("subject") or "",
                              "notes": data.get("notes") or ""})
        self.app.notify.emit("info", "تم الاستخراج", "راجع كل حقل قبل الحفظ.")


# ============================================================================ الأرشيف
SORT_KEYS = {"id", "directionText", "number", "date", "sender", "recipient", "subject", "notes"}


def _ask_save_path(title, suggested, filters):
    path, _ = QFileDialog.getSaveFileName(None, title, suggested, filters)
    return path


def _ask_printer(title):
    """نافذة الطباعة القياسية في ويندوز (اختيار الطابعة وعدد النسخ والصفحات)."""
    from PySide6.QtPrintSupport import QPrintDialog, QPrinter
    printer = QPrinter(QPrinter.PrinterMode.HighResolution)
    dlg = QPrintDialog(printer)
    dlg.setWindowTitle(title)
    return printer if dlg.exec() == QPrintDialog.DialogCode.Accepted else None


def _show_in_folder(path):
    import subprocess
    import sys
    if sys.platform.startswith("win"):
        subprocess.Popen(["explorer", "/select,", os.path.normpath(path)])
    else:
        from PySide6.QtGui import QDesktopServices
        QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(path)))


class ArchiveBridge(QObject):
    changed = Signal()
    editRequested = Signal(int)
    viewerChanged = Signal()
    viewRequested = Signal(int)

    def __init__(self, app, editor):
        super().__init__()
        self.app = app
        self.editor = editor
        self._rows = []
        self._params = {}
        self._sort = ("id", True)
        self._viewer = {}
        app.dataChanged.connect(self.refresh)
        self.refresh()

    rows = Property("QVariantList", lambda self: self._rows, notify=changed)
    sortKey = Property(str, lambda self: self._sort[0], notify=changed)
    sortDesc = Property(bool, lambda self: self._sort[1], notify=changed)
    senderTypes = Property("QVariantList", lambda self: list(logic.SENDER_TYPES), constant=True)
    viewer = Property("QVariantMap", lambda self: self._viewer, notify=viewerChanged)

    # ------------------------------------------------ عرض الكتاب وطباعته وتنزيله ومشاركته
    def _letter(self, letter_id):
        row = self.app.db.get_by_id(int(letter_id))
        if not row:
            self.app.notify.emit("warn", "غير موجود", f"الكتاب رقم {letter_id} غير موجود.")
            return None, None, None
        path, name = lx.letter_file(self.app.db.db_path, int(letter_id))
        return logic.row_dict(row), path, name

    def _rot(self, letter_id):
        try:
            return store.page_rotations(self.app.db.db_path, int(letter_id))
        except Exception:
            return {}

    def _font(self):
        try:
            return self.app.theme_map.value("font") or ""
        except Exception:
            return ""

    @Slot(int)
    def viewLetter(self, letter_id):
        row, path, name = self._letter(letter_id)
        if row is None:
            return
        token = ""
        pages = 0
        if path:
            token = uuid.uuid4().hex[:12]
            provider = getattr(self.app, "page_provider", None)
            if provider is not None:
                provider.register(token, path, self._rot(letter_id))
            try:
                pages = lx.page_count(path)
            except Exception:
                pages = 1
        self._viewer = {"id": int(letter_id), "row": row, "hasFile": bool(path), "fileName": name or "",
                        "token": token, "pageCount": pages,
                        "fields": [{"label": lbl, "value": str(row.get(k) or "")} for k, lbl in lx.DETAIL_FIELDS]}
        self.viewerChanged.emit()
        self.viewRequested.emit(int(letter_id))

    @Slot(int, int, result=int)
    def rotateViewerPage(self, page_no, delta):
        """تدوير صفحة الكتاب المعروض ربع دورة (delta = 90 أو -90) وحفظ ذلك — الملف الأصلي لا يُمس.
        الطباعة والتنزيل والمشاركة تستخدم الصفحة معتدلة بعدها."""
        v = self._viewer
        if not v or not v.get("hasFile"):
            return 0
        lid = int(v["id"])
        try:
            deg = store.set_page_rotation(self.app.db.db_path, lid,
                                          page_no, self._rot(lid).get(page_no, 0) + int(delta))
        except Exception as e:
            self.app.notify.emit("bad", "تعذر حفظ التدوير", str(e))
            return 0
        path, _ = lx.letter_file(self.app.db.db_path, lid)
        token = uuid.uuid4().hex[:12]
        provider = getattr(self.app, "page_provider", None)
        if provider is not None and path:
            provider.register(token, path, self._rot(lid))
        self._viewer = dict(v, token=token)
        self.viewerChanged.emit()
        return deg

    @Slot(int, result=bool)
    def printLetter(self, letter_id):
        """يطبع الكتاب الأصلي (كل صفحاته)، أو بطاقة بياناته إن كان إدخالاً يدوياً بلا ملف."""
        row, path, _ = self._letter(letter_id)
        if row is None:
            return False
        printer = _ask_printer("طباعة الكتاب")
        if printer is None:
            return False
        try:
            if path:
                lx.print_file(printer, path, rotations=self._rot(letter_id))
            else:
                lx.print_details(printer, row, self._font())
        except Exception as e:
            self.app.notify.emit("bad", "تعذرت الطباعة", str(e))
            return False
        self.app.notify.emit("ok", "أُرسل للطباعة", "أُرسل الكتاب إلى الطابعة.")
        return True

    @Slot(int, result=bool)
    def printDetails(self, letter_id):
        row, _, _ = self._letter(letter_id)
        if row is None:
            return False
        printer = _ask_printer("طباعة بطاقة بيانات الكتاب")
        if printer is None:
            return False
        lx.print_details(printer, row, self._font())
        self.app.notify.emit("ok", "أُرسل للطباعة", "أُرسلت بطاقة بيانات الكتاب إلى الطابعة.")
        return True

    @Slot(int, result=str)
    def downloadLetter(self, letter_id):
        """ينزّل نسخة من الكتاب الأصلي (أو بطاقة بياناته PDF) إلى مكان يختاره المستخدم."""
        row, path, name = self._letter(letter_id)
        if row is None:
            return ""
        ext = os.path.splitext(path)[1] if path else ".pdf"
        suggested = lx.suggested_name(row, name)
        if not suggested.lower().endswith(ext.lower()):
            suggested += ext
        out = _ask_save_path("تنزيل نسخة من الكتاب",
                             os.path.join(os.path.expanduser("~"), "Downloads", suggested),
                             f"الكتاب (*{ext})")
        if not out:
            return ""
        try:
            if path:
                lx.rotated_copy(path, out, self._rot(letter_id))
            else:
                lx.export_details_pdf(row, out, self._font())
        except Exception as e:
            self.app.notify.emit("bad", "تعذر التنزيل", str(e))
            return ""
        self.app.notify.emit("ok", "تم التنزيل", f"حُفظت نسخة في:\n{out}")
        return out

    def _share_path(self, letter_id):
        """ملف قابل للمشاركة: الأصل، أو بطاقة PDF تُنشأ في مجلد البرنامج لإدخال يدوي."""
        row, path, name = self._letter(letter_id)
        if row is None:
            return None
        folder = os.path.join(os.path.dirname(os.path.abspath(self.app.db.db_path)), "exports")
        if path:
            rot = self._rot(letter_id)
            if not rot:
                return path
            os.makedirs(folder, exist_ok=True)     # نسخة معتدلة للمشاركة؛ الأصل المؤرشف لا يتغير
            return lx.rotated_copy(path, os.path.join(folder, lx.suggested_name(row, name)), rot)
        os.makedirs(folder, exist_ok=True)
        return lx.export_details_pdf(row, os.path.join(folder, lx.suggested_name(row)), self._font())

    @Slot(int, result=bool)
    def copyLetterFile(self, letter_id):
        """ينسخ ملف الكتاب إلى الحافظة: الصقه (Ctrl+V) في واتساب أو تيليجرام أو البريد أو أي مجلد."""
        from PySide6.QtCore import QMimeData
        from PySide6.QtGui import QGuiApplication
        try:
            path = self._share_path(letter_id)
        except Exception as e:
            self.app.notify.emit("bad", "تعذرت المشاركة", str(e))
            return False
        if not path:
            return False
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(path)])
        QGuiApplication.clipboard().setMimeData(mime)
        self.app.notify.emit("ok", "نُسخ الملف",
                             "الصقه (Ctrl+V) في واتساب أو تيليجرام أو رسالة البريد أو أي مجلد لمشاركته.")
        return True

    @Slot(int)
    def showLetterInFolder(self, letter_id):
        path = self._share_path(letter_id)
        if path:
            _show_in_folder(path)

    @Slot(int)
    def openLetterExternally(self, letter_id):
        from PySide6.QtGui import QDesktopServices
        path = self._share_path(letter_id)
        if path:
            QDesktopServices.openUrl(QUrl.fromLocalFile(path))

    @Slot("QVariantMap")
    def search(self, params):
        self._params = dict(params or {})
        self.refresh()

    @Slot()
    def refresh(self):
        p = self._params
        keyword = str(p.get("keyword") or "").strip()
        filters = {"sender_type": str(p.get("senderType") or ""),
                   "letter_number": str(p.get("number") or "").strip()}
        if p.get("useDates"):
            filters.update(date_from=str(p.get("dateFrom") or ""), date_to=str(p.get("dateTo") or ""))
        db = self.app.db
        rows = list(db.search(keyword=keyword, **filters)) if (keyword or any(filters.values())) \
            else list(db.get_all())
        # البحث في النص الكامل المطبَّع للكتب المقروءة (إن رُحّلت القاعدة)
        if keyword:
            try:
                if store.schema_version(db.db_path) >= store.SCHEMA_VERSION:
                    fts_ids = set(store.full_text_search(db.db_path, keyword))
                    seen = {r["id"] for r in rows}
                    rows += [r for r in db.search(**filters) if r["id"] in fts_ids and r["id"] not in seen]
            except Exception:
                pass
        out = [logic.row_dict(r) for r in rows]
        want = str(p.get("direction") or "")
        if want:
            out = [r for r in out if r["direction"] == want]
        key, desc = self._sort
        out.sort(key=lambda r: (r[key] if key == "id" else str(r[key] or "")), reverse=desc)
        self._rows = out
        self.changed.emit()

    @Slot(str)
    def sortBy(self, key):
        if key not in SORT_KEYS:
            return
        self._sort = (key, not self._sort[1]) if self._sort[0] == key else (key, key in ("id", "date"))
        self.refresh()

    @Slot(int)
    def edit(self, letter_id):
        self.editor.loadForEdit(letter_id)
        self.editRequested.emit(letter_id)

    @Slot(int)
    def deleteLetter(self, letter_id):
        """يُستدعى بعد تأكيد المستخدم في الواجهة."""
        try:
            store.delete_letter(self.app.db.db_path, int(letter_id))
        except Exception as e:
            self.app.notify.emit("bad", "تعذر الحذف", str(e))
            return
        self.app.notify.emit("ok", "تم الحذف", f"حُذف الكتاب رقم {letter_id}.")
        self.app.dataChanged.emit()


# ============================================================================ النسخ الاحتياطي
class BackupBridge(QObject):
    changed = Signal()

    def __init__(self, app):
        super().__init__()
        self.app = app
        app.dataChanged.connect(self.changed)

    count = Property(int, lambda self: self.app.db.count(), notify=changed)

    @Slot()
    def backupNow(self):
        from datetime import datetime
        default = f"نسخة_احتياطية_{datetime.now().strftime('%Y-%m-%d_%H-%M')}.db"
        path, _ = QFileDialog.getSaveFileName(None, "حفظ النسخة الاحتياطية", default,
                                              "ملفات قاعدة البيانات (*.db)")
        if not path:
            return
        try:
            self.app.db.backup_to(path)
            self.app.notify.emit("ok", "تم", "تم إنشاء النسخة الاحتياطية بنجاح.")
        except Exception as e:
            self.app.notify.emit("bad", "خطأ", f"حدث خطأ أثناء النسخ الاحتياطي:\n{e}")

    @Slot(result=str)
    def chooseRestoreFile(self):
        path, _ = QFileDialog.getOpenFileName(None, "اختيار ملف النسخة الاحتياطية", "",
                                              "ملفات قاعدة البيانات (*.db)")
        return path or ""

    @Slot(str)
    def restore(self, path):
        """يُستدعى بعد تأكيد المستخدم (الاستعادة تستبدل كل البيانات الحالية)."""
        try:
            self.app.db.restore_from(path)
            self.app.notify.emit("ok", "تم", "تمت الاستعادة بنجاح.")
            self.app.dataChanged.emit()
        except Exception as e:
            self.app.notify.emit("bad", "خطأ", f"حدث خطأ أثناء الاستعادة:\n{e}")


# ============================================================================ الإعدادات
def _ensure_ollama_async():
    """تشغيل الخادم المحلي في الخلفية بعد تفعيل نموذج (لا يحجب الواجهة)."""
    import threading
    from archive_ai import ollama_runtime

    def go():
        try:
            ollama_runtime.shared(pipeline.app_base_dir()).ensure_running()
        except Exception:
            pass
    threading.Thread(target=go, daemon=True).start()


class _VisionJob(QThread):
    """تنزيل نموذج القراءة البصرية (pull) أو حفظه حزمةً في مجلد (export) خارج خيط الواجهة."""
    progress = Signal(str)
    finished_ok = Signal(str)
    failed = Signal(str)

    def __init__(self, kind, model, out_dir=None):
        super().__init__()
        self.kind, self.model, self.out_dir = kind, model, out_dir

    def run(self):
        from archive_ai import model_pack, ollama_runtime, vision
        try:
            rt = ollama_runtime.shared(pipeline.app_base_dir())
            if self.kind == "pull":
                self.progress.emit("تشغيل الخادم المحلي…")
                if not rt.ensure_running():
                    raise RuntimeError("تعذر تشغيل خادم النموذج المحلي (Ollama) المرفق بالبرنامج.")
                vision.pull_model(rt.client, self.model, progress=self.progress.emit)
                self.finished_ok.emit(f"✔ نُزّل النموذج {self.model} وفُعّلت القراءة البصرية المعمّقة.")
            else:
                ver = rt.client.version() if rt.client.is_available() else None
                meta = model_pack.create_pack(rt.models, self.model, self.out_dir, ollama_version=ver,
                                              note="القراءة البصرية المعمّقة", progress=self.progress.emit)
                self.finished_ok.emit(f"✔ حُفظت الحزمة ({meta['total_bytes'] / 1e9:.1f} GB) في: {self.out_dir}"
                                      " — انسخ المجلد إلى بقية الأجهزة وثبّته من الإعدادات.")
        except Exception as e:
            self.failed.emit(str(e))


class SettingsBridge(QObject):
    changed = Signal()
    winChanged = Signal()
    packChanged = Signal()
    compareChanged = Signal()
    saved = Signal()

    def __init__(self, app):
        super().__init__()
        self.app = app
        self._data = {}
        self._win = {"ok": False, "text": "", "canEnable": False}
        self._pack = {"busy": False, "text": ""}
        self._cmp = {"busy": False, "status": "", "note": "", "rows": []}
        self._pack_worker = None
        self._cmp_worker = None
        self._vision = {"busy": False, "text": ""}
        self._vision_job = None
        self.reload()

    data = Property("QVariantMap", lambda self: self._data, notify=changed)
    winStatus = Property("QVariantMap", lambda self: self._win, notify=winChanged)
    packStatus = Property("QVariantMap", lambda self: self._pack, notify=packChanged)
    compare = Property("QVariantMap", lambda self: self._cmp, notify=compareChanged)
    visionChanged = Signal()
    visionStatus = Property("QVariantMap", lambda self: self._vision, notify=visionChanged)

    @Slot()
    def reload(self):
        from ui.settings_page import AI_MODELS, OCR_ENGINES
        cfg = self.app.load_config()
        names = cfg.get("own_org_names") or []
        if isinstance(names, str):
            names = [names]
        units = ou.units_from_config(cfg)
        self._data = {
            "ocrEngine": cfg.get("ocr_engine", "auto"),
            "ocrEngines": [{"key": k, "text": v} for k, v in OCR_ENGINES],
            "ownNames": "\n".join(names),
            "useLlm": bool(cfg.get("use_local_llm")),
            "localModel": cfg.get("local_model", ""),
            "defaultModel": pipeline.DEFAULT_LOCAL_MODEL,
            "levels": [{"key": k, "title": t, "text": "\n".join(units.get(k, []))}
                       for k, t, _ in ou.LEVELS],
            "defaultMinistry": cfg.get("default_ministry") or ou.DEFAULT_MINISTRY,
            "cloudEnabled": bool(cfg.get("cloud_ai_enabled")),
            "apiKey": cfg.get("api_key", ""),
            "model": cfg.get("model", "claude-sonnet-5"),
            "aiModels": [{"key": k, "text": v} for k, v in AI_MODELS],
            "isWindows": os.name == "nt",
        }
        self._data.update(self._vision_info(cfg))
        self.changed.emit()
        self.refreshWin()

    @Slot("QVariantMap", result=bool)
    def save(self, d):
        cfg = self.app.load_config()          # دمج: لا نفقد أي إعداد آخر
        levels = {}
        for k in ou.LEVEL_KEYS:
            seen, out = set(), []
            for n in str((d.get("levels") or {}).get(k) or "").splitlines():
                n = " ".join(n.split())
                if n and ou.normalize(n) not in seen:
                    seen.add(ou.normalize(n))
                    out.append(n)
            levels[k] = out
        cfg.update({
            "own_org_names": [n.strip() for n in str(d.get("ownNames") or "").splitlines() if n.strip()],
            "local_model": str(d.get("localModel") or "").strip(),
            "use_local_llm": bool(d.get("useLlm")),
            "use_vision": bool(d.get("useVision")),
            "ocr_engine": d.get("ocrEngine") or "auto",
            "org_units": levels,
            "default_ministry": " ".join(str(d.get("defaultMinistry") or "").split()) or ou.DEFAULT_MINISTRY,
        })
        if "apiKey" in d:
            cfg["api_key"] = str(d.get("apiKey") or "").strip()
        if d.get("model"):
            cfg["model"] = d.get("model")
        self.app.save_config(cfg)
        self.reload()
        self.saved.emit()
        self.app.notify.emit("ok", "تم", "تم حفظ الإعدادات بنجاح.")
        return True

    # ---------------- قارئ ويندوز
    @Slot()
    def refreshWin(self):
        from ui.settings_page import windows_ocr_status
        ok, msg = windows_ocr_status()
        self._win = {"ok": ok, "text": "قارئ ويندوز: " + msg, "canEnable": os.name == "nt" and not ok}
        self.winChanged.emit()

    @Slot(result=bool)
    def enableWindowsOcr(self):
        """يُستدعى بعد موافقة المستخدم في الواجهة؛ يطلب ويندوز صلاحية المسؤول."""
        from ui.settings_page import enable_windows_arabic_ocr, windows_ocr_status
        try:
            started = enable_windows_arabic_ocr()
            err = "رُفض طلب الصلاحية أو تعذر تشغيل PowerShell."
        except Exception as e:
            started, err = False, str(e)
        if not started:
            self.app.notify.emit("warn", "لم يبدأ التفعيل", err + "\n\n" + windows_ocr_status()[1])
        return bool(started)

    # ---------------- القراءة البصرية المعمّقة
    def _vision_info(self, cfg):
        from archive_ai import model_pack, ollama_runtime, vision
        model = cfg.get("vision_model") or vision.VISION_MODEL
        try:
            installed = bool(model_pack.verify_installed(ollama_runtime.models_dir(), model)[0])
        except Exception:
            installed = False
        ram = vision.total_ram_gb()
        return {"useVision": bool(cfg.get("use_vision")), "visionModel": model,
                "visionInstalled": installed, "ramGb": round(ram, 1) if ram else 0,
                "ramOk": ram is None or ram >= vision.MIN_RAM_GB - 0.5, "minRam": vision.MIN_RAM_GB}

    def _set_vision(self, busy, text):
        self._vision = {"busy": busy, "text": text}
        self.visionChanged.emit()

    def _start_vision_job(self, job):
        self._vision_job = job
        job.progress.connect(lambda t: self._set_vision(True, t))
        job.finished_ok.connect(self._vision_done)
        job.failed.connect(lambda m: (self._set_vision(False, ""),
                                      self.app.notify.emit("bad", "تعذّرت العملية", m)))
        job.start()

    @Slot()
    def downloadVision(self):
        """تنزيل النموذج مرة واحدة (يحتاج الإنترنت لهذه الخطوة فقط؛ لا يُرسل أي كتاب)."""
        if self._vision.get("busy"):
            return
        self._set_vision(True, "بدء التنزيل…")
        self._start_vision_job(_VisionJob("pull", self._data.get("visionModel")))

    @Slot()
    def exportVision(self):
        if self._vision.get("busy") or not self._data.get("visionInstalled"):
            return
        folder = QFileDialog.getExistingDirectory(None, "اختر مجلداً فارغاً لحفظ حزمة النموذج (مثل قرص USB)")
        if not folder:
            return
        out = os.path.join(folder, "model_pack")
        self._set_vision(True, "حفظ الحزمة…")
        self._start_vision_job(_VisionJob("export", self._data.get("visionModel"), out))

    def _vision_done(self, msg):
        if "نُزّل" in msg:
            cfg = self.app.load_config()
            cfg["use_vision"] = True
            cfg.setdefault("vision_model", self._data.get("visionModel"))
            self.app.save_config(cfg)
            _ensure_ollama_async()
        self._set_vision(False, msg)
        self.reload()

    # ---------------- حزمة النموذج
    @Slot()
    def installPack(self):
        from archive_ai import model_pack
        from ui.settings_page import PackInstallWorker
        folder = QFileDialog.getExistingDirectory(None, "اختر مجلد حزمة النموذج (يحتوي pack.json)")
        if not folder:
            return
        try:
            meta = model_pack.read_pack(folder)
        except model_pack.PackError as e:
            self.app.notify.emit("warn", "حزمة غير صالحة", str(e))
            return
        self._set_pack(True, f"تثبيت {meta['model']} ({meta.get('total_bytes', 0) / 1e9:.1f} GB)…")
        w = self._pack_worker = PackInstallWorker(folder)
        w.progress.connect(lambda t: self._set_pack(True, t))
        w.finished_ok.connect(self._pack_done)
        w.failed.connect(self._pack_failed)
        w.start()

    def _set_pack(self, busy, text):
        self._pack = {"busy": busy, "text": text}
        self.packChanged.emit()

    def _pack_done(self, model):
        self._set_pack(False, f"✔ ثُبّت النموذج {model} وتم التحقق من بصمات جميع ملفاته.")
        cfg = self.app.load_config()
        if "-vl" in model:                    # نموذج رؤية: القراءة البصرية المعمّقة لا الاستخراج النصي
            cfg["vision_model"] = model
            cfg["use_vision"] = True
            self.app.save_config(cfg)
            _ensure_ollama_async()
            self.reload()
            return
        if not (cfg.get("local_model") or "").strip():
            cfg["local_model"] = model
        cfg["use_local_llm"] = True
        self.app.save_config(cfg)
        self.reload()

    def _pack_failed(self, msg):
        self._set_pack(False, "")
        self.app.notify.emit("bad", "فشل التثبيت", msg)

    # ---------------- مقارنة المحرّكين
    @Slot()
    def resetCompare(self):
        from ui.settings_page import windows_ocr_status
        ok, msg = windows_ocr_status()
        self._cmp = {"busy": False, "status": "", "note": "" if ok else "تنبيه: " + msg, "rows": []}
        self.compareChanged.emit()

    @Slot()
    def pickCompare(self):
        path, _ = QFileDialog.getOpenFileName(None, "اختيار كتاب", "", FILE_FILTER)
        if path:
            self.runCompare(path)

    @Slot(str)
    def runCompare(self, path):
        from ui.settings_page import CompareWorker
        self._cmp = dict(self._cmp, busy=True, status=os.path.basename(path), rows=[])
        self.compareChanged.emit()
        w = self._cmp_worker = CompareWorker(path, self.app.load_config())
        w.progress.connect(self._cmp_progress)
        w.finished_ok.connect(self.compare_done)
        w.failed.connect(self._cmp_failed)
        w.start()

    def _cmp_progress(self, text):
        self._cmp = dict(self._cmp, status=text)
        self.compareChanged.emit()

    def _cmp_failed(self, msg):
        self._cmp = dict(self._cmp, busy=False, status=msg)
        self.compareChanged.emit()

    def compare_done(self, out):
        from ui.settings_page import COMPARE_FIELDS, _field_text, windows_ocr_status
        (rt, tt), (rw, tw) = out["tesseract"], out["windows"]
        rows = [(lab, _field_text(rt, k), _field_text(rw, k)) for k, lab in COMPARE_FIELDS]
        rows.append(("زمن القراءة", f"{tt:.1f} ث", f"{tw:.1f} ث"))
        rows.append(("حقول تحتاج مراجعة", str(rt.review.review_count), str(rw.review.review_count)))
        note = self._cmp.get("note", "")
        if any("Tesseract" in w for w in rw.review.warnings):
            note = ("تنبيه: قارئ ويندوز غير متاح، فقُرئ العمود الثاني بـ Tesseract أيضاً. "
                    + windows_ocr_status()[1])
        self._cmp = {"busy": False, "note": note,
                     "status": "اكتملت المقارنة — الخانات الملونة اختلف فيها المحرّكان.",
                     "rows": [{"field": n, "a": a or "—", "b": b or "—", "diff": a != b}
                              for n, a, b in rows]}
        self.compareChanged.emit()

    @Slot()
    def cancelCompare(self):
        if self._cmp_worker and self._cmp_worker.isRunning():
            self._cmp_worker.cancel_event.set()

