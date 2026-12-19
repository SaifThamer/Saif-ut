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
            spacing: 22
            anchors.margins: 0

            Item { height: 8 }

            // ---- اللافتة الترحيبية
            Rectangle {
                Layout.fillWidth: true
                Layout.leftMargin: 32
                Layout.rightMargin: 32
                implicitHeight: 176
                radius: 22
                clip: true
                gradient: Gradient {
                    orientation: Gradient.Horizontal
                    GradientStop { position: 0; color: Theme.dark ? "#13254A" : "#1F477F" }
                    GradientStop { position: 1; color: Theme.dark ? "#0B1730" : "#0F2547" }
                }
                Rectangle { width: 300; height: 300; radius: 150; x: -90; y: -150; color: Theme.goldBright; opacity: 0.10 }
                Rectangle { width: 180; height: 180; radius: 90; x: 120; y: 90; color: "#FFFFFF"; opacity: 0.05 }
                RowLayout {
                    anchors.fill: parent
                    anchors.margins: 30
                    spacing: 20
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 6
                        Txt { text: home.s.greeting || "مرحباً"; color: "#FFFFFF"; size: 28; strong: true }
                        Txt { text: "اليوم " + (home.s.today || ""); color: "#D9E2F1"; size: 14 }
                        Txt { text: "اقرأ كتبك وأرشفها خلال دقائق — كل القراءة والاستخراج يجري على هذا الجهاز."
                              color: "#B9C7DD"; size: 13.5; wrapMode: Text.Wrap; elide: Text.ElideNone
                              Layout.fillWidth: true; Layout.topMargin: 4 }
                    }
                    ColumnLayout {
                        spacing: 10
                        Btn { kind: "gold"; text: "قراءة كتب جديدة"; iconName: "scan"
                              onClicked: home.navigate("reader") }
                        Btn { kind: "light"; text: "إضافة كتاب يدوياً"; iconName: "add"
                              Layout.fillWidth: true; onClicked: home.navigate("add") }
                    }
                }
            }

            // ---- الإحصاءات
            GridLayout {
                Layout.fillWidth: true
                Layout.leftMargin: 32
                Layout.rightMargin: 32
                columns: 4
                columnSpacing: 18
                rowSpacing: 18
                StatTile { objectName: "tileTotal"; Layout.fillWidth: true; iconName: "archive"
                           label: "إجمالي الكتب المؤرشفة"; value: String(home.s.total || 0)
                           note: "وارد " + (home.s.incoming || 0) + " · صادر " + (home.s.outgoing || 0) + " · متفرقة " + (home.s.misc || 0) }
                StatTile { Layout.fillWidth: true; iconName: "calendar"; accent: Theme.gold; accentSoft: Theme.goldSoft
                           label: "أُضيفت هذا الشهر"; value: String(home.s.month || 0); note: home.s.monthKey || "" }
                StatTile { Layout.fillWidth: true; iconName: "clock"; accent: Theme.ok; accentSoft: Theme.okSoft
                           label: "كتب بتاريخ هذه السنة"; value: String(home.s.year || 0); note: home.s.yearKey || "" }
                StatTile { Layout.fillWidth: true; iconName: "building"; accent: Theme.info; accentSoft: Theme.infoSoft
                           label: "أكثر نوع جهة"; value: home.s.topType || "—"
                           note: home.s.topCount ? home.s.topCount + " كتاب" : "" }
            }

            RowLayout {
                Layout.fillWidth: true
                Layout.leftMargin: 32
                Layout.rightMargin: 32
                spacing: 18

                // ---- قراءة سريعة
                Card {
                    Layout.preferredWidth: 2
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    Txt { text: "قراءة كتاب جديد"; size: 17; strong: true }
                    Txt { text: "أفلت الكتب أو مجلداً كاملاً؛ يُفتح كل كتاب في نافذة مراجعة بحقول مملوءة تلقائياً."
                          soft: true; size: 13; wrapMode: Text.Wrap; elide: Text.ElideNone; Layout.fillWidth: true }
                    DropZone {
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        Layout.minimumHeight: 200
                        onClicked: { home.navigate("reader"); Reader.chooseFiles() }
                        onDropped: (urls) => { home.navigate("reader"); Reader.addUrls(urls) }
                    }
                }

                // ---- آخر الكتب
                Card {
                    Layout.preferredWidth: 3
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    RowLayout {
                        Txt { text: "آخر الكتب المؤرشفة"; size: 17; strong: true; Layout.fillWidth: true }
                        Btn { kind: "ghost"; compact: true; text: "عرض الأرشيف"; iconName: "chevron_left"
                              onClicked: home.navigate("archive") }
                    }
                    Repeater {
                        model: Dashboard.recent
                        Rectangle {
                            Layout.fillWidth: true
                            implicitHeight: 58
                            radius: 12
                            color: rm.containsMouse ? Theme.rowHover : "transparent"
                            RowLayout {
                                anchors.fill: parent
                                anchors.leftMargin: 12
                                anchors.rightMargin: 12
                                spacing: 12
                                Rectangle {
                                    width: 38; height: 38; radius: 10
                                    color: modelData.direction === "outgoing" ? Theme.goldSoft : Theme.primarySoft
                                    Icon { anchors.centerIn: parent; size: 18
                                           name: modelData.direction === "outgoing" ? "send" : modelData.direction === "misc" ? "layers" : "inbox"
                                           tint: modelData.direction === "outgoing" ? Theme.gold : Theme.primary }
                                }
                                ColumnLayout {
                                    spacing: 1
                                    Layout.fillWidth: true
                                    Txt { text: modelData.subject || "(دون عنوان)"; strong: true; Layout.fillWidth: true }
                                    Txt { text: modelData.sender || "—"; soft: true; size: 12.5; Layout.fillWidth: true }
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
                    Txt { visible: Dashboard.recent.length === 0; soft: true
                          text: "لا توجد كتب بعد — ابدأ بقراءة أول كتاب." }
                    Item { Layout.fillHeight: true }
                }
            }

            // ---- التوزيع حسب نوع الجهة
            Card {
                Layout.fillWidth: true
                Layout.leftMargin: 32
                Layout.rightMargin: 32
                Txt { text: "حسب نوع الجهة"; size: 17; strong: true }
                Repeater {
                    model: home.s.distribution || []
                    RowLayout {
                        spacing: 14
                        Txt { text: modelData.name; Layout.preferredWidth: 110 }
                        Rectangle {
                            Layout.fillWidth: true
                            height: 12
                            radius: 6
                            color: Theme.sunken
                            Rectangle {
                                height: parent.height
                                radius: 6
                                width: Math.max(12, parent.width * modelData.frac)
                                gradient: Gradient {
                                    orientation: Gradient.Horizontal
                                    GradientStop { position: 0; color: Theme.primary }
                                    GradientStop { position: 1; color: Theme.gold }
                                }
                                Behavior on width { NumberAnimation { duration: 400; easing.type: Easing.OutCubic } }
                            }
                        }
                        Txt { text: modelData.count; strong: true; Layout.preferredWidth: 40 }
                    }
                }
                Txt { visible: (home.s.distribution || []).length === 0; soft: true; text: "—" }
            }
            Item { height: 24 }
        }
    }
}
