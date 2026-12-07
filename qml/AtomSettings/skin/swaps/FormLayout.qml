// Atom's FormLayout: open sanded-glass two-column .flow layout matching settings-final.html.
// Preserves 100% of Kirigami.FormLayout's public API (wideMode, twinFormLayouts, scrollablePage,
// and Kirigami.FormData on every child). Sections render as Hubot Sans 24px headings; field labels
// sit in small-caps ABOVE their controls; rows collapse height to 0 instead of setting visible=false
// so dynamic KCM visibility bindings always recover.
import QtQuick
import QtQuick.Layouts
import QtQuick.Templates as T
import org.kde.kirigami.layouts as KirigamiLayouts
import AtomSkin 1.0
import AtomParts 1.0

Item {
    id: root

    // Kirigami.FormLayout public API
    property bool wideMode: width >= 960
    property list<Item> twinFormLayouts
    property var scrollablePage: null

    function ensureVisible(item) {
        if (item && root.scrollablePage && typeof root.scrollablePage.ensureVisible === "function") {
            const fl = root.scrollablePage.flickable
            if (fl && fl.contentItem) {
                const pos = fl.contentItem.mapFromItem(item, 0, 0)
                root.scrollablePage.ensureVisible(item, pos.x - item.x, pos.y - item.y)
            }
        }
    }

    implicitWidth: Math.max(360, col.implicitWidth)
    implicitHeight: col.implicitHeight
    Layout.fillWidth: true
    Layout.preferredHeight: col.implicitHeight
    Accessible.role: Accessible.Form

    ColumnLayout {
        id: col
        anchors {
            left: parent.left
            right: parent.right
            top: parent.top
        }
        spacing: 4
    }

    // Hidden sink keeps Kirigami section Separator items alive without painting them
    Item {
        id: sink
        visible: false
        width: 0
        height: 0
    }

    // A section: Hubot Sans heading + responsive two-column flow grid (NO boxed card cage!)
    Component {
        id: groupComp
        ColumnLayout {
            id: grp
            property string title: ""
            property int groupIndex: 0
            property var cells: []
            property alias grid: gridBox

            readonly property bool shown: {
                for (let i = 0; i < cells.length; i++) {
                    if (cells[i] && cells[i].shown)
                        return true
                }
                return false
            }

            Layout.fillWidth: true
            spacing: 4
            Layout.preferredHeight: shown ? -1 : 0
            Layout.maximumHeight: shown ? Infinity : 0
            opacity: shown ? 1 : 0
            clip: !shown

            AtomHeading {
                id: headItem
                Layout.fillWidth: true
                title: grp.title
                topSpace: grp.groupIndex === 0 ? 14 : 34
                bottomSpace: 4
                visible: text.length > 0 && grp.shown
            }

            GridLayout {
                id: gridBox
                Layout.fillWidth: true
                columns: root.width >= 960 ? 2 : 1
                columnSpacing: 44
                rowSpacing: 4
            }
        }
    }

    // A field cell: small-caps label ABOVE control(s). Consecutive RadioButtons flow horizontally as chips.
    Component {
        id: cellComp
        Item {
            id: cell
            property var items: []
            property bool isRadioGroup: false
            property alias fieldBox: fieldCol
            property alias radioFlow: radioRow

            readonly property Item firstItem: items.length > 0 ? items[0] : null
            readonly property string rawLabel: firstItem ? (firstItem.KirigamiLayouts.FormData.label || "") : ""
            readonly property bool shown: {
                for (let i = 0; i < items.length; i++) {
                    const it = items[i]
                    if (it && it.visible)
                        return true
                }
                return false
            }
            readonly property bool wideSpan: {
                for (let i = 0; i < items.length; i++) {
                    const it = items[i]
                    if (!it) continue
                    if (it instanceof T.Slider) return true
                    if (it instanceof T.TextArea) return true
                    const isCompactControl = (it instanceof T.ComboBox)
                        || (it instanceof T.CheckBox)
                        || (it instanceof T.Switch)
                        || (it instanceof T.SpinBox)
                        || (it instanceof T.TextField)
                        || (it instanceof T.RadioButton)
                        || (it instanceof T.AbstractButton)
                    if (!isCompactControl && it.Layout && it.Layout.fillWidth) return true
                    if (it.implicitWidth > 500) return true
                    const s = String(it)
                    if (s.indexOf("ListView") >= 0 || s.indexOf("GridView") >= 0 || s.indexOf("ScrollView") >= 0)
                        return true
                }
                return isRadioGroup && items.length > 3
            }

            Layout.fillWidth: true
            Layout.alignment: Qt.AlignTop | Qt.AlignLeft
            Layout.columnSpan: (root.width >= 960 && wideSpan) ? 2 : 1
            implicitWidth: Math.max(120, innerCol.implicitWidth)
            implicitHeight: shown ? innerCol.implicitHeight : 0
            Layout.preferredHeight: implicitHeight
            opacity: shown ? 1 : 0
            clip: !shown

            ColumnLayout {
                id: innerCol
                anchors {
                    left: parent.left
                    right: parent.right
                    top: parent.top
                }
                spacing: 0

                AtomLabel {
                    id: cellLabel
                    Layout.fillWidth: true
                    labelText: cell.rawLabel
                    topSpace: 18
                    bottomSpace: 10
                }

                Flow {
                    id: radioRow
                    Layout.fillWidth: true
                    Layout.topMargin: cellLabel.hasContent ? 0 : 12
                    visible: cell.isRadioGroup
                    spacing: 10
                }

                ColumnLayout {
                    id: fieldCol
                    Layout.fillWidth: true
                    Layout.topMargin: cellLabel.hasContent ? 0 : 12
                    visible: !cell.isRadioGroup
                    spacing: 10
                }
            }
        }
    }

    property var activeGroup: null
    property var activeCell: null
    property int groupCount: 0

    function openGroup(title) {
        activeGroup = groupComp.createObject(col, { title: title, groupIndex: groupCount })
        groupCount += 1
        activeCell = null
    }

    function adoptChild(item: Item) {
        if (!item || item === col || item === sink || item instanceof Repeater)
            return
        const fd = item.KirigamiLayouts.FormData
        if (fd && fd.isSection) {
            openGroup(fd.label || "")
            item.parent = sink
            return
        }
        if (activeGroup === null)
            openGroup("")

        const hasLabel = fd && fd.label && fd.label.length > 0
        const isRadio = (item instanceof T.RadioButton)

        if (hasLabel || activeCell === null || (activeCell.isRadioGroup && !isRadio)) {
            activeCell = cellComp.createObject(activeGroup.grid, { isRadioGroup: isRadio })
            activeGroup.cells = activeGroup.cells.concat([activeCell])
        } else if (isRadio && !activeCell.isRadioGroup && activeCell.items.length === 1 && (activeCell.items[0] instanceof T.RadioButton)) {
            activeCell.isRadioGroup = true
            activeCell.items[0].parent = activeCell.radioFlow
        }

        activeCell.items = activeCell.items.concat([item])
        if (activeCell.isRadioGroup) {
            item.parent = activeCell.radioFlow
        } else {
            item.parent = activeCell.fieldBox
            if (item instanceof T.ComboBox && item.atomIsChipMode) {
                item.Layout.preferredWidth = -1
                item.Layout.fillWidth = true
            }
            if (item.Layout && item.Layout.alignment === 0)
                item.Layout.alignment = Qt.AlignLeft | Qt.AlignVCenter
        }
    }

    function relayout() {
        const kids = Array.from(root.children)
        for (let i = 0; i < kids.length; i++)
            adoptChild(kids[i])
    }

    onChildrenChanged: Qt.callLater(relayout)
    Component.onCompleted: relayout()
}
