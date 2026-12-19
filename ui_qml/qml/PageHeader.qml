import QtQuick
import QtQuick.Layouts

RowLayout {
    property string title: ""
    property string subtitle: ""
    default property alias trailing: tail.data
    spacing: 16
    ColumnLayout {
        Layout.fillWidth: true
        spacing: 4
        Txt { text: title; size: 26; strong: true; Layout.fillWidth: true }
        Txt { text: subtitle; soft: true; size: 13.5; visible: subtitle !== ""; wrapMode: Text.Wrap
              Layout.fillWidth: true; elide: Text.ElideNone }
    }
    Row { id: tail; spacing: 10; Layout.alignment: Qt.AlignTop }
}
