import QtQuick
import QtQuick.Controls.Basic

TextField {
    id: f
    property string iconName: ""
    font.family: Theme.font
    font.pixelSize: 14
    color: Theme.text
    placeholderTextColor: Theme.empty
    selectionColor: Theme.selection
    selectedTextColor: Theme.text
    selectByMouse: true
    leftPadding: iconName ? 38 : 12
    rightPadding: 12
    topPadding: 8
    bottomPadding: 8
    background: Rectangle {
        implicitHeight: 40
        implicitWidth: 160
        radius: 10
        color: f.enabled ? Theme.input : Theme.sunken
        border.width: 1
        border.color: f.activeFocus ? Theme.focus : (f.hovered ? Theme.borderStrong : Theme.inputBorder)
        Behavior on border.color { ColorAnimation { duration: 110 } }
        Rectangle {                         // هالة التركيز
            visible: f.activeFocus
            anchors.fill: parent
            anchors.margins: -3
            radius: 13
            color: "transparent"
            border.width: 3
            border.color: Theme.focus
            opacity: 0.14
        }
        Icon {
            visible: f.iconName !== ""
            name: f.iconName
            tint: f.activeFocus ? Theme.primary : Theme.muted
            size: 17
            anchors.verticalCenter: parent.verticalCenter
            anchors.left: parent.left
            anchors.leftMargin: 12
            LayoutMirroring.enabled: false
        }
    }
}
