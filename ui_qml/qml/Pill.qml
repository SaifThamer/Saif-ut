import QtQuick

// شارة صغيرة ملونة (tone: ok | warn | bad | info | gold | neutral | primary)
Rectangle {
    id: p
    property string text: ""
    property string tone: "neutral"
    property string iconName: ""
    property bool dot: false
    readonly property color fg: tone === "ok" ? Theme.ok : tone === "warn" ? Theme.warn
                              : tone === "bad" ? Theme.bad : tone === "info" ? Theme.info
                              : tone === "gold" ? Theme.gold : tone === "primary" ? Theme.primary
                              : Theme.textSoft
    readonly property color bgc: tone === "ok" ? Theme.okSoft : tone === "warn" ? Theme.warnSoft
                               : tone === "bad" ? Theme.badSoft : tone === "info" ? Theme.infoSoft
                               : tone === "gold" ? Theme.goldSoft : tone === "primary" ? Theme.primarySoft
                               : Theme.sunken
    implicitHeight: 24
    implicitWidth: r.implicitWidth + 16
    radius: 7
    color: bgc
    Row {
        id: r
        anchors.centerIn: parent
        spacing: 5
        Rectangle {
            visible: p.dot
            width: 6; height: 6; radius: 3
            color: p.fg
            anchors.verticalCenter: parent.verticalCenter
        }
        Icon {
            visible: p.iconName !== ""
            name: p.iconName
            tint: p.fg
            size: 13
            anchors.verticalCenter: parent.verticalCenter
        }
        Txt {
            text: p.text
            size: 12
            strong: true
            color: p.fg
            anchors.verticalCenter: parent.verticalCenter
        }
    }
}
