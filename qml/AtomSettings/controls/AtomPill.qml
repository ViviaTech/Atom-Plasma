// Atom pill button (height 42 or small 36, full pill radius).
// Supports glass default, solid high-contrast `primaryStyle` (.go), dirty bright Apply (`glowing`), and `dim`.
import QtQuick
import QtQuick.Effects
import AtomSkin 1.0
import Rice

Item {
    id: pill

    required property var nav
    property string fkey: ""
    property string zone: "main"
    property string tip: text
    property string help: ""
    property string text: ""
    property string glyph: ""
    property bool small: false
    property bool primaryStyle: false       // solid Skin.ink fill, surfaceLowest text (.go)
    property bool glowing: false            // soft Skin.primary glow (active dirty Apply button)
    property bool dim: false                // opacity 0.36 when inactive/clean
    property bool heroAct: false
    property bool fillFullWidth: false
    property bool buttonEnabled: true
    property var parentRowMark: null
    property Item sectionItem: null

    signal triggered(string how)

    implicitWidth: Math.max(small ? 68 : 88, row.implicitWidth + (small ? 28 : 36))
    implicitHeight: small ? 36 : (fillFullWidth ? 52 : 42)
    opacity: dim ? 0.36 : (buttonEnabled ? 1.0 : 0.45)

    Behavior on opacity { NumberAnimation { duration: 180; easing.type: Easing.OutCubic } }

    RectangularShadow {
        visible: pill.glowing && !pill.dim
        anchors.fill: bg
        radius: bg.radius
        blur: 18
        spread: 1
        color: C.alpha(Skin.primary ?? "#7aa2f7", Skin.light ? 0.38 : 0.52)
    }

    Rectangle {
        id: bg
        anchors.fill: parent
        radius: height / 2
        color: pill.primaryStyle
            ? (Skin.ink ?? "#e6e8f0")
            : (fm.hovered ? (Skin.glass2 ?? Qt.rgba(1, 1, 1, 0.12)) : (Skin.glass ?? Qt.rgba(1, 1, 1, 0.07)))
        border.width: pill.primaryStyle ? 0 : 1
        border.color: Skin.rim ?? Qt.rgba(1, 1, 1, 0.11)

        Behavior on color { ColorAnimation { duration: 140 } }
    }

    Row {
        id: row
        anchors.centerIn: parent
        spacing: 9

        Text {
            visible: pill.glyph.length > 0
            anchors.verticalCenter: parent.verticalCenter
            text: pill.glyph
            color: pill.primaryStyle ? (Skin.surfaceLowest ?? "#12131a") : (Skin.ink ?? "#e6e8f0")
            font.family: Skin.iconFont || "Material Symbols Rounded"
            font.pixelSize: pill.small ? 17 : 19
            font.variableAxes: ({ "opsz": 24, "wght": 400 })
        }

        Text {
            visible: pill.text.length > 0
            anchors.verticalCenter: parent.verticalCenter
            text: pill.text
            color: pill.primaryStyle ? (Skin.surfaceLowest ?? "#12131a") : (Skin.ink ?? "#e6e8f0")
            font.family: Skin.uiFont || "Inter"
            font.pixelSize: pill.fillFullWidth ? 16 : (pill.small ? 14 : 15)
            font.weight: pill.primaryStyle ? Font.DemiBold : Font.Medium
        }
    }

    FocusMark {
        id: fm
        anchors.fill: parent
        nav: pill.nav
        fkey: pill.fkey
        zone: pill.zone
        actionKind: "pill"
        tip: pill.tip
        help: pill.help
        heroAct: pill.heroAct
        lensRadius: pill.height / 2
        parentRowMark: pill.parentRowMark
        sectionItem: pill.sectionItem
        focusEnabled: pill.buttonEnabled && !pill.dim
        onActivated: how => { if (pill.buttonEnabled && !pill.dim) pill.triggered(how) }
    }
}
