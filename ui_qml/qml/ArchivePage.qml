import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

PageBase {
    id: arc
    property int selectedId: -1
    property int pendingDelete: -1
    // الأعمدة: المفتاح، العنوان، العرض النسبي
    readonly property var cols: [
        {"key": "id", "title": "م", "w": 0.05}, {"key": "directionText", "title": "الاتجاه", "w": 0.08},
        {"key": "number", "title": "رقم الكتاب", "w": 0.11}, {"key": "date", "title": "تاريخ الكتاب", "w": 0.10},
        {"key": "sender", "title": "الجهة", "w": 0.20}, {"key": "recipient", "title": "إلى", "w": 0.12},
        {"key": "subject", "title": "عنوان الكتاب", "w": 0.20}, {"key": "notes", "title": "الملاحظات", "w": 0.14}]

    function focusSearch() { search.forceActiveFocus() }
    function params() {
        return {"keyword": search.text, "senderType": typeBox.currentIndex > 0 ? typeBox.currentText : "",
                "number": numberBox.text, "direction": dirBox.currentValue || "",
                "useDates": dates.checked, "dateFrom": from.text, "dateTo": to.text}
    }
    function run() { Archive.search(params()) }
    function reset() {
        search.text = ""; numberBox.text = ""; typeBox.currentIndex = 0; dirBox.currentIndex = 0
        dates.checked = false; run()
    }
    Timer { id: debounce; interval: 300; onTriggered: arc.run() }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 32
        anchors.topMargin: 26
        spacing: 18

        PageHeader {
            Layout.fillWidth: true
            title: "الأرشيف والبحث"
            subtitle: "ابحث في الجهة والموضوع والملاحظات ورقم الكتاب، وفي النص الكامل للكتب المقروءة."
        }

        Card {
            Layout.fillWidth: true
            pad: 18
            spacing: 12
            RowLayout {
                spacing: 12
                Field { id: search; objectName: "archiveSearch"; Layout.fillWidth: true; iconName: "search"
                        placeholderText: "ابحث… (يبدأ البحث أثناء الكتابة)"
                        onTextChanged: debounce.restart(); onAccepted: arc.run() }
                Select { id: dirBox; Layout.preferredWidth: 190; textRole: "text"; valueRole: "key"
                         model: [{"key": "", "text": "وارد وصادر ومتفرقة"}, {"key": "incoming", "text": "وارد"},
                                 {"key": "outgoing", "text": "صادر"}, {"key": "misc", "text": "متفرقة"}]
                         onActivated: arc.run() }
                Select { id: typeBox; Layout.preferredWidth: 180; model: ["كل أنواع الجهات"].concat(Archive.senderTypes)
                         onActivated: arc.run() }
                Field { id: numberBox; Layout.preferredWidth: 150; placeholderText: "رقم الكتاب"
                        onTextChanged: debounce.restart() }
            }
            RowLayout {
                spacing: 12
                Toggle { id: dates; text: "تحديد فترة التاريخ"; onToggled: arc.run() }
                Txt { text: "من"; soft: true; visible: dates.checked }
                DateField { id: from; visible: dates.checked; Layout.preferredWidth: 170
                            text: new Date().getFullYear() + "-01-01"; onTextChanged: if (dates.checked) debounce.restart() }
                Txt { text: "إلى"; soft: true; visible: dates.checked }
                DateField { id: to; visible: dates.checked; Layout.preferredWidth: 170
                            text: Qt.formatDate(new Date(), "yyyy-MM-dd"); onTextChanged: if (dates.checked) debounce.restart() }
                Item { Layout.fillWidth: true }
                Btn { compact: true; text: "إظهار الكل"; iconName: "refresh"; onClicked: arc.reset() }
            }
        }

        Card {
            Layout.fillWidth: true
            Layout.fillHeight: true
            pad: 0
            spacing: 0
            // رأس الجدول
            Rectangle {
                Layout.fillWidth: true
                height: 48
                color: Theme.surfaceAlt
                radius: 18
                Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 18; color: Theme.surfaceAlt }
                Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: Theme.border }
                Row {
                    anchors.fill: parent
                    anchors.leftMargin: 16
                    anchors.rightMargin: 16
                    Repeater {
                        model: arc.cols
                        Item {
                            width: (parent.width) * modelData.w
                            height: parent.height
                            Row {
                                anchors.verticalCenter: parent.verticalCenter
                                anchors.left: parent.left
                                spacing: 4
                                Txt { text: modelData.title; strong: true; size: 13; color: Theme.textSoft }
                                Icon { visible: Archive.sortKey === modelData.key; size: 14; tint: Theme.gold
                                       name: Archive.sortDesc ? "chevron_down" : "chevron_down"
                                       rotation: Archive.sortDesc ? 0 : 180
                                       anchors.verticalCenter: parent.verticalCenter }
                            }
                            MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor
                                        onClicked: Archive.sortBy(modelData.key) }
                        }
                    }
                }
            }
            ListView {
                id: table
                objectName: "archiveTable"
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                model: Archive.rows
                ScrollBar.vertical: ScrollBar {}
                delegate: Rectangle {
                    id: rowItem
                    readonly property var r: modelData
                    width: table.width
                    height: 52
                    color: arc.selectedId === r.id ? Theme.selection
                         : (hm.containsMouse ? Theme.rowHover : (index % 2 ? Theme.rowAlt : Theme.surface))
                    Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: Theme.border; opacity: 0.6 }
                    Row {
                        anchors.fill: parent
                        anchors.leftMargin: 16
                        anchors.rightMargin: 16
                        Repeater {
                            model: arc.cols
                            Item {
                                width: parent.width * modelData.w
                                height: parent.height
                                Pill {
                                    visible: modelData.key === "directionText" && rowItem.r.direction !== ""
                                    anchors.verticalCenter: parent.verticalCenter
                                    anchors.left: parent.left       // يميناً مع اتجاه الواجهة
                                    text: rowItem.r.directionText
                                    tone: rowItem.r.direction === "outgoing" ? "gold" : rowItem.r.direction === "misc" ? "neutral" : "primary"
                                }
                                Txt {
                                    visible: modelData.key !== "directionText"
                                    anchors.fill: parent
                                    anchors.rightMargin: 8
                                    text: String(rowItem.r[modelData.key] || "")
                                    size: 13.5
                                    strong: modelData.key === "subject"
                                    soft: modelData.key === "id" || modelData.key === "notes"
                                }
                            }
                        }
                    }
                    MouseArea {
                        id: hm
                        anchors.fill: parent
                        hoverEnabled: true
                        onClicked: arc.selectedId = rowItem.r.id
                        onDoubleClicked: { arc.selectedId = rowItem.r.id; Archive.viewLetter(rowItem.r.id) }
                    }
                    Tip { visible: hm.containsMouse && (rowItem.r.subject.length > 40 || rowItem.r.sender.length > 40)
                          text: rowItem.r.subject + "\n" + rowItem.r.sender }
                }
                ColumnLayout {
                    anchors.centerIn: parent
                    visible: table.count === 0
                    spacing: 8
                    Icon { Layout.alignment: Qt.AlignHCenter; name: "search"; tint: Theme.muted; size: 34 }
                    Txt { Layout.alignment: Qt.AlignHCenter; text: "لا توجد نتائج"; strong: true }
                }
            }
            Rectangle {
                Layout.fillWidth: true
                height: 58
                color: "transparent"
                Rectangle { anchors.top: parent.top; width: parent.width; height: 1; color: Theme.border }
                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: 16
                    anchors.rightMargin: 16
                    Txt { objectName: "resultCount"; text: "عدد النتائج: " + table.count; soft: true }
                    Item { Layout.fillWidth: true }
                    Btn { objectName: "archiveView"; compact: true; kind: "primary"; text: "عرض"; iconName: "eye"
                          enabled: arc.selectedId >= 0; onClicked: Archive.viewLetter(arc.selectedId) }
                    Btn { compact: true; text: "طباعة"; iconName: "printer"; enabled: arc.selectedId >= 0
                          onClicked: Archive.printLetter(arc.selectedId) }
                    Btn { compact: true; text: "تنزيل"; iconName: "download"; enabled: arc.selectedId >= 0
                          onClicked: Archive.downloadLetter(arc.selectedId) }
                    Btn { compact: true; text: "مشاركة"; iconName: "share"; enabled: arc.selectedId >= 0
                          onClicked: Archive.copyLetterFile(arc.selectedId) }
                    Rectangle { width: 1; height: 26; color: Theme.border }
                    Btn { compact: true; text: "تعديل المحدد"; iconName: "edit"; enabled: arc.selectedId >= 0
                          onClicked: Archive.edit(arc.selectedId) }
                    Btn { compact: true; kind: "danger"; text: "حذف المحدد"; iconName: "trash"; enabled: arc.selectedId >= 0
                          onClicked: { arc.pendingDelete = arc.selectedId; del.open() } }
                }
            }
        }
    }
    Modal {
        id: del
        title: "تأكيد الحذف"
        tone: "bad"
        iconName: "trash"
        message: "هل أنت متأكد من حذف الكتاب رقم " + arc.pendingDelete + "؟\nلا يمكن التراجع عن هذا الإجراء."
        acceptText: "حذف"
        onAccepted: { Archive.deleteLetter(arc.pendingDelete); arc.selectedId = -1 }
    }
}
