# -*- coding: utf-8 -*-
"""
صفحة الإعدادات + أداة «مقارنة محرّكي القراءة» (Tesseract مقابل قارئ ويندوز المدمج) على كتب
المستخدم نفسه. كل شيء يعمل على هذا الجهاز فقط.
"""

import os
import threading
import time

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (
    QButtonGroup, QCheckBox, QComboBox, QDialog, QFileDialog, QGridLayout, QHBoxLayout,
    QHeaderView, QLabel, QLineEdit, QMessageBox, QProgressBar, QPushButton, QRadioButton,
    QScrollArea, QTableWidget, QTableWidgetItem, QTextEdit, QVBoxLayout, QWidget,
)

import config as app_config
from archive_ai import model_pack, ollama_runtime
from archive_ai import org_units as ou
from archive_ai import pipeline as ai_pipeline
from archive_ai.schema import KIND_LABELS_AR, PRIORITY_LABELS_AR
from ui import theme
from ui.widgets import PageHeader, card, label, page_layout

AI_MODELS = [
    ("claude-haiku-4-5-20251001", "سريع واقتصادي (Haiku)"),
    ("claude-sonnet-5", "متوازن (Sonnet)"),
    ("claude-opus-5", "أعلى دقة (Opus)"),
]
OCR_ENGINES = [
    ("auto", "تلقائي (موصى به): قارئ ويندوز إن توفر، وإلا Tesseract"),
    ("windows", "قارئ ويندوز المدمج"),
    ("tesseract", "Tesseract (المرفق مع البرنامج)"),
]


def enable_windows_arabic_ocr():
    """يطلب من ويندوز (بصلاحية المسؤول) تفعيل ميزة القراءة الضوئية العربية. يرجع True إن بدأ."""
    import ctypes
    from archive_ai.win_ocr import ARABIC_CAPABILITY
    cmd = (f"-NoProfile -Command \"Add-WindowsCapability -Online -Name '{ARABIC_CAPABILITY}'; "
           "Read-Host 'Done. Press Enter to close'\"")
    return ctypes.windll.shell32.ShellExecuteW(None, "runas", "powershell.exe", cmd, None, 1) > 32
DOC_FILTER = "مستندات (*.pdf *.jpg *.jpeg *.png *.tif *.tiff)"


def windows_ocr_status():
    """(متاح؟، وصف) لقارئ ويندوز للعربية على هذا الجهاز."""
    if os.name != "nt":
        return False, "قارئ ويندوز متاح على أنظمة ويندوز 10/11 فقط."
    try:
        from archive_ai.win_ocr import INSTALL_HINT, WindowsOcrEngine, available_languages
        langs = available_languages()
        if WindowsOcrEngine().is_available():
            return True, "متاح — لغات القراءة المثبتة: " + "، ".join(langs)
        return False, "غير مفعّل للعربية. " + INSTALL_HINT
    except Exception as e:
        return False, f"تعذر الوصول إلى قارئ ويندوز: {e}"


# ======================================================================
class PackInstallWorker(QThread):
    progress = Signal(str)
    finished_ok = Signal(str)
    failed = Signal(str)

    def __init__(self, pack_dir):
        super().__init__()
        self.pack_dir = pack_dir

    def run(self):
        try:
            self.finished_ok.emit(model_pack.install_pack(self.pack_dir, ollama_runtime.models_dir(),
                                                          progress=self.progress.emit))
        except model_pack.PackError as e:
            self.failed.emit(str(e))
        except Exception as e:
            self.failed.emit(f"خطأ غير متوقع: {e}")


# ======================================================================
COMPARE_FIELDS = [
    ("document_number", "رقم الكتاب"), ("document_date", "التاريخ"), ("sender", "الجهة المرسلة"),
    ("recipient", "الجهة المستلمة"), ("subject", "الموضوع"), ("document_kind", "نوع المستند"),
    ("priority", "الأولوية"), ("attachments", "المرفقات"), ("related_documents", "الكتب المشار إليها"),
]


def _field_text(res, key):
    rv = res.review
    if key == "document_kind":
        return KIND_LABELS_AR.get(rv.document_type, rv.document_type or "")
    fr = rv.fields.get(key)
    if fr is None or fr.value in (None, "", []):
        return ""
    if key == "priority":
        return PRIORITY_LABELS_AR.get(fr.value, fr.value)
    if key == "document_date":
        return fr.normalized or fr.value
    return "؛ ".join(fr.value) if isinstance(fr.value, list) else str(fr.value)


class CompareWorker(QThread):
    progress = Signal(str)
    finished_ok = Signal(object)
    failed = Signal(str)

    def __init__(self, path, cfg):
        super().__init__()
        self.path, self.cfg = path, cfg
        self.cancel_event = threading.Event()

    def run(self):
        out = {}
        try:
            for eng, name in (("tesseract", "Tesseract"), ("windows", "قارئ ويندوز")):
                self.progress.emit(f"القراءة بـ {name}…")
                s = ai_pipeline.EngineSettings.from_config(self.cfg)
                s.ocr_engine, s.read_mode, s.use_llm = eng, "force_ocr", False
                t0 = time.perf_counter()
                res = ai_pipeline.analyze(self.path, s, [], cancel_event=self.cancel_event)
                out[eng] = (res, time.perf_counter() - t0)
            self.finished_ok.emit(out)
        except InterruptedError:
            self.failed.emit("أُلغيت المقارنة.")
        except Exception as e:
            self.failed.emit(f"تعذرت المقارنة: {e}")


class EngineCompareDialog(QDialog):
    """يقرأ الكتاب نفسه بالمحرّكين (قراءة ضوئية إجبارية) ويعرض الحقول جنباً إلى جنب."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("مقارنة محرّكي القراءة الضوئية")
        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.resize(900, 600)
        self.worker = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.addWidget(label("اختر كتاباً ممسوحاً ضوئياً من كتبكم: يُقرأ مرتين (Tesseract ثم قارئ "
                            "ويندوز) ويُعرض ما استخرجه كل محرّك. لا يُحفظ أي شيء.", "Muted", wrap=True))
        row = QHBoxLayout()
        self.pick_btn = QPushButton("اختيار كتاب ومقارنة")
        self.pick_btn.setObjectName("PrimaryBtn")
        self.pick_btn.clicked.connect(self.pick)
        row.addWidget(self.pick_btn)
        self.status = label("", "Muted")
        row.addWidget(self.status, 1)
        self.bar = QProgressBar()
        self.bar.setRange(0, 0)
        self.bar.setVisible(False)
        self.bar.setMaximumWidth(200)
        row.addWidget(self.bar)
        lay.addLayout(row)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["الحقل", "Tesseract", "قارئ ويندوز"])
        self.table.verticalHeader().setVisible(False)
        self.table.setWordWrap(True)
        self.table.setAlternatingRowColors(True)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        hh.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        lay.addWidget(self.table, 1)
        self.note = label("", "Muted", wrap=True)
        lay.addWidget(self.note)
        ok, msg = windows_ocr_status()
        if not ok:
            self.note.setText("تنبيه: " + msg)

    def pick(self, path=None):
        if not path:
            path, _ = QFileDialog.getOpenFileName(self, "اختيار كتاب", "", DOC_FILTER)
        if not path:
            return
        self.pick_btn.setEnabled(False)
        self.bar.setVisible(True)
        self.status.setText(os.path.basename(path))
        self.worker = CompareWorker(path, app_config.load_config())
        self.worker.progress.connect(self.status.setText)
        self.worker.finished_ok.connect(self._done)
        self.worker.failed.connect(self._failed)
        self.worker.start()

    def _failed(self, msg):
        self.pick_btn.setEnabled(True)
        self.bar.setVisible(False)
        self.status.setText(msg)

    def _done(self, out):
        self.pick_btn.setEnabled(True)
        self.bar.setVisible(False)
        (rt, tt), (rw, tw) = out["tesseract"], out["windows"]
        rows = [(lab, _field_text(rt, k), _field_text(rw, k)) for k, lab in COMPARE_FIELDS]
        rows.append(("زمن القراءة", f"{tt:.1f} ث", f"{tw:.1f} ث"))
        rows.append(("حقول تحتاج مراجعة", str(rt.review.review_count), str(rw.review.review_count)))
        self.table.setRowCount(0)
        for name, a, b in rows:
            i = self.table.rowCount()
            self.table.insertRow(i)
            for c, v in enumerate((name, a or "—", b or "—")):
                it = QTableWidgetItem(v)
                if c and a != b:
                    it.setForeground(theme_color("warn"))
                self.table.setItem(i, c, it)
        self.table.resizeRowsToContents()
        used_tess = any("Tesseract" in w for w in rw.review.warnings)
        self.status.setText("اكتملت المقارنة — الخانات الملونة اختلف فيها المحرّكان.")
        if used_tess:
            self.note.setText("تنبيه: قارئ ويندوز غير متاح، فقُرئ العمود الثاني بـ Tesseract أيضاً. "
                              + windows_ocr_status()[1])

    def reject(self):
        if self.worker and self.worker.isRunning():
            self.worker.cancel_event.set()
            self.worker.wait(5000)
        super().reject()


def theme_color(key):
    from PySide6.QtGui import QColor
    return QColor(theme.color(key))


# ======================================================================
class SettingsPage(QWidget):
    theme_changed = Signal(str)

    def __init__(self):
        super().__init__()
        self._build_ui()
        self._load_current()

    def _build_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        host = QWidget()
        scroll.setWidget(host)
        outer.addWidget(scroll)
        root = page_layout(host)
        root.addWidget(PageHeader("الإعدادات", "كل المحركات تعمل على هذا الجهاز دون إنترنت."))

        # ----- المظهر
        a, al = card(QHBoxLayout)
        al.addWidget(label("المظهر", "SectionTitle"))
        al.addSpacing(16)
        self.theme_group = QButtonGroup(self)
        self.light_radio = QRadioButton("فاتح")
        self.dark_radio = QRadioButton("داكن")
        for i, r in enumerate((self.light_radio, self.dark_radio)):
            self.theme_group.addButton(r, i)
            al.addWidget(r)
        al.addStretch()
        self.theme_group.idToggled.connect(self._theme_toggled)
        root.addWidget(a)

        # ----- الهيكل التنظيمي (قوائم حقل «الجهة» المنسدلة)
        u, ul = card(QGridLayout)
        ul.addWidget(label("الهيكل التنظيمي — قوائم حقل الجهة", "SectionTitle"), 0, 0, 1, 5)
        ul.addWidget(label("اسم في كل سطر. تُضاف الأسماء الجديدة تلقائياً عند حفظ أي كتاب، ويختار "
                           "البرنامج الاسم الأقرب لما قرأه من الكتاب.", "Muted", wrap=True),
                     1, 0, 1, 5)
        self.unit_edits = {}
        for i, (key, title, _word) in enumerate(ou.LEVELS):
            ul.addWidget(label(title, None), 2, i)
            ed = QTextEdit()
            ed.setAcceptRichText(False)
            ed.setFixedHeight(120)
            self.unit_edits[key] = ed
            ul.addWidget(ed, 3, i)
            ul.setColumnStretch(i, 1)
        dm = QHBoxLayout()
        dm.addWidget(label("الوزارة الافتراضية للكتب الواردة", None))
        self.default_ministry_edit = QLineEdit()
        dm.addWidget(self.default_ministry_edit, 1)
        ul.addLayout(dm, 4, 0, 1, 5)
        root.addWidget(u)

        # ----- القراءة الضوئية
        o, ol = card(QGridLayout)
        ol.addWidget(label("محرّك القراءة الضوئية (OCR)", "SectionTitle"), 0, 0, 1, 3)
        ol.addWidget(label("المحرّك", None), 1, 0)
        self.ocr_combo = QComboBox()
        for k, v in OCR_ENGINES:
            self.ocr_combo.addItem(v, k)
        ol.addWidget(self.ocr_combo, 1, 1)
        self.compare_btn = QPushButton("مقارنة المحرّكين على كتاب…")
        self.compare_btn.setIcon(theme.icon("compare"))
        self.compare_btn.clicked.connect(self.open_compare)
        ol.addWidget(self.compare_btn, 1, 2)
        self.win_status = label("", "Muted", wrap=True)
        self.win_status.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        ol.addWidget(self.win_status, 2, 0, 1, 2)
        win_btns = QHBoxLayout()
        self.enable_win_btn = QPushButton("تفعيل قارئ ويندوز للعربية…")
        self.enable_win_btn.clicked.connect(self.enable_windows_ocr)
        self.recheck_btn = QPushButton("تحديث الحالة")
        self.recheck_btn.setObjectName("LinkBtn")
        self.recheck_btn.clicked.connect(self.refresh_win_status)
        win_btns.addWidget(self.enable_win_btn)
        win_btns.addWidget(self.recheck_btn)
        ol.addLayout(win_btns, 2, 2)
        ol.addWidget(label("ملفات PDF التي تحتوي طبقة نص تُقرأ مباشرة دون OCR. قارئ ويندوز مدمج في "
                           "النظام ومجاني، ويحتاج تفعيل حزمة العربية مرة واحدة.", "Muted", wrap=True),
                     3, 0, 1, 3)
        ol.setColumnStretch(1, 1)
        root.addWidget(o)

        # ----- الاستخراج
        e, el = card(QGridLayout)
        el.addWidget(label("استخراج الحقول", "SectionTitle"), 0, 0, 1, 2)
        el.addWidget(label("أسماء جهتنا\n(سطر لكل اسم)", None), 1, 0, Qt.AlignmentFlag.AlignTop)
        self.own_names_edit = QTextEdit()
        self.own_names_edit.setFixedHeight(80)
        self.own_names_edit.setPlaceholderText("مثال:\nوزارة التخطيط\nدائرة الشؤون الإدارية")
        el.addWidget(self.own_names_edit, 1, 1)
        self.use_llm_check = QCheckBox("تحسين الاستخراج بنموذج لغوي محلي (اختياري، أبطأ: ~30–60 ثانية "
                                       "للكتاب، ويحتاج تثبيت حزمة نموذج)")
        el.addWidget(self.use_llm_check, 2, 0, 1, 2)
        el.addWidget(label("النموذج اللغوي المحلي", None), 3, 0)
        self.local_model_edit = QLineEdit()
        self.local_model_edit.setPlaceholderText(f"افتراضي: {ai_pipeline.DEFAULT_LOCAL_MODEL}")
        el.addWidget(self.local_model_edit, 3, 1)
        el.addWidget(label("الاستخراج السريع بالقواعد يعمل دائماً فوراً ودون أي تنزيل. تُستخدم أسماء "
                           "جهتنا لتمييز الكتاب الصادر عن الوارد. النموذج الاختياري يعمل عبر Ollama على "
                           "هذا الجهاز فقط (127.0.0.1)، ولا يُرسل أي نص أو ملف إلى الإنترنت.",
                           "Muted", wrap=True), 4, 0, 1, 2)
        pr = QHBoxLayout()
        self.pack_btn = QPushButton("تثبيت حزمة نموذج من مجلد…")
        self.pack_btn.clicked.connect(self.install_pack)
        pr.addWidget(self.pack_btn)
        self.pack_status = label("", "Muted", wrap=True)
        pr.addWidget(self.pack_status, 1)
        el.addLayout(pr, 5, 0, 1, 2)
        el.setColumnStretch(1, 1)
        root.addWidget(e)

        # ----- الاستخراج السحابي القديم (مخفي ما لم يُفعَّل صراحة في config.json)
        self.cloud_box, cb = card(QGridLayout)
        cb.addWidget(label("الاستخراج السحابي (يُرسل الملف إلى خوادم خارجية)", "SectionTitle"),
                     0, 0, 1, 3)
        cb.addWidget(label("مفتاح API", None), 1, 0)
        self.api_key_edit = QLineEdit()
        self.api_key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        cb.addWidget(self.api_key_edit, 1, 1)
        self.show_key_btn = QPushButton("إظهار")
        self.show_key_btn.setCheckable(True)
        self.show_key_btn.toggled.connect(self._toggle_key_visibility)
        cb.addWidget(self.show_key_btn, 1, 2)
        cb.addWidget(label("النموذج", None), 2, 0)
        self.model_combo = QComboBox()
        for mid, lab in AI_MODELS:
            self.model_combo.addItem(lab, mid)
        cb.addWidget(self.model_combo, 2, 1, 1, 2)
        root.addWidget(self.cloud_box)

        row = QHBoxLayout()
        row.addStretch()
        self.save_btn = QPushButton("حفظ الإعدادات")
        self.save_btn.setObjectName("PrimaryBtn")
        self.save_btn.clicked.connect(self.save_settings)
        row.addWidget(self.save_btn)
        root.addLayout(row)
        root.addStretch()

    # ------------------------------------------------------------
    def _theme_toggled(self, bid, checked):
        if checked:
            self.theme_changed.emit("dark" if bid == 1 else "light")

    def set_theme_radio(self, name):
        self.theme_group.blockSignals(True)
        (self.dark_radio if name == "dark" else self.light_radio).setChecked(True)
        self.theme_group.blockSignals(False)

    def refresh_win_status(self):
        ok, msg = windows_ocr_status()
        self.win_status.setText(("● " if ok else "○ ") + "قارئ ويندوز: " + msg)
        self.win_status.setStyleSheet(f"color:{theme.color('ok' if ok else 'muted')};")
        self.enable_win_btn.setVisible(os.name == "nt" and not ok)
        self.recheck_btn.setVisible(os.name == "nt" and not ok)

    def enable_windows_ocr(self):
        ok = QMessageBox.question(
            self, "تفعيل قارئ ويندوز للعربية",
            "سيطلب ويندوز صلاحية المسؤول، ثم يُنزّل حزمة القراءة الضوئية العربية من تحديثات ويندوز "
            "(Microsoft) مرة واحدة — قد يستغرق ذلك عدة دقائق.\n"
            "لا يُرسل أي كتاب أو نص من البرنامج؛ بعد التفعيل تعمل القراءة دون إنترنت.\n"
            "عند انتهاء النافذة السوداء اضغط «تحديث الحالة». متابعة؟")
        if ok != QMessageBox.StandardButton.Yes:
            return
        try:
            started = enable_windows_arabic_ocr()
        except Exception as e:
            started, err = False, str(e)
        else:
            err = "رُفض طلب الصلاحية أو تعذر تشغيل PowerShell."
        if not started:
            QMessageBox.warning(self, "لم يبدأ التفعيل", err + "\n\n" + windows_ocr_status()[1])

    def showEvent(self, e):
        super().showEvent(e)
        self.refresh_win_status()
        self._load_units()        # تظهر الأسماء التي تعلّمها البرنامج عند الحفظ

    def open_compare(self):
        EngineCompareDialog(self).exec()

    def install_pack(self):
        folder = QFileDialog.getExistingDirectory(self, "اختر مجلد حزمة النموذج (يحتوي pack.json)")
        if not folder:
            return
        try:
            meta = model_pack.read_pack(folder)
        except model_pack.PackError as e:
            QMessageBox.warning(self, "حزمة غير صالحة", str(e))
            return
        self.pack_btn.setEnabled(False)
        self.pack_status.setText(f"تثبيت {meta['model']} ({meta.get('total_bytes', 0) / 1e9:.1f} GB)…")
        self._pack_worker = PackInstallWorker(folder)
        self._pack_worker.progress.connect(self.pack_status.setText)
        self._pack_worker.finished_ok.connect(self._pack_done)
        self._pack_worker.failed.connect(self._pack_failed)
        self._pack_worker.start()

    def _pack_done(self, model):
        self.pack_btn.setEnabled(True)
        self.pack_status.setText(f"✔ ثُبّت النموذج {model} وتم التحقق من بصمات جميع ملفاته.")
        if not self.local_model_edit.text().strip():
            self.local_model_edit.setText(model)
        self.use_llm_check.setChecked(True)
        self.save_settings()

    def _pack_failed(self, msg):
        self.pack_btn.setEnabled(True)
        self.pack_status.setText("")
        QMessageBox.warning(self, "فشل التثبيت", msg)

    def _toggle_key_visibility(self, checked):
        self.api_key_edit.setEchoMode(QLineEdit.EchoMode.Normal if checked
                                      else QLineEdit.EchoMode.Password)
        self.show_key_btn.setText("إخفاء" if checked else "إظهار")

    def _load_current(self):
        cfg = app_config.load_config()
        self.cloud_box.setVisible(bool(cfg.get("cloud_ai_enabled")))
        names = cfg.get("own_org_names") or []
        if isinstance(names, str):
            names = [names]
        self.own_names_edit.setPlainText("\n".join(names))
        self.local_model_edit.setText(cfg.get("local_model", ""))
        self.use_llm_check.setChecked(bool(cfg.get("use_local_llm")))
        self.ocr_combo.setCurrentIndex(max(0, self.ocr_combo.findData(cfg.get("ocr_engine"))))
        self.set_theme_radio(cfg.get("theme", "light"))
        self._load_units(cfg)
        self.api_key_edit.setText(cfg.get("api_key", ""))
        idx = self.model_combo.findData(cfg.get("model", "claude-sonnet-5"))
        if idx >= 0:
            self.model_combo.setCurrentIndex(idx)

    def _load_units(self, cfg=None):
        cfg = cfg or app_config.load_config()
        units = ou.units_from_config(cfg)
        for key, ed in self.unit_edits.items():
            ed.setPlainText("\n".join(units.get(key, [])))
        self.default_ministry_edit.setText(cfg.get("default_ministry") or ou.DEFAULT_MINISTRY)

    def units_from_editors(self):
        out = {}
        for key, ed in self.unit_edits.items():
            seen, names = set(), []
            for n in ed.toPlainText().splitlines():
                n = " ".join(n.split())
                if n and ou.normalize(n) not in seen:
                    seen.add(ou.normalize(n))
                    names.append(n)
            out[key] = names
        return out

    def save_settings(self):
        cfg = app_config.load_config()          # دمج: لا نفقد أي إعداد آخر
        cfg.update({
            "api_key": self.api_key_edit.text().strip(),
            "model": self.model_combo.currentData(),
            "own_org_names": [n.strip() for n in self.own_names_edit.toPlainText().splitlines()
                              if n.strip()],
            "local_model": self.local_model_edit.text().strip(),
            "use_local_llm": self.use_llm_check.isChecked(),
            "ocr_engine": self.ocr_combo.currentData(),
            "theme": "dark" if self.dark_radio.isChecked() else "light",
            "org_units": self.units_from_editors(),
            "default_ministry": " ".join(self.default_ministry_edit.text().split())
                                or ou.DEFAULT_MINISTRY,
        })
        app_config.save_config(cfg)
        QMessageBox.information(self, "تم", "تم حفظ الإعدادات بنجاح.")
