// One focus lens for everything (keys, game controller, pointer): a rounded 2.5px ring in Skin.lens with a soft
// Skin.primary glow, moved by the Rice Selector's style (Prefs.selectorStyle: the launcher's too), clipped to the
// main/rail bands when scrolling. It follows its item every frame while the window is active (scrolls, layouts).
import QtQuick
import Atom
import AtomSkin 1.0
import Rice
import "Nav.js" as Nav

Item {
    id: lensRoot

    required property Item hostRoot
    property var focusTarget: null      // FocusMark or KDE KCM Item
    property bool active: true
    property bool instant: false
    property real topClip: 84
    property real bottomClip: 64
    property Item scrollClipItem: null

    enabled: false
    z: 60

    readonly property Item trackedItem: {
        if (!focusTarget) return null
        if (focusTarget.isFocusMark)
            return focusTarget.lensTarget || focusTarget
        if (focusTarget.atomLensTarget)
            return focusTarget.atomLensTarget
        return focusTarget
    }
    readonly property string trackedZone: {
        if (!focusTarget) return ""
        return focusTarget.isFocusMark ? focusTarget.zone : "main"
    }
    readonly property bool clipToBand: trackedZone === "main" || trackedZone === "rail"

    property bool initialized: false
    property real visRatio: 0
    Selector { id: sel; style: Prefs.selectorStyle }

    function sync(snapNow) {
        const it = trackedItem
        if (!it || !hostRoot || !Nav.isItemShowing(it, hostRoot)) {
            visRatio = 0
            return
        }
        const b = Nav.boxIn(it, hostRoot)
        if (!b || b.w <= 1 || b.h <= 1) {
            visRatio = 0
            return
        }
        const g = 5
        const baseRad = Nav.lensRadiusOf(focusTarget, it)
        const nx = b.x - g
        const ny = b.y - g
        const nw = b.w + 2 * g
        const nh = b.h + 2 * g
        const nr = Math.min(baseRad + g, nh / 2)

        let ratio = 1
        if (clipToBand) {
            const bandTop = topClip
            const bandBottom = hostRoot.height - bottomClip
            const overlap = Math.max(0, Math.min(b.edgeBottom, bandBottom) - Math.max(b.edgeTop, bandTop))
            ratio = overlap / Math.max(1, b.h)
        }
        visRatio = ratio

        sel.place({ x: nx, y: ny, w: nw, h: nh, radius: nr }, (!initialized || snapNow || instant) ? "jump" : "key", it, 0, true)
        initialized = true
    }

    onFocusTargetChanged: sync(false)
    onActiveChanged: if (active) sync(false)

    // Track moving items (scrolling, resizing, layout changes) cleanly while window is active
    FrameAnimation {
        running: lensRoot.active && lensRoot.trackedItem !== null
        onTriggered: lensRoot.sync(false)
    }

    Item {
        id: clipBand
        anchors {
            left: parent.left
            right: parent.right
            top: parent.top
            bottom: parent.bottom
            topMargin: lensRoot.clipToBand ? lensRoot.topClip : 0
            bottomMargin: lensRoot.clipToBand ? lensRoot.bottomClip : 0
        }
        clip: lensRoot.clipToBand

        Item {
            id: ringHolder
            y: -clipBand.anchors.topMargin
            width: lensRoot.width
            height: lensRoot.height
            opacity: (lensRoot.active && lensRoot.initialized && lensRoot.visRatio > 0.3) ? 1.0 : 0.0

            Behavior on opacity {
                NumberAnimation { duration: 180; easing.type: Easing.OutCubic }
            }

            SelectorLayer {
                selector: sel
                anchors.fill: parent
                part: "both"
                glow: C.alpha(Skin.primary ?? "#7aa2f7", Skin.light ? 0.28 : 0.38)
                blur: 22
                spread: 2
                ink: Skin.lens ?? "#e6e8f0"
                line: 2.5
                hairline: C.alpha(Skin.ink ?? "#ffffff", 0.12)
            }
        }
    }
}
