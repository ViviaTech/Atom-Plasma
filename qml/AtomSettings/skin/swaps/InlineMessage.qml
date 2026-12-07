// Kirigami InlineMessage swap: inherits KDE's InlineMessage via KdeInlineMessage (?kde)
// and restyles the background as an Atom glass .note card.
import QtQuick
import org.kde.kirigami.controls as KC
import org.kde.kirigami.platform as Platform
import AtomSkin 1.0

KdeInlineMessage {
    id: msg

    leftPadding: 18
    rightPadding: 18
    topPadding: 14
    bottomPadding: 14

    background: Rectangle {
        readonly property color accentTint: switch (msg.type) {
            case KC.MessageType.Positive: return Platform.Theme.positiveTextColor
            case KC.MessageType.Warning: return Platform.Theme.neutralTextColor
            case KC.MessageType.Error: return Platform.Theme.negativeTextColor
            default: return Skin.rim ?? Qt.rgba(1, 1, 1, 0.14)
        }
        readonly property bool isStatus: msg.type === KC.MessageType.Positive
                                      || msg.type === KC.MessageType.Warning
                                      || msg.type === KC.MessageType.Error

        radius: 16
        color: Skin.panel ?? Qt.rgba(0.08, 0.08, 0.12, 0.52)
        border.width: 1
        border.color: isStatus ? Qt.rgba(accentTint.r, accentTint.g, accentTint.b, 0.45) : (Skin.rim ?? Qt.rgba(1, 1, 1, 0.11))

        Rectangle {
            anchors.fill: parent
            anchors.margins: 1
            radius: 15
            visible: parent.isStatus
            color: parent.accentTint
            opacity: 0.09
        }
    }
}
