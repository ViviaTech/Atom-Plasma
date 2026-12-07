// Custom Display Configuration page (kcm_kscreen) matching guide/03-page-display.jpg
// and studies/settings-final.html pixel-for-pixel.
// Changes stage into DisplayBackend.dirty and commit via the footer's explicit Apply pill
// (which then triggers DisplayBackend.pendingRevert -> the 15-second "Keep these display settings?" sheet).
import QtQuick
import QtQuick.Layouts
import AtomSkin 1.0
import AtomSettingsBackend 1.0
import "controls"

Item {
    id: displayPage

    required property var nav

    readonly property var outputs: DisplayBackend.outputs || []
    readonly property int selIdx: {
        const i = Number(DisplayBackend.selectedIndex || 0)
        return (i >= 0 && i < outputs.length) ? i : 0
    }
    readonly property var curOut: outputs.length > 0 ? outputs[selIdx] : null
    readonly property bool twoCols: width >= 960

    function scalePctOf(raw, fallback) {
        const n = Number(raw || fallback || 100)
        return n <= 10 ? Math.round(n * 100) : Math.round(n)
    }

    function brightnessPctOf(raw) {
        const n = Number(raw ?? 50)
        if (n > 0 && n <= 1.0 && Math.floor(n) !== n)
            return Math.round(n * 100)
        return Math.round(Math.max(0, Math.min(100, n)))
    }

    function screenSubtitle(o) {
        if (!o) return ""
        const parts = []
        if (o.model) parts.push(o.model)
        if (o.connector && o.connector !== o.model) parts.push(o.connector)
        if (o.enabled === false) {
            parts.push("off")
            return parts.join(" · ")
        }
        if (o.currentRes) parts.push(o.currentRes)
        if (o.currentHz) parts.push(o.currentHz)
        parts.push(scalePctOf(o.scale, 100) + "%")
        if (o.mirror === true) parts.push("mirror")
        if (o.primary) parts.push("main")
        return parts.join(" · ")
    }

    // Self-adapting VRR policy matching ("never"|"automatic"|"always" or 0|1|2)
    function vrrIndexOf(v) {
        if (typeof v === "number") {
            if (v === 2) return 1   // KScreen C++: 0=Never, 1=Always, 2=Automatic; or 0,1,2
            if (v === 1) return 2
            return 0
        }
        const s = String(v || "never").toLowerCase()
        if (s.indexOf("auto") >= 0) return 1
        if (s.indexOf("always") >= 0) return 2
        return 0
    }

    function vrrValueFor(idx, currentVal) {
        if (typeof currentVal === "number")
            return idx === 0 ? 0 : (idx === 1 ? 2 : 1)
        const s = String(currentVal || "")
        const cap = s.length > 0 && s[0] === s[0].toUpperCase()
        const names = cap ? ["Never", "Automatic", "Always"] : ["never", "automatic", "always"]
        return names[idx]
    }

    // Self-adapting Color profile matching ("sRGB"|"EDID"|"ICC" or lowercase or 0|1|2)
    function colorIndexOf(v) {
        if (typeof v === "number") return Math.max(0, Math.min(2, v))
        const s = String(v || "srgb").toLowerCase()
        if (s.indexOf("edid") >= 0) return 1
        if (s.indexOf("icc") >= 0) return 2
        return 0
    }

    function colorValueFor(idx, currentVal) {
        if (typeof currentVal === "number") return idx
        const names = ["sRGB", "EDID", "ICC"]
        return names[idx]
    }

    // Self-adapting Rotation matching (KScreen bitmask 1/2/4/8, degrees 0/90/180/270, or strings)
    function rotationIndexOf(v) {
        if (typeof v === "string") {
            const s = v.toLowerCase()
            if (s.indexOf("left") >= 0 || s === "90") return 1
            if (s.indexOf("inv") >= 0 || s.indexOf("180") >= 0 || s.indexOf("upside") >= 0) return 2
            if (s.indexOf("right") >= 0 || s === "270") return 3
            return 0
        }
        const n = Number(v || 1)
        if (n === 0 || n === 90 || n === 180 || n === 270) {
            if (n === 90) return 1
            if (n === 180) return 2
            if (n === 270) return 3
            return 0
        }
        if (n === 2) return 1
        if (n === 4) return 2
        if (n === 8) return 3
        return 0
    }

    function rotationValueFor(idx, currentVal) {
        if (typeof currentVal === "string")
            return ["normal", "left", "inverted", "right"][idx]
        const n = Number(currentVal)
        if (n === 0 || n === 90 || n === 180 || n === 270)
            return [0, 90, 180, 270][idx]
        return [1, 2, 4, 8][idx]
    }

    readonly property var rotationTiles: [
        { idx: 0, title: "Landscape", sub: "As it stands", glyph: "crop_landscape" },
        { idx: 1, title: "Portrait", sub: "Turned left", glyph: "crop_portrait" },
        { idx: 2, title: "Upside down", sub: "Turned over", glyph: "flip" },
        { idx: 3, title: "Portrait right", sub: "Turned right", glyph: "crop_portrait" }
    ]

    readonly property var arrangementModes: [
        { id: "fine", label: "Fine" },
        { id: "top", label: "Line up at the top" },
        { id: "bottom", label: "Line up at the bottom" }
    ]

    implicitWidth: 1000
    implicitHeight: pageCol.implicitHeight

    ColumnLayout {
        id: pageCol
        anchors {
            left: parent.left
            right: parent.right
            top: parent.top
        }
        spacing: 0

        // Section 0: Desk map
        Item {
            id: secMap
            Layout.fillWidth: true
            Layout.topMargin: 20
            implicitHeight: deskMapItem.implicitHeight + 6

            AtomDeskMap {
                id: deskMapItem
                anchors {
                    left: parent.left
                    right: parent.right
                    top: parent.top
                }
                nav: displayPage.nav
                outputs: displayPage.outputs
                selectedIndex: displayPage.selIdx
                sectionItem: secMap
                onSelectScreen: i => DisplayBackend.setSelectedIndex(i)
                onMoveScreen: (i, lx, ly, snap) => DisplayBackend.moveOutput(i, lx, ly, snap)
            }

            Connections {
                target: DisplayBackend
                function onIdentifyRequested(labels) {
                    deskMapItem.flashIdentify()
                }
            }
        }

        // Section 1: Selected monitor controls
        Item {
            id: secMonitor
            visible: displayPage.curOut !== null
            Layout.fillWidth: true
            Layout.topMargin: 34
            implicitHeight: monCol.implicitHeight

            ColumnLayout {
                id: monCol
                anchors {
                    left: parent.left
                    right: parent.right
                    top: parent.top
                }
                spacing: 0

                // Monitor Hubot heading + muted specs
                Flow {
                    Layout.fillWidth: true
                    spacing: 12

                    Text {
                        text: displayPage.curOut ? (displayPage.curOut.label || displayPage.curOut.name || displayPage.curOut.connector || "Display") : ""
                        color: Skin.ink ?? "#e6e8f0"
                        font.family: Skin.wideFont || "Hubot Sans"
                        font.pixelSize: 24
                        font.weight: Font.DemiBold
                        font.variableAxes: ({ "wdth": 108, "wght": 600 })
                    }

                    Text {
                        height: 28
                        verticalAlignment: Text.AlignBottom
                        bottomPadding: 2
                        text: displayPage.screenSubtitle(displayPage.curOut)
                        color: Skin.ink2 ?? "#a9b1d6"
                        font.family: Skin.uiFont || "Inter"
                        font.pixelSize: 15
                    }
                }

                // Two-column .flow grid
                GridLayout {
                    id: monGrid
                    Layout.fillWidth: true
                    Layout.topMargin: 4
                    columns: displayPage.twoCols ? 2 : 1
                    columnSpacing: 44
                    rowSpacing: 0

                    // 1. Resolution
                    ColumnLayout {
                        visible: displayPage.curOut !== null && displayPage.curOut.enabled !== false
                        Layout.fillWidth: true
                        Layout.alignment: Qt.AlignTop | Qt.AlignLeft
                        spacing: 0

                        Row {
                            Layout.topMargin: 22
                            Layout.bottomMargin: 11
                            spacing: 10
                            Text {
                                text: "RESOLUTION"
                                color: Skin.ink2 ?? "#a9b1d6"
                                font.family: Skin.uiFont || "Inter"
                                font.pixelSize: 12
                                font.weight: Font.DemiBold
                                font.letterSpacing: 1.15
                            }
                        }

                        Flow {
                            Layout.fillWidth: true
                            spacing: 10

                            Repeater {
                                model: displayPage.curOut ? (displayPage.curOut.resolutions || []) : []
                                delegate: AtomChip {
                                    required property int index
                                    required property string modelData
                                    nav: displayPage.nav
                                    fkey: "disp:res:" + displayPage.selIdx + ":" + index
                                    text: modelData
                                    help: "The screen's own pixels. Its best one comes first."
                                    selected: displayPage.curOut !== null && displayPage.curOut.currentRes === modelData
                                    groupTag: "disp:res"
                                    sectionItem: secMonitor
                                    onChosen: DisplayBackend.setResolution(displayPage.selIdx, modelData)
                                }
                            }

                            AtomChip {
                                visible: {
                                    const o = displayPage.curOut
                                    return o !== null && (o.allResolutions || []).length > (o.resolutions || []).length
                                }
                                nav: displayPage.nav
                                fkey: "disp:res:" + displayPage.selIdx + ":other"
                                text: "Other…"
                                tip: "Other…"
                                help: "Opens the whole list of resolutions to pick from."
                                selected: false
                                groupTag: "disp:res"
                                sectionItem: secMonitor
                                onChosen: {
                                    const o = displayPage.curOut
                                    if (!o || !displayPage.nav) return
                                    const all = o.allResolutions || []
                                    const cur = Math.max(0, all.indexOf(o.currentRes))
                                    displayPage.nav.openCustomPicker("Resolution", all, cur, idx => {
                                        if (idx >= 0 && idx < all.length)
                                            DisplayBackend.setResolution(displayPage.selIdx, all[idx])
                                    })
                                }
                            }
                        }
                    }

                    // 2. Refresh rate
                    ColumnLayout {
                        visible: displayPage.curOut !== null && displayPage.curOut.enabled !== false
                        Layout.fillWidth: true
                        Layout.alignment: Qt.AlignTop | Qt.AlignLeft
                        spacing: 0

                        Row {
                            Layout.topMargin: 22
                            Layout.bottomMargin: 11
                            spacing: 10
                            Text {
                                text: "REFRESH RATE"
                                color: Skin.ink2 ?? "#a9b1d6"
                                font.family: Skin.uiFont || "Inter"
                                font.pixelSize: 12
                                font.weight: Font.DemiBold
                                font.letterSpacing: 1.15
                            }
                            Text {
                                visible: displayPage.curOut !== null && displayPage.curOut.internal === true
                                text: "the battery saver drops it to 60 Hz on battery"
                                color: Skin.ink2 ?? "#a9b1d6"
                                opacity: 0.85
                                font.family: Skin.uiFont || "Inter"
                                font.pixelSize: 12
                            }
                        }

                        Flow {
                            Layout.fillWidth: true
                            spacing: 10

                            Repeater {
                                model: displayPage.curOut ? (displayPage.curOut.refreshRates || []) : []
                                delegate: AtomChip {
                                    required property int index
                                    required property string modelData
                                    nav: displayPage.nav
                                    fkey: "disp:hz:" + displayPage.selIdx + ":" + index
                                    text: modelData
                                    help: "Higher refresh rates look smoother in motion."
                                    selected: displayPage.curOut !== null && displayPage.curOut.currentHz === modelData
                                    groupTag: "disp:hz"
                                    sectionItem: secMonitor
                                    onChosen: DisplayBackend.setRefreshRate(displayPage.selIdx, modelData)
                                }
                            }
                        }
                    }

                    // 3. Scale (wide)
                    ColumnLayout {
                        visible: displayPage.curOut !== null && displayPage.curOut.enabled !== false
                        Layout.fillWidth: true
                        Layout.columnSpan: monGrid.columns
                        Layout.alignment: Qt.AlignTop | Qt.AlignLeft
                        spacing: 0

                        Row {
                            Layout.topMargin: 22
                            Layout.bottomMargin: 11
                            spacing: 10
                            Text {
                                text: "SCALE"
                                color: Skin.ink2 ?? "#a9b1d6"
                                font.family: Skin.uiFont || "Inter"
                                font.pixelSize: 12
                                font.weight: Font.DemiBold
                                font.letterSpacing: 1.15
                            }
                            Text {
                                text: "how big everything is"
                                color: Skin.ink2 ?? "#a9b1d6"
                                opacity: 0.85
                                font.family: Skin.uiFont || "Inter"
                                font.pixelSize: 12
                            }
                        }

                        AtomRuler {
                            Layout.fillWidth: true
                            Layout.maximumWidth: 760
                            nav: displayPage.nav
                            fkey: "disp:scale:" + displayPage.selIdx
                            tip: "Scale"
                            help: "Bigger on a dense screen. Atom sizes its own parts from this too."
                            value: displayPage.curOut ? displayPage.scalePctOf(displayPage.curOut.scale, 100) : 100
                            minValue: 100
                            maxValue: 300
                            step: 5
                            unitSuffix: "%"
                            defaultNote: displayPage.curOut && displayPage.curOut.suggestedScale
                                ? ("Suggested " + displayPage.scalePctOf(displayPage.curOut.suggestedScale, 100) + "%")
                                : ""
                            sectionItem: secMonitor
                            onAdjusted: val => DisplayBackend.setScale(displayPage.selIdx, Math.round(val))
                        }
                    }

                    // 4. Main screen (when >1 outputs and enabled)
                    ColumnLayout {
                        visible: displayPage.outputs.length > 1 && displayPage.curOut !== null && displayPage.curOut.enabled !== false
                        Layout.fillWidth: true
                        Layout.alignment: Qt.AlignTop | Qt.AlignLeft
                        spacing: 0

                        Row {
                            Layout.topMargin: 22
                            Layout.bottomMargin: 11
                            spacing: 10
                            Text {
                                text: "MAIN SCREEN"
                                color: Skin.ink2 ?? "#a9b1d6"
                                font.family: Skin.uiFont || "Inter"
                                font.pixelSize: 12
                                font.weight: Font.DemiBold
                                font.letterSpacing: 1.15
                            }
                            Text {
                                text: "the bar's clock and new windows"
                                color: Skin.ink2 ?? "#a9b1d6"
                                opacity: 0.85
                                font.family: Skin.uiFont || "Inter"
                                font.pixelSize: 12
                            }
                        }

                        AtomToggle {
                            nav: displayPage.nav
                            fkey: "disp:main:" + displayPage.selIdx
                            tip: "Main screen"
                            help: "New windows open here, and the theme follows this screen's wallpaper."
                            text: "Main"
                            checked: displayPage.curOut !== null && displayPage.curOut.primary === true
                            sectionItem: secMonitor
                            onToggled: nextVal => DisplayBackend.setPrimary(displayPage.selIdx, nextVal)
                        }
                    }

                    // 4b. Enable display (when >1 outputs)
                    ColumnLayout {
                        visible: displayPage.outputs.length > 1 && displayPage.curOut !== null
                        Layout.fillWidth: true
                        Layout.alignment: Qt.AlignTop | Qt.AlignLeft
                        spacing: 0

                        Row {
                            Layout.topMargin: 22
                            Layout.bottomMargin: 11
                            spacing: 10
                            Text {
                                text: "DISPLAY"
                                color: Skin.ink2 ?? "#a9b1d6"
                                font.family: Skin.uiFont || "Inter"
                                font.pixelSize: 12
                                font.weight: Font.DemiBold
                                font.letterSpacing: 1.15
                            }
                            Text {
                                text: "turn this screen on or off"
                                color: Skin.ink2 ?? "#a9b1d6"
                                opacity: 0.85
                                font.family: Skin.uiFont || "Inter"
                                font.pixelSize: 12
                            }
                        }

                        AtomToggle {
                            nav: displayPage.nav
                            fkey: "disp:enabled:" + displayPage.selIdx
                            tip: "Enable display"
                            help: "Keep this screen active or turn it off without unplugging it."
                            text: (displayPage.curOut && displayPage.curOut.enabled !== false) ? "On" : "Off"
                            checked: displayPage.curOut !== null && displayPage.curOut.enabled !== false
                            sectionItem: secMonitor
                            onToggled: nextVal => {
                                if (!nextVal && displayPage.curOut && displayPage.curOut.canDisable === false) {
                                    if (displayPage.nav && typeof displayPage.nav.showToast === "function")
                                        displayPage.nav.showToast("Keep at least one screen on", "monitor")
                                    return
                                }
                                DisplayBackend.setEnabled(displayPage.selIdx, nextVal)
                            }
                        }
                    }

                    // 5. Brightness (wide, when supported and enabled)
                    ColumnLayout {
                        visible: displayPage.curOut !== null && displayPage.curOut.enabled !== false && displayPage.curOut.hasBrightness !== false
                        Layout.fillWidth: true
                        Layout.columnSpan: monGrid.columns
                        Layout.alignment: Qt.AlignTop | Qt.AlignLeft
                        spacing: 0

                        Row {
                            Layout.topMargin: 22
                            Layout.bottomMargin: 11
                            spacing: 10
                            Text {
                                text: "BRIGHTNESS"
                                color: Skin.ink2 ?? "#a9b1d6"
                                font.family: Skin.uiFont || "Inter"
                                font.pixelSize: 12
                                font.weight: Font.DemiBold
                                font.letterSpacing: 1.15
                            }
                            Text {
                                visible: displayPage.curOut !== null && displayPage.curOut.internal !== true
                                text: "through the screen's own controls"
                                color: Skin.ink2 ?? "#a9b1d6"
                                opacity: 0.85
                                font.family: Skin.uiFont || "Inter"
                                font.pixelSize: 12
                            }
                        }

                        AtomRuler {
                            Layout.fillWidth: true
                            Layout.maximumWidth: 760
                            nav: displayPage.nav
                            fkey: "disp:bright:" + displayPage.selIdx
                            tip: "Brightness"
                            help: "Left and right adjust brightness in steps of 5%."
                            value: displayPage.curOut ? displayPage.brightnessPctOf(displayPage.curOut.brightness) : 50
                            minValue: 0
                            maxValue: 100
                            step: 5
                            unitSuffix: "%"
                            sectionItem: secMonitor
                            onAdjusted: val => DisplayBackend.setBrightness(displayPage.selIdx, Math.round(val))
                        }
                    }

                    // 6. Adaptive sync (only when screen supports VRR)
                    ColumnLayout {
                        visible: displayPage.curOut !== null && displayPage.curOut.enabled !== false && displayPage.curOut.hasVrr === true
                        Layout.fillWidth: true
                        Layout.alignment: Qt.AlignTop | Qt.AlignLeft
                        spacing: 0

                        Row {
                            Layout.topMargin: 22
                            Layout.bottomMargin: 11
                            spacing: 10
                            Text {
                                text: "ADAPTIVE SYNC"
                                color: Skin.ink2 ?? "#a9b1d6"
                                font.family: Skin.uiFont || "Inter"
                                font.pixelSize: 12
                                font.weight: Font.DemiBold
                                font.letterSpacing: 1.15
                            }
                            Text {
                                text: "smoother games"
                                color: Skin.ink2 ?? "#a9b1d6"
                                opacity: 0.85
                                font.family: Skin.uiFont || "Inter"
                                font.pixelSize: 12
                            }
                        }

                        Flow {
                            Layout.fillWidth: true
                            spacing: 10

                            Repeater {
                                model: ["Never", "Automatic", "Always"]
                                delegate: AtomChip {
                                    required property int index
                                    required property string modelData
                                    nav: displayPage.nav
                                    fkey: "disp:vrr:" + displayPage.selIdx + ":" + index
                                    text: modelData
                                    help: "The screen waits for the game's frames: no tearing, no stutter."
                                    selected: displayPage.curOut !== null && displayPage.vrrIndexOf(displayPage.curOut.vrrPolicy) === index
                                    groupTag: "disp:vrr"
                                    sectionItem: secMonitor
                                    onChosen: DisplayBackend.setVrrPolicy(
                                        displayPage.selIdx,
                                        displayPage.vrrValueFor(index, displayPage.curOut ? displayPage.curOut.vrrPolicy : "never")
                                    )
                                }
                            }
                        }
                    }

                    // 7. Colour
                    ColumnLayout {
                        visible: displayPage.curOut !== null && displayPage.curOut.enabled !== false
                        Layout.fillWidth: true
                        Layout.alignment: Qt.AlignTop | Qt.AlignLeft
                        spacing: 0

                        Row {
                            Layout.topMargin: 22
                            Layout.bottomMargin: 11
                            spacing: 10
                            Text {
                                text: "COLOUR"
                                color: Skin.ink2 ?? "#a9b1d6"
                                font.family: Skin.uiFont || "Inter"
                                font.pixelSize: 12
                                font.weight: Font.DemiBold
                                font.letterSpacing: 1.15
                            }
                        }

                        Flow {
                            Layout.fillWidth: true
                            spacing: 10

                            Repeater {
                                model: ["sRGB", "From the screen (EDID)", "ICC file…"]
                                delegate: AtomChip {
                                    required property int index
                                    required property string modelData
                                    nav: displayPage.nav
                                    fkey: "disp:col:" + displayPage.selIdx + ":" + index
                                    text: modelData
                                    help: "sRGB suits almost everything; the screen's own data can be off."
                                    selected: displayPage.curOut !== null && displayPage.colorIndexOf(displayPage.curOut.colorProfile) === index
                                    groupTag: "disp:col"
                                    sectionItem: secMonitor
                                    onChosen: DisplayBackend.setColorProfile(
                                        displayPage.selIdx,
                                        displayPage.colorValueFor(index, displayPage.curOut ? displayPage.curOut.colorProfile : "sRGB")
                                    )
                                }
                            }
                        }
                    }

                    // 8. HDR (when supported)
                    ColumnLayout {
                        visible: displayPage.curOut !== null && displayPage.curOut.enabled !== false && displayPage.curOut.hasHdr === true
                        Layout.fillWidth: true
                        Layout.alignment: Qt.AlignTop | Qt.AlignLeft
                        spacing: 0

                        Row {
                            Layout.topMargin: 22
                            Layout.bottomMargin: 11
                            spacing: 10
                            Text {
                                text: "HDR"
                                color: Skin.ink2 ?? "#a9b1d6"
                                font.family: Skin.uiFont || "Inter"
                                font.pixelSize: 12
                                font.weight: Font.DemiBold
                                font.letterSpacing: 1.15
                            }
                        }

                        AtomToggle {
                            nav: displayPage.nav
                            fkey: "disp:hdr:" + displayPage.selIdx
                            tip: "HDR"
                            help: "Brighter highlights in HDR videos and games; the rest stays as it is."
                            text: (displayPage.curOut && displayPage.curOut.hdr) ? "On" : "Off"
                            checked: displayPage.curOut !== null && displayPage.curOut.hdr === true
                            sectionItem: secMonitor
                            onToggled: nextVal => DisplayBackend.setHdr(displayPage.selIdx, nextVal)
                        }
                    }

                    // 9. Rotation (wide)
                    ColumnLayout {
                        visible: displayPage.curOut !== null && displayPage.curOut.enabled !== false
                        Layout.fillWidth: true
                        Layout.columnSpan: monGrid.columns
                        Layout.alignment: Qt.AlignTop | Qt.AlignLeft
                        spacing: 0

                        Row {
                            Layout.topMargin: 22
                            Layout.bottomMargin: 11
                            spacing: 10
                            Text {
                                text: "ROTATION"
                                color: Skin.ink2 ?? "#a9b1d6"
                                font.family: Skin.uiFont || "Inter"
                                font.pixelSize: 12
                                font.weight: Font.DemiBold
                                font.letterSpacing: 1.15
                            }
                        }

                        Flow {
                            Layout.fillWidth: true
                            spacing: 14

                            Repeater {
                                model: displayPage.rotationTiles
                                delegate: AtomTile {
                                    required property var modelData
                                    nav: displayPage.nav
                                    fkey: "disp:rot:" + displayPage.selIdx + ":" + modelData.idx
                                    title: modelData.title
                                    subtitle: modelData.sub
                                    glyph: modelData.glyph
                                    selected: displayPage.curOut !== null && displayPage.rotationIndexOf(displayPage.curOut.rotation) === modelData.idx
                                    groupTag: "disp:rot"
                                    sectionItem: secMonitor
                                    onChosen: DisplayBackend.setRotation(
                                        displayPage.selIdx,
                                        displayPage.rotationValueFor(modelData.idx, displayPage.curOut ? displayPage.curOut.rotation : 1)
                                    )
                                }
                            }
                        }
                    }
                }
            }
        }

        // Section 2: All screens
        Item {
            id: secAll
            Layout.fillWidth: true
            Layout.topMargin: 34
            implicitHeight: allCol.implicitHeight

            ColumnLayout {
                id: allCol
                anchors {
                    left: parent.left
                    right: parent.right
                    top: parent.top
                }
                spacing: 0

                Text {
                    text: "All screens"
                    color: Skin.ink ?? "#e6e8f0"
                    font.family: Skin.wideFont || "Hubot Sans"
                    font.pixelSize: 24
                    font.weight: Font.DemiBold
                    font.variableAxes: ({ "wdth": 108, "wght": 600 })
                }

                GridLayout {
                    id: allGrid
                    Layout.fillWidth: true
                    Layout.topMargin: 4
                    columns: displayPage.twoCols ? 2 : 1
                    columnSpacing: 44
                    rowSpacing: 0

                    // Older X11 apps
                    ColumnLayout {
                        Layout.fillWidth: true
                        Layout.alignment: Qt.AlignTop | Qt.AlignLeft
                        spacing: 0

                        Row {
                            Layout.topMargin: 22
                            Layout.bottomMargin: 11
                            spacing: 10
                            Text {
                                text: "OLDER X11 APPS"
                                color: Skin.ink2 ?? "#a9b1d6"
                                font.family: Skin.uiFont || "Inter"
                                font.pixelSize: 12
                                font.weight: Font.DemiBold
                                font.letterSpacing: 1.15
                            }
                            Text {
                                text: "Steam, some games"
                                color: Skin.ink2 ?? "#a9b1d6"
                                opacity: 0.85
                                font.family: Skin.uiFont || "Inter"
                                font.pixelSize: 12
                            }
                        }

                        Flow {
                            Layout.fillWidth: true
                            spacing: 10

                            Repeater {
                                model: ["Scaled by the system", "Scale themselves"]
                                delegate: AtomChip {
                                    required property int index
                                    required property string modelData
                                    nav: displayPage.nav
                                    fkey: "disp:x11:" + index
                                    text: modelData
                                    help: "Scaled by the system can look soft; letting them scale themselves can look tiny."
                                    selected: Number(DisplayBackend.xwaylandScale || 0) === index
                                    groupTag: "disp:x11"
                                    sectionItem: secAll
                                    onChosen: DisplayBackend.setXwaylandScale(index)
                                }
                            }
                        }
                    }

                    // Screen tearing
                    ColumnLayout {
                        Layout.fillWidth: true
                        Layout.alignment: Qt.AlignTop | Qt.AlignLeft
                        spacing: 0

                        Row {
                            Layout.topMargin: 22
                            Layout.bottomMargin: 11
                            spacing: 10
                            Text {
                                text: "SCREEN TEARING"
                                color: Skin.ink2 ?? "#a9b1d6"
                                font.family: Skin.uiFont || "Inter"
                                font.pixelSize: 12
                                font.weight: Font.DemiBold
                                font.letterSpacing: 1.15
                            }
                        }

                        AtomToggle {
                            nav: displayPage.nav
                            fkey: "disp:tear"
                            tip: "Screen tearing"
                            help: "Lower latency in games; never on the desktop."
                            text: "Allow in fullscreen games"
                            checked: DisplayBackend.allowTearing === true
                            sectionItem: secAll
                            onToggled: nextVal => DisplayBackend.setAllowTearing(nextVal)
                        }
                    }

                    // Arrangement
                    ColumnLayout {
                        Layout.fillWidth: true
                        Layout.columnSpan: allGrid.columns
                        Layout.alignment: Qt.AlignTop | Qt.AlignLeft
                        spacing: 0

                        Row {
                            Layout.topMargin: 22
                            Layout.bottomMargin: 11
                            spacing: 10
                            Text {
                                text: "ARRANGEMENT"
                                color: Skin.ink2 ?? "#a9b1d6"
                                font.family: Skin.uiFont || "Inter"
                                font.pixelSize: 12
                                font.weight: Font.DemiBold
                                font.letterSpacing: 1.15
                            }
                            Text {
                                text: DisplayBackend.arrangementHint || "Atom checks it on every change"
                                color: Skin.ink2 ?? "#a9b1d6"
                                opacity: 0.85
                                font.family: Skin.uiFont || "Inter"
                                font.pixelSize: 12
                            }
                        }

                        Flow {
                            Layout.fillWidth: true
                            spacing: 10

                            Repeater {
                                model: displayPage.arrangementModes
                                delegate: AtomChip {
                                    required property var modelData
                                    nav: displayPage.nav
                                    fkey: "disp:arr:" + modelData.id
                                    text: modelData.label
                                    help: "Aligns your screens cleanly with zero gaps or overlap."
                                    selected: String(DisplayBackend.arrangementMode || "fine") === modelData.id
                                    groupTag: "disp:arr"
                                    sectionItem: secAll
                                    onChosen: DisplayBackend.alignArrangement(modelData.id)
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}
