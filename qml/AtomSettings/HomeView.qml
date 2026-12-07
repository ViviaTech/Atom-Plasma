// Home = Overview view matching guide/01-home.jpg & studies/settings-final.html.
// Huge Hubot Sans 56px group title + muted page count + lede + sub-category small-caps headings
// + responsive card grid (min 300px wide, min 96px tall, radius 18, live value in bold, ↗ / open_in_new mark).
import QtQuick
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
import AtomSkin 1.0
import AtomSettingsBackend 1.0
import "controls"

Item {
    id: homeView

    required property var nav
    required property var groupData

    readonly property var pagesList: (groupData && groupData.pages) ? groupData.pages : []
    readonly property string ledeText: {
        if (!groupData) return ""
        if (groupData.id === "atom")
            return "Atom's own settings. The look lives on the launcher's Theme page; these open it where you need."
        const names = []
        for (let i = 0; i < Math.min(4, pagesList.length); i++)
            names.push(pagesList[i].name)
        return names.length ? (names.join(", ") + (pagesList.length > 4 ? "…" : "")) : ""
    }

    // Group pages into uncategorized-first, then KDE sub-categories in order of appearance
    readonly property var buckets: {
        const order = [""]
        const map = { "": [] }
        const gid = groupData ? groupData.id : ""
        for (let i = 0; i < pagesList.length; i++) {
            const p = pagesList[i]
            const key = (p.subCatName && p.subCat && p.subCat !== gid) ? String(p.subCatName) : ""
            if (!map[key]) {
                map[key] = []
                order.push(key)
            }
            map[key].push(p)
        }
        const out = []
        for (let j = 0; j < order.length; j++) {
            const k = order[j]
            if (map[k] && map[k].length > 0)
                out.push({ title: k, pages: map[k] })
        }
        return out
    }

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
    implicitHeight: mainCol.implicitHeight + 40

    ColumnLayout {
        id: mainCol
        anchors {
            left: parent.left
            right: parent.right
            top: parent.top
        }
        spacing: 0

        // Hero title + count
        Row {
            Layout.fillWidth: true
            spacing: 12

            Text {
                id: heroTitle
                text: homeView.groupData ? (homeView.groupData.name || "") : ""
                color: Skin.ink ?? "#e6e8f0"
                font.family: Skin.wideFont || "Hubot Sans"
                font.pixelSize: 56
                font.weight: Font.DemiBold
                font.variableAxes: ({ "wdth": 112, "wght": 650 })
                font.letterSpacing: -0.56
            }

            Text {
                anchors.baseline: heroTitle.baseline
                text: String(homeView.pagesList.length)
                color: Skin.ink2 ?? "#a9b1d6"
                font.family: Skin.uiFont || "Inter"
                font.pixelSize: 22
                font.weight: Font.Medium
            }
        }

        // Lede
        Text {
            visible: homeView.ledeText.length > 0
            Layout.fillWidth: true
            Layout.topMargin: 12
            Layout.bottomMargin: 6
            text: homeView.ledeText
            color: Skin.ink2 ?? "#a9b1d6"
            font.family: Skin.uiFont || "Inter"
            font.pixelSize: 17
            wrapMode: Text.WordWrap
        }

        // Sub-category buckets & responsive card grids
        Repeater {
            model: homeView.buckets
            delegate: ColumnLayout {
                id: bucketCol
                required property int index
                required property var modelData

                readonly property int cardCols: Math.max(1, Math.floor((homeView.width + 14) / 314))
                readonly property real cardWidth: Math.max(260, (homeView.width - (cardCols - 1) * 14) / cardCols)

                Layout.fillWidth: true
                spacing: 0

                Text {
                    visible: bucketCol.modelData.title.length > 0
                    Layout.fillWidth: true
                    Layout.topMargin: 22
                    Layout.bottomMargin: 11
                    text: bucketCol.modelData.title
                    color: Skin.ink2 ?? "#a9b1d6"
                    font.family: Skin.uiFont || "Inter"
                    font.pixelSize: 12
                    font.weight: Font.DemiBold
                    font.capitalization: Font.AllUppercase
                    font.letterSpacing: 1.15
                }

                Grid {
                    Layout.fillWidth: true
                    Layout.topMargin: bucketCol.modelData.title.length > 0 ? 0 : 20
                    columns: bucketCol.cardCols
                    columnSpacing: 14
                    rowSpacing: 14

                    Repeater {
                        model: bucketCol.modelData.pages
                        delegate: Item {
                            id: cardItem
                            required property var modelData

                            readonly property string curVal: homeView.valueFor(modelData)
                            readonly property string markGlyph: modelData.door ? "north_east" : (modelData.ext ? "open_in_new" : "")

                            width: bucketCol.cardWidth
                            height: Math.max(96, cardRow.implicitHeight + 28)

                            Rectangle {
                                anchors.fill: parent
                                radius: 18
                                color: cardMark.hovered
                                    ? (Skin.glass2 ?? Qt.rgba(1, 1, 1, 0.12))
                                    : (Skin.panel ?? Qt.rgba(0.08, 0.08, 0.12, 0.52))
                                border.width: 1
                                border.color: Skin.rim ?? Qt.rgba(1, 1, 1, 0.11)

                                Behavior on color { ColorAnimation { duration: 140 } }
                            }

                            RowLayout {
                                id: cardRow
                                anchors {
                                    left: parent.left
                                    right: parent.right
                                    verticalCenter: parent.verticalCenter
                                    leftMargin: 18
                                    rightMargin: cardItem.markGlyph.length > 0 ? 32 : 18
                                }
                                spacing: 16

                                // Leading icon / glyph
                                Item {
                                    Layout.preferredWidth: 40
                                    Layout.preferredHeight: 40
                                    Layout.alignment: Qt.AlignVCenter

                                    Kirigami.Icon {
                                        anchors.fill: parent
                                        visible: !!(cardItem.modelData.icon && cardItem.modelData.icon.length > 0)
                                        source: cardItem.modelData.icon || ""
                                    }

                                    Text {
                                        anchors.centerIn: parent
                                        visible: !(cardItem.modelData.icon && cardItem.modelData.icon.length > 0)
                                        text: cardItem.modelData.glyph || "settings"
                                        color: Skin.ink2 ?? "#a9b1d6"
                                        font.family: Skin.iconFont || "Material Symbols Rounded"
                                        font.pixelSize: 36
                                        font.variableAxes: ({ "opsz": 48, "wght": 400 })
                                    }
                                }

                                // Name, description, current value
                                ColumnLayout {
                                    Layout.fillWidth: true
                                    Layout.alignment: Qt.AlignVCenter
                                    spacing: 0

                                    Text {
                                        Layout.fillWidth: true
                                        text: cardItem.modelData.name || ""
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
                                        text: cardItem.modelData.desc || ""
                                        color: Skin.ink2 ?? "#a9b1d6"
                                        font.family: Skin.uiFont || "Inter"
                                        font.pixelSize: 14
                                        lineHeight: 1.25
                                        wrapMode: Text.WordWrap
                                        maximumLineCount: 2
                                        elide: Text.ElideRight
                                    }

                                    Text {
                                        visible: cardItem.curVal.length > 0
                                        Layout.fillWidth: true
                                        Layout.topMargin: 7
                                        text: cardItem.curVal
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
                                visible: cardItem.markGlyph.length > 0
                                anchors {
                                    right: parent.right
                                    top: parent.top
                                    rightMargin: 14
                                    topMargin: 12
                                }
                                text: cardItem.markGlyph
                                color: Skin.ink2 ?? "#a9b1d6"
                                font.family: Skin.iconFont || "Material Symbols Rounded"
                                font.pixelSize: 17
                                font.variableAxes: ({ "opsz": 20, "wght": 400 })
                            }

                            FocusMark {
                                id: cardMark
                                anchors.fill: parent
                                nav: homeView.nav
                                fkey: "c:" + cardItem.modelData.id
                                zone: "main"
                                actionKind: "page"
                                tip: cardItem.modelData.name || ""
                                help: cardItem.modelData.desc || ""
                                lensRadius: 18
                                onActivated: how => {
                                    if (homeView.nav && typeof homeView.nav.requestOpenPage === "function")
                                        homeView.nav.requestOpenPage(cardItem.modelData.id, { stay: how === "pointer" })
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}
