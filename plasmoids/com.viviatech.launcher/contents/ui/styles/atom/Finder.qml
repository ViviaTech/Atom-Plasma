import QtQuick
import QtQuick.Effects
import org.kde.kirigami as Kirigami
import Atom.Native
import Rice

// Atom's standalone KRunner finder (Alt+Space, Alt+F2, typing on the desktop): a floating glass plate over
// the live windows with KWin blur behind only the plate. No fullscreen launcher backdrop, no TopBar, windows
// and taskbar islands stay visible. Any click outside the plate closes it; Esc clears the query then closes.
Item {
    id: finderRoot
    required property var stage
    readonly property Item plate: finderCard
    readonly property var rice: finderRoot.stage ? finderRoot.stage.look : null
    readonly property var runner: finderRoot.stage ? finderRoot.stage.launcher.runnerModel : null
    readonly property string query: finderRoot.stage ? finderRoot.stage.launcher.query : ""
    function d(px) { return finderRoot.stage ? finderRoot.stage.d(px) : px }

    property var results: []
    property int selectedIndex: 0
    readonly property bool hasQuery: query.trim().length > 0
    readonly property bool hasResults: hasQuery && results.length > 0
    readonly property real plateW: Math.min(d(720), width * 0.64)
    readonly property real fieldH: d(68)
    readonly property real rowH: d(60)
    readonly property real rowGap: d(4)
    readonly property real listPad: d(12)
    readonly property real maxListH: Math.max(d(160), Math.min(d(460), height - finderCard.y - fieldH - d(96)))
    readonly property real listH: hasResults ? Math.min(maxListH, results.length * rowH + Math.max(0, results.length - 1) * rowGap) : 0
    readonly property real targetH: hasResults ? fieldH + listPad + listH + listPad : fieldH

    function focusInput() {
        queryInput.forceActiveFocus()
        queryInput.cursorPosition = queryInput.text.length
    }
    function setQuery(text) {
        const s = text || ""
        if (queryInput.text !== s) queryInput.text = s
        focusInput()
    }
    function releaseFocus() {
        queryInput.focus = false
    }
    function moveSel(delta) {
        if (!results.length) return
        selectedIndex = Math.max(0, Math.min(results.length - 1, selectedIndex + delta))
        resList.positionViewAtIndex(selectedIndex, ListView.Contain)
    }
    function openItem(it) {
        if (!it || !finderRoot.stage) return
        if (it.web) {
            Qt.openUrlExternally("https://duckduckgo.com/?q=" + encodeURIComponent(finderRoot.query))
            finderRoot.stage.launcher.close()
            return
        }
        finderRoot.stage.launcher.launch(it.model, it.row)
    }
    function activateSel() {
        if (results.length && selectedIndex >= 0 && selectedIndex < results.length) {
            openItem(results[selectedIndex])
        } else if (hasQuery) {
            openItem({ web: true })
        }
    }
    function optionsSel() {
        if (!results.length || selectedIndex < 0 || selectedIndex >= results.length) return
        const it = results[selectedIndex]
        const dl = resList.itemAtIndex(selectedIndex)
        if (it && it.model && !it.web && dl) finderRoot.stage.launcher.menu.openFor(dl, it.model, it.row)
    }

    // Harvest KRunner matches grouped by runner into a single ranked list (same source as SearchPage)
    Repeater {
        id: groups
        model: finderRoot.visible ? finderRoot.runner : null
        delegate: Item {
            required property int index
            readonly property var matches: finderRoot.runner ? finderRoot.runner.modelForRow(index) : null
            readonly property string groupName: matches ? String(matches.name || "") : ""
            readonly property alias rows: rowRep
            Repeater {
                id: rowRep
                model: parent.matches
                delegate: Item {
                    required property var model
                    readonly property string name: String(model.display || "")
                    readonly property var icon: model.decoration
                    readonly property string desc: String(model.description || "")
                }
                onCountChanged: if (finderRoot.visible) settle.restart()
            }
        }
        onCountChanged: if (finderRoot.visible) settle.restart()
    }
    Connections {
        target: finderRoot.runner
        enabled: finderRoot.visible && !!finderRoot.runner
        function onQueryFinished() { settle.restart() }
    }
    onQueryChanged: if (finderRoot.visible) {
        if (!query.trim()) { results = []; selectedIndex = 0 }
        else settle.restart()
    }
    onVisibleChanged: {
        if (visible) {
            settle.restart()
        } else {
            settle.stop()
            results = []
            selectedIndex = 0
        }
    }
    Timer { id: settle; interval: 40; onTriggered: if (finderRoot.visible) finderRoot.collect() }
    function collect() {
        if (!hasQuery) {
            results = []
            selectedIndex = 0
            return
        }
        const out = []
        for (let g = 0; g < groups.count; g++) {
            const gi = groups.itemAt(g)
            if (!gi || !gi.rows) continue
            for (let i = 0; i < gi.rows.count && out.length < 39; i++) {
                const r = gi.rows.itemAt(i)
                if (r && r.name) out.push({ name: r.name, icon: r.icon, desc: r.desc || "", kind: gi.groupName, model: gi.matches, row: i })
            }
        }
        out.push({ name: "Search the web", icon: "internet-web-browser", desc: "“" + query + "” on DuckDuckGo", kind: "Web", web: true })
        results = out
        selectedIndex = 0
        resList.positionViewAtBeginning()
    }

    // Any click outside the plate dismisses the finder
    MouseArea {
        anchors.fill: parent
        enabled: finderRoot.visible && !!finderRoot.stage && finderRoot.stage.phase !== "closing"
        acceptedButtons: Qt.LeftButton | Qt.RightButton
        onClicked: if (finderRoot.stage) finderRoot.stage.closeSearch()
    }

    RectangularShadow {
        anchors.fill: finderCard
        visible: finderCard.visible && !!finderRoot.rice
        opacity: finderCard.opacity
        radius: finderCard.radius
        blur: finderRoot.d(48)
        offset.y: finderRoot.d(16)
        spread: -finderRoot.d(8)
        color: Qt.rgba(0, 0, 0, finderRoot.rice && finderRoot.rice.light ? 0.22 : 0.56)
    }

    Rectangle {
        id: finderCard
        visible: finderRoot.visible && !!finderRoot.rice && (finderRoot.stage ? finderRoot.stage.finderO > 0.001 : false)
        x: Math.round((finderRoot.width - width) / 2)
        y: Math.round(Math.max(finderRoot.d(56), finderRoot.height * 0.14))
        width: finderRoot.plateW
        height: finderRoot.targetH
        radius: finderRoot.d(24)
        opacity: finderRoot.stage ? finderRoot.stage.finderO : 0
        scale: M.lerp(0.96, 1, opacity)
        transform: Translate { y: (1 - finderCard.opacity) * -finderRoot.d(16) }
        color: finderRoot.rice ? C.alpha(finderRoot.rice.surfaceLowest, finderRoot.rice.light ? 0.86 : 0.80) : "#cc0a0e16"
        border.width: 1
        border.color: finderRoot.rice ? C.alpha(finderRoot.rice.primary, finderRoot.rice.light ? 0.34 : 0.30) : "#33ffffff"
        clip: true
        Behavior on height { NumberAnimation { duration: Tokens.ms(200); easing.type: Easing.BezierSpline; easing.bezierCurve: Tokens.calmMove } }

        // Swallow clicks on the plate itself so only clicks outside dismiss it
        MouseArea { anchors.fill: parent; acceptedButtons: Qt.LeftButton | Qt.RightButton }

        // Subtle top glass sheen
        Rectangle {
            anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
            anchors.leftMargin: parent.radius; anchors.rightMargin: parent.radius
            height: 1
            color: Qt.rgba(1, 1, 1, finderRoot.rice && finderRoot.rice.light ? 0.55 : 0.14)
        }

        // ---- Search input row
        Item {
            id: inputBar
            anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
            height: finderRoot.fieldH

            MouseArea { anchors.fill: parent; cursorShape: Qt.IBeamCursor; onClicked: finderRoot.focusInput() }

            Text {
                id: searchIcon
                x: finderRoot.d(22)
                anchors.verticalCenter: parent.verticalCenter
                text: "search"
                color: finderRoot.rice ? finderRoot.rice.primary : "#ffffff"
                font.family: Tokens.font.icons
                font.pixelSize: finderRoot.d(26)
            }

            TextInput {
                id: queryInput
                anchors.left: searchIcon.right
                anchors.leftMargin: finderRoot.d(14)
                anchors.right: rightControls.left
                anchors.rightMargin: finderRoot.d(12)
                anchors.top: parent.top
                anchors.bottom: parent.bottom
                verticalAlignment: TextInput.AlignVCenter
                color: finderRoot.rice ? finderRoot.rice.fg : "#ffffff"
                selectionColor: finderRoot.rice ? C.alpha(finderRoot.rice.primary, 0.35) : "#557aa2f7"
                selectedTextColor: finderRoot.rice ? finderRoot.rice.fg : "#ffffff"
                font.family: Tokens.font.ui
                font.pixelSize: finderRoot.d(21)
                font.weight: Font.Medium
                clip: true
                cursorDelegate: Rectangle {
                    id: inputCaret
                    width: Math.max(2, finderRoot.d(2))
                    radius: width / 2
                    color: finderRoot.rice ? finderRoot.rice.primary : "#ffffff"
                    visible: queryInput.activeFocus && queryInput.cursorVisible
                    SequentialAnimation on opacity {
                        id: inputCaretBlink
                        running: queryInput.activeFocus && finderRoot.visible
                        loops: Animation.Infinite
                        PropertyAction { value: 1 } PauseAnimation { duration: 530 }
                        PropertyAction { value: 0 } PauseAnimation { duration: 530 }
                    }
                    Connections {
                        target: queryInput
                        function onCursorPositionChanged() { inputCaret.opacity = 1; inputCaretBlink.restart() }
                        function onTextChanged() { inputCaret.opacity = 1; inputCaretBlink.restart() }
                    }
                }
                onTextChanged: {
                    if (finderRoot.stage && finderRoot.stage.launcher.query !== text)
                        finderRoot.stage.launcher.query = text
                }
                Keys.onPressed: event => {
                    if (!finderRoot.stage) return
                    if (!Gamepad.sending) Gamepad.inUse = false
                    finderRoot.stage.input = Gamepad.sending ? "pad" : "keys"
                    const k = event.key
                    if (k === Qt.Key_Escape) {
                        if (queryInput.text) queryInput.text = ""
                        else finderRoot.stage.closeSearch()
                        event.accepted = true
                    } else if (k === Qt.Key_Down || (k === Qt.Key_Tab && !(event.modifiers & Qt.ShiftModifier))) {
                        finderRoot.moveSel(1)
                        event.accepted = true
                    } else if (k === Qt.Key_Up || k === Qt.Key_Backtab || (k === Qt.Key_Tab && (event.modifiers & Qt.ShiftModifier))) {
                        finderRoot.moveSel(-1)
                        event.accepted = true
                    } else if (k === Qt.Key_PageDown) {
                        finderRoot.moveSel(5)
                        event.accepted = true
                    } else if (k === Qt.Key_PageUp) {
                        finderRoot.moveSel(-5)
                        event.accepted = true
                    } else if (k === Qt.Key_Return || k === Qt.Key_Enter) {
                        finderRoot.activateSel()
                        event.accepted = true
                    } else if (k === Qt.Key_Menu) {
                        finderRoot.optionsSel()
                        event.accepted = true
                    }
                }

                Text {
                    anchors.fill: parent
                    verticalAlignment: Text.AlignVCenter
                    visible: !queryInput.text && !queryInput.preeditText
                    text: "Search apps, settings, files, maths…"
                    color: finderRoot.rice ? finderRoot.rice.muted : "#888888"
                    font: queryInput.font
                    elide: Text.ElideRight
                }
            }

            Row {
                id: rightControls
                anchors.right: parent.right
                anchors.rightMargin: finderRoot.d(18)
                anchors.verticalCenter: parent.verticalCenter
                spacing: finderRoot.d(10)

                Busy {
                    anchors.verticalCenter: parent.verticalCenter
                    visible: !!(finderRoot.stage && finderRoot.stage.launcher.searching)
                    running: visible
                    implicitWidth: finderRoot.d(18)
                    implicitHeight: implicitWidth
                    color: finderRoot.rice ? finderRoot.rice.primary : "#ffffff"
                }

                Rectangle {
                    visible: queryInput.text.length > 0
                    anchors.verticalCenter: parent.verticalCenter
                    width: finderRoot.d(28); height: width; radius: width / 2
                    color: finderRoot.rice ? C.alpha(finderRoot.rice.fg, clearMa.containsMouse ? 0.16 : 0.08) : "transparent"
                    Text {
                        anchors.centerIn: parent
                        text: "close"
                        color: finderRoot.rice ? finderRoot.rice.fgDim : "#aaaaaa"
                        font.family: Tokens.font.icons
                        font.pixelSize: finderRoot.d(16)
                    }
                    MouseArea {
                        id: clearMa
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: { queryInput.text = ""; finderRoot.focusInput() }
                    }
                }
            }
        }

        // ---- Results list
        ListView {
            id: resList
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.top: inputBar.bottom
            anchors.leftMargin: finderRoot.d(12)
            anchors.rightMargin: finderRoot.d(12)
            anchors.topMargin: finderRoot.listPad / 2
            height: finderRoot.listH
            visible: finderRoot.hasResults
            clip: true
            spacing: finderRoot.rowGap
            boundsBehavior: Flickable.StopAtBounds
            model: finderRoot.results.length
            delegate: Rectangle {
                id: rowItem
                required property int index
                readonly property var entry: finderRoot.results[index] || ({ name: "", desc: "", icon: "", kind: "" })
                readonly property bool sel: finderRoot.selectedIndex === index
                width: resList.width
                height: finderRoot.rowH
                radius: finderRoot.d(14)
                color: sel ? C.alpha(finderRoot.rice.primary, finderRoot.rice.light ? 0.16 : 0.18)
                           : rowMa.containsMouse ? C.alpha(finderRoot.rice.fg, 0.06) : "transparent"
                border.width: sel ? 1 : 0
                border.color: C.alpha(finderRoot.rice.primary, finderRoot.rice.light ? 0.42 : 0.38)
                Behavior on color { ColorAnimation { duration: Tokens.fast } }

                Kirigami.Icon {
                    id: rowIcon
                    x: finderRoot.d(14)
                    anchors.verticalCenter: parent.verticalCenter
                    width: finderRoot.d(40)
                    height: width
                    roundToIconSize: false
                    source: rowItem.entry.icon || ""
                }

                Column {
                    anchors.left: rowIcon.right
                    anchors.leftMargin: finderRoot.d(14)
                    anchors.right: rowTrail.left
                    anchors.rightMargin: finderRoot.d(12)
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: finderRoot.d(2)
                    Text {
                        width: parent.width
                        text: rowItem.entry.name || ""
                        elide: Text.ElideRight
                        color: finderRoot.rice.fg
                        font.family: Tokens.font.ui
                        font.weight: Font.DemiBold
                        font.pixelSize: finderRoot.d(16.5)
                    }
                    Text {
                        width: parent.width
                        visible: text !== "" && text !== (rowItem.entry.name || "")
                        text: rowItem.entry.desc || ""
                        elide: Text.ElideRight
                        color: finderRoot.rice.fgDim
                        font.family: Tokens.font.ui
                        font.pixelSize: finderRoot.d(13)
                    }
                }

                Item {
                    id: rowTrail
                    anchors.right: parent.right
                    anchors.rightMargin: finderRoot.d(14)
                    anchors.verticalCenter: parent.verticalCenter
                    width: rowItem.sel ? enterBadge.width : kindLabel.implicitWidth
                    height: finderRoot.d(26)

                    Text {
                        id: kindLabel
                        visible: !rowItem.sel && !!(rowItem.entry.kind)
                        anchors.right: parent.right
                        anchors.verticalCenter: parent.verticalCenter
                        text: rowItem.entry.kind || ""
                        color: finderRoot.rice.muted
                        font.family: Tokens.font.ui
                        font.weight: Font.Medium
                        font.pixelSize: finderRoot.d(12.5)
                    }

                    Rectangle {
                        id: enterBadge
                        visible: rowItem.sel
                        anchors.right: parent.right
                        anchors.verticalCenter: parent.verticalCenter
                        width: finderRoot.d(32); height: finderRoot.d(26); radius: finderRoot.d(8)
                        color: C.alpha(finderRoot.rice.primary, finderRoot.rice.light ? 0.16 : 0.22)
                        border.width: 1
                        border.color: C.alpha(finderRoot.rice.primary, 0.45)
                        Text {
                            anchors.centerIn: parent
                            text: "keyboard_return"
                            color: finderRoot.rice.fg
                            font.family: Tokens.font.icons
                            font.pixelSize: finderRoot.d(16)
                        }
                    }
                }

                MouseArea {
                    id: rowMa
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    acceptedButtons: Qt.LeftButton | Qt.RightButton
                    onPositionChanged: if (!rowItem.sel) finderRoot.selectedIndex = rowItem.index
                    onClicked: mouse => {
                        finderRoot.selectedIndex = rowItem.index
                        if (mouse.button === Qt.RightButton) {
                            if (rowItem.entry.model && !rowItem.entry.web)
                                finderRoot.stage.launcher.menu.openFor(rowItem, rowItem.entry.model, rowItem.entry.row)
                        } else {
                            finderRoot.openItem(rowItem.entry)
                        }
                    }
                }
            }
        }
    }
}
