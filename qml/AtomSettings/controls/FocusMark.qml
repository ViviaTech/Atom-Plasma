// Registers an Atom control with the window's unified spatial focus controller.
// Pointer hover only takes focus on real pointer motion (not when content scrolls beneath a still cursor).
import QtQuick

Item {
    id: mark

    required property var nav               // Main window focus controller
    property string fkey: ""
    property string zone: "main"            // "top" | "rail" | "main" | "footer" | "modal"
    property string actionKind: "opt"       // "group"|"page"|"home"|"search"|"opt"|"tog"|"ruler"|"sub"|"res"|"field"|"pill"|"none"
    property string tip: ""
    property string help: ""
    property bool chosen: false
    property string groupTag: ""
    property Item lensTarget: null
    property real lensRadius: 16
    property bool heroAct: false
    property Item sectionItem: null
    property var parentRowMark: null
    property bool interactiveMouse: true
    property bool focusEnabled: true

    readonly property bool isFocusMark: true
    readonly property bool isFocused: nav ? (nav.focusedTarget === mark) : false
    readonly property bool hovered: mouseLayer.containsMouse

    signal activated(string how)
    signal nudged(int delta)

    Component.onCompleted: if (nav && typeof nav.registerMark === "function") nav.registerMark(mark)
    Component.onDestruction: if (nav && typeof nav.unregisterMark === "function") nav.unregisterMark(mark)

    MouseArea {
        id: mouseLayer
        anchors.fill: parent
        enabled: mark.interactiveMouse && mark.focusEnabled
        hoverEnabled: true
        acceptedButtons: Qt.LeftButton
        cursorShape: mark.actionKind === "none" ? Qt.ArrowCursor : Qt.PointingHandCursor
        onPositionChanged: mouse => {
            if (mark.nav && typeof mark.nav.pointerMovedOn === "function") {
                const pt = mouseLayer.mapToItem(mark.nav.winContent, mouse.x, mouse.y)
                mark.nav.pointerMovedOn(mark, pt.x, pt.y)
            }
        }
        onClicked: {
            if (mark.nav && typeof mark.nav.pointerClicked === "function")
                mark.nav.pointerClicked(mark)
            else
                mark.activated("pointer")
        }
    }
}
