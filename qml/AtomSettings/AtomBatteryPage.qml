// Atom › Battery saver page matching studies/settings-final.html.
// Edits stage into AtomBackend.dirty and commit via the footer's explicit Apply pill.
import QtQuick
import QtQuick.Layouts
import AtomSkin 1.0
import AtomSettingsBackend 1.0
import "controls"

Item {
    id: batPage

    required property var nav

    readonly property var bat: AtomBackend.battery || ({})
    readonly property bool twoCols: width >= 960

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

        // Section 1: While it's on
        Item {
            id: secWhile
            Layout.fillWidth: true
            Layout.topMargin: 34
            implicitHeight: whileCol.implicitHeight

            ColumnLayout {
                id: whileCol
                anchors {
                    left: parent.left
                    right: parent.right
                    top: parent.top
                }
                spacing: 0

                Text {
                    text: "While it's on"
                    color: Skin.ink ?? "#e6e8f0"
                    font.family: Skin.wideFont || "Hubot Sans"
                    font.pixelSize: 24
                    font.weight: Font.DemiBold
                    font.variableAxes: ({ "wdth": 108, "wght": 600 })
                }

                GridLayout {
                    Layout.fillWidth: true
                    Layout.topMargin: 4
                    columns: batPage.twoCols ? 2 : 1
                    columnSpacing: 44
                    rowSpacing: 0

                    // Power profile
                    ColumnLayout {
                        Layout.fillWidth: true
                        Layout.alignment: Qt.AlignTop | Qt.AlignLeft
                        spacing: 0

                        Text {
                            Layout.topMargin: 22
                            Layout.bottomMargin: 11
                            text: "POWER PROFILE"
                            color: Skin.ink2 ?? "#a9b1d6"
                            font.family: Skin.uiFont || "Inter"
                            font.pixelSize: 12
                            font.weight: Font.DemiBold
                            font.letterSpacing: 1.15
                        }

                        AtomToggle {
                            nav: batPage.nav
                            fkey: "bat:profile"
                            tip: "Power profile"
                            help: "Switches to Power Save while battery saver is active."
                            text: "Power Save: quiet fans, lower limits"
                            checked: batPage.bat.powerProfile !== false
                            sectionItem: secWhile
                            onToggled: nextVal => AtomBackend.setBatteryOption("powerProfile", nextVal)
                        }
                    }

                    // Keyboard lights
                    ColumnLayout {
                        Layout.fillWidth: true
                        Layout.alignment: Qt.AlignTop | Qt.AlignLeft
                        spacing: 0

                        Text {
                            Layout.topMargin: 22
                            Layout.bottomMargin: 11
                            text: "KEYBOARD LIGHTS"
                            color: Skin.ink2 ?? "#a9b1d6"
                            font.family: Skin.uiFont || "Inter"
                            font.pixelSize: 12
                            font.weight: Font.DemiBold
                            font.letterSpacing: 1.15
                        }

                        AtomToggle {
                            nav: batPage.nav
                            fkey: "bat:kb"
                            tip: "Keyboard lights"
                            help: "Turns keyboard backlights off while battery saver is active."
                            text: "Off while it's on"
                            checked: batPage.bat.keyboardLights !== false
                            sectionItem: secWhile
                            onToggled: nextVal => AtomBackend.setBatteryOption("keyboardLights", nextVal)
                        }
                    }

                    // Laptop screen
                    ColumnLayout {
                        Layout.fillWidth: true
                        Layout.alignment: Qt.AlignTop | Qt.AlignLeft
                        spacing: 0

                        Text {
                            Layout.topMargin: 22
                            Layout.bottomMargin: 11
                            text: "LAPTOP SCREEN"
                            color: Skin.ink2 ?? "#a9b1d6"
                            font.family: Skin.uiFont || "Inter"
                            font.pixelSize: 12
                            font.weight: Font.DemiBold
                            font.letterSpacing: 1.15
                        }

                        AtomToggle {
                            nav: batPage.nav
                            fkey: "bat:screen"
                            tip: "Laptop screen"
                            help: "Only the laptop's own screen; monitors don't run on the battery."
                            text: "144 Hz → 60 Hz"
                            checked: batPage.bat.laptopScreen !== false
                            sectionItem: secWhile
                            onToggled: nextVal => AtomBackend.setBatteryOption("laptopScreen", nextVal)
                        }
                    }
                }
            }
        }

        // Section 2: Starting
        Item {
            id: secStart
            Layout.fillWidth: true
            Layout.topMargin: 34
            implicitHeight: startCol.implicitHeight

            ColumnLayout {
                id: startCol
                anchors {
                    left: parent.left
                    right: parent.right
                    top: parent.top
                }
                spacing: 0

                Text {
                    text: "Starting"
                    color: Skin.ink ?? "#e6e8f0"
                    font.family: Skin.wideFont || "Hubot Sans"
                    font.pixelSize: 24
                    font.weight: Font.DemiBold
                    font.variableAxes: ({ "wdth": 108, "wght": 600 })
                }

                Text {
                    Layout.topMargin: 22
                    Layout.bottomMargin: 11
                    text: "IT STARTS"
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
                        nav: batPage.nav
                        fkey: "bat:start:0"
                        text: "When I turn it on"
                        help: "It always ends by itself on the charger."
                        selected: batPage.bat.autoOnUnplug !== true
                        groupTag: "bat:start"
                        sectionItem: secStart
                        onChosen: AtomBackend.setBatteryOption("autoOnUnplug", false)
                    }

                    AtomChip {
                        nav: batPage.nav
                        fkey: "bat:start:1"
                        text: "When I unplug"
                        help: "It always ends by itself on the charger."
                        selected: batPage.bat.autoOnUnplug === true
                        groupTag: "bat:start"
                        sectionItem: secStart
                        onChosen: AtomBackend.setBatteryOption("autoOnUnplug", true)
                    }
                }

                // Glass note (connectivity never degraded)
                Rectangle {
                    Layout.fillWidth: true
                    Layout.maximumWidth: 1000
                    Layout.topMargin: 18
                    implicitHeight: noteRow.implicitHeight + 32
                    radius: 16
                    color: Skin.panel ?? Qt.rgba(0.08, 0.08, 0.12, 0.52)
                    border.width: 1
                    border.color: Skin.rim ?? Qt.rgba(1, 1, 1, 0.11)

                    RowLayout {
                        id: noteRow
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
                            text: "wifi"
                            color: Skin.ink ?? "#e6e8f0"
                            font.family: Skin.iconFont || "Material Symbols Rounded"
                            font.pixelSize: 22
                            font.variableAxes: ({ "opsz": 24, "wght": 400 })
                        }

                        Text {
                            Layout.fillWidth: true
                            text: "It never touches Wi-Fi, Bluetooth, brightness, dimming, screen-off or sleep: on battery you're often on a hotspot or a café's Wi-Fi."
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
