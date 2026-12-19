import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

// حقل تاريخ yyyy-mm-dd مع تقويم منبثق (يقبل الكتابة كما ورد في الكتاب أيضاً)
Field {
    id: df
    placeholderText: "yyyy-mm-dd"
    rightPadding: 44
    property date shown: new Date()

    function _parse() {
        var m = /^(\d{4})-(\d{1,2})-(\d{1,2})$/.exec(df.text.trim())
        return m ? new Date(+m[1], +m[2] - 1, +m[3]) : new Date()
    }
    function _pad(n) { return n < 10 ? "0" + n : "" + n }

    IconBtn {
        iconName: "calendar"
        size: 32
        tip: "اختيار من التقويم"
        anchors.verticalCenter: parent.verticalCenter
        anchors.right: parent.right
        anchors.rightMargin: 6
        LayoutMirroring.enabled: false
        onClicked: { df.shown = df._parse(); cal.open() }
    }

    Popup {
        id: cal
        y: df.height + 4
        x: 0
        width: 300
        padding: 12
        modal: false
        background: Rectangle { radius: 14; color: Theme.surface; border.color: Theme.border }
        contentItem: ColumnLayout {
            LayoutMirroring.enabled: true
            LayoutMirroring.childrenInherit: true
            spacing: 8
            RowLayout {
                IconBtn { iconName: "chevron_right"; size: 30
                    onClicked: df.shown = new Date(df.shown.getFullYear(), df.shown.getMonth() - 1, 1) }
                Txt {
                    Layout.fillWidth: true
                    horizontalAlignment: Text.AlignHCenter
                    strong: true
                    text: ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس",
                           "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"][df.shown.getMonth()] + " " + df.shown.getFullYear()
                }
                IconBtn { iconName: "chevron_left"; size: 30
                    onClicked: df.shown = new Date(df.shown.getFullYear(), df.shown.getMonth() + 1, 1) }
            }
            Grid {
                columns: 7
                spacing: 2
                Layout.alignment: Qt.AlignHCenter
                Repeater {
                    model: ["أحد", "إثن", "ثلا", "أرب", "خمي", "جمع", "سبت"]
                    Txt { width: 38; height: 24; text: modelData; size: 11; soft: true
                          horizontalAlignment: Text.AlignHCenter }
                }
                Repeater {
                    model: 42
                    Rectangle {
                        readonly property int first: new Date(df.shown.getFullYear(), df.shown.getMonth(), 1).getDay()
                        readonly property int days: new Date(df.shown.getFullYear(), df.shown.getMonth() + 1, 0).getDate()
                        readonly property int day: index - first + 1
                        readonly property bool valid: day >= 1 && day <= days
                        readonly property bool isSel: valid && df.text === df.shown.getFullYear() + "-" + df._pad(df.shown.getMonth() + 1) + "-" + df._pad(day)
                        width: 38
                        height: 32
                        radius: 8
                        color: isSel ? Theme.primary : (dm.containsMouse && valid ? Theme.primarySoft : "transparent")
                        Txt {
                            anchors.centerIn: parent
                            visible: parent.valid
                            text: parent.day
                            size: 13
                            color: parent.isSel ? Theme.onPrimary : Theme.text
                        }
                        MouseArea {
                            id: dm
                            anchors.fill: parent
                            hoverEnabled: true
                            enabled: parent.valid
                            cursorShape: Qt.PointingHandCursor
                            onClicked: {
                                df.text = df.shown.getFullYear() + "-" + df._pad(df.shown.getMonth() + 1) + "-" + df._pad(parent.day)
                                cal.close()
                            }
                        }
                    }
                }
            }
            Btn {
                Layout.alignment: Qt.AlignHCenter
                kind: "ghost"; compact: true; text: "اليوم"
                onClicked: { var d = new Date(); df.text = d.getFullYear() + "-" + df._pad(d.getMonth() + 1) + "-" + df._pad(d.getDate()); cal.close() }
            }
        }
    }
}
