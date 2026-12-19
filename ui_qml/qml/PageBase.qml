import QtQuick

// أساس الصفحات: تُعرض الصفحة النشطة فقط، وتدخل بحركة ناعمة (ظهور + انزلاق خفيف)
Item {
    id: pb
    property bool active: false
    visible: active
    onActiveChanged: if (active) enter.restart()
    transform: Translate { id: shift }
    ParallelAnimation {
        id: enter
        NumberAnimation { target: pb; property: "opacity"; from: 0; to: 1; duration: 220; easing.type: Easing.OutCubic }
        NumberAnimation { target: shift; property: "y"; from: 14; to: 0; duration: 260; easing.type: Easing.OutCubic }
    }
}
