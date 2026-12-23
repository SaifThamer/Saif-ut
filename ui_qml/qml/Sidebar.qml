import QtQuick
import QtQuick.Layouts

// الشريط الجانبي الرسمي: كحلي داكن + لمسات ذهبية + تنقل مجمّع + الوضع الفاتح/الداكن
Rectangle {
    id: side
    property string current: "home"
    property int pending: 0
    signal navigate(string key)
    readonly property var mainItems: [
        {"key": "home", "text": "الرئيسية", "icon": "home"},
        {"key": "reader", "text": "القراءة الذكية", "icon": "scan"},
        {"key": "archive", "text": "الأرشيف والبحث", "icon": "archive"},
        {"key": "add", "text": "إضافة كتاب يدوياً", "icon": "add"}]
    readonly property var sysItems: [
        {"key": "backup", "text": "النسخ الاحتياطي", "icon": "backup"},
        {"key": "settings", "text": "الإعدادات", "icon": "settings"}]
    implicitWidth: 256
    gradient: Gradient {
        GradientStop { position: 0.0; color: Theme.sidebar }
        GradientStop { position: 1.0; color: Theme.sidebar2 }
    }

    component NavItem: Rectangle {
        id: nav
        property var item: ({})
        objectName: "nav_" + item.key
        readonly property bool on: side.current === item.key
        Layout.fillWidth: true
        height: 42
        radius: 8
        color: on ? Theme.sidebarActive : (ma.containsMouse ? Theme.sidebarHover : "transparent")
        Behavior on color { ColorAnimation { duration: 150 } }
        Rectangle {                               // مؤشر ذهبي على حافة البداية (يمين)
            visible: nav.on
            width: 3; radius: 1.5
            anchors.top: parent.top; anchors.bottom: parent.bottom
            anchors.topMargin: 9; anchors.bottomMargin: 9
            anchors.left: parent.left
            color: Theme.sidebarGold
        }
        RowLayout {
            anchors.fill: parent
            anchors.leftMargin: 14
            anchors.rightMargin: 14
            spacing: 12
            Icon { name: nav.item.icon; size: 18; tint: nav.on ? Theme.sidebarGold : Theme.sidebarMuted }
            Txt { text: nav.item.text; Layout.fillWidth: true; size: 14; strong: nav.on
                  color: nav.on ? Theme.sidebarActiveText : Theme.sidebarText }
            Rectangle {
                visible: nav.item.key === "reader" && side.pending > 0
                implicitWidth: Math.max(20, cnt.implicitWidth + 10); height: 20; radius: 10
                color: Theme.sidebarGold
                Txt { id: cnt; anchors.centerIn: parent; text: String(side.pending); size: 11; strong: true
                      color: Theme.onGold }
            }
        }
        MouseArea { id: ma; anchors.fill: parent; hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor; onClicked: side.navigate(nav.item.key) }
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 16
        anchors.topMargin: 22
        spacing: 4

        RowLayout {                               // الهوية الرسمية
            spacing: 12
            Layout.leftMargin: 4
            Rectangle {
                width: 42; height: 42; radius: 8
                color: "transparent"
                border.width: 1.5
                border.color: Theme.sidebarGold
                Rectangle {
                    anchors.fill: parent; anchors.margins: 4; radius: 5
                    color: Theme.sidebarGold
                    Icon { anchors.centerIn: parent; name: "logo"; tint: Theme.onGold; size: 19 }
                }
            }
            ColumnLayout {
                spacing: -2
                Txt { text: "الأرشيف الرسمي"; size: 21; strong: true; display: true; color: "#FFFFFF" }
                Txt { text: "قراءة وأرشفة الكتب الرسمية"; size: 11.5; color: Theme.sidebarMuted }
            }
        }

        Rectangle {                               // فاصل ذهبي رقيق
            Layout.fillWidth: true
            Layout.topMargin: 18
            Layout.bottomMargin: 18
            height: 1
            gradient: Gradient {
                orientation: Gradient.Horizontal
                GradientStop { position: 0.0; color: "transparent" }
                GradientStop { position: 0.5; color: Qt.rgba(0.83, 0.69, 0.22, 0.55) }
                GradientStop { position: 1.0; color: "transparent" }
            }
        }

        Btn {                                     // الإجراء الرئيسي
            Layout.fillWidth: true
            Layout.bottomMargin: 18
            kind: "gold"
            text: "قراءة كتب جديدة"
            iconName: "scan"
            onClicked: { side.navigate("reader"); Reader.chooseFiles() }
        }

        Txt { text: "الأعمال"; size: 11; strong: true; color: Theme.sidebarMuted
              Layout.bottomMargin: 4; Layout.leftMargin: 14 }
        Repeater { model: side.mainItems; NavItem { item: modelData } }

        Txt { text: "النظام"; size: 11; strong: true; color: Theme.sidebarMuted
              Layout.topMargin: 18; Layout.bottomMargin: 4; Layout.leftMargin: 14 }
        Repeater { model: side.sysItems; NavItem { item: modelData } }

        Item { Layout.fillHeight: true }

        Rectangle {                               // شارة الخصوصية
            Layout.fillWidth: true
            implicitHeight: priv.implicitHeight + 22
            radius: 8
            color: Qt.rgba(1, 1, 1, 0.04)
            border.color: Theme.sidebarBorder
            RowLayout {
                id: priv
                anchors.fill: parent
                anchors.margins: 11
                spacing: 10
                Rectangle {
                    width: 30; height: 30; radius: 15
                    color: Qt.rgba(0.24, 0.75, 0.5, 0.16)
                    Icon { anchors.centerIn: parent; name: "shield"; tint: "#5FD39A"; size: 16 }
                }
                ColumnLayout {
                    spacing: 0
                    Layout.fillWidth: true
                    Txt { text: "يعمل دون إنترنت"; color: "#FFFFFF"; strong: true; size: 12.5 }
                    Txt { text: "لا يُرسل شيء خارج الجهاز"; color: Theme.sidebarMuted; size: 11
                          Layout.fillWidth: true }
                }
            }
        }

        RowLayout {
            Layout.fillWidth: true
            Layout.topMargin: 10
            spacing: 6
            Rectangle {                           // الوضع الفاتح / الداكن
                objectName: "themeToggle"
                Layout.fillWidth: true
                height: 36
                radius: 8
                color: tm.containsMouse ? Theme.sidebarHover : "transparent"
                border.color: Theme.sidebarBorder
                Behavior on color { ColorAnimation { duration: 150 } }
                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: 10
                    anchors.rightMargin: 10
                    spacing: 8
                    Icon { name: Theme.dark ? "sun" : "moon"; tint: Theme.sidebarMuted; size: 16 }
                    Txt { text: Theme.dark ? "الوضع الفاتح" : "الوضع الداكن"; size: 12.5
                          color: Theme.sidebarText; Layout.fillWidth: true }
                }
                MouseArea { id: tm; anchors.fill: parent; hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor; onClicked: App.toggleTheme() }
            }
            Txt { text: "v" + App.version; size: 11; color: Theme.sidebarMuted }
        }
    }
}
