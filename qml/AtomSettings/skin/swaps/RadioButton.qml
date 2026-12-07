// Atom RadioButton swap (inherits QtQuick.Templates.RadioButton directly):
// - With text: renders as Atom option chip (42px pill, filled Skin.ink when checked)
// - Bare (no text): compact 22x22 circular radio indicator
import QtQuick
import QtQuick.Templates as T
import AtomSkin 1.0

T.RadioButton {
    id: control

    readonly property bool hasLabel: String(control.text || "").trim().length > 0
    readonly property bool atomChosen: control.checked
    readonly property real atomLensRadius: hasLabel ? 21 : 11

    hoverEnabled: true
    leftPadding: hasLabel ? 18 : 0
    rightPadding: hasLabel ? 18 : 0
    topPadding: hasLabel ? 9 : 0
    bottomPadding: hasLabel ? 9 : 0
    spacing: 0

    font.family: Skin.uiFont || "Inter"
    font.pixelSize: 15
    font.weight: Font.Medium

    implicitWidth: hasLabel
        ? (leftPadding + radioLab.implicitWidth + rightPadding)
        : 22
    implicitHeight: hasLabel
        ? Math.max(42, radioLab.implicitHeight + 18)
        : 22

    background: Rectangle {
        visible: control.hasLabel
        radius: Math.min(21, height / 2)
        color: control.checked
            ? (Skin.ink ?? "#e6e8f0")
            : ((control.hovered || control.down)
                ? (Skin.glass2 ?? Qt.rgba(1, 1, 1, 0.12))
                : (Skin.glass ?? Qt.rgba(1, 1, 1, 0.07)))
        border.width: control.checked ? 0 : 1
        border.color: Skin.rim ?? Qt.rgba(1, 1, 1, 0.11)
        opacity: control.enabled ? 1.0 : 0.45

        Behavior on color { ColorAnimation { duration: 140 } }
    }

    indicator: Rectangle {
        visible: !control.hasLabel
        x: (control.width - width) / 2
        y: (control.height - height) / 2
        implicitWidth: 22
        implicitHeight: 22
        width: 22
        height: 22
        radius: 11
        color: control.hovered ? (Skin.glass2 ?? Qt.rgba(1, 1, 1, 0.12)) : (Skin.glass ?? Qt.rgba(1, 1, 1, 0.07))
        border.width: control.checked ? 2 : 1
        border.color: control.checked ? (Skin.primary ?? "#7aa2f7") : (Skin.rim ?? Qt.rgba(1, 1, 1, 0.22))
        opacity: control.enabled ? 1.0 : 0.45

        Rectangle {
            visible: control.checked
            anchors.centerIn: parent
            width: 10
            height: 10
            radius: 5
            color: Skin.primary ?? "#7aa2f7"
        }
    }

    contentItem: Text {
        id: radioLab
        visible: control.hasLabel
        text: control.text
        color: control.checked ? (Skin.surfaceLowest ?? "#12131a") : (Skin.ink ?? "#e6e8f0")
        opacity: control.enabled ? 1.0 : 0.45
        font: control.font
        horizontalAlignment: Text.AlignHCenter
        verticalAlignment: Text.AlignVCenter
        wrapMode: Text.WordWrap
    }
}
