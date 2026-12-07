// One focus lens for everything (keys, game controller, pointer):
// rounded 2.5px ring in Skin.lens with soft Skin.primary glow, driven by 5 critically damped
// Rice Springs (x, y, w, h, r; stiffness 19), clipped to the main/rail bands when scrolling.
import QtQuick
import QtQuick.Effects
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
    property real tx: 0
    property real ty: 0
    property real tw: 0
    property real th: 0
    property real tr: 16

    Spring { id: sx; to: lensRoot.tx; stiffness: 19; enabled: !lensRoot.instant && lensRoot.initialized }
    Spring { id: sy; to: lensRoot.ty; stiffness: 19; enabled: !lensRoot.instant && lensRoot.initialized }
    Spring { id: sw; to: lensRoot.tw; stiffness: 19; enabled: !lensRoot.instant && lensRoot.initialized }
    Spring { id: sh; to: lensRoot.th; stiffness: 19; enabled: !lensRoot.instant && lensRoot.initialized }
    Spring { id: sr; to: lensRoot.tr; stiffness: 19; enabled: !lensRoot.instant && lensRoot.initialized }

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

        tx = nx
        ty = ny
        tw = nw
        th = nh
        tr = nr

        if (!initialized || snapNow || instant) {
            sx.jump(nx)
            sy.jump(ny)
            sw.jump(nw)
            sh.jump(nh)
            sr.jump(nr)
            initialized = true
        }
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
            x: sx.value
            y: sy.value - clipBand.anchors.topMargin
            width: Math.max(0, sw.value)
            height: Math.max(0, sh.value)
            opacity: (lensRoot.active && lensRoot.initialized && lensRoot.visRatio > 0.3 && width > 4 && height > 4) ? 1.0 : 0.0

            Behavior on opacity {
                NumberAnimation { duration: 180; easing.type: Easing.OutCubic }
            }

            RectangularShadow {
                anchors.fill: parent
                radius: sr.value
                blur: 22
                spread: 2
                color: C.alpha(Skin.primary ?? "#7aa2f7", Skin.light ? 0.28 : 0.38)
            }

            Rectangle {
                anchors.fill: parent
                radius: sr.value
                color: "transparent"
                border.width: 2.5
                border.color: Skin.lens ?? "#e6e8f0"
            }

            Rectangle {
                anchors.fill: parent
                anchors.margins: 2.5
                radius: Math.max(0, sr.value - 2.5)
                color: "transparent"
                border.width: 1
                border.color: C.alpha(Skin.ink ?? "#ffffff", 0.12)
            }
        }
    }
}
