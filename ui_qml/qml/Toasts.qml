import QtQuick
import QtQuick.Layouts

// تنبيهات منبثقة في أعلى النافذة تختفي تلقائياً (الرسائل الطويلة تبقى أطول)
Column {
    id: host
    spacing: 10
    width: 400
    function show(kind, title, text) { toastModel.append({"kind": kind, "title": title, "body": text}) }
    ListModel { id: toastModel }
    Repeater {
        model: toastModel
        delegate: Rectangle {
            id: toast
            readonly property color accent: kind === "ok" ? Theme.ok : kind === "warn" ? Theme.warn
                                          : kind === "bad" ? Theme.bad : Theme.info
            width: host.width
            height: col.implicitHeight + 28
            radius: 14
            color: Theme.surface
            border.color: Theme.border
            opacity: 0
            Component.onCompleted: { opacity = 1; life.start() }
            Behavior on opacity { NumberAnimation { duration: 200 } }
            Rectangle { z: -1; anchors.fill: parent; anchors.topMargin: 4; anchors.bottomMargin: -8
                        radius: 16; color: Theme.shadow; opacity: Theme.dark ? 0.5 : 0.10 }
            Rectangle {
                width: 4; radius: 2; color: toast.accent
                anchors.top: parent.top; anchors.bottom: parent.bottom; anchors.right: parent.right
                anchors.margins: 10
            }
            RowLayout {
                anchors.fill: parent
                anchors.margins: 14
                anchors.rightMargin: 24
                spacing: 12
                Icon {
                    Layout.alignment: Qt.AlignTop
                    name: kind === "ok" ? "check" : kind === "bad" ? "x" : kind === "warn" ? "alert" : "info"
                    tint: toast.accent
                    size: 20
                }
                ColumnLayout {
                    id: col
                    Layout.fillWidth: true
                    spacing: 3
                    Txt { text: title; strong: true; Layout.fillWidth: true }
                    Txt { text: body; soft: true; size: 13; wrapMode: Text.Wrap; elide: Text.ElideNone
                          Layout.fillWidth: true; visible: body !== "" }
                }
                IconBtn { Layout.alignment: Qt.AlignTop; iconName: "x"; size: 26; onClicked: toastModel.remove(index) }
            }
            Timer {
                id: life
                interval: kind === "warn" || kind === "bad" ? 9000 : 4200
                onTriggered: toastModel.remove(index)
            }
        }
    }
}
