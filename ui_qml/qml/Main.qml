import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import QtQuick.Window

ApplicationWindow {
    id: win
    objectName: "mainWindow"
    title: "نظام أرشفة الكتب الرسمية"
    width: 1380
    height: 860
    minimumWidth: 1120
    minimumHeight: 700
    visible: true
    color: Theme.bg
    font.family: Theme.font
    LayoutMirroring.enabled: true
    LayoutMirroring.childrenInherit: true

    property string page: "home"
    readonly property var pages: ["home", "reader", "add", "archive", "backup", "settings"]
    readonly property var titles: ({
        "home": ["الرئيسية", ""],
        "reader": ["القراءة الذكية للكتب", "اختر الكتب أو مجلداً؛ يُفتح كل كتاب للمراجعة بحقول مملوءة تلقائياً"],
        "add": ["إضافة كتاب يدوياً", "أدخل بيانات الكتاب وأرفق ملفه إن وُجد"],
        "archive": ["الأرشيف والبحث", "ابحث في الكتب المحفوظة واعرضها واطبعها وشاركها"],
        "backup": ["النسخ الاحتياطي", "احفظ نسخة من قاعدة بيانات الأرشيف أو استعدها في أي وقت"],
        "settings": ["الإعدادات", "محرك القراءة والجهات والمظهر"]})

    function go(key) {
        if (key === "add" && page !== "add" && Editor.editingId < 0) addPage.reset()
        page = key
        if (key === "archive") Archive.refresh()
        if (key === "reader") Reader.refreshEngine()
        if (key === "settings") Settings.reload()
    }

    Shortcut { sequence: "Ctrl+O"; onActivated: { win.go("reader"); Reader.chooseFiles() } }
    Shortcut { sequence: "Ctrl+F"; onActivated: { win.go("archive"); archivePage.focusSearch() } }

    Connections {
        target: App
        function onNotify(kind, title, text) { toasts.show(kind, title, text) }
        function onNavigateRequested(key) { win.go(key) }
    }
    Connections {
        target: Archive
        function onEditRequested(id) { win.page = "add" }
    }

    RowLayout {
        anchors.fill: parent
        spacing: 0
        Sidebar {
            id: sidebar
            Layout.fillHeight: true
            current: win.page
            pending: Reader.counts.pending || 0
            onNavigate: (key) => win.go(key)
        }
        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 0

            // ---- الشريط العلوي: عنوان الصفحة + بحث سريع في الأرشيف
            Rectangle {
                Layout.fillWidth: true
                implicitHeight: 78
                color: Theme.surface
                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: 32
                    anchors.rightMargin: 32
                    spacing: 16
                    ColumnLayout {
                        spacing: -4
                        Layout.fillWidth: true
                        Layout.alignment: Qt.AlignVCenter
                        Layout.fillHeight: false
                        Txt { objectName: "pageTitle"; size: 27; strong: true; display: true; Layout.fillWidth: true
                              text: win.page === "home" ? (Dashboard.stats.greeting || "مرحباً") : win.titles[win.page][0] }
                        Txt { soft: true; size: 12.5; Layout.fillWidth: true
                              text: win.page === "home" ? ("اليوم " + (Dashboard.stats.today || "")) : win.titles[win.page][1] }
                    }
                    Rectangle {                    // بحث سريع ← الأرشيف
                        visible: win.page !== "archive"
                        Layout.preferredWidth: 300
                        height: 40
                        radius: 8
                        color: qs.activeFocus ? Theme.surface : Theme.sunken
                        border.color: qs.activeFocus ? Theme.focus : Theme.border
                        RowLayout {
                            anchors.fill: parent
                            anchors.leftMargin: 12
                            anchors.rightMargin: 12
                            spacing: 8
                            Icon { name: "search"; tint: Theme.muted; size: 16 }
                            TextInput {
                                id: qs
                                objectName: "quickSearch"
                                Layout.fillWidth: true
                                color: Theme.text
                                font.family: Theme.font
                                font.pixelSize: 14
                                selectByMouse: true
                                clip: true
                                verticalAlignment: TextInput.AlignVCenter
                                onAccepted: {
                                    const q = text; text = ""
                                    win.go("archive"); archivePage.searchFor(q)
                                }
                                Txt { anchors.fill: parent; verticalAlignment: Text.AlignVCenter
                                      visible: qs.text === "" && !qs.activeFocus
                                      text: "ابحث في الأرشيف…"; color: Theme.empty; size: 13.5 }
                            }
                            Rectangle {
                                width: kb.implicitWidth + 10; height: 20; radius: 5
                                color: Theme.sunken
                                Txt { id: kb; anchors.centerIn: parent; text: "Ctrl+F"; size: 10.5; soft: true }
                            }
                        }
                    }
                }
                Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: Theme.border }
                Rectangle {                        // لمسة ذهبية تحت العنوان
                    anchors.bottom: parent.bottom
                    anchors.right: parent.right
                    anchors.rightMargin: 32
                    LayoutMirroring.enabled: false
                    width: 56; height: 2; color: Theme.goldBright
                }
            }

            Item {
                id: content
                Layout.fillWidth: true
                Layout.fillHeight: true
                HomePage { id: homePage; anchors.fill: parent; active: win.page === "home"
                           onNavigate: (key) => win.go(key) }
                ReaderPage { id: readerPage; anchors.fill: parent; active: win.page === "reader" }
                AddPage { id: addPage; anchors.fill: parent; active: win.page === "add"
                          onDone: win.go("archive") }
                ArchivePage { id: archivePage; anchors.fill: parent; active: win.page === "archive" }
                BackupPage { anchors.fill: parent; active: win.page === "backup" }
                SettingsPage { anchors.fill: parent; active: win.page === "settings" }
            }
        }
    }

    ReviewWindow { id: reviewWindow; transientParent: win }
    ViewerWindow { id: viewerWindow; transientParent: win }

    Toasts {
        id: toasts
        z: 100
        anchors.bottom: parent.bottom
        anchors.left: parent.left
        anchors.margins: 24
        LayoutMirroring.enabled: false
    }
}
