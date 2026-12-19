import QtQuick
import QtQuick.Layouts

// بطاقة إحصاء: أيقونة في دائرة ملونة + رقم كبير + عنوان + ملاحظة
Card {
    id: t
    property string label: ""
    property string value: "0"
    property string note: ""
    property string iconName: "archive"
    property color accent: Theme.primary
    property color accentSoft: Theme.primarySoft
    pad: 20
    RowLayout {
        spacing: 14
        Rectangle {
            width: 50; height: 50; radius: 14
            color: t.accentSoft
            Icon { anchors.centerIn: parent; name: t.iconName; tint: t.accent; size: 24 }
        }
        ColumnLayout {
            spacing: 2
            Layout.fillWidth: true
            Txt { text: t.value; size: 26; strong: true; Layout.fillWidth: true }
            Txt { text: t.label; soft: true; size: 13; Layout.fillWidth: true }
        }
    }
    Txt { text: t.note; soft: true; size: 12; visible: t.note !== ""; Layout.fillWidth: true }
}
