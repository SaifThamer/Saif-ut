import QtQuick
import QtQuick.Layouts

// عنوان قسم داخل الصفحة (العنوان الرئيسي في الشريط العلوي)
RowLayout {
    property string title: ""
    property string subtitle: ""
    default property alias trailing: tail.data
    spacing: 12
    ColumnLayout {
        Layout.fillWidth: true
        spacing: 2
        RowLayout {
            spacing: 8
            Layout.fillWidth: true
            Rectangle { width: 3; height: 18; radius: 1.5; color: Theme.goldBright }
            Txt { text: title; size: 20; strong: true; display: true; Layout.fillWidth: true }
        }
        Txt { text: subtitle; soft: true; size: 12.5; visible: subtitle !== ""; wrapMode: Text.Wrap
              Layout.fillWidth: true; elide: Text.ElideNone }
    }
    Row { id: tail; spacing: 8; Layout.alignment: Qt.AlignVCenter }
}
