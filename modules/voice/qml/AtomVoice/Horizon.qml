import QtQuick
import QtQuick.Window
import QtCore
import Atom
import Rice

// Horizon: the voice agent's light in the top strip (manifest `ui.top_qml`: Glimpse's resting band lays one over
// its bezel on every screen while the module is on; it lights on the screen that has the islands). A filament in
// the middle of the strip's black, only while a conversation is on:
//   wake        two sparks run in from the corners and it ignites where they meet
//   listening   three strands lying together as one line; the user's voice ripples them apart, flowing IN
//   thinking    a shorter line, its strands slowly twisting
//   speaking    its own voice ripples them, flowing OUT from the centre, in its own colour (the palette's primary)
//   follow-up   listening for a reply: the line burns down like a fuse until it stops waiting
// and when the conversation ends it draws into a bead and goes out. Every move is a critically damped spring; the
// clock that moves the strands runs only while something moves. Designed in the Atom lab (studies/horizon.html,
// variant 2 "Filament"); the drawing is horizon.frag.
// The state is the agent's state.json ($XDG_RUNTIME_DIR/atom-voice/; under Shell.debug, the nested tests',
// $XDG_CACHE_HOME/atom-voice-test/): `level` = the user's voice (0..1) while it listens, `waiting` = {since, until,
// follow} before the first word, `speech` = {t0 (epoch s), hz, env: loudness 0..1} written once per clip as it
// starts, so the light follows the voice on its own clock.
Item {
    id: hz
    // handed over by the strip (com.viviatech.glimpse), which also sizes it: the screen's width x the strip
    property var screenObj: null
    property real stripH: 0
    property var pal: null

    readonly property string screenName: screenObj ? screenObj.name : ""
    readonly property bool wanted: !!Prefs.moduleOpt("voice", "horizon", true)
    readonly property bool here: !!screenObj && Shell.barShown(screenName)
    readonly property real wide: width > 0 ? width / 2226 : 1           // design px: a 2226 px wide screen,
    readonly property real unit: stripH > 0 ? stripH / 14 : 1           // a 14 px strip (the lab's)

    function local(url) { return String(url).replace(/^file:\/\//, "") }
    readonly property string statePath: Shell.debug
        ? local(StandardPaths.writableLocation(StandardPaths.GenericCacheLocation)) + "/atom-voice-test/state.json"
        : local(StandardPaths.writableLocation(StandardPaths.RuntimeLocation)) + "/atom-voice/state.json"
    WatchedJson {
        id: st
        path: hz.statePath
        active: hz.wanted
        debounce: 0
        onChanged: hz.checkStale()
    }
    readonly property var v: st.value || ({})
    // the agent rewrites the file every 2 s: a lit state that stops coming back means it died mid-sentence
    property bool stale: false
    function checkStale() { stale = !!v.ts && Date.now() / 1000 - v.ts > 8 }
    Timer { interval: 3000; repeat: true; running: hz.lit; onTriggered: hz.checkStale() }

    readonly property string phase: !hz.wanted || hz.stale ? "idle" : String(hz.v.state || "idle")
    readonly property bool lit: hz.phase !== "idle"
    readonly property var speech: hz.phase === "speaking" && hz.v.speech && hz.v.speech.env ? hz.v.speech : null
    readonly property real micLevel: hz.phase === "listening" ? Number(hz.v.level) || 0 : 0
    readonly property var waiting: hz.phase === "listening" && hz.v.waiting && hz.v.waiting.follow
                                   && hz.v.waiting.until > hz.v.waiting.since ? hz.v.waiting : null
    onPhaseChanged: if (Shell.debug) console.warn("ATOM horizon", screenName, "phase", phase, "here", here, "stripH", stripH, "width", width)

    // wake: the sparks run in for 0.62 s, then it lights (a flash, then the state's look)
    property real litAt: 0
    property bool ignited: false
    property bool flash: false
    onLitChanged: {
        if (lit) { litAt = Date.now() / 1000; now = litAt; ignited = false; igniteTimer.restart() }
        else { igniteTimer.stop(); flashTimer.stop(); ignited = false; flash = false }
    }
    Timer { id: igniteTimer; interval: 620; onTriggered: { hz.ignited = true; hz.flash = true; flashTimer.restart() } }
    Timer { id: flashTimer; interval: 420; onTriggered: hz.flash = false }

    // where each spring heads (design px and 0..1)
    readonly property bool open: hz.lit && hz.here && hz.ignited
    readonly property bool fusing: hz.open && !!hz.waiting
    readonly property real fuseU: hz.fusing ? Math.min(1, Math.max(0, (hz.now - hz.waiting.since) / (hz.waiting.until - hz.waiting.since))) : 0
    readonly property real wantS: !hz.open ? 0 : hz.flash ? 150
        : hz.phase === "listening" ? (hz.fusing ? 30 + 150 * (1 - hz.fuseU) : 175 + 55 * sMic.value)
        : hz.phase === "thinking" ? 72 : hz.phase === "speaking" ? 120 + 130 * sSay.value : 0
    readonly property real wantL: !hz.open ? 0 : hz.flash ? 1.1
        : hz.phase === "listening" ? (hz.fusing ? 0.78 - 0.14 * hz.fuseU : 0.8)
        : hz.phase === "thinking" ? 0.62 : hz.phase === "speaking" ? 0.66 + 0.34 * sSay.value : 0
    Spring { id: sS; to: hz.wantS; stiffness: hz.open ? (hz.fusing ? 7 : 4) : 3.2; epsilon: 0.3 }
    Spring { id: sL; to: hz.wantL; stiffness: hz.open ? 4 : 2.4; epsilon: 0.002 }
    Spring { id: sIn; to: hz.open && hz.phase === "listening" ? 1 : 0; stiffness: 5; epsilon: 0.005 }
    Spring { id: sOut; to: hz.open && hz.phase === "speaking" ? 1 : 0; stiffness: 5; epsilon: 0.005 }
    Spring { id: sTwist; to: hz.open && hz.phase === "thinking" ? 1 : 0; stiffness: 3; epsilon: 0.005 }
    Spring { id: sHue; to: hz.open && hz.phase === "speaking" ? 1 : 0; stiffness: 2.5; epsilon: 0.005 }
    Spring { id: sMic; to: hz.micLevel; stiffness: 14; epsilon: 0.003 }
    Spring { id: sSay; to: 0; stiffness: 14; epsilon: 0.003 }
    Spring { id: sEnergy; to: Math.max(sMic.value, sSay.value); stiffness: 3; epsilon: 0.003 }

    // while it speaks: the clip's loudness at this moment (the sound leaves the speakers ~60 ms after t0)
    function followVoice() {
        const s = hz.speech
        if (!s) { sSay.to = 0; return }
        const env = s.env, t = (hz.now - s.t0 - 0.06) * (s.hz || 20)
        if (t < 0 || t >= env.length - 1) { sSay.to = 0; return }
        const i = Math.floor(t), f = t - i
        sSay.to = env[i] * (1 - f) + env[i + 1] * f
    }
    onSpeechChanged: if (!speech) sSay.to = 0

    // the clock: the strands' time, the talk level's history (it travels along the line), the sparks, the fuse
    property real now: 0
    property real time: 0
    property real hacc: 0
    property var hist: [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]
    property real histMax: 0
    property vector4d h0: Qt.vector4d(0, 0, 0, 0)
    property vector4d h1: Qt.vector4d(0, 0, 0, 0)
    property vector4d h2: Qt.vector4d(0, 0, 0, 0)
    property vector4d h3: Qt.vector4d(0, 0, 0, 0)
    readonly property real talkNow: hz.phase === "listening" ? sMic.value : hz.phase === "speaking" ? sSay.value : 0
    property real spark: 0
    property real sparkA: 0
    readonly property bool sparking: hz.lit && hz.here && hz.now - hz.litAt < 0.8
    // (drawn at all: the band hides under the opened shelf, its window under a fullscreen one)
    readonly property bool shown: hz.visible && !!hz.Window.window && hz.Window.window.visible
    readonly property bool needClock: hz.shown && hz.wanted && (hz.sparking || !!hz.speech || hz.fusing
        || hz.talkNow > 0.003 || hz.histMax > 0.003 || sTwist.value > 0.003 || hz.sparkA > 0)
    function tick(dt) {
        now = Date.now() / 1000
        time = (time + dt) % 20                 // (every motion in horizon.frag repeats whole in 20 s)
        followVoice()
        let acc = hacc + dt, h = hist, moved = false
        while (acc >= 0.075) { h = [talkNow].concat(h.slice(0, 15)); acc -= 0.075; moved = true }
        hacc = acc
        if (moved) {
            hist = h
            histMax = Math.max.apply(null, h)
            h0 = Qt.vector4d(h[0], h[1], h[2], h[3]); h1 = Qt.vector4d(h[4], h[5], h[6], h[7])
            h2 = Qt.vector4d(h[8], h[9], h[10], h[11]); h3 = Qt.vector4d(h[12], h[13], h[14], h[15])
        }
        const gu = (now - litAt) / 0.62           // the sparks: in from the corners, gone soon after they meet
        if (lit && here && gu > 0 && gu < 1.25) {
            const p = Math.min(1, gu), e = p * p * (3 - 2 * p)
            const fin = gu < 1 ? 0.55 + 0.45 * e : 1 - Math.min(1, (gu - 1) / 0.25)
            spark = (width / 2 - 20) * (1 - e)
            sparkA = Math.min(1, gu / 0.35) * fin
        } else sparkA = 0
    }
    FrameAnimation {
        running: hz.needClock
        onRunningChanged: if (running) hz.now = Date.now() / 1000
        onTriggered: hz.tick(frameTime > 0 ? Math.min(frameTime, 0.05) : 1 / 60)
    }

    // the colours: the strip's rim (the wallpaper's top edge, left to right) around the centre, and its own,
    // each lifted into a light (its hue, at least this bright)
    function lifted(c) {
        const m = Math.max(c.r, c.g, c.b, 0.001), k = Math.max(m, 0.86) / m
        return Qt.rgba(Math.min(1, c.r * k), Math.min(1, c.g * k), Math.min(1, c.b * k), 1)
    }
    function rimAt(f) {                         // as Glimpse's rim: the stops spread over 8%..92% of the width
        const cs = hz.pal && hz.pal.values._rim ? hz.pal.values._rim : []
        if (cs.length < 2) return lifted(Qt.color(hz.pal && hz.pal.values.primary ? hz.pal.values.primary : "white"))
        const u = Math.min(1, Math.max(0, (f - 0.08) / 0.84)) * (cs.length - 1)
        const i = Math.min(cs.length - 2, Math.floor(u)), r = u - i, a = Qt.color(cs[i]), b = Qt.color(cs[i + 1])
        return lifted(Qt.rgba(a.r + (b.r - a.r) * r, a.g + (b.g - a.g) * r, a.b + (b.b - a.b) * r, 1))
    }
    readonly property color colL: rimAt(0.3)
    readonly property color colC: rimAt(0.5)
    readonly property color colR: rimAt(0.7)
    readonly property color prim: lifted(Qt.color(hz.pal && hz.pal.values.primary ? hz.pal.values.primary : "white"))

    ShaderEffect {
        id: fx
        width: hz.width
        height: hz.stripH
        visible: hz.wanted && (sL.value > 0.002 || hz.sparkA > 0)
        onVisibleChanged: if (Shell.debug) console.warn("ATOM horizon", hz.screenName, "lit", visible, "stripH", hz.stripH, "width", hz.width)
        property size boxSize: Qt.size(width, height)
        property real cx: width / 2
        property real spread: (Math.max(0, sS.value) + 6) * hz.wide
        property real level: sL.value
        property real presence: Math.min(1, sL.value / 0.4)
        property real rin: sIn.value
        property real rout: sOut.value
        property real twist: sTwist.value
        property real energy: sEnergy.value
        property real hue: sHue.value
        property real time: hz.time
        property real unit: hz.unit
        property real wide: hz.wide
        property real spark: hz.spark
        property real sparkA: hz.sparkA
        property real hcur: hz.talkNow
        property real hphase: hz.hacc / 0.075
        property vector4d h0: hz.h0
        property vector4d h1: hz.h1
        property vector4d h2: hz.h2
        property vector4d h3: hz.h3
        property color colL: hz.colL
        property color colC: hz.colC
        property color colR: hz.colR
        property color prim: hz.prim
        fragmentShader: Qt.resolvedUrl("horizon.frag.qsb")
    }
}
