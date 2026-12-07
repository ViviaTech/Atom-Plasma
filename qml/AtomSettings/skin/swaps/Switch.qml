// Atom Switch swap (inherits QtQuick.Templates.Switch directly):
// Renders as Atom pill toggle (matching settings-final.html .tog).
import QtQuick
import QtQuick.Templates as T
import AtomSkin 1.0

T.Switch {
    id: control

    readonly property bool hasLabel: String(control.text || "").trim().length > 0
    readonly property real atomLensRadius: hasLabel ? 21 : 13

    hoverEnabled: true
    spacing: hasLabel ? 10 : 0
    leftPadding: hasLabel ? 8 : 0
    rightPadding: hasLabel ? 16 : 0
    topPadding: hasLabel ? 8 : 0
    bottomPadding: hasLabel ? 8 : 0

    font.family: Skin.uiFont || "Inter"
    font.pixelSize: 15
    font.weight: Font.Medium

    implicitWidth: hasLabel
        ? (leftPadding + 44 + spacing + switchText.implicitWidth + rightPadding)
        : 44
    implicitHeight: hasLabel
        ? Math.max(42, switchText.implicitHeight + 16)
        : 26

    background: Rectangle {
        visible: control.hasLabel
        radius: Math.min(21, height / 2)
        color: (control.hovered || control.down)
            ? (Skin.glass2 ?? Qt.rgba(1, 1, 1, 0.12))
            : (Skin.glass ?? Qt.rgba(1, 1, 1, 0.07))
        border.width: 1
        border.color: Skin.rim ?? Qt.rgba(1, 1, 1, 0.11)
        opacity: control.enabled ? 1.0 : 0.45

        Behavior on color { ColorAnimation { duration: 140 } }
    }

    indicator: Rectangle {
        x: control.leftPadding
        y: (control.height - height) / 2
        implicitWidth: 44
        implicitHeight: 26
        width: 44
        height: 26
        radius: 13
        opacity: control.enabled ? 1.0 : 0.45
        color: control.checked
            ? (Skin.primary ?? "#7aa2f7")
            : (Skin.glass2 ?? Qt.rgba(1, 1, 1, 0.12))

        Behavior on color { ColorAnimation { duration: 180 } }

        Rectangle {
            width: 18
            height: 18
            radius: 9
            y: 4
            x: 4 + control.visualPosition * (parent.width - width - 8)
            color: control.checked ? "#ffffff" : (Skin.ink2 ?? "#a9b1d6")

            Behavior on x { enabled: !control.pressed; NumberAnimation { duration: 180; easing.type: Easing.OutCubic } }
            Behavior on color { ColorAnimation { duration: 180 } }
        }
    }

    contentItem: Text {
        id: switchText
        visible: control.hasLabel
        leftPadding: control.hasLabel ? (44 + control.spacing) : 0
        text: control.text
        color: Skin.ink ?? "#e6e8f0"
        opacity: control.enabled ? 1.0 : 0.45
        font: control.font
        verticalAlignment: Text.AlignVCenter
        wrapMode: Text.WordWrap
    }
}
