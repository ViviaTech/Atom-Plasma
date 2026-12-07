// Atom Settings field label: small-caps uppercase 11.5px above controls, with optional normal-case muted hint.
// Matches settings-final.html .lab.
import QtQuick
import AtomSkin 1.0

Item {
    id: fieldLab

    property string labelText: ""
    property string hintText: ""
    property real topSpace: 18
    property real bottomSpace: 10
    readonly property string cleanedLabel: String(fieldLab.labelText || "").replace(/&(?=[A-Za-z0-9])/g, "").replace(/:\s*$/, "").trim()
    readonly property bool hasContent: cleanedLabel.length > 0 || String(fieldLab.hintText || "").trim().length > 0

    visible: hasContent
    implicitWidth: flowRow.implicitWidth
    implicitHeight: hasContent ? (flowRow.implicitHeight + topSpace + bottomSpace) : 0

    Flow {
        id: flowRow
        anchors {
            left: parent.left
            right: parent.right
            top: parent.top
            topMargin: fieldLab.topSpace
        }
        spacing: 10

        Text {
            id: capText
            visible: fieldLab.cleanedLabel.length > 0
            text: fieldLab.cleanedLabel
            color: Skin.ink2 ?? "#a9b1d6"
            font.family: Skin.uiFont || "Inter"
            font.pixelSize: 12
            font.weight: Font.DemiBold
            font.capitalization: Font.AllUppercase
            font.letterSpacing: 1.15
            wrapMode: Text.WordWrap
            width: Math.min(implicitWidth, flowRow.width)
        }

        Text {
            id: hintItem
            visible: String(fieldLab.hintText || "").trim().length > 0
            text: fieldLab.hintText
            color: Skin.ink2 ?? "#a9b1d6"
            opacity: 0.85
            font.family: Skin.uiFont || "Inter"
            font.pixelSize: 12
            font.weight: Font.Normal
            wrapMode: Text.WordWrap
            width: Math.min(implicitWidth, flowRow.width)
        }
    }
}
