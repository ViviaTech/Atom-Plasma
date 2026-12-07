// Footer bar (height 66):
// - Left: "<b>FocusTip</b> HelpText" elided
// - Right: Explicit Apply cluster on editable pages (Discard subtle glass when dirty + Apply dim when clean,
//   bright solid Skin.ink with soft Skin.primary glow when dirty) + input-adaptive Key/Pad hints
//   (hidden for pointer).
import QtQuick
import QtQuick.Layouts
import AtomSkin 1.0
import Rice
import "controls"

Item {
    id: foot

    required property var nav
    property string captionTip: ""
    property string captionHelp: ""
    property bool editablePage: false
    property bool isDirty: false
    property string inputMode: "keys"       // "keys" | "pad" | "pointer"
    property bool modalOpen: false
    property bool modalIsKeep: false
    property bool typingActive: false
    property bool searchTyping: false
    property string focusZone: "rail"
    property string focusAction: "group"
    property bool inPage: false
    property bool inSearch: false
    property bool hasMultipleSections: false

    signal applyClicked()
    signal discardClicked()

    // Freeze pad-vs-key glyphs while fading out on pointer so icons never flicker mid-fade
    property bool showPadGlyphs: false
    onInputModeChanged: {
        if (inputMode !== "pointer")
            showPadGlyphs = (inputMode === "pad")
    }

    readonly property var hintItems: {
        const list = []
        if (modalOpen) {
            list.push({ kind: "ok", label: "Choose" })
            list.push({ kind: "back", label: modalIsKeep ? "Go back" : "Close" })
            return list
        }
        if (typingActive) {
            list.push({ kind: "ok", label: "Done" })
            list.push({ kind: "back", label: searchTyping ? "Clear" : "Done" })
            return list
        }
        if (focusAction === "ruler") list.push({ kind: "adj", label: "Adjust" })
        else if (focusAction === "field" || focusAction === "search") list.push({ kind: "ok", label: "Type" })
        else if (focusAction === "group" || focusAction === "page" || focusAction === "res" || focusAction === "sub" || focusAction === "home")
            list.push({ kind: "ok", label: "Open" })
        else if (focusAction === "tog") list.push({ kind: "ok", label: "Switch" })
        else if (focusAction && focusAction !== "none") list.push({ kind: "ok", label: "Choose" })

        if (focusZone === "main" && inPage && !inSearch && hasMultipleSections)
            list.push({ kind: "sec", label: "Section" })
        else if (focusZone === "rail" && !inPage)
            list.push({ kind: "sec", label: "Group" })

        if (inPage && !inSearch)
            list.push({ kind: "page", label: "Page" })

        if (editablePage && isDirty)
            list.push({ kind: "apply", label: "Apply" })

        if (focusZone !== "top")
            list.push({ kind: "search", label: "Search" })

        if (inPage || inSearch || focusZone !== "rail")
            list.push({ kind: "back", label: "Back" })

        return list
    }

    function glyphsFor(kind, pad) {
        if (pad) {
            switch (kind) {
                case "ok": return ["A"]
                case "back": return ["B"]
                case "sec": return ["LB", "RB"]
                case "page": return ["LT", "RT"]
                case "adj": return ["◀", "▶"]
                case "search": return ["Y"]
                case "apply": return ["X"]
            }
        } else {
            switch (kind) {
                case "ok": return ["Enter"]
                case "back": return ["Esc"]
                case "sec": return ["Tab"]
                case "page": return ["PgUp", "PgDn"]
                case "adj": return ["←", "→"]
                case "search": return ["/"]
                case "apply": return ["Ctrl+S"]
            }
        }
        return []
    }

    function escHtml(s) {
        return String(s || "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
    }

    height: 66

    RowLayout {
        anchors {
            fill: parent
            leftMargin: 36
            rightMargin: 30
        }
        spacing: 20

        // Left caption: bold FocusTip + muted HelpText
        Text {
            Layout.fillWidth: true
            Layout.alignment: Qt.AlignVCenter
            textFormat: Text.RichText
            elide: Text.ElideRight
            color: Skin.ink2 ?? "#a9b1d6"
            font.family: Skin.uiFont || "Inter"
            font.pixelSize: 15
            text: {
                const inkHex = String(Qt.lighter(Skin.ink ?? "#e6e8f0", 1)).slice(0, 7)
                const tip = foot.escHtml(foot.captionTip)
                const help = foot.escHtml(foot.captionHelp)
                if (!tip && !help) return ""
                return (tip ? ("<b style=\"color:" + inkHex + ";font-weight:650\">" + tip + "</b>" + (help ? "  " : "")) : "") + help
            }
        }

        // Explicit Apply & Discard cluster (on editable pages)
        Row {
            visible: foot.editablePage && !foot.inSearch
            Layout.alignment: Qt.AlignVCenter
            spacing: 10

            AtomPill {
                visible: foot.isDirty
                nav: foot.nav
                fkey: "f:discard"
                zone: "footer"
                small: true
                glyph: "undo"
                text: "Discard"
                tip: "Discard"
                help: "Revert all unsaved changes on this page."
                onTriggered: foot.discardClicked()
            }

            AtomPill {
                nav: foot.nav
                fkey: "f:apply"
                zone: "footer"
                small: true
                glyph: "check"
                text: "Apply"
                tip: "Apply"
                help: foot.isDirty ? "Save changes on this page." : "Nothing changed yet."
                dim: !foot.isDirty
                primaryStyle: foot.isDirty
                glowing: foot.isDirty
                onTriggered: foot.applyClicked()
            }
        }

        // Adaptive Key / Pad hints (hidden for pointer)
        Row {
            id: hintsRow
            Layout.alignment: Qt.AlignVCenter
            spacing: 14
            opacity: foot.inputMode === "pointer" ? 0.0 : 1.0
            visible: opacity > 0.01

            Behavior on opacity { NumberAnimation { duration: 220; easing.type: Easing.OutCubic } }

            Repeater {
                model: foot.hintItems
                delegate: Row {
                    required property var modelData
                    spacing: 6

                    Row {
                        anchors.verticalCenter: parent.verticalCenter
                        spacing: 4

                        Repeater {
                            model: foot.glyphsFor(modelData.kind, foot.showPadGlyphs)
                            delegate: Rectangle {
                                required property string modelData
                                readonly property bool padMode: foot.showPadGlyphs
                                readonly property bool padWide: padMode && modelData.length > 1

                                anchors.verticalCenter: parent.verticalCenter
                                width: padMode
                                    ? Math.max(padWide ? 30 : 24, gLab.implicitWidth + 10)
                                    : (gLab.implicitWidth + 14)
                                height: padMode ? 24 : 22
                                radius: padMode ? (padWide ? 7 : 12) : 6
                                color: Skin.glass2 ?? Qt.rgba(1, 1, 1, 0.12)
                                border.width: padMode ? 1.2 : 0
                                border.color: padMode ? C.alpha(Skin.ink ?? "#e6e8f0", 0.45) : "transparent"

                                Text {
                                    id: gLab
                                    anchors.centerIn: parent
                                    text: modelData
                                    color: Skin.ink ?? "#e6e8f0"
                                    font.family: Skin.uiFont || "Inter"
                                    font.pixelSize: 12
                                    font.weight: Font.Bold
                                }
                            }
                        }
                    }

                    Text {
                        anchors.verticalCenter: parent.verticalCenter
                        text: modelData.label
                        color: Skin.ink2 ?? "#a9b1d6"
                        font.family: Skin.uiFont || "Inter"
                        font.pixelSize: 15
                    }
                }
            }
        }
    }
}
