import QtQuick
import QtQuick.Layouts
import QtQuick.Window
import org.kde.plasma.plasmoid
import org.kde.plasma.core as PlasmaCore
import Atom
import Rice

// Atom Desk: the desktop's information layer, one per screen. A clock with the date and a status
// line (weather · theme · music) on every screen, plus the music card and any enabled module desk
// overlays (`_desk.overlays`) on the designated desk screen. Everything is drawn in layer-shell
// windows on the bottom layer (over the wallpaper, under every window), placed by rice.py in the
// wallpaper's quiet zone (layout.py -> palette `_layout`; never the upper-left quadrant) in light
// or dark ink. The applet itself is an invisible speck on the desktop (the bar covers it).
//
// Cost: nothing moves while idle. The clock changes once a minute, the weather every 15, the
// music's progress every 2 s while it plays.
PlasmoidItem {
    id: root
    Plasmoid.backgroundHints: PlasmaCore.Types.NoBackground
    preferredRepresentation: fullRepresentation
    fullRepresentation: Item {
        Layout.minimumWidth: 1
        Layout.minimumHeight: 1
        Layout.preferredWidth: 1
        Layout.preferredHeight: 1
    }

    RicePalette { id: rp; output: Screen.name }
    readonly property RicePalette pal: rp
    readonly property string screenName: Screen.name
    readonly property var qscreen: {
        // an applet out of its window (its screen is unplugged: TV focus) reports the primary screen in Screen.name,
        // and its clock piled up on the one screen left (when that screen isn't the primary)
        if (!root.Window.window) return null
        const all = Qt.application.screens
        for (let i = 0; i < all.length; i++) if (all[i].name === screenName) return all[i]
        return null
    }
    readonly property var lay: pal.values._layout ?? null
    readonly property var desk: pal.values._desk ?? ({})
    readonly property bool ready: pal.loaded && lay !== null && qscreen !== null

    // ---- time, to the minute
    property date now: new Date()
    Timer {
        id: tick
        interval: 60000 - (new Date().getSeconds() * 1000 + new Date().getMilliseconds()) + 50
        running: true
        repeat: true
        onTriggered: {
            root.now = new Date()
            interval = 60000 - (root.now.getSeconds() * 1000 + root.now.getMilliseconds()) + 50
        }
    }

    // ---- weather (watched directly from ~/.cache/rice/weather.json so all desks read instantly at 0 ms;
    // only one desk spawns weather.py after login settles and every 15 minutes via Shell.lastWeatherAt)
    WatchedJson { id: weatherFile; path: sh.home + "/.cache/rice/weather.json" }
    readonly property var weather: weatherFile.value
    RiceShell {
        id: sh
        onNewData: (source, data) => disconnectSource(source)
    }
    function refreshWeather() {
        const nowMs = Date.now()
        if (nowMs - Shell.lastWeatherAt < 60000) return
        Shell.lastWeatherAt = nowMs
        sh.connectSource('python3 "$HOME/.config/plasma-rice/bin/weather.py" >/dev/null #weather')
    }
    Timer { interval: 2500; running: true; onTriggered: root.refreshWeather() }
    Timer { interval: 15 * 60 * 1000; running: true; repeat: true; onTriggered: root.refreshWeather() }

    // (screens plugged in or out: atom-displayd runs rice.py screens-changed, which moves the music card and
    // desk module overlays through `_desk` in this screen's palette)

    // ---- the desktop icons start under Glimpse's strip: Plasma only keeps them clear of its own panels, and
    // the strip (a layer-shell window with an exclusive zone) clipped their top. This applet shares the
    // containment's layout with the icon layer (the desktop's FolderViewLayerLoader), so it moves that layer
    // down by the strip (Glimpse's stripHeight, which every bar shares in ~/.local/state/rice/glimpse.json,
    // x top_scale) and a small gap. The opened band may still cover them.
    WatchedJson { id: glimpse; path: sh.home + "/.local/state/rice/glimpse.json" }
    readonly property int stripHeight: glimpse.value?.showStrip === false ? 0 : (glimpse.value?.stripHeight ?? 8)
    readonly property int iconInset: Math.round(stripHeight * pal.topScale) + Tokens.space.xs
    property Item iconLayer: null
    property int iconTries: 0
    function findIconLayer() {
        for (let p = root.parent; p; p = p.parent) {
            for (let i = 0; i < p.children.length; i++) {
                const c = p.children[i]
                if (c.view !== undefined && c.model !== undefined && c.ready !== undefined) return c
            }
        }
        return null
    }
    Timer {
        // the applet is put into the layout after it loads, so look until it's there; 10 s at most (a
        // desktop without icons, or a Plasma that renamed the loader, has nothing to move)
        interval: 500; running: root.iconLayer === null && root.iconTries < 20; repeat: true; triggeredOnStart: true
        onTriggered: {
            root.iconLayer = root.findIconLayer()
            if (root.iconLayer) root.iconLayer.anchors.topMargin = Qt.binding(() => root.iconInset)
            else if (++root.iconTries === 20) console.warn("rice desk: no desktop icon layer to move on", root.screenName)
        }
    }

    // ---- music: the card on one screen, the status line on the others
    Music { id: music }
    readonly property var player: music

    // the windows, made once this desktop's screen is known (and again if it changes)
    Instantiator {
        model: root.qscreen ? [root.qscreen] : []
        delegate: ClockWindow { d: root }
    }
    Instantiator {
        model: root.qscreen && root.desk.media === true ? [root.qscreen] : []
        delegate: MediaWindow { d: root }
    }
}
