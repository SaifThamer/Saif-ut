import QtQuick
import QtQuick.Controls.Basic

// زر بأنواع: primary | gold | secondary | ghost | danger | light
Button {
    id: b
    property string kind: "secondary"
    property string iconName: ""
    property bool compact: false
    hoverEnabled: true
    focusPolicy: Qt.StrongFocus
    font.family: Theme.font
    font.pixelSize: compact ? 13 : 14
    font.weight: Font.DemiBold
    topPadding: compact ? 7 : 11
    bottomPadding: compact ? 7 : 11
    leftPadding: compact ? 12 : 20
    rightPadding: compact ? 12 : 20
    opacity: enabled ? 1 : 0.45
    scale: down ? 0.97 : 1
    Behavior on scale { NumberAnimation { duration: 90 } }

    readonly property color fg: kind === "primary" ? Theme.onPrimary
                              : kind === "gold" ? "#FFFFFF"
                              : kind === "light" ? "#FFFFFF"
                              : kind === "danger" ? Theme.bad
                              : kind === "ghost" ? Theme.primary : Theme.text
    readonly property color bg: kind === "primary" ? (hovered ? Theme.primaryHover : Theme.primary)
                              : kind === "gold" ? (hovered ? Theme.goldBright : Theme.gold)
                              : kind === "danger" ? (hovered ? Theme.badSoft : "transparent")
                              : kind === "ghost" ? (hovered ? Theme.primarySoft : "transparent")
                              : kind === "light" ? (hovered ? Qt.rgba(1, 1, 1, 0.22) : Qt.rgba(1, 1, 1, 0.12))
                              : (hovered ? Theme.sunken : Theme.surface)

    contentItem: Item {
        implicitWidth: row.implicitWidth
        implicitHeight: Math.max(row.implicitHeight, 20)
        Row {
            id: row
            anchors.centerIn: parent
            spacing: 8
            Icon {
                visible: b.iconName !== ""
                name: b.iconName
                tint: b.fg
                size: b.compact ? 16 : 18
                anchors.verticalCenter: parent.verticalCenter
            }
            Text {
                text: b.text
                visible: b.text !== ""
                color: b.fg
                font: b.font
                anchors.verticalCenter: parent.verticalCenter
            }
        }
    }
    background: Rectangle {
        radius: b.compact ? 9 : 11
        color: b.bg
        border.width: (b.kind === "secondary" || b.kind === "danger" || b.kind === "light") ? 1 : 0
        border.color: b.kind === "danger" ? Theme.bad
                    : b.kind === "light" ? Qt.rgba(1, 1, 1, 0.35)
                    : (b.hovered ? Theme.borderStrong : Theme.border)
        Behavior on color { ColorAnimation { duration: 120 } }
        Rectangle {
            visible: b.visualFocus
            anchors.fill: parent
            anchors.margins: -3
            radius: parent.radius + 3
            color: "transparent"
            border.width: 2
            border.color: Theme.focus
            opacity: 0.5
        }
    }
}
