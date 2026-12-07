// Display Configuration scaled desk map matching guide/03-page-display.jpg & settings-final.html .arr.
// Draws each real monitor proportionally with its actual wallpaper (Image + MultiEffect mask,
// NEVER ShadowedTexture), glowing selected frame, pill name tag + "main" badge underneath,
// keyboard/pad selection, and drag-to-rearrange with magnetic edge snapping.
import QtQuick
import QtQuick.Effects
import AtomSkin 1.0
import Rice

Item {
    id: deskMap

    required property var nav
    property var outputs: []
    property int selectedIndex: 0
    property bool showingIdentify: false
    property Item sectionItem: null

    function flashIdentify() {
        showingIdentify = true
        identifyTimer.restart()
    }

    Timer {
        id: identifyTimer
        interval: 2200
        onTriggered: deskMap.showingIdentify = false
    }

    signal selectScreen(int index)
    signal moveScreen(int index, int logicalX, int logicalY, bool snap)

    implicitWidth: 1000
    implicitHeight: 336
    height: 336

    // Compute unified bounding box & scale factor for all outputs
    readonly property var bounds: {
        const list = deskMap.outputs || []
        if (list.length === 0)
            return { minX: 0, minY: 0, spanW: 1920, spanH: 1080, factor: 0.2, ox: 40, oy: 44 }

        let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity
        for (let i = 0; i < list.length; i++) {
            const o = list[i]
            const ox = Number(o.x || 0)
            const oy = Number(o.y || 0)
            const ow = Math.max(320, Number(o.logicalW || o.pxW || 1920))
            const oh = Math.max(200, Number(o.logicalH || o.pxH || 1080))
            if (ox < minX) minX = ox
            if (oy < minY) minY = oy
            if (ox + ow > maxX) maxX = ox + ow
            if (oy + oh > maxY) maxY = oy + oh
        }
        const spanW = Math.max(1, maxX - minX)
        const spanH = Math.max(1, maxY - minY)
        const availW = Math.max(240, deskMap.width - 240)
        const availH = Math.max(140, deskMap.height - 114)
        const factor = Math.min(availW / spanW, availH / spanH)
        const ox = (deskMap.width - spanW * factor) / 2
        const oy = Math.max(40, (deskMap.height - 40 - spanH * factor) / 2 + 6)
        return { minX: minX, minY: minY, spanW: spanW, spanH: spanH, factor: factor, ox: ox, oy: oy }
    }

    function hasBelow(idx) {
        const list = deskMap.outputs || []
        if (idx < 0 || idx >= list.length) return false
        const a = list[idx]
        const ax = Number(a.x || 0)
        const ay = Number(a.y || 0)
        const aw = Math.max(320, Number(a.logicalW || a.pxW || 1920))
        const ah = Math.max(200, Number(a.logicalH || a.pxH || 1080))
        for (let j = 0; j < list.length; j++) {
            if (j === idx) continue
            const b = list[j]
            const bx = Number(b.x || 0)
            const by = Number(b.y || 0)
            const bw = Math.max(320, Number(b.logicalW || b.pxW || 1920))
            if (ax < bx + bw && ax + aw > bx && by >= ay + ah - 24)
                return true
        }
        return false
    }

    function screenSummary(o) {
        if (!o) return ""
        const sc = Number(o.scale || 100)
        const pct = sc <= 10 ? Math.round(sc * 100) : Math.round(sc)
        const parts = []
        if (o.model) parts.push(o.model)
        if (o.connector && o.connector !== o.model) parts.push(o.connector)
        if (o.enabled === false) {
            parts.push("off")
            return parts.join(" · ")
        }
        if (o.currentRes) parts.push(o.currentRes)
        if (o.currentHz) parts.push(o.currentHz)
        parts.push(pct + "%")
        if (o.mirror === true) parts.push("mirror")
        if (o.primary) parts.push("main")
        return parts.join(" · ")
    }

    function wallUrl(o) {
        if (!o) return ""
        const p = o.thumb || o.wallpaper || ""
        if (!p) return ""
        return p.indexOf("://") >= 0 ? p : ("file://" + p)
    }

    // Outer glass container
    Rectangle {
        anchors.fill: parent
        radius: 20
        color: Skin.panel ?? Qt.rgba(0.08, 0.08, 0.12, 0.52)
        border.width: 1
        border.color: Skin.rim ?? Qt.rgba(1, 1, 1, 0.11)
    }

    // Top-right drag hint
    Text {
        anchors {
            right: parent.right
            top: parent.top
            rightMargin: 20
            topMargin: 16
        }
        text: "Drag a screen to move it · they line up on their own"
        color: Skin.ink2 ?? "#a9b1d6"
        font.family: Skin.uiFont || "Inter"
        font.pixelSize: 13
    }

    // Empty fallback
    Text {
        visible: (deskMap.outputs || []).length === 0
        anchors.centerIn: parent
        text: "No displays detected"
        color: Skin.ink2 ?? "#a9b1d6"
        font.family: Skin.uiFont || "Inter"
        font.pixelSize: 15
    }

    // Monitor rectangles inside clipped glass canvas so dragging near edges stays clean
    Item {
        id: stage
        anchors.fill: parent
        clip: true

        Repeater {
            model: (deskMap.outputs || []).length
            delegate: Item {
                id: mon

                required property int index
                readonly property var out: (deskMap.outputs && deskMap.outputs[mon.index]) ? deskMap.outputs[mon.index] : ({})
                readonly property bool isSelected: deskMap.selectedIndex === mon.index
                readonly property real gap: 8

                readonly property real restX: deskMap.bounds.ox + (Number(out.x || 0) - deskMap.bounds.minX) * deskMap.bounds.factor + gap / 2
                readonly property real restY: deskMap.bounds.oy + (Number(out.y || 0) - deskMap.bounds.minY) * deskMap.bounds.factor + gap / 2
                readonly property real boxW: Math.max(76, Number(out.logicalW || out.pxW || 1920) * deskMap.bounds.factor - gap)
                readonly property real boxH: Math.max(46, Number(out.logicalH || out.pxH || 1080) * deskMap.bounds.factor - gap)
                readonly property bool tuckTag: deskMap.hasBelow(mon.index) || (restY + boxH + 38 > deskMap.height)

                property bool dragging: false
                property real dragX: 0
                property real dragY: 0

                x: dragging ? dragX : restX
                y: dragging ? dragY : restY
                width: boxW
                height: boxH
                scale: dragging ? 1.03 : 1.0
                z: dragging ? 20 : (isSelected ? 10 : 2)

                Behavior on x { enabled: !mon.dragging; NumberAnimation { duration: 220; easing.type: Easing.OutCubic } }
                Behavior on y { enabled: !mon.dragging; NumberAnimation { duration: 220; easing.type: Easing.OutCubic } }
                Behavior on scale { NumberAnimation { duration: 140; easing.type: Easing.OutCubic } }

            // Shadow / active glow behind monitor
            RectangularShadow {
                anchors.fill: screenFrame
                radius: 10
                blur: mon.isSelected ? 28 : 20
                offset.y: mon.isSelected ? 6 : 8
                color: mon.isSelected
                    ? C.alpha(Skin.primary ?? "#7aa2f7", Skin.light ? 0.36 : 0.50)
                    : Qt.rgba(0, 0, 0, 0.38)
            }

            // Monitor body with real wallpaper (Image + MultiEffect rounded mask; NEVER ShadowedTexture)
            Item {
                id: screenFrame
                anchors.fill: parent
                opacity: mon.isSelected ? 1.0 : (monDrag.containsMouse ? 0.85 : 0.62)

                Behavior on opacity { NumberAnimation { duration: 220 } }

                Rectangle {
                    anchors.fill: parent
                    radius: 10
                    color: Skin.surfaceContainer ?? "#24283b"
                }

                Rectangle {
                    id: wallMask
                    anchors.fill: parent
                    radius: 10
                    visible: false
                    layer.enabled: true
                }

                Image {
                    id: wallImg
                    anchors.fill: parent
                    source: deskMap.wallUrl(mon.out)
                    fillMode: Image.PreserveAspectCrop
                    asynchronous: true
                    sourceSize.width: Math.max(240, Math.ceil(parent.width * 1.5))
                    visible: status === Image.Ready
                    layer.enabled: true
                    layer.effect: MultiEffect {
                        maskEnabled: true
                        maskSource: wallMask
                        maskThresholdMin: 0.5
                        maskSpreadAtMin: 1.0
                    }
                }

                // Disabled screen dim scrim
                Rectangle {
                    visible: mon.out.enabled === false
                    anchors.fill: parent
                    radius: 10
                    color: Qt.rgba(0, 0, 0, 0.55)
                    Text {
                        anchors.centerIn: parent
                        text: "Off"
                        color: "#ffffff"
                        font.family: Skin.uiFont || "Inter"
                        font.pixelSize: 14
                        font.weight: Font.DemiBold
                    }
                }

                // Identify overlay badge (flashes for 2.2s on Identify click)
                Rectangle {
                    anchors.centerIn: parent
                    width: idBadgeCol.implicitWidth + 24
                    height: idBadgeCol.implicitHeight + 14
                    radius: 12
                    color: C.alpha(Skin.surfaceLowest ?? "#12131a", 0.88)
                    border.width: 1
                    border.color: Skin.ink ?? "#e6e8f0"
                    opacity: deskMap.showingIdentify ? 1.0 : 0.0
                    visible: opacity > 0.01

                    Behavior on opacity { NumberAnimation { duration: 180 } }

                    Column {
                        id: idBadgeCol
                        anchors.centerIn: parent
                        spacing: 2

                        Text {
                            anchors.horizontalCenter: parent.horizontalCenter
                            text: mon.out.label || mon.out.name || ("Screen " + (mon.index + 1))
                            color: Skin.ink ?? "#e6e8f0"
                            font.family: Skin.wideFont || "Hubot Sans"
                            font.pixelSize: 16
                            font.weight: Font.DemiBold
                            font.variableAxes: ({ "wdth": 108, "wght": 600 })
                        }

                        Text {
                            visible: text.length > 0
                            anchors.horizontalCenter: parent.horizontalCenter
                            text: mon.out.connector || ""
                            color: Skin.ink2 ?? "#a9b1d6"
                            font.family: Skin.uiFont || "Inter"
                            font.pixelSize: 12
                        }
                    }
                }

                // Mirror badge
                Rectangle {
                    visible: mon.out.enabled !== false && mon.out.mirror === true
                    anchors {
                        top: parent.top
                        right: parent.right
                        topMargin: 8
                        rightMargin: 8
                    }
                    height: 22
                    width: mirrorTxt.implicitWidth + 14
                    radius: 11
                    color: C.alpha(Skin.surfaceLowest ?? "#12131a", 0.78)
                    border.width: 1
                    border.color: Skin.rim ?? Qt.rgba(1, 1, 1, 0.20)
                    Text {
                        id: mirrorTxt
                        anchors.centerIn: parent
                        text: "Mirror"
                        color: Skin.ink ?? "#e6e8f0"
                        font.family: Skin.uiFont || "Inter"
                        font.pixelSize: 11
                        font.weight: Font.Medium
                    }
                }

                // Crisp rim (2.5px ink on selected, 1px rim on inactive)
                Rectangle {
                    anchors.fill: parent
                    radius: 10
                    color: "transparent"
                    border.width: mon.isSelected ? 2.5 : 1
                    border.color: mon.isSelected ? (Skin.ink ?? "#e6e8f0") : (Skin.rim ?? Qt.rgba(1, 1, 1, 0.20))
                }
            }

            // Pill tag underneath (or tucked inside bottom frame when another screen sits below)
            Rectangle {
                id: tagPill
                anchors.horizontalCenter: parent.horizontalCenter
                y: mon.tuckTag ? Math.max(6, mon.height - height - 8) : (mon.height + 10)
                height: 26
                width: tagRow.implicitWidth + 22
                radius: 13
                color: mon.isSelected
                    ? (Skin.ink ?? "#e6e8f0")
                    : (mon.tuckTag ? C.alpha(Skin.surfaceLowest ?? "#12131a", 0.82) : (Skin.glass2 ?? Qt.rgba(1, 1, 1, 0.14)))

                Behavior on color { ColorAnimation { duration: 160 } }

                Row {
                    id: tagRow
                    anchors.centerIn: parent
                    spacing: 7

                    Text {
                        text: mon.out.label || mon.out.name || mon.out.connector || ("Screen " + (mon.index + 1))
                        color: mon.isSelected ? (Skin.surfaceLowest ?? "#12131a") : (Skin.ink ?? "#e6e8f0")
                        font.family: Skin.uiFont || "Inter"
                        font.pixelSize: 13
                        font.weight: Font.DemiBold
                        elide: Text.ElideRight
                        maximumLineCount: 1
                        width: mon.tuckTag
                            ? Math.min(implicitWidth, Math.max(24, mon.width - 34 - (mainTagTxt.visible ? (mainTagTxt.implicitWidth + 7) : 0)))
                            : implicitWidth
                    }

                    Text {
                        id: mainTagTxt
                        visible: mon.out.primary === true
                        text: "main"
                        color: mon.isSelected ? (Skin.surfaceLowest ?? "#12131a") : (Skin.ink ?? "#e6e8f0")
                        opacity: 0.75
                        font.family: Skin.uiFont || "Inter"
                        font.pixelSize: 13
                        font.weight: Font.Normal
                    }
                }
            }

            FocusMark {
                id: monMark
                anchors.fill: parent
                nav: deskMap.nav
                fkey: "scr:" + mon.index
                zone: "main"
                actionKind: "opt"
                tip: mon.out.label || mon.out.name || ("Screen " + (mon.index + 1))
                help: deskMap.screenSummary(mon.out)
                chosen: mon.isSelected
                groupTag: "display:desk"
                lensTarget: screenFrame
                lensRadius: 10
                interactiveMouse: false
                sectionItem: deskMap.sectionItem
                onActivated: deskMap.selectScreen(mon.index)
            }

            MouseArea {
                id: monDrag
                anchors.fill: parent
                hoverEnabled: true
                preventStealing: true
                cursorShape: (mon.out.enabled === false)
                    ? Qt.PointingHandCursor
                    : (mon.dragging ? Qt.ClosedHandCursor : Qt.PointingHandCursor)
                property real startScreenX: 0
                property real startScreenY: 0
                property real startBoxX: 0
                property real startBoxY: 0
                property bool movedEnough: false

                function setScrollLock(locked) {
                    if (deskMap.nav && "scrollLocked" in deskMap.nav)
                        deskMap.nav.scrollLocked = locked
                }

                Component.onDestruction: setScrollLock(false)

                onPressed: mouse => {
                    mouse.accepted = true
                    setScrollLock(true)
                    if (deskMap.nav && typeof deskMap.nav.stopMainScrollSpring === "function")
                        deskMap.nav.stopMainScrollSpring()
                    const pt = monDrag.mapToItem(deskMap, mouse.x, mouse.y)
                    startScreenX = pt.x
                    startScreenY = pt.y
                    startBoxX = mon.restX
                    startBoxY = mon.restY
                    movedEnough = false
                    if (deskMap.nav && typeof deskMap.nav.setFocusMark === "function") {
                        deskMap.nav.setInput("pointer")
                        deskMap.nav.setFocusMark(monMark, { scroll: false, quiet: true })
                    }
                    deskMap.selectScreen(mon.index)
                }

                onPositionChanged: mouse => {
                    if (!pressed) {
                        if (deskMap.nav && typeof deskMap.nav.pointerMovedOn === "function") {
                            const pt = monDrag.mapToItem(deskMap.nav.winContent, mouse.x, mouse.y)
                            deskMap.nav.pointerMovedOn(monMark, pt.x, pt.y)
                        }
                        return
                    }
                    if (mon.out.enabled === false) return
                    const pt = monDrag.mapToItem(deskMap, mouse.x, mouse.y)
                    const dx = pt.x - startScreenX
                    const dy = pt.y - startScreenY
                    if (!movedEnough && Math.hypot(dx, dy) > 4) {
                        movedEnough = true
                        mon.dragging = true
                    }
                    if (mon.dragging) {
                        mon.dragX = Math.max(-mon.width * 0.4, Math.min(deskMap.width - mon.width * 0.6, startBoxX + dx))
                        mon.dragY = Math.max(16, Math.min(deskMap.height - mon.height - 20, startBoxY + dy))
                    }
                }

                onReleased: {
                    setScrollLock(false)
                    if (mon.dragging) {
                        const f = Math.max(0.01, deskMap.bounds.factor)
                        const lx = Math.round(deskMap.bounds.minX + (mon.dragX - deskMap.bounds.ox - mon.gap / 2) / f)
                        const ly = Math.round(deskMap.bounds.minY + (mon.dragY - deskMap.bounds.oy - mon.gap / 2) / f)
                        mon.dragging = false
                        deskMap.moveScreen(mon.index, lx, ly, true)
                    }
                }

                onCanceled: {
                    setScrollLock(false)
                    mon.dragging = false
                }
            }
        }
        }
    }
}
