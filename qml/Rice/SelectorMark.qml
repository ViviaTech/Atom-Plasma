import QtQuick
import QtQuick.Effects

// The selector's look unless its style brings its own (Motion.qml: `mark: Qt.resolvedUrl("Mark.qml")`): Atom's ring,
// a fine line in the layer's ink, and a soft glow round it. A style's own look gets the same two properties.
//   mark   the motion's mark: x, y, w, h, radius, opacity (all live)
//   look   the SelectorLayer drawing it: part (glow | ring | both), ink, line, glow, blur, spread, hairline
Item {
    id: mk
    property var mark: null
    property Item look: null
    readonly property bool glowPart: !!look && look.part !== "ring"
    readonly property bool ringPart: !!look && look.part !== "glow"
    x: mark ? mark.x : 0
    y: mark ? mark.y : 0
    width: mark ? Math.max(0, mark.w) : 0
    height: mark ? Math.max(0, mark.h) : 0
    opacity: mark ? mark.opacity : 0
    visible: opacity > 0.003 && width > 1 && height > 1
    readonly property real r: mark ? Math.max(0, Math.min(mark.radius, width / 2, height / 2)) : 0
    readonly property real line: look ? look.line : 0

    RectangularShadow {
        visible: mk.glowPart && mk.look.glow.a > 0
        anchors.fill: parent
        radius: mk.r
        blur: mk.look ? mk.look.blur : 0
        spread: mk.look ? mk.look.spread : 0
        color: mk.look ? mk.look.glow : "transparent"
    }
    Rectangle {
        visible: mk.ringPart
        anchors.fill: parent
        radius: mk.r
        color: "transparent"
        border.width: mk.line
        border.color: mk.look ? mk.look.ink : "transparent"
    }
    Rectangle {
        visible: mk.ringPart && !!mk.look && mk.look.hairline.a > 0
        anchors.fill: parent
        anchors.margins: mk.line
        radius: Math.max(0, mk.r - mk.line)
        color: "transparent"
        border.width: 1
        border.color: mk.look ? mk.look.hairline : "transparent"
    }
}
