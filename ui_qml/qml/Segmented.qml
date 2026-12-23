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
    implicitHeight: 42
    implicitWidth: row.implicitWidth + 8
    radius: 11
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
                width: Math.max(96, lbl.implicitWidth + 48)
                height: 34
                radius: 8
                color: on ? Theme.surface : (ma.containsMouse ? Qt.rgba(1, 1, 1, Theme.dark ? 0.04 : 0.6) : "transparent")
                border.color: on ? Theme.border : "transparent"
                Behavior on color { ColorAnimation { duration: 140 } }
                Row {
                    anchors.centerIn: parent
                    spacing: 7
                    Icon {
                        name: modelData.icon
                        tint: opt.on ? Theme.primary : Theme.muted
                        size: 16
                        anchors.verticalCenter: parent.verticalCenter
                    }
                    Txt {
                        id: lbl
                        text: modelData.text
                        strong: opt.on
                        color: opt.on ? Theme.primary : Theme.textSoft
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
