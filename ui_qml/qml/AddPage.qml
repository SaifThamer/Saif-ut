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

    ScrollView {
        anchors.fill: parent
        contentWidth: availableWidth
        clip: true
        ColumnLayout {
            width: parent.width
            spacing: 20
            Item { height: 4 }
            PageHeader {
                Layout.fillWidth: true
                Layout.leftMargin: 32
                Layout.rightMargin: 32
                title: Editor.editingId >= 0 ? "تعديل الكتاب رقم " + Editor.editingId : "إضافة كتاب جديد"
                subtitle: "أدخل تفاصيل الكتاب يدوياً — أو استخدم «القراءة الذكية» لاستخراجها تلقائياً من الكتب على هذا الجهاز."
                Btn { visible: Editor.editingId >= 0; kind: "ghost"; text: "إلغاء التعديل"; iconName: "x"
                      onClicked: Editor.clear() }
            }
            Card {
                visible: Editor.cloudEnabled
                Layout.fillWidth: true
                Layout.leftMargin: 32
                Layout.rightMargin: 32
                RowLayout {
                    Txt { text: "استخراج سحابي (مفعّل يدوياً في config.json): يُرسل الملف إلى خوادم خارجية."
                          Layout.fillWidth: true; wrapMode: Text.Wrap; elide: Text.ElideNone; color: Theme.warn }
                    Btn { text: "اختيار ملف واستخراج البيانات"; onClicked: Editor.cloudExtract() }
                }
            }
            Card {
                Layout.fillWidth: true
                Layout.leftMargin: 32
                Layout.rightMargin: 32
                pad: 28
                LetterForm { id: form; objectName: "addForm"; Layout.fillWidth: true }
            }
            RowLayout {
                Layout.leftMargin: 32
                Layout.rightMargin: 32
                spacing: 10
                Btn { objectName: "addSave"; kind: "primary"; iconName: "check"; Layout.preferredWidth: 200
                      text: Editor.editingId >= 0 ? "مراجعة وحفظ التعديل" : "مراجعة وحفظ"
                      onClicked: ap.startSave() }
                Btn { text: "تفريغ الحقول"; iconName: "refresh"; onClicked: Editor.clear() }
                Item { Layout.fillWidth: true }
            }
            Item { height: 24 }
        }
    }

    Modal { id: errBox; title: "تنبيه"; tone: "warn"; iconName: "alert"; showReject: false }
}
