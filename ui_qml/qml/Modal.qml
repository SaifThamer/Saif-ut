import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

// نافذة حوار داخلية بخلفية معتمة: عنوان + محتوى + أزرار
Popup {
    id: m
    property string title: ""
    property string message: ""
    property string iconName: "info"
    property string tone: "info"
    property string acceptText: "موافق"
    property string rejectText: "إلغاء"
    property string acceptKind: "primary"
    property bool acceptEnabled: true
    property bool showReject: true
    default property alias extra: slot.data
    signal accepted()
    signal rejected()
    modal: true
    focus: true
    anchors.centerIn: Overlay.overlay
    width: Math.min(520, (parent ? parent.width : 600) - 48)
    padding: 24
    closePolicy: Popup.CloseOnEscape
    onClosed: if (!_acc) rejected()
    property bool _acc: false
    onAboutToShow: _acc = false
    function accept() { _acc = true; close(); accepted() }

    Overlay.modal: Rectangle { color: Qt.rgba(0.06, 0.09, 0.16, Theme.dark ? 0.6 : 0.36) }
    enter: Transition {
        NumberAnimation { property: "opacity"; from: 0; to: 1; duration: 160 }
        NumberAnimation { property: "scale"; from: 0.96; to: 1; duration: 180; easing.type: Easing.OutCubic }
    }
    exit: Transition { NumberAnimation { property: "opacity"; to: 0; duration: 120 } }
    background: Rectangle {
        radius: 10; color: Theme.surface; border.color: Theme.border
        Rectangle { z: -1; anchors.fill: parent; anchors.topMargin: 8; anchors.bottomMargin: -14
                    radius: 20; color: Theme.shadow; opacity: Theme.dark ? 0.5 : 0.12 }
    }
    contentItem: ColumnLayout {
        LayoutMirroring.enabled: true
        LayoutMirroring.childrenInherit: true
        spacing: 16
        RowLayout {
            spacing: 14
            Rectangle {
                width: 40; height: 40; radius: 12
                color: m.tone === "bad" ? Theme.badSoft : m.tone === "warn" ? Theme.warnSoft
                     : m.tone === "ok" ? Theme.okSoft : Theme.primarySoft
                Icon { anchors.centerIn: parent; name: m.iconName; size: 20
                       tint: m.tone === "bad" ? Theme.bad : m.tone === "warn" ? Theme.warn
                           : m.tone === "ok" ? Theme.ok : Theme.primary }
            }
            Txt { text: m.title; size: 20; strong: true; display: true; Layout.fillWidth: true; wrapMode: Text.Wrap }
        }
        Txt { text: m.message; visible: m.message !== ""; wrapMode: Text.Wrap; elide: Text.ElideNone
              color: Theme.textSoft; Layout.fillWidth: true; lineHeight: 1.3 }
        ColumnLayout { id: slot; Layout.fillWidth: true; spacing: 10 }
        RowLayout {
            Layout.topMargin: 6
            spacing: 10
            Item { Layout.fillWidth: true }
            Btn { visible: m.showReject; text: m.rejectText; onClicked: m.close() }
            Btn { text: m.acceptText; kind: m.acceptKind; enabled: m.acceptEnabled; onClicked: m.accept() }
        }
    }
}
