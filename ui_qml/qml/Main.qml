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
            onNavigate: (key) => win.go(key)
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
