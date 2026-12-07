// Atom Door page (Theme & Atom Manager) matching guide/10-door.jpg & settings-final.html .door.
// Doors open pages that live inside the launcher via AtomBackend.openThemeDoor / openManagerDoor.
import QtQuick
import QtQuick.Layouts
import QtQuick.Effects
import AtomSkin 1.0
import AtomSettingsBackend 1.0
import "controls"

Item {
    id: doorPage

    required property var nav
    required property string doorId       // "atom_theme" | "atom_manager"

    readonly property bool isTheme: doorId === "atom_theme"
    readonly property var doorsData: AtomBackend.doors || ({})
    readonly property string shotPath: {
        const raw = doorsData.themeShot || Host.themeShotPath || ""
        if (!raw) return ""
        return raw.indexOf("://") >= 0 ? raw : ("file://" + raw)
    }

    readonly property var themeParts: (doorsData.theme && doorsData.theme.parts && doorsData.theme.parts.length)
        ? doorsData.theme.parts
        : [
            { tab: "walls", glyph: "image", name: "Wallpapers", desc: "Every screen's picture, from yours or wallhaven" },
            { tab: "colours", glyph: "palette", name: "Colours", desc: "Automatic from the wallpaper, or yours" },
            { tab: "looks", glyph: "bookmarks", name: "Saved looks", desc: "Themes to come back to" },
            { tab: "launcher", glyph: "apps", name: "Launcher", desc: "Its style, size and backdrop" },
            { tab: "desktop", glyph: "desktop_windows", name: "Desktop", desc: "The bar, the top bar, the desk" },
            { tab: "lights", glyph: "keyboard", name: "Lighting", desc: "The keyboards' colours" },
            { tab: "modules", glyph: "extension", name: "Misc Modules", desc: doorsData.optionalSummary || "Optional & custom desktop extensions" }
        ]

    readonly property var managerCards: [
        { section: "updates", glyph: "update", name: "Updates", desc: doorsData.updateState || ("Stable channel · " + (doorsData.version || "1.1.5") + " · up to date") },
        { section: "health", glyph: "health_and_safety", name: "Health", desc: doorsData.healthState || "Every check passes" },
        { section: "credits", glyph: "favorite", name: "Credits", desc: "Who made Atom, what it stands on" },
        { section: "system", glyph: "memory", name: "System", desc: "This machine, ready for a bug report" }
    ]

    implicitWidth: 1000
    implicitHeight: doorRow.implicitHeight + 26

    RowLayout {
        id: doorRow
        anchors {
            left: parent.left
            right: parent.right
            top: parent.top
            topMargin: 26
        }
        spacing: 36

        // Left column: Theme page screenshot OR Manager 2x2 cards
        Item {
            Layout.fillWidth: true
            Layout.minimumWidth: 260
            Layout.alignment: Qt.AlignTop
            implicitWidth: 640
            implicitHeight: doorPage.isTheme ? shotFrame.implicitHeight : mgrGrid.implicitHeight

            // Theme preview screenshot (Image + MultiEffect mask, NEVER ShadowedTexture)
            Item {
                id: shotFrame
                visible: doorPage.isTheme
                anchors {
                    left: parent.left
                    right: parent.right
                    top: parent.top
                }
                implicitHeight: Math.round(width * 0.5625)
                height: implicitHeight

                RectangularShadow {
                    anchors.fill: parent
                    radius: 20
                    blur: 42
                    offset.y: 16
                    color: Qt.rgba(0, 0, 0, 0.36)
                }

                Rectangle {
                    anchors.fill: parent
                    radius: 20
                    color: Skin.panel ?? Qt.rgba(0.08, 0.08, 0.12, 0.52)
                }

                Rectangle {
                    id: shotMask
                    anchors.fill: parent
                    radius: 20
                    visible: false
                    layer.enabled: true
                }

                Image {
                    id: themeShotImg
                    anchors.fill: parent
                    source: doorPage.isTheme ? doorPage.shotPath : ""
                    fillMode: Image.PreserveAspectCrop
                    asynchronous: true
                    visible: status === Image.Ready
                    layer.enabled: true
                    layer.effect: MultiEffect {
                        maskEnabled: true
                        maskSource: shotMask
                        maskThresholdMin: 0.5
                        maskSpreadAtMin: 1.0
                    }
                }

                // Stylized fallback if themeShot image is unavailable
                Column {
                    visible: themeShotImg.status !== Image.Ready
                    anchors.centerIn: parent
                    spacing: 12

                    Rectangle {
                        anchors.horizontalCenter: parent.horizontalCenter
                        width: 64
                        height: 64
                        radius: 32
                        gradient: Gradient {
                            orientation: Gradient.Horizontal
                            GradientStop { position: 0; color: Skin.primary ?? "#7aa2f7" }
                            GradientStop { position: 1; color: Skin.tertiary ?? "#bb9af7" }
                        }
                        Text {
                            anchors.centerIn: parent
                            text: "palette"
                            color: "#ffffff"
                            font.family: Skin.iconFont || "Material Symbols Rounded"
                            font.pixelSize: 32
                            font.variableAxes: ({ "opsz": 48, "wght": 400 })
                        }
                    }

                    Text {
                        anchors.horizontalCenter: parent.horizontalCenter
                        text: doorPage.doorsData.themeSummary || "Atom Theme Studio"
                        color: Skin.ink2 ?? "#a9b1d6"
                        font.family: Skin.uiFont || "Inter"
                        font.pixelSize: 15
                    }
                }

                Rectangle {
                    anchors.fill: parent
                    radius: 20
                    color: "transparent"
                    border.width: 1
                    border.color: Skin.rim ?? Qt.rgba(1, 1, 1, 0.11)
                }
            }

            // Atom Manager 2x2 cards
            Grid {
                id: mgrGrid
                visible: !doorPage.isTheme
                anchors {
                    left: parent.left
                    right: parent.right
                    top: parent.top
                }
                columns: width >= 540 ? 2 : 1
                columnSpacing: 14
                rowSpacing: 14

                Repeater {
                    model: !doorPage.isTheme ? doorPage.managerCards : []
                    delegate: Item {
                        id: mCard
                        required property int index
                        required property var modelData

                        width: (mgrGrid.width - (mgrGrid.columns - 1) * mgrGrid.columnSpacing) / mgrGrid.columns
                        height: Math.max(96, mRow.implicitHeight + 28)

                        Rectangle {
                            anchors.fill: parent
                            radius: 18
                            color: mMark.hovered ? (Skin.glass2 ?? Qt.rgba(1, 1, 1, 0.12)) : (Skin.panel ?? Qt.rgba(0.08, 0.08, 0.12, 0.52))
                            border.width: 1
                            border.color: Skin.rim ?? Qt.rgba(1, 1, 1, 0.11)
                            Behavior on color { ColorAnimation { duration: 140 } }
                        }

                        RowLayout {
                            id: mRow
                            anchors {
                                left: parent.left
                                right: parent.right
                                verticalCenter: parent.verticalCenter
                                leftMargin: 18
                                rightMargin: 28
                            }
                            spacing: 16

                            Text {
                                Layout.preferredWidth: 40
                                Layout.alignment: Qt.AlignVCenter
                                horizontalAlignment: Text.AlignHCenter
                                text: mCard.modelData.glyph
                                color: Skin.ink2 ?? "#a9b1d6"
                                font.family: Skin.iconFont || "Material Symbols Rounded"
                                font.pixelSize: 36
                                font.variableAxes: ({ "opsz": 48, "wght": 400 })
                            }

                            ColumnLayout {
                                Layout.fillWidth: true
                                spacing: 4

                                Text {
                                    Layout.fillWidth: true
                                    text: mCard.modelData.name
                                    color: Skin.ink ?? "#e6e8f0"
                                    font.family: Skin.uiFont || "Inter"
                                    font.pixelSize: 17
                                    font.weight: Font.DemiBold
                                    elide: Text.ElideRight
                                }

                                Text {
                                    Layout.fillWidth: true
                                    text: mCard.modelData.desc
                                    color: Skin.ink2 ?? "#a9b1d6"
                                    font.family: Skin.uiFont || "Inter"
                                    font.pixelSize: 14
                                    wrapMode: Text.WordWrap
                                    maximumLineCount: 2
                                    elide: Text.ElideRight
                                }
                            }
                        }

                        Text {
                            anchors {
                                right: parent.right
                                top: parent.top
                                rightMargin: 14
                                topMargin: 12
                            }
                            text: "north_east"
                            color: Skin.ink2 ?? "#a9b1d6"
                            font.family: Skin.iconFont || "Material Symbols Rounded"
                            font.pixelSize: 17
                            font.variableAxes: ({ "opsz": 20, "wght": 400 })
                        }

                        FocusMark {
                            id: mMark
                            anchors.fill: parent
                            nav: doorPage.nav
                            fkey: "d:atom_manager:c" + mCard.index
                            zone: "main"
                            actionKind: "opt"
                            tip: mCard.modelData.name
                            help: mCard.modelData.desc
                            lensRadius: 18
                            onActivated: AtomBackend.openManagerDoor(mCard.modelData.section)
                        }
                    }
                }
            }
        }

        // Right side column: primary open pill + shortcut keys + Theme sub-rows
        ColumnLayout {
            readonly property real sideW: Math.min(380, Math.max(270, Math.round(doorRow.width * 0.42)))
            Layout.preferredWidth: sideW
            Layout.minimumWidth: 260
            Layout.maximumWidth: 380
            Layout.fillWidth: false
            Layout.alignment: Qt.AlignTop
            spacing: 10

            AtomPill {
                Layout.fillWidth: true
                nav: doorPage.nav
                fkey: "d:" + doorPage.doorId
                zone: "main"
                glyph: "north_east"
                text: doorPage.isTheme ? "Open the Theme page" : "Open Atom Manager"
                tip: text
                help: "It opens in the launcher; Esc there comes back here."
                primaryStyle: true
                fillFullWidth: true
                onTriggered: {
                    if (doorPage.isTheme) AtomBackend.openThemeDoor("")
                    else AtomBackend.openManagerDoor("")
                }
            }

            // Shortcut hint strip
            Row {
                Layout.alignment: Qt.AlignHCenter
                Layout.topMargin: 2
                Layout.bottomMargin: 12
                spacing: 6

                Repeater {
                    model: doorPage.isTheme ? ["Meta", "Shift", "W"] : ["F1"]
                    delegate: Row {
                        required property int index
                        required property string modelData
                        spacing: 6

                        Text {
                            visible: index > 0
                            anchors.verticalCenter: parent.verticalCenter
                            text: "+"
                            color: Skin.ink2 ?? "#a9b1d6"
                            font.family: Skin.uiFont || "Inter"
                            font.pixelSize: 13
                        }

                        Rectangle {
                            anchors.verticalCenter: parent.verticalCenter
                            width: kLab.implicitWidth + 14
                            height: 22
                            radius: 6
                            color: Skin.glass2 ?? Qt.rgba(1, 1, 1, 0.12)

                            Text {
                                id: kLab
                                anchors.centerIn: parent
                                text: modelData
                                color: Skin.ink ?? "#e6e8f0"
                                font.family: Skin.uiFont || "Inter"
                                font.pixelSize: 12
                                font.weight: Font.DemiBold
                            }
                        }
                    }
                }

                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    text: "anywhere"
                    color: Skin.ink2 ?? "#a9b1d6"
                    font.family: Skin.uiFont || "Inter"
                    font.pixelSize: 14
                }
            }

            // Theme tab direct-open rows
            Repeater {
                model: doorPage.isTheme ? doorPage.themeParts : []
                delegate: AtomListRow {
                    required property int index
                    required property var modelData
                    Layout.fillWidth: true
                    nav: doorPage.nav
                    fkey: "d:atom_theme:" + index
                    glyph: modelData.glyph
                    title: modelData.name
                    subtitle: modelData.desc
                    trailingGlyph: "north_east"
                    onTriggered: AtomBackend.openThemeDoor(modelData.tab)
                }
            }
        }
    }
}
