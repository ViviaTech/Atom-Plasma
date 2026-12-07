// Atom picture tile (width 210, picture box height 118, radius 14, 46px glyph, top-right check badge).
// Focus lens frames the picture box directly (matching settings-final.html data-lens="pic").
import QtQuick
import AtomSkin 1.0

Item {
    id: tile

    required property var nav
    property string fkey: ""
    property string zone: "main"
    property string title: ""
    property string subtitle: ""
    property string glyph: ""
    property string help: ""
    property bool selected: false
    property string groupTag: ""
    property Item sectionItem: null

    signal chosen(string how)

    implicitWidth: 210
    implicitHeight: 118 + 9 + titleLab.implicitHeight + (subtitle.length > 0 ? (2 + subLab.implicitHeight) : 0)
    width: 210

    Rectangle {
        id: picBox
        anchors {
            left: parent.left
            right: parent.right
            top: parent.top
        }
        height: 118
        radius: 14
        color: tile.selected
            ? (Skin.glass2 ?? Qt.rgba(1, 1, 1, 0.12))
            : (fm.hovered ? (Skin.glass2 ?? Qt.rgba(1, 1, 1, 0.11)) : (Skin.glass ?? Qt.rgba(1, 1, 1, 0.07)))
        border.width: tile.selected ? 2 : 1
        border.color: tile.selected ? (Skin.ink ?? "#e6e8f0") : (Skin.rim ?? Qt.rgba(1, 1, 1, 0.11))

        Behavior on color { ColorAnimation { duration: 140 } }

        Text {
            anchors.centerIn: parent
            text: tile.glyph
            color: tile.selected ? (Skin.ink ?? "#e6e8f0") : (Skin.ink2 ?? "#a9b1d6")
            font.family: Skin.iconFont || "Material Symbols Rounded"
            font.pixelSize: 46
            font.variableAxes: ({ "opsz": 48, "wght": 400 })
        }

        Rectangle {
            visible: tile.selected
            anchors {
                right: parent.right
                top: parent.top
                margins: 9
            }
            width: 24
            height: 24
            radius: 12
            color: Skin.ink ?? "#e6e8f0"

            Text {
                anchors.centerIn: parent
                text: "check"
                color: Skin.surfaceLowest ?? "#12131a"
                font.family: Skin.iconFont || "Material Symbols Rounded"
                font.pixelSize: 17
                font.variableAxes: ({ "opsz": 20, "wght": 500 })
            }
        }
    }

    Text {
        id: titleLab
        anchors {
            left: parent.left
            right: parent.right
            top: picBox.bottom
            topMargin: 9
        }
        text: tile.title
        color: Skin.ink ?? "#e6e8f0"
        font.family: Skin.uiFont || "Inter"
        font.pixelSize: 15
        font.weight: Font.Medium
        elide: Text.ElideRight
    }

    Text {
        id: subLab
        visible: tile.subtitle.length > 0
        anchors {
            left: parent.left
            right: parent.right
            top: titleLab.bottom
            topMargin: 2
        }
        text: tile.subtitle
        color: Skin.ink2 ?? "#a9b1d6"
        font.family: Skin.uiFont || "Inter"
        font.pixelSize: 13
        elide: Text.ElideRight
    }

    FocusMark {
        id: fm
        anchors.fill: parent
        nav: tile.nav
        fkey: tile.fkey
        zone: tile.zone
        actionKind: "opt"
        tip: tile.title
        help: tile.help || tile.subtitle
        chosen: tile.selected
        groupTag: tile.groupTag
        lensTarget: picBox
        lensRadius: 14
        sectionItem: tile.sectionItem
        onActivated: how => tile.chosen(how)
    }
}
