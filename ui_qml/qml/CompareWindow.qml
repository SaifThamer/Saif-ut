import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import QtQuick.Window

// مقارنة محرّكي القراءة: يُقرأ الكتاب نفسه بـ Tesseract ثم بقارئ ويندوز (دون حفظ)
Window {
    id: cw
    title: "مقارنة محرّكي القراءة الضوئية"
    width: 940
    height: 640
    modality: Qt.ApplicationModal
    color: Theme.bg
    visible: false
    readonly property var c: Settings.compare
    onClosing: Settings.cancelCompare()

    Item {
        anchors.fill: parent
        LayoutMirroring.enabled: true
        LayoutMirroring.childrenInherit: true
        ColumnLayout {
            anchors.fill: parent
            anchors.margins: 22
            spacing: 14
            Txt { text: "مقارنة محرّكي القراءة الضوئية"; size: 20; strong: true }
            Txt { text: "اختر كتاباً ممسوحاً ضوئياً من كتبكم: يُقرأ مرتين (Tesseract ثم قارئ ويندوز) ويُعرض ما استخرجه كل محرّك. لا يُحفظ أي شيء."
                  soft: true; wrapMode: Text.Wrap; elide: Text.ElideNone; Layout.fillWidth: true }
            RowLayout {
                spacing: 12
                Btn { kind: "primary"; text: "اختيار كتاب ومقارنة"; iconName: "compare"; enabled: !cw.c.busy
                      onClicked: Settings.pickCompare() }
                BusyIndicator { visible: !!cw.c.busy; running: visible; implicitWidth: 28; implicitHeight: 28 }
                Txt { text: cw.c.status || ""; soft: true; Layout.fillWidth: true }
            }
            Card {
                Layout.fillWidth: true
                Layout.fillHeight: true
                pad: 0
                spacing: 0
                Rectangle {
                    Layout.fillWidth: true; height: 44; color: Theme.surfaceAlt; radius: 18
                    Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 18; color: Theme.surfaceAlt }
                    RowLayout {
                        anchors.fill: parent; anchors.leftMargin: 16; anchors.rightMargin: 16
                        Txt { text: "الحقل"; strong: true; Layout.preferredWidth: 170 }
                        Txt { text: "Tesseract"; strong: true; Layout.fillWidth: true; Layout.preferredWidth: 1 }
                        Txt { text: "قارئ ويندوز"; strong: true; Layout.fillWidth: true; Layout.preferredWidth: 1 }
                    }
                }
                ListView {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    clip: true
                    model: cw.c.rows || []
                    delegate: Rectangle {
                        width: ListView.view.width
                        height: Math.max(44, rr.implicitHeight + 16)
                        color: index % 2 ? Theme.rowAlt : Theme.surface
                        RowLayout {
                            id: rr
                            anchors.fill: parent; anchors.leftMargin: 16; anchors.rightMargin: 16
                            Txt { text: modelData.field; soft: true; Layout.preferredWidth: 170 }
                            Txt { text: modelData.a; Layout.fillWidth: true; Layout.preferredWidth: 1; wrapMode: Text.Wrap
                                  elide: Text.ElideNone; color: modelData.diff ? Theme.warn : Theme.text }
                            Txt { text: modelData.b; Layout.fillWidth: true; Layout.preferredWidth: 1; wrapMode: Text.Wrap
                                  elide: Text.ElideNone; color: modelData.diff ? Theme.warn : Theme.text }
                        }
                    }
                }
            }
            Txt { text: cw.c.note || ""; visible: text !== ""; color: Theme.warn; wrapMode: Text.Wrap; elide: Text.ElideNone
                  Layout.fillWidth: true; size: 12.5 }
        }
    }
}
