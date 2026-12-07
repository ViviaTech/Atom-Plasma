// Atom Kirigami.FormAction: Atom glass list row for clickable navigation/action entries inside Kirigami.Form.
import QtQuick
import QtQuick.Layouts
import org.kde.kirigami.primitives as Primitives
import org.kde.kirigami.forms.private.templates as FT
import AtomSkin 1.0

FT.FormAction {
    id: root

    clickEnabled: true
    fullWidth: true
    implicitHeight: Math.max(60, rowBox.implicitHeight + 16)
    Layout.fillWidth: true

    Rectangle {
        z: -1
        anchors {
            left: parent.left
            right: parent.right
            top: parent.top
            topMargin: 8
            bottom: parent.bottom
        }
        radius: 16
        color: root.hovered ? (Skin.glass2 ?? Qt.rgba(1, 1, 1, 0.12)) : (Skin.glass ?? Qt.rgba(1, 1, 1, 0.07))
        border.width: 1
        border.color: Skin.rim ?? Qt.rgba(1, 1, 1, 0.11)
        Behavior on color { ColorAnimation { duration: 140 } }
    }

    leadingItems: Primitives.Icon {
        Layout.alignment: Qt.AlignVCenter
        Layout.leftMargin: 16
        source: root.action ? (root.action.icon.name || root.action.icon.source) : ""
        color: root.action ? root.action.icon.color : (Skin.ink2 ?? "#a9b1d6")
        visible: valid
        Layout.preferredWidth: 24
        Layout.preferredHeight: 24
    }

    contentItem: Item {
        id: rowBox
        Layout.fillWidth: true
        implicitWidth: actionLab.implicitWidth + 20
        implicitHeight: Math.max(40, actionLab.implicitHeight + 12)

        Text {
            id: actionLab
            anchors {
                left: parent.left
                leftMargin: 4
                right: parent.right
                verticalCenter: parent.verticalCenter
            }
            text: root.action ? root.action.text : ""
            color: Skin.ink ?? "#e6e8f0"
            font.family: Skin.uiFont || "Inter"
            font.pixelSize: 16
            font.weight: Font.DemiBold
            elide: Text.ElideRight
        }
    }
}
