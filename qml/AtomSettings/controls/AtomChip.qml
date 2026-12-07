// Atom selectable chip (height 42 or small 34, full pill radius).
// Selected = solid Skin.ink fill + Skin.surfaceLowest text + no border (matches settings-final.html .chip).
import QtQuick
import AtomSkin 1.0

Item {
    id: chip

    required property var nav
    property string fkey: ""
    property string zone: "main"
    property string tip: text
    property string help: ""
    property string text: ""
    property string glyph: ""
    property bool selected: false
    property bool small: false
    property string groupTag: ""
    property var parentRowMark: null
    property Item sectionItem: null

    signal chosen(string how)

    implicitWidth: row.implicitWidth + (small ? 28 : 36)
    implicitHeight: small ? 34 : 42

    Rectangle {
        anchors.fill: parent
        radius: height / 2
        color: chip.selected
            ? (Skin.ink ?? "#e6e8f0")
            : (fm.hovered ? (Skin.glass2 ?? Qt.rgba(1, 1, 1, 0.12)) : (Skin.glass ?? Qt.rgba(1, 1, 1, 0.07)))
        border.width: chip.selected ? 0 : 1
        border.color: Skin.rim ?? Qt.rgba(1, 1, 1, 0.11)

        Behavior on color { ColorAnimation { duration: 140 } }
    }

    Row {
        id: row
        anchors.centerIn: parent
        spacing: 8

        Text {
            visible: chip.glyph.length > 0
            anchors.verticalCenter: parent.verticalCenter
            text: chip.glyph
            color: chip.selected ? (Skin.surfaceLowest ?? "#12131a") : (Skin.ink2 ?? "#a9b1d6")
            font.family: Skin.iconFont || "Material Symbols Rounded"
            font.pixelSize: chip.small ? 16 : 18
            font.variableAxes: ({ "opsz": 24, "wght": 400 })
        }

        Text {
            anchors.verticalCenter: parent.verticalCenter
            text: chip.text
            color: chip.selected ? (Skin.surfaceLowest ?? "#12131a") : (Skin.ink ?? "#e6e8f0")
            font.family: Skin.uiFont || "Inter"
            font.pixelSize: chip.small ? 14 : 15
            font.weight: Font.Medium
        }
    }

    FocusMark {
        id: fm
        anchors.fill: parent
        nav: chip.nav
        fkey: chip.fkey
        zone: chip.zone
        actionKind: "opt"
        tip: chip.tip
        help: chip.help
        chosen: chip.selected
        groupTag: chip.groupTag
        lensRadius: chip.height / 2
        parentRowMark: chip.parentRowMark
        sectionItem: chip.sectionItem
        onActivated: how => chip.chosen(how)
    }
}
