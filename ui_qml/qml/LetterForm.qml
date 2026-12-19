import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

// نموذج الكتاب المشترك (القراءة الذكية + الإضافة اليدوية) بالترتيب المطلوب:
// وارد/صادر/متفرقة ← رقم الكتاب ← التاريخ ← الجهة (الوزارة ← الدائرة ← القسم ← الشعبة ← الوحدة)
// ← إلى ← عنوان الكتاب م/ ← الملاحظات
GridLayout {
    id: form
    property var units: ({})
    property var status: null            // حالة كل حقل (القراءة الذكية فقط)
    readonly property bool withStatus: status !== null
    signal sourceRequested(string key)
    columns: withStatus ? 3 : 2
    columnSpacing: 14
    rowSpacing: 14

    readonly property var levelDefs: [
        {"key": "ministry", "title": "الوزارة"}, {"key": "directorate", "title": "الدائرة"},
        {"key": "section", "title": "القسم"}, {"key": "division", "title": "الشعبة"},
        {"key": "unit", "title": "الوحدة"}]
    readonly property var senderLabels: ({"incoming": "الجهة الوارد منها الكتاب", "outgoing": "الجهة المُصدِرة",
                                          "misc": "الجهة", "": "الجهة الوارد منها الكتاب"})

    function st(key) { return status && status[key] ? status[key] : ({"kind": "empty", "tip": ""}) }

    function load(f) {
        f = f || {}
        direction.value = f.direction || ""
        number.text = f.number || ""
        date.text = f.date || ""
        dateNote.text = f.dateNote || ""
        var lv = f.levels || {}
        for (var i = 0; i < levelRepeater.count; i++) {
            var box = levelRepeater.itemAt(i).box
            box.setValue(lv[levelDefs[i].key] || "")
        }
        recipient.text = f.recipient || ""
        subject.text = f.subject || ""
        notes.text = f.notes || ""
    }
    function collect() {
        var lv = {}
        for (var i = 0; i < levelRepeater.count; i++)
            lv[levelDefs[i].key] = levelRepeater.itemAt(i).box.editText
        return {"direction": direction.value, "number": number.text, "date": date.text,
                "dateNote": dateNote.text, "levels": lv, "recipient": recipient.text,
                "subject": subject.text, "notes": notes.text}
    }
    function setUnits(u) {                // يحافظ على القيم الحالية عند تحديث القوائم
        var cur = collect()
        units = u
        load(cur)
    }

    component FLabel: Txt {
        strong: true
        color: Theme.textSoft
        size: 13.5
        Layout.preferredWidth: 150
        Layout.alignment: Qt.AlignTop
        Layout.topMargin: 11
        wrapMode: Text.Wrap
        elide: Text.ElideNone
    }
    component FDot: StatusDot {
        property string key: ""
        visible: form.withStatus
        Layout.alignment: Qt.AlignTop
        Layout.topMargin: 7
        status: form.st(key)
        onActivated: form.sourceRequested(key)
    }

    // 1) الاتجاه
    FLabel { text: "وارد / صادر / متفرقة" }
    Segmented { id: direction; Layout.fillWidth: false }
    FDot { key: "direction" }

    // 2) الرقم
    FLabel { text: "رقم / عدد الكتاب" }
    ColumnLayout {
        Layout.fillWidth: true
        spacing: 6
        Field { id: number; Layout.fillWidth: true; placeholderText: "كما ورد في الكتاب" }
        Btn {
            readonly property string sug: form.st("document_number").suggestion || ""
            visible: sug !== "" && number.text !== sug
            kind: "ghost"; compact: true; iconName: "check"
            text: "اعتماد: " + sug
            onClicked: number.text = sug
        }
    }
    FDot { key: "document_number" }

    // 3) التاريخ
    FLabel { text: "تاريخ الكتاب" }
    ColumnLayout {
        Layout.fillWidth: true
        spacing: 6
        DateField { id: date; Layout.fillWidth: true }
        Txt { id: dateNote; soft: true; size: 12.5; visible: text !== ""; Layout.fillWidth: true }
        Btn {
            readonly property string sug: form.st("document_date").suggestion || ""
            visible: sug !== ""
            kind: "ghost"; compact: true; iconName: "check"
            text: "اعتماد: " + sug
            onClicked: {
                var iso = form.st("document_date").suggestionIso || ""
                date.text = iso || sug
                dateNote.text = "كما ورد في الكتاب: " + sug
                visible = false
            }
        }
    }
    FDot { key: "document_date" }

    // 4) الجهة — قوائم منسدلة متسلسلة
    FLabel { text: form.senderLabels[direction.value] || form.senderLabels[""] }
    Rectangle {
        Layout.fillWidth: true
        implicitHeight: lvCol.implicitHeight + 24
        radius: 14
        color: Theme.surfaceAlt
        border.color: Theme.border
        ColumnLayout {
            id: lvCol
            anchors.fill: parent
            anchors.margins: 12
            spacing: 8
            Repeater {
                id: levelRepeater
                model: form.levelDefs
                RowLayout {
                    property alias box: lb
                    spacing: 10
                    Rectangle {
                        width: 22; height: 22; radius: 11
                        color: lb.editText ? Theme.primary : Theme.sunken
                        border.color: lb.editText ? Theme.primary : Theme.borderStrong
                        Txt { anchors.centerIn: parent; text: index + 1; size: 11; strong: true
                              color: lb.editText ? Theme.onPrimary : Theme.muted }
                    }
                    Txt { text: modelData.title; soft: true; size: 13; Layout.preferredWidth: 58 }
                    LevelBox {
                        id: lb
                        objectName: "level_" + modelData.key
                        Layout.fillWidth: true
                        names: form.units[modelData.key] || []
                        placeholder: "اختر أو اكتب " + modelData.title
                        onCommitted: (text) => App.addUnit(modelData.key, text)
                    }
                }
            }
        }
    }
    FDot { key: "sender" }

    // 5) إلى
    FLabel { text: "إلى" }
    Field { id: recipient; Layout.fillWidth: true; placeholderText: "الجهة المرسَل إليها" }
    FDot { key: "recipient" }

    // 6) العنوان
    FLabel { text: "عنوان الكتاب م/" }
    Field { id: subject; Layout.fillWidth: true; placeholderText: "م/ …" }
    FDot { key: "subject" }

    // 7) الملاحظات
    FLabel { text: "الملاحظات" }
    Area { id: notes; Layout.fillWidth: true; placeholderText: "ملاحظاتك على الكتاب (اختياري)" }
    Item { visible: form.withStatus; width: 30 }
}
