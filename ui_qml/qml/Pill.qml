import QtQuick

// شارة صغيرة ملونة (tone: ok | warn | bad | info | gold | neutral | primary)
Rectangle {
    id: p
    property string text: ""
    property string tone: "neutral"
    property string iconName: ""
    readonly property color fg: tone === "ok" ? Theme.ok : tone === "warn" ? Theme.warn
                              : tone === "bad" ? Theme.bad : tone === "info" ? Theme.info
                              : tone === "gold" ? Theme.gold : tone === "primary" ? Theme.primary
                              : Theme.textSoft
    readonly property color bgc: tone === "ok" ? Theme.okSoft : tone === "warn" ? Theme.warnSoft
                               : tone === "bad" ? Theme.badSoft : tone === "info" ? Theme.infoSoft
                               : tone === "gold" ? Theme.goldSoft : tone === "primary" ? Theme.primarySoft
                               : Theme.sunken
    implicitHeight: 26
    implicitWidth: r.implicitWidth + 20
    radius: 13
    color: bgc
    Row {
        id: r
        anchors.centerIn: parent
        spacing: 5
        Icon {
            visible: p.iconName !== ""
            name: p.iconName
            tint: p.fg
            size: 14
            anchors.verticalCenter: parent.verticalCenter
        }
        Txt {
            text: p.text
            size: 12.5
            strong: true
            color: p.fg
            anchors.verticalCenter: parent.verticalCenter
        }
    }
}
