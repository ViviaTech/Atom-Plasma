import QtQuick
import Atom
import Rice

// A size on the Theme page: a row of ticks lit up to the value (the accent's colours along it), the default a
// taller tick, the value big at the end. Left and right step it (keys, a pad), a click or a drag on the ticks sets
// it; it's applied (commit) once the hands rest (650 ms) or on release. It shows its own value while it moves.
Focusable {
    id: sl
    property real value: 1
    property real min: 0.6
    property real max: 2.0
    property real step: 0.05
    property real def: 1
    property string defLabel: "Standard"
    property var fmt: function (v) { return v.toFixed(2) + "×" }
    property bool freezesStudio: false
    signal commit(real v)
    slider: true
    readonly property bool atDefault: Math.abs(shown - def) <= step / 4
    act: rest.running ? "Apply" : (atDefault ? defLabel : "Reset")
    readonly property var lk: studio.look
    property real shown: value
    property bool moving: false
    property bool dragging: false
    onDraggingChanged: if (freezesStudio && studio && studio.setSliderDragging) studio.setSliderDragging(dragging)
    Component.onDestruction: if (freezesStudio && dragging && studio && studio.setSliderDragging) studio.setSliderDragging(false)
    onValueChanged: if (!moving && !dragging) shown = value
    readonly property int n: Math.max(1, Math.round((max - min) / step))
    readonly property int at: Math.max(0, Math.min(n, Math.round((shown - min) / step)))
    readonly property int defAt: Math.max(0, Math.min(n, Math.round((def - min) / step)))
    width: Math.min(studio.d(960), studio.mainWidth)
    readonly property bool narrow: width < studio.d(640)
    height: Math.min(studio.d(70), Math.max(44, studio.height * 0.095))
    function sd(px) { return px * sl.height / 70 }
    lensRadius: sd(18)
    function stepValue(k) { return Math.round((min + k * step) * 100) / 100 }
    function setStep(k, fromDrag) {
        k = Math.max(0, Math.min(n, k))
        const nextVal = stepValue(k)
        if (Math.abs(shown - nextVal) < step / 4) return
        moving = true
        shown = nextVal
        if (!fromDrag) rest.restart()
    }
    function resetToDefault() {
        rest.stop()
        const dVal = Math.round(Math.max(min, Math.min(max, def)) * 100) / 100
        shown = dVal
        moving = false
        if (Math.abs(dVal - value) > step / 4) commit(dVal)
    }
    onNudged: dx => setStep(at + dx, false)
    onActivated: {
        if (rest.running) { rest.stop(); done() }
        else if (!atDefault) resetToDefault()
    }
    // (applied only when it changed: a click on the tick it's at, or a release where it started, does nothing)
    function done() { moving = false; if (Math.abs(shown - value) > step / 4) commit(shown) }
    Timer { id: rest; interval: 650; onTriggered: if (!sl.dragging) sl.done() }
    Rectangle { anchors.fill: parent; radius: sl.sd(18); color: C.alpha(sl.lk.surfaceHigh, sl.hovered ? 0.62 : 0.4) }
    Row {
        id: ticks
        x: sl.sd(24)
        width: Math.max(sl.sd(120), sl.width - x - valueBox.width - sl.sd(24 + 26))
        height: parent.height
        spacing: Math.max(1, (width - (sl.n + 1) * sl.sd(3)) / Math.max(1, sl.n))
        Repeater {
            model: sl.n + 1
            Rectangle {
                required property int index
                anchors.verticalCenter: parent.verticalCenter
                readonly property bool now: index === sl.at
                width: Math.max(2, now ? sl.sd(5) : sl.sd(3))
                height: now ? sl.sd(38) : index === sl.defAt ? sl.sd(24) : sl.sd(14)
                radius: sl.sd(2)
                color: now ? sl.lk.fg : index <= sl.at ? C.mix(sl.lk.primary, sl.lk.secondary, index / Math.max(1, sl.n)) : C.alpha(sl.lk.fg, 0.26)
                Behavior on height { NumberAnimation { duration: Tokens.ms(200) } }
            }
        }
    }
    MouseArea {         // the ticks: a click or a drag sets it, applied strictly on release (never mid-drag)
        x: ticks.x - sl.sd(8); width: ticks.width + sl.sd(16); height: parent.height
        preventStealing: true
        cursorShape: Qt.PointingHandCursor
        function pick(mx) { sl.setStep(Math.round((mx - sl.sd(8)) / Math.max(1, ticks.width) * sl.n), true) }
        onPressed: m => { sl.dragging = true; rest.stop(); sl.studio.clicked(sl, true); pick(m.x) }
        onPositionChanged: m => { if (pressed) pick(m.x) }
        onReleased: { sl.dragging = false; rest.stop(); sl.done() }
        onCanceled: { sl.dragging = false; sl.moving = false; rest.stop(); sl.shown = sl.value }
    }
    Row {
        id: valueBox
        anchors.right: parent.right; anchors.rightMargin: sl.sd(24)
        anchors.verticalCenter: parent.verticalCenter
        spacing: sl.sd(sl.narrow ? 14 : 24)
        Text {
            anchors.verticalCenter: parent.verticalCenter
            width: sl.sd(sl.narrow ? 92 : 124)
            horizontalAlignment: Text.AlignRight
            text: sl.fmt(sl.shown)
            color: sl.lk.fg
            font.family: Tokens.font.display; font.weight: Font.DemiBold; font.pixelSize: sl.sd(sl.narrow ? 26 : 30); font.features: { "tnum": 1 }
        }
        Item {
            anchors.verticalCenter: parent.verticalCenter
            width: sl.sd(sl.narrow ? 72 : 136)
            height: sl.height
            Text {
                anchors.verticalCenter: parent.verticalCenter
                width: parent.width
                elide: Text.ElideRight
                text: sl.defLabel + "\n" + sl.fmt(sl.def)
                color: defMa.containsMouse && !sl.atDefault ? sl.lk.fg : sl.lk.fgDim
                lineHeight: 1.15
                font.family: Tokens.font.ui; font.pixelSize: sl.sd(14)
            }
            MouseArea {
                id: defMa
                anchors.fill: parent
                hoverEnabled: true
                cursorShape: sl.atDefault ? Qt.ArrowCursor : Qt.PointingHandCursor
                onClicked: { sl.studio.clicked(sl, true); if (!sl.atDefault) sl.resetToDefault() }
            }
        }
    }
}
