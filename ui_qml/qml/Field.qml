import QtQuick
import QtQuick.Controls.Basic

TextField {
    id: f
    property string iconName: ""
    font.family: Theme.font
    font.pixelSize: 14
    color: Theme.text
    placeholderTextColor: Theme.muted
    selectionColor: Theme.selection
    selectedTextColor: Theme.text
    selectByMouse: true
    leftPadding: iconName ? 40 : 14
    rightPadding: 14
    topPadding: 10
    bottomPadding: 10
    background: Rectangle {
        implicitHeight: 44
        implicitWidth: 160
        radius: 11
        color: f.enabled ? Theme.input : Theme.sunken
        border.width: f.activeFocus ? 2 : 1
        border.color: f.activeFocus ? Theme.focus : (f.hovered ? Theme.borderStrong : Theme.inputBorder)
        Behavior on border.color { ColorAnimation { duration: 120 } }
        Icon {
            visible: f.iconName !== ""
            name: f.iconName
            tint: Theme.muted
            size: 18
            anchors.verticalCenter: parent.verticalCenter
            anchors.left: parent.left
            anchors.leftMargin: 13
            LayoutMirroring.enabled: false
        }
    }
}
