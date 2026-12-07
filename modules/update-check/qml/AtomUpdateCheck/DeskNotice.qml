import QtQuick
import QtCore
import Atom
import Rice

// Standalone desktop clock notice overlay for the optional `update_check` module.
// Watches ~/.local/state/rice/cachy-update.json directly (zero dependency on Claude/Clawd).
// When another overlay (e.g. Claude's desk mascot) claims update presentation, this stays silent
// so the notice is never duplicated; when running standalone, it displays a clean clickable notice.
Item {
    id: ov
    property var clockWindow: null
    property var desk: null
    property Item anchorItem: null
    property Item col: null
    property Item timeRow: null
    property bool hovered: false

    anchors.fill: parent

    readonly property bool watchActive: !!clockWindow && !!desk && Prefs.moduleEnabled("update_check", true)
    readonly property string stateDir: String(StandardPaths.writableLocation(StandardPaths.HomeLocation)).replace(/^file:\/\//, "") + "/.local/state/rice"
    property var notice: null
    readonly property bool active: watchActive && notice !== null && !(Number(notice.ack) > 0)
    readonly property bool claimed: !!(clockWindow && clockWindow.updateNoticeClaimed)
    readonly property bool standalone: active && !claimed
    readonly property string level: active ? String(notice.level ?? "important") : ""
    readonly property string title: active ? String(notice.title ?? "Important system update") : ""
    readonly property string msg: active ? String(notice.msg ?? "") : ""

    RiceShell {
        id: sh
        onNewData: (source, data) => disconnectSource(source)
    }
    WatchedJson {
        id: file
        path: ov.stateDir + "/cachy-update.json"
        active: ov.watchActive
        onChanged: ov.notice = file.value
    }
    Timer { interval: 60000; running: ov.watchActive; repeat: true; onTriggered: file.read() }

    function dismiss() {
        if (!notice) return
        notice = Object.assign({}, notice, { ack: Math.floor(Date.now() / 1000) })
        sh.connectSource('python3 "$HOME/.config/plasma-rice/modules/update-check/bin/update-check.py" --ack #uack')
    }

    function publish() {
        if (!clockWindow || !clockWindow.setNotice) return
        if (standalone) {
            const col = level === "urgent" ? desk.pal.red : level === "important" ? desk.pal.orange : clockWindow.accent
            clockWindow.setNotice("update_check", {
                active: true,
                priority: 40,
                handlesUpdates: false,
                text: (title ? title + " — " : "") + msg,
                color: col,
                wrap: true,
                onClick: () => ov.dismiss(),
            })
        } else {
            clockWindow.setNotice("update_check", {
                active: false,
                priority: 0,
                handlesUpdates: false,
                text: "",
                color: clockWindow.accent,
                wrap: false,
            })
        }
    }
    onClockWindowChanged: publish()
    onStandaloneChanged: publish()
    onTitleChanged: publish()
    onMsgChanged: publish()
    onLevelChanged: publish()
    Component.onCompleted: publish()
    Component.onDestruction: if (clockWindow && clockWindow.clearNotice) clockWindow.clearNotice("update_check")
}
