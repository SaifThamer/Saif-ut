import QtQuick
import QtQuick.Layouts

// الشريط الجانبي: الهوية + التنقل + حالة الخصوصية + الوضع الفاتح/الداكن
Rectangle {
    id: side
    property string current: "home"
    signal navigate(string key)
    readonly property var items: [
        {"key": "home", "text": "الرئيسية", "icon": "home"},
        {"key": "reader", "text": "القراءة الذكية للكتب", "icon": "scan"},
        {"key": "add", "text": "إضافة كتاب يدوياً", "icon": "add"},
        {"key": "archive", "text": "الأرشيف والبحث", "icon": "archive"},
        {"key": "backup", "text": "النسخ الاحتياطي", "icon": "backup"},
        {"key": "settings", "text": "الإعدادات", "icon": "settings"}]
    implicitWidth: 268
    clip: true
    gradient: Gradient {
        GradientStop { position: 0; color: Theme.sidebar2 }
        GradientStop { position: 1; color: Theme.sidebar }
    }

    // زخرفة هادئة
    Rectangle { width: 220; height: 220; radius: 110; x: -110; y: -80; color: Theme.goldBright; opacity: 0.06 }
    Rectangle { width: 160; height: 160; radius: 80; x: side.width - 70; y: side.height - 210
                color: "#FFFFFF"; opacity: 0.03 }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 18
        anchors.topMargin: 26
        spacing: 6

        RowLayout {
            spacing: 12
            Layout.bottomMargin: 22
            Rectangle {
                width: 46; height: 46; radius: 13
                gradient: Gradient {
                    GradientStop { position: 0; color: Theme.goldBright }
                    GradientStop { position: 1; color: Theme.gold }
                }
                Icon { anchors.centerIn: parent; name: "logo"; tint: "#0C1A31"; size: 26 }
            }
            ColumnLayout {
                spacing: 1
                Txt { text: "الأرشيف الرسمي"; color: "#FFFFFF"; size: 18; strong: true }
                Txt { text: "قراءة وأرشفة الكتب الرسمية"; color: Theme.sidebarText; size: 12 }
            }
        }

        Txt { text: "القائمة"; color: Theme.sidebarText; size: 11.5; opacity: 0.7; Layout.leftMargin: 6
              Layout.bottomMargin: 2 }

        Repeater {
            model: side.items
            Rectangle {
                id: nav
                objectName: "nav_" + modelData.key
                readonly property bool on: side.current === modelData.key
                Layout.fillWidth: true
                height: 46
                radius: 12
                color: on ? Qt.rgba(1, 1, 1, 0.10) : (ma.containsMouse ? Qt.rgba(1, 1, 1, 0.05) : "transparent")
                Behavior on color { ColorAnimation { duration: 140 } }
                Rectangle {                      // مؤشر ذهبي للصفحة الحالية
                    width: 4; height: nav.on ? 24 : 0; radius: 2
                    color: Theme.sidebarActive
                    anchors.verticalCenter: parent.verticalCenter
                    anchors.right: parent.right
                    anchors.rightMargin: -2
                    Behavior on height { NumberAnimation { duration: 180; easing.type: Easing.OutCubic } }
                    LayoutMirroring.enabled: false
                }
                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: 14
                    anchors.rightMargin: 14
                    spacing: 12
                    Icon { name: modelData.icon; size: 20
                           tint: nav.on ? Theme.sidebarActive : (ma.containsMouse ? "#FFFFFF" : Theme.sidebarText) }
                    Txt { text: modelData.text; Layout.fillWidth: true; size: 14.5; strong: nav.on
                          color: nav.on ? "#FFFFFF" : (ma.containsMouse ? "#FFFFFF" : Theme.sidebarText) }
                }
                MouseArea {
                    id: ma
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: side.navigate(modelData.key)
                }
            }
        }

        Item { Layout.fillHeight: true }

        Rectangle {                              // شارة الخصوصية
            Layout.fillWidth: true
            implicitHeight: priv.implicitHeight + 24
            radius: 14
            color: Qt.rgba(1, 1, 1, 0.05)
            border.color: Qt.rgba(1, 1, 1, 0.08)
            RowLayout {
                id: priv
                anchors.fill: parent
                anchors.margins: 12
                spacing: 10
                Icon { name: "shield"; tint: Theme.sidebarActive; size: 22; Layout.alignment: Qt.AlignTop }
                ColumnLayout {
                    spacing: 2
                    Layout.fillWidth: true
                    Txt { text: "يعمل دون إنترنت"; color: "#FFFFFF"; strong: true; size: 13 }
                    Txt { text: "لا تُرسل الكتب أو النصوص إلى أي جهة خارجية"; color: Theme.sidebarText
                          size: 11.5; wrapMode: Text.Wrap; elide: Text.ElideNone; Layout.fillWidth: true }
                }
            }
        }

        Rectangle {                              // الوضع الفاتح / الداكن
            objectName: "themeToggle"
            Layout.fillWidth: true
            Layout.topMargin: 6
            height: 44
            radius: 12
            color: tm.containsMouse ? Qt.rgba(1, 1, 1, 0.09) : Qt.rgba(1, 1, 1, 0.05)
            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: 14
                anchors.rightMargin: 14
                spacing: 10
                Icon { name: Theme.dark ? "sun" : "moon"; tint: Theme.sidebarText; size: 19 }
                Txt { text: Theme.dark ? "الوضع الفاتح" : "الوضع الداكن"; color: "#FFFFFF"; size: 13.5
                      Layout.fillWidth: true }
            }
            MouseArea { id: tm; anchors.fill: parent; hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor; onClicked: App.toggleTheme() }
        }
        Txt { text: "الإصدار " + App.version; color: Theme.sidebarText; size: 11; opacity: 0.7
              Layout.alignment: Qt.AlignHCenter; Layout.topMargin: 6 }
    }
}
