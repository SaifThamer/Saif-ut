import QtQuick
import QtQuick.Controls.Basic

// حقل نص متعدد الأسطر داخل إطار بنفس شكل الحقول
ScrollView {
    id: sv
    property alias text: ta.text
    property alias placeholderText: ta.placeholderText
    property alias area: ta
    implicitHeight: 84
    clip: true
    background: Rectangle {
        radius: 10
        color: Theme.input
        border.width: 1
        border.color: ta.activeFocus ? Theme.focus : (sv.hovered ? Theme.borderStrong : Theme.inputBorder)
    }
    TextArea {
        id: ta
        font.family: Theme.font
        font.pixelSize: 14
        color: Theme.text
        placeholderTextColor: Theme.empty
        selectionColor: Theme.selection
        selectedTextColor: Theme.text
        selectByMouse: true
        wrapMode: TextEdit.Wrap
        padding: 11
        background: null
    }
}
