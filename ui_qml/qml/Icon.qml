import QtQuick

// أيقونة خطية مرسومة محلياً بأي لون (image://icon/الاسم/اللون)
Item {
    property string name: ""
    property color tint: Theme.text
    property int size: 18
    width: size
    height: size
    implicitWidth: size
    implicitHeight: size
    Image {
        anchors.fill: parent
        sourceSize: Qt.size(parent.size * 2, parent.size * 2)
        fillMode: Image.PreserveAspectFit
        smooth: true
        mipmap: true
        source: parent.name ? "image://icon/" + parent.name + "/" + String(parent.tint).replace("#", "").slice(-6) : ""
    }
}
