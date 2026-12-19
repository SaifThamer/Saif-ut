import QtQuick
import QtQuick.Controls.Basic

ToolTip {
    id: t
    delay: 350
    padding: 10
    contentItem: Text {
        text: t.text
        color: Theme.dark ? "#0B1220" : "#FFFFFF"
        font.family: Theme.font
        font.pixelSize: 13
        wrapMode: Text.Wrap
        lineHeight: 1.25
    }
    background: Rectangle {
        radius: 8
        color: Theme.dark ? "#E7ECF5" : "#152238"
    }
    width: Math.min(implicitWidth, 380)
}
