// Atom Kirigami.FormEntry: open sanded-glass entry with small-caps label ABOVE contentItem.
// Never wraps entries in opaque boxed rows; keeps full FT.FormEntry public API.
import QtQuick
import QtQuick.Layouts
import QtQuick.Templates as T
import org.kde.kirigami.primitives as Primitives
import org.kde.kirigami.layouts as KirigamiLayouts
import org.kde.kirigami.forms.private.templates as FT
import AtomSkin 1.0
import AtomParts 1.0

FT.FormEntry {
    id: root

    // Internal compatibility property read by FT.Form
    readonly property real __textLabelWidth: 0
    readonly property bool isAtomWide: root.fullWidth || (root.contentItem ? (root.contentItem.implicitWidth > 460) : false)

    Layout.fillWidth: true
    implicitWidth: Math.max(contentCol.implicitWidth, 120)
    implicitHeight: entryVisible ? contentCol.implicitHeight : 0
    Layout.preferredHeight: implicitHeight
    Layout.minimumHeight: implicitHeight
    opacity: entryVisible ? 1 : 0
    clip: !entryVisible

    readonly property bool entryVisible: {
        if (root.contentItem && root.contentItem.visible) return true
        if (root.leadingItems.length > 0 || root.trailingItems.length > 0) return true
        if (String(root.title || "").length > 0 || String(root.subtitle || "").length > 0) return true
        return false
    }

    hovered: clickArea.containsMouse

    // Harvest subtitle or buddy mnemonic safely
    Item {
        id: mnemonicHelper
        visible: false
        Primitives.MnemonicData.enabled: {
            const buddy = root.contentItem ? root.contentItem.KirigamiLayouts.FormData.buddyFor : null
            if (buddy && buddy.enabled && buddy.visible && buddy.activeFocusOnTab) {
                const bm = buddy.Primitives.MnemonicData
                return !bm.label || !bm.enabled
            }
            return false
        }
        Primitives.MnemonicData.controlType: Primitives.MnemonicData.FormLabel
        Primitives.MnemonicData.label: root.title
    }

    function invokePickerOn(obj) {
        if (typeof obj.atomOpenPicker === "function") {
            obj.atomOpenPicker()
            return true
        }
        return false
    }

    function triggerBuddy() {
        const buddy = root.contentItem ? root.contentItem.KirigamiLayouts.FormData.buddyFor : null
        if (!buddy) return
        buddy.forceActiveFocus(Qt.ShortcutFocusReason)
        if (buddy instanceof T.AbstractButton) {
            (buddy as T.AbstractButton).animateClick()
        } else if (buddy instanceof T.ComboBox) {
            const cb = buddy as T.ComboBox
            if (!root.invokePickerOn(cb) && cb.popup)
                cb.popup.open()
        }
    }

    Shortcut {
        sequence: mnemonicHelper.Primitives.MnemonicData.sequence
        onActivated: root.triggerBuddy()
    }

    MouseArea {
        id: clickArea
        anchors.fill: parent
        enabled: root.clickEnabled
        hoverEnabled: true
        cursorShape: root.clickEnabled ? Qt.PointingHandCursor : Qt.ArrowCursor
        onClicked: {
            if (!root.clickEnabled) return
            root.triggerBuddy()
            root.clicked()
        }
    }

    ColumnLayout {
        id: contentCol
        anchors {
            left: parent.left
            right: parent.right
            top: parent.top
        }
        spacing: 0

        AtomLabel {
            id: entryTitle
            Layout.fillWidth: true
            labelText: mnemonicHelper.Primitives.MnemonicData.plainTextLabel || root.title
            topSpace: 18
            bottomSpace: 10
        }

        RowLayout {
            id: controlRow
            Layout.fillWidth: true
            Layout.topMargin: entryTitle.hasContent ? 0 : 12
            spacing: 12

            RowLayout {
                id: leadingBox
                visible: children.length > 0 && implicitWidth > 0
                spacing: 8
                Layout.alignment: Qt.AlignVCenter
                children: root.leadingItems
            }

            T.Control {
                id: contentSlot
                padding: 0
                spacing: 8
                readonly property real _ciW: contentItem ? Math.max(contentItem.implicitWidth, contentItem.Layout.preferredWidth > 0 ? contentItem.Layout.preferredWidth : 0) : 0
                readonly property real _ciH: contentItem ? Math.max(contentItem.implicitHeight, contentItem.Layout.preferredHeight > 0 ? contentItem.Layout.preferredHeight : 0) : 0
                implicitWidth: _ciW
                implicitHeight: _ciH
                Layout.fillWidth: contentItem ? (root.fullWidth || contentItem.Layout.fillWidth || _ciW > 420) : false
                Layout.minimumWidth: contentItem ? Math.max(0, contentItem.Layout.minimumWidth) : 0
                Layout.preferredWidth: _ciW
                Layout.maximumWidth: {
                    if (contentItem && contentItem.Layout.maximumWidth > 0 && isFinite(contentItem.Layout.maximumWidth))
                        return contentItem.Layout.maximumWidth
                    return root.fullWidth ? 780 : 620
                }
                Layout.preferredHeight: _ciH
                Layout.minimumHeight: _ciH
                Layout.alignment: Qt.AlignVCenter | Qt.AlignLeft
                visible: contentItem !== null
                contentItem: root.contentItem
            }

            Item {
                Layout.fillWidth: !contentSlot.Layout.fillWidth
                visible: trailingBox.visible
            }

            RowLayout {
                id: trailingBox
                visible: children.length > 0 && implicitWidth > 0
                spacing: 8
                Layout.alignment: Qt.AlignVCenter | Qt.AlignRight
                children: root.trailingItems
            }
        }

        Text {
            id: subText
            Layout.fillWidth: true
            Layout.topMargin: 6
            visible: text.length > 0
            text: root.subtitle
            color: Skin.ink2 ?? "#a9b1d6"
            font.family: Skin.uiFont || "Inter"
            font.pixelSize: 13
            wrapMode: Text.WordWrap
            onLinkActivated: link => Qt.openUrlExternally(link)
            HoverHandler {
                cursorShape: parent.hoveredLink.length > 0 ? Qt.PointingHandCursor : Qt.ArrowCursor
            }
        }
    }
}
