import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import QtQuick.Window

// نافذة مراجعة الكتاب: تظهر عند فتح كتاب وتختفي بعد حفظه (ثم يُفتح التالي تلقائياً)
Window {
    id: rw
    objectName: "reviewWindow"
    title: "مراجعة الكتاب — " + (Reader.summary.name || "")
    width: Math.min(1360, Screen.desktopAvailableWidth * 0.94)
    height: Math.min(900, Screen.desktopAvailableHeight * 0.92)
    minimumWidth: 1000
    minimumHeight: 640
    modality: Qt.ApplicationModal
    color: Theme.bg
    visible: false
    property int pageNo: 1
    property bool saving: false

    Connections {
        target: Reader
        function onFormLoaded(f) {
            form.setUnits(Reader.units)
            form.load(f)
            rw.pageNo = 1
            tabs.currentIndex = Reader.summary.sameFile ? 2 : 0
            if (!rw.visible) { rw.show(); rw.raise(); rw.requestActivate() }
        }
        function onReviewChanged() { if (!Reader.reviewOpen && rw.visible) rw.hide() }
        function onUnitsChanged() { if (Reader.reviewOpen) form.setUnits(Reader.units) }
        function onHighlightChanged() {
            if (Reader.highlight.page) { rw.pageNo = Reader.highlight.page; tabs.currentIndex = 0 }
        }
    }
    onClosing: (close) => { if (Reader.reviewOpen) Reader.closeReview() }

    function startSave() {
        var r = Reader.prepareSave(form.collect())
        if (r.error) { errBox.message = r.error; errBox.open(); return }
        rw.commit()                 // الضغط على «حفظ» هو تأكيد المستخدم بعد المراجعة
    }
    function commit() {
        var r = Reader.commitSave(form.collect())
        if (r.ok) {
            App.notify("ok", "تم الحفظ", r.message)
        } else {
            errBox.message = r.message; errBox.open()
        }
    }

    Item {
        anchors.fill: parent
        LayoutMirroring.enabled: true
        LayoutMirroring.childrenInherit: true

        ColumnLayout {
            anchors.fill: parent
            spacing: 0

            // ---- رأس النافذة
            Rectangle {
                Layout.fillWidth: true
                implicitHeight: 74
                color: Theme.sidebar                     // رأس رسمي كحلي بخط ذهبي
                Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 2; color: Theme.sidebarGold }
            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: 22
                anchors.rightMargin: 22
                spacing: 12
                Rectangle { width: 40; height: 40; radius: 8; color: Theme.sidebarGold
                            Icon { anchors.centerIn: parent; name: "file"; tint: Theme.onGold; size: 19 } }
                ColumnLayout {
                    spacing: 4
                    Layout.fillWidth: true
                    Txt { text: Reader.summary.name || ""; size: 16; strong: true; color: "#FFFFFF"; Layout.fillWidth: true }
                    Row {
                        spacing: 8
                        Pill { text: (Reader.summary.pages || 0) + " صفحة"; iconName: "file" }
                        Pill { text: Reader.summary.methods || ""; visible: text !== "" }
                        Pill { text: "ثقة OCR " + Reader.summary.ocr; visible: !!Reader.summary.ocr; tone: "info" }
                        Pill { text: Reader.summary.review ? Reader.summary.review + " حقل يحتاج مراجعة" : "لا ملاحظات على الحقول"
                               tone: Reader.summary.review ? "warn" : "ok"
                               iconName: Reader.summary.review ? "alert" : "check" }
                        Pill { text: "تشابه مع " + Reader.summary.duplicates + " سجل مؤرشف"; tone: "bad"
                               visible: (Reader.summary.duplicates || 0) > 0; iconName: "alert" }
                    }
                }
                Row {                              // تقدّم القائمة
                    spacing: 8
                    visible: (Reader.counts.total || 0) > 1
                    Txt { text: "المتبقي في القائمة"; color: Theme.sidebarText; size: 12.5; anchors.verticalCenter: parent.verticalCenter }
                    Pill { text: String(Reader.counts.pending || 0); tone: "primary"; anchors.verticalCenter: parent.verticalCenter }
                }
            }
            }

            RowLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                Layout.margins: 20
                spacing: 18

                // ---- الحقول
                Card {
                    Layout.fillHeight: true
                    Layout.fillWidth: true
                    Layout.preferredWidth: 6
                    pad: 0
                    ScrollView {
                        id: formScroll
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        contentWidth: availableWidth
                        contentHeight: form.implicitHeight + 44
                        clip: true
                        LetterForm {
                            id: form
                            width: formScroll.availableWidth - 44
                            x: 22
                            y: 22
                            status: Reader.fieldStatus
                            onSourceRequested: (key) => {
                                if (!Reader.showSource(key)) {
                                    var s = form.st(key)
                                    if (s.tip) { info.message = s.tip; info.open() }
                                }
                            }
                        }
                    }
                }

                // ---- الصفحة الأصلية والنص والملاحظات
                Card {
                    Layout.fillHeight: true
                    Layout.fillWidth: true
                    Layout.preferredWidth: 5
                    pad: 16
                    spacing: 10
                    TabBar {
                        id: tabs
                        Layout.fillWidth: true
                        padding: 4
                        spacing: 4
                        background: Rectangle { color: Theme.sunken; radius: 10 }
                        Repeater {
                            model: ["الصفحة الأصلية", "النص المقروء", "الملاحظات والتكرار"]
                            TabButton {
                                id: tb
                                text: modelData
                                font.family: Theme.font
                                font.pixelSize: 13
                                font.weight: tabs.currentIndex === index ? Font.Bold : Font.Normal
                                implicitHeight: 32
                                contentItem: Text { text: tb.text; font: tb.font; horizontalAlignment: Text.AlignHCenter
                                                    verticalAlignment: Text.AlignVCenter
                                                    color: tabs.currentIndex === index ? Theme.primary : Theme.muted }
                                background: Rectangle {
                                    radius: 8
                                    color: tabs.currentIndex === index ? Theme.surface : (tb.hovered ? Qt.rgba(1, 1, 1, Theme.dark ? 0.04 : 0.5) : "transparent")
                                    border.color: tabs.currentIndex === index ? Theme.border : "transparent"
                                }
                            }
                        }
                    }
                    StackLayout {
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        currentIndex: tabs.currentIndex

                        // صورة الصفحة مع تظليل سطر المصدر
                        ColumnLayout {
                            spacing: 8
                            RowLayout {
                                IconBtn { iconName: "chevron_right"; tip: "الصفحة السابقة"; enabled: rw.pageNo > 1
                                          onClicked: rw.pageNo-- }
                                Txt { text: "صفحة " + rw.pageNo + " من " + Reader.pageCount; soft: true }
                                IconBtn { iconName: "chevron_left"; tip: "الصفحة التالية"; enabled: rw.pageNo < Reader.pageCount
                                          onClicked: rw.pageNo++ }
                                Rectangle { width: 1; height: 22; color: Theme.border }
                                IconBtn { objectName: "rotateCcw"; iconName: "rotate_ccw"; enabled: !Reader.busy
                                          tip: "تدوير الصفحة عكس عقارب الساعة وإعادة القراءة"
                                          onClicked: Reader.rotatePage(rw.pageNo, -90) }
                                IconBtn { objectName: "rotateCw"; iconName: "rotate_cw"; enabled: !Reader.busy
                                          tip: "تدوير الصفحة مع عقارب الساعة وإعادة القراءة"
                                          onClicked: Reader.rotatePage(rw.pageNo, 90) }
                                Txt { visible: Reader.busy; text: Reader.progressText || "جارٍ إعادة القراءة…"
                                      color: Theme.primary; size: 12 }
                                Item { Layout.fillWidth: true }
                                Txt { text: "اضغط مؤشر الحقل لتظليل سطره"; soft: true; size: 12 }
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
                                    contentWidth: width
                                    contentHeight: pageImg.height
                                    clip: true
                                    ScrollBar.vertical: ScrollBar {}
                                    Image {
                                        id: pageImg
                                        width: flick.width
                                        height: implicitWidth > 0 ? width * implicitHeight / implicitWidth : 0
                                        fillMode: Image.PreserveAspectFit
                                        asynchronous: true
                                        cache: false
                                        source: Reader.docToken ? "image://page/" + Reader.docToken + "/" + rw.pageNo : ""
                                        LayoutMirroring.enabled: false
                                        Rectangle {
                                            readonly property var h: Reader.highlight
                                            visible: !!h.page && h.page === rw.pageNo
                                            x: (h.x || 0) * parent.width - 5
                                            y: (h.y || 0) * parent.height - 4
                                            width: (h.w || 0) * parent.width + 10
                                            height: (h.h || 0) * parent.height + 8
                                            radius: 4
                                            color: Qt.rgba(0.83, 0.66, 0.27, 0.22)
                                            border.color: Theme.gold
                                            border.width: 2.5
                                            onVisibleChanged: if (visible) flick.contentY = Math.max(0, Math.min(y - 120, flick.contentHeight - flick.height))
                                        }
                                    }
                                }
                            }
                        }

                        ScrollView {
                            clip: true
                            TextArea {
                                readOnly: true
                                text: Reader.docText
                                wrapMode: TextEdit.Wrap
                                font.family: Theme.font
                                font.pixelSize: 14
                                color: Theme.text
                                selectByMouse: true
                                background: Rectangle { radius: 12; color: Theme.sunken }
                                padding: 14
                            }
                        }

                        ListView {
                            clip: true
                            spacing: 8
                            model: Reader.details.length ? Reader.details : [{"kind": "ok", "text": "لا توجد ملاحظات."}]
                            delegate: Rectangle {
                                width: ListView.view.width
                                implicitHeight: dt.implicitHeight + 22
                                radius: 10
                                color: modelData.kind === "bad" ? Theme.badSoft : modelData.kind === "warn" ? Theme.warnSoft
                                     : modelData.kind === "ok" ? Theme.okSoft : Theme.infoSoft
                                Txt { id: dt; anchors.fill: parent; anchors.margins: 11; text: modelData.text
                                      wrapMode: Text.Wrap; elide: Text.ElideNone; size: 13 }
                            }
                        }
                    }
                }
            }

            // ---- الأزرار (شريط ثابت)
            Rectangle {
                Layout.fillWidth: true
                implicitHeight: 68
                color: Theme.surface
                Rectangle { anchors.top: parent.top; width: parent.width; height: 1; color: Theme.border }
                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: 22
                    anchors.rightMargin: 22
                    spacing: 10
                    Btn { objectName: "reviewSave"; kind: "primary"; text: "حفظ"; iconName: "check"
                          Layout.preferredWidth: 170; onClicked: rw.startSave() }
                    Btn { text: "تخطي هذا الكتاب"; iconName: "skip"; onClicked: Reader.skipCurrent() }
                    Item { Layout.fillWidth: true }
                    Btn { kind: "ghost"; text: "إغلاق دون حفظ"; iconName: "x"; onClicked: Reader.closeReview() }
                }
            }
        }

        Modal { id: errBox; title: "راجع الحقول"; tone: "warn"; iconName: "alert"; showReject: false }
        Modal { id: info; title: "تفاصيل الحقل"; iconName: "info"; showReject: false }
    }
}
