// Active settings page container:
// - Draws the Page Hero (Hubot Sans 56px title — or Host.subTitle + parent page name when subDepth > 0 —
//   lede, top-right action pills: max 2 + "N more" sheet + "Defaults" when Host.canDefaults && !Host.representsDefaults)
// - Routes to DisplayPage, AtomDoorPage, AtomFeaturesPage, AtomBatteryPage, AtomPadPage, WidgetsPage, or KcmHostView.
import QtQuick
import QtQuick.Layouts
import AtomSkin 1.0
import AtomSettingsBackend 1.0
import "controls"

Item {
    id: pageView

    required property var nav
    required property var pageData
    property real viewportHeight: 760

    readonly property string pid: pageData ? (pageData.id || "") : ""
    readonly property bool isDisplay: pid === "kcm_kscreen"
    readonly property bool isDoor: !!(pageData && (pageData.door || pid === "atom_theme" || pid === "atom_manager"))
    readonly property bool isFeatures: pid === "atom_features"
    readonly property bool isBattery: pid === "atom_battery"
    readonly property bool isPad: pid === "atom_pad"
    readonly property bool isWidgets: !!(pageData && pageData.ext)
    readonly property bool isKcm: pid.length > 0 && !isDisplay && !isDoor && !isFeatures && !isBattery && !isPad && !isWidgets
    readonly property bool inSubPage: isKcm && Host.subDepth > 0

    readonly property string heroTitleText: inSubPage
        ? (Host.subTitle || (pageData ? pageData.name : ""))
        : (pageData ? (pageData.name || "") : "")
    readonly property string heroSmallText: inSubPage && pageData ? (pageData.name || "") : ""
    readonly property string heroLedeText: inSubPage ? "" : (pageData ? (pageData.desc || "") : "")

    readonly property var rawPageActions: isKcm ? (Host.pageActions || []) : []
    readonly property var primaryActions: rawPageActions.slice(0, 2)
    readonly property var overflowActions: rawPageActions.length > 2 ? rawPageActions.slice(2) : []

    readonly property var kcmHostInst: kcmLoader.item
    readonly property Item kcmSlotItem: kcmHostInst ? kcmHostInst.activeKcmSlot : null
    readonly property Item activeKcmObject: kcmHostInst ? kcmHostInst.currentKcmItem : null

    implicitWidth: 960
    implicitHeight: pageCol.implicitHeight + 40

    ColumnLayout {
        id: pageCol
        anchors {
            left: parent.left
            right: parent.right
            top: parent.top
        }
        spacing: 0

        // Hero header row
        RowLayout {
            id: heroRow
            Layout.fillWidth: true
            spacing: 12

            Row {
                Layout.fillWidth: true
                Layout.alignment: Qt.AlignTop
                spacing: 12

                Text {
                    id: heroH1
                    text: pageView.heroTitleText
                    color: Skin.ink ?? "#e6e8f0"
                    font.family: Skin.wideFont || "Hubot Sans"
                    font.pixelSize: 56
                    font.weight: Font.DemiBold
                    font.variableAxes: ({ "wdth": 112, "wght": 650 })
                    font.letterSpacing: -0.56
                    elide: Text.ElideRight
                    width: Math.min(implicitWidth, Math.max(240, heroRow.width - actionsRow.implicitWidth - (subSmall.visible ? subSmall.implicitWidth + 24 : 12)))
                }

                Text {
                    id: subSmall
                    visible: pageView.heroSmallText.length > 0
                    anchors.baseline: heroH1.baseline
                    text: pageView.heroSmallText
                    color: Skin.ink2 ?? "#a9b1d6"
                    font.family: Skin.uiFont || "Inter"
                    font.pixelSize: 22
                    font.weight: Font.Medium
                }
            }

            // Hero action pills top-right
            Row {
                id: actionsRow
                Layout.alignment: Qt.AlignTop | Qt.AlignRight
                Layout.topMargin: 6
                spacing: 10

                // Display Configuration: Identify pill
                AtomPill {
                    visible: pageView.isDisplay
                    nav: pageView.nav
                    fkey: "a:kcm_kscreen:identify"
                    zone: "main"
                    heroAct: true
                    glyph: "badge"
                    text: "Identify"
                    tip: "Identify"
                    help: "Each screen shows its name for a moment."
                    onTriggered: DisplayBackend.identifyScreens()
                }

                // KCM primary actions (max 2)
                Repeater {
                    model: pageView.primaryActions
                    delegate: AtomPill {
                        required property int index
                        required property var modelData
                        nav: pageView.nav
                        fkey: "a:" + pageView.pid + ":" + index
                        zone: "main"
                        heroAct: true
                        text: modelData.text || ""
                        tip: modelData.text || ""
                        help: ""
                        primaryStyle: modelData.checkable === true && modelData.checked === true
                        buttonEnabled: modelData.enabled !== false
                        onTriggered: Host.triggerPageAction(modelData.index)
                    }
                }

                // Overflow actions ("N more" -> picker sheet)
                AtomPill {
                    visible: pageView.overflowActions.length > 0
                    nav: pageView.nav
                    fkey: "a:" + pageView.pid + ":more"
                    zone: "main"
                    heroAct: true
                    glyph: "more_horiz"
                    text: pageView.overflowActions.length + " more"
                    tip: "More actions"
                    help: "Other actions for this page."
                    onTriggered: {
                        const opts = pageView.overflowActions.map(a => String(a.text || ""))
                        if (pageView.nav && typeof pageView.nav.openCustomPicker === "function") {
                            pageView.nav.openCustomPicker("Page actions", opts, -1, idx => {
                                if (idx >= 0 && idx < pageView.overflowActions.length)
                                    Host.triggerPageAction(pageView.overflowActions[idx].index)
                            })
                        }
                    }
                }

                // Defaults pill (only when the KCM supports defaults and isn't already at defaults)
                AtomPill {
                    visible: pageView.isKcm && Host.canDefaults && !Host.representsDefaults
                    nav: pageView.nav
                    fkey: "a:" + pageView.pid + ":defaults"
                    zone: "main"
                    heroAct: true
                    glyph: "restart_alt"
                    text: "Defaults"
                    tip: "Defaults"
                    help: "Restore this page's default values."
                    onTriggered: Host.defaultsPage()
                }
            }
        }

        // Lede
        Text {
            visible: pageView.heroLedeText.length > 0
            Layout.fillWidth: true
            Layout.topMargin: 12
            Layout.bottomMargin: 6
            text: pageView.heroLedeText
            color: Skin.ink2 ?? "#a9b1d6"
            font.family: Skin.uiFont || "Inter"
            font.pixelSize: 17
            wrapMode: Text.WordWrap
        }

        // Route to the page body
        Loader {
            Layout.fillWidth: true
            active: pageView.isDisplay
            visible: active
            sourceComponent: DisplayPage {
                nav: pageView.nav
            }
        }

        Loader {
            Layout.fillWidth: true
            active: pageView.isDoor
            visible: active
            sourceComponent: AtomDoorPage {
                nav: pageView.nav
                doorId: pageView.pid
            }
        }

        Loader {
            Layout.fillWidth: true
            active: pageView.isFeatures
            visible: active
            sourceComponent: AtomFeaturesPage {
                nav: pageView.nav
            }
        }

        Loader {
            Layout.fillWidth: true
            active: pageView.isBattery
            visible: active
            sourceComponent: AtomBatteryPage {
                nav: pageView.nav
            }
        }

        Loader {
            Layout.fillWidth: true
            active: pageView.isPad
            visible: active
            sourceComponent: AtomPadPage {
                nav: pageView.nav
            }
        }

        Loader {
            Layout.fillWidth: true
            active: pageView.isWidgets
            visible: active
            sourceComponent: WidgetsPage {
                nav: pageView.nav
                pageData: pageView.pageData
            }
        }

        Loader {
            id: kcmLoader
            Layout.fillWidth: true
            active: pageView.isKcm
            visible: active
            sourceComponent: KcmHostView {
                nav: pageView.nav
                pageData: pageView.pageData
                minViewportHeight: Math.max(420, pageView.viewportHeight - 130)
            }
        }
    }
}
