import QtQuick
import QtQuick.Layouts
import QtQuick.Window
import Atom
import Rice
import "parts"

// Generic Smart Room Lighting panel (Atom RoomLight connector): shows whichever local drivers are configured
// in `~/.config/atom-plasma/room.json` and currently answering (primary light, accent strip, auxiliary
// display, and optional wallpaper colour sync). Hardware drivers are user-local services outside the repo.
// Opened from the status island's light button or the Control Center's Room section.
FocusScope {
    id: rp
    property RicePalette ricePalette: null
    property string screenName: ""
    property real ui: 1
    property string kind: ""
    property var args: ({})
    readonly property RicePalette pal: ricePalette
    function u(n) { return Math.round(n * ui) }
    readonly property var lights: RoomLight

    readonly property real colW: u(330)
    readonly property bool showLamp: lights.lampReachable
    readonly property bool showStrip: lights.stripEnabled
    readonly property bool showScreen: lights.screenEnabled
    // the hub's extra lights, by id: the key string changes only when the set does, so the Repeater
    // keeps its columns across polls (each column reads its light's live state by id)
    readonly property string extraKey: JSON.stringify(lights.extraLights.map(l => l.id))
    readonly property var extraIds: JSON.parse(extraKey)
    readonly property int columns: (showLamp ? 1 : 0) + (showStrip ? 1 : 0) + (showScreen ? 1 : 0) + extraIds.length
    implicitWidth: columns > 1 ? columns * colW + (columns - 1) * u(25) : colW + u(40)
    // as tall as it needs, up to what the screen has above the bar (the laptop's): then it scrolls
    readonly property real maxH: Screen.height > 0 ? Screen.height - u(150) : col.implicitHeight
    implicitHeight: Math.min(col.implicitHeight, maxH)
    function enter() { lights.refresh(); lights.loadScreenItems(); forceActiveFocus() }
    function openStudio() { if (lights.studioUrl) { Shell.close(); Qt.openUrlExternally(lights.studioUrl) } }
    Component.onCompleted: RoomLight.watch("room/" + screenName, true)
    Component.onDestruction: RoomLight.watch("room/" + screenName, false)

    // ------------------------------------------------------------------ bits
    component Caption: Text {
        property RicePalette pal
        property real ui: 1
        color: pal ? pal.muted : "grey"
        font.family: Tokens.font.ui
        font.weight: Font.DemiBold
        font.pixelSize: Math.round(10.5 * ui)
        font.capitalization: Font.AllUppercase
        font.letterSpacing: 0.6
    }
    // candy dots: a light's quick colours
    component Swatches: RowLayout {
        id: sw
        property RicePalette pal
        property real ui: 1
        property var colours: []           // colours to show
        property int current: -1           // the one the light shows
        signal picked(int index)
        spacing: 0
        Repeater {
            model: sw.colours
            Item {
                id: dot
                required property var modelData
                required property int index
                Layout.fillWidth: true
                implicitHeight: Math.round(26 * sw.ui)
                Rectangle {
                    anchors.centerIn: parent
                    width: Math.round(22 * sw.ui); height: width; radius: width / 2
                    gradient: Gradient {
                        GradientStop { position: 0; color: Qt.lighter(dot.modelData, 1.15) }
                        GradientStop { position: 1; color: Qt.darker(dot.modelData, 1.1) }
                    }
                    border.width: dm.containsMouse || sw.current === dot.index ? Math.round(2 * sw.ui) : 1
                    border.color: dm.containsMouse || sw.current === dot.index ? sw.pal.fg : Qt.rgba(1, 1, 1, 0.3)
                    scale: dm.pressed ? 0.88 : dm.containsMouse ? 1.1 : 1
                    Behavior on scale { NumberAnimation { duration: Tokens.fast; easing.type: Tokens.enter } }
                }
                MouseArea { id: dm; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: sw.picked(dot.index) }
            }
        }
    }

    // something the screen can show: the animation itself, playing (or the clock), its name under it
    component ShowCard: Rectangle {
        id: card
        property RicePalette pal
        property real ui: 1
        property string title: ""
        property string gif: ""
        property bool clock: false
        property bool selected: false
        signal picked()
        function u(n) { return Math.round(n * ui) }
        implicitHeight: cardCol.implicitHeight + u(14)
        radius: u(12)
        color: C.alpha(pal.fg, cm.pressed ? 0.1 : cm.containsMouse ? 0.075 : 0.04)
        border.width: selected ? u(2) : 1
        border.color: selected ? pal.primary : C.alpha(pal.edge, Tokens.alpha.outline)
        Behavior on color { ColorAnimation { duration: Tokens.fast } }
        scale: cm.pressed ? 0.97 : 1
        Behavior on scale { NumberAnimation { duration: Tokens.fast; easing.type: Tokens.enter } }
        Column {
            id: cardCol
            x: card.u(7); y: card.u(7)
            width: card.width - card.u(14)
            spacing: card.u(6)
            Rectangle {         // the screen, 4:1
                width: parent.width
                height: Math.round(width / 4)
                radius: card.u(5)
                color: "#04060b"
                clip: true
                AnimatedImage {
                    visible: !card.clock && card.gif !== ""
                    anchors.fill: parent
                    source: card.clock ? "" : card.gif
                    smooth: false
                    fillMode: Image.PreserveAspectFit
                    playing: visible && card.visible && rp.visible
                    // cache: false sets QMovie::CacheNone, which can't rewind a sequential HTTP
                    // reply at loop end and recurses infinitely in onMovieFinished(); ?v= busts updates.
                    cache: true
                }
                Text {
                    visible: card.clock
                    anchors.centerIn: parent
                    text: Qt.formatTime(clockTick.now, "hh:mm")
                    color: "#5aaaff"
                    font.family: Tokens.font.mono
                    font.pixelSize: Math.round(parent.height * 0.62)
                    Timer { id: clockTick; property date now: new Date(); interval: 10000; repeat: true; running: card.clock && rp.visible; onTriggered: now = new Date() }
                }
            }
            Text {
                width: parent.width
                text: card.title
                elide: Text.ElideRight
                color: card.selected ? card.pal.fg : card.pal.fgDim
                font.family: Tokens.font.ui
                font.weight: card.selected ? Font.DemiBold : Font.Medium
                font.pixelSize: card.u(11)
            }
        }
        MouseArea { id: cm; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: card.picked() }
    }

    // swatches from the configured local drivers (or connector defaults)
    readonly property var lampDots: lights.lampSwatches
    readonly property var stripDots: lights.stripSwatches
    readonly property color stripColour: lights.strip.color || "#ffffff"
    readonly property bool lampFree: lights.lampOn && !lights.lampFlow && !lights.lampScene          // white or colour by hand
    readonly property var syncNames: (showStrip ? [lights.stripShortLabel] : []).concat(showLamp ? [lights.lampShortLabel] : [])
        .concat(lights.extraLights.map(l => l.shortLabel))
    readonly property string syncSource: {
        if (lights.sync.screen === "theme" || !lights.sync.screen) return "the theme screen"
        const s = (lights.sync.screens || []).find(x => x.id === lights.sync.screen)
        return s ? "the " + s.label + " screen" : lights.sync.screen
    }

    Flickable {
      anchors.fill: parent
      contentWidth: width
      contentHeight: col.implicitHeight
      interactive: contentHeight > height + 1
      clip: interactive
      boundsBehavior: Flickable.StopAtBounds
    ColumnLayout {
        id: col
        width: rp.width
        spacing: rp.u(14)

        // ------------------------------------------------------------------ the room
        RowLayout {
            Layout.fillWidth: true
            spacing: rp.u(10)
            Column {
                Layout.fillWidth: true
                spacing: rp.u(1)
                Text {
                    text: lights.roomTitle
                    color: rp.pal.fg
                    font.family: Tokens.font.display
                    font.weight: Font.DemiBold
                    font.pixelSize: rp.u(18)
                }
                Text {
                    text: !lights.present ? "Away from home" : lights.anyOn
                        ? [lights.lampOn ? lights.lampShortLabel + " on" : "",
                           lights.stripOn ? lights.stripShortLabel + " on" : "",
                           lights.screenOn ? lights.displayShortLabel + " on" : ""]
                          .concat(lights.extraLights.map(l => l.on ? l.shortLabel + " on" : "")).filter(x => x).join("  ·  ")
                        : "All off"
                    color: rp.pal.muted
                    font.family: Tokens.font.ui
                    font.pixelSize: rp.u(12)
                }
            }
            Chip {
                pal: rp.pal; ui: rp.ui
                glyph: "power_settings_new"
                text: lights.anyOn ? "All off" : "All on"
                selected: lights.anyOn
                onClicked: lights.setAll(!lights.anyOn)
            }
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: rp.u(12)

            // ------------------------------------------------------------------ primary light
            ColumnLayout {
                visible: rp.showLamp
                Layout.preferredWidth: rp.colW
                Layout.maximumWidth: rp.colW
                Layout.alignment: Qt.AlignTop
                spacing: rp.u(10)
                Tile {
                    Layout.fillWidth: true
                    pal: rp.pal; ui: rp.ui
                    icon: lights.lampOn ? lights.lampIcon : lights.lampOffIcon
                    label: lights.lampLabel
                    sub: lights.lampSummary
                    on: lights.lampOn
                    onToggled: lights.setLamp(!lights.lampOn)
                }
                Level {
                    Layout.fillWidth: true
                    pal: rp.pal; ui: rp.ui
                    icon: "brightness_6"
                    label: "Light level"
                    value: lights.lampBright / 100
                    dim: !lights.lampOn
                    onMoved: v => lights.setLampBright(v * 100)
                    onIconClicked: lights.setLamp(!lights.lampOn)
                }
                Spectrum {
                    Layout.fillWidth: true
                    pal: rp.pal; ui: rp.ui
                    label: "White"
                    valueText: lights.lampCt + " K"
                    from: lights.lampKelvinMin; to: lights.lampKelvinMax; step: 100
                    value: lights.lampCt
                    engaged: rp.lampFree && lights.lampMode === "white"
                    onMoved: v => lights.setLampCt(v)
                }
                HueField {
                    Layout.fillWidth: true
                    pal: rp.pal; ui: rp.ui
                    hue: lights.lampHue; sat: lights.lampSat
                    engaged: rp.lampFree && lights.lampMode === "colour"
                    onPicked: (h, s) => lights.setLampHsv(h, s)
                }
                Swatches {
                    Layout.fillWidth: true
                    pal: rp.pal; ui: rp.ui
                    colours: rp.lampDots.map(d => Qt.hsva(d.hue / 360, d.sat / 100, 1, 1))
                    current: lights.lampMode === "colour" && rp.lampFree ? rp.lampDots.findIndex(d => d.hue === lights.lampHue && d.sat === lights.lampSat) : -1
                    onPicked: i => lights.setLampHsv(rp.lampDots[i].hue, rp.lampDots[i].sat)
                }
                Caption {
                    visible: lights.lampMoodFlows.length > 0 || lights.lampScenes.length > 0
                    pal: rp.pal; ui: rp.ui; text: "Moods"; Layout.topMargin: rp.u(2)
                }
                Flow {
                    visible: lights.lampMoodFlows.length > 0 || lights.lampScenes.length > 0
                    Layout.fillWidth: true
                    spacing: rp.u(6)
                    Repeater {
                        model: lights.lampMoodFlows
                        Chip {
                            required property var modelData
                            pal: rp.pal; ui: rp.ui; small: true
                            glyph: modelData.glyph || ""
                            text: modelData.text || modelData.id
                            selected: lights.lampFlow === modelData.id
                            onClicked: selected ? lights.stopLampFlow() : lights.startLampFlow(modelData.id)
                        }
                    }
                    Repeater {
                        model: lights.lampScenes
                        Chip {
                            required property var modelData
                            pal: rp.pal; ui: rp.ui; small: true
                            glyph: modelData.glyph || ""
                            text: modelData.text || modelData.id
                            selected: lights.lampOn && (lights.lampScene === modelData.id || (modelData.id === "night" && lights.lampMode === "night"))
                            onClicked: lights.setLampScene(modelData.id)
                        }
                    }
                }
                RowLayout {
                    visible: lights.lampAnimFlows.length > 0
                    Layout.fillWidth: true
                    Layout.topMargin: rp.u(2)
                    Caption { pal: rp.pal; ui: rp.ui; text: "Animation"; Layout.fillWidth: true }
                    Repeater {
                        model: [{ id: "calm", text: "Calm" }, { id: "normal", text: "Normal" }, { id: "lively", text: "Lively" }]
                        Text {
                            required property var modelData
                            text: modelData.text
                            color: lights.lampSpeed === modelData.id ? rp.pal.primary : spm.containsMouse ? rp.pal.fg : rp.pal.muted
                            font.family: Tokens.font.ui
                            font.weight: lights.lampSpeed === modelData.id ? Font.DemiBold : Font.Medium
                            font.pixelSize: rp.u(11)
                            MouseArea { id: spm; anchors.fill: parent; anchors.margins: -rp.u(4); hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: lights.setLampSpeed(parent.modelData.id) }
                        }
                    }
                }
                Flow {
                    visible: lights.lampAnimFlows.length > 0
                    Layout.fillWidth: true
                    spacing: rp.u(6)
                    Repeater {
                        model: lights.lampAnimFlows
                        Chip {
                            required property var modelData
                            pal: rp.pal; ui: rp.ui; small: true
                            text: modelData.text || modelData.id
                            selected: lights.lampFlow === modelData.id
                            onClicked: selected ? lights.stopLampFlow() : lights.startLampFlow(modelData.id)
                        }
                    }
                }
            }

            Rectangle {     // between the lights
                visible: rp.showLamp && (rp.showStrip || rp.showScreen)
                Layout.fillHeight: true
                Layout.preferredWidth: 1
                color: C.alpha(rp.pal.edge, Tokens.alpha.outline)
            }

            // ------------------------------------------------------------------ accent strip
            ColumnLayout {
                visible: rp.showStrip
                Layout.preferredWidth: rp.colW
                Layout.maximumWidth: rp.colW
                Layout.alignment: Qt.AlignTop
                spacing: rp.u(10)
                Tile {
                    Layout.fillWidth: true
                    pal: rp.pal; ui: rp.ui
                    icon: lights.stripTrouble ? "bluetooth_disabled" : lights.stripIcon
                    label: lights.stripLabel
                    sub: lights.stripSummary
                    on: lights.stripOn && !lights.stripTrouble
                    busy: lights.stripBusy
                    onToggled: lights.setStrip(!lights.stripOn)
                }
                // can't reach it: why, and a way to try again
                Rectangle {
                    visible: lights.stripTrouble
                    Layout.fillWidth: true
                    implicitHeight: troubleCol.implicitHeight + rp.u(20)
                    radius: rp.u(14)
                    color: C.alpha(rp.pal.warn, 0.1)
                    border.width: 1
                    border.color: C.alpha(rp.pal.warn, 0.35)
                    ColumnLayout {
                        id: troubleCol
                        x: rp.u(12); y: rp.u(10)
                        width: parent.width - rp.u(24)
                        spacing: rp.u(8)
                        Text {      // the driver says what's wrong (and that it keeps trying)
                            Layout.fillWidth: true
                            text: lights.strip.error || (lights.stripLabel + " didn't answer.")
                            wrapMode: Text.WordWrap
                            color: rp.pal.fgDim
                            font.family: Tokens.font.ui
                            font.pixelSize: rp.u(11)
                        }
                        Row {
                            spacing: rp.u(6)
                            Chip {
                                pal: rp.pal; ui: rp.ui; small: true
                                glyph: "refresh"; text: "Try again"
                                onClicked: lights.setStrip(lights.stripOn)
                            }
                            Chip {
                                visible: lights.stripStuck
                                pal: rp.pal; ui: rp.ui; small: true
                                glyph: "bluetooth_searching"; text: "Reset Bluetooth"
                                onClicked: lights.resetBluetooth()
                            }
                        }
                    }
                }
                Level {
                    Layout.fillWidth: true
                    pal: rp.pal; ui: rp.ui
                    icon: "brightness_6"
                    label: "Light level"
                    value: lights.stripBright / 100
                    dim: !lights.stripOn
                    onMoved: v => lights.setStripBright(v * 100)
                    onIconClicked: lights.setStrip(!lights.stripOn)
                }
                Spectrum {
                    Layout.fillWidth: true
                    pal: rp.pal; ui: rp.ui
                    label: "White"
                    valueText: (lights.strip.kelvin || 4000) + " K"
                    from: lights.stripKelvinMin; to: lights.stripKelvinMax; step: 100
                    value: lights.strip.kelvin || 4000
                    engaged: lights.stripOn && lights.strip.mode === "white" && !lights.sync.on
                    c0: "#ff9a3c"
                    onMoved: v => lights.setStripKelvin(v)
                }
                HueField {
                    Layout.fillWidth: true
                    pal: rp.pal; ui: rp.ui
                    hue: Math.max(0, Math.round(rp.stripColour.hsvHue * 359))
                    sat: Math.round(rp.stripColour.hsvSaturation * 100)
                    engaged: lights.stripOn && lights.strip.mode === "colour" && !lights.sync.on
                    onPicked: (h, s) => lights.setStripColour(String(Qt.hsva(h / 360, s / 100, 1, 1)))
                }
                Swatches {
                    Layout.fillWidth: true
                    pal: rp.pal; ui: rp.ui
                    colours: rp.stripDots
                    current: lights.strip.mode === "colour" && !lights.sync.on ? rp.stripDots.indexOf(String(lights.strip.color).toLowerCase()) : -1
                    onPicked: i => lights.setStripColour(rp.stripDots[i])
                }
                Caption {
                    visible: lights.stripMoods.length > 0
                    pal: rp.pal; ui: rp.ui; text: "Moods"; Layout.topMargin: rp.u(2)
                }
                Flow {
                    visible: lights.stripMoods.length > 0
                    Layout.fillWidth: true
                    spacing: rp.u(6)
                    Repeater {
                        model: lights.stripMoods
                        Chip {
                            required property var modelData
                            pal: rp.pal; ui: rp.ui; small: true
                            glyph: modelData.glyph || ""
                            text: modelData.text || ""
                            onClicked: lights.setStripLook(modelData.look)
                        }
                    }
                }
                Chip {
                    visible: lights.calibrateUrl !== ""
                    pal: rp.pal; ui: rp.ui; small: true
                    Layout.topMargin: rp.u(2)
                    glyph: "palette"; text: lights.calibrateLabel
                    onClicked: { Shell.close(); Qt.openUrlExternally(lights.calibrateUrl) }
                }
            }

            Rectangle {     // before the display
                visible: rp.showStrip && rp.showScreen
                Layout.fillHeight: true
                Layout.preferredWidth: 1
                color: C.alpha(rp.pal.edge, Tokens.alpha.outline)
            }

            // ------------------------------------------------------------------ auxiliary display
            ColumnLayout {
                visible: rp.showScreen
                Layout.preferredWidth: rp.colW
                Layout.maximumWidth: rp.colW
                Layout.alignment: Qt.AlignTop
                spacing: rp.u(10)
                Tile {
                    Layout.fillWidth: true
                    pal: rp.pal; ui: rp.ui
                    icon: lights.screenTrouble ? "bluetooth_disabled" : lights.displayIcon
                    label: lights.displayLabel
                    sub: lights.screenSummary
                    on: lights.screenOn && !lights.screenTrouble
                    busy: lights.screenBusy
                    onToggled: lights.setScreen(!lights.screenOn)
                }
                Rectangle {     // can't reach it: why, and a way to try again
                    visible: lights.screenTrouble
                    Layout.fillWidth: true
                    implicitHeight: screenTroubleCol.implicitHeight + rp.u(20)
                    radius: rp.u(14)
                    color: C.alpha(rp.pal.warn, 0.1)
                    border.width: 1
                    border.color: C.alpha(rp.pal.warn, 0.35)
                    ColumnLayout {
                        id: screenTroubleCol
                        x: rp.u(12); y: rp.u(10)
                        width: parent.width - rp.u(24)
                        spacing: rp.u(8)
                        Text {
                            Layout.fillWidth: true
                            text: (lights.screen && lights.screen.error) || (lights.displayLabel + " didn't answer.")
                            wrapMode: Text.WordWrap
                            color: rp.pal.fgDim
                            font.family: Tokens.font.ui
                            font.pixelSize: rp.u(11)
                        }
                        Chip {
                            pal: rp.pal; ui: rp.ui; small: true
                            glyph: "refresh"; text: "Try again"
                            onClicked: lights.resendScreen()
                        }
                    }
                }
                Level {
                    Layout.fillWidth: true
                    pal: rp.pal; ui: rp.ui
                    icon: "brightness_6"
                    label: "Brightness"
                    value: lights.screenBright / 100
                    dim: !lights.screenOn
                    onMoved: v => lights.setScreenBright(v * 100)
                    onIconClicked: lights.setScreen(!lights.screenOn)
                }
                Caption { pal: rp.pal; ui: rp.ui; text: "Show"; Layout.topMargin: rp.u(2) }
                GridLayout {
                    Layout.fillWidth: true
                    columns: 2
                    columnSpacing: rp.u(8)
                    rowSpacing: rp.u(8)
                    Repeater {
                        model: lights.screenItems
                        ShowCard {
                            required property var modelData
                            Layout.fillWidth: true
                            pal: rp.pal; ui: rp.ui
                            title: modelData.name
                            gif: lights.itemGif(modelData)
                            selected: lights.screenShow.item === modelData.id
                            onPicked: lights.showOnScreen(modelData.id)
                        }
                    }
                    ShowCard {
                        Layout.fillWidth: true
                        pal: rp.pal; ui: rp.ui
                        title: "Clock"
                        clock: true
                        selected: lights.screenShow.clock !== undefined
                        onPicked: lights.showClock(1)
                    }
                }
                Text {
                    visible: lights.screenItems.length === 0
                    Layout.fillWidth: true
                    text: "Items saved in your local driver's studio appear here."
                    wrapMode: Text.WordWrap
                    color: rp.pal.muted
                    font.family: Tokens.font.ui
                    font.pixelSize: rp.u(11)
                }
                Flow {
                    Layout.fillWidth: true
                    Layout.topMargin: rp.u(2)
                    spacing: rp.u(6)
                    Chip {
                        visible: lights.studioUrl !== ""
                        pal: rp.pal; ui: rp.ui; small: true
                        glyph: "brush"; text: lights.studioLabel
                        onClicked: rp.openStudio()
                    }
                    Chip {
                        pal: rp.pal; ui: rp.ui; small: true
                        glyph: "flip"; text: "Flip 180°"
                        selected: lights.screenFlipped
                        onClicked: lights.setScreenFlip(!lights.screenFlipped)
                    }
                }
            }

            // ------------------------------------------------------------------ the hub's extra lights
            Repeater {
                model: rp.extraIds
                RowLayout {
                    id: xc
                    required property string modelData
                    required property int index
                    readonly property var light: lights.extraLights.find(l => l.id === modelData) || null
                    readonly property bool first: index === 0 && !rp.showLamp && !rp.showStrip && !rp.showScreen
                    Layout.alignment: Qt.AlignTop
                    Layout.fillHeight: true
                    spacing: rp.u(12)
                    Rectangle {
                        visible: !xc.first
                        Layout.fillHeight: true
                        Layout.preferredWidth: 1
                        color: C.alpha(rp.pal.edge, Tokens.alpha.outline)
                    }
                    ColumnLayout {
                        visible: xc.light !== null
                        Layout.preferredWidth: rp.colW
                        Layout.maximumWidth: rp.colW
                        Layout.alignment: Qt.AlignTop
                        spacing: rp.u(10)
                        readonly property var l: xc.light || ({ id: "", label: "", icon: "", offIcon: "", summary: "",
                            on: false, wantOn: false, busy: false, trouble: false, unplugged: false, error: "",
                            bright: 0, speed: 50, mode: "", coloured: true, color: "#ffffff", swatches: [], effects: [] })
                        id: xcol
                        Tile {
                            Layout.fillWidth: true
                            pal: rp.pal; ui: rp.ui
                            icon: xcol.l.unplugged ? "usb_off" : xcol.l.on ? xcol.l.icon : xcol.l.offIcon
                            label: xcol.l.label
                            sub: xcol.l.summary
                            on: xcol.l.on
                            busy: xcol.l.busy
                            onToggled: if (!xcol.l.unplugged) lights.setLight(xcol.l.id, { on: !xcol.l.wantOn })
                        }
                        Rectangle {     // can't drive it: why, and a way to try again
                            visible: xcol.l.trouble
                            Layout.fillWidth: true
                            implicitHeight: xTroubleCol.implicitHeight + rp.u(20)
                            radius: rp.u(14)
                            color: C.alpha(rp.pal.warn, 0.1)
                            border.width: 1
                            border.color: C.alpha(rp.pal.warn, 0.35)
                            ColumnLayout {
                                id: xTroubleCol
                                x: rp.u(12); y: rp.u(10)
                                width: parent.width - rp.u(24)
                                spacing: rp.u(8)
                                Text {
                                    Layout.fillWidth: true
                                    text: xcol.l.error || (xcol.l.label + " didn't answer.")
                                    wrapMode: Text.WordWrap
                                    color: rp.pal.fgDim
                                    font.family: Tokens.font.ui
                                    font.pixelSize: rp.u(11)
                                }
                                Chip {
                                    pal: rp.pal; ui: rp.ui; small: true
                                    glyph: "refresh"; text: "Try again"
                                    onClicked: lights.setLight(xcol.l.id, { on: xcol.l.wantOn })
                                }
                            }
                        }
                        Level {
                            Layout.fillWidth: true
                            pal: rp.pal; ui: rp.ui
                            icon: "brightness_6"
                            label: "Light level"
                            value: xcol.l.bright / 100
                            dim: !xcol.l.on
                            onMoved: v => lights.setLightBright(xcol.l.id, v * 100)
                            onIconClicked: lights.setLight(xcol.l.id, { on: !xcol.l.wantOn })
                        }
                        HueField {
                            Layout.fillWidth: true
                            pal: rp.pal; ui: rp.ui
                            readonly property color c: xcol.l.color
                            hue: Math.max(0, Math.round(c.hsvHue * 359))
                            sat: Math.round(c.hsvSaturation * 100)
                            engaged: xcol.l.on && xcol.l.coloured && !lights.sync.on
                            onPicked: (h, s) => lights.setLight(xcol.l.id, { color: String(Qt.hsva(h / 360, s / 100, 1, 1)) })
                        }
                        Swatches {
                            Layout.fillWidth: true
                            pal: rp.pal; ui: rp.ui
                            colours: xcol.l.swatches
                            current: xcol.l.coloured && !lights.sync.on ? xcol.l.swatches.map(c => String(c).toLowerCase()).indexOf(xcol.l.color.toLowerCase()) : -1
                            onPicked: i => lights.setLight(xcol.l.id, { color: String(xcol.l.swatches[i]) })
                        }
                        RowLayout {
                            visible: xcol.l.effects.length > 0
                            Layout.fillWidth: true
                            Layout.topMargin: rp.u(2)
                            Caption { pal: rp.pal; ui: rp.ui; text: "Effect"; Layout.fillWidth: true }
                            Repeater {      // the effect's pace (a steady light has none)
                                model: xcol.l.mode === "solid" ? [] : [{ v: 25, text: "Calm" }, { v: 55, text: "Normal" }, { v: 85, text: "Lively" }]
                                Text {
                                    required property var modelData
                                    readonly property bool cur: Math.abs(xcol.l.speed - modelData.v) <= 15
                                    text: modelData.text
                                    color: cur ? rp.pal.primary : xsm.containsMouse ? rp.pal.fg : rp.pal.muted
                                    font.family: Tokens.font.ui
                                    font.weight: cur ? Font.DemiBold : Font.Medium
                                    font.pixelSize: rp.u(11)
                                    MouseArea { id: xsm; anchors.fill: parent; anchors.margins: -rp.u(4); hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: lights.setLight(xcol.l.id, { speed: parent.modelData.v }) }
                                }
                            }
                        }
                        Flow {
                            visible: xcol.l.effects.length > 0
                            Layout.fillWidth: true
                            spacing: rp.u(6)
                            Repeater {
                                model: xcol.l.effects
                                Chip {
                                    required property var modelData
                                    pal: rp.pal; ui: rp.ui; small: true
                                    glyph: modelData.glyph || ""
                                    text: modelData.text || modelData.id
                                    selected: xcol.l.on && xcol.l.mode === modelData.id
                                    onClicked: lights.setLight(xcol.l.id, { mode: modelData.id })
                                }
                            }
                        }
                    }
                }
            }
        }

        // ------------------------------------------------------------------ wallpaper colour sync
        Rectangle {
            visible: lights.roomReachable && (rp.showStrip || rp.showLamp || rp.extraIds.length > 0)
            Layout.fillWidth: true
            implicitHeight: syncCol.implicitHeight + rp.u(20)
            radius: rp.u(18)
            color: C.alpha(rp.pal.fg, 0.04)
            border.width: 1
            border.color: C.alpha(rp.pal.edge, Tokens.alpha.outline)
            ColumnLayout {
                id: syncCol
                x: rp.u(10); y: rp.u(10)
                width: parent.width - rp.u(20)
                spacing: rp.u(10)
                RowLayout {
                    Layout.fillWidth: true
                    spacing: rp.u(10)
                    Tile {
                        Layout.fillWidth: true
                        pal: rp.pal; ui: rp.ui
                        icon: "wallpaper"
                        label: "Match wallpaper"
                        sub: lights.sync.problem ? lights.sync.problem
                           : rp.syncNames.length === 0 ? "Lights follow your wallpaper's colours"
                           : rp.syncNames.join(", ").replace(/, ([^,]*)$/, " and $1")
                             + (rp.syncNames.length === 1 ? " follows " : " follow ")
                             + (lights.sync.on ? "the colours of " + rp.syncSource : "your wallpaper's colours")
                        on: lights.sync.on
                        onToggled: lights.setSync({ on: !lights.sync.on })
                    }
                    Repeater {      // what they got
                        model: lights.sync.on && lights.sync.colours
                               ? (rp.showStrip ? [{ g: lights.stripIcon, c: lights.sync.colours.strip }] : []).concat(rp.showLamp ? [{ g: lights.lampIcon, c: lights.sync.colours.lamp }] : [])
                                 .concat(lights.extraLights.filter(l => lights.sync.colours[l.id]).map(l => ({ g: l.icon, c: lights.sync.colours[l.id] })))
                               : []
                        Rectangle {
                            required property var modelData
                            implicitWidth: rp.u(30); implicitHeight: implicitWidth; radius: implicitWidth / 2
                            color: modelData.c || "transparent"
                            border.width: 1
                            border.color: Qt.rgba(1, 1, 1, 0.3)
                            Text {
                                anchors.centerIn: parent
                                text: parent.modelData.g
                                // dark ink on light colours, light ink on dark ones
                                color: Qt.color(parent.modelData.c || "#000000").hslLightness > 0.6 ? "#1a1b26" : "#ffffff"
                                font.family: Tokens.font.icons
                                font.pixelSize: rp.u(15)
                            }
                        }
                    }
                }
                Flow {
                    visible: lights.sync.on
                    Layout.fillWidth: true
                    spacing: rp.u(6)
                    Repeater {
                        model: [{ id: "theme", label: "Theme screen" }].concat(lights.sync.screens || [])
                        Chip {
                            required property var modelData
                            pal: rp.pal; ui: rp.ui; small: true
                            glyph: modelData.id === "theme" ? "auto_awesome" : "desktop_windows"
                            text: modelData.label
                            selected: lights.sync.screen === modelData.id
                            onClicked: lights.setSync({ screen: modelData.id })
                        }
                    }
                    Item { width: rp.u(10); height: 1 }
                    Repeater {
                        model: [{ vivid: false, label: "Soft" }, { vivid: true, label: "Vivid" }]
                        Chip {
                            required property var modelData
                            pal: rp.pal; ui: rp.ui; small: true
                            text: modelData.label
                            selected: lights.sync.vivid === modelData.vivid
                            onClicked: lights.setSync({ vivid: modelData.vivid })
                        }
                    }
                }
            }
        }

        // ------------------------------------------------------------------ neither answers
        Text {
            visible: rp.columns === 0
            Layout.fillWidth: true
            text: lights.roomProblem || lights.lampProblem || "Looking for the lights…"
            wrapMode: Text.WordWrap
            color: rp.pal.muted
            font.family: Tokens.font.ui
            font.pixelSize: rp.u(13)
        }
    }
    }
}
