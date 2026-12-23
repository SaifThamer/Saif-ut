import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

// إضافة كتاب يدوياً أو تعديل كتاب مؤرشف — نفس حقول القراءة الذكية وترتيبها
PageBase {
    id: ap
    signal done()
    function reset() { Editor.clear() }
    onActiveChanged: if (active) { Editor.reloadUnits() }

    Connections {
        target: Editor
        function onFormLoaded(f) { form.setUnits(Editor.units); form.load(f) }
        function onUnitsChanged() { form.setUnits(Editor.units) }
    }
    Component.onCompleted: form.setUnits(Editor.units)

    function startSave() {
        var r = Editor.prepareSave(form.collect())
        if (r.error) { errBox.message = r.error; errBox.open(); return }
        ap.commit()
    }
    function commit() {
        var r = Editor.commitSave(form.collect())
        if (r.ok) { App.notify("ok", "تم", r.message); ap.done() }
        else { errBox.message = r.message; errBox.open() }
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 0
        ScrollView {
            id: sv
            Layout.fillWidth: true
            Layout.fillHeight: true
            contentWidth: availableWidth
            clip: true
            ColumnLayout {
                width: Math.min(sv.availableWidth - 64, 880)
                x: (sv.availableWidth - width) / 2
                spacing: 16
                Item { height: 8 }
                Rectangle {                        // وضع التعديل
                    visible: Editor.editingId >= 0
                    Layout.fillWidth: true
                    implicitHeight: 48
                    radius: 12
                    color: Theme.infoSoft
                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: 8
                        anchors.rightMargin: 14
                        spacing: 10
                        Icon { name: "edit"; tint: Theme.info; size: 17 }
                        Txt { text: "تعديل الكتاب رقم " + Editor.editingId; color: Theme.info; strong: true
                              Layout.fillWidth: true }
                        Btn { kind: "subtle"; compact: true; text: "إلغاء التعديل"; iconName: "x"; onClicked: Editor.clear() }
                    }
                }
                Card {
                    visible: Editor.cloudEnabled
                    Layout.fillWidth: true
                    RowLayout {
                        Txt { text: "استخراج سحابي (مفعّل يدوياً في config.json): يُرسل الملف إلى خوادم خارجية."
                              Layout.fillWidth: true; wrapMode: Text.Wrap; elide: Text.ElideNone; color: Theme.warn }
                        Btn { text: "اختيار ملف واستخراج البيانات"; onClicked: Editor.cloudExtract() }
                    }
                }
                Card {
                    Layout.fillWidth: true
                    pad: 28
                    RowLayout {
                        Layout.bottomMargin: 8
                        spacing: 10
                        Rectangle { width: 34; height: 34; radius: 10; color: Theme.primarySoft
                                    Icon { anchors.centerIn: parent; name: "file"; tint: Theme.primary; size: 17 } }
                        ColumnLayout {
                            spacing: 0
                            Layout.fillWidth: true
                            Txt { text: "بيانات الكتاب"; strong: true; size: 15.5 }
                            Txt { text: "أو استخدم «القراءة الذكية» لاستخراجها تلقائياً"; soft: true; size: 12 }
                        }
                    }
                    LetterForm { id: form; objectName: "addForm"; Layout.fillWidth: true }
                }
                Item { height: 16 }
            }
        }
        Rectangle {                                // شريط الإجراءات الثابت
            Layout.fillWidth: true
            implicitHeight: 68
            color: Theme.surface
            Rectangle { anchors.top: parent.top; width: parent.width; height: 1; color: Theme.border }
            RowLayout {
                width: Math.min(parent.width - 64, 880)
                anchors.centerIn: parent
                spacing: 10
                Btn { objectName: "addSave"; kind: "primary"; iconName: "check"; Layout.preferredWidth: 200
                      text: Editor.editingId >= 0 ? "حفظ التعديل" : "حفظ الكتاب"
                      onClicked: ap.startSave() }
                Btn { kind: "ghost"; text: "تفريغ الحقول"; iconName: "refresh"; onClicked: Editor.clear() }
                Item { Layout.fillWidth: true }
            }
        }
    }

    Modal { id: errBox; title: "تنبيه"; tone: "warn"; iconName: "alert"; showReject: false }
}
