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
        Txt { text: title; size: 16; strong: true; Layout.fillWidth: true }
        Txt { text: subtitle; soft: true; size: 12.5; visible: subtitle !== ""; wrapMode: Text.Wrap
              Layout.fillWidth: true; elide: Text.ElideNone }
    }
    Row { id: tail; spacing: 8; Layout.alignment: Qt.AlignVCenter }
}
