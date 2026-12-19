import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

PageBase {
    id: bp
    property string restorePath: ""
    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 32
        anchors.topMargin: 26
        spacing: 22
        PageHeader {
            Layout.fillWidth: true
            title: "النسخ الاحتياطي والاستعادة"
            subtitle: "احتفظ بنسخة احتياطية من الأرشيف بشكل دوري، ويمكنك استعادتها في أي وقت."
        }
        RowLayout {
            Layout.fillWidth: true
            spacing: 18
            Card {
                Layout.fillWidth: true
                Layout.alignment: Qt.AlignTop
                pad: 26
                Rectangle { width: 56; height: 56; radius: 16; color: Theme.primarySoft
                            Icon { anchors.centerIn: parent; name: "download"; tint: Theme.primary; size: 26 } }
                Txt { text: "إنشاء نسخة احتياطية"; size: 18; strong: true }
                Txt { text: "تُنسخ قاعدة بيانات الأرشيف كاملةً إلى ملف تختار مكانه (يُفضّل قرص خارجي)."
                      soft: true; wrapMode: Text.Wrap; elide: Text.ElideNone; Layout.fillWidth: true }
                RowLayout {
                    spacing: 10
                    Pill { text: "عدد الكتب: " + Backup.count; tone: "primary"; iconName: "archive" }
                }
                Txt { text: "ملف قاعدة البيانات: " + App.dbPath; soft: true; size: 12; wrapMode: Text.WrapAnywhere
                      elide: Text.ElideNone; Layout.fillWidth: true }
                Btn { kind: "primary"; text: "إنشاء نسخة احتياطية الآن"; iconName: "download"; onClicked: Backup.backupNow() }
            }
            Card {
                Layout.fillWidth: true
                Layout.alignment: Qt.AlignTop
                pad: 26
                Rectangle { width: 56; height: 56; radius: 16; color: Theme.badSoft
                            Icon { anchors.centerIn: parent; name: "restore"; tint: Theme.bad; size: 26 } }
                Txt { text: "استعادة من نسخة احتياطية"; size: 18; strong: true }
                Rectangle {
                    Layout.fillWidth: true
                    implicitHeight: w.implicitHeight + 20
                    radius: 10
                    color: Theme.badSoft
                    Txt { id: w; anchors.fill: parent; anchors.margins: 10; color: Theme.bad; size: 13
                          wrapMode: Text.Wrap; elide: Text.ElideNone
                          text: "الاستعادة تستبدل كامل بيانات الأرشيف الحالية بالبيانات الموجودة في الملف المختار." }
                }
                Btn { kind: "danger"; text: "استعادة من ملف…"; iconName: "restore"
                      onClicked: { var p = Backup.chooseRestoreFile(); if (p) { bp.restorePath = p; confirm.open() } } }
            }
        }
        Item { Layout.fillHeight: true }
    }
    Modal {
        id: confirm
        title: "تأكيد الاستعادة"
        tone: "bad"
        iconName: "alert"
        message: "سيتم استبدال جميع البيانات الحالية بالبيانات الموجودة في الملف المختار:\n" + bp.restorePath + "\nهل تريد المتابعة؟"
        acceptText: "استعادة"
        acceptKind: "primary"
        onAccepted: Backup.restore(bp.restorePath)
    }
}
