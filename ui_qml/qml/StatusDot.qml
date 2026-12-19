import QtQuick

// مؤشر حالة الحقل: ✔ موجود في النص — ⚠ يحتاج مراجعة — ✖ غير موجود/غير صالح — ⓘ مستنتج — فارغ
Rectangle {
    id: dot
    property var status: ({"kind": "empty", "tip": ""})
    readonly property string kind: status && status.kind ? status.kind : "empty"
    readonly property var look: ({
        "ok": ["check", Theme.ok, Theme.okSoft], "warn": ["alert", Theme.warn, Theme.warnSoft],
        "bad": ["x", Theme.bad, Theme.badSoft], "inferred": ["info", Theme.info, Theme.infoSoft],
        "empty": ["minus", Theme.empty, Theme.sunken]})
    signal activated()
    width: 30
    height: 30
    radius: 15
    color: look[kind][2]
    border.color: ma.containsMouse ? look[kind][1] : "transparent"
    Icon {
        anchors.centerIn: parent
        name: dot.look[dot.kind][0]
        tint: dot.look[dot.kind][1]
        size: 16
    }
    MouseArea {
        id: ma
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onClicked: dot.activated()
    }
    Tip { visible: ma.containsMouse && dot.status && dot.status.tip; text: dot.status ? (dot.status.tip || "") : "" }
}
