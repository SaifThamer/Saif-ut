import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

PageBase {
    id: home
    signal navigate(string key)
    readonly property var s: Dashboard.stats
    onActiveChanged: if (active) Dashboard.refresh()

    ScrollView {
        anchors.fill: parent
        contentWidth: availableWidth
        clip: true
        ColumnLayout {
            width: parent.width
            spacing: 20

            Item { height: 4 }

            // ---- شريط الإحصاءات
            Card {
                Layout.fillWidth: true
                Layout.leftMargin: 32
                Layout.rightMargin: 32
                pad: 0
                accent: true
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 0
                    StatTile { objectName: "tileTotal"; Layout.fillWidth: true; iconName: "archive"
                               label: "إجمالي الكتب"; value: String(home.s.total || 0)
                               note: "وارد " + (home.s.incoming || 0) + " · صادر " + (home.s.outgoing || 0) + " · متفرقة " + (home.s.misc || 0) }
                    Rectangle { width: 1; Layout.fillHeight: true; Layout.topMargin: 18; Layout.bottomMargin: 18; color: Theme.border }
                    StatTile { Layout.fillWidth: true; iconName: "calendar"; accent: Theme.gold; accentSoft: Theme.goldSoft
                               label: "أُضيفت هذا الشهر"; value: String(home.s.month || 0); note: home.s.monthKey || "" }
                    Rectangle { width: 1; Layout.fillHeight: true; Layout.topMargin: 18; Layout.bottomMargin: 18; color: Theme.border }
                    StatTile { Layout.fillWidth: true; iconName: "clock"; accent: Theme.ok; accentSoft: Theme.okSoft
                               label: "بتاريخ هذه السنة"; value: String(home.s.year || 0); note: home.s.yearKey || "" }
                    Rectangle { width: 1; Layout.fillHeight: true; Layout.topMargin: 18; Layout.bottomMargin: 18; color: Theme.border }
                    StatTile { Layout.fillWidth: true; iconName: "building"; accent: Theme.info; accentSoft: Theme.infoSoft
                               label: "أكثر نوع جهة"; value: home.s.topType || "—"
                               note: home.s.topCount ? home.s.topCount + " كتاب" : "" }
                }
            }

            RowLayout {
                Layout.fillWidth: true
                Layout.leftMargin: 32
                Layout.rightMargin: 32
                spacing: 20

                // ---- آخر الكتب
                Card {
                    Layout.preferredWidth: 2
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    spacing: 6
                    RowLayout {
                        Layout.bottomMargin: 6
                        Txt { text: "آخر الكتب المؤرشفة"; size: 20; strong: true; display: true; Layout.fillWidth: true }
                        Btn { kind: "ghost"; compact: true; text: "عرض الكل"; iconName: "chevron_left"
                              onClicked: home.navigate("archive") }
                    }
                    Repeater {
                        model: Dashboard.recent
                        Rectangle {
                            Layout.fillWidth: true
                            implicitHeight: 56
                            radius: 10
                            color: rm.containsMouse ? Theme.rowHover : "transparent"
                            RowLayout {
                                anchors.fill: parent
                                anchors.leftMargin: 10
                                anchors.rightMargin: 10
                                spacing: 12
                                Rectangle {
                                    width: 36; height: 36; radius: 10
                                    color: modelData.direction === "outgoing" ? Theme.goldSoft
                                         : modelData.direction === "misc" ? Theme.sunken : Theme.primarySoft
                                    Icon { anchors.centerIn: parent; size: 17
                                           name: modelData.direction === "outgoing" ? "send" : modelData.direction === "misc" ? "layers" : "inbox"
                                           tint: modelData.direction === "outgoing" ? Theme.gold
                                               : modelData.direction === "misc" ? Theme.muted : Theme.primary }
                                }
                                ColumnLayout {
                                    spacing: 1
                                    Layout.fillWidth: true
                                    Txt { text: modelData.subject || "(دون عنوان)"; strong: true; size: 13.5; Layout.fillWidth: true }
                                    Txt { text: modelData.sender || "—"; soft: true; size: 12; Layout.fillWidth: true }
                                }
                                ColumnLayout {
                                    spacing: 1
                                    Txt { text: modelData.number || "—"; size: 13; Layout.alignment: Qt.AlignLeft }
                                    Txt { text: modelData.date || ""; soft: true; size: 12; Layout.alignment: Qt.AlignLeft }
                                }
                            }
                            MouseArea { id: rm; anchors.fill: parent; hoverEnabled: true
                                        cursorShape: Qt.PointingHandCursor
                                        onDoubleClicked: Archive.viewLetter(modelData.id) }
                        }
                    }
                    ColumnLayout {
                        visible: Dashboard.recent.length === 0
                        Layout.fillWidth: true
                        Layout.topMargin: 30
                        spacing: 8
                        Rectangle { Layout.alignment: Qt.AlignHCenter; width: 52; height: 52; radius: 10; color: Theme.sunken
                                    Icon { anchors.centerIn: parent; name: "inbox"; tint: Theme.muted; size: 24 } }
                        Txt { Layout.alignment: Qt.AlignHCenter; strong: true; text: "لا توجد كتب بعد" }
                        Txt { Layout.alignment: Qt.AlignHCenter; soft: true; size: 12.5; text: "ابدأ بقراءة أول كتاب." }
                    }
                    Item { Layout.fillHeight: true }
                }

                ColumnLayout {
                    Layout.preferredWidth: 1
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    spacing: 20

                    // ---- قراءة سريعة
                    Card {
                        Layout.fillWidth: true
                        spacing: 12
                        Txt { text: "قراءة سريعة"; size: 20; strong: true; display: true }
                        DropZone {
                            Layout.fillWidth: true
                            implicitHeight: 170
                            title: "أفلت الكتب هنا"
                            hint: "أو انقر للاختيار — PDF أو صور"
                            onClicked: { home.navigate("reader"); Reader.chooseFiles() }
                            onDropped: (urls) => { home.navigate("reader"); Reader.addUrls(urls) }
                        }
                        RowLayout {
                            spacing: 8
                            Btn { Layout.fillWidth: true; compact: true; text: "مجلد كامل"; iconName: "folder"
                                  onClicked: { home.navigate("reader"); Reader.chooseFolder() } }
                            Btn { Layout.fillWidth: true; compact: true; text: "إضافة يدوية"; iconName: "add"
                                  onClicked: home.navigate("add") }
                        }
                    }

                    // ---- التوزيع حسب نوع الجهة
                    Card {
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        spacing: 12
                        Txt { text: "حسب نوع الجهة"; size: 20; strong: true; display: true }
                        Repeater {
                            model: home.s.distribution || []
                            ColumnLayout {
                                Layout.fillWidth: true
                                spacing: 5
                                RowLayout {
                                    Txt { text: modelData.name; size: 13; Layout.fillWidth: true }
                                    Txt { text: modelData.count; strong: true; size: 13 }
                                }
                                Rectangle {
                                    Layout.fillWidth: true
                                    height: 6
                                    radius: 3
                                    color: Theme.sunken
                                    Rectangle {
                                        height: parent.height
                                        radius: 3
                                        width: Math.max(6, parent.width * modelData.frac)
                                        color: Theme.primary
                                        Behavior on width { NumberAnimation { duration: 400; easing.type: Easing.OutCubic } }
                                    }
                                }
                            }
                        }
                        Txt { visible: (home.s.distribution || []).length === 0; soft: true; text: "—" }
                        Item { Layout.fillHeight: true }
                    }
                }
            }
            Item { height: 24 }
        }
    }
}
