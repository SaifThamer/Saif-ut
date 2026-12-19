import QtQuick
import QtQuick.Layouts

// اختيار وارد / صادر / متفرقة على شكل أزرار متصلة
Rectangle {
    id: seg
    property string value: ""
    property var options: [
        {"key": "incoming", "text": "وارد", "icon": "inbox"},
        {"key": "outgoing", "text": "صادر", "icon": "send"},
        {"key": "misc", "text": "متفرقة", "icon": "layers"}]
    signal picked(string key)
    implicitHeight: 46
    implicitWidth: row.implicitWidth + 8
    radius: 12
    color: Theme.sunken
    border.color: Theme.border
    Row {
        id: row
        anchors.centerIn: parent
        spacing: 4
        Repeater {
            model: seg.options
            Rectangle {
                id: opt
                readonly property bool on: seg.value === modelData.key
                width: Math.max(104, lbl.implicitWidth + 52)
                height: 38
                radius: 9
                color: on ? Theme.primary : (ma.containsMouse ? Theme.surface : "transparent")
                Behavior on color { ColorAnimation { duration: 140 } }
                Row {
                    anchors.centerIn: parent
                    spacing: 7
                    Icon {
                        name: modelData.icon
                        tint: opt.on ? Theme.onPrimary : Theme.muted
                        size: 16
                        anchors.verticalCenter: parent.verticalCenter
                    }
                    Txt {
                        id: lbl
                        text: modelData.text
                        strong: opt.on
                        color: opt.on ? Theme.onPrimary : Theme.textSoft
                        anchors.verticalCenter: parent.verticalCenter
                    }
                }
                MouseArea {
                    id: ma
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: { seg.value = modelData.key; seg.picked(modelData.key) }
                }
            }
        }
    }
}
