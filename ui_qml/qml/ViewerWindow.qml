import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import QtQuick.Window

// عرض كتاب مؤرشف: صفحات الملف الأصلي + بياناته، مع الطباعة والتنزيل والمشاركة (محلياً)
Window {
    id: vw
    objectName: "viewerWindow"
    readonly property var v: Archive.viewer
    readonly property int letterId: v.id !== undefined ? v.id : -1
    title: "عرض الكتاب — " + ((v.row && v.row.subject) || (v.fileName || ""))
    width: Math.min(1320, Screen.desktopAvailableWidth * 0.94)
    height: Math.min(900, Screen.desktopAvailableHeight * 0.92)
    minimumWidth: 960
    minimumHeight: 620
    color: Theme.bg
    visible: false
    property int pageNo: 1
    property real zoom: 1.0

    Connections {
        target: Archive
        function onViewRequested(id) {
            vw.pageNo = 1
            vw.zoom = 1.0
            if (!vw.visible) vw.show()
            vw.raise(); vw.requestActivate()
        }
    }
    Shortcut { sequence: StandardKey.Print; onActivated: Archive.printLetter(vw.letterId) }
    Shortcut { sequence: "Esc"; onActivated: vw.close() }

    Item {
        anchors.fill: parent
        LayoutMirroring.enabled: true
        LayoutMirroring.childrenInherit: true

        ColumnLayout {
            anchors.fill: parent
            spacing: 0

            // ---- الرأس وشريط الأوامر
            Rectangle {
                Layout.fillWidth: true
                implicitHeight: 76
                color: Theme.surface
                Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 2; color: Theme.goldBright }
            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: 22
                anchors.rightMargin: 22
                spacing: 10
                Rectangle { width: 40; height: 40; radius: 8; color: Theme.sidebar
                            Icon { anchors.centerIn: parent; name: "eye"; tint: Theme.sidebarGold; size: 19 } }
                ColumnLayout {
                    spacing: 4
                    Layout.fillWidth: true
                    Txt { text: (v.row && v.row.subject) || "كتاب دون عنوان"; size: 20; strong: true; display: true; Layout.fillWidth: true }
                    Row {
                        spacing: 8
                        Pill { text: v.row ? v.row.directionText : ""; visible: !!(v.row && v.row.directionText)
                               tone: v.row && v.row.direction === "outgoing" ? "gold" : "primary" }
                        Pill { text: "رقم " + (v.row ? v.row.number : ""); visible: !!(v.row && v.row.number) }
                        Pill { text: v.row ? v.row.date : ""; visible: !!(v.row && v.row.date); iconName: "calendar" }
                        Pill { text: v.hasFile ? (v.pageCount + " صفحة — " + v.fileName) : "إدخال يدوي (لا يوجد ملف مرفق)"
                               iconName: "file"; tone: v.hasFile ? "neutral" : "warn" }
                    }
                }
                Btn { objectName: "viewerPrint"; kind: "primary"; text: "طباعة"; iconName: "printer"
                      onClicked: Archive.printLetter(vw.letterId) }
                Btn { objectName: "viewerDownload"; text: "تنزيل"; iconName: "download"
                      onClicked: Archive.downloadLetter(vw.letterId) }
                Btn {
                    id: shareBtn
                    objectName: "viewerShare"
                    kind: "secondary"
                    text: "مشاركة"
                    iconName: "share"
                    onClicked: shareMenu.opened ? shareMenu.close() : shareMenu.open()
                    Popup {
                        id: shareMenu
                        y: shareBtn.height + 6
                        x: shareBtn.width - width
                        width: 330
                        padding: 8
                        background: Rectangle { radius: 10; color: Theme.surface; border.color: Theme.border
                            Rectangle { z: -1; anchors.fill: parent; anchors.topMargin: 6; radius: 10; color: Theme.shadow; opacity: Theme.dark ? 0.5 : 0.08 } }
                        contentItem: ColumnLayout {
                            spacing: 4
                            LayoutMirroring.enabled: true
                            LayoutMirroring.childrenInherit: true
                            Repeater {
                                model: [
                                    {"icon": "copy", "title": "نسخ الملف للمشاركة",
                                     "sub": "ثم الصقه (Ctrl+V) في واتساب أو تيليجرام أو البريد", "act": "copy"},
                                    {"icon": "folder", "title": "فتح مكان الملف", "sub": "لإرفاقه أو نقله يدوياً", "act": "folder"},
                                    {"icon": "external", "title": "فتح بالبرنامج الافتراضي", "sub": "قارئ PDF أو الصور في ويندوز", "act": "open"}]
                                delegate: Rectangle {
                                    Layout.fillWidth: true
                                    implicitHeight: 54
                                    radius: 10
                                    color: ma.containsMouse ? Theme.sunken : "transparent"
                                    RowLayout {
                                        anchors.fill: parent
                                        anchors.margins: 10
                                        spacing: 12
                                        Icon { name: modelData.icon; tint: Theme.primary; size: 20 }
                                        ColumnLayout {
                                            spacing: 1
                                            Layout.fillWidth: true
                                            Txt { text: modelData.title; strong: true; size: 13.5 }
                                            Txt { text: modelData.sub; soft: true; size: 11.5; Layout.fillWidth: true }
                                        }
                                    }
                                    MouseArea {
                                        id: ma
                                        anchors.fill: parent
                                        hoverEnabled: true
                                        cursorShape: Qt.PointingHandCursor
                                        onClicked: {
                                            shareMenu.close()
                                            if (modelData.act === "copy") Archive.copyLetterFile(vw.letterId)
                                            else if (modelData.act === "folder") Archive.showLetterInFolder(vw.letterId)
                                            else Archive.openLetterExternally(vw.letterId)
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
            }

            RowLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                Layout.margins: 20
                spacing: 18

                // ---- البيانات
                Card {
                    Layout.fillHeight: true
                    Layout.preferredWidth: 380
                    Layout.maximumWidth: 420
                    pad: 20
                    spacing: 12
                    Txt { text: "بيانات الكتاب"; size: 20; strong: true; display: true }
                    ScrollView {
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        contentWidth: availableWidth
                        clip: true
                        ColumnLayout {
                            width: parent.width
                            spacing: 10
                            Repeater {
                                model: v.fields || []
                                ColumnLayout {
                                    Layout.fillWidth: true
                                    spacing: 3
                                    Txt { text: modelData.label; soft: true; size: 12 }
                                    Txt { text: modelData.value || "—"; Layout.fillWidth: true; wrapMode: Text.Wrap
                                          elide: Text.ElideNone; size: 14; strong: modelData.label.indexOf("عنوان") === 0 }
                                    Rectangle { Layout.fillWidth: true; height: 1; color: Theme.border; opacity: 0.7 }
                                }
                            }
                        }
                    }
                    RowLayout {
                        spacing: 8
                        Btn { compact: true; text: "طباعة البطاقة"; iconName: "list"; onClicked: Archive.printDetails(vw.letterId) }
                        Btn { compact: true; kind: "ghost"; text: "تعديل"; iconName: "edit"
                              onClicked: { vw.close(); Archive.edit(vw.letterId) } }
                    }
                }

                // ---- الصفحات
                Card {
                    Layout.fillHeight: true
                    Layout.fillWidth: true
                    pad: 16
                    spacing: 10
                    RowLayout {
                        visible: !!v.hasFile
                        IconBtn { iconName: "chevron_right"; tip: "الصفحة السابقة"; enabled: vw.pageNo > 1; onClicked: vw.pageNo-- }
                        Txt { text: "صفحة " + vw.pageNo + " من " + (v.pageCount || 1); soft: true }
                        IconBtn { iconName: "chevron_left"; tip: "الصفحة التالية"; enabled: vw.pageNo < (v.pageCount || 1)
                                  onClicked: vw.pageNo++ }
                        Item { Layout.fillWidth: true }
                        IconBtn { iconName: "minus"; tip: "تصغير"; enabled: vw.zoom > 0.5; onClicked: vw.zoom = Math.max(0.5, vw.zoom - 0.25) }
                        Txt { text: Math.round(vw.zoom * 100) + "%"; soft: true; Layout.preferredWidth: 44; horizontalAlignment: Text.AlignHCenter }
                        IconBtn { iconName: "add_zoom"; tip: "تكبير"; enabled: vw.zoom < 3; onClicked: vw.zoom = Math.min(3, vw.zoom + 0.25) }
                        Rectangle { width: 1; height: 22; color: Theme.border; visible: !!v.hasFile }
                        IconBtn { objectName: "viewerRotateCcw"; iconName: "rotate_ccw"; visible: !!v.hasFile
                                  tip: "تدوير الصفحة عكس عقارب الساعة (يُحفظ، والأصل لا يتغير)"
                                  onClicked: Archive.rotateViewerPage(vw.pageNo, -90) }
                        IconBtn { objectName: "viewerRotateCw"; iconName: "rotate_cw"; visible: !!v.hasFile
                                  tip: "تدوير الصفحة مع عقارب الساعة (يُحفظ، والأصل لا يتغير)"
                                  onClicked: Archive.rotateViewerPage(vw.pageNo, 90) }
                    }
                    Rectangle {
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        radius: 12
                        color: Theme.sunken
                        clip: true
                        Flickable {
                            id: flick
                            anchors.fill: parent
                            anchors.margins: 10
                            visible: !!v.hasFile
                            contentWidth: Math.max(width, pageImg.width)
                            contentHeight: pageImg.height
                            clip: true
                            ScrollBar.vertical: ScrollBar {}
                            ScrollBar.horizontal: ScrollBar {}
                            Image {
                                id: pageImg
                                objectName: "viewerPage"
                                width: flick.width * vw.zoom
                                height: implicitWidth > 0 ? width * implicitHeight / implicitWidth : 0
                                x: Math.max(0, (flick.width - width) / 2)
                                fillMode: Image.PreserveAspectFit
                                asynchronous: true
                                cache: false
                                source: v.token ? "image://page/" + v.token + "/" + vw.pageNo : ""
                                LayoutMirroring.enabled: false
                            }
                            BusyIndicator { anchors.centerIn: parent; running: pageImg.status === Image.Loading }
                        }
                        ColumnLayout {
                            anchors.centerIn: parent
                            visible: !v.hasFile
                            spacing: 10
                            width: Math.min(parent.width - 40, 420)
                            Icon { Layout.alignment: Qt.AlignHCenter; name: "file"; tint: Theme.muted; size: 40 }
                            Txt { Layout.alignment: Qt.AlignHCenter; text: "لا يوجد ملف مرفق بهذا الكتاب"; strong: true }
                            Txt { Layout.fillWidth: true; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.Wrap
                                  elide: Text.ElideNone; soft: true; size: 13
                                  text: "أُدخل يدوياً. الطباعة والتنزيل والمشاركة تستخدم بطاقة بياناته (PDF)." }
                        }
                    }
                }
            }
        }
    }
}
