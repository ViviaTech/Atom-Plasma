// Atom glass list row (minHeight 66, radius 16, maxWidth 1000).
// Matches settings-final.html .li: leading glyph/icon/code badge, bold title + muted subtitle,
// right value column, optional trailing custom controls (`trailingContent`), optional chevron/arrow.
import QtQuick
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
import AtomSkin 1.0

Item {
    id: rowItem

    required property var nav
    property string fkey: ""
    property string zone: "main"
    property string actionKind: "opt"
    property string tip: title
    property string help: subtitle
    property string glyph: ""
    property string iconName: ""
    property string codeBadge: ""
    property string title: ""
    property string subtitle: ""
    property string valueText: ""
    property string valueSub: ""
    property string trailingGlyph: ""       // e.g. "chevron_right" or "north_east"
    property bool quiet: false              // non-clickable container row (e.g. Atom Features)
    property bool compact: false            // minHeight 56 for modal picker lists
    property bool chosen: false
    property Item sectionItem: null
    default property alias trailingContent: trailingSlot.data

    signal triggered(string how)

    readonly property alias rowMark: fm

    implicitWidth: 680
    implicitHeight: Math.max(compact ? 56 : 66, innerRow.implicitHeight + 20)

    Rectangle {
        anchors.fill: parent
        radius: 16
        color: (!rowItem.quiet && fm.hovered)
            ? (Skin.glass2 ?? Qt.rgba(1, 1, 1, 0.12))
            : (Skin.glass ?? Qt.rgba(1, 1, 1, 0.07))
        border.width: 1
        border.color: Skin.rim ?? Qt.rgba(1, 1, 1, 0.11)

        Behavior on color { ColorAnimation { duration: 140 } }
    }

    FocusMark {
        id: fm
        anchors.fill: parent
        nav: rowItem.nav
        fkey: rowItem.fkey
        zone: rowItem.zone
        actionKind: rowItem.quiet ? "none" : rowItem.actionKind
        tip: rowItem.tip
        help: rowItem.help
        chosen: rowItem.chosen
        lensRadius: 16
        focusEnabled: !rowItem.quiet
        interactiveMouse: !rowItem.quiet
        sectionItem: rowItem.sectionItem
        onActivated: how => { if (!rowItem.quiet) rowItem.triggered(how) }
    }

    RowLayout {
        id: innerRow
        anchors {
            left: parent.left
            right: parent.right
            verticalCenter: parent.verticalCenter
            leftMargin: 18
            rightMargin: 14
        }
        spacing: 16

        // Optional 2-letter code badge
        Rectangle {
            visible: rowItem.codeBadge.length > 0
            Layout.preferredWidth: 40
            Layout.preferredHeight: 28
            Layout.alignment: Qt.AlignVCenter
            radius: 8
            color: Skin.glass2 ?? Qt.rgba(1, 1, 1, 0.12)

            Text {
                anchors.centerIn: parent
                text: rowItem.codeBadge
                color: Skin.ink ?? "#e6e8f0"
                font.family: Skin.uiFont || "Inter"
                font.pixelSize: 13
                font.weight: Font.Bold
                font.letterSpacing: 0.5
            }
        }

        // Optional icon
        Kirigami.Icon {
            visible: rowItem.codeBadge.length === 0 && rowItem.iconName.length > 0
            Layout.preferredWidth: 30
            Layout.preferredHeight: 30
            Layout.alignment: Qt.AlignVCenter
            source: rowItem.iconName
        }

        // Optional Material glyph
        Text {
            visible: rowItem.codeBadge.length === 0 && rowItem.iconName.length === 0 && rowItem.glyph.length > 0
            Layout.preferredWidth: 30
            Layout.alignment: Qt.AlignVCenter
            horizontalAlignment: Text.AlignHCenter
            text: rowItem.glyph
            color: rowItem.chosen ? (Skin.ink ?? "#e6e8f0") : (Skin.ink2 ?? "#a9b1d6")
            font.family: Skin.iconFont || "Material Symbols Rounded"
            font.pixelSize: rowItem.compact ? 22 : 26
            font.variableAxes: ({ "opsz": 24, "wght": 400 })
        }

        // Title + subtitle
        ColumnLayout {
            Layout.fillWidth: true
            Layout.alignment: Qt.AlignVCenter
            spacing: 3

            Text {
                Layout.fillWidth: true
                text: rowItem.title
                color: Skin.ink ?? "#e6e8f0"
                font.family: Skin.uiFont || "Inter"
                font.pixelSize: 16
                font.weight: Font.DemiBold
                elide: Text.ElideRight
            }

            Text {
                Layout.fillWidth: true
                visible: rowItem.subtitle.length > 0
                text: rowItem.subtitle
                color: Skin.ink2 ?? "#a9b1d6"
                font.family: Skin.uiFont || "Inter"
                font.pixelSize: 14
                elide: Text.ElideRight
                wrapMode: Text.NoWrap
            }
        }

        // Optional right value
        ColumnLayout {
            visible: rowItem.valueText.length > 0
            Layout.alignment: Qt.AlignVCenter | Qt.AlignRight
            spacing: 2

            Text {
                Layout.alignment: Qt.AlignRight
                text: rowItem.valueText
                color: Skin.ink ?? "#e6e8f0"
                font.family: Skin.uiFont || "Inter"
                font.pixelSize: 16
                font.weight: Font.DemiBold
            }

            Text {
                visible: rowItem.valueSub.length > 0
                Layout.alignment: Qt.AlignRight
                text: rowItem.valueSub
                color: Skin.ink2 ?? "#a9b1d6"
                font.family: Skin.uiFont || "Inter"
                font.pixelSize: 13
            }
        }

        // Optional inline controls slot (e.g. Auto/On/Off chips or buttons)
        Row {
            id: trailingSlot
            visible: children.length > 0
            Layout.alignment: Qt.AlignVCenter | Qt.AlignRight
            spacing: 8
        }

        // Optional trailing chevron / external arrow
        Text {
            visible: rowItem.trailingGlyph.length > 0
            Layout.alignment: Qt.AlignVCenter
            text: rowItem.trailingGlyph
            color: Skin.ink2 ?? "#a9b1d6"
            font.family: Skin.iconFont || "Material Symbols Rounded"
            font.pixelSize: 22
            font.variableAxes: ({ "opsz": 24, "wght": 400 })
        }
    }
}
