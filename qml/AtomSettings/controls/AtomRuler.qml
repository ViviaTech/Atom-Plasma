// Atom tick ruler (height 62, max-width 760, radius 16): ticks every 21px, bright mark bar,
// large tabular value (24px wght 650), and muted two-line default/suggested label.
// Left/Right keys and pointer drag step smoothly. Matches settings-final.html .ruler.
import QtQuick
import AtomSkin 1.0

Item {
    id: ruler

    required property var nav
    property string fkey: ""
    property string zone: "main"
    property string tip: ""
    property string help: "Left and right change it."
    property real value: 50
    property real minValue: 0
    property real maxValue: 100
    property real step: 5
    property string unitSuffix: "%"
    property int decimals: 0
    property string defaultNote: ""         // e.g. "Suggested 125%" or "Usual 1700"
    property Item sectionItem: null

    signal adjusted(real nextValue)

    readonly property real normPos: {
        const span = maxValue - minValue
        if (span <= 0) return 0
        return Math.max(0, Math.min(1, (value - minValue) / span))
    }
    readonly property string formattedValue: Number(value).toFixed(decimals) + unitSuffix
    readonly property string formattedNote: String(defaultNote || "").replace(" ", "\n")

    implicitWidth: 760
    implicitHeight: 62

    function stepBy(delta) {
        const raw = value + step * delta
        const snapped = Math.round((raw - minValue) / step) * step + minValue
        const clamped = Number(Math.max(minValue, Math.min(maxValue, snapped)).toFixed(4))
        if (clamped !== value)
            adjusted(clamped)
    }

    function setFromMouseX(mx) {
        const localX = mx - tickArea.x
        const frac = Math.max(0, Math.min(1, localX / Math.max(1, tickArea.width)))
        const raw = minValue + frac * (maxValue - minValue)
        const snapped = Math.round((raw - minValue) / step) * step + minValue
        const clamped = Number(Math.max(minValue, Math.min(maxValue, snapped)).toFixed(4))
        if (clamped !== value)
            adjusted(clamped)
    }

    Rectangle {
        anchors.fill: parent
        radius: 16
        color: (dragArea.containsMouse || dragArea.pressed)
            ? (Skin.glass2 ?? Qt.rgba(1, 1, 1, 0.11))
            : (Skin.glass ?? Qt.rgba(1, 1, 1, 0.07))
        border.width: 1
        border.color: Skin.rim ?? Qt.rgba(1, 1, 1, 0.11)

        Behavior on color { ColorAnimation { duration: 140 } }
    }

    Item {
        id: tickArea
        anchors {
            left: parent.left
            leftMargin: 22
            right: valText.left
            rightMargin: 22
            verticalCenter: parent.verticalCenter
        }
        height: 22

        Canvas {
            id: ticksCanvas
            anchors.fill: parent
            readonly property real p: ruler.normPos
            readonly property color inkCol: Skin.ink ?? "#e6e8f0"
            onPChanged: requestPaint()
            onInkColChanged: requestPaint()
            onWidthChanged: requestPaint()
            onPaint: {
                const ctx = getContext("2d")
                ctx.clearRect(0, 0, width, height)
                if (width <= 2) return
                const c = Qt.lighter(inkCol, 1)
                const activeX = p * width
                for (let x = 0; x <= width + 0.5; x += 21) {
                    const lit = x <= activeX + 0.5
                    ctx.fillStyle = Qt.rgba(c.r, c.g, c.b, lit ? 0.94 : 0.32)
                    ctx.fillRect(Math.round(x), 4, 1.5, height - 8)
                }
            }
        }

        Rectangle {
            id: markBar
            width: 3
            height: 28
            radius: 1.5
            y: -3
            x: ruler.normPos * tickArea.width - 1.5
            color: Skin.ink ?? "#e6e8f0"

            Behavior on x {
                enabled: !dragArea.pressed
                NumberAnimation { duration: 160; easing.type: Easing.OutCubic }
            }
        }
    }

    Text {
        id: valText
        anchors {
            right: noteText.visible ? noteText.left : parent.right
            rightMargin: noteText.visible ? 18 : 22
            verticalCenter: parent.verticalCenter
        }
        width: Math.max(86, implicitWidth)
        horizontalAlignment: Text.AlignRight
        text: ruler.formattedValue
        color: Skin.ink ?? "#e6e8f0"
        font.family: Skin.uiFont || "Inter"
        font.pixelSize: 24
        font.weight: Font.DemiBold
        font.features: ({ "tnum": 1 })
    }

    Text {
        id: noteText
        visible: ruler.defaultNote.length > 0
        anchors {
            right: parent.right
            rightMargin: 22
            verticalCenter: parent.verticalCenter
        }
        width: 64
        text: ruler.formattedNote
        color: Skin.ink2 ?? "#a9b1d6"
        font.family: Skin.uiFont || "Inter"
        font.pixelSize: 12
        lineHeight: 1.25
        wrapMode: Text.WordWrap
    }

    FocusMark {
        id: fm
        anchors.fill: parent
        nav: ruler.nav
        fkey: ruler.fkey
        zone: ruler.zone
        actionKind: "ruler"
        tip: ruler.tip
        help: ruler.help
        lensRadius: 16
        interactiveMouse: false
        sectionItem: ruler.sectionItem
        onNudged: delta => ruler.stepBy(delta)
        onActivated: {
            if (ruler.nav && typeof ruler.nav.showToast === "function")
                ruler.nav.showToast("Left and right change it", "swap_horiz")
        }
    }

    MouseArea {
        id: dragArea
        anchors.fill: parent
        hoverEnabled: true
        preventStealing: true
        cursorShape: Qt.PointingHandCursor
        function setScrollLock(locked) {
            if (ruler.nav && "scrollLocked" in ruler.nav)
                ruler.nav.scrollLocked = locked
        }
        Component.onDestruction: setScrollLock(false)
        onPositionChanged: mouse => {
            if (pressed) {
                ruler.setFromMouseX(mouse.x)
            } else if (ruler.nav && typeof ruler.nav.pointerMovedOn === "function") {
                const pt = dragArea.mapToItem(ruler.nav.winContent, mouse.x, mouse.y)
                ruler.nav.pointerMovedOn(fm, pt.x, pt.y)
            }
        }
        onPressed: mouse => {
            setScrollLock(true)
            if (ruler.nav && typeof ruler.nav.stopMainScrollSpring === "function")
                ruler.nav.stopMainScrollSpring()
            if (ruler.nav && typeof ruler.nav.setFocusMark === "function") {
                ruler.nav.setInput("pointer")
                ruler.nav.setFocusMark(fm, { scroll: false, quiet: true })
            }
            ruler.setFromMouseX(mouse.x)
        }
        onReleased: setScrollLock(false)
        onCanceled: setScrollLock(false)
    }
}
