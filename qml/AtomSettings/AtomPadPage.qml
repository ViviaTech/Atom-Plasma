// Atom › Game Keeper page (was Controller; matching studies/settings-final.html): the controller, then Steam games.
// Edits stage into AtomBackend.dirty and commit via the footer's explicit Apply pill.
// It's also where people learn the controller: the View + Menu card on top and the button lists
// (keep them in step with bin/pad.py's docstring and the launcher's onButton). Steam games: Game Keeper's
// options (atom/gamekeeper/options.py has the same keys and defaults) and the games handed over to it.
import QtQuick
import QtQuick.Layouts
import AtomSkin 1.0
import AtomSettingsBackend 1.0
import Rice
import "controls"

Item {
    id: padPage

    required property var nav

    readonly property var padData: AtomBackend.pad || ({})
    readonly property var keeper: AtomBackend.keeper || ({})
    readonly property string keeperLine: {
        const parts = [];
        const tools = padPage.keeper.proton || [];
        const latest = tools.find(t => t.role === "latest") || tools[0];
        if (latest)
            parts.push(latest.name + " " + latest.version);
        if (padPage.keeper.driver)
            parts.push("NVIDIA " + padPage.keeper.driver);
        if (padPage.keeper.lastCheck)
            parts.push("checked " + padPage.keeper.lastCheck);
        return parts.join("  ·  ");
    }
    readonly property bool twoCols: width >= 960
    readonly property string curMode: String(padData.mode || "auto").toLowerCase()
    readonly property string curOskPos: String(padData.oskPosition || "bottom").toLowerCase()

    readonly property var modeTiles: [
        { id: "auto", title: "Automatic", sub: "Games get the pad", glyph: "sports_esports" },
        { id: "desktop", title: "Desktop", sub: "Always the desktop", glyph: "mouse" },
        { id: "game", title: "Game", sub: "Left to the game", glyph: "stadia_controller" }
    ]

    readonly property string modeHelp: "Every window's usual mode. View + Menu held for a second switches the window in front."

    // What each button does, by where you are ("+" joins a chord's buttons)
    readonly property var buttonGroups: [
        { title: "ON THE DESKTOP", note: "", rows: [
            { keys: ["LS"], desc: "The pointer · click the stick: slow and precise" },
            { keys: ["RS"], desc: "Scrolling, both ways · click: middle click" },
            { keys: ["D-pad"], desc: "Arrow keys" },
            { keys: ["A"], desc: "Click · Enter after the D-pad" },
            { keys: ["B"], desc: "Esc" },
            { keys: ["X"], desc: "Right click · Menu key after the D-pad" },
            { keys: ["Y"], desc: "On-screen keyboard" },
            { keys: ["LB", "RB"], desc: "Previous / next tab" },
            { keys: ["LT", "RT"], desc: "Back / forward" },
            { keys: ["View"], desc: "Every window (Overview)" },
            { keys: ["Menu"], desc: "The window before (Alt+Tab)" },
            { keys: ["Guide"], desc: "The launcher · held: the power page" },
            { keys: ["Share"], desc: "A screenshot" },
            { keys: ["View", "+", "Menu"], desc: "Held 1 s: game mode for this window" }
        ] },
        { title: "IN A GAME", note: "Steam, Proton and Wine, Lutris, Heroic and gamescope games get the controller to themselves. Atom only listens for these:", rows: [
            { keys: ["Guide"], desc: "Held: the launcher (the game steps aside)" },
            { keys: ["View", "+", "Menu"], desc: "Held 1 s: desktop mode for this window" }
        ] },
        { title: "ON-SCREEN KEYBOARD", note: "", rows: [
            { keys: ["D-pad"], desc: "Walk the keys" },
            { keys: ["A"], desc: "Type the key" },
            { keys: ["B"], desc: "Hide the keyboard" },
            { keys: ["X"], desc: "Backspace" },
            { keys: ["Y"], desc: "Space" },
            { keys: ["LB", "RB"], desc: "Move the text cursor" },
            { keys: ["LT"], desc: "Shift" },
            { keys: ["RT"], desc: "The next set of keys" },
            { keys: ["View"], desc: "Move it to the top or the bottom" },
            { keys: ["Menu"], desc: "Enter" }
        ] },
        { title: "IN THE LAUNCHER", note: "", rows: [
            { keys: ["D-pad"], desc: "Move (the left stick too)" },
            { keys: ["A"], desc: "Open" },
            { keys: ["B"], desc: "Back · close" },
            { keys: ["X"], desc: "Options for the app" },
            { keys: ["LB", "RB"], desc: "Previous / next page" },
            { keys: ["Y"], desc: "The Theme page" },
            { keys: ["View"], desc: "Atom Manager" },
            { keys: ["Menu"], desc: "The top bar (Atom's style)" },
            { keys: ["Guide"], desc: "Close · held: the power page" }
        ] }
    ]

    // A controller button's name in a little keycap
    // A Game Keeper option: a row with its toggle (inline components see no ids of this file: all comes in)
    component KeeperRow: AtomListRow {
        id: keeperRow
        required property string opt
        Layout.fillWidth: true
        Layout.maximumWidth: 1000
        quiet: true

        AtomToggle {
            anchors.verticalCenter: parent.verticalCenter
            nav: keeperRow.nav
            fkey: "keeper:" + keeperRow.opt
            tip: keeperRow.title
            help: keeperRow.subtitle
            checked: (AtomBackend.keeper || {})[keeperRow.opt] === true
            sectionItem: keeperRow.sectionItem
            onToggled: nextVal => AtomBackend.setKeeperOption(keeperRow.opt, nextVal)
        }
    }

    component KeeperHeading: ColumnLayout {
        id: keeperHeading
        property string text: ""
        property string note: ""
        Layout.fillWidth: true
        Layout.maximumWidth: 1000
        Layout.topMargin: 26
        Layout.bottomMargin: 6
        spacing: 6

        Text {
            text: keeperHeading.text
            color: Skin.ink2 ?? "#a9b1d6"
            font.family: Skin.uiFont || "Inter"
            font.pixelSize: 12
            font.weight: Font.DemiBold
            font.letterSpacing: 1.15
        }

        Text {
            Layout.fillWidth: true
            visible: keeperHeading.note.length > 0
            text: keeperHeading.note
            color: Skin.ink2 ?? "#a9b1d6"
            font.family: Skin.uiFont || "Inter"
            font.pixelSize: 14
            lineHeight: 1.35
            wrapMode: Text.WordWrap
        }
    }

    component KeyBadge: Rectangle {
        property string label: ""
        property bool big: false
        readonly property bool word: label.length > 1
        width: Math.max(word ? (big ? 44 : 30) : (big ? 34 : 24), badgeText.implicitWidth + (big ? 20 : 10))
        height: big ? 34 : 24
        radius: word ? (big ? 10 : 7) : height / 2
        color: Skin.glass2 ?? Qt.rgba(1, 1, 1, 0.12)
        border.width: 1.2
        border.color: C.alpha(Skin.ink ?? "#e6e8f0", 0.45)

        Text {
            id: badgeText
            anchors.centerIn: parent
            text: parent.label
            color: Skin.ink ?? "#e6e8f0"
            font.family: Skin.uiFont || "Inter"
            font.pixelSize: parent.big ? 15 : 12
            font.weight: Font.Bold
        }
    }

    // A row of keycaps ("+" between a chord's buttons)
    component KeyCombo: Row {
        property var keys: []
        property bool big: false
        spacing: big ? 8 : 4

        Repeater {
            model: parent.keys
            delegate: Item {
                required property string modelData
                readonly property bool join: modelData === "+"
                width: join ? plusText.implicitWidth + 2 : badge.width
                height: badge.height

                Text {
                    id: plusText
                    visible: parent.join
                    anchors.centerIn: parent
                    text: "+"
                    color: Skin.ink2 ?? "#a9b1d6"
                    font.family: Skin.uiFont || "Inter"
                    font.pixelSize: badge.big ? 18 : 13
                    font.weight: Font.DemiBold
                }

                KeyBadge {
                    id: badge
                    visible: !parent.join
                    big: parent.parent.big
                    label: parent.join ? "" : parent.modelData
                }
            }
        }
    }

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

        // The one thing to know: View + Menu gives the pointer back (and the controller back to the game)
        Rectangle {
            id: switchCard
            Layout.fillWidth: true
            Layout.maximumWidth: 1000
            Layout.topMargin: 34
            implicitHeight: switchRow.implicitHeight + 48
            radius: 18
            color: Skin.panel ?? Qt.rgba(0.08, 0.08, 0.12, 0.52)
            border.width: 1
            border.color: Skin.rim ?? Qt.rgba(1, 1, 1, 0.11)

            GridLayout {
                id: switchRow
                anchors {
                    left: parent.left
                    right: parent.right
                    verticalCenter: parent.verticalCenter
                    leftMargin: 26
                    rightMargin: 26
                }
                columns: padPage.width >= 640 ? 2 : 1
                columnSpacing: 30
                rowSpacing: 18

                ColumnLayout {
                    Layout.alignment: Qt.AlignVCenter | Qt.AlignHCenter
                    spacing: 10

                    KeyCombo {
                        Layout.alignment: Qt.AlignHCenter
                        keys: ["View", "+", "Menu"]
                        big: true
                    }

                    Text {
                        Layout.alignment: Qt.AlignHCenter
                        text: "HOLD 1 SECOND"
                        color: Skin.ink2 ?? "#a9b1d6"
                        font.family: Skin.uiFont || "Inter"
                        font.pixelSize: 12
                        font.weight: Font.DemiBold
                        font.letterSpacing: 1.15
                    }
                }

                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 8

                    Text {
                        Layout.fillWidth: true
                        text: "Switch between the game and the desktop"
                        color: Skin.ink ?? "#e6e8f0"
                        font.family: Skin.wideFont || "Hubot Sans"
                        font.pixelSize: 20
                        font.weight: Font.DemiBold
                        font.variableAxes: ({ "wdth": 108, "wght": 600 })
                        wrapMode: Text.WordWrap
                    }

                    Text {
                        Layout.fillWidth: true
                        text: "A game in front has the controller to itself. Hold View and Menu together to get the pointer back: for a game's launcher (Play, Options…), or a game that froze (reach the bar, close it, pick another window). Hold them again to give the controller back to the game."
                        color: Skin.ink2 ?? "#a9b1d6"
                        font.family: Skin.uiFont || "Inter"
                        font.pixelSize: 15
                        lineHeight: 1.4
                        wrapMode: Text.WordWrap
                    }

                    Text {
                        Layout.fillWidth: true
                        text: "Only that window switches, until it closes: the game a launcher starts gets the controller as usual. The same hold gives the controller to a game Atom didn't recognise."
                        color: Skin.ink2 ?? "#a9b1d6"
                        opacity: 0.8
                        font.family: Skin.uiFont || "Inter"
                        font.pixelSize: 13
                        lineHeight: 1.35
                        wrapMode: Text.WordWrap
                    }
                }
            }
        }

        // Section 1: Mode
        Item {
            id: secMode
            Layout.fillWidth: true
            Layout.topMargin: 34
            implicitHeight: modeCol.implicitHeight

            ColumnLayout {
                id: modeCol
                anchors {
                    left: parent.left
                    right: parent.right
                    top: parent.top
                }
                spacing: 16

                Text {
                    text: "Mode"
                    color: Skin.ink ?? "#e6e8f0"
                    font.family: Skin.wideFont || "Hubot Sans"
                    font.pixelSize: 24
                    font.weight: Font.DemiBold
                    font.variableAxes: ({ "wdth": 108, "wght": 600 })
                }

                Flow {
                    Layout.fillWidth: true
                    spacing: 14

                    Repeater {
                        model: padPage.modeTiles
                        delegate: AtomTile {
                            required property var modelData
                            nav: padPage.nav
                            fkey: "pad:mode:" + modelData.id
                            title: modelData.title
                            subtitle: modelData.sub
                            glyph: modelData.glyph
                            help: padPage.modeHelp
                            selected: padPage.curMode === modelData.id
                            groupTag: "pad:mode"
                            sectionItem: secMode
                            onChosen: AtomBackend.setPadOption("mode", modelData.id)
                        }
                    }
                }
            }
        }

        // Section 2: Sticks
        Item {
            id: secSticks
            Layout.fillWidth: true
            Layout.topMargin: 34
            implicitHeight: sticksCol.implicitHeight

            ColumnLayout {
                id: sticksCol
                anchors {
                    left: parent.left
                    right: parent.right
                    top: parent.top
                }
                spacing: 0

                Text {
                    text: "Sticks"
                    color: Skin.ink ?? "#e6e8f0"
                    font.family: Skin.wideFont || "Hubot Sans"
                    font.pixelSize: 24
                    font.weight: Font.DemiBold
                    font.variableAxes: ({ "wdth": 108, "wght": 600 })
                }

                // Pointer speed
                Row {
                    Layout.topMargin: 22
                    Layout.bottomMargin: 11
                    spacing: 10
                    Text {
                        text: "POINTER"
                        color: Skin.ink2 ?? "#a9b1d6"
                        font.family: Skin.uiFont || "Inter"
                        font.pixelSize: 12
                        font.weight: Font.DemiBold
                        font.letterSpacing: 1.15
                    }
                    Text {
                        text: "left stick at full tilt"
                        color: Skin.ink2 ?? "#a9b1d6"
                        opacity: 0.85
                        font.family: Skin.uiFont || "Inter"
                        font.pixelSize: 12
                    }
                }

                AtomRuler {
                    Layout.fillWidth: true
                    Layout.maximumWidth: 760
                    nav: padPage.nav
                    fkey: "pad:speed"
                    tip: "Pointer"
                    help: "Left stick speed at full tilt."
                    value: Number(padPage.padData.speed ?? 1700)
                    minValue: 600
                    maxValue: 3000
                    step: 100
                    unitSuffix: " px/s"
                    defaultNote: "Usual 1700"
                    sectionItem: secSticks
                    onAdjusted: val => AtomBackend.setPadOption("speed", Math.round(val))
                }

                // Scrolling
                Row {
                    Layout.topMargin: 22
                    Layout.bottomMargin: 11
                    spacing: 10
                    Text {
                        text: "SCROLLING"
                        color: Skin.ink2 ?? "#a9b1d6"
                        font.family: Skin.uiFont || "Inter"
                        font.pixelSize: 12
                        font.weight: Font.DemiBold
                        font.letterSpacing: 1.15
                    }
                    Text {
                        text: "right stick"
                        color: Skin.ink2 ?? "#a9b1d6"
                        opacity: 0.85
                        font.family: Skin.uiFont || "Inter"
                        font.pixelSize: 12
                    }
                }

                AtomRuler {
                    Layout.fillWidth: true
                    Layout.maximumWidth: 760
                    nav: padPage.nav
                    fkey: "pad:scroll"
                    tip: "Scrolling"
                    help: "Right stick scroll speed."
                    value: Number(padPage.padData.scroll ?? 18)
                    minValue: 6
                    maxValue: 40
                    step: 1
                    unitSuffix: "/s"
                    defaultNote: "Usual 18"
                    sectionItem: secSticks
                    onAdjusted: val => AtomBackend.setPadOption("scroll", Math.round(val))
                }

                // Dead zone
                Row {
                    Layout.topMargin: 22
                    Layout.bottomMargin: 11
                    spacing: 10
                    Text {
                        text: "DEAD ZONE"
                        color: Skin.ink2 ?? "#a9b1d6"
                        font.family: Skin.uiFont || "Inter"
                        font.pixelSize: 12
                        font.weight: Font.DemiBold
                        font.letterSpacing: 1.15
                    }
                    Text {
                        text: "how far before it moves"
                        color: Skin.ink2 ?? "#a9b1d6"
                        opacity: 0.85
                        font.family: Skin.uiFont || "Inter"
                        font.pixelSize: 12
                    }
                }

                AtomRuler {
                    Layout.fillWidth: true
                    Layout.maximumWidth: 760
                    nav: padPage.nav
                    fkey: "pad:deadzone"
                    tip: "Dead zone"
                    help: "Ignore small stick drift below this threshold."
                    value: Number(padPage.padData.deadzone ?? 0.14)
                    minValue: 0.05
                    maxValue: 0.30
                    step: 0.01
                    decimals: 2
                    unitSuffix: ""
                    defaultNote: "Usual 0.14"
                    sectionItem: secSticks
                    onAdjusted: val => AtomBackend.setPadOption("deadzone", Number(val.toFixed(2)))
                }
            }
        }

        // Section 3: On-screen keyboard
        Item {
            id: secOsk
            Layout.fillWidth: true
            Layout.topMargin: 34
            implicitHeight: oskCol.implicitHeight

            ColumnLayout {
                id: oskCol
                anchors {
                    left: parent.left
                    right: parent.right
                    top: parent.top
                }
                spacing: 0

                Text {
                    text: "On-screen keyboard"
                    color: Skin.ink ?? "#e6e8f0"
                    font.family: Skin.wideFont || "Hubot Sans"
                    font.pixelSize: 24
                    font.weight: Font.DemiBold
                    font.variableAxes: ({ "wdth": 108, "wght": 600 })
                }

                GridLayout {
                    Layout.fillWidth: true
                    Layout.topMargin: 4
                    columns: padPage.twoCols ? 2 : 1
                    columnSpacing: 44
                    rowSpacing: 0

                    ColumnLayout {
                        Layout.fillWidth: true
                        Layout.alignment: Qt.AlignTop | Qt.AlignLeft
                        spacing: 0

                        Text {
                            Layout.topMargin: 22
                            Layout.bottomMargin: 11
                            text: "COMES UP"
                            color: Skin.ink2 ?? "#a9b1d6"
                            font.family: Skin.uiFont || "Inter"
                            font.pixelSize: 12
                            font.weight: Font.DemiBold
                            font.letterSpacing: 1.15
                        }

                        AtomToggle {
                            nav: padPage.nav
                            fkey: "pad:oskAuto"
                            tip: "Comes up"
                            help: "Shows the on-screen keyboard when a text field takes focus after pad input."
                            text: "When a text field takes the focus"
                            checked: padPage.padData.oskAuto !== false
                            sectionItem: secOsk
                            onToggled: nextVal => AtomBackend.setPadOption("oskAuto", nextVal)
                        }
                    }

                    ColumnLayout {
                        Layout.fillWidth: true
                        Layout.alignment: Qt.AlignTop | Qt.AlignLeft
                        spacing: 0

                        Text {
                            Layout.topMargin: 22
                            Layout.bottomMargin: 11
                            text: "STARTS AT"
                            color: Skin.ink2 ?? "#a9b1d6"
                            font.family: Skin.uiFont || "Inter"
                            font.pixelSize: 12
                            font.weight: Font.DemiBold
                            font.letterSpacing: 1.15
                        }

                        Flow {
                            Layout.fillWidth: true
                            spacing: 10

                            AtomChip {
                                nav: padPage.nav
                                fkey: "pad:oskPos:bottom"
                                text: "The bottom"
                                selected: padPage.curOskPos !== "top"
                                groupTag: "pad:oskPos"
                                sectionItem: secOsk
                                onChosen: AtomBackend.setPadOption("oskPosition", "bottom")
                            }

                            AtomChip {
                                nav: padPage.nav
                                fkey: "pad:oskPos:top"
                                text: "The top"
                                selected: padPage.curOskPos === "top"
                                groupTag: "pad:oskPos"
                                sectionItem: secOsk
                                onChosen: AtomBackend.setPadOption("oskPosition", "top")
                            }
                        }
                    }
                }
            }
        }

        // Section 4: Buttons map + Steam Input note
        Item {
            id: secButtons
            Layout.fillWidth: true
            Layout.topMargin: 34
            implicitHeight: btnCol.implicitHeight

            ColumnLayout {
                id: btnCol
                anchors {
                    left: parent.left
                    right: parent.right
                    top: parent.top
                }
                spacing: 0

                Text {
                    text: "Buttons"
                    color: Skin.ink ?? "#e6e8f0"
                    font.family: Skin.wideFont || "Hubot Sans"
                    font.pixelSize: 24
                    font.weight: Font.DemiBold
                    font.variableAxes: ({ "wdth": 108, "wght": 600 })
                }

                Repeater {
                    model: padPage.buttonGroups
                    delegate: ColumnLayout {
                        id: group
                        required property var modelData
                        Layout.fillWidth: true
                        Layout.maximumWidth: 1000
                        spacing: 0

                        Text {
                            Layout.topMargin: 22
                            Layout.bottomMargin: group.modelData.note ? 6 : 14
                            text: group.modelData.title
                            color: Skin.ink2 ?? "#a9b1d6"
                            font.family: Skin.uiFont || "Inter"
                            font.pixelSize: 12
                            font.weight: Font.DemiBold
                            font.letterSpacing: 1.15
                        }

                        Text {
                            visible: !!group.modelData.note
                            Layout.fillWidth: true
                            Layout.bottomMargin: 14
                            text: group.modelData.note || ""
                            color: Skin.ink2 ?? "#a9b1d6"
                            opacity: 0.85
                            font.family: Skin.uiFont || "Inter"
                            font.pixelSize: 13
                            lineHeight: 1.35
                            wrapMode: Text.WordWrap
                        }

                        GridLayout {
                            Layout.fillWidth: true
                            columns: padPage.twoCols ? 2 : 1
                            columnSpacing: 40
                            rowSpacing: 12

                            Repeater {
                                model: group.modelData.rows
                                delegate: RowLayout {
                                    required property var modelData
                                    Layout.fillWidth: true
                                    Layout.preferredWidth: 1          // (equal columns, whatever the text)
                                    spacing: 14

                                    KeyCombo {
                                        Layout.preferredWidth: 108       // (one column on every list: fits View + Menu)
                                        Layout.alignment: Qt.AlignVCenter
                                        keys: modelData.keys
                                    }

                                    Text {
                                        Layout.fillWidth: true
                                        text: modelData.desc
                                        color: Skin.ink2 ?? "#a9b1d6"
                                        font.family: Skin.uiFont || "Inter"
                                        font.pixelSize: 15
                                        wrapMode: Text.WordWrap
                                    }
                                }
                            }
                        }
                    }
                }

                Rectangle {
                    Layout.fillWidth: true
                    Layout.maximumWidth: 1000
                    Layout.topMargin: 26
                    implicitHeight: steamNoteRow.implicitHeight + 32
                    radius: 16
                    color: Skin.panel ?? Qt.rgba(0.08, 0.08, 0.12, 0.52)
                    border.width: 1
                    border.color: Skin.rim ?? Qt.rgba(1, 1, 1, 0.11)

                    RowLayout {
                        id: steamNoteRow
                        anchors {
                            left: parent.left
                            right: parent.right
                            verticalCenter: parent.verticalCenter
                            leftMargin: 18
                            rightMargin: 18
                        }
                        spacing: 14

                        Text {
                            Layout.alignment: Qt.AlignTop
                            text: "info"
                            color: Skin.ink ?? "#e6e8f0"
                            font.family: Skin.iconFont || "Material Symbols Rounded"
                            font.pixelSize: 22
                            font.variableAxes: ({ "opsz": 24, "wght": 400 })
                        }

                        Text {
                            Layout.fillWidth: true
                            text: "Steam Input's Desktop Layout doubles the pointer while Steam runs: turn it off in Steam's controller settings."
                            color: Skin.ink2 ?? "#a9b1d6"
                            font.family: Skin.uiFont || "Inter"
                            font.pixelSize: 15
                            lineHeight: 1.4
                            wrapMode: Text.WordWrap
                        }
                    }
                }
            }
        }

        // Section 5: Steam games (Game Keeper's tuning: atom/gamekeeper; options.py has the same keys)
        Item {
            id: secKeeper
            Layout.fillWidth: true
            Layout.topMargin: 44
            implicitHeight: keeperCol.implicitHeight

            ColumnLayout {
                id: keeperCol
                anchors {
                    left: parent.left
                    right: parent.right
                    top: parent.top
                }
                spacing: 0

                Text {
                    text: "Steam games"
                    color: Skin.ink ?? "#e6e8f0"
                    font.family: Skin.wideFont || "Hubot Sans"
                    font.pixelSize: 24
                    font.weight: Font.DemiBold
                    font.variableAxes: ({ "wdth": 108, "wght": 600 })
                }

                Text {
                    Layout.fillWidth: true
                    Layout.maximumWidth: 1000
                    Layout.topMargin: 8
                    text: padPage.keeper.steam === true
                        ? "Game Keeper watches Steam's Proton builds and shader caches, and tunes the games you hand over to it."
                          + (padPage.keeperLine.length > 0 ? "\n" + padPage.keeperLine : "")
                        : "Steam isn't installed here: these wait for it."
                    color: Skin.ink2 ?? "#a9b1d6"
                    font.family: Skin.uiFont || "Inter"
                    font.pixelSize: 15
                    lineHeight: 1.4
                    wrapMode: Text.WordWrap
                }

                KeeperHeading { text: "WATCHING" }

                KeeperRow {
                    nav: padPage.nav
                    sectionItem: secKeeper
                    opt: "notify"
                    glyph: "notifications"
                    title: "Notifications"
                    subtitle: "Tell me what Game Keeper finds or does"
                }

                KeeperRow {
                    nav: padPage.nav
                    sectionItem: secKeeper
                    opt: "driverNotice"
                    glyph: "memory"
                    title: "Driver changes"
                    subtitle: "Say when the GPU driver changed: games compile their shaders again"
                }

                KeeperRow {
                    nav: padPage.nav
                    sectionItem: secKeeper
                    opt: "cacheWatch"
                    glyph: "cached"
                    title: "Steam's shader cache"
                    subtitle: "NVIDIA: Steam's cache breaks past 4 GiB. Say so, and give games handed over their own"
                }

                KeeperHeading { text: "OPT-IN"; note: "Off until you switch them on: they change things outside Atom." }

                KeeperRow {
                    nav: padPage.nav
                    sectionItem: secKeeper
                    opt: "protonAutoupdate"
                    glyph: "system_update_alt"
                    title: "Keep DW-Proton up to date"
                    subtitle: "Installs each new release from dawn.wine; the one before stays as DW-Proton Previous"
                }

                KeeperRow {
                    visible: padPage.keeper.nvidia === true
                    nav: padPage.nav
                    sectionItem: secKeeper
                    opt: "nvidiaCacheEnv"
                    glyph: "sd_card"
                    title: "Bigger NVIDIA shader cache"
                    subtitle: "12 GB and never pruned, for every app (from the next login)"
                }

                KeeperHeading {
                    text: "GAMES HANDED OVER"
                    note: "Games whose Steam launch options start with gamekeeper run %command%. To hand one over, run gamekeeper adopt and the game's app id (it waits for Steam to close)."
                }

                KeeperRow {
                    nav: padPage.nav
                    sectionItem: secKeeper
                    opt: "performance"
                    glyph: "bolt"
                    title: "Performance mode"
                    subtitle: "The performance power profile while playing (CachyOS game-performance)"
                }

                KeeperRow {
                    nav: padPage.nav
                    sectionItem: secKeeper
                    opt: "sessionLog"
                    glyph: "monitoring"
                    title: "Session log"
                    subtitle: "GPU heat and clocks, CPU, shader compiling: gamekeeper report"
                }

                KeeperRow {
                    nav: padPage.nav
                    sectionItem: secKeeper
                    opt: "fpsLog"
                    glyph: "speed"
                    title: "FPS log"
                    subtitle: "Frame times through MangoHud, its overlay kept invisible"
                }

                Repeater {
                    model: padPage.keeper.games || []
                    delegate: AtomListRow {
                        required property var modelData
                        Layout.fillWidth: true
                        Layout.maximumWidth: 1000
                        nav: padPage.nav
                        quiet: true
                        glyph: "sports_esports"
                        title: modelData.name || modelData.appid
                        subtitle: modelData.last ? "Last time: " + modelData.last : "No session yet"
                        valueText: modelData.queued ? "Waits for Steam to close"
                            : (modelData.handed ? (modelData.cache || "") : "Not in its launch options")
                        valueSub: modelData.queued ? (modelData.cache || "") : ""
                        sectionItem: secKeeper
                    }
                }
            }
        }
    }
}
