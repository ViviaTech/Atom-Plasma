// Atom pill toggle (height 42 or small 36, full pill radius) with embedded sliding switch track.
// Matches settings-final.html .tog.
import QtQuick
import AtomSkin 1.0

Item {
    id: tog

    required property var nav
    property string fkey: ""
    property string zone: "main"
    property string tip: ""
    property string help: ""
    property string text: ""
    property bool checked: false
    property bool small: false
    property var parentRowMark: null
    property Item sectionItem: null

    signal toggled(bool nextValue)

    readonly property real trackW: small ? 38 : 44
    readonly property real trackH: small ? 22 : 26
    readonly property real knobD: small ? 15 : 18

    implicitWidth: (small ? 6 : 8) + trackW + 10 + lab.implicitWidth + (small ? 12 : 16)
    implicitHeight: small ? 36 : 42

    Rectangle {
        anchors.fill: parent
        radius: height / 2
        color: fm.hovered ? (Skin.glass2 ?? Qt.rgba(1, 1, 1, 0.12)) : (Skin.glass ?? Qt.rgba(1, 1, 1, 0.07))
        border.width: 1
        border.color: Skin.rim ?? Qt.rgba(1, 1, 1, 0.11)

        Behavior on color { ColorAnimation { duration: 140 } }
    }

    Rectangle {
        id: track
        x: tog.small ? 6 : 8
        anchors.verticalCenter: parent.verticalCenter
        width: tog.trackW
        height: tog.trackH
        radius: height / 2
        color: tog.checked ? (Skin.primary ?? "#7aa2f7") : (Skin.glass2 ?? Qt.rgba(1, 1, 1, 0.12))

        Behavior on color { ColorAnimation { duration: 190 } }

        Rectangle {
            width: tog.knobD
            height: tog.knobD
            radius: height / 2
            anchors.verticalCenter: parent.verticalCenter
            x: tog.checked ? (parent.width - width - 4) : 4
            color: tog.checked ? "#ffffff" : (Skin.ink2 ?? "#a9b1d6")

            Behavior on x { NumberAnimation { duration: 190; easing.type: Easing.OutCubic } }
            Behavior on color { ColorAnimation { duration: 190 } }
        }
    }

    Text {
        id: lab
        x: track.x + track.width + 10
        anchors.verticalCenter: parent.verticalCenter
        text: tog.text
        color: Skin.ink ?? "#e6e8f0"
        font.family: Skin.uiFont || "Inter"
        font.pixelSize: tog.small ? 14 : 15
        font.weight: Font.Medium
    }

    FocusMark {
        id: fm
        anchors.fill: parent
        nav: tog.nav
        fkey: tog.fkey
        zone: tog.zone
        actionKind: "tog"
        tip: tog.tip || tog.text
        help: tog.help
        lensRadius: tog.height / 2
        parentRowMark: tog.parentRowMark
        sectionItem: tog.sectionItem
        onActivated: tog.toggled(!tog.checked)
    }
}
