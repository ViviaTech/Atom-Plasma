import QtQuick
import QtQuick.Layouts
import QtQuick.Effects
import Atom
import Rice
import "Weather.js" as W

// The clock block, in the wallpaper's quiet zone: the time in two weights with the colon in the
// accent, the date spaced out, one status line (weather · theme · music), an optional notice slot
// populated by module overlays (`_desk.overlays`), and the next hours of weather on hover. Ink
// (light or dark) and side (left or right) come from the layout, so it reads on that spot of that
// wallpaper.
DeskWindow {
    id: cw
    box: d.lay ? d.lay.clock : null

    readonly property bool right: d.lay ? d.lay.align === "right" : true
    readonly property bool dark: d.lay ? d.lay.ink === "dark" : false
    readonly property color ink: dark ? Tokens.neutral.dark : Tokens.neutral.light
    readonly property color inkDim: C.alpha(ink, 0.76)
    readonly property color accent: dark ? C.mix(d.pal.primary, "#000000", 0.3) : C.mix(d.pal.primary, "#ffffff", 0.08)
    readonly property real bh: height
    readonly property int timeSize: Math.round(bh * 0.36)
    readonly property int dateSize: Math.max(10, Math.round(bh * 0.062))
    readonly property int statusSize: Math.max(10, Math.round(bh * 0.058))
    readonly property var loc: Qt.locale("en_GB")
    readonly property int align: right ? Qt.AlignRight : Qt.AlignLeft
    // room for the shadow inside the window: on fractional scales the compositor stretches a window's
    // last pixel column, so anything drawn there (a shadow) shows as a hard line
    readonly property real pad: Math.round(Math.max(bh * 0.07, 30))

    // Generic notice slot populated by optional desk overlays (highest active priority wins)
    property var notices: ({})
    function setNotice(id, spec) {
        const next = Object.assign({}, notices)
        next[id] = spec
        notices = next
    }
    function clearNotice(id) {
        if (!(id in notices)) return
        const next = Object.assign({}, notices)
        delete next[id]
        notices = next
    }
    readonly property var activeNotice: {
        let best = null
        for (const k in notices) {
            const n = notices[k]
            if (!n || !n.active || !n.text) continue
            if (!best || (Number(n.priority) || 0) > (Number(best.priority) || 0)) best = n
        }
        return best
    }
    readonly property bool updateNoticeClaimed: {
        for (const k in notices) {
            if (notices[k] && notices[k].handlesUpdates === true) return true
        }
        return false
    }

    // the status line: what's out there, which look this is, what's playing (the music card shows it
    // where it lives)
    readonly property var music: d.player
    readonly property var parts: [
        d.desk.theme ? d.desk.theme : "",
        !d.desk.media && music && music.present ? "♫  " + music.track + (music.artist ? " — " + music.artist : "") : ""
    ].filter(s => s !== "")

    HoverHandler { id: hover }

    Item {
        id: art
        anchors.fill: parent
        // one soft shadow (or glow, on dark ink) under everything, so it reads on any wallpaper. The
        // layer gets a transparent margin: a blur that reached its edge smeared into a 1 px line
        layer.enabled: true
        layer.sourceRect: Qt.rect(-cw.pad * 2, -cw.pad * 2, width + cw.pad * 4, height + cw.pad * 4)
        layer.effect: MultiEffect {
            shadowEnabled: true
            shadowColor: cw.dark ? "#ffffff" : "#000000"
            shadowOpacity: cw.dark ? 0.5 : 0.55
            shadowBlur: 0.6
            shadowVerticalOffset: cw.dark ? 0 : 2
            shadowHorizontalOffset: 0
        }

        ColumnLayout {
            id: col
            anchors { left: parent.left; right: parent.right; top: parent.top; topMargin: cw.bh * 0.2; leftMargin: cw.pad; rightMargin: cw.pad }
            spacing: 0

            Row {
                id: timeRow
                Layout.alignment: cw.align
                Text {
                    id: hh
                    text: Qt.formatTime(cw.d.now, "HH")
                    color: cw.ink
                    font.family: Tokens.font.display
                    font.weight: Font.Bold
                    font.pixelSize: cw.timeSize
                }
                Text {
                    text: ":"
                    color: cw.accent
                    font.family: Tokens.font.display
                    font.weight: Font.Light
                    font.pixelSize: cw.timeSize
                }
                Text {
                    id: mm
                    text: Qt.formatTime(cw.d.now, "mm")
                    color: cw.ink
                    font.family: Tokens.font.display
                    font.weight: Font.ExtraLight
                    font.pixelSize: cw.timeSize
                }
            }
            Text {
                Layout.alignment: cw.align
                Layout.topMargin: -Math.round(cw.timeSize * 0.1)
                text: cw.d.now.toLocaleDateString(cw.loc, "dddd  ·  d MMMM").toUpperCase()
                color: cw.inkDim
                font.family: Tokens.font.ui
                font.weight: Font.DemiBold
                font.pixelSize: cw.dateSize
                font.letterSpacing: cw.dateSize * 0.32
            }
            Row {
                Layout.alignment: cw.align
                Layout.maximumWidth: col.width
                Layout.topMargin: Math.round(cw.bh * 0.035)
                spacing: Math.round(cw.statusSize * 0.5)
                Text {          // the weather leads: its glyph, temperature, the sky in a word
                    visible: !!cw.d.weather
                    anchors.verticalCenter: parent.verticalCenter
                    text: cw.d.weather ? W.icon(cw.d.weather.now.code, cw.d.weather.now.day) : ""
                    color: cw.accent
                    font.family: Tokens.font.icons
                    font.pixelSize: Math.round(cw.statusSize * 1.35)
                }
                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    width: Math.min(implicitWidth, col.width - cw.statusSize * 2.2)
                    elide: Text.ElideRight
                    text: [cw.d.weather ? cw.d.weather.now.temp + "°  " + W.word(cw.d.weather.now.code) : ""].concat(cw.parts)
                          .filter(s => s !== "").join("   ·   ")
                    color: cw.ink
                    font.family: Tokens.font.ui
                    font.weight: Font.Medium
                    font.pixelSize: cw.statusSize
                }
            }
            // Generic notice line from any enabled desk module overlay (hidden on hover so forecast shows)
            Text {
                id: noticeText
                visible: !!cw.activeNotice && !hover.hovered
                Layout.alignment: cw.align
                Layout.fillWidth: !!(cw.activeNotice && cw.activeNotice.wrap)
                Layout.maximumWidth: col.width
                Layout.topMargin: Math.round(cw.bh * (cw.activeNotice && cw.activeNotice.wrap ? 0.02 : 0.045))
                horizontalAlignment: cw.right ? Text.AlignRight : Text.AlignLeft
                wrapMode: cw.activeNotice && cw.activeNotice.wrap ? Text.WordWrap : Text.NoWrap
                maximumLineCount: cw.activeNotice && cw.activeNotice.wrap ? 2 : 1
                elide: Text.ElideRight
                text: cw.activeNotice ? cw.activeNotice.text : ""
                color: cw.activeNotice && cw.activeNotice.color ? cw.activeNotice.color : cw.accent
                font.family: Tokens.font.ui
                font.weight: Font.DemiBold
                font.pixelSize: cw.statusSize
                MouseArea {
                    anchors.fill: parent
                    enabled: !!(cw.activeNotice && cw.activeNotice.onClick)
                    cursorShape: Qt.PointingHandCursor
                    onClicked: if (cw.activeNotice && cw.activeNotice.onClick) cw.activeNotice.onClick()
                }
            }
            // the next hours, on hover, on one line: hour, sky, temperature
            Row {
                Layout.alignment: cw.align
                Layout.topMargin: Math.round(cw.bh * 0.045)
                spacing: Math.round(cw.statusSize * 1.1)
                opacity: hover.hovered && cw.d.weather ? 1 : 0
                visible: opacity > 0.01
                Behavior on opacity { NumberAnimation { duration: Tokens.base; easing.type: Tokens.enter } }
                Repeater {
                    model: cw.d.weather ? cw.d.weather.hours.slice(0, col.width < cw.statusSize * 30 ? 4 : 6) : []
                    Row {
                        required property var modelData
                        spacing: Math.round(cw.statusSize * 0.3)
                        Text {
                            anchors.verticalCenter: parent.verticalCenter
                            text: parent.modelData.h
                            color: cw.inkDim
                            font.family: Tokens.font.ui
                            font.pixelSize: Math.round(cw.statusSize * 0.85)
                        }
                        Text {
                            anchors.verticalCenter: parent.verticalCenter
                            text: W.icon(parent.modelData.code, parent.modelData.day)
                            color: cw.accent
                            font.family: Tokens.font.icons
                            font.pixelSize: Math.round(cw.statusSize * 1.15)
                        }
                        Text {
                            anchors.verticalCenter: parent.verticalCenter
                            text: parent.modelData.temp + "°"
                            color: cw.ink
                            font.family: Tokens.font.ui
                            font.weight: Font.DemiBold
                            font.pixelSize: Math.round(cw.statusSize * 0.9)
                        }
                    }
                }
            }
        }
    }

    // Dynamic optional desk clock overlays declared by enabled modules (`_desk.overlays`, outside shadow layer)
    Repeater {
        model: cw.d.desk && cw.d.desk.overlays ? cw.d.desk.overlays : []
        delegate: Loader {
            required property var modelData
            anchors.fill: parent
            source: modelData && modelData.qml ? "file://" + modelData.qml : ""
            onLoaded: {
                if (!item) return
                item.clockWindow = Qt.binding(() => cw)
                item.desk = Qt.binding(() => cw.d)
                item.anchorItem = Qt.binding(() => mm)
                item.col = Qt.binding(() => col)
                item.timeRow = Qt.binding(() => timeRow)
                item.hovered = Qt.binding(() => hover.hovered)
            }
        }
    }
}
