import QtQuick
import QtQuick.Layouts

// الشريط الجانبي: هوية مختصرة + زر قراءة رئيسي + تنقل مجمّع + الوضع الفاتح/الداكن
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
    implicitWidth: 248
    color: Theme.sidebar

    Rectangle {                                   // فاصل رفيع مع المحتوى
        width: 1; color: Theme.border
        anchors.top: parent.top; anchors.bottom: parent.bottom; anchors.left: parent.left
    }

    component NavItem: Rectangle {
        id: nav
        property var item: ({})
        objectName: "nav_" + item.key
        readonly property bool on: side.current === item.key
        Layout.fillWidth: true
        height: 40
        radius: 10
        color: on ? Theme.primarySoft : (ma.containsMouse ? Theme.sidebarHover : "transparent")
        Behavior on color { ColorAnimation { duration: 120 } }
        RowLayout {
            anchors.fill: parent
            anchors.leftMargin: 12
            anchors.rightMargin: 12
            spacing: 11
            Icon { name: nav.item.icon; size: 18; tint: nav.on ? Theme.primary : Theme.muted }
            Txt { text: nav.item.text; Layout.fillWidth: true; size: 14; strong: nav.on
                  color: nav.on ? Theme.primary : Theme.textSoft }
            Rectangle {
                visible: nav.item.key === "reader" && side.pending > 0
                implicitWidth: Math.max(20, cnt.implicitWidth + 10); height: 20; radius: 10
                color: Theme.primary
                Txt { id: cnt; anchors.centerIn: parent; text: String(side.pending); size: 11; strong: true
                      color: Theme.onPrimary }
            }
        }
        MouseArea { id: ma; anchors.fill: parent; hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor; onClicked: side.navigate(nav.item.key) }
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 16
        anchors.topMargin: 20
        spacing: 4

        RowLayout {                               // الهوية
            spacing: 10
            Layout.bottomMargin: 18
            Layout.leftMargin: 4
            Rectangle {
                width: 36; height: 36; radius: 10
                color: Theme.primary
                Icon { anchors.centerIn: parent; name: "logo"; tint: Theme.onPrimary; size: 20 }
            }
            ColumnLayout {
                spacing: 0
                Txt { text: "الأرشيف الرسمي"; size: 15.5; strong: true }
                Txt { text: "قراءة وأرشفة الكتب"; soft: true; size: 11.5 }
            }
        }

        Btn {                                     // الإجراء الرئيسي
            Layout.fillWidth: true
            Layout.bottomMargin: 14
            kind: "primary"
            text: "قراءة كتب جديدة"
            iconName: "scan"
            onClicked: { side.navigate("reader"); Reader.chooseFiles() }
        }

        Repeater { model: side.mainItems; NavItem { item: modelData } }

        Txt { text: "النظام"; soft: true; size: 11.5; strong: true
              Layout.topMargin: 18; Layout.bottomMargin: 4; Layout.leftMargin: 12 }
        Repeater { model: side.sysItems; NavItem { item: modelData } }

        Item { Layout.fillHeight: true }

        Rectangle {                               // شارة الخصوصية
            Layout.fillWidth: true
            implicitHeight: priv.implicitHeight + 20
            radius: 10
            color: Theme.okSoft
            RowLayout {
                id: priv
                anchors.fill: parent
                anchors.margins: 10
                spacing: 8
                Icon { name: "shield"; tint: Theme.ok; size: 17 }
                ColumnLayout {
                    spacing: 0
                    Layout.fillWidth: true
                    Txt { text: "يعمل دون إنترنت"; color: Theme.ok; strong: true; size: 12.5 }
                    Txt { text: "لا يُرسل شيء خارج الجهاز"; color: Theme.ok; opacity: 0.85; size: 11
                          Layout.fillWidth: true }
                }
            }
        }

        RowLayout {
            Layout.fillWidth: true
            Layout.topMargin: 8
            spacing: 6
            Rectangle {                           // الوضع الفاتح / الداكن
                objectName: "themeToggle"
                Layout.fillWidth: true
                height: 36
                radius: 10
                color: tm.containsMouse ? Theme.sidebarHover : "transparent"
                border.color: Theme.border
                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: 10
                    anchors.rightMargin: 10
                    spacing: 8
                    Icon { name: Theme.dark ? "sun" : "moon"; tint: Theme.muted; size: 16 }
                    Txt { text: Theme.dark ? "الوضع الفاتح" : "الوضع الداكن"; size: 12.5; soft: true
                          Layout.fillWidth: true }
                }
                MouseArea { id: tm; anchors.fill: parent; hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor; onClicked: App.toggleTheme() }
            }
            Txt { text: "v" + App.version; soft: true; size: 11 }
        }
    }
}
