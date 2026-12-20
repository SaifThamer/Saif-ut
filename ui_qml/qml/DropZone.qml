import QtQuick
import QtQuick.Layouts

// منطقة سحب وإفلات (ملفات أو مجلد كامل) — الضغط عليها يفتح الاختيار
Rectangle {
    id: z
    property string title: "اسحب الكتب أو مجلداً كاملاً وأفلته هنا"
    property string hint: "PDF أو صور (JPG / PNG / TIFF) — تُقرأ على هذا الجهاز فقط"
    property bool compact: false          // شريط أفقي مختصر
    signal dropped(var urls)
    signal clicked()
    readonly property bool active: da.containsDrag || ma.containsMouse
    radius: 14
    color: da.containsDrag ? Theme.primarySoft : (ma.containsMouse ? Theme.surfaceAlt : Theme.surface)
    implicitHeight: compact ? 76 : 190
    Behavior on color { ColorAnimation { duration: 150 } }

    Canvas {                        // حدّ متقطع
        id: dash
        anchors.fill: parent
        property color c: z.active ? Theme.primary : Theme.borderStrong
        onCChanged: requestPaint()
        onWidthChanged: requestPaint()
        onHeightChanged: requestPaint()
        onPaint: {
            var ctx = getContext("2d")
            ctx.reset()
            ctx.strokeStyle = c
            ctx.lineWidth = 1.4
            ctx.setLineDash([7, 6])
            var r = 14, w = width - 2, h = height - 2
            ctx.beginPath()
            ctx.moveTo(1 + r, 1); ctx.lineTo(w - r, 1); ctx.arcTo(w, 1, w, 1 + r, r)
            ctx.lineTo(w, h - r); ctx.arcTo(w, h, w - r, h, r)
            ctx.lineTo(1 + r, h); ctx.arcTo(1, h, 1, h - r, r)
            ctx.lineTo(1, 1 + r); ctx.arcTo(1, 1, 1 + r, 1, r)
            ctx.stroke()
        }
    }
    RowLayout {                     // النمط المختصر
        visible: z.compact
        anchors.fill: parent
        anchors.leftMargin: 20
        anchors.rightMargin: 20
        spacing: 14
        Rectangle {
            width: 40; height: 40; radius: 12
            color: Theme.primarySoft
            Icon { anchors.centerIn: parent; name: "upload"; tint: Theme.primary; size: 20 }
        }
        ColumnLayout {
            spacing: 1
            Layout.fillWidth: true
            Txt { text: z.title; strong: true; size: 14; Layout.fillWidth: true }
            Txt { text: z.hint; soft: true; size: 12; Layout.fillWidth: true }
        }
    }
    ColumnLayout {
        visible: !z.compact
        anchors.centerIn: parent
        spacing: 10
        width: parent.width - 40
        Rectangle {
            Layout.alignment: Qt.AlignHCenter
            width: 56; height: 56; radius: 16
            color: Theme.primarySoft
            scale: z.active ? 1.08 : 1
            Behavior on scale { NumberAnimation { duration: 160; easing.type: Easing.OutBack } }
            Icon { anchors.centerIn: parent; name: "upload"; tint: Theme.primary; size: 26 }
        }
        Txt { Layout.alignment: Qt.AlignHCenter; text: z.title; strong: true; size: 15
              horizontalAlignment: Text.AlignHCenter; Layout.maximumWidth: parent.width }
        Txt { Layout.alignment: Qt.AlignHCenter; text: z.hint; soft: true; size: 12.5
              horizontalAlignment: Text.AlignHCenter; Layout.maximumWidth: parent.width }
    }
    MouseArea {
        id: ma
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onClicked: z.clicked()
    }
    DropArea {
        id: da
        anchors.fill: parent
        onDropped: (drop) => {
            var out = []
            for (var i = 0; i < drop.urls.length; i++) out.push(drop.urls[i].toString())
            drop.accept(Qt.CopyAction)
            z.dropped(out)
        }
    }
}
