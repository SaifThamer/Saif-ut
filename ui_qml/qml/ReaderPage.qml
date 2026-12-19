import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

// القراءة الذكية: اختيار الكتب + قائمة الكتب فقط؛ المراجعة في نافذة مستقلة (ReviewWindow)
PageBase {
    id: rp
    readonly property var c: Reader.counts

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 32
        anchors.topMargin: 26
        spacing: 20

        PageHeader {
            Layout.fillWidth: true
            title: "القراءة الذكية للكتب"
            subtitle: "اختر الكتب أو مجلداً كاملاً؛ يُفتح كل كتاب في نافذة مراجعة بحقول مملوءة تلقائياً، "
                    + "احفظه فتُغلق النافذة ويُفتح الكتاب التالي."
            Repeater {
                model: Reader.engineStatus
                Pill { text: modelData.name; tone: modelData.ok ? "ok" : "bad"
                       iconName: modelData.ok ? "check" : "x" }
            }
        }

        RowLayout {
            Layout.fillWidth: true
            Layout.preferredHeight: 200
            Layout.maximumHeight: 200
            spacing: 18
            DropZone {
                Layout.fillWidth: true
                Layout.fillHeight: true
                onClicked: Reader.chooseFiles()
                onDropped: (urls) => Reader.addUrls(urls)
            }
            Card {
                Layout.preferredWidth: 300
                Layout.fillHeight: true
                Btn { objectName: "chooseFolder"; kind: "primary"; text: "اختيار مجلد الكتب…"; iconName: "folder"
                      Layout.fillWidth: true; onClicked: Reader.chooseFolder() }
                Btn { text: "اختيار كتب…"; iconName: "file"; Layout.fillWidth: true; onClicked: Reader.chooseFiles() }
                Item { Layout.fillHeight: true }
                ColumnLayout {
                    visible: Reader.busy
                    Layout.fillWidth: true
                    spacing: 6
                    Txt { text: Reader.progressText || "جارٍ القراءة…"; size: 12.5; soft: true; Layout.fillWidth: true }
                    ProgressBar {
                        id: pbar
                        Layout.fillWidth: true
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
                    Btn { kind: "danger"; compact: true; text: "إلغاء القراءة"; iconName: "x"; onClicked: Reader.cancel() }
                }
                Txt { visible: !Reader.busy; text: Reader.statusText; soft: true; size: 12.5
                      Layout.fillWidth: true; wrapMode: Text.Wrap; elide: Text.ElideNone }
            }
        }

        Card {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 12
            RowLayout {
                spacing: 10
                Txt { text: "قائمة الكتب"; size: 17; strong: true }
                Pill { text: rp.c.pending + " بانتظار الحفظ"; tone: "primary"; visible: rp.c.total > 0 }
                Pill { text: rp.c.saved + " حُفظ"; tone: "ok"; visible: rp.c.saved > 0 }
                Pill { text: rp.c.skipped + " تُخطّي"; tone: "neutral"; visible: rp.c.skipped > 0 }
                Pill { text: rp.c.failed + " تعذرت قراءته"; tone: "bad"; visible: rp.c.failed > 0 }
                Item { Layout.fillWidth: true }
                Btn { kind: "ghost"; compact: true; text: "إزالة المحفوظة من القائمة"; visible: rp.c.saved + rp.c.skipped > 0
                      onClicked: Reader.clearFinished() }
                Btn { objectName: "queueClearAll"; kind: "danger"; compact: true; text: "حذف الكل"; iconName: "trash"
                      visible: rp.c.total > 0; onClicked: clearAllDlg.open() }
                Btn { objectName: "openNext"; kind: "primary"; compact: true; text: "فتح الكتاب التالي"; iconName: "chevron_left"
                      enabled: rp.c.pending > 0 && !Reader.busy && !Reader.reviewOpen; onClicked: Reader.openNext() }
            }

            ListView {
                id: list
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                spacing: 6
                model: Reader.queueItems
                ScrollBar.vertical: ScrollBar {}
                delegate: Rectangle {
                    width: list.width
                    height: 56
                    radius: 12
                    readonly property string st: modelData.status
                    color: st === "current" ? Theme.primarySoft : (qm.containsMouse ? Theme.rowHover : Theme.surfaceAlt)
                    border.color: st === "current" ? Theme.primary : Theme.border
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
                            width: 34; height: 34; radius: 10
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
