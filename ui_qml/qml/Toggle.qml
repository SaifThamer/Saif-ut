import QtQuick
import QtQuick.Controls.Basic

// مفتاح تشغيل/إيقاف مع نص
Switch {
    id: s
    font.family: Theme.font
    font.pixelSize: 14
    hoverEnabled: true
    indicator: Rectangle {
        implicitWidth: 40
        implicitHeight: 22
        x: s.mirrored ? s.width - width - s.rightPadding : s.leftPadding
        y: (s.height - height) / 2
        radius: 11
        color: s.checked ? Theme.primary : Theme.borderStrong
        Behavior on color { ColorAnimation { duration: 140 } }
        Rectangle {
            width: 16
            height: 16
            radius: 8
            y: 3
            x: (s.checked !== s.mirrored) ? parent.width - width - 3 : 3
            color: "#FFFFFF"
            Behavior on x { NumberAnimation { duration: 140; easing.type: Easing.OutCubic } }
        }
    }
    contentItem: Text {
        text: s.text
        font: s.font
        color: Theme.text
        wrapMode: Text.Wrap
        verticalAlignment: Text.AlignVCenter
        leftPadding: s.mirrored ? 0 : s.indicator.width + 10
        rightPadding: s.mirrored ? s.indicator.width + 10 : 0
    }
}
