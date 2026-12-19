import QtQuick
import QtQuick.Layouts

// بطاقة بحواف دائرية وظل ناعم متدرج؛ المحتوى عمود (ColumnLayout)
Rectangle {
    id: card
    default property alias content: body.data
    property int pad: 22
    property alias spacing: body.spacing
    property bool elevated: true
    radius: 18
    color: Theme.surface
    border.color: Theme.border
    border.width: 1
    implicitWidth: body.implicitWidth + pad * 2
    implicitHeight: body.implicitHeight + pad * 2

    Rectangle {                       // ظل قريب
        z: -1
        visible: card.elevated
        anchors.fill: parent
        anchors.topMargin: 2
        anchors.bottomMargin: -3
        radius: card.radius + 1
        color: Theme.shadow
        opacity: Theme.dark ? 0.45 : 0.05
    }
    Rectangle {                       // ظل بعيد
        z: -2
        visible: card.elevated
        anchors.fill: parent
        anchors.margins: -3
        anchors.topMargin: 6
        anchors.bottomMargin: -12
        radius: card.radius + 6
        color: Theme.shadow
        opacity: Theme.dark ? 0.25 : 0.035
    }
    ColumnLayout {
        id: body
        anchors.fill: parent
        anchors.margins: card.pad
        spacing: 14
    }
}
