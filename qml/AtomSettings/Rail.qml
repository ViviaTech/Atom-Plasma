// Left rail matching studies/settings-final.html & guide/01-14:
// x=26, y=94, width=420, bottom=74.
// - Home mode: Atom glass panel + System scrollable glass panel (radius 22, gap 14).
// - Page mode: "← GROUP NAME" back header + scrollable list of the group's pages with live values.
// - Calm opacity/rise crossfade when switching Home <-> Page; spring scrolling (stiffness 15).
import QtQuick
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
import AtomSkin 1.0
import AtomSettingsBackend 1.0
import Rice
import "controls"

Item {
    id: rail

    required property var nav
    property var groups: []
    property string currentGroupId: ""
    property string currentPageId: ""
    property bool inPageMode: false
    property bool instantMotion: false

    readonly property var atomGroup: {
        const list = groups || []
        for (let i = 0; i < list.length; i++)
            if (list[i].id === "atom") return list[i]
        return null
    }
    readonly property var sysGroups: {
        const list = groups || []
        const out = []
        for (let i = 0; i < list.length; i++)
            if (list[i].id !== "atom") out.push(list[i])
        return out
    }
    readonly property var activeGroupObj: {
        const list = groups || []
        for (let i = 0; i < list.length; i++)
            if (list[i].id === currentGroupId) return list[i]
        return list.length > 0 ? list[0] : null
    }

    function groupSubtitle(g) {
        if (!g) return ""
        if (g.id === "atom")
            return "Theme · Manager · Features · Battery · Game Keeper"
        const ps = g.pages || []
        const names = []
        for (let i = 0; i < Math.min(3, ps.length); i++)
            names.push(ps[i].name)
        return names.join(" · ")
    }

    function pageValue(p) {
        if (!p) return ""
        const vMap = Host.values || ({})
        const v = vMap[p.id]
        if (v !== undefined && v !== null && String(v).length > 0)
            return String(v)
        if (p.ext) return "Opens in its own window"
        return p.desc || ""
    }

    // Spring-driven scrolling for whichever rail list is active
    property real scrollTargetY: 0
    Spring {
        id: railScrollSpring
        to: rail.scrollTargetY
        stiffness: 15
        enabled: !rail.instantMotion
        onValueChanged: {
            const fl = rail.inPageMode ? pageFlick : sysFlick
            if (fl && moving)
                fl.contentY = value
        }
    }

    function stopScrollSpring() {
        const fl = rail.inPageMode ? pageFlick : sysFlick
        railScrollSpring.jump(fl ? fl.contentY : 0)
    }

    function revealItem(item) {
        const fl = rail.inPageMode ? pageFlick : sysFlick
        if (!fl || !item) return
        const pt = item.mapToItem(fl.contentItem, 0, 0)
        const top = pt.y
        const h = item.height
        const viewH = fl.height
        const margin = 60
        let target = null
        if (top - margin < fl.contentY)
            target = top - margin
        else if (top + h + margin > fl.contentY + viewH)
            target = top + h + margin - viewH
        if (target === null) return
        const maxY = Math.max(0, fl.contentHeight - viewH)
        target = Math.max(0, Math.min(maxY, target))
        if (rail.instantMotion) {
            fl.contentY = target
            railScrollSpring.jump(target)
        } else {
            if (!railScrollSpring.moving)
                railScrollSpring.jump(fl.contentY)
            rail.scrollTargetY = target
        }
    }

    // Trigger calm entrance when toggling Home <-> Page mode
    onInPageModeChanged: {
        stopScrollSpring()
        if (!instantMotion) {
            railModeAnim.restart()
        }
    }

    property real modeRise: 0
    ParallelAnimation {
        id: railModeAnim
        NumberAnimation { target: rail; property: "modeRise"; from: 10; to: 0; duration: Tokens.ms(380); easing.type: Easing.BezierSpline; easing.bezierCurve: Tokens.calmIn }
    }

    // ======================== HOME MODE RAIL ========================
    Item {
        id: homeRail
        anchors.fill: parent
        visible: !rail.inPageMode
        opacity: visible ? 1.0 : 0.0
        transform: Translate { y: rail.inPageMode ? 0 : rail.modeRise }

        Behavior on opacity { NumberAnimation { duration: Tokens.ms(240); easing.type: Easing.OutCubic } }

        ColumnLayout {
            anchors.fill: parent
            spacing: 14

        // Atom glass panel
        Rectangle {
            visible: rail.atomGroup !== null
            Layout.fillWidth: true
            implicitHeight: atomCol.implicitHeight + 24
            radius: 22
            color: Skin.panel ?? Qt.rgba(0.08, 0.08, 0.12, 0.52)
            border.width: 1
            border.color: Skin.rim ?? Qt.rgba(1, 1, 1, 0.11)

            ColumnLayout {
                id: atomCol
                anchors {
                    left: parent.left
                    right: parent.right
                    top: parent.top
                    leftMargin: 10
                    rightMargin: 10
                    topMargin: 12
                }
                spacing: 2

                // Panel header: small jewel + ATOM
                Row {
                    Layout.fillWidth: true
                    Layout.leftMargin: 12
                    Layout.preferredHeight: 34
                    spacing: 9

                    Rectangle {
                        anchors.verticalCenter: parent.verticalCenter
                        width: 14
                        height: 14
                        radius: 7
                        gradient: Gradient {
                            orientation: Gradient.Horizontal
                            GradientStop { position: 0; color: Skin.primary ?? "#7aa2f7" }
                            GradientStop { position: 1; color: Skin.tertiary ?? "#bb9af7" }
                        }
                    }

                    Text {
                        anchors.verticalCenter: parent.verticalCenter
                        text: "ATOM"
                        color: Skin.ink2 ?? "#a9b1d6"
                        font.family: Skin.uiFont || "Inter"
                        font.pixelSize: 12
                        font.weight: Font.DemiBold
                        font.letterSpacing: 1.15
                    }
                }

                // Atom group row
                Item {
                    id: atomRow
                    Layout.fillWidth: true
                    implicitHeight: 58

                    readonly property bool isOn: rail.currentGroupId === "atom"

                    Rectangle {
                        anchors.fill: parent
                        radius: 16
                        color: atomRow.isOn
                            ? (Skin.glass2 ?? Qt.rgba(1, 1, 1, 0.12))
                            : (atomRowMark.hovered ? (Skin.glass ?? Qt.rgba(1, 1, 1, 0.07)) : "transparent")
                        Behavior on color { ColorAnimation { duration: 140 } }
                    }

                    RowLayout {
                        anchors {
                            fill: parent
                            leftMargin: 14
                            rightMargin: 14
                        }
                        spacing: 15

                        Rectangle {
                            Layout.preferredWidth: 26
                            Layout.preferredHeight: 26
                            Layout.alignment: Qt.AlignVCenter
                            radius: 13
                            gradient: Gradient {
                                orientation: Gradient.Horizontal
                                GradientStop { position: 0; color: Skin.primary ?? "#7aa2f7" }
                                GradientStop { position: 1; color: Skin.tertiary ?? "#bb9af7" }
                            }
                        }

                        ColumnLayout {
                            Layout.fillWidth: true
                            Layout.alignment: Qt.AlignVCenter
                            spacing: 3

                            Text {
                                Layout.fillWidth: true
                                text: rail.atomGroup ? rail.atomGroup.name : "Atom"
                                color: Skin.ink ?? "#e6e8f0"
                                font.family: Skin.uiFont || "Inter"
                                font.pixelSize: 17
                                font.weight: Font.Medium
                                elide: Text.ElideRight
                            }

                            Text {
                                Layout.fillWidth: true
                                text: rail.groupSubtitle(rail.atomGroup)
                                color: Skin.ink2 ?? "#a9b1d6"
                                font.family: Skin.uiFont || "Inter"
                                font.pixelSize: 13
                                elide: Text.ElideRight
                            }
                        }
                    }

                    FocusMark {
                        id: atomRowMark
                        anchors.fill: parent
                        nav: rail.nav
                        fkey: "r:g:atom"
                        zone: "rail"
                        actionKind: "group"
                        tip: "Atom"
                        help: rail.groupSubtitle(rail.atomGroup)
                        chosen: atomRow.isOn
                        lensRadius: 16
                        focusEnabled: !rail.inPageMode
                        onActivated: how => {
                            if (rail.nav && typeof rail.nav.requestOpenGroup === "function")
                                rail.nav.requestOpenGroup("atom", how)
                        }
                    }
                }
            }
        }

        // System scrollable glass panel
        Rectangle {
            Layout.fillWidth: true
            Layout.fillHeight: true
            radius: 22
            color: Skin.panel ?? Qt.rgba(0.08, 0.08, 0.12, 0.52)
            border.width: 1
            border.color: Skin.rim ?? Qt.rgba(1, 1, 1, 0.11)
            clip: true

            Flickable {
                id: sysFlick
                anchors {
                    fill: parent
                    leftMargin: 10
                    rightMargin: 10
                    topMargin: 12
                    bottomMargin: 12
                }
                contentWidth: width
                contentHeight: sysCol.implicitHeight
                boundsBehavior: Flickable.StopAtBounds
                clip: true
                onDraggingChanged: if (dragging) rail.stopScrollSpring()

                WheelHandler {
                    onWheel: rail.stopScrollSpring()
                }

                ColumnLayout {
                    id: sysCol
                    width: sysFlick.width
                    spacing: 2

                    Row {
                        Layout.fillWidth: true
                        Layout.leftMargin: 12
                        Layout.preferredHeight: 34
                        spacing: 9

                        Text {
                            anchors.verticalCenter: parent.verticalCenter
                            text: "tune"
                            color: Skin.ink2 ?? "#a9b1d6"
                            font.family: Skin.iconFont || "Material Symbols Rounded"
                            font.pixelSize: 17
                            font.variableAxes: ({ "opsz": 20, "wght": 400 })
                        }

                        Text {
                            anchors.verticalCenter: parent.verticalCenter
                            text: "SYSTEM"
                            color: Skin.ink2 ?? "#a9b1d6"
                            font.family: Skin.uiFont || "Inter"
                            font.pixelSize: 12
                            font.weight: Font.DemiBold
                            font.letterSpacing: 1.15
                        }
                    }

                    Repeater {
                        model: rail.sysGroups
                        delegate: Item {
                            id: grpRow
                            required property var modelData
                            readonly property bool isOn: rail.currentGroupId === modelData.id
                            readonly property string subTxt: rail.groupSubtitle(modelData)

                            Layout.fillWidth: true
                            implicitHeight: 58

                            Rectangle {
                                anchors.fill: parent
                                radius: 16
                                color: grpRow.isOn
                                    ? (Skin.glass2 ?? Qt.rgba(1, 1, 1, 0.12))
                                    : (grpMark.hovered ? (Skin.glass ?? Qt.rgba(1, 1, 1, 0.07)) : "transparent")
                                Behavior on color { ColorAnimation { duration: 140 } }
                            }

                            RowLayout {
                                anchors {
                                    fill: parent
                                    leftMargin: 14
                                    rightMargin: 14
                                }
                                spacing: 15

                                Text {
                                    Layout.preferredWidth: 26
                                    Layout.alignment: Qt.AlignVCenter
                                    horizontalAlignment: Text.AlignHCenter
                                    text: grpRow.modelData.glyph || "settings"
                                    color: Skin.ink2 ?? "#a9b1d6"
                                    font.family: Skin.iconFont || "Material Symbols Rounded"
                                    font.pixelSize: 24
                                    font.variableAxes: ({ "opsz": 24, "wght": 400 })
                                }

                                ColumnLayout {
                                    Layout.fillWidth: true
                                    Layout.alignment: Qt.AlignVCenter
                                    spacing: 3

                                    Text {
                                        Layout.fillWidth: true
                                        text: grpRow.modelData.name || ""
                                        color: Skin.ink ?? "#e6e8f0"
                                        font.family: Skin.uiFont || "Inter"
                                        font.pixelSize: 17
                                        font.weight: Font.Medium
                                        elide: Text.ElideRight
                                    }

                                    Text {
                                        Layout.fillWidth: true
                                        visible: grpRow.subTxt.length > 0
                                        text: grpRow.subTxt
                                        color: Skin.ink2 ?? "#a9b1d6"
                                        font.family: Skin.uiFont || "Inter"
                                        font.pixelSize: 13
                                        elide: Text.ElideRight
                                    }
                                }
                            }

                            FocusMark {
                                id: grpMark
                                anchors.fill: parent
                                nav: rail.nav
                                fkey: "r:g:" + grpRow.modelData.id
                                zone: "rail"
                                actionKind: "group"
                                tip: grpRow.modelData.name || ""
                                help: grpRow.subTxt
                                chosen: grpRow.isOn
                                lensRadius: 16
                                focusEnabled: !rail.inPageMode
                                onActivated: how => {
                                    if (rail.nav && typeof rail.nav.requestOpenGroup === "function")
                                        rail.nav.requestOpenGroup(grpRow.modelData.id, how)
                                }
                            }
                        }
                    }
                }
            }
        }
        }
    }

    // ======================== PAGE MODE RAIL ========================
    Rectangle {
        id: pageRail
        anchors.fill: parent
        visible: rail.inPageMode
        opacity: visible ? 1.0 : 0.0
        radius: 22
        color: Skin.panel ?? Qt.rgba(0.08, 0.08, 0.12, 0.52)
        border.width: 1
        border.color: Skin.rim ?? Qt.rgba(1, 1, 1, 0.11)
        clip: true
        transform: Translate { y: rail.inPageMode ? rail.modeRise : 0 }

        Behavior on opacity { NumberAnimation { duration: Tokens.ms(240); easing.type: Easing.OutCubic } }

        Flickable {
            id: pageFlick
            anchors {
                fill: parent
                leftMargin: 10
                rightMargin: 10
                topMargin: 12
                bottomMargin: 12
            }
            contentWidth: width
            contentHeight: pageListCol.implicitHeight
            boundsBehavior: Flickable.StopAtBounds
            clip: true
            onDraggingChanged: if (dragging) rail.stopScrollSpring()

            WheelHandler {
                onWheel: rail.stopScrollSpring()
            }

            ColumnLayout {
                id: pageListCol
                width: pageFlick.width
                spacing: 2

                // ← GROUP NAME back header
                Item {
                    id: backHeader
                    Layout.fillWidth: true
                    implicitHeight: 34

                    Rectangle {
                        anchors.fill: parent
                        radius: 12
                        color: backMark.hovered ? (Skin.glass ?? Qt.rgba(1, 1, 1, 0.07)) : "transparent"
                        Behavior on color { ColorAnimation { duration: 140 } }
                    }

                    Row {
                        anchors {
                            left: parent.left
                            leftMargin: 12
                            verticalCenter: parent.verticalCenter
                        }
                        spacing: 9

                        Text {
                            anchors.verticalCenter: parent.verticalCenter
                            text: "arrow_back"
                            color: Skin.ink ?? "#e6e8f0"
                            font.family: Skin.iconFont || "Material Symbols Rounded"
                            font.pixelSize: 17
                            font.variableAxes: ({ "opsz": 20, "wght": 400 })
                        }

                        Text {
                            anchors.verticalCenter: parent.verticalCenter
                            text: rail.activeGroupObj ? (rail.activeGroupObj.name || "") : "Home"
                            color: Skin.ink ?? "#e6e8f0"
                            font.family: Skin.uiFont || "Inter"
                            font.pixelSize: 12
                            font.weight: Font.DemiBold
                            font.capitalization: Font.AllUppercase
                            font.letterSpacing: 1.15
                        }
                    }

                    FocusMark {
                        id: backMark
                        anchors.fill: parent
                        nav: rail.nav
                        fkey: "r:home"
                        zone: "rail"
                        actionKind: "home"
                        tip: "Home"
                        help: "Every group of settings"
                        lensRadius: 12
                        focusEnabled: rail.inPageMode
                        onActivated: {
                            if (rail.nav && typeof rail.nav.requestGoHome === "function")
                                rail.nav.requestGoHome()
                        }
                    }
                }

                // Group's pages
                Repeater {
                    model: (rail.inPageMode && rail.activeGroupObj && rail.activeGroupObj.pages) ? rail.activeGroupObj.pages : []
                    delegate: Item {
                        id: pgRow
                        required property var modelData
                        readonly property bool isOn: rail.currentPageId === modelData.id
                        readonly property string valTxt: rail.pageValue(modelData)
                        readonly property string markGlyph: modelData.door ? "north_east" : (modelData.ext ? "open_in_new" : "")

                        Layout.fillWidth: true
                        implicitHeight: 58

                        Rectangle {
                            anchors.fill: parent
                            radius: 16
                            color: pgRow.isOn
                                ? (Skin.glass2 ?? Qt.rgba(1, 1, 1, 0.12))
                                : (pgMark.hovered ? (Skin.glass ?? Qt.rgba(1, 1, 1, 0.07)) : "transparent")
                            Behavior on color { ColorAnimation { duration: 140 } }
                        }

                        RowLayout {
                            anchors {
                                fill: parent
                                leftMargin: 14
                                rightMargin: 14
                            }
                            spacing: 15

                            // Icon or glyph
                            Item {
                                Layout.preferredWidth: 26
                                Layout.preferredHeight: 26
                                Layout.alignment: Qt.AlignVCenter

                                Kirigami.Icon {
                                    anchors.fill: parent
                                    visible: !!(pgRow.modelData.icon && pgRow.modelData.icon.length > 0)
                                    source: pgRow.modelData.icon || ""
                                }

                                Text {
                                    anchors.centerIn: parent
                                    visible: !(pgRow.modelData.icon && pgRow.modelData.icon.length > 0)
                                    text: pgRow.modelData.glyph || "settings"
                                    color: Skin.ink2 ?? "#a9b1d6"
                                    font.family: Skin.iconFont || "Material Symbols Rounded"
                                    font.pixelSize: 24
                                    font.variableAxes: ({ "opsz": 24, "wght": 400 })
                                }
                            }

                            ColumnLayout {
                                Layout.fillWidth: true
                                Layout.alignment: Qt.AlignVCenter
                                spacing: 3

                                Text {
                                    Layout.fillWidth: true
                                    text: pgRow.modelData.name || ""
                                    color: Skin.ink ?? "#e6e8f0"
                                    font.family: Skin.uiFont || "Inter"
                                    font.pixelSize: 17
                                    font.weight: Font.Medium
                                    elide: Text.ElideRight
                                }

                                Text {
                                    Layout.fillWidth: true
                                    visible: pgRow.valTxt.length > 0
                                    text: pgRow.valTxt
                                    color: Skin.ink2 ?? "#a9b1d6"
                                    font.family: Skin.uiFont || "Inter"
                                    font.pixelSize: 13
                                    elide: Text.ElideRight
                                }
                            }

                            Text {
                                visible: pgRow.markGlyph.length > 0
                                Layout.alignment: Qt.AlignVCenter
                                text: pgRow.markGlyph
                                color: Skin.ink2 ?? "#a9b1d6"
                                opacity: 0.7
                                font.family: Skin.iconFont || "Material Symbols Rounded"
                                font.pixelSize: 17
                                font.variableAxes: ({ "opsz": 20, "wght": 400 })
                            }
                        }

                        FocusMark {
                            id: pgMark
                            anchors.fill: parent
                            nav: rail.nav
                            fkey: "r:p:" + pgRow.modelData.id
                            zone: "rail"
                            actionKind: "page"
                            tip: pgRow.modelData.name || ""
                            help: pgRow.valTxt
                            chosen: pgRow.isOn
                            lensRadius: 16
                            focusEnabled: rail.inPageMode
                            onActivated: how => {
                                if (rail.nav && typeof rail.nav.requestOpenPage === "function")
                                    rail.nav.requestOpenPage(pgRow.modelData.id, { stay: how === "pointer" })
                            }
                        }
                    }
                }
            }
        }
    }
}
