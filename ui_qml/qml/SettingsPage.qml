import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

PageBase {
    id: sp
    readonly property var d: Settings.data
    onActiveChanged: if (active) { Settings.reload(); load() }
    Connections { target: Settings; function onChanged() { sp.load() } }

    function load() {
        engine.currentIndex = Math.max(0, engine.indexOfValue(d.ocrEngine))
        own.text = d.ownNames || ""
        llm.checked = !!d.useLlm
        vis.checked = !!d.useVision
        localModel.text = d.localModel || ""
        ministry.text = d.defaultMinistry || ""
        for (var i = 0; i < levelRep.count; i++) levelRep.itemAt(i).area.text = d.levels[i].text
        apiKey.text = d.apiKey || ""
        aiModel.currentIndex = Math.max(0, aiModel.indexOfValue(d.model))
    }
    function save() {
        var lv = {}
        for (var i = 0; i < levelRep.count; i++) lv[d.levels[i].key] = levelRep.itemAt(i).area.text
        Settings.save({"ocrEngine": engine.currentValue, "ownNames": own.text, "useLlm": llm.checked,
                       "useVision": vis.checked,
                       "localModel": localModel.text, "levels": lv, "defaultMinistry": ministry.text,
                       "apiKey": apiKey.text, "model": aiModel.currentValue || d.model})
    }

    component Section: Card {
        property string heading: ""
        property string iconName: ""
        Layout.fillWidth: true
        pad: 24
        RowLayout {
            spacing: 10
            Layout.bottomMargin: 4
            Rectangle { width: 32; height: 32; radius: 9; color: Theme.primarySoft
                        Icon { anchors.centerIn: parent; name: iconName; tint: Theme.primary; size: 16 } }
            Txt { text: heading; size: 20; strong: true; display: true; Layout.fillWidth: true }
        }
    }

    ScrollView {
        id: sv
        anchors.fill: parent
        anchors.bottomMargin: 68
        contentWidth: availableWidth
        clip: true
        ColumnLayout {
            width: Math.min(sv.availableWidth - 64, 900)
            x: (sv.availableWidth - width) / 2
            spacing: 16
            Item { height: 4 }
            Section {
                heading: "المظهر"; iconName: "sun"
                RowLayout {
                    spacing: 16
                    Repeater {
                        model: [{"key": "light", "text": "فاتح", "bg": "#F4F5F7", "side": "#0F2A4A", "card": "#FFFFFF"},
                                {"key": "dark", "text": "داكن", "bg": "#0A1220", "side": "#07101D", "card": "#111C2D"}]
                        Rectangle {
                            readonly property bool on: App.theme === modelData.key
                            width: 190; height: 120; radius: 10
                            color: Theme.surface
                            border.width: on ? 2 : 1
                            border.color: on ? Theme.primary : Theme.border
                            Rectangle {
                                anchors.fill: parent; anchors.margins: 10; anchors.bottomMargin: 36
                                radius: 8; color: modelData.bg; clip: true
                                Rectangle { anchors.right: parent.right; width: 34; height: parent.height; color: modelData.side
                                            border.color: modelData.key === "light" ? "#E4E8EE" : "transparent" }
                                Rectangle { x: 10; y: 10; width: 30; height: 6; radius: 3; color: "#0B6E99"; visible: false }
                                Rectangle { x: 10; y: 10; width: 90; height: 18; radius: 4; color: modelData.card }
                                Rectangle { x: 10; y: 34; width: 120; height: 18; radius: 4; color: modelData.card }
                            }
                            RowLayout {
                                anchors.bottom: parent.bottom; anchors.bottomMargin: 8
                                anchors.horizontalCenter: parent.horizontalCenter
                                Icon { name: parent.parent.on ? "check" : ""; tint: Theme.primary; size: 16; visible: parent.parent.on }
                                Txt { text: modelData.text; strong: parent.parent.on }
                            }
                            MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor
                                        onClicked: App.setTheme(modelData.key) }
                        }
                    }
                }
            }

            Section {
                heading: "الهيكل التنظيمي — قوائم حقل الجهة"; iconName: "building"
                Txt { text: "اسم في كل سطر. تُضاف الأسماء الجديدة تلقائياً عند حفظ أي كتاب، ويختار البرنامج الاسم الأقرب لما قرأه من الكتاب."
                      soft: true; size: 13; wrapMode: Text.Wrap; elide: Text.ElideNone; Layout.fillWidth: true }
                RowLayout {
                    spacing: 12
                    Repeater {
                        id: levelRep
                        model: sp.d.levels || []
                        ColumnLayout {
                            property alias area: ar
                            Layout.fillWidth: true
                            Layout.preferredWidth: 1
                            spacing: 6
                            Txt { text: modelData.title; strong: true; size: 13 }
                            Area { id: ar; Layout.fillWidth: true; implicitHeight: 140 }
                        }
                    }
                }
                RowLayout {
                    spacing: 12
                    Txt { text: "الوزارة الافتراضية للكتب الواردة"; Layout.preferredWidth: 230 }
                    Field { id: ministry; Layout.fillWidth: true }
                }
            }

            Section {
                heading: "محرّك القراءة الضوئية (OCR)"; iconName: "scan"
                RowLayout {
                    spacing: 12
                    Txt { text: "المحرّك"; Layout.preferredWidth: 80 }
                    Select { id: engine; Layout.fillWidth: true; textRole: "text"; valueRole: "key"
                             model: sp.d.ocrEngines || [] }
                    Btn { text: "مقارنة المحرّكين على كتاب…"; iconName: "compare"
                          onClicked: { Settings.resetCompare(); compareWin.show() } }
                }
                RowLayout {
                    spacing: 10
                    Rectangle { width: 10; height: 10; radius: 5; color: Settings.winStatus.ok ? Theme.ok : Theme.empty }
                    Txt { text: Settings.winStatus.text || ""; soft: !Settings.winStatus.ok; color: Settings.winStatus.ok ? Theme.ok : Theme.muted
                          wrapMode: Text.Wrap; elide: Text.ElideNone; Layout.fillWidth: true; size: 13 }
                    Btn { visible: !!Settings.winStatus.canEnable; compact: true; text: "تفعيل قارئ ويندوز للعربية…"
                          onClicked: enableWin.open() }
                    Btn { visible: !!Settings.winStatus.canEnable; compact: true; kind: "ghost"; text: "تحديث الحالة"
                          iconName: "refresh"; onClicked: Settings.refreshWin() }
                }
                Txt { text: "ملفات PDF التي تحتوي طبقة نص تُقرأ مباشرة دون OCR. قارئ ويندوز مدمج في النظام ومجاني، ويحتاج تفعيل حزمة العربية مرة واحدة."
                      soft: true; size: 12.5; wrapMode: Text.Wrap; elide: Text.ElideNone; Layout.fillWidth: true }
            }

            Section {
                objectName: "visionSection"
                heading: "القراءة البصرية المعمّقة (للكتب الصعبة)"; iconName: "eye"
                Txt { text: "نموذج رؤية محلي (" + (sp.d.visionModel || "") + ") يقرأ صورة أعلى الكتاب كما يقرؤها الإنسان. "
                          + "يُستدعى فقط حين تترك القراءة الأساسية رقم الكتاب أو تاريخه أو الجهة أو «الى» أو «م/» فارغاً أو غير صالح، "
                          + "فيملأ الفارغ ويقترح البديل للرقم، وكل ما يملؤه يُعلَّم «راجعها». الكتب الواضحة تبقى سريعة؛ "
                          + "الكتاب الصعب يستغرق نحو دقيقة ونصف على معالج بأربع أنوية."
                      wrapMode: Text.Wrap; elide: Text.ElideNone; Layout.fillWidth: true; size: 13 }
                RowLayout {
                    spacing: 10
                    Rectangle { width: 10; height: 10; radius: 5
                                color: sp.d.visionInstalled ? Theme.ok : Theme.empty }
                    Txt { Layout.fillWidth: true; size: 13; wrapMode: Text.Wrap; elide: Text.ElideNone
                          text: (sp.d.visionInstalled ? "النموذج مثبت على هذا الجهاز." : "النموذج غير مثبت بعد.")
                                + (sp.d.ramGb ? "  ذاكرة الجهاز: " + sp.d.ramGb + " GB" : "")
                                + (!sp.d.ramOk ? " — أقل من " + sp.d.minRam + " GB الموصى بها: قد يبطئ الجهاز كثيراً أو يتوقف." : "") }
                }
                Toggle { id: vis; objectName: "visionToggle"; Layout.fillWidth: true
                         enabled: !!sp.d.visionInstalled || checked
                         text: "تفعيل القراءة البصرية المعمّقة للكتب الصعبة" }
                RowLayout {
                    spacing: 12
                    Btn { objectName: "visionDownload"; visible: !sp.d.visionInstalled; kind: "primary"
                          text: "تنزيل النموذج (6.2 GB، مرة واحدة)"; iconName: "download"
                          enabled: !Settings.visionStatus.busy; onClicked: confirmDl.open() }
                    Btn { visible: !sp.d.visionInstalled; text: "تثبيت من مجلد حزمة (USB)…"; iconName: "folder"
                          enabled: !Settings.packStatus.busy && !Settings.visionStatus.busy
                          onClicked: Settings.installPack() }
                    Btn { visible: !!sp.d.visionInstalled; text: "حفظ النموذج حزمةً لنقله لبقية الأجهزة…"; iconName: "folder"
                          enabled: !Settings.visionStatus.busy; onClicked: Settings.exportVision() }
                    BusyIndicator { visible: !!Settings.visionStatus.busy || !!Settings.packStatus.busy; running: visible
                                    implicitWidth: 28; implicitHeight: 28 }
                    Txt { text: Settings.visionStatus.text || Settings.packStatus.text || ""; soft: true; size: 12.5
                          Layout.fillWidth: true; wrapMode: Text.Wrap; elide: Text.ElideNone }
                }
                Txt { text: "التنزيل هو الاتصال الوحيد بالإنترنت ويجلب ملف النموذج فقط من مكتبة Ollama الرسمية؛ لا يُرسل أي كتاب أو نص. "
                          + "بعده يعمل كل شيء على هذا الجهاز (127.0.0.1). للأجهزة غير المتصلة: احفظ الحزمة على USB من جهاز نزّل النموذج، ثم «تثبيت من مجلد حزمة»."
                      soft: true; size: 12.5; wrapMode: Text.Wrap; elide: Text.ElideNone; Layout.fillWidth: true }
            }

            Section {
                heading: "استخراج الحقول"; iconName: "cpu"
                RowLayout {
                    spacing: 12
                    Txt { text: "أسماء جهتنا\n(سطر لكل اسم)"; Layout.preferredWidth: 140; Layout.alignment: Qt.AlignTop
                          elide: Text.ElideNone }
                    Area { id: own; Layout.fillWidth: true; implicitHeight: 96
                           placeholderText: "مثال:\nوزارة التخطيط\nدائرة الشؤون الإدارية" }
                }
                Toggle { id: llm; Layout.fillWidth: true
                         text: "تحسين الاستخراج بنموذج لغوي محلي (اختياري، أبطأ: ~30–60 ثانية للكتاب، ويحتاج تثبيت حزمة نموذج)" }
                RowLayout {
                    spacing: 12
                    Txt { text: "النموذج اللغوي المحلي"; Layout.preferredWidth: 140 }
                    Field { id: localModel; Layout.fillWidth: true; placeholderText: "افتراضي: " + (sp.d.defaultModel || "") }
                }
                RowLayout {
                    spacing: 12
                    Btn { text: "تثبيت حزمة نموذج من مجلد…"; iconName: "folder"; enabled: !Settings.packStatus.busy
                          onClicked: Settings.installPack() }
                    BusyIndicator { visible: !!Settings.packStatus.busy; running: visible; implicitWidth: 28; implicitHeight: 28 }
                    Txt { text: Settings.packStatus.text || ""; soft: true; size: 12.5; Layout.fillWidth: true
                          wrapMode: Text.Wrap; elide: Text.ElideNone }
                }
                Txt { text: "الاستخراج السريع بالقواعد يعمل دائماً فوراً ودون أي تنزيل. تُستخدم أسماء جهتنا لتمييز الكتاب الصادر عن الوارد. النموذج الاختياري يعمل عبر Ollama على هذا الجهاز فقط (127.0.0.1)، ولا يُرسل أي نص أو ملف إلى الإنترنت."
                      soft: true; size: 12.5; wrapMode: Text.Wrap; elide: Text.ElideNone; Layout.fillWidth: true }
            }

            Section {
                visible: !!sp.d.cloudEnabled
                heading: "الاستخراج السحابي (يُرسل الملف إلى خوادم خارجية)"; iconName: "alert"
                RowLayout {
                    spacing: 12
                    Txt { text: "مفتاح API"; Layout.preferredWidth: 100 }
                    Field { id: apiKey; Layout.fillWidth: true; echoMode: show.checked ? TextInput.Normal : TextInput.Password }
                    Toggle { id: show; text: "إظهار" }
                }
                RowLayout {
                    spacing: 12
                    Txt { text: "النموذج"; Layout.preferredWidth: 100 }
                    Select { id: aiModel; Layout.fillWidth: true; textRole: "text"; valueRole: "key"; model: sp.d.aiModels || [] }
                }
            }
            Item { height: 12 }
        }
    }

    Rectangle {                                    // شريط الحفظ الثابت
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        height: 68
        color: Theme.surface
        Rectangle { width: parent.width; height: 1; color: Theme.border }
        RowLayout {
            width: Math.min(parent.width - 64, 900)
            anchors.centerIn: parent
            Txt { text: "تُحفظ الإعدادات في مجلد بيانات البرنامج على هذا الجهاز."; soft: true; size: 12.5; Layout.fillWidth: true }
            Btn { objectName: "settingsSave"; kind: "primary"; text: "حفظ الإعدادات"; iconName: "check"; onClicked: sp.save() }
        }
    }

    Modal {
        id: enableWin
        title: "تفعيل قارئ ويندوز للعربية"
        iconName: "shield"
        message: "سيطلب ويندوز صلاحية المسؤول، ثم يُنزّل حزمة القراءة الضوئية العربية من تحديثات ويندوز (Microsoft) مرة واحدة — قد يستغرق ذلك عدة دقائق.\nلا يُرسل أي كتاب أو نص من البرنامج؛ بعد التفعيل تعمل القراءة دون إنترنت.\nعند انتهاء النافذة السوداء اضغط «تحديث الحالة». متابعة؟"
        acceptText: "متابعة"
        onAccepted: Settings.enableWindowsOcr()
    }
    Modal {
        id: confirmDl
        title: "تنزيل نموذج القراءة البصرية"
        iconName: "download"
        message: "سيُنزَّل ملف النموذج (" + (sp.d.visionModel || "") + "، نحو 6.2 GB) مرة واحدة من مكتبة Ollama الرسمية إلى مجلد بيانات البرنامج. "
                 + "يحتاج إنترنت لهذه الخطوة فقط، ولا يُرسل أي كتاب أو نص.\n"
                 + (sp.d.ramOk ? "" : "تنبيه: ذاكرة هذا الجهاز " + sp.d.ramGb + " GB وهي أقل من " + sp.d.minRam + " GB الموصى بها.\n")
                 + "متابعة؟"
        acceptText: "تنزيل"
        onAccepted: Settings.downloadVision()
    }
    CompareWindow { id: compareWin }
}
