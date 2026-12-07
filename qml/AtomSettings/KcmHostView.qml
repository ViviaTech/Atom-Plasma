// Live KDE QML KCM host view:
// - Keeps both Host.activeMainUi and Host.activeSubUi mounted cleanly so pushing/popping sub-pages
//   never destroys or resets the parent page.
// - Expands SimpleKCM (ScrollablePage with FormLayout/Form) to its full contentHeight so there is
//   only ONE unified outer scroll area and the Hero title scrolls away smoothly.
// - Sizes ScrollViewKCM / GridViewKCM / AbstractKCM to the remaining viewport height so virtualized
//   ListViews/GridViews and pinned KCM footers work natively without clipping.
// - Shows a quiet fallback notice when Host.usedFallback is true, or an error card + "Open in KDE"
//   button if Host.loadError is non-empty.
import QtQuick
import QtQuick.Layouts
import AtomSkin 1.0
import AtomSettingsBackend 1.0
import "controls"

Item {
    id: kcmHost

    required property var nav
    required property var pageData
    property real minViewportHeight: 620

    readonly property Item currentKcmItem: Host.activeSubUi ? Host.activeSubUi : Host.activeMainUi
    readonly property Item activeKcmSlot: Host.activeSubUi ? subSlot : mainSlot

    function isExpandableSimpleKcm(item) {
        if (!item) return false
        try {
            if ("view" in item && item.view) return false
            if (!("flickable" in item) || !item.flickable) return false
            const f = item.flickable
            const s = String(f)
            if (s.indexOf("ListView") >= 0 || s.indexOf("GridView") >= 0) return false
            return true
        } catch (e) {
            return false
        }
    }

    function measureKcmHeight(item) {
        if (!item) return Math.max(240, kcmHost.minViewportHeight)
        if (!isExpandableSimpleKcm(item))
            return Math.max(460, kcmHost.minViewportHeight)
        try {
            const f = item.flickable
            const ch = f ? Number(f.contentHeight || 0) : 0
            const hh = (item.header && item.header.visible) ? Number(item.header.height || item.header.implicitHeight || 0) : 0
            const fh = (item.footer && item.footer.visible) ? Number(item.footer.height || item.footer.implicitHeight || 0) : 0
            const tp = Number(item.topPadding || 0)
            const bp = Number(item.bottomPadding || 0)
            const total = Math.ceil(ch + hh + fh + tp + bp + 24)
            return Math.max(kcmHost.minViewportHeight, total)
        } catch (e) {
            return Math.max(460, kcmHost.minViewportHeight)
        }
    }

    function attachToSlot(item, slot) {
        if (!item || !slot) return
        try {
            item.parent = slot
            item.x = 0
            item.y = 0
            item.width = Qt.binding(() => slot.width)
            item.height = Qt.binding(() => kcmHost.measureKcmHeight(item))
            if (isExpandableSimpleKcm(item)) {
                item.leftPadding = 0
                item.rightPadding = 0
            }
            item.visible = true
        } catch (e) {
            console.warn("AtomSettings KcmHostView attach error:", e)
        }
    }

    property Item mountedMain: null
    property Item mountedSub: null

    function syncMount() {
        const nextMain = Host.activeMainUi
        if (mountedMain !== nextMain) {
            mountedMain = nextMain
            if (nextMain) attachToSlot(nextMain, mainSlot)
        }
        const nextSub = Host.activeSubUi
        if (mountedSub !== nextSub) {
            mountedSub = nextSub
            if (nextSub) attachToSlot(nextSub, subSlot)
        }
    }

    Connections {
        target: Host
        function onActiveMainUiChanged() { kcmHost.syncMount() }
        function onActiveSubUiChanged() { kcmHost.syncMount() }
    }

    Component.onCompleted: syncMount()

    implicitWidth: 960
    implicitHeight: stackCol.implicitHeight

    ColumnLayout {
        id: stackCol
        anchors {
            left: parent.left
            right: parent.right
            top: parent.top
        }
        spacing: 14

        // Quiet glass banner if page reloaded without Atom skin swaps
        Rectangle {
            visible: Host.usedFallback && !Host.loading && Host.loadError.length === 0
            Layout.fillWidth: true
            Layout.maximumWidth: 1000
            Layout.topMargin: 12
            implicitHeight: fbRow.implicitHeight + 24
            radius: 14
            color: Skin.panel ?? Qt.rgba(0.08, 0.08, 0.12, 0.52)
            border.width: 1
            border.color: Skin.rim ?? Qt.rgba(1, 1, 1, 0.11)

            RowLayout {
                id: fbRow
                anchors {
                    left: parent.left
                    right: parent.right
                    verticalCenter: parent.verticalCenter
                    leftMargin: 16
                    rightMargin: 16
                }
                spacing: 12

                Text {
                    text: "info"
                    color: Skin.ink ?? "#e6e8f0"
                    font.family: Skin.iconFont || "Material Symbols Rounded"
                    font.pixelSize: 20
                    font.variableAxes: ({ "opsz": 24, "wght": 400 })
                }

                Text {
                    Layout.fillWidth: true
                    text: "Loaded with KDE's standard controls for compatibility."
                    color: Skin.ink2 ?? "#a9b1d6"
                    font.family: Skin.uiFont || "Inter"
                    font.pixelSize: 14
                    wrapMode: Text.WordWrap
                }
            }
        }

        // Loading indicator
        Item {
            visible: Host.loading
            Layout.fillWidth: true
            Layout.preferredHeight: 220

            Row {
                anchors.centerIn: parent
                spacing: 12

                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    text: "progress_activity"
                    color: Skin.ink2 ?? "#a9b1d6"
                    font.family: Skin.iconFont || "Material Symbols Rounded"
                    font.pixelSize: 24
                    font.variableAxes: ({ "opsz": 24, "wght": 400 })
                }

                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    text: "Loading " + (kcmHost.pageData ? kcmHost.pageData.name : "settings") + "…"
                    color: Skin.ink2 ?? "#a9b1d6"
                    font.family: Skin.uiFont || "Inter"
                    font.pixelSize: 15
                }
            }
        }

        // Error card + Open in KDE fallback
        Rectangle {
            visible: !Host.loading && Host.loadError.length > 0
            Layout.fillWidth: true
            Layout.maximumWidth: 1000
            Layout.topMargin: 20
            implicitHeight: errRow.implicitHeight + 44
            radius: 20
            color: Skin.panel ?? Qt.rgba(0.08, 0.08, 0.12, 0.52)
            border.width: 1
            border.color: Skin.rim ?? Qt.rgba(1, 1, 1, 0.11)

            RowLayout {
                id: errRow
                anchors {
                    left: parent.left
                    right: parent.right
                    verticalCenter: parent.verticalCenter
                    leftMargin: 24
                    rightMargin: 24
                }
                spacing: 20

                Text {
                    Layout.alignment: Qt.AlignVCenter
                    text: "error_outline"
                    color: Skin.ink ?? "#e6e8f0"
                    font.family: Skin.iconFont || "Material Symbols Rounded"
                    font.pixelSize: 34
                    font.variableAxes: ({ "opsz": 48, "wght": 400 })
                }

                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 4

                    Text {
                        Layout.fillWidth: true
                        text: "Couldn't embed this settings page"
                        color: Skin.ink ?? "#e6e8f0"
                        font.family: Skin.uiFont || "Inter"
                        font.pixelSize: 16
                        font.weight: Font.DemiBold
                    }

                    Text {
                        Layout.fillWidth: true
                        text: Host.loadError
                        color: Skin.ink2 ?? "#a9b1d6"
                        font.family: Skin.uiFont || "Inter"
                        font.pixelSize: 14
                        wrapMode: Text.WordWrap
                    }
                }

                AtomPill {
                    Layout.alignment: Qt.AlignVCenter
                    nav: kcmHost.nav
                    fkey: "err:open:" + (kcmHost.pageData ? kcmHost.pageData.id : "")
                    zone: "main"
                    glyph: "open_in_new"
                    text: "Open in KDE"
                    tip: "Open in KDE"
                    help: "Opens this page in KDE's own window (kcmshell6)."
                    primaryStyle: true
                    onTriggered: {
                        if (kcmHost.pageData && kcmHost.pageData.id)
                            Host.openWidgetsPage(kcmHost.pageData.id)
                    }
                }
            }
        }

        // Mounted KCM content slots
        Item {
            id: stageSlot
            visible: !Host.loading && Host.loadError.length === 0
            Layout.fillWidth: true
            Layout.topMargin: 10
            implicitHeight: kcmHost.measureKcmHeight(kcmHost.currentKcmItem)
            Layout.preferredHeight: implicitHeight

            Item {
                id: mainSlot
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.top: parent.top
                height: kcmHost.measureKcmHeight(Host.activeMainUi)
                visible: Host.activeMainUi !== null && Host.activeSubUi === null
            }

            Item {
                id: subSlot
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.top: parent.top
                height: kcmHost.measureKcmHeight(Host.activeSubUi)
                visible: Host.activeSubUi !== null
            }
        }
    }
}
