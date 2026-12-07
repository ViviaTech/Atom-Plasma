// Atom ComboBox swap (inherits QtQuick.Templates.ComboBox directly):
// - Non-editable with <= 4 short options: renders as inline Atom chips (filled ink = chosen)
// - Non-editable with > 4 or long options: renders as Atom glass pill; opens ModalSheet picker via PickerBridge
//   (or an opaque glass popup when PickerBridge.hostActive is false)
// - Editable: renders as Atom glass text well + dropdown trigger
import QtQuick
import QtQuick.Layouts
import QtQuick.Templates as T
import org.kde.kirigami.layouts as KirigamiLayouts
import AtomSkin 1.0

T.ComboBox {
    id: control

    property int _rev: 0
    readonly property var atomOptions: {
        void _rev
        const n = control.count
        const out = []
        for (let i = 0; i < n; i++)
            out.push(String(control.textAt(i) ?? ""))
        return out
    }
    readonly property bool atomIsChipMode: {
        if (control.editable) return false
        const opts = atomOptions
        if (opts.length === 0 || opts.length > 4) return false
        if (control.Layout.maximumWidth > 0 && control.Layout.maximumWidth < 240) return false
        let totalChars = 0
        for (let i = 0; i < opts.length; i++) {
            const len = opts[i].length
            if (len === 0 || len > 26) return false
            totalChars += len
        }
        return totalChars <= 72
    }

    readonly property string atomTitle: {
        const fl = String(control.KirigamiLayouts.FormData.label || "")
        const clean = fl.replace(/&(?=[A-Za-z0-9])/g, "").replace(/:\s*$/, "").trim()
        if (clean.length > 0) return clean
        if (control.Accessible.name && control.Accessible.name.length > 0) return control.Accessible.name
        return "Choose an option"
    }

    function atomSelectIndex(idx) {
        if (idx < 0 || idx >= control.count) return
        if (control.currentIndex !== idx)
            control.currentIndex = idx
        control.activated(idx)
    }

    function atomOpenPicker() {
        if (control.count <= 0) return
        if (PickerBridge.hostActive) {
            PickerBridge.requestPicker(control.atomTitle, control.atomOptions, control.currentIndex, control)
        } else if (control.popup) {
            control.popup.open()
        }
    }

    onModelChanged: _rev++
    onCountChanged: _rev++
    onTextRoleChanged: _rev++
    onDisplayTextChanged: _rev++
    onCurrentIndexChanged: _rev++

    Connections {
        target: PickerBridge
        function onPickerCompleted(targetObj, chosenIndex) {
            if (targetObj === control && chosenIndex >= 0 && chosenIndex < control.count)
                control.atomSelectIndex(chosenIndex)
        }
    }

    hoverEnabled: true
    wheelEnabled: false
    activeFocusOnTab: !atomIsChipMode
    readonly property Item atomLensTarget: atomIsChipMode ? null : (control.editable ? editPill : pickerPill)
    readonly property real atomLensRadius: control.editable ? 14 : 21
    padding: 0
    font.family: Skin.uiFont || "Inter"
    font.pixelSize: 15
    font.weight: Font.Medium

    readonly property real atomChipsNaturalWidth: {
        void _rev
        if (!atomIsChipMode) return 0
        let total = 0
        const n = chipRep.count
        for (let i = 0; i < n; i++) {
            const it = chipRep.itemAt(i)
            total += it ? it.implicitWidth : (String(atomOptions[i] || "").length * 9 + 40)
            if (i > 0) total += 10
        }
        return Math.max(120, Math.min(620, total))
    }

    implicitWidth: atomIsChipMode
        ? atomChipsNaturalWidth
        : control.editable
            ? Math.max(220, editPill.implicitWidth)
            : Math.max(150, pickerPill.implicitWidth)
    implicitHeight: atomIsChipMode ? Math.max(42, chipFlow.implicitHeight) : 42

    Keys.onReturnPressed: event => {
        if (!control.editable && !control.atomIsChipMode && PickerBridge.hostActive) {
            control.atomOpenPicker()
            event.accepted = true
        }
    }
    Keys.onEnterPressed: event => {
        if (!control.editable && !control.atomIsChipMode && PickerBridge.hostActive) {
            control.atomOpenPicker()
            event.accepted = true
        }
    }
    Keys.onSpacePressed: event => {
        if (!control.editable && !control.atomIsChipMode && PickerBridge.hostActive) {
            control.atomOpenPicker()
            event.accepted = true
        }
    }

    background: Item {}
    indicator: Item { visible: false; implicitWidth: 0; implicitHeight: 0 }

    contentItem: Item {
        id: hostContent
        implicitWidth: control.implicitWidth
        implicitHeight: control.implicitHeight

        // Mode 1: Inline Atom chips
        Flow {
            id: chipFlow
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            visible: control.atomIsChipMode
            spacing: 10

            Repeater {
                id: chipRep
                model: control.atomIsChipMode ? control.atomOptions : []
                delegate: Rectangle {
                    id: chipItem
                    required property int index
                    required property string modelData

                    readonly property bool isChosen: control.currentIndex === chipItem.index
                    readonly property bool atomKcmTarget: true
                    readonly property bool atomChosen: isChosen
                    readonly property string atomGroupTag: "combo:" + control.atomTitle
                    readonly property string atomTip: chipItem.modelData
                    readonly property string atomHelp: control.atomTitle
                    readonly property real atomLensRadius: 21

                    function atomActivate() {
                        control.atomSelectIndex(chipItem.index)
                    }

                    activeFocusOnTab: true
                    implicitWidth: chipLab.implicitWidth + 36
                    implicitHeight: 42
                    width: implicitWidth
                    height: 42
                    radius: 21
                    color: isChosen
                        ? (Skin.ink ?? "#e6e8f0")
                        : (chipMouse.containsMouse ? (Skin.glass2 ?? Qt.rgba(1, 1, 1, 0.12)) : (Skin.glass ?? Qt.rgba(1, 1, 1, 0.07)))
                    border.width: isChosen ? 0 : 1
                    border.color: Skin.rim ?? Qt.rgba(1, 1, 1, 0.11)
                    opacity: control.enabled ? 1.0 : 0.45

                    Behavior on color { ColorAnimation { duration: 140 } }

                    Text {
                        id: chipLab
                        anchors.centerIn: parent
                        text: chipItem.modelData
                        color: chipItem.isChosen ? (Skin.surfaceLowest ?? "#12131a") : (Skin.ink ?? "#e6e8f0")
                        font.family: Skin.uiFont || "Inter"
                        font.pixelSize: 15
                        font.weight: Font.Medium
                    }

                    MouseArea {
                        id: chipMouse
                        anchors.fill: parent
                        enabled: control.enabled
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: control.atomSelectIndex(chipItem.index)
                    }
                }
            }
        }

        // Mode 2: Glass pill opening ModalSheet picker (or glass popup)
        Rectangle {
            id: pickerPill
            visible: !control.atomIsChipMode && !control.editable
            anchors.left: parent.left
            anchors.verticalCenter: parent.verticalCenter
            width: Math.min(parent.width, Math.max(implicitWidth, 160))
            height: 42
            implicitWidth: pillRow.implicitWidth + 32
            radius: 21
            color: (pillMouse.containsMouse || control.hovered || control.down)
                ? (Skin.glass2 ?? Qt.rgba(1, 1, 1, 0.12))
                : (Skin.glass ?? Qt.rgba(1, 1, 1, 0.07))
            border.width: 1
            border.color: Skin.rim ?? Qt.rgba(1, 1, 1, 0.11)
            opacity: control.enabled ? 1.0 : 0.45

            Behavior on color { ColorAnimation { duration: 140 } }

            RowLayout {
                id: pillRow
                anchors {
                    left: parent.left
                    right: parent.right
                    verticalCenter: parent.verticalCenter
                    leftMargin: 18
                    rightMargin: 14
                }
                spacing: 10

                Text {
                    Layout.fillWidth: true
                    text: control.displayText
                    color: Skin.ink ?? "#e6e8f0"
                    font.family: Skin.uiFont || "Inter"
                    font.pixelSize: 15
                    font.weight: Font.Medium
                    elide: Text.ElideRight
                }

                Text {
                    text: "unfold_more"
                    color: Skin.ink2 ?? "#a9b1d6"
                    font.family: Skin.iconFont || "Material Symbols Rounded"
                    font.pixelSize: 19
                    font.variableAxes: ({ "opsz": 24, "wght": 400 })
                }
            }

            MouseArea {
                id: pillMouse
                anchors.fill: parent
                enabled: control.enabled && !control.atomIsChipMode && !control.editable && PickerBridge.hostActive
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onClicked: control.atomOpenPicker()
            }
        }

        // Mode 3: Editable glass well + dropdown button
        Rectangle {
            id: editPill
            visible: control.editable
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            height: 42
            implicitWidth: 240
            radius: 14
            color: Skin.glass ?? Qt.rgba(1, 1, 1, 0.07)
            border.width: editField.activeFocus ? 1.5 : 1
            border.color: editField.activeFocus ? (Skin.ink ?? "#e6e8f0") : (Skin.rim ?? Qt.rgba(1, 1, 1, 0.11))
            opacity: control.enabled ? 1.0 : 0.45

            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: 14
                anchors.rightMargin: 8
                spacing: 6

                TextInput {
                    id: editField
                    Layout.fillWidth: true
                    Layout.alignment: Qt.AlignVCenter
                    clip: true
                    enabled: control.editable && control.enabled
                    text: control.editText
                    color: Skin.ink ?? "#e6e8f0"
                    selectionColor: Skin.primary ?? "#7aa2f7"
                    selectedTextColor: Skin.onPrimary ?? "#12131a"
                    font.family: Skin.uiFont || "Inter"
                    font.pixelSize: 15
                    font.weight: Font.Medium
                    validator: control.validator
                    inputMethodHints: control.inputMethodHints
                    onTextEdited: control.editText = text
                    onAccepted: control.accepted()
                }

                Rectangle {
                    Layout.preferredWidth: 28
                    Layout.preferredHeight: 28
                    radius: 14
                    color: dropMouse.containsMouse ? (Skin.glass2 ?? Qt.rgba(1, 1, 1, 0.12)) : "transparent"

                    Text {
                        anchors.centerIn: parent
                        text: "expand_more"
                        color: Skin.ink2 ?? "#a9b1d6"
                        font.family: Skin.iconFont || "Material Symbols Rounded"
                        font.pixelSize: 19
                        font.variableAxes: ({ "opsz": 24, "wght": 400 })
                    }

                    MouseArea {
                        id: dropMouse
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: {
                            if (control.popup && control.popup.visible) control.popup.close()
                            else if (control.popup) control.popup.open()
                        }
                    }
                }
            }
        }
    }

    delegate: T.ItemDelegate {
        id: popDel
        required property var model
        required property int index

        width: ListView.view ? ListView.view.width : control.width
        implicitHeight: 44
        leftPadding: 16
        rightPadding: 16
        highlighted: control.highlightedIndex === popDel.index
        hoverEnabled: true
        text: control.textRole ? (Array.isArray(control.model) ? popDel.model[control.textRole] : (popDel.model[control.textRole] ?? control.textAt(popDel.index))) : control.textAt(popDel.index)

        contentItem: Text {
            text: popDel.text
            color: Skin.ink ?? "#e6e8f0"
            font.family: Skin.uiFont || "Inter"
            font.pixelSize: 15
            font.weight: control.currentIndex === popDel.index ? Font.DemiBold : Font.Normal
            verticalAlignment: Text.AlignVCenter
            elide: Text.ElideRight
        }

        background: Rectangle {
            radius: 10
            color: (popDel.hovered || popDel.highlighted) ? (Skin.glass2 ?? Qt.rgba(1, 1, 1, 0.12)) : "transparent"
        }
    }

    // Opaque Atom glass popup fallback when PickerBridge is inactive or popup.open() is called directly
    popup: T.Popup {
        y: control.height + 6
        width: Math.max(control.width, 220)
        implicitHeight: Math.min(popupList.contentHeight + 16, 420)
        padding: 8

        contentItem: ListView {
            id: popupList
            clip: true
            implicitHeight: contentHeight
            model: control.popup.visible ? control.delegateModel : null
            currentIndex: control.highlightedIndex
            spacing: 2
            boundsBehavior: Flickable.StopAtBounds
        }

        background: Rectangle {
            radius: 16
            color: Skin.surfaceContainer ?? "#24283b"
            border.width: 1
            border.color: Skin.rim ?? Qt.rgba(1, 1, 1, 0.14)
        }
    }
}
