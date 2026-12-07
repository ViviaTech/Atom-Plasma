import QtQuick
import QtQuick.Window
import QtCore
import org.kde.layershell as LayerShell
import Atom
import Atom.Native
import Rice

// Horizon: the voice agent's light on the bar (manifest `ui.bar_qml`: each bar's shell host loads one while
// the module is on). A thin line lying on the islands' top line, on the screen that has the islands, only
// while a conversation is on:
//   idle        nothing (the window isn't even mapped)
//   listening   a steady line opens from the centre
//   thinking    it draws in and dims, holding
//   speaking    it swells and brightens with the agent's own voice
// and when the conversation ends it draws back into the centre and fades. Everything moves on critically
// damped springs; nothing runs while it's dark.
// The state is the agent's state.json ($XDG_RUNTIME_DIR/atom-voice/; under Shell.debug, the nested tests',
// $XDG_CACHE_HOME/atom-voice-test/). While it speaks, `speech` = {t0 (epoch s), hz, env: loudness 0..1}:
// written once per clip as it starts, so the light follows the voice on its own clock.
Item {
    id: hz
    // handed over by the bar's shell host (com.viviatech.shell)
    property var screenObj: null
    property real barH: 0                   // the bar's thickness
    property real islandH: 0                // from the screen's bottom edge up to the islands' top line
    property bool docked: false
    property var pal: null                  // the bar's RicePalette

    readonly property string screenName: screenObj ? screenObj.name : ""
    readonly property real ui: pal && pal.uiScale ? pal.uiScale : 1
    readonly property bool wanted: !!Prefs.moduleOpt("voice", "horizon", true)
    readonly property bool here: !!screenObj && Shell.barShown(screenName)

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
    onPhaseChanged: if (Shell.debug) console.warn("ATOM horizon", screenName, "phase", phase, "here", here, "islandH", islandH.toFixed(1), "barH", barH)

    // each state's line: half-length (of the screen's width) and brightness; speaking adds the voice on top
    readonly property var looks: ({
        listening: { spread: 0.085, level: 0.8 },
        thinking: { spread: 0.045, level: 0.4 },
        speaking: { spread: 0.06, level: 0.55 }
    })
    readonly property var look: hz.here ? (hz.looks[hz.phase] || null) : null
    readonly property real sw: screenObj ? screenObj.width : 1
    Spring { id: sSpread; to: hz.look ? hz.look.spread * hz.sw : 0; stiffness: hz.look ? 5 : 3.5; epsilon: 0.5 }
    Spring { id: sLevel; to: hz.look ? hz.look.level : 0; stiffness: hz.look ? 5 : 3.5; epsilon: 0.002 }
    Spring { id: sVoice; to: 0; stiffness: 14; epsilon: 0.002 }

    // while it speaks: the clip's loudness at this moment (the sound leaves the speakers ~60 ms after t0)
    function followVoice() {
        const s = hz.speech
        if (!s) { sVoice.to = 0; return }
        const env = s.env, t = (Date.now() / 1000 - s.t0 - 0.06) * (s.hz || 20)
        if (t < 0 || t >= env.length - 1) { sVoice.to = 0; return }
        const i = Math.floor(t), f = t - i
        sVoice.to = env[i] * (1 - f) + env[i + 1] * f
    }
    onSpeechChanged: if (!speech) sVoice.to = 0
    FrameAnimation {
        running: !!hz.speech && win.visible
        onTriggered: hz.followVoice()
    }

    Window {
        id: win
        screen: hz.screenObj
        x: hz.screenObj ? hz.screenObj.virtualX : 0       // keep Qt's idea of the position on this screen,
        y: hz.screenObj ? hz.screenObj.virtualY : 0       // or it re-homes the window to another one
        onScreenChanged: if (hz.screenObj && screen?.name !== hz.screenObj.name) screen = hz.screenObj
        width: hz.screenObj ? hz.screenObj.width : 1
        height: Math.max(1, Math.round(22 * hz.ui))
        transientParent: null
        color: "transparent"
        flags: Qt.FramelessWindowHint | Qt.WindowDoesNotAcceptFocus
        visible: !!hz.screenObj && hz.islandH > 0 && (sLevel.to > 0 || sLevel.value > 0.003)
        onVisibleChanged: if (Shell.debug) console.warn("ATOM horizon", hz.screenName, "mapped", visible, "bottom", Math.round(hz.islandH), "height", height)

        // a known scope, not "dock" (kwin/rice_islands takes a plasmashell dock on a bottom edge for a bar);
        // over the windows (a maximized one ends on the docked bar's edge), under fullscreen ones
        LayerShell.Window.scope: "utility"
        LayerShell.Window.layer: LayerShell.Window.LayerTop
        LayerShell.Window.anchors: LayerShell.Window.AnchorBottom | LayerShell.Window.AnchorLeft | LayerShell.Window.AnchorRight
        LayerShell.Window.margins: ({ left: 0, top: 0, right: 0, bottom: Math.round(hz.islandH) })
        LayerShell.Window.exclusionZone: -1
        LayerShell.Window.keyboardInteractivity: LayerShell.Window.KeyboardInteractivityNone
        LayerShell.Window.activateOnShow: false
        LayerShell.Window.wantsToBeOnActiveScreen: false
        InputMask { window: win; shapes: [] }   // nothing to click: the pointer goes through

        ShaderEffect {
            anchors.fill: parent
            property size boxSize: Qt.size(width, height)
            property real spread: sSpread.value + 0.1 * hz.sw * sVoice.value
            property real level: sLevel.value + 0.45 * sVoice.value
            property real core: 1.4 * hz.ui
            property real glow: 6 * hz.ui
            property real shade: 0.34
            property color colA: hz.pal && hz.pal.values.primary ? hz.pal.values.primary : (hz.pal ? hz.pal.edge : "white")
            property color colB: hz.pal && hz.pal.values.tertiary ? hz.pal.values.tertiary : colA
            fragmentShader: Qt.resolvedUrl("horizon.frag.qsb")
        }
    }
}
