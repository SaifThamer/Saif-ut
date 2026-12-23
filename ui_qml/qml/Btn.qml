import QtQuick
import QtQuick.Controls.Basic

// زر بأنواع: primary | gold | secondary | ghost | danger | light | subtle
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
    topPadding: compact ? 6 : 9
    bottomPadding: compact ? 6 : 9
    leftPadding: compact ? 12 : 16
    rightPadding: compact ? 12 : 16
    opacity: enabled ? 1 : 0.42
    scale: down ? 0.98 : 1
    Behavior on scale { NumberAnimation { duration: 80 } }

    readonly property color fg: kind === "primary" ? Theme.onPrimary
                              : kind === "gold" ? Theme.onGold
                              : kind === "light" ? "#FFFFFF"
                              : kind === "danger" ? Theme.bad
                              : kind === "ghost" ? Theme.primary
                              : kind === "subtle" ? Theme.primary : Theme.textSoft
    readonly property color bg: kind === "primary" ? (hovered ? Theme.primaryHover : Theme.primary)
                              : kind === "gold" ? (hovered ? Qt.lighter(Theme.goldBright, 1.08) : Theme.goldBright)
                              : kind === "danger" ? (hovered ? Theme.badSoft : "transparent")
                              : kind === "ghost" ? (hovered ? Theme.primarySoft : "transparent")
                              : kind === "subtle" ? (hovered ? Qt.darker(Theme.primarySoft, Theme.dark ? 0.8 : 1.04) : Theme.primarySoft)
                              : kind === "light" ? (hovered ? Qt.rgba(1, 1, 1, 0.22) : Qt.rgba(1, 1, 1, 0.12))
                              : (hovered ? Theme.sunken : Theme.surface)

    contentItem: Item {
        implicitWidth: row.implicitWidth
        implicitHeight: Math.max(row.implicitHeight, 20)
        Row {
            id: row
            anchors.centerIn: parent
            spacing: 7
            Icon {
                visible: b.iconName !== ""
                name: b.iconName
                tint: b.fg
                size: b.compact ? 15 : 17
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
        implicitHeight: b.compact ? 32 : 40
        radius: b.compact ? 6 : 8
        color: b.bg
        border.width: (b.kind === "secondary" || b.kind === "danger" || b.kind === "light") ? 1 : 0
        border.color: b.kind === "danger" ? (b.hovered ? Theme.bad : Qt.lighter(Theme.bad, Theme.dark ? 0.7 : 1.6))
                    : b.kind === "light" ? Qt.rgba(1, 1, 1, 0.35)
                    : (b.hovered ? Theme.borderStrong : Theme.border)
        Behavior on color { ColorAnimation { duration: 110 } }
        Rectangle {
            visible: b.visualFocus
            anchors.fill: parent
            anchors.margins: -3
            radius: parent.radius + 3
            color: "transparent"
            border.width: 2
            border.color: Theme.focus
            opacity: 0.45
        }
    }
}
