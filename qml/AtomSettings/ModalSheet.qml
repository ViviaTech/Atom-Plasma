// Modal glass sheet matching guide/04-keep-display.jpg, guide/06-picker.jpg, and unsaved changes confirmation:
// - Scrim + centered 660px radius 28 glass card (380ms calm scale from 0.97 + opacity)
// - Modes:
//   * "unsaved":     Unsaved changes confirmation (Cancel, Discard, Apply)
//   * "keepDisplay": 15-second live countdown ("Keep these display settings?", Go back + Keep; focus starts on Keep)
//   * "picker":      Scrollable radio option list (focus starts on currentIndex)
import QtQuick
import QtQuick.Layouts
import QtQuick.Effects
import AtomSkin 1.0
import Rice
import "controls"

Item {
    id: modal

    required property var nav
    property bool open: false
    property string mode: ""                // "unsaved" | "keepDisplay" | "picker"
    property bool instantMotion: false

    // "unsaved" payload
    property string unsavedPageName: ""

    // "keepDisplay" payload
    property string keepSummary: ""
    property int keepSeconds: 15

    // "picker" payload
    property string pickerTitle: ""
    property var pickerOptions: []
    property int pickerCurrentIndex: 0

    signal unsavedCancel()
    signal unsavedDiscard()
    signal unsavedApply()
    signal keepConfirmed()
    signal keepReverted()
    signal pickerChosen(int index)
    signal pickerDismissed()

    visible: open
    enabled: open
    z: 50

    function preferredFocusKey() {
        if (mode === "keepDisplay") return "m:keep"
        if (mode === "unsaved") return "m:apply"
        if (mode === "picker") {
            const idx = Math.max(0, Math.min((pickerOptions || []).length - 1, pickerCurrentIndex))
            return "m:opt:" + idx
        }
        return ""
    }

    function revealModalItem(item) {
        if (mode !== "picker" || !item || !pickerFlick) return
        const pt = item.mapToItem(pickerFlick.contentItem, 0, 0)
        const margin = 48
        let target = null
        if (pt.y - margin < pickerFlick.contentY)
            target = pt.y - margin
        else if (pt.y + item.height + margin > pickerFlick.contentY + pickerFlick.height)
            target = pt.y + item.height + margin - pickerFlick.height
        if (target === null) return
        const maxY = Math.max(0, pickerFlick.contentHeight - pickerFlick.height)
        pickerFlick.contentY = Math.max(0, Math.min(maxY, target))
    }

    function cancelCurrent() {
        if (mode === "unsaved") unsavedCancel()
        else if (mode === "keepDisplay") keepReverted()
        else if (mode === "picker") pickerDismissed()
    }

    onOpenChanged: {
        if (open && !instantMotion) {
            sheetCard.scale = 0.97
            sheetCard.opacity = 0.05
            scrimRect.opacity = 0.05
            enterAnim.restart()
        } else if (open) {
            sheetCard.scale = 1.0
            sheetCard.opacity = 1.0
            scrimRect.opacity = 1.0
        }
    }

    ParallelAnimation {
        id: enterAnim
        NumberAnimation { target: scrimRect; property: "opacity"; from: 0.05; to: 1; duration: Tokens.ms(260); easing.type: Easing.BezierSpline; easing.bezierCurve: Tokens.calmIn }
        NumberAnimation { target: sheetCard; property: "opacity"; from: 0.05; to: 1; duration: Tokens.ms(320); easing.type: Easing.BezierSpline; easing.bezierCurve: Tokens.calmIn }
        NumberAnimation { target: sheetCard; property: "scale"; from: 0.97; to: 1.0; duration: Tokens.ms(380); easing.type: Easing.BezierSpline; easing.bezierCurve: Tokens.calmIn }
    }

    // Scrim (clicking outside cancels modal)
    Rectangle {
        id: scrimRect
        anchors.fill: parent
        color: C.alpha(Skin.surfaceLowest ?? "#12131a", 0.56)

        MouseArea {
            anchors.fill: parent
            onClicked: modal.cancelCurrent()
        }
    }

    // Centered glass sheet (660px wide, radius 28)
    Item {
        id: sheetCard
        anchors.centerIn: parent
        width: Math.min(660, parent.width - 64)
        implicitHeight: Math.min(820, sheetCol.implicitHeight + 56)
        height: implicitHeight

        RectangularShadow {
            anchors.fill: cardBg
            radius: 28
            blur: 60
            offset.y: 28
            color: Qt.rgba(0, 0, 0, 0.48)
        }

        Rectangle {
            id: cardBg
            anchors.fill: parent
            radius: 28
            color: C.alpha(Skin.surfaceContainer ?? "#24283b", 0.92)
            border.width: 1
            border.color: Skin.rim ?? Qt.rgba(1, 1, 1, 0.14)
        }

        // Prevent clicks inside card from dismissing scrim
        MouseArea {
            anchors.fill: parent
        }

        ColumnLayout {
            id: sheetCol
            anchors {
                left: parent.left
                right: parent.right
                top: parent.top
                leftMargin: 30
                rightMargin: 30
                topMargin: 30
            }
            spacing: 0

            // Title (Hubot Sans 32px wght 650 wdth 110)
            Text {
                Layout.fillWidth: true
                text: modal.mode === "keepDisplay"
                    ? "Keep these display settings?"
                    : modal.mode === "unsaved"
                        ? "Unsaved changes"
                        : modal.pickerTitle
                color: Skin.ink ?? "#e6e8f0"
                font.family: Skin.wideFont || "Hubot Sans"
                font.pixelSize: 32
                font.weight: Font.DemiBold
                font.variableAxes: ({ "wdth": 110, "wght": 650 })
                lineHeight: 1.08
                wrapMode: Text.WordWrap
            }

            // Body copy
            Text {
                Layout.fillWidth: true
                Layout.topMargin: 10
                Layout.bottomMargin: 20
                color: Skin.ink2 ?? "#a9b1d6"
                font.family: Skin.uiFont || "Inter"
                font.pixelSize: 15
                lineHeight: 1.4
                wrapMode: Text.WordWrap
                text: {
                    if (modal.mode === "keepDisplay") {
                        const prefix = modal.keepSummary ? (modal.keepSummary + ". ") : ""
                        return prefix + "The screens go back in " + modal.keepSeconds + " s unless you keep them."
                    }
                    if (modal.mode === "unsaved") {
                        const pgName = modal.unsavedPageName || "this page"
                        return "You have unsaved changes on " + pgName + ". Apply them before leaving?"
                    }
                    return "Pick one option from the list below."
                }
            }

            // Mode: Picker scrollable radio list
            Flickable {
                id: pickerFlick
                visible: modal.mode === "picker"
                Layout.fillWidth: true
                Layout.preferredHeight: Math.min(540, pickerCol.implicitHeight)
                contentWidth: width
                contentHeight: pickerCol.implicitHeight
                clip: true
                boundsBehavior: Flickable.StopAtBounds

                ColumnLayout {
                    id: pickerCol
                    width: pickerFlick.width
                    spacing: 10

                    Repeater {
                        model: modal.mode === "picker" ? (modal.pickerOptions || []) : []
                        delegate: AtomListRow {
                            required property int index
                            required property string modelData
                            readonly property bool isCurrent: index === modal.pickerCurrentIndex

                            Layout.fillWidth: true
                            nav: modal.nav
                            fkey: "m:opt:" + index
                            zone: "modal"
                            compact: true
                            chosen: isCurrent
                            glyph: isCurrent ? "radio_button_checked" : "radio_button_unchecked"
                            title: modelData
                            tip: modelData
                            help: ""
                            onTriggered: modal.pickerChosen(index)
                        }
                    }
                }
            }

            // Mode: Keep display settings actions
            Row {
                visible: modal.mode === "keepDisplay"
                Layout.alignment: Qt.AlignRight
                Layout.topMargin: 6
                spacing: 10

                AtomPill {
                    nav: modal.nav
                    fkey: "m:revert"
                    zone: "modal"
                    glyph: "undo"
                    text: "Go back"
                    tip: "Go back"
                    help: "The screens return to how they were."
                    onTriggered: modal.keepReverted()
                }

                AtomPill {
                    nav: modal.nav
                    fkey: "m:keep"
                    zone: "modal"
                    glyph: "check"
                    text: "Keep"
                    tip: "Keep"
                    help: "Keep the new display settings."
                    primaryStyle: true
                    onTriggered: modal.keepConfirmed()
                }
            }

            // Mode: Unsaved changes actions (Cancel, Discard, Apply)
            Row {
                visible: modal.mode === "unsaved"
                Layout.alignment: Qt.AlignRight
                Layout.topMargin: 6
                spacing: 10

                AtomPill {
                    nav: modal.nav
                    fkey: "m:cancel"
                    zone: "modal"
                    text: "Cancel"
                    tip: "Cancel"
                    help: "Stay on this page."
                    onTriggered: modal.unsavedCancel()
                }

                AtomPill {
                    nav: modal.nav
                    fkey: "m:discard"
                    zone: "modal"
                    glyph: "undo"
                    text: "Discard"
                    tip: "Discard"
                    help: "Throw away unsaved changes and continue."
                    onTriggered: modal.unsavedDiscard()
                }

                AtomPill {
                    nav: modal.nav
                    fkey: "m:apply"
                    zone: "modal"
                    glyph: "check"
                    text: "Apply"
                    tip: "Apply"
                    help: "Save your changes and continue."
                    primaryStyle: true
                    onTriggered: modal.unsavedApply()
                }
            }
        }
    }
}
