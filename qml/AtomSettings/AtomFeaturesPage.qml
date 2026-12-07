// Atom › Features page matching guide/09-atom-features.jpg & settings-final.html.
// One row per feature with detected hardware/capability status and Auto / On / Off chips.
import QtQuick
import QtQuick.Layouts
import AtomSkin 1.0
import AtomSettingsBackend 1.0
import "controls"

Item {
    id: featuresPage

    required property var nav

    readonly property var featureList: AtomBackend.features || []
    readonly property var modeOpts: [
        { id: "auto", label: "Auto", help: "On when the machine has what it needs." },
        { id: "on", label: "On", help: "Always on." },
        { id: "off", label: "Off", help: "Always off." }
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

        // Section 1: This machine
        Item {
            id: secMachine
            Layout.fillWidth: true
            Layout.topMargin: 34
            implicitHeight: machineCol.implicitHeight

            ColumnLayout {
                id: machineCol
                anchors {
                    left: parent.left
                    right: parent.right
                    top: parent.top
                }
                spacing: 10

                Text {
                    Layout.bottomMargin: 8
                    text: "This machine"
                    color: Skin.ink ?? "#e6e8f0"
                    font.family: Skin.wideFont || "Hubot Sans"
                    font.pixelSize: 24
                    font.weight: Font.DemiBold
                    font.variableAxes: ({ "wdth": 108, "wght": 600 })
                }

                Repeater {
                    model: featuresPage.featureList
                    delegate: AtomListRow {
                        id: featRow
                        required property int index
                        required property var modelData

                        readonly property string curMode: String(modelData.mode || "auto").toLowerCase()
                        readonly property string statusLine: curMode === "off"
                            ? "Off"
                            : (modelData.active === false
                                ? ("Off · " + (modelData.found || "not found"))
                                : ("On · " + (modelData.found || "available")))

                        Layout.fillWidth: true
                        Layout.maximumWidth: 1000
                        nav: featuresPage.nav
                        quiet: true
                        glyph: modelData.glyph || "toggle_on"
                        title: modelData.name || modelData.id
                        subtitle: modelData.what || ""
                        sectionItem: secMachine

                        Text {
                            anchors.verticalCenter: parent.verticalCenter
                            width: Math.max(180, implicitWidth)
                            horizontalAlignment: Text.AlignRight
                            rightPadding: 8
                            text: featRow.statusLine
                            color: Skin.ink2 ?? "#a9b1d6"
                            font.family: Skin.uiFont || "Inter"
                            font.pixelSize: 14
                            elide: Text.ElideRight
                        }

                        Row {
                            anchors.verticalCenter: parent.verticalCenter
                            spacing: 6

                            Repeater {
                                model: featuresPage.modeOpts
                                delegate: AtomChip {
                                    required property var modelData
                                    nav: featuresPage.nav
                                    fkey: "feat:" + featRow.modelData.id + ":" + modelData.id
                                    text: modelData.label
                                    tip: (featRow.modelData.name || featRow.modelData.id) + ": " + modelData.label
                                    help: modelData.help
                                    small: true
                                    selected: featRow.curMode === modelData.id
                                    groupTag: "feat:" + featRow.modelData.id
                                    sectionItem: secMachine
                                    onChosen: AtomBackend.setFeatureMode(featRow.modelData.id, modelData.id)
                                }
                            }
                        }
                    }
                }
            }
        }

        // Section 2: Optional & user drop-in modules door row
        Item {
            id: secOptional
            Layout.fillWidth: true
            Layout.topMargin: 34
            implicitHeight: optionalCol.implicitHeight

            ColumnLayout {
                id: optionalCol
                anchors {
                    left: parent.left
                    right: parent.right
                    top: parent.top
                }
                spacing: 14

                Text {
                    text: "Optional modules"
                    color: Skin.ink ?? "#e6e8f0"
                    font.family: Skin.wideFont || "Hubot Sans"
                    font.pixelSize: 24
                    font.weight: Font.DemiBold
                    font.variableAxes: ({ "wdth": 108, "wght": 600 })
                }

                AtomListRow {
                    Layout.fillWidth: true
                    Layout.maximumWidth: 1000
                    nav: featuresPage.nav
                    fkey: "feat:modules"
                    glyph: "extension"
                    title: "Misc Modules"
                    subtitle: (AtomBackend.doors && AtomBackend.doors.optionalSummary)
                        ? AtomBackend.doors.optionalSummary
                        : "Manage optional and custom drop-in modules on the Theme page"
                    trailingGlyph: "chevron_right"
                    sectionItem: secOptional
                    onTriggered: AtomBackend.openThemeDoor("modules")
                }
            }
        }
    }
}
