import QtQuick
import QtQuick.Controls.Basic

// قائمة اختيار (غير قابلة للكتابة). model: [{key, text}] أو قائمة نصوص
ComboBox {
    id: c
    font.family: Theme.font
    font.pixelSize: 14
    hoverEnabled: true
    implicitHeight: 40
    leftPadding: 12
    rightPadding: 36
    delegate: ItemDelegate {
        id: d
        width: c.popup.width - 8
        x: 4
        height: 36
        highlighted: c.highlightedIndex === index
        contentItem: Text {
            text: c.textRole ? (Array.isArray(c.model) ? modelData[c.textRole] : model[c.textRole]) : modelData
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
    indicator: Icon {
        name: "chevron_down"
        tint: Theme.muted
        size: 16
        x: c.mirrored ? 14 : c.width - width - 14
        y: (c.height - height) / 2
    }
    contentItem: Text {
        leftPadding: c.mirrored ? 30 : 0
        text: c.displayText
        color: Theme.text
        font: c.font
        verticalAlignment: Text.AlignVCenter
        elide: Text.ElideRight
    }
    background: Rectangle {
        radius: 10
        color: Theme.input
        border.width: 1
        border.color: c.activeFocus ? Theme.focus : (c.hovered ? Theme.borderStrong : Theme.inputBorder)
    }
    popup: Popup {
        y: c.height + 4
        width: c.width
        implicitHeight: Math.min(contentItem.implicitHeight + 8, 320)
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
