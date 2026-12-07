// Kirigami ListSectionHeader swap: Hubot Sans 24px section heading with full public API
// (text, label, icon, trailing _contents) and no ruled line.
import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import org.kde.kirigami.platform as Platform
import org.kde.kirigami.primitives as Primitives
import AtomSkin 1.0
import AtomParts 1.0

QQC2.ItemDelegate {
    id: listSection

    property alias label: listSection.text
    default property alias _contents: rowLayout.data

    hoverEnabled: false
    activeFocusOnTab: false
    background: Item {}
    topPadding: 26
    bottomPadding: 6
    leftPadding: 0
    rightPadding: 0
    icon {
        width: Platform.Units.iconSizes.small
        height: Platform.Units.iconSizes.small
    }
    Accessible.role: Accessible.Heading

    contentItem: RowLayout {
        id: rowLayout
        spacing: 12

        Primitives.Icon {
            Layout.alignment: Qt.AlignVCenter
            implicitWidth: listSection.icon.width
            implicitHeight: listSection.icon.height
            source: listSection.icon.name.length > 0 ? listSection.icon.name : listSection.icon.source
            visible: valid
        }

        AtomHeading {
            title: listSection.text
            topSpace: 0
            bottomSpace: 0
            elide: Text.ElideRight
            Layout.fillWidth: true
            Layout.alignment: Qt.AlignVCenter
            Accessible.ignored: true
        }
    }
}
