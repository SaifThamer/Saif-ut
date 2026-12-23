import QtQuick
import QtQuick.Layouts

// خانة إحصاء داخل شريط الإحصاءات: عنوان صغير + رقم كبير + ملاحظة
Item {
    id: t
    property string label: ""
    property string value: "0"
    property string note: ""
    property string iconName: "archive"
    property color accent: Theme.primary
    property color accentSoft: Theme.primarySoft
    implicitHeight: col.implicitHeight + 36
    implicitWidth: 180
    ColumnLayout {
        id: col
        anchors.fill: parent
        anchors.margins: 18
        spacing: 6
        RowLayout {
            spacing: 8
            Rectangle {
                width: 26; height: 26; radius: 8
                color: t.accentSoft
                Icon { anchors.centerIn: parent; name: t.iconName; tint: t.accent; size: 15 }
            }
            Txt { text: t.label; soft: true; size: 12.5; Layout.fillWidth: true }
        }
        Txt { text: t.value; size: 28; strong: true; Layout.fillWidth: true }
        Txt { text: t.note; soft: true; size: 12; visible: t.note !== ""; Layout.fillWidth: true }
    }
}
