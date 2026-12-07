import QtQuick
import Atom
import Atom.Native
import Rice

// Desktop clock overlay for the optional `claude` module: stands Clawd on the minutes digits,
// watches Claude usage/activity/check-ins and optional update-check notices, shows Clawd's speech
// bubble, and publishes check-in / update text into the core clock's generic notice slot.
Item {
    id: ov
    property var clockWindow: null
    property var desk: null
    property Item anchorItem: null
    property Item col: null
    property Item timeRow: null
    property bool hovered: false

    anchors.fill: parent

    readonly property bool ready: !!clockWindow && !!desk && !!anchorItem && !!col && !!timeRow
    readonly property bool active: ready
                                 && Prefs.moduleEnabled("claude", true)
                                 && !!Prefs.moduleOpt("claude", "clawd_desk", true)
    readonly property bool updateModOn: Prefs.moduleEnabled("update_check", true)
    readonly property bool dark: clockWindow ? clockWindow.dark : false
    readonly property real statusSize: clockWindow ? clockWindow.statusSize : 12
    readonly property bool right: clockWindow ? clockWindow.right : true
    readonly property real bh: clockWindow ? clockWindow.bh : 200
    readonly property real timeSize: clockWindow ? clockWindow.timeSize : 72

    ClaudeUsage { id: limits; active: ov.active }
    ClaudeActivity { id: claude; active: ov.active }
    ClaudeAsk { id: checkIn; active: ov.active }
    ClaudeAsk {
        id: cachy
        active: ov.active && ov.updateModOn
        file: "cachy-update.json"
        ackCommand: 'python3 "$HOME/.config/plasma-rice/modules/update-check/bin/update-check.py" --ack'
    }
    RiceShell {
        id: sh
        onNewData: (source, data) => disconnectSource(source)
    }

    readonly property bool asking: ov.active && checkIn.asking
    readonly property string askMsg: checkIn.msg
    readonly property bool updating: ov.active && ov.updateModOn && cachy.asking
    readonly property string updateTitle: updating ? String(cachy.ask.title ?? "Important Cachy update!") : ""
    readonly property string updateMsg: updating ? cachy.msg : ""
    readonly property string updateLevel: updating ? String(cachy.ask.level ?? "important") : ""

    function publishNotice() {
        if (!clockWindow || !clockWindow.setNotice) return
        if (asking) {
            clockWindow.setNotice("claude", {
                active: true,
                priority: 100,
                handlesUpdates: true,
                text: "!   " + askMsg,
                color: dark ? "#b4233c" : "#ff7d92",
                wrap: false,
            })
        } else if (updating) {
            clockWindow.setNotice("claude", {
                active: true,
                priority: 50,
                handlesUpdates: true,
                text: updateMsg,
                color: clockWindow.accent,
                wrap: true,
            })
        } else {
            clockWindow.setNotice("claude", {
                active: false,
                priority: 0,
                handlesUpdates: ov.active,
                text: "",
                color: clockWindow.accent,
                wrap: false,
            })
        }
    }
    onClockWindowChanged: publishNotice()
    onActiveChanged: publishNotice()
    onAskingChanged: publishNotice()
    onAskMsgChanged: publishNotice()
    onUpdatingChanged: publishNotice()
    onUpdateMsgChanged: publishNotice()
    onDarkChanged: publishNotice()
    Component.onCompleted: publishNotice()
    Component.onDestruction: if (clockWindow && clockWindow.clearNotice) clockWindow.clearNotice("claude")

    readonly property string sky: {
        const w = desk ? desk.weather : null
        const c = Number(w?.now?.code ?? -1)
        return (c >= 51 && c <= 67) || (c >= 80 && c <= 82) || c >= 95 ? "rain"
             : (c >= 71 && c <= 77) || c === 85 || c === 86 ? "snow" : ""
    }
    readonly property date nowDate: desk && desk.now ? desk.now : new Date()
    readonly property int hour: nowDate.getHours()
    readonly property string daypart: hour < 5 || hour >= 22 ? "night" : hour < 10 ? "morning" : hour < 18 ? "day" : "evening"
    readonly property bool weekend: nowDate.getDay() === 0 || nowDate.getDay() === 6
    readonly property string season: nowDate.getMonth() === 9 && nowDate.getDate() >= 24 ? "halloween"
        : nowDate.getMonth() === 11 && nowDate.getDate() <= 26 ? "xmas"
        : (nowDate.getMonth() === 11 && nowDate.getDate() === 31) || (nowDate.getMonth() === 0 && nowDate.getDate() === 1) ? "newyear" : ""

    // Speech bubble Clawd holds up when update-check flagged an update
    Item {
        id: bubble
        readonly property bool shown: ov.updating && clawd.visible
        readonly property color fill: ov.dark ? Tokens.neutral.dark : Tokens.neutral.light
        width: Math.round(tag.implicitWidth + icon.implicitWidth + ov.statusSize * 2.1)
        height: Math.round(ov.statusSize * 2.2)
        x: ov.right ? clawd.x - width - ov.statusSize * 0.7 : clawd.x + clawd.width + ov.statusSize * 0.7
        y: Math.max(ov.statusSize * 0.4, clawd.y + clawd.height * 0.3 - height / 2)
        opacity: shown ? 1 : 0
        visible: opacity > 0.01
        scale: shown ? 1 : 0.7
        transformOrigin: ov.right ? Item.Right : Item.Left
        Behavior on opacity { NumberAnimation { duration: Tokens.base; easing.type: Tokens.enter } }
        Behavior on scale { NumberAnimation { duration: Tokens.slow; easing.type: Easing.OutBack } }

        property real kick: 1
        transform: Scale { origin.x: ov.right ? bubble.width : 0; origin.y: bubble.height / 2; xScale: bubble.kick; yScale: bubble.kick }
        function tapped() {
            if (!shown) return
            knock.restart()
            if (ov.updateLevel === "urgent") ripple.restart()
        }
        SequentialAnimation {
            id: knock
            NumberAnimation { target: bubble; property: "kick"; to: 1.06; duration: 140; easing.type: Easing.OutCubic }
            NumberAnimation { target: bubble; property: "kick"; to: 1; duration: 360; easing.type: Easing.InOutSine }
        }
        Rectangle {
            id: ring
            anchors.centerIn: parent
            width: parent.width; height: parent.height
            radius: height / 2
            color: "transparent"
            border.width: Math.max(1, Math.round(ov.statusSize * 0.12))
            border.color: ov.desk ? ov.desk.pal.red : "#ff5555"
            opacity: 0
            visible: opacity > 0
            ParallelAnimation {
                id: ripple
                NumberAnimation { target: ring; property: "scale"; from: 1; to: 1.22; duration: 760; easing.type: Easing.OutCubic }
                NumberAnimation { target: ring; property: "opacity"; from: 0.7; to: 0; duration: 760; easing.type: Easing.InQuad }
            }
        }
        Rectangle {
            width: Math.round(bubble.height * 0.42); height: width
            rotation: 45
            color: bubble.fill
            anchors.verticalCenter: parent.verticalCenter
            x: ov.right ? parent.width - width * 0.75 : -width * 0.25
        }
        Rectangle {
            anchors.fill: parent
            radius: height / 2
            color: bubble.fill
        }
        Row {
            anchors.centerIn: parent
            spacing: Math.round(ov.statusSize * 0.35)
            Text {
                id: icon
                anchors.verticalCenter: parent.verticalCenter
                readonly property color base: !ov.desk ? "#7aa2f7"
                                            : ov.updateLevel === "urgent" ? ov.desk.pal.red
                                            : ov.updateLevel === "important" ? ov.desk.pal.orange : ov.desk.pal.primary
                text: ov.updateLevel === "urgent" ? "gpp_maybe" : "upgrade"
                color: ov.dark ? C.mix(base, "#ffffff", 0.1) : C.mix(base, "#000000", 0.25)
                font.family: Tokens.font.icons
                font.pixelSize: Math.round(ov.statusSize * 1.35)
            }
            Text {
                id: tag
                anchors.verticalCenter: parent.verticalCenter
                text: ov.updateTitle
                color: ov.dark ? Tokens.neutral.light : Tokens.neutral.dark
                font.family: Tokens.font.ui
                font.weight: Font.Bold
                font.pixelSize: ov.statusSize
            }
        }
        MouseArea {
            anchors.fill: parent
            enabled: bubble.shown
            cursorShape: Qt.PointingHandCursor
            onClicked: cachy.done()
        }
    }

    // Clawd standing on the minutes digits (outside the clock's shadow layer so pixel art stays crisp)
    Clawd {
        id: clawd
        visible: ov.active
        px: Math.max(2, Math.floor(ov.bh * 0.18 / 11))
        x: ov.ready ? ov.col.x + ov.timeRow.x + ov.anchorItem.x + ov.anchorItem.width / 2 - width / 2 : 0
        y: ov.ready ? ov.col.y + ov.timeRow.y + Math.round(ov.timeSize * 0.2) - height : 0
        continuous: false
        mood: limits.mood
        usage: limits.peak
        working: limits.working
        activity: claude.activity
        celebrate: limits.celebrate
        warm: limits.warm
        sand: limits.sand
        weather: ov.sky
        daypart: ov.daypart
        weekend: ov.weekend
        season: ov.season
        pal: ov.desk ? ov.desk.pal.values : ({})
        music: !!(ov.desk && ov.desk.player && ov.desk.player.playing === true)
        alert: ov.asking
        onAlertClicked: checkIn.done()
        noticeLevel: ov.updateLevel
        noticeSide: ov.right ? -1 : 1
        onNoticeTapped: bubble.tapped()
        onSummoned: sh.connectSource("kstart --application net.local.claude #claude")
        interactive: true
        animate: ov.ready && ov.clockWindow.visible && !Windows.isFullscreen(ov.desk.screenName)
    }
}
