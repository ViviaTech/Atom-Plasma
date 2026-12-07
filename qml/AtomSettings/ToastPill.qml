// Floating bottom-center glass toast pill (height 46, radius 23, bottom 82).
// Matches studies/settings-final.html .toast.
import QtQuick
import QtQuick.Effects
import AtomSkin 1.0
import Rice

Item {
    id: toast

    property string message: ""
    property string glyph: "info"
    property bool showing: false

    enabled: false
    z: 55

    function show(text, iconGlyph) {
        message = String(text || "")
        glyph = iconGlyph && String(iconGlyph).length > 0 ? String(iconGlyph) : "info"
        showing = true
        hideTimer.restart()
    }

    Timer {
        id: hideTimer
        interval: 2400
        onTriggered: toast.showing = false
    }

    implicitWidth: pillRect.width
    implicitHeight: 46
    width: pillRect.width
    height: 46
    opacity: showing ? 1.0 : 0.0
    transform: Translate {
        y: toast.showing ? 0 : 8
        Behavior on y { NumberAnimation { duration: Tokens.ms(320); easing.type: Easing.BezierSpline; easing.bezierCurve: Tokens.calmIn } }
    }

    Behavior on opacity { NumberAnimation { duration: Tokens.ms(220); easing.type: Easing.OutCubic } }

    RectangularShadow {
        anchors.fill: pillRect
        radius: 23
        blur: 28
        offset.y: 12
        color: Qt.rgba(0, 0, 0, 0.35)
    }

    Rectangle {
        id: pillRect
        height: 46
        width: row.implicitWidth + 40
        radius: 23
        color: C.alpha(Skin.surfaceContainer ?? "#24283b", 0.94)
        border.width: 1
        border.color: Skin.rim ?? Qt.rgba(1, 1, 1, 0.14)

        Row {
            id: row
            anchors.centerIn: parent
            spacing: 10

            Text {
                visible: toast.glyph.length > 0
                anchors.verticalCenter: parent.verticalCenter
                text: toast.glyph
                color: Skin.ink ?? "#e6e8f0"
                font.family: Skin.iconFont || "Material Symbols Rounded"
                font.pixelSize: 19
                font.variableAxes: ({ "opsz": 24, "wght": 400 })
            }

            Text {
                anchors.verticalCenter: parent.verticalCenter
                text: toast.message
                color: Skin.ink ?? "#e6e8f0"
                font.family: Skin.uiFont || "Inter"
                font.pixelSize: 15
                font.weight: Font.Medium
            }
        }
    }
}
