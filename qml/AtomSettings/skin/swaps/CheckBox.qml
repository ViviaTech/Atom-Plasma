// Atom CheckBox swap (inherits QtQuick.Templates.CheckBox directly):
// - With text: Atom pill toggle (42px pill, sliding 44x26 track + thumb, label inside)
// - Bare (no text): compact 22x22 rounded indicator
import QtQuick
import QtQuick.Templates as T
import AtomSkin 1.0

T.CheckBox {
    id: control

    readonly property bool hasLabel: String(control.text || "").trim().length > 0
    readonly property bool isCheckedOn: control.checkState !== Qt.Unchecked
    readonly property real atomLensRadius: hasLabel ? 21 : 8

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
        ? (leftPadding + 44 + spacing + contentText.implicitWidth + rightPadding)
        : 22
    implicitHeight: hasLabel
        ? Math.max(42, contentText.implicitHeight + 16)
        : 22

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

    indicator: Item {
        x: control.leftPadding
        y: (control.height - height) / 2
        implicitWidth: control.hasLabel ? 44 : 22
        implicitHeight: control.hasLabel ? 26 : 22
        width: implicitWidth
        height: implicitHeight
        opacity: control.enabled ? 1.0 : 0.45

        // Pill toggle track (when labelled)
        Rectangle {
            visible: control.hasLabel
            anchors.fill: parent
            radius: 13
            color: control.isCheckedOn
                ? (Skin.primary ?? "#7aa2f7")
                : (Skin.glass2 ?? Qt.rgba(1, 1, 1, 0.12))

            Behavior on color { ColorAnimation { duration: 180 } }

            Rectangle {
                width: 18
                height: 18
                radius: 9
                y: 4
                x: control.isCheckedOn ? (parent.width - width - 4) : 4
                color: control.isCheckedOn ? "#ffffff" : (Skin.ink2 ?? "#a9b1d6")

                Behavior on x { NumberAnimation { duration: 180; easing.type: Easing.OutCubic } }
                Behavior on color { ColorAnimation { duration: 180 } }
            }
        }

        // Compact checkbox square (when bare)
        Rectangle {
            visible: !control.hasLabel
            anchors.fill: parent
            radius: 6
            color: control.isCheckedOn
                ? (Skin.primary ?? "#7aa2f7")
                : (control.hovered ? (Skin.glass2 ?? Qt.rgba(1, 1, 1, 0.12)) : (Skin.glass ?? Qt.rgba(1, 1, 1, 0.07)))
            border.width: control.isCheckedOn ? 0 : 1
            border.color: Skin.rim ?? Qt.rgba(1, 1, 1, 0.16)

            Text {
                anchors.centerIn: parent
                visible: control.isCheckedOn
                text: control.checkState === Qt.PartiallyChecked ? "remove" : "check"
                color: Skin.onPrimary ?? "#12131a"
                font.family: Skin.iconFont || "Material Symbols Rounded"
                font.pixelSize: 16
                font.variableAxes: ({ "opsz": 20, "wght": 600 })
            }
        }
    }

    contentItem: Text {
        id: contentText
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
