import QtQuick
import QtQuick.Layouts

// بطاقة مسطحة بحدّ رفيع وظل خفيف جداً؛ المحتوى عمود (ColumnLayout)
Rectangle {
    id: card
    default property alias content: body.data
    property int pad: 20
    property alias spacing: body.spacing
    property bool elevated: true
    property bool accent: false           // شريط ذهبي رفيع أعلى البطاقة
    radius: 10
    color: Theme.surface
    border.color: Theme.border
    border.width: 1
    implicitWidth: body.implicitWidth + pad * 2
    implicitHeight: body.implicitHeight + pad * 2

    Rectangle {                       // ظل ناعم
        z: -1
        visible: card.elevated
        anchors.fill: parent
        anchors.topMargin: 1
        anchors.bottomMargin: -2
        radius: card.radius
        color: Theme.shadow
        opacity: Theme.dark ? 0.35 : 0.05
    }
    Rectangle {
        visible: card.accent
        anchors.top: parent.top; anchors.left: parent.left; anchors.right: parent.right
        anchors.margins: 1
        height: 3; radius: 2
        color: Theme.goldBright
    }
    ColumnLayout {
        id: body
        anchors.fill: parent
        anchors.margins: card.pad
        spacing: 14
    }
}
