import QtQuick
import QtQuick.Window
import QtCore
import org.kde.layershell as LayerShell
import org.kde.plasma.workspace.dbus as DBus
import Atom
import Atom.Native
import Rice
import "Layout.js" as L
import "../.."          // the launcher's look-free parts, shared by every style: HomeModel, ThemeModel
import "../../manager"  // Atom Manager (the settings page) and its gear, the same in every style

// Atom's launcher (settings launcher.style "atom"; designed in the Atom lab, 2026-11-16): the apps as an atom.
// Home's shells are rings around a core that shows what has the focus: Pinned inside, Play (games with their art,
// launchers), Recent outside. Up/down (a pad's D-pad too) turn the ring you're on: the next item comes to the slot,
// left of the core; left/right step to the next ring out or in. The pointer picks an item where it is (nothing
// turns under it), the wheel turns, a click opens. The scene is the backdrop chosen on the Theme page, pulled a
// little out of focus as it opens, lit by the focused item's colour. Every visual part here is this style's own:
// the simplified style (../../Stage.qml) can change without touching it. The window's life (layer shell, the desk
// cleared, the power page over it, following the pointer, resting) mirrors the simplified stage's, which has the
// history of each choice.
Window {
    id: stage
    required property var launcher
    required property var screenObj
    required property RicePalette rice
    required property Account account
    readonly property string screenName: screenObj ? screenObj.name : ""
    // what children get as their `stage` (`stage: stage` inside a child binds the child's own property to itself)
    readonly property Window atomStage: stage
    // the colours every part wears: the screen's palette, or a wallpaper's being previewed on the Theme page (they glide
    // from one to the other: RicePalette eases its roles)
    property var previewValues: null
    RicePalette { id: lookPal; given: true; values: stage.previewValues || stage.rice.values }
    readonly property RicePalette look: lookPal

    screen: screenObj
    x: screenObj ? screenObj.virtualX : 0
    y: screenObj ? screenObj.virtualY + topGap : 0
    width: screenObj ? screenObj.width : 0
    height: screenObj ? screenObj.height - topGap : 0
    onScreenChanged: if (screenObj && screen?.name !== screenObj.name) screen = screenObj
    transientParent: null
    color: "transparent"
    flags: Qt.FramelessWindowHint
    // Stay mapped once warmed so subsequent opens & screen switches skip Wayland surface creation +
    // GPU texture re-upload (~4 ms instead of ~130 ms). Unmaps immediately for games/fullscreen or
    // 10 min idle so WindowRest frees VRAM and games keep direct scan-out.
    property bool warmed: false
    property bool priming: false
    property bool handingBack: false
    function handBack() { handingBack = true; Qt.callLater(() => { handingBack = false }) }
    readonly property bool stayMapped: warmed && !!screenObj && !Windows.isFullscreen(screenName) && !idle && !handingBack
    visible: phase !== "closed" || stayMapped

    LayerShell.Window.scope: "utility"
    LayerShell.Window.layer: LayerShell.Window.LayerTop
    LayerShell.Window.anchors: LayerShell.Window.AnchorTop | LayerShell.Window.AnchorBottom
                             | LayerShell.Window.AnchorLeft | LayerShell.Window.AnchorRight
    LayerShell.Window.margins: ({ left: 0, top: topGap, right: 0, bottom: 0 })
    LayerShell.Window.exclusionZone: -1
    LayerShell.Window.keyboardInteractivity: (phase === "opening" || phase === "open") && !powerOver
        ? LayerShell.Window.KeyboardInteractivityExclusive : LayerShell.Window.KeyboardInteractivityNone
    LayerShell.Window.activateOnShow: phase !== "closed" && !powerOver
    LayerShell.Window.wantsToBeOnActiveScreen: false

    InputMask {
        window: stage
        enabled: stage.phase === "closed" || stage.phase === "closing"
        shapes: []
    }

    // ------------------------------------------------------------------ sizes
    // u(): the launcher's unit (as the simplified style's). d(): the lab's pixels: it was drawn on the 1440p with the
    // launcher at 1.10 (unit 0.836), so d keeps those proportions at any size. Layout.js couples capWidth, atomAt
    // and atomRadius so the caption, atom, TopBar and Hints never overlap at any screen resolution or scale.
    readonly property real standard: Number(rice.values._standard) || 1
    readonly property var layout: L.stageLayout(width, height, standard, launcher.homeSize, page, searching)
    readonly property real unit: layout.unit
    function u(n) { return Math.round(n * unit) }
    function d(px) { return px * layout.dScale }
    function cd(px) { return px * layout.chromeScale }
    function capD(px) { return px * layout.capScale }
    readonly property real side: layout.side
    readonly property real topBarBottom: layout.topBarBottom
    readonly property real hintsReserve: layout.hintsReserve
    readonly property real capGap: layout.capGap
    readonly property real gamesGap: layout.gamesGap
    readonly property real atomRadius: layout.atomRadius
    readonly property real atomK: layout.atomK
    readonly property real atomItemBoost: layout.atomItemBoost
    readonly property real atomCoreBoost: layout.atomCoreBoost
    // the caption's width (left): narrower on Games, and always bounded clear of the atom's outer reach
    readonly property real capWidth: layout.capWidth
    readonly property point atomAt: Qt.point(layout.atomX, layout.atomY)
    FontLoader { id: wide; source: "../../../fonts/HubotSans.ttf" }     // Hubot Sans (OFL): names, numbers, tabs, the time
    readonly property string wideFamily: wide.status === FontLoader.Ready ? wide.name : Tokens.font.display
    // (with an axis set, font.weight no longer reaches the font's wght: wide(width, weight) sets both)
    function wide(w, wt) { return { "wdth": w, "wght": wt } }
    readonly property int openMs: Tokens.ms(520)
    readonly property int closeMs: Tokens.ms(240)
    readonly property int finderOpenMs: Tokens.ms(220)
    readonly property int finderCloseMs: Tokens.ms(160)
    readonly property int transferOpenMs: Tokens.ms(200)
    readonly property int transferCloseMs: Tokens.ms(180)
    property bool carried: false
    property bool transferring: false
    readonly property int openDur: finder ? finderOpenMs : carried ? transferOpenMs : openMs
    readonly property int closeDur: finder ? finderCloseMs : transferring ? transferCloseMs : closeMs

    // ------------------------------------------------------------------ open / close (as the simplified stage)
    readonly property bool wanted: Shell.screen === screenName
                                   && (Shell.kind === "launcher" || (!!Shell.under && Shell.under.kind === "launcher" && Shell.under.screen === screenName))
    readonly property bool powerOver: wanted && Shell.kind === "power"
    property real coverP: 0
    onPowerOverChanged: {
        coverAnim.stop()
        coverWait.duration = powerOver ? 0 : Tokens.ms(230)
        coverMove.duration = powerOver ? Tokens.ms(220) : Tokens.ms(460)
        coverMove.easing.bezierCurve = powerOver ? Tokens.calmOut : Tokens.calmIn
        coverMove.to = powerOver ? 1 : 0
        coverAnim.start()
        if (!powerOver) Qt.callLater(() => keys.forceActiveFocus())
    }
    SequentialAnimation {
        id: coverAnim
        PauseAnimation { id: coverWait; duration: 0 }
        NumberAnimation { id: coverMove; target: stage; property: "coverP"; easing.type: Easing.BezierSpline; easing.bezierCurve: Tokens.calmOut }
    }
    property string phase: "closed"             // closed, opening, open, closing
    signal opened()
    onWantedChanged: wanted ? begin() : end()
    property bool finder: false                 // search only, over the windows (KRunner's shortcut)
    property point rippleOrigin: Qt.point(width / 2, height / 2)
    function begin() {
        priming = false
        primeTimer.stop()
        const a = Shell.anchor
        rippleOrigin = a && screenObj && Shell.screen === screenName
            ? Qt.point(a.x - screenObj.virtualX + a.width / 2, a.y - screenObj.virtualY - topGap + a.height / 2)
            : Qt.point(width / 2, height / 2)
        pointerAt = ""
        pendingScreen = ""
        pendingBefore = ""
        followTimer.stop()
        finder = !!(Shell.args && Shell.args.searchOnly)
        carried = !!(Shell.args && Shell.args.carry && !finder)
        transferring = false
        zone = "page"
        if (launcher.clearDesk && !finder) Windows.hold(screenName)
        prepareOpen()
        // the input it was opened with (its hints show only that one's: the user, 2026-11-23): the pad's Guide, a
        // click on the jewel, else the keys (Meta). A follow from another screen keeps the one in use.
        if (!(Shell.args && Shell.args.carry)) {
            const padded = Date.now() - Shell.padOpened < 1500
            input = padded ? "pad" : Shell.args && Shell.args.input === "pointer" ? "pointer" : "keys"
            if (padded) Gamepad.inUse = true
        }
        pointerKnown = false
        if (phase === "closed") {
            warmed = true
            const wasMapped = visible
            phase = "opening"
            waitFrame = true            // the desk clears on the first frame (onFrameSwapped)
            opened()
            if (wasMapped) requestUpdate()
        } else {
            // reversed mid-close (e.g. rapid multi-screen flick back): restore carry state, re-clear desk, re-claim keys
            closeClock.stop()
            phase = "opening"
            opened()
            if (launcher.clearDesk && !finder) Windows.clear(screenName)
            if (!powerOver) { requestActivate(); if (finder && finderLoader.item) finderLoader.item.focusInput(); else keys.forceActiveFocus() }
            startOpen()
        }
    }
    function end() {
        pendingScreen = ""
        pendingBefore = ""
        followTimer.stop()
        if (phase === "closed" || phase === "closing") return
        transferring = Shell.kind === "launcher" && Shell.screen !== "" && Shell.screen !== screenName
        phase = "closing"
        waitFrame = false
        openClock.stop()
        Windows.restore(screenName, "launcher", true)
        startClose()
    }
    onPhaseChanged: {
        if (Shell.debug) console.warn("ATOM atom stage", screenName, "phase", phase, Date.now() % 100000)
        if (Shell.debug && phase === "open" && !finder) {      // where the top's buttons are (the nested tests click them: look-launcher.sh)
            const at = b => { const q = b.mapToItem(null, b.width / 2, b.height / 2); return Math.round(screenObj.virtualX + q.x) + " " + Math.round(screenObj.virtualY + topGap + q.y) }
            console.warn("ATOM home tabs at 0 0 search at", at(topBar.searchButton), "theme at", at(topBar.themeButton), "power at", at(topBar.powerButton))
            const capR = Math.round(cap.measureRight())
            const atomL = Math.round(atomAt.x - atomRadius)
            console.warn("ATOM atom layout", Math.round(width) + "x" + Math.round(height), "unit", unit.toFixed(3),
                         "cap", Math.round(cap.x) + ".." + Math.round(cap.x + cap.width), "painted", capR,
                         "atom", atomL + ".." + Math.round(atomAt.x + atomRadius), "gap", atomL - capR)
        }
        if (Shell.debug && phase === "open" && finder) console.warn("ATOM atom finder open")
        if (phase === "open") {
            perfReport("opening")
            if (!launcher.runnerModel) launcher.ensureRunner()
            if (dataWanted) {
                dataWanted = false
                const nowMs = Date.now()
                if (nowMs - Shell.lastLauncherDataAt > 60000) {
                    Shell.lastLauncherDataAt = nowMs
                    sh.connectSource('python3 "$HOME/.config/plasma-rice/rice.py" launcher-data #data')
                }
            }
        }
        if (phase === "closed") perfReport("closing")
        if (phase === "opening" || phase === "closing") { perfT = []; perfG = [] }
        if (phase === "opening") { shownAt = Date.now(); coldOpen = idle || Windows.isFullscreen(screenName) }
        if (phase === "closed") restTimer.restart()
        else { restTimer.stop(); idle = false }
    }
    // its video memory goes back while a fullscreen window is up or after 10 minutes closed (as the simplified's)
    property bool idle: false
    readonly property bool shouldPrewarm: Shell.bar ? Shell.bar.screen === stage.screenName : stage.launcher.screenIdx === 0
    Timer { id: restTimer; interval: 10 * 60 * 1000; onTriggered: stage.idle = true }
    WindowRest { window: stage; resting: stage.phase === "closed" && (stage.idle || Windows.isFullscreen(stage.screenName)) }
    property bool coldOpen: false
    property double shownAt: 0
    property bool waitFrame: false
    // a probe for the choreography's smoothness: with ~/.cache/rice/perf present (or under Shell.debug), each opening
    // and closing logs its frames: "ATOM perf opening: N frames, mean, worst, over 10 ms"
    property bool perfOn: false
    property var perfT: []
    property var perfG: []                  // the GUI thread's heartbeat (2 ms timer): its gaps are stalls
    Timer { interval: 2; repeat: true; running: (stage.perfOn || Shell.debug) && (stage.phase === "opening" || stage.phase === "closing"); onTriggered: stage.perfG.push(Date.now()) }
    Component.onCompleted: {
        const x = new XMLHttpRequest()
        try { x.open("GET", StandardPaths.writableLocation(StandardPaths.GenericCacheLocation) + "/rice/perf", false); x.send(); perfOn = x.responseText.length > 0 } catch (e) { perfOn = false }
        if (wanted && phase === "closed") Qt.callLater(begin)
    }
    // Silently pre-warm the stay-mapped transparent surface & Home page after login settles so even the
    // very first open takes ~4 ms (skipped if a game/fullscreen window is active).
    Timer {
        id: warmTimer
        interval: 350
        running: stage.shouldPrewarm && !stage.warmed && stage.phase === "closed" && !!stage.screenObj && !Windows.isFullscreen(stage.screenName) && !stage.idle
        onTriggered: {
            if (stage.phase === "closed" && !Windows.isFullscreen(stage.screenName) && !stage.idle) {
                stage.pageAsked = Date.now()
                stage.homeMade = true
                stage.warmed = true
                stage.priming = true
                primeTimer.restart()
                restTimer.restart()
                stage.requestUpdate()
            }
        }
    }
    Timer {
        id: primeTimer
        interval: 250
        onTriggered: { stage.priming = false; if (stage.phase === "closed") stage.requestUpdate() }
    }
    function perfReport(what) {
        const t = perfT; perfT = []
        const g = perfG; perfG = []
        const stalls = g.slice(1).map((v, i) => v - g[i]).filter(v => v > 8)
        if (!(perfOn || Shell.debug) || t.length < 3) return
        const d = t.slice(1).map((v, i) => v - t[i]), worst = Math.max(...d)
        console.warn("ATOM perf", what, screenName + ":", d.length, "frames, mean", (d.reduce((a, b) => a + b, 0) / d.length).toFixed(1), "ms, worst", worst, "ms, over 10 ms:", d.filter(v => v > 10).length, "| GUI stalls > 8 ms:", stalls.join(" "), "|", d.join(" "))
    }
    onFrameSwapped: {
        if ((perfOn || Shell.debug) && (phase === "opening" || phase === "closing")) perfT.push(Date.now())
        if (waitFrame) frameOne()
    }
    function frameOne() {
        waitFrame = false
        const took = Date.now() - shownAt
        if (Shell.debug || perfOn || took >= 50) console.warn("ATOM atom stage first frame", screenName, took, "ms", coldOpen ? "(rested)" : "")
        if (launcher.clearDesk && !finder) Windows.clear(screenName)
        if (!powerOver) { requestActivate(); if (finder && finderLoader.item) finderLoader.item.focusInput(); else keys.forceActiveFocus() }
        startOpen()
    }
    Connections {
        target: Shell
        enabled: stage.wanted && !stage.powerOver && stage.phase !== "closed"
        function onRefocus() {
            Qt.callLater(() => {
                if (stage.wanted && !stage.powerOver && stage.phase !== "closed") {
                    stage.requestActivate()
                    if (stage.finder && finderLoader.item) finderLoader.item.focusInput()
                    else keys.forceActiveFocus()
                }
            })
        }
    }

    // ------------------------------------------------------------------ the choreography (one clock per move)
    // opening: the backdrop comes (and the scene pulls a little out of focus), the top and the caption come in, the
    // atom assembles (atomT 0..1: its electrons spiral out of the core); closing fades it all, a little closer
    property real bgO: 0
    property real pullT: 0
    property real topO: 0
    property real capO: 0
    property real atomT: 0
    property real planeO: 0
    property real planeS: 1
    property real finderO: 0
    property real openT: 0
    property real closeT: 0
    property var closeFrom: ({})
    NumberAnimation { id: openClock; target: stage; property: "openT"; from: 0; to: stage.openDur; duration: stage.openDur
                      onFinished: { stage.applyOpen(1e9); stage.phase = "open" } }
    NumberAnimation { id: closeClock; target: stage; property: "closeT"; from: 0; to: stage.closeDur; duration: stage.closeDur; onFinished: stage.closed() }
    onOpenTChanged: if (phase === "opening") applyOpen(openT)
    onCloseTChanged: if (phase === "closing") applyClose(closeT)
    function startOpen() { applyOpen(0); openClock.restart() }
    function applyOpen(t) {
        const D = openDur, home = finder ? 0 : 1
        bgO = home * M.track(t, 0, D * (carried ? 0.55 : 0.42), M.enter)
        pullT = home * M.track(t, 0, D * (carried ? 0.75 : 0.65), M.enter)
        planeO = home * M.track(t, 0, D * (carried ? 0.55 : 0.45), M.enter)
        planeS = 1
        topO = home * M.track(t, D * (carried ? 0 : 0.05), D * (carried ? 0.6 : 0.45), M.enter)
        capO = home * M.track(t, D * (carried ? 0.05 : 0.08), D * (carried ? 0.7 : 0.55), M.enter)
        atomT = home * (carried ? M.lerp(0.45, 1, M.track(t, 0, D, M.enter)) : M.track(t, 0, D, M.enter))
        finderO = finder ? M.track(t, 0, D * 0.75, M.enter) : 0
    }
    function startClose() { closeFrom = { plane: planeO, bg: bgO, pull: pullT, finder: finderO }; applyClose(0); closeClock.restart() }
    function applyClose(t) {
        const D = closeDur, f = closeFrom
        planeO = (f.plane ?? 1) * (1 - M.track(t, 0, D * 0.55, M.exit))
        planeS = M.lerp(1, 1.035, M.track(t, 0, D * 0.55, M.exit))
        bgO = (f.bg ?? 1) * (1 - M.track(t, D * 0.12, D * 0.88, M.move))
        pullT = (f.pull ?? 1) * (1 - M.track(t, D * 0.12, D * 0.88, M.move))
        finderO = (f.finder ?? 0) * (1 - M.track(t, 0, D * 0.75, M.exit))
    }
    function closed() {
        phase = "closed"
        carried = false
        transferring = false
        coverAnim.stop(); coverP = 0
        searching = false
        if (finderLoader.item) finderLoader.item.releaseFocus()
        if (!wanted) { finder = false; finderO = 0; page = "home"; pageBefore = "home"; zone = "page"; managerAt = "" }
        // bare desktop (no restored window took focus): briefly unmap/remap so KWin releases keyboard focus
        // and notifies rice_islands to bring the bar's islands back
        if (stage.active && !wanted) handBack()
    }

    // ------------------------------------------------------------------ following the pointer (as the simplified's)
    // Shell.bar.pointer is KWin's live cursor screen (never bounces on window restore), so it skips the
    // 400 ms bounce guard and uses a 35 ms coalescing timer: rapid sweeps across monitors never drop switches
    // and never jitter on a 1 px monitor border.
    property string pointerAt: ""
    property string pendingScreen: ""
    property string pendingBefore: ""
    readonly property bool following: stage.wanted && !stage.powerOver && (stage.phase === "opening" || stage.phase === "open")
    onFollowingChanged: if (following && Shell.bar) pointerSeen(Shell.bar.pointer || "", true)
    Connections { target: Shell; enabled: stage.following; function onBarChanged() { if (Shell.bar) stage.pointerSeen(Shell.bar.pointer || "", true) } }
    Timer { interval: 150; repeat: true; running: stage.following && !Shell.bar; triggeredOnStart: true; onTriggered: stage.askPointer() }
    Timer { id: followTimer; interval: 35; onTriggered: stage.commitFollow() }
    function askPointer() {
        const reply = DBus.SessionBus.asyncCall({ service: "org.kde.KWin", path: "/KWin", iface: "org.kde.KWin", member: "activeOutputName", arguments: [] })
        reply.finished.connect(() => {
            const v = reply.isError ? "" : reply.value
            reply.destroy()
            stage.pointerSeen(String((v && typeof v === "object" && "value" in v) ? v.value : (v ?? "")), false)
        })
    }
    function pointerSeen(name, fromKWin) {
        if (!name || !wanted || phase === "closing") return
        const before = pointerAt
        pointerAt = name
        if (name === screenName) { pendingScreen = ""; pendingBefore = ""; followTimer.stop(); return }
        if (!before || name === before) return
        if (!fromKWin) {
            // fallback only: KWin's activeOutputName follows the active window and can bounce briefly on restore
            if (Date.now() - shownAt < 400) { pointerAt = before; return }
            pendingScreen = name; pendingBefore = before
            commitFollow()
            return
        }
        if (!pendingBefore) pendingBefore = before
        pendingScreen = name
        followTimer.restart()
    }
    function commitFollow() {
        const name = pendingScreen, before = pendingBefore
        pendingScreen = ""; pendingBefore = ""
        if (!name || name === screenName || !wanted || phase === "closing" || powerOver) return
        const there = Shell.island("launcher", name)
        if (Shell.debug) console.warn("ATOM stage pointer moved from", before, "to", name, there ? "(following)" : "(no launcher there)")
        if (!there) return
        Shell.open("launcher", name, there, { query: launcher.query, searchOnly: finder, carry: carryState() })
    }
    // what follows the launcher to another screen (the user, 2026-11-23: moving to another monitor brought it back to
    // Home): the page, the one the Theme page returns to, the search, the page's own focus (pageApi.save/restore)
    function carryState() {
        return { page: page, pageBefore: pageBefore, searching: searching,
                 focus: pageApi && pageApi.save ? pageApi.save() : null }
    }
    // Glimpse's strip (the top band) is never covered: the stage starts under it
    readonly property var strip: Shell.island("strip", screenName)
    readonly property real topGap: strip && screenObj ? Math.max(0, Math.round(strip.y + strip.height - screenObj.virtualY)) : 0

    // ------------------------------------------------------------------ the data (shared HomeModel on Shell.launcherHost)
    readonly property var emptyHome: ({ pages: [], byCat: ({}), rev: 0 })
    readonly property var home: stage.launcher.homeModel || emptyHome
    property string page: "home"                // home | games | apps | theme | manager (Atom Manager)
    readonly property var tabs: ["home", "apps", "games"]
    property string pageBefore: "home"
    // a page (or the search) comes in as the launcher does: its rings spiral out of the core (one short clock)
    property double pageAsked: 0
    property bool homeMade: false
    property bool appsMade: false
    property bool gamesMade: false
    property bool searchMade: false
    function ensurePageMade(force) {
        if (!force && phase === "closed") return
        if (searching) { searchMade = true; return }
        if (page === "home") homeMade = true
        else if (page === "apps") appsMade = true
        else if (page === "games") gamesMade = true
    }
    NumberAnimation { id: pageClock; target: stage; property: "atomT"; from: 0; to: 1; duration: Tokens.ms(400); easing.type: Easing.BezierSpline; easing.bezierCurve: Tokens.calmIn }
    function pageIn() { pageAsked = Date.now(); ensurePageMade(); if (phase === "open") pageClock.restart() }
    onSearchingChanged: pageIn()
    onPageChanged: ensurePageMade()
    function pageLoaded(name) { if (Shell.debug) console.warn("ATOM atom page made", name, Date.now() - pageAsked, "ms") }
    function setPage(p) {
        if (p === page) return
        pageIn()
        if (p === "theme" || p === "manager") pageBefore = page === "theme" || page === "manager" ? pageBefore : page
        page = p
        if (Shell.debug) console.warn("ATOM atom page", p)
    }
    function stepPage(dd) {
        if (page === "theme" || page === "manager") { setPage(pageBefore); return }
        const i = tabs.indexOf(page)
        setPage(tabs[(i + dd + tabs.length) % tabs.length])
    }
    function toggleTheme() { setPage(page === "theme" ? pageBefore : "theme") }
    // Atom Manager (the gear at the bottom right, F1, the pad's View): at a section ("updates" from the banner)
    property string managerAt: ""
    function toggleManager(sec) {
        if (page === "manager") { if (sec && pageApi && pageApi.openSection) pageApi.openSection(sec); else setPage(pageBefore); return }
        if (searching) closeSearch()
        managerAt = sec || ""
        zone = "page"
        setPage("manager")
    }
    function takeKeys() { keys.forceActiveFocus() }         // (an editor on the Theme page closed)
    // Meta+Shift+W & Atom Settings doors: Theme page or Atom Manager at a specific section
    Connections {
        target: stage.launcher
        enabled: stage.wanted
        function onThemeAskChanged() {
            if (stage.page !== "theme") stage.setPage("theme")
            else if (stage.pageApi && stage.pageApi.openSection) stage.pageApi.openSection(stage.launcher.themeRow)
        }
        function onManagerAskChanged() {
            const sec = stage.launcher.managerSec || "updates"
            if (stage.page !== "manager") stage.toggleManager(sec)
            else if (stage.pageApi && stage.pageApi.openSection) stage.pageApi.openSection(sec)
        }
    }
    function openPowerHere() {          // (the shell keeps the launcher under the power page opened from it)
        const b = topBar.powerButton, q = b.mapToItem(null, 0, 0)
        launcher.openPower({ x: (screenObj ? screenObj.virtualX : 0) + q.x, y: (screenObj ? screenObj.virtualY : 0) + topGap + q.y, width: b.width, height: b.height })
    }
    property date now: new Date()
    Timer { interval: 1000 * (60 - new Date().getSeconds()); running: stage.phase !== "closed"; repeat: true; onTriggered: { stage.now = new Date(); interval = 60000 } }

    // what the page has in focus (the pages report it): the caption, the core and the scene's light follow it
    property var focusItem: null                // { hero }: a game's art for the scene
    property var caption: ({ where: [], name: "" })
    property color focusTint: look.primary      // the focus's colour (the page reads it off its icon)
    // the page in view: what A, X and the caption's tools do, the hints, which caption button the keys are on (-1: none)
    property var pageApi: null              // { act(i), tool(i), wheel(dy, at): at = the pointer, in the page }
    property var hints: ({ pad: [], keys: [] })
    property int capFocus: -1
    function act(i) { if (pageApi && pageApi.act) pageApi.act(i) }
    function tool(i) { if (pageApi && pageApi.tool) pageApi.tool(i) }
    function launch(it) {
        if (!it || !it.model) return
        it.model.trigger(it.row, "", null)
        launcher.close()
    }

    // ------------------------------------------------------------------ search (KRunner, through the launcher's runner)
    property bool searching: false
    property bool finderMade: false
    readonly property var finderShapes: {
        const f = finderLoader.item
        if (!f || !f.plate || !f.plate.visible || stage.finderO < 0.35) return []
        f.plate.x; f.plate.y; f.plate.width; f.plate.height
        const p = f.plate.mapToItem(null, 0, 0)
        return [{ x: p.x, y: p.y, width: f.plate.width, height: f.plate.height, radius: f.plate.radius }]
    }
    function openSearch(text) {
        if (finder) {
            finderMade = true
            launcher.query = text || ""
            if (finderLoader.item) finderLoader.item.setQuery(text || "")
            return
        }
        searching = true
        launcher.query = text || ""
    }
    function closeSearch() {
        if (finder) { launcher.close(); return }
        searching = false
        launcher.query = ""
    }

    // fresh every time it opens (Home, nothing searched), unless it follows the pointer from another screen
    function prepareOpen() {
        pageAsked = Date.now()
        if (finder) {
            finderMade = true
            searching = false
            return
        }
        const carry = Shell.args && Shell.args.carry && !finder ? Shell.args.carry : null
        searching = false
        page = carry ? carry.page || "home" : "home"
        pageBefore = carry ? carry.pageBefore || "home" : "home"
        ensurePageMade(true)
    }
    onOpened: {
        if (finder) {
            launcher.ensureRunner()
            const q = (Shell.args && Shell.args.query) || ""
            launcher.query = q
            dataWanted = false
            Qt.callLater(() => { if (finderLoader.item) finderLoader.item.setQuery(q) })
            return
        }
        const carry = Shell.args && Shell.args.carry && !finder ? Shell.args.carry : null
        if (carry && Shell.debug) console.warn("ATOM stage carried page", carry.page)
        if (carry && carry.focus) { const f = carry.focus; Qt.callLater(() => { if (stage.pageApi && stage.pageApi.restore) stage.pageApi.restore(f) }) }
        if (!carry || !carry.searching) launcher.query = ""
        now = new Date()
        Qt.callLater(() => keys.forceActiveFocus())
        dataWanted = !finder && !carry       // (fetched once it has opened, throttled: never fork mid-animation or on screen carry)
        if ((Shell.args && Shell.args.query) || (carry && carry.searching)) Qt.callLater(() => stage.openSearch(Shell.args.query || ""))
    }
    property bool dataWanted: false
    RiceShell { id: sh; onNewData: (source, data) => { disconnectSource(source); if (source.indexOf("#scan") >= 0) stage.say("Library up to date") } }
    function shell(cmd) { sh.connectSource(cmd) }          // (fixed commands only: each one is its own source name)
    // a short line of news over the hints (scan done, ...)
    property string news: ""
    function say(t) { news = t; newsTimer.restart() }
    Timer { id: newsTimer; interval: 2200; onTriggered: stage.news = "" }

    // ------------------------------------------------------------------ the scene
    Scene { id: scene; anchors.fill: parent; stage: atomStage; visible: stage.phase !== "closed" || stage.priming }

    // ------------------------------------------------------------------ the content
    FocusScope {
        id: keys
        anchors.fill: parent
        visible: !stage.finder && (stage.phase !== "closed" || stage.priming)
        focus: !stage.finder
        opacity: stage.priming && stage.phase === "closed" ? 0.0015 : stage.planeO * (1 - stage.coverP)
        scale: stage.planeS * M.lerp(1, 0.965, stage.coverP)
        Keys.onPressed: event => stage.onKey(event)

        MouseArea {     // bare space: a right click closes (a left one never does: a missed item mustn't)
            anchors.fill: parent
            acceptedButtons: Qt.LeftButton | Qt.RightButton
            onPressed: if (Shell.debug) console.warn("ATOM atom bare press")
            onClicked: mouse => { if (mouse.button === Qt.RightButton) stage.launcher.close() }
            onWheel: wheel => stage.wheeled(wheel.angleDelta.y || -wheel.pixelDelta.y, Qt.point(wheel.x, wheel.y))
        }
        // Core pages (Home, Apps, Games, Search) are built lazily on first visit and kept warm across tab
        // switches and closes (zero QML/scene rebuilds). Theme and Manager unload when hidden to free previews.
        Loader { anchors.fill: parent; active: stage.homeMade; visible: stage.page === "home" && !stage.searching; enabled: visible; sourceComponent: homePage; onLoaded: stage.pageLoaded("home") }
        Loader { anchors.fill: parent; active: stage.searchMade; visible: stage.searching; enabled: visible; sourceComponent: searchPage; onLoaded: stage.pageLoaded("search") }
        Loader { anchors.fill: parent; active: stage.appsMade; visible: stage.page === "apps" && !stage.searching; enabled: visible; sourceComponent: appsPage; onLoaded: stage.pageLoaded("apps") }
        Loader { anchors.fill: parent; active: stage.gamesMade; visible: stage.page === "games" && !stage.searching; enabled: visible; sourceComponent: gamesPage; onLoaded: stage.pageLoaded("games") }
        Loader { anchors.fill: parent; active: stage.page === "theme" && !stage.searching && stage.phase !== "closed"; sourceComponent: themePage; onLoaded: stage.pageLoaded("theme") }
        Loader { anchors.fill: parent; active: stage.page === "manager" && !stage.searching && stage.phase !== "closed"; sourceComponent: managerPage; onLoaded: stage.pageLoaded("manager") }
        // the wheel, over the page (the simplified's wheelLayer): a layer that takes only the wheel. Under the page, the
        // bare MouseArea above missed it more often than not (nested, 2026-11-22). Not on the Theme page: its grids
        // scroll themselves first (the bare MouseArea still hands it the rest)
        Item {
            anchors.fill: parent
            z: 50
            enabled: stage.page !== "theme" && stage.page !== "manager"
            WheelHandler {
                id: wheelAll
                acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad
                onWheel: ev => stage.wheeled(ev.angleDelta.y || -ev.pixelDelta.y, wheelAll.point.position)
            }
        }
        Text {      // news (a scan done...)
            x: stage.side; y: stage.height - stage.d(110)
            text: stage.news; color: stage.look.fg; opacity: stage.news ? 1 : 0
            Behavior on opacity { NumberAnimation { duration: Tokens.ms(240) } }
            font.family: Tokens.font.ui; font.weight: Font.DemiBold; font.pixelSize: stage.d(16)
        }
        TopBar { id: topBar; stage: atomStage }
        // (the Theme page and Atom Manager have their own header and footer: the shared pages)
        Caption { id: cap; stage: atomStage; content: stage.caption; opacity: stage.capO; visible: stage.page !== "theme" && stage.page !== "manager" }
        Hints { stage: atomStage; visible: stage.page !== "theme" && stage.page !== "manager" }
        ManagerButton {     // Atom Manager's gear, bottom right (the shared pages have their hints there)
            look: stage.look
            unit: Math.min(stage.unit, stage.layout.chromeScale * 0.836)
            x: stage.width - stage.side - width
            y: stage.height - height - stage.cd(28)
            visible: stage.page !== "theme" && stage.page !== "manager"
            opacity: stage.topO
            glyph: !stage.keysShown ? "" : stage.input === "pad" ? "⧉" : "F1"
            onOpen: sec => stage.toggleManager(sec)
        }
    }

    // Standalone KRunner floating finder (Alt+Space, Alt+F2, typing on desktop): over live windows, no launcher backdrop
    Loader {
        id: finderLoader
        anchors.fill: parent
        active: stage.finderMade
        visible: stage.finder && (stage.phase !== "closed" || stage.finderO > 0.001)
        enabled: stage.finder && stage.phase !== "closed"
        sourceComponent: finderComp
        onLoaded: if (stage.finder && stage.phase !== "closed") item.setQuery(stage.launcher.query)
    }
    Component { id: finderComp; Finder { stage: atomStage } }

    Component { id: homePage; HomePage { stage: atomStage } }
    Component { id: searchPage; SearchPage { stage: atomStage } }
    Component { id: appsPage; AppsPage { stage: atomStage } }
    Component { id: gamesPage; GamesPage { stage: atomStage } }
    Component { id: themePage; ThemePage { stage: atomStage } }
    Component {
        id: managerPage
        ManagerPage {
            id: mgr
            anchors.fill: parent
            launcher: stage.launcher
            rice: stage.rice
            look: stage.look
            screenName: stage.screenName
            unit: stage.unit
            topInset: stage.topBarBottom + stage.cd(24)
            wideFamily: stage.wideFamily
            veil: 0.42
            active: stage.zone !== "top"
            inputMode: stage.input
            opacity: stage.capO
            origin: Qt.point(stage.screenObj ? stage.screenObj.virtualX : 0, (stage.screenObj ? stage.screenObj.virtualY : 0) + stage.topGap)
            onLeave: stage.enterTop()
            onGiveKeys: stage.takeKeys()
            Component.onCompleted: {
                stage.pageApi = { key: e => mgr.key(e), wheel: dy => mgr.wheel(dy), openSection: s => mgr.openSection(s),
                                  save: () => ({ section: mgr.section }), restore: f => { if (f.section) mgr.setSection(f.section, true) },
                                  enter: () => mgr.setSection(mgr.section, true) }
                stage.hints = { pad: [], keys: [] }
                stage.caption = { where: [], name: "" }
                const sec = stage.managerAt
                stage.managerAt = ""
                Qt.callLater(() => mgr.openSection(sec || "updates"))
            }
        }
    }

    // ------------------------------------------------------------------ the input in use: its hints only
    // "pointer" (nothing shown: the user, 2026-11-23), "keys" or "pad". A real pointer move makes it the pointer
    // (content sliding under a still one doesn't move it here: this layer never moves); a key or a pad's button the
    // keys or the pad.
    property string input: "keys"
    onInputChanged: { if (input === "pointer") zone = "page"; if (Shell.debug) console.warn("ATOM atom input", input) }
    property bool pointerKnown: false
    property point pointerLast: Qt.point(0, 0)
    HoverHandler {
        target: null
        enabled: stage.phase !== "closed"
        onPointChanged: {
            const p = point.position
            if (stage.pointerKnown && Math.abs(p.x - stage.pointerLast.x) + Math.abs(p.y - stage.pointerLast.y) > 1 && stage.phase !== "closed")
                stage.input = "pointer"
            stage.pointerKnown = true
            stage.pointerLast = p
        }
    }
    readonly property bool keysShown: input !== "pointer"

    // ------------------------------------------------------------------ the top bar, for the keys and the pad
    // (the user, 2026-11-23: Theme and power couldn't be reached without the pointer). The pad's Menu (≡) or F10
    // from anywhere, Up from the top of a grid, or up past the Theme page's top; Left/Right walk it, A/Enter picks,
    // Down or B goes back to the page.
    property string zone: "page"                // page | top
    property int topAt: 0
    readonly property var topItems: ["jewel", "home", "apps", "games", "search", "theme", "power"].concat(launcher.unplugged || launcher.saverOn ? ["saver"] : [])
    readonly property string topKeyed: zone === "top" && keysShown ? topItems[topAt] || "" : ""
    function enterTop(at) {
        zone = "top"
        const i = topItems.indexOf(at || (page === "theme" ? "theme" : page))
        topAt = i >= 0 ? i : 0
        if (Shell.debug) console.warn("ATOM atom top", topItems[topAt])
    }
    function leaveTop() {
        zone = "page"
        if ((page === "theme" || page === "manager") && pageApi && pageApi.enter) pageApi.enter()
        if (Shell.debug) console.warn("ATOM atom top left")
    }
    function topKey(k) {
        if (k === Qt.Key_Left || k === Qt.Key_Right) {
            topAt = Math.max(0, Math.min(topItems.length - 1, topAt + (k === Qt.Key_Right ? 1 : -1)))
            if (Shell.debug) console.warn("ATOM atom top", topItems[topAt])
            return true
        }
        if (k === Qt.Key_Down || k === Qt.Key_Escape) { leaveTop(); return true }
        if (k === Qt.Key_Return || k === Qt.Key_Enter || k === Qt.Key_Space) { topPick(topItems[topAt]); return true }
        return k === Qt.Key_Up
    }
    function topPick(id) {
        if (Shell.debug) console.warn("ATOM atom top pick", id)
        if (id === "jewel") { if (page !== "home") setPage("home"); else launcher.close(); return }
        if (id === "home" || id === "apps" || id === "games") { setPage(id); return }
        if (id === "search") { zone = "page"; openSearch(""); return }
        if (id === "theme") { toggleTheme(); if (page === "theme") zone = "page"; return }
        if (id === "power") { openPowerHere(); return }
        if (id === "saver" && !launcher.saverBusy) launcher.setSaver(!launcher.saverShown)
    }

    // ------------------------------------------------------------------ keys (a pad's arrive as keys too)
    signal pageKey(var event)           // the page in view handles what's left
    function wheeled(dy, at) { if (Shell.debug) console.warn("ATOM atom stage wheel", dy, Math.round(at.x), Math.round(at.y)); if (pageApi && pageApi.wheel) pageApi.wheel(dy, at) }
    function onKey(event) {
        if (powerOver) { event.accepted = true; return }
        if (!Gamepad.sending) Gamepad.inUse = false
        input = Gamepad.sending ? "pad" : "keys"
        const k = event.key
        if (k === Qt.Key_F10 && !searching) { zone === "top" ? leaveTop() : enterTop(); event.accepted = true; return }
        if (k === Qt.Key_F1) { toggleManager(""); event.accepted = true; return }
        if (zone === "top") {
            if (k === Qt.Key_Tab || k === Qt.Key_Backtab) { stepPage(k === Qt.Key_Tab ? 1 : -1); enterTop(); event.accepted = true; return }
            if (topKey(k)) { event.accepted = true; return }
        }
        // the Theme page first (it walks its own parts; B/Esc it doesn't take leaves it)
        if ((page === "theme" || page === "manager") && !searching && pageApi && pageApi.key && pageApi.key(event)) { event.accepted = true; return }
        if (k === Qt.Key_Escape) { if (searching) closeSearch(); else if (page === "theme" || page === "manager") setPage(pageBefore); else launcher.close(); event.accepted = true; return }
        if (searching) {        // the query takes letters, spaces and Backspace; the arrows and Enter go to the results
            if (k === Qt.Key_Backspace) { launcher.query = launcher.query.slice(0, -1); event.accepted = true; return }
            if (event.text && event.text.length && event.text >= " " && !(event.modifiers & (Qt.ControlModifier | Qt.AltModifier | Qt.MetaModifier))) {
                launcher.query += event.text; event.accepted = true; return }
        }
        if (k === Qt.Key_Tab) { stepPage(1); event.accepted = true; return }
        if (k === Qt.Key_Backtab) { stepPage(-1); event.accepted = true; return }
        pageKey(event)
        if (event.accepted) return
        if (k === Qt.Key_Up && !searching) { enterTop(); event.accepted = true; return }    // (up past a page's top)
        if (event.text && event.text.trim() && !(event.modifiers & (Qt.ControlModifier | Qt.AltModifier | Qt.MetaModifier))) {
            openSearch(event.text === "/" ? "" : event.text)
            event.accepted = true
        }
    }
    Connections {       // the pad's Y: the Theme page; its Menu (≡): the top bar
        target: Gamepad
        enabled: stage.wanted && stage.phase === "open" && !stage.finder
        function onButton(name) {
            stage.input = "pad"
            if (name === "start" && !stage.powerOver) { stage.zone === "top" ? stage.leaveTop() : stage.enterTop(); return }
            if (name === "select" && !stage.powerOver) { stage.toggleManager(""); return }        // (View: Atom Manager)
            if (name !== "north" || stage.searching) return
            if (stage.page === "theme" && stage.pageApi && stage.pageApi.north && stage.pageApi.north()) return     // (the Theme page's Y: shuffle)
            stage.toggleTheme()
        }
    }
}
