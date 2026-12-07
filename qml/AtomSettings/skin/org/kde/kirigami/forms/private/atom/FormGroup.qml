// Atom Kirigami.FormGroup: NO boxed card cage! Open Hubot Sans 24px heading + two-column .flow grid.
// Wide entries (fullWidth, sliders, lists, FormActions, wide layouts) span both columns cleanly.
// FormSeparators are parked in a hidden sink so they never consume a grid column.
import QtQuick
import QtQuick.Layouts
import QtQuick.Templates as T
import org.kde.kirigami.forms.private.templates as FT
import AtomSkin 1.0
import AtomParts 1.0

FT.FormGroup {
    id: root

    default property alias entries: rawHolder.data

    Layout.fillWidth: true
    implicitWidth: Math.max(400, groupCol.implicitWidth)
    implicitHeight: shown ? groupCol.implicitHeight : 0
    Layout.preferredHeight: shown ? groupCol.implicitHeight : 0
    Layout.minimumHeight: shown ? groupCol.implicitHeight : 0
    opacity: shown ? 1 : 0
    clip: !shown

    // Kept for FT.Form compatibility
    readonly property real __maxTextLabelWidth: 0
    property real __assignedWidthForLabels: 0

    readonly property bool shown: {
        for (let i = 0; i < flowGrid.children.length; i++) {
            const c = flowGrid.children[i]
            if (c && c.visible && c.implicitHeight > 0)
                return true
        }
        return false
    }

    Item {
        id: sink
        visible: false
        width: 0
        height: 0
    }

    // Raw entry staging container; entries are adopted into the two-column grid dynamically
    Item {
        id: rawHolder
        visible: true
        width: 0
        height: 0
        onChildrenChanged: Qt.callLater(root.adoptEntries)
    }

    function isWideEntry(item) {
        if (!item) return false
        if (item.fullWidth === true) return true
        const typeStr = String(item)
        if (typeStr.indexOf("FormAction") >= 0) return true
        const ci = item.contentItem
        if (ci) {
            if (ci instanceof T.Slider) return true
            if (ci instanceof T.TextArea) return true
            const isCompact = (ci instanceof T.ComboBox)
                || (ci instanceof T.CheckBox)
                || (ci instanceof T.Switch)
                || (ci instanceof T.SpinBox)
                || (ci instanceof T.TextField)
                || (ci instanceof T.RadioButton)
                || (ci instanceof T.AbstractButton)
            if (!isCompact && ci.Layout && ci.Layout.fillWidth) return true
            if (ci.implicitWidth > 500) return true
            const cn = String(ci)
            if (cn.indexOf("Slider") >= 0 || cn.indexOf("ListView") >= 0 || cn.indexOf("ScrollView") >= 0)
                return true
        }
        return false
    }

    function adoptEntries() {
        const list = Array.from(rawHolder.children)
        for (let i = 0; i < list.length; i++) {
            const child = list[i]
            if (!child || child instanceof Repeater)
                continue
            const name = String(child)
            if (name.indexOf("FormSeparator") >= 0) {
                child.parent = sink
                continue
            }
            child.parent = flowGrid
            child.Layout.fillWidth = true
            child.Layout.alignment = Qt.AlignTop | Qt.AlignLeft
            child.Layout.columnSpan = Qt.binding(() => (flowGrid.columns > 1 && root.isWideEntry(child)) ? flowGrid.columns : 1)
        }
    }

    Component.onCompleted: adoptEntries()

    ColumnLayout {
        id: groupCol
        anchors {
            left: parent.left
            right: parent.right
            top: parent.top
        }
        spacing: 6

        AtomHeading {
            id: sectionHead
            Layout.fillWidth: true
            title: root.title
            visible: text.length > 0 && root.shown
            topSpace: 30
            bottomSpace: 4
        }

        GridLayout {
            id: flowGrid
            Layout.fillWidth: true
            columns: root.width >= 960 ? 2 : 1
            columnSpacing: 44
            rowSpacing: 10
        }
    }
}
