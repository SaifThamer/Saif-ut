import QtQuick
import QtQuick.Controls.Basic

// حقل نص متعدد الأسطر داخل إطار بنفس شكل الحقول
ScrollView {
    id: sv
    property alias text: ta.text
    property alias placeholderText: ta.placeholderText
    property alias area: ta
    implicitHeight: 92
    clip: true
    background: Rectangle {
        radius: 11
        color: Theme.input
        border.width: ta.activeFocus ? 2 : 1
        border.color: ta.activeFocus ? Theme.focus : (sv.hovered ? Theme.borderStrong : Theme.inputBorder)
    }
    TextArea {
        id: ta
        font.family: Theme.font
        font.pixelSize: 14
        color: Theme.text
        placeholderTextColor: Theme.muted
        selectionColor: Theme.selection
        selectedTextColor: Theme.text
        selectByMouse: true
        wrapMode: TextEdit.Wrap
        padding: 12
        background: null
    }
}
