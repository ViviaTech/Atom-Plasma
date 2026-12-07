// Atom Settings glass surface for skinned KDE pages: tinted glass fill, subtle top sheen,
// and an anti-aliased hairline rim gradient from Skin.rimA -> Skin.rimB.
import QtQuick
import QtQuick.Shapes
import AtomSkin 1.0

Item {
    id: g

    property real radius: Number(Skin.radius ?? 16)
    property color surfaceColor: Skin.panel ?? Skin.fill ?? Qt.rgba(0.08, 0.08, 0.12, 0.52)
    property color rimColor: Skin.rim ?? Qt.rgba(1, 1, 1, 0.11)
    property bool useGradientRim: false
    property real sheenStrength: Number(Skin.sheen ?? 0)

    Rectangle {
        anchors.fill: parent
        radius: g.radius
        color: g.surfaceColor
        border.width: g.useGradientRim ? 0 : 1
        border.color: g.rimColor
    }

    Rectangle {
        visible: g.sheenStrength > 0.001 && g.height > 8
        anchors {
            left: parent.left
            right: parent.right
            top: parent.top
            margins: 1
        }
        height: Math.min(parent.height * 0.45, 34)
        radius: Math.max(0, g.radius - 1)
        gradient: Gradient {
            GradientStop { position: 0; color: Qt.rgba(1, 1, 1, g.sheenStrength) }
            GradientStop { position: 1; color: "transparent" }
        }
    }

    Loader {
        anchors.fill: parent
        active: g.useGradientRim && g.width > 2 && g.height > 2
        sourceComponent: Shape {
            anchors.fill: parent
            preferredRendererType: Shape.CurveRenderer
            ShapePath {
                fillColor: "transparent"
                strokeWidth: 1
                strokeColor: Skin.rimA ?? g.rimColor
                strokeGradient: LinearGradient {
                    x1: 0
                    y1: 0
                    x2: g.width
                    y2: g.height * 0.35
                    GradientStop { position: 0; color: Skin.rimA ?? g.rimColor }
                    GradientStop { position: 1; color: Skin.rimB ?? g.rimColor }
                }
                PathRectangle {
                    x: 0.5
                    y: 0.5
                    width: Math.max(0, g.width - 1)
                    height: Math.max(0, g.height - 1)
                    radius: Math.max(0, g.radius - 0.5)
                }
            }
        }
    }
}
