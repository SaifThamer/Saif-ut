import QtQuick
import QtQuick.Controls.Basic

// زر أيقونة دائري صغير مع تلميح
AbstractButton {
    id: ib
    property string iconName: ""
    property color tint: Theme.muted
    property color hoverTint: Theme.primary
    property string tip: ""
    property int size: 34
    hoverEnabled: true
    implicitWidth: size
    implicitHeight: size
    background: Rectangle {
        radius: ib.size / 2
        color: ib.hovered ? Theme.sunken : "transparent"
        Behavior on color { ColorAnimation { duration: 100 } }
    }
    contentItem: Item {
        Icon {
            anchors.centerIn: parent
            name: ib.iconName
            tint: ib.hovered ? ib.hoverTint : ib.tint
            size: Math.round(ib.size * 0.5)
        }
    }
    Tip { visible: ib.hovered && ib.tip !== ""; text: ib.tip }
}
