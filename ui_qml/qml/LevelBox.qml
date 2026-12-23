import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Templates as T

// قائمة منسدلة قابلة للكتابة لمستوى من الهيكل التنظيمي (الوزارة/الدائرة/...)
ComboBox {
    id: c
    property string placeholder: ""
    property var names: []
    // اسم جديد كُتب يدوياً (عند Enter أو مغادرة الحقل) — يُضاف إلى القائمة المنسدلة ويُحفظ
    signal committed(string text)
    function commitText() {
        var t = (editText || "").trim()
        if (t.length && names.indexOf(t) < 0) committed(t)
    }
    editable: true
    model: names
    font.family: Theme.font
    font.pixelSize: 14
    hoverEnabled: true
    implicitHeight: 40
    selectTextByMouse: true
    function setValue(v) {
        editText = v || ""
        currentIndex = -1
        editText = v || ""
    }
    contentItem: T.TextField {
        leftPadding: c.mirrored ? 34 : 14
        rightPadding: c.mirrored ? 14 : 34
        text: c.editText
        enabled: c.editable
        autoScroll: true
        readOnly: c.down
        selectByMouse: true
        color: Theme.text
        selectionColor: Theme.selection
        selectedTextColor: Theme.text
        font: c.font
        verticalAlignment: Text.AlignVCenter
        onEditingFinished: c.commitText()
        Text {
            visible: !parent.text && !parent.activeFocus
            text: c.placeholder
            color: Theme.empty
            font: c.font
            anchors.fill: parent
            anchors.leftMargin: parent.leftPadding
            anchors.rightMargin: parent.rightPadding
            verticalAlignment: Text.AlignVCenter
        }
    }
    indicator: Icon {
        name: "chevron_down"
        tint: Theme.muted
        size: 16
        x: c.mirrored ? 12 : c.width - width - 12
        y: (c.height - height) / 2
    }
    background: Rectangle {
        radius: 10
        color: Theme.input
        border.width: 1
        border.color: c.activeFocus ? Theme.focus : (c.hovered ? Theme.borderStrong : Theme.inputBorder)
    }
    delegate: ItemDelegate {
        id: d
        width: c.popup.width - 8
        x: 4
        height: 36
        highlighted: c.highlightedIndex === index
        contentItem: Text {
            text: modelData
            color: Theme.text
            font.family: Theme.font
            font.pixelSize: 14
            verticalAlignment: Text.AlignVCenter
            elide: Text.ElideRight
        }
        background: Rectangle {
            radius: 8
            color: d.highlighted ? Theme.primarySoft : (d.hovered ? Theme.sunken : "transparent")
        }
    }
    popup: Popup {
        y: c.height + 4
        width: c.width
        implicitHeight: Math.min(contentItem.implicitHeight + 8, 300)
        padding: 4
        contentItem: ListView {
            clip: true
            implicitHeight: contentHeight
            model: c.popup.visible ? c.delegateModel : null
            currentIndex: c.highlightedIndex
        }
        background: Rectangle {
            radius: 12
            color: Theme.surface
            border.color: Theme.border
            Rectangle { z: -1; anchors.fill: parent; anchors.topMargin: 4; anchors.bottomMargin: -6
                        radius: 10; color: Theme.shadow; opacity: Theme.dark ? 0.5 : 0.08 }
        }
    }
}
