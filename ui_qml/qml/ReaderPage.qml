import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

// القراءة الذكية: اختيار الكتب + قائمة الكتب فقط؛ المراجعة في نافذة مستقلة (ReviewWindow)
PageBase {
    id: rp
    readonly property var c: Reader.counts

    readonly property bool empty: rp.c.total === 0

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 32
        anchors.topMargin: 24
        spacing: 16

        // ---- حالة المحرك + أزرار الاختيار
        RowLayout {
            Layout.fillWidth: true
            spacing: 8
            Txt { text: "محرك القراءة:"; soft: true; size: 12.5 }
            Repeater {
                model: Reader.engineStatus
                Pill { text: modelData.name; tone: modelData.ok ? "ok" : "bad"; dot: true }
            }
            Item { Layout.fillWidth: true }
            Btn { objectName: "chooseFolder"; kind: rp.empty ? "secondary" : "primary"; text: "اختيار مجلد…"; iconName: "folder"
                  compact: !rp.empty; visible: !rp.empty; onClicked: Reader.chooseFolder() }
            Btn { text: "اختيار كتب…"; iconName: "file"; compact: true; visible: !rp.empty; onClicked: Reader.chooseFiles() }
        }

        // ---- حالة فارغة: منطقة إفلات كبيرة
        Card {
            visible: rp.empty
            Layout.fillWidth: true
            Layout.fillHeight: true
            pad: 28
            DropZone {
                Layout.fillWidth: true
                Layout.fillHeight: true
                title: "اسحب الكتب أو مجلداً كاملاً وأفلته هنا"
                onClicked: Reader.chooseFiles()
                onDropped: (urls) => Reader.addUrls(urls)
            }
            RowLayout {
                Layout.alignment: Qt.AlignHCenter
                Layout.topMargin: 6
                spacing: 10
                Btn { kind: "primary"; text: "اختيار مجلد الكتب…"; iconName: "folder"; onClicked: Reader.chooseFolder() }
                Btn { text: "اختيار كتب…"; iconName: "file"; onClicked: Reader.chooseFiles() }
            }
            Txt { Layout.alignment: Qt.AlignHCenter; soft: true; size: 12.5; Layout.topMargin: 4
                  text: "يُفتح كل كتاب في نافذة مراجعة بحقول مملوءة تلقائياً؛ احفظه فيُفتح الكتاب التالي." }
        }

        // ---- مع وجود كتب: شريط إفلات مختصر + شريط التقدم
        DropZone {
            visible: !rp.empty
            compact: true
            Layout.fillWidth: true
            title: "أضف كتباً أخرى"
            hint: "اسحبها وأفلتها هنا أو انقر للاختيار — PDF أو صور، تُقرأ على هذا الجهاز فقط"
            onClicked: Reader.chooseFiles()
            onDropped: (urls) => Reader.addUrls(urls)
        }

        Rectangle {
            visible: Reader.busy || (Reader.statusText !== "" && !rp.empty)
            Layout.fillWidth: true
            implicitHeight: 48
            radius: 12
            color: Reader.busy ? Theme.primarySoft : Theme.surface
            border.color: Reader.busy ? "transparent" : Theme.border
            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: 10
                anchors.rightMargin: 16
                spacing: 12
                Icon { name: Reader.busy ? "scan" : "info"; tint: Reader.busy ? Theme.primary : Theme.muted; size: 17 }
                Txt { text: Reader.busy ? (Reader.progressText || "جارٍ القراءة…") : Reader.statusText
                      size: 13; Layout.fillWidth: true; color: Reader.busy ? Theme.primary : Theme.textSoft }
                Item {
                    visible: Reader.busy
                    Layout.preferredWidth: 220
                    implicitHeight: 6
                    ProgressBar {
                        id: pbar
                        anchors.fill: parent
                        indeterminate: Reader.progressValue < 0
                        value: Math.max(0, Reader.progressValue)
                        background: Rectangle { implicitHeight: 6; radius: 3; color: Theme.sunken }
                        contentItem: Item {
                            implicitHeight: 6
                            clip: true
                            Rectangle {
                                visible: !pbar.indeterminate
                                height: parent.height; radius: 3; color: Theme.primary
                                width: parent.width * pbar.visualPosition
                            }
                            Rectangle {
                                visible: pbar.indeterminate
                                height: parent.height; radius: 3; color: Theme.primary
                                width: parent.width * 0.3
                                SequentialAnimation on x {
                                    running: pbar.indeterminate && pbar.visible
                                    loops: Animation.Infinite
                                    NumberAnimation { from: 0; to: pbar.width * 0.7; duration: 1000; easing.type: Easing.InOutQuad }
                                    NumberAnimation { from: pbar.width * 0.7; to: 0; duration: 1000; easing.type: Easing.InOutQuad }
                                }
                            }
                        }
                    }
                }
                Btn { visible: Reader.busy; kind: "subtle"; compact: true; text: "إلغاء"; iconName: "x"; onClicked: Reader.cancel() }
            }
        }

        Card {
            visible: !rp.empty
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 12
            RowLayout {
                spacing: 8
                Txt { text: "قائمة الكتب"; size: 20; strong: true; display: true; Layout.rightMargin: 4 }
                Pill { text: rp.c.pending + " بانتظار الحفظ"; tone: "primary"; visible: rp.c.total > 0 }
                Pill { text: rp.c.saved + " حُفظ"; tone: "ok"; visible: rp.c.saved > 0 }
                Pill { text: rp.c.skipped + " تُخطّي"; tone: "neutral"; visible: rp.c.skipped > 0 }
                Pill { text: rp.c.failed + " تعذرت قراءته"; tone: "bad"; visible: rp.c.failed > 0 }
                Item { Layout.fillWidth: true }
                Btn { kind: "ghost"; compact: true; text: "إزالة المحفوظة من القائمة"; visible: rp.c.saved + rp.c.skipped > 0
                      onClicked: Reader.clearFinished() }
                Btn { objectName: "queueClearAll"; kind: "subtle"; compact: true; text: "حذف الكل"; iconName: "trash"
                      visible: rp.c.total > 0; onClicked: clearAllDlg.open() }
                Btn { objectName: "openNext"; kind: "primary"; compact: true; text: "فتح الكتاب التالي"; iconName: "chevron_left"
                      enabled: rp.c.pending > 0 && !Reader.busy && !Reader.reviewOpen; onClicked: Reader.openNext() }
            }

            ListView {
                id: list
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                spacing: 2
                model: Reader.queueItems
                ScrollBar.vertical: ScrollBar {}
                delegate: Rectangle {
                    width: list.width
                    height: 52
                    radius: 10
                    readonly property string st: modelData.status
                    color: st === "current" ? Theme.primarySoft : (qm.containsMouse ? Theme.rowHover : "transparent")
                    border.color: st === "current" ? Theme.primary : "transparent"
                    Rectangle { visible: st !== "current"; anchors.bottom: parent.bottom; anchors.left: parent.left
                                anchors.right: parent.right; anchors.leftMargin: 10; anchors.rightMargin: 10
                                height: 1; color: Theme.border; opacity: 0.7 }
                    // منطقة فتح الكتاب تحت عناصر الصف، فيستقبل زر الحذف نقرته (كان مغطّى في اتجاه RTL)
                    MouseArea {
                        id: qm
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: st === "saved" ? Qt.ArrowCursor : Qt.PointingHandCursor
                        onClicked: if (st !== "saved") Reader.openIndex(modelData.index)
                    }
                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: 10
                        anchors.rightMargin: 14
                        spacing: 12
                        Rectangle {
                            width: 32; height: 32; radius: 9
                            color: st === "saved" ? Theme.okSoft : st === "failed" ? Theme.badSoft
                                 : st === "current" ? Theme.primary : Theme.sunken
                            Icon { anchors.centerIn: parent; size: 17
                                   name: st === "saved" ? "check" : st === "failed" ? "x" : st === "skipped" ? "skip"
                                       : st === "current" ? "eye" : "file"
                                   tint: st === "saved" ? Theme.ok : st === "failed" ? Theme.bad
                                       : st === "current" ? Theme.onPrimary : Theme.muted }
                        }
                        Txt { text: modelData.name; strong: st === "current"; Layout.fillWidth: true }
                        Pill { text: modelData.statusText
                               tone: st === "saved" ? "ok" : st === "failed" ? "bad" : st === "current" ? "primary" : "neutral" }
                        IconBtn { objectName: "queueRemove"; iconName: "trash"; tip: "حذف من القائمة"; hoverTint: Theme.bad
                                  visible: st !== "current" || !Reader.busy
                                  onClicked: Reader.removeIndex(modelData.index) }
                    }
                    Tip { visible: qm.containsMouse && modelData.error !== ""; text: modelData.error }
                }

                // حالة فارغة
                ColumnLayout {
                    anchors.centerIn: parent
                    visible: list.count === 0
                    spacing: 10
                    Rectangle { Layout.alignment: Qt.AlignHCenter; width: 72; height: 72; radius: 36; color: Theme.sunken
                                Icon { anchors.centerIn: parent; name: "inbox"; tint: Theme.muted; size: 32 } }
                    Txt { Layout.alignment: Qt.AlignHCenter; text: "لا توجد كتب في القائمة"; strong: true; size: 15 }
                    Txt { Layout.alignment: Qt.AlignHCenter; soft: true; size: 13
                          text: "اختر مجلداً أو كتباً، أو أفلتها في المنطقة أعلاه." }
                }
            }
        }
    }
    Modal {
        id: clearAllDlg
        title: "حذف كل الكتب من القائمة"
        tone: "bad"
        iconName: "trash"
        message: "ستُحذف كل الكتب من قائمة القراءة (" + rp.c.total + " كتاب)، والكتب التي لم تُحفظ لن تُحفظ.\nالكتب المحفوظة في الأرشيف والملفات الأصلية على جهازك لا تُمس."
        acceptText: "حذف الكل"
        acceptKind: "danger"
        onAccepted: Reader.clearAll()
    }
}
