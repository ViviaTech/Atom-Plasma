// Search results view matching guide/07-search.jpg & studies/settings-final.html.
// Shows “query” + N found, matching Pages as cards, and matching Settings inside pages as list rows.
import QtQuick
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
import AtomSkin 1.0
import AtomSettingsBackend 1.0
import "controls"

Item {
    id: searchView

    required property var nav
    property string query: ""

    readonly property var results: query.trim().length > 0 ? (Host.search(query.trim()) || ({ pages: [], settings: [] })) : ({ pages: [], settings: [] })
    readonly property var foundPages: results.pages || []
    readonly property var foundSettings: results.settings || []
    readonly property int totalFound: foundPages.length + foundSettings.length
    readonly property int cardCols: Math.max(1, Math.floor((width + 14) / 314))
    readonly property real cardWidth: Math.max(260, (width - (cardCols - 1) * 14) / cardCols)

    function valueFor(p) {
        if (!p) return ""
        const vMap = Host.values || ({})
        const v = vMap[p.id]
        if (v !== undefined && v !== null && String(v).length > 0)
            return String(v)
        if (p.ext) return "Opens in its own window"
        return ""
    }

    implicitWidth: 960
    implicitHeight: col.implicitHeight + 40

    ColumnLayout {
        id: col
        anchors {
            left: parent.left
            right: parent.right
            top: parent.top
        }
        spacing: 0

        // Hero: “query” + N found
        Row {
            Layout.fillWidth: true
            spacing: 12

            Text {
                id: queryTitle
                text: "“" + searchView.query.trim() + "”"
                color: Skin.ink ?? "#e6e8f0"
                font.family: Skin.wideFont || "Hubot Sans"
                font.pixelSize: 56
                font.weight: Font.DemiBold
                font.variableAxes: ({ "wdth": 112, "wght": 650 })
                font.letterSpacing: -0.56
            }

            Text {
                anchors.baseline: queryTitle.baseline
                text: searchView.totalFound + " found"
                color: Skin.ink2 ?? "#a9b1d6"
                font.family: Skin.uiFont || "Inter"
                font.pixelSize: 22
                font.weight: Font.Medium
            }
        }

        Text {
            Layout.fillWidth: true
            Layout.topMargin: 12
            Layout.bottomMargin: 6
            text: "Pages, and single settings inside them. Enter opens it right where it lives."
            color: Skin.ink2 ?? "#a9b1d6"
            font.family: Skin.uiFont || "Inter"
            font.pixelSize: 17
            wrapMode: Text.WordWrap
        }

        // Pages section
        Text {
            visible: searchView.foundPages.length > 0
            Layout.topMargin: 22
            Layout.bottomMargin: 11
            text: "PAGES"
            color: Skin.ink2 ?? "#a9b1d6"
            font.family: Skin.uiFont || "Inter"
            font.pixelSize: 12
            font.weight: Font.DemiBold
            font.letterSpacing: 1.15
        }

        Grid {
            visible: searchView.foundPages.length > 0
            Layout.fillWidth: true
            columns: searchView.cardCols
            columnSpacing: 14
            rowSpacing: 14

            Repeater {
                model: searchView.foundPages
                delegate: Item {
                    id: resCard
                    required property var modelData

                    readonly property string curVal: searchView.valueFor(modelData)
                    readonly property string markGlyph: modelData.door ? "north_east" : (modelData.ext ? "open_in_new" : "")

                    width: searchView.cardWidth
                    height: Math.max(96, rcRow.implicitHeight + 28)

                    Rectangle {
                        anchors.fill: parent
                        radius: 18
                        color: rcMark.hovered
                            ? (Skin.glass2 ?? Qt.rgba(1, 1, 1, 0.12))
                            : (Skin.panel ?? Qt.rgba(0.08, 0.08, 0.12, 0.52))
                        border.width: 1
                        border.color: Skin.rim ?? Qt.rgba(1, 1, 1, 0.11)
                        Behavior on color { ColorAnimation { duration: 140 } }
                    }

                    RowLayout {
                        id: rcRow
                        anchors {
                            left: parent.left
                            right: parent.right
                            verticalCenter: parent.verticalCenter
                            leftMargin: 18
                            rightMargin: resCard.markGlyph.length > 0 ? 32 : 18
                        }
                        spacing: 16

                        Item {
                            Layout.preferredWidth: 40
                            Layout.preferredHeight: 40
                            Layout.alignment: Qt.AlignVCenter

                            Kirigami.Icon {
                                anchors.fill: parent
                                visible: !!(resCard.modelData.icon && resCard.modelData.icon.length > 0)
                                source: resCard.modelData.icon || ""
                            }

                            Text {
                                anchors.centerIn: parent
                                visible: !(resCard.modelData.icon && resCard.modelData.icon.length > 0)
                                text: resCard.modelData.glyph || "settings"
                                color: Skin.ink2 ?? "#a9b1d6"
                                font.family: Skin.iconFont || "Material Symbols Rounded"
                                font.pixelSize: 36
                                font.variableAxes: ({ "opsz": 48, "wght": 400 })
                            }
                        }

                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 0

                            Text {
                                Layout.fillWidth: true
                                text: resCard.modelData.name || ""
                                color: Skin.ink ?? "#e6e8f0"
                                font.family: Skin.uiFont || "Inter"
                                font.pixelSize: 17
                                font.weight: Font.DemiBold
                                elide: Text.ElideRight
                            }

                            Text {
                                visible: text.length > 0
                                Layout.fillWidth: true
                                Layout.topMargin: 4
                                text: resCard.modelData.desc || ""
                                color: Skin.ink2 ?? "#a9b1d6"
                                font.family: Skin.uiFont || "Inter"
                                font.pixelSize: 14
                                wrapMode: Text.WordWrap
                                maximumLineCount: 2
                                elide: Text.ElideRight
                            }

                            Text {
                                visible: resCard.curVal.length > 0
                                Layout.fillWidth: true
                                Layout.topMargin: 7
                                text: resCard.curVal
                                color: Skin.ink ?? "#e6e8f0"
                                opacity: 0.9
                                font.family: Skin.uiFont || "Inter"
                                font.pixelSize: 13
                                font.weight: Font.DemiBold
                                elide: Text.ElideRight
                            }
                        }
                    }

                    Text {
                        visible: resCard.markGlyph.length > 0
                        anchors {
                            right: parent.right
                            top: parent.top
                            rightMargin: 14
                            topMargin: 12
                        }
                        text: resCard.markGlyph
                        color: Skin.ink2 ?? "#a9b1d6"
                        font.family: Skin.iconFont || "Material Symbols Rounded"
                        font.pixelSize: 17
                        font.variableAxes: ({ "opsz": 20, "wght": 400 })
                    }

                    FocusMark {
                        id: rcMark
                        anchors.fill: parent
                        nav: searchView.nav
                        fkey: "res:p:" + resCard.modelData.id
                        zone: "main"
                        actionKind: "page"
                        tip: resCard.modelData.name || ""
                        help: resCard.modelData.desc || ""
                        lensRadius: 18
                        onActivated: {
                            if (searchView.nav && typeof searchView.nav.requestOpenPage === "function")
                                searchView.nav.requestOpenPage(resCard.modelData.id, { fromSearch: true })
                        }
                    }
                }
            }
        }

        // Settings section
        Text {
            visible: searchView.foundSettings.length > 0
            Layout.topMargin: 24
            Layout.bottomMargin: 11
            text: "SETTINGS"
            color: Skin.ink2 ?? "#a9b1d6"
            font.family: Skin.uiFont || "Inter"
            font.pixelSize: 12
            font.weight: Font.DemiBold
            font.letterSpacing: 1.15
        }

        ColumnLayout {
            visible: searchView.foundSettings.length > 0
            Layout.fillWidth: true
            Layout.maximumWidth: 1000
            spacing: 10

            Repeater {
                model: searchView.foundSettings
                delegate: AtomListRow {
                    required property int index
                    required property var modelData
                    Layout.fillWidth: true
                    nav: searchView.nav
                    fkey: "res:s:" + modelData.pageId + ":" + index
                    actionKind: "res"
                    glyph: "tune"
                    title: modelData.label || ""
                    subtitle: modelData.crumb || ""
                    valueText: ((Host.values || ({}))[modelData.pageId] || modelData.value || "")
                    trailingGlyph: "chevron_right"
                    tip: modelData.label || ""
                    help: modelData.crumb || ""
                    onTriggered: {
                        if (searchView.nav && typeof searchView.nav.requestOpenSetting === "function")
                            searchView.nav.requestOpenSetting(modelData)
                    }
                }
            }
        }

        // Empty state
        Rectangle {
            visible: searchView.totalFound === 0
            Layout.fillWidth: true
            Layout.maximumWidth: 1000
            Layout.topMargin: 26
            Layout.preferredHeight: 66
            radius: 16
            color: "transparent"
            border.width: 1
            border.color: Skin.rim ?? Qt.rgba(1, 1, 1, 0.11)

            Text {
                anchors {
                    left: parent.left
                    leftMargin: 18
                    verticalCenter: parent.verticalCenter
                }
                text: "Nothing for that. A shorter word finds more."
                color: Skin.ink2 ?? "#a9b1d6"
                font.family: Skin.uiFont || "Inter"
                font.pixelSize: 15
            }
        }
    }
}
