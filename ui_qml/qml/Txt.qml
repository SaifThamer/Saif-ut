import QtQuick

// نص بخط البرنامج وألوانه — size: حجم البكسل، strong: سميك
Text {
    property real size: 14
    property bool strong: false
    property bool soft: false
    property bool display: false             // خط النسخ الرسمي للعناوين
    color: soft ? Theme.muted : Theme.text
    font.family: display ? Theme.display : Theme.font
    font.pixelSize: Math.round(size)
    font.weight: strong ? Font.Bold : Font.Normal
    elide: Text.ElideRight
    horizontalAlignment: Text.AlignLeft      // يصبح يميناً مع اتجاه الواجهة (RTL)
    verticalAlignment: Text.AlignVCenter
}
