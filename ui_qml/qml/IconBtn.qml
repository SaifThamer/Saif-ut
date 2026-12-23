import QtQuick
import QtQuick.Controls.Basic

// زر أيقونة صغير مع تلميح
AbstractButton {
    id: ib
    property string iconName: ""
    property color tint: Theme.muted
    property color hoverTint: Theme.primary
    property color hoverBg: Theme.sunken
    property string tip: ""
    property int size: 32
    hoverEnabled: true
    implicitWidth: size
    implicitHeight: size
    opacity: enabled ? 1 : 0.4
    background: Rectangle {
        radius: Math.round(ib.size * 0.28)
        color: ib.hovered ? ib.hoverBg : "transparent"
        Behavior on color { ColorAnimation { duration: 100 } }
    }
    contentItem: Item {
        Icon {
            anchors.centerIn: parent
            name: ib.iconName
            tint: ib.hovered ? ib.hoverTint : ib.tint
            size: Math.round(ib.size * 0.52)
        }
    }
    Tip { visible: ib.hovered && ib.tip !== ""; text: ib.tip }
}
