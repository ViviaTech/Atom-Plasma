// Atom › Controller page matching studies/settings-final.html.
// Edits stage into AtomBackend.dirty and commit via the footer's explicit Apply pill.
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
    readonly property bool twoCols: width >= 960
    readonly property string curMode: String(padData.mode || "auto").toLowerCase()
    readonly property string curOskPos: String(padData.oskPosition || "bottom").toLowerCase()

    readonly property var modeTiles: [
        { id: "auto", title: "Automatic", sub: "Games get the pad", glyph: "sports_esports" },
        { id: "desktop", title: "Desktop", sub: "Always the desktop", glyph: "mouse" },
        { id: "game", title: "Game", sub: "Left to the game", glyph: "stadia_controller" }
    ]

    readonly property var buttonMap: [
        { keys: ["A"], desc: "Click · Enter after the D-pad" },
        { keys: ["B"], desc: "Esc" },
        { keys: ["X"], desc: "Right click · Menu" },
        { keys: ["Y"], desc: "On-screen keyboard" },
        { keys: ["LB", "RB"], desc: "Previous / next tab" },
        { keys: ["LT", "RT"], desc: "Back / forward" },
        { keys: ["View"], desc: "Every window" },
        { keys: ["Menu"], desc: "The window before" },
        { keys: ["Guide"], desc: "The launcher · held: power" },
        { keys: ["Share"], desc: "A screenshot" }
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
                            help: "View + Menu held for a second switches game mode anywhere."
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

                GridLayout {
                    Layout.fillWidth: true
                    Layout.maximumWidth: 1000
                    Layout.topMargin: 20
                    columns: 2
                    columnSpacing: 40
                    rowSpacing: 12

                    Repeater {
                        model: padPage.buttonMap
                        delegate: RowLayout {
                            required property var modelData
                            Layout.fillWidth: true
                            spacing: 14

                            Row {
                                Layout.preferredWidth: 78
                                spacing: 4

                                Repeater {
                                    model: modelData.keys
                                    delegate: Rectangle {
                                        required property string modelData
                                        readonly property bool isWideBadge: modelData.length > 1
                                        width: Math.max(isWideBadge ? 30 : 24, bLab.implicitWidth + 10)
                                        height: 24
                                        radius: isWideBadge ? 7 : 12
                                        color: Skin.glass2 ?? Qt.rgba(1, 1, 1, 0.12)
                                        border.width: 1.2
                                        border.color: C.alpha(Skin.ink ?? "#e6e8f0", 0.45)

                                        Text {
                                            id: bLab
                                            anchors.centerIn: parent
                                            text: modelData
                                            color: Skin.ink ?? "#e6e8f0"
                                            font.family: Skin.uiFont || "Inter"
                                            font.pixelSize: 12
                                            font.weight: Font.Bold
                                        }
                                    }
                                }
                            }

                            Text {
                                Layout.fillWidth: true
                                text: modelData.desc
                                color: Skin.ink2 ?? "#a9b1d6"
                                font.family: Skin.uiFont || "Inter"
                                font.pixelSize: 15
                                elide: Text.ElideRight
                            }
                        }
                    }
                }

                Rectangle {
                    Layout.fillWidth: true
                    Layout.maximumWidth: 1000
                    Layout.topMargin: 18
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
    }
}
