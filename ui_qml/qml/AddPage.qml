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
        confirm.rows = r.rows
        confirm.needsMigration = r.needsMigration
        confirm.open()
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

    Modal {
        id: confirm
        property var rows: []
        property bool needsMigration: false
        title: "مراجعة بيانات الكتاب قبل الحفظ"
        iconName: "eye"
        acceptText: "تأكيد الحفظ"
        rejectText: "رجوع للتعديل"
        onAccepted: needsMigration ? migrate.open() : ap.commit()
        Rectangle {
            Layout.fillWidth: true
            implicitHeight: rowsCol.implicitHeight + 20
            radius: 12
            color: Theme.surfaceAlt
            border.color: Theme.border
            ColumnLayout {
                id: rowsCol
                anchors.fill: parent
                anchors.margins: 10
                spacing: 6
                Repeater {
                    model: confirm.rows
                    RowLayout {
                        spacing: 12
                        Txt { text: modelData.label; soft: true; Layout.preferredWidth: 140; size: 13 }
                        Txt { text: modelData.value || "-"; Layout.fillWidth: true; wrapMode: Text.Wrap; elide: Text.ElideNone }
                    }
                }
            }
        }
    }
    Modal {
        id: migrate
        title: "تحديث قاعدة البيانات"
        tone: "warn"
        iconName: "backup"
        message: "ستُضاف أعمدة وجداول جديدة لقاعدة البيانات (منها عمود «وارد/صادر/متفرقة») دون حذف أو تعديل أي بيانات موجودة، وستُؤخذ نسخة احتياطية كاملة قبل ذلك.\nمتابعة؟"
        acceptText: "متابعة"
        onAccepted: ap.commit()
    }
    Modal { id: errBox; title: "تنبيه"; tone: "warn"; iconName: "alert"; showReject: false }
}
