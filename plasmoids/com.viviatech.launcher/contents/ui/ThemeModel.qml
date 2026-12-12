import QtQuick
import Atom
import Rice

// The Theme page's data and actions (look-free: ThemeStudio draws it, in every launcher style): what `rice.py page`
// says (the collection, the screens, the saved looks, the moods, the size settings) and `rgb.py status` (the
// keyboards), as rows of items by id (looks, walls, colours, lsize, lstyle, backdrop, selector, top, tsize, bar, kb-<id>), and
// the commands that change them (rice.py <image> / preset load / theme set / ui set, rgb.py set). Applying re-themes
// the desktop, and the launcher with it: its palette follows. Under the nested tests (Shell.debug) nothing is run:
// "ATOM theme run <args>" says what would have been.
// Items: { kind: look | save | wall | colours-auto | mood | accent | backdrop | selector | barstyle | launcherstyle | kb | lsize |
// top | tsize, key, name, current, desc, ... }; the three sizes carry { slider: true, v, min, max, step, def } (slide(it, v)).
// `target` is the screen being edited (or "all"): wallpapers and colours go to it, and the colours shown are its own.
// Live edits (an accent's colour, the intensity, a slider, a keyboard's brightness) queue: one command runs at a time
// and only the latest value waits behind it.
Item {
    id: tm
    visible: false
    required property var launcher
    required property RicePalette rice
    required property string screenName     // the launcher's screen: the one edited unless "all"
    property var page: null                 // rice.py page
    property var lights: null               // rgb.py status
    property string target: screenName      // an output name, or "all"
    property string busy: ""                // the key of what's being applied ("" = nothing)
    property string status: ""              // what the last command said when it failed
    property var rows: []
    property int rev: 0
    property string pageRaw: ""
    property string lightsRaw: ""
    property var liveQueue: ({})            // per-key waiting live edits: key -> { key, argv, opts }
    readonly property bool hasLive: Object.keys(liveQueue).length > 0
    property var activeDraftKeys: []
    property bool activeNoReload: false
    property var draft: ({})                // values shown while they're on their way: { "accent:primary": "#hex", intensity, "kb:<id>:<key>" }
    // Dedicated reactive slider values so sliding never forces tm.build() to recreate GPU-shader card Repeaters
    readonly property real lsizeValue: draft["slider:lsize"] !== undefined ? Number(draft["slider:lsize"]) : launcher.homeSize
    readonly property real topSizeValue: draft["slider:top"] !== undefined ? Number(draft["slider:top"]) : ((page && page.top && page.top.size) ? Number(page.top.size) : 1.05)
    readonly property real tsizeValue: {
        const ui = (page && page.ui) || {}
        const uiScr = (ui.screens || []).find(s => s.name === screenName) || (ui.screens || [])[0] || null
        const ownRaw = draft["ui:own"] !== undefined ? draft["ui:own"] : (uiScr ? uiScr.own : null)
        const ownOn = ownRaw !== null && ownRaw !== undefined && Number(ownRaw) > 0
        return draft["slider:tsize"] !== undefined ? Number(draft["slider:tsize"]) : (ownOn ? Number(ownRaw) : (ui.size || 1))
    }

    readonly property var screens: page ? page.screens : []
    readonly property var modules: page && page.modules ? page.modules : []
    readonly property string modulesDir: page && page.modulesDir ? page.modulesDir : ""
    readonly property var missingBarModules: page && page.missingBarModules ? page.missingBarModules : []
    readonly property var targets: target === "all" ? screens : screens.filter(s => s.name === target)
    readonly property string targetLabel: target === "all" ? "every screen" : "the " + ((screens.find(s => s.name === target) || {}).label || target)

    RiceShell {
        id: sh
        onNewData: (source, data) => {
            const out = data["stdout"] ?? ""
            const kind = (source.match(/#(\w+)(?: \d+)?$/) || [])[1]
            // the same answer as last time changes nothing (the stage asks on every opening)
            if (kind === "tpage") {
                if (out && out !== tm.pageRaw) {
                    try {
                        tm.page = JSON.parse(out)
                        tm.pageRaw = out
                        const scrs = (tm.page && tm.page.screens) || []
                        if (tm.target !== "all" && scrs.length && !scrs.some(s => s.name === tm.target)) {
                            const fallback = scrs.find(s => s.name === tm.screenName) || scrs.find(s => s.main) || scrs[0]
                            if (fallback) tm.target = fallback.name
                        }
                        tm.build()
                    } catch (e) { }
                }
            }
            else if (kind === "tlights") { if (out && out !== tm.lightsRaw) try { tm.lights = JSON.parse(out); tm.lightsRaw = out; tm.build() } catch (e) { } }
            else if (kind === "tapply") {
                const code = data["exit code"] ?? 0
                const failedKeys = tm.activeDraftKeys
                const skipReload = tm.activeNoReload
                tm.activeDraftKeys = []
                tm.activeNoReload = false
                tm.status = code !== 0 ? String(data["stderr"] ?? "").trim().split("\n").pop() : ""
                if (code !== 0 && failedKeys.length) {
                    const d = Object.assign({}, tm.draft)
                    for (const dk of failedKeys) delete d[dk]
                    tm.draft = d
                    tm.build()
                }
                tm.busy = ""
                const nextKeys = Object.keys(tm.liveQueue)
                if (nextKeys.length) {
                    const nk = nextKeys[0]
                    const next = tm.liveQueue[nk]
                    const q = Object.assign({}, tm.liveQueue)
                    delete q[nk]
                    tm.liveQueue = q
                    tm.run(next.key, next.argv, next.opts)
                } else if (!skipReload) {
                    tm.reload()
                }
            }
            disconnectSource(source)
        }
    }
    function reload() {
        sh.connectSource('python3 "$HOME/.config/plasma-rice/rice.py" page #tpage')
        sh.connectSource('python3 "$HOME/.config/plasma-rice/bin/rgb.py" status #tlights')
    }
    function riceCmd(args) { return ["python3", sh.home + "/.config/plasma-rice/rice.py"].concat(args) }
    function run(key, argv, opts) {
        if (busy) {
            if (key.startsWith("live:")) {
                const q = Object.assign({}, liveQueue)
                q[key] = { key: key, argv: argv, opts: opts || null }
                liveQueue = q
            }
            return
        }
        if (Shell.debug) { console.warn("ATOM theme run", argv.slice(1).join(" ")); return }   // the nested tests: never for real
        busy = key
        activeDraftKeys = (opts && opts.draftKeys) || []
        activeNoReload = !!(opts && opts.noReload)
        status = ""
        sh.exec("tapply", argv)
    }
    // what Enter (or the bright pill) does to an item
    function apply(it) {
        if (!it || busy) return
        if (it.kind === "wall") run(it.key, riceCmd([it.path, "--screen", target]))
        else if (it.kind === "look") run(it.key, riceCmd(["preset", "load", it.name]))
        else if (it.kind === "colours-auto") run(it.key, riceCmd(["theme", "reset", "--screen", target]))
        else if (it.kind === "mood") run(it.key, riceCmd(["theme", "set", "--screen", target, "--mood", it.mood]))
        else if (it.slider) slide(it, it.v)
        else if (it.kind === "backdrop") run(it.key, riceCmd(["backdrop", it.style]), { noReload: true })
        else if (it.kind === "selector") run(it.key, riceCmd(["selector", it.style]), { noReload: true })
        else if (it.kind === "kb") {
            const a = it.args
            const dks = []
            for (let i = 0; i + 1 < a.length; i += 2) {
                const dk = "kb:" + it.dev + ":" + a[i].slice(2)
                dks.push(dk)
                setDraft(dk, a[i + 1] === "true" ? true : a[i + 1] === "false" ? false : a[i + 1])
            }
            run(it.key, ["python3", sh.home + "/.config/plasma-rice/bin/rgb.py", "set", it.dev].concat(a), { draftKeys: dks })
        }
        else if (it.kind === "barstyle") run(it.key, riceCmd(["bar", "style", it.style]), { noReload: true })
        else if (it.kind === "launcherstyle") { if (!it.current) { run(it.key, riceCmd(["launcher", "style", it.style]), { noReload: true }); launcher.restyle(it.style) } }
    }

    // ------------------------------------------------------------------ live edits and the rows' tools
    function setDraft(k, v, rebuild) {
        const d = Object.assign({}, draft)
        d[k] = v
        draft = d
        if (rebuild !== false) build()
    }
    function dropDraft(k, v) { if (draft[k] !== undefined && Math.abs(draft[k] - v) < 0.001) { const d = Object.assign({}, draft); delete d[k]; draft = d } }
    // a size slider let go at v (on its steps): shown at once, applied in the background (the latest per key waits)
    function slide(it, v) {
        if (!it || !it.slider) return
        v = Math.round(Math.round(Math.max(it.min, Math.min(it.max, v)) / it.step) * it.step * 100) / 100
        const dk = "slider:" + it.key
        // Do not call build() here: sliders bind to reactive lsizeValue/topSizeValue/tsizeValue so card Repeaters stay alive
        setDraft(dk, v, false)
        const argv = it.key === "lsize" ? ["launcher", "size", String(v)]
                   : it.key === "top" ? ["top", "size", String(v)]
                   : it.own ? ["ui", "set", "--screen", it.screen || screenName, "--own", String(v)]
                   : ["ui", "set", "--size", String(v)]
        run("live:" + it.key, riceCmd(argv), { draftKeys: [dk], noReload: it.key === "lsize" })
    }
    function sizeText(v) { return Number(v).toFixed(2) + "×" }
    function setAccent(role, hex) {
        if (role.startsWith("kb:")) {       // a keyboard's own colour (the accent editor, reused)
            const id = role.slice(3)
            setDraft("kb:" + id + ":colour", hex); setDraft("kb:" + id + ":mode", "manual"); setDraft("kb:" + id + ":effect", "static"); setDraft("kb:" + id + ":on", true)
            run("live:kb", ["python3", sh.home + "/.config/plasma-rice/bin/rgb.py", "set", id, "--mode", "manual", "--effect", "static", "--colour", hex, "--on", "true"])
            return
        }
        setDraft("accent:" + role, hex)
        run("live:accent", riceCmd(["theme", "set", "--screen", target, "--" + role, hex]))
    }
    // the three accents back to the wallpaper's, in one go
    function resetAccents() {
        for (const r of ["primary", "secondary", "tertiary"]) setDraft("accent:" + r, undefined)
        run("live:accent", riceCmd(["theme", "set", "--screen", target, "--primary", "auto", "--secondary", "auto", "--tertiary", "auto"]))
    }
    function setIntensity(v) {
        v = Math.round(Math.max(0.3, Math.min(1.5, v)) * 10) / 10
        setDraft("intensity", v, false)
        run("live:intensity", riceCmd(["theme", "set", "--screen", target, "--intensity", String(v)]), { draftKeys: ["intensity"] })
    }
    // a keyboard: the screen it follows ("lead" = the theme's), its brightness, on or off
    function setFollow(id, to) {
        setDraft("kb:" + id + ":follow", to)
        run("live:follow:" + id, ["python3", sh.home + "/.config/plasma-rice/bin/rgb.py", "set", id, "--follow", to], { draftKeys: ["kb:" + id + ":follow"] })
    }
    function setKbBright(id, v) {
        v = Math.max(0, Math.min(100, Math.round(v)))
        setDraft("kb:" + id + ":brightness", v, false)
        run("live:kbright:" + id, ["python3", sh.home + "/.config/plasma-rice/bin/rgb.py", "set", id, "--brightness", String(v)], { draftKeys: ["kb:" + id + ":brightness"] })
    }
    function kbPower(id, on) {
        setDraft("kb:" + id + ":on", on)
        run("live:kbon:" + id, ["python3", sh.home + "/.config/plasma-rice/bin/rgb.py", "set", id, "--on", String(on)])
    }
    // Misc Modules: enable/disable and per-module config options
    function setModuleEnabled(id, on) {
        setDraft("mod:" + id + ":enabled", !!on)
        run("live:mod:" + id, riceCmd(["modules", on ? "enable" : "disable", id]))
    }
    function setModuleOption(id, key, val) {
        setDraft("mod:" + id + ":opt:" + key, val)
        run("live:mod:" + id + ":" + key, riceCmd(["modules", "set", id, key, String(val)]))
    }
    function modDraft(id) {
        const prefix = "mod:" + id + ":opt:"
        const cfg = {}
        for (const k in draft) if (k.startsWith(prefix)) cfg[k.slice(prefix.length)] = draft[k]
        return { enabled: draft["mod:" + id + ":enabled"], config: cfg }
    }
    function resetAccent(role) {
        if (role.startsWith("kb:")) {       // "Automatic": back to following its screen
            const id = role.slice(3)
            setDraft("kb:" + id + ":mode", "auto")
            run("live:kb", ["python3", sh.home + "/.config/plasma-rice/bin/rgb.py", "set", id, "--mode", "auto", "--on", "true"])
            return
        }
        setDraft("accent:" + role, undefined)
        run("live:accent", riceCmd(["theme", "set", "--screen", target, "--" + role, "auto"]))
    }
    readonly property real intensity: { const d = draft.intensity; if (d !== undefined) return d; const ov = here().overrides || {}; return ov.intensity !== undefined && ov.intensity !== "auto" ? Number(ov.intensity) : 1 }
    // the screen whose colours are shown: the one being edited (every screen: the launcher's own)
    function here() { const n = target === "all" ? screenName : target; return screens.find(s => s.name === n) || screens.find(s => s.name === screenName) || screens.find(s => s.main) || screens[0] || {} }
    // presets: names up to 10 characters (rice.py trims them the same way)
    function savePreset(name) { const n = String(name || "").trim().slice(0, 10); if (n) run("save", riceCmd(["preset", "save", n])) }
    function deletePreset(name) { run("delete:" + name, riceCmd(["preset", "delete", name])) }
    function suggestName() {
        const used = (page ? page.presets : []).map(p => p.name)
        const base = Qt.formatDate(new Date(), "MMM d").toLowerCase()
        let n = base, i = 2
        while (used.indexOf(n) >= 0) n = base + " " + i++
        return n.slice(0, 10)
    }
    // the page's buttons that aren't items: a random wallpaper, the folder, the taskbar's Automatic size, ...
    function tool(id) {
        if (id === "walls:random") run(id, riceCmd(["random", "--screen", target]))
        else if (id === "walls:folder") { if (page && page.dir) Qt.openUrlExternally("file://" + page.dir) }
        else if (id === "modules:folder") {
            const dir = modulesDir || (sh.home + "/.config/atom-plasma/modules")
            sh.connectSource('mkdir -p "' + dir + '" && xdg-open "' + dir + '" #moddir')
        }
        else if (id === "ui:auto") {        // the taskbar's size on each screen's standard size, or the same everywhere
            const ui = page && page.ui || {}
            const on = !(draft["ui:auto"] ?? !!ui.auto)
            setDraft("ui:auto", on)
            run("live:uiauto", riceCmd(["ui", "set", "--auto", String(on)]))
        }
        else if (id === "ui:own") {         // this screen keeps its own taskbar size, or follows the global slider
            const ui = page && page.ui || {}
            const sc = (ui.screens || []).find(s => s.name === screenName) || (ui.screens || [])[0]
            if (!sc) return
            const was = draft["ui:own"] !== undefined ? draft["ui:own"] : sc.own
            const on = !(was !== null && was !== undefined && Number(was) > 0)
            const v = on ? Math.round(Math.round(Math.max(0.8, Math.min(1.8, Number(sc.size || 1))) / 0.05) * 0.05 * 100) / 100 : null
            const d = Object.assign({}, draft)
            d["ui:own"] = v
            delete d["slider:tsize"]
            draft = d
            build()
            run("live:uiown", riceCmd(["ui", "set", "--screen", sc.name, "--own", on ? String(v) : "auto"]))
        }
    }
    // a fresh answer from rice.py / rgb.py replaces what was shown while on its way
    onPageRawChanged: if (!busy && !hasLive) {
        // Keep in-flight Prefs-watched lsize draft until onHomeSizeChanged drops it (avoids 60ms WatchedJson snap-back)
        const d = {}
        if (draft["slider:lsize"] !== undefined) d["slider:lsize"] = draft["slider:lsize"]
        draft = d
    }
    onLightsRawChanged: if (!busy && !hasLive) {       // the keyboards' answer replaces what was shown on its way
        const d = {}; for (const k in draft) if (!k.startsWith("kb:")) d[k] = draft[k]; draft = d
    }

    function screenLabel(name) { const sc = screens.find(x => x.name === name || x.id === name); return sc ? sc.label : name }
    function moodLabel() { const ov = here().overrides || {}; return ov.mood ? ov.mood[0].toUpperCase() + ov.mood.slice(1) : "Automatic colours" }
    function kbDraft(id) {
        const o = {}
        for (const k of ["on", "mode", "style", "effect", "follow", "brightness", "colour"]) if (draft["kb:" + id + ":" + k] !== undefined) o[k] = draft["kb:" + id + ":" + k]
        return o
    }
    readonly property var materialNames: ({
        solid: "Solid",
        satin: "Satin",
        aurora: "Aurora",
        matte: "Sanded glass",
        clear: "Blur",
        liquid: "Liquid glass",
        none: "Clear",
        noise: "Grain",
    })
    function barStyleName() { return materialNames[Prefs.barStyle] || "Solid" }
    readonly property var backdropNames: materialNames
    // ------------------------------------------------------------------ the rows
    function fileName(p) { return p ? String(p).split("/").pop() : "" }
    function build() {
        if (!page) return
        const out = []
        const here = tm.here()
        // themes: whole looks, every screen's wallpaper and hand-picked colours
        const looks = page.presets.map(p => ({
            kind: "look", key: "look:" + p.name, name: p.name, preset: p, current: !!p.current,
            layout: (p.layout || []).map(e => ({ x: e.x, y: e.y, w: e.w, h: e.h, main: e.main, thumb: e.thumb })),
            thumb: (p.thumbs && (p.thumbs[screenName] || Object.values(p.thumbs)[0])) || "",
            image: (() => { const pl = p.plan && p.plan[screenName]; const e = (p.layout || []).find(x => pl && x.id === pl.from) || (p.layout || []).find(x => x.main) || (p.layout || [])[0]; return e ? e.image || "" : "" })(),
            meta: [(p.layout || []).length + " screens", p.current ? "On screen now" : ""].filter(Boolean),
            desc: "Every screen's wallpaper and hand-picked colours, together. Screens it doesn't know mirror the main one.",
        }))
        looks.push({ kind: "save", key: "save", name: "Save this look", meta: [], desc: "Keep every screen's wallpaper and colours under a short name, to come back to in one step." })
        out.push({ id: "looks", title: "Saved looks", items: looks })
        // the collection
        const on = name => screens.filter(s => fileName(s.image) === name).map(s => s.label)
        const walls = page.walls.map((w, i) => ({
            kind: "wall", key: "wall:" + w.name, name: "", file: w.name, path: page.dir + "/" + w.name, thumb: w.thumb, n: i + 1,
            onScreens: on(w.name), current: targets.some(s => fileName(s.image) === w.name),
            meta: on(w.name).length ? ["On the " + on(w.name).join(" and ")] : [], desc: w.name,
        }))
        out.push({ id: "walls", title: "Wallpapers", items: walls })
        // colours: the wallpaper's own, a mood, or an accent of your own
        const ov = here.overrides || {}
        const mood = ov.mood || "auto"
        const colours = [{ kind: "colours-auto", key: "colours:auto", name: "Automatic", current: Object.keys(ov).length === 0,
                           meta: ["From the wallpaper"], desc: "The wallpaper's own colours: its mood and three accents, read when it's set." }]
        const moodWords = { neon: "Saturated accents that glow.", soft: "Pastel accents, gentle on the eyes.", light: "Light surfaces with deep accents.",
                            void: "Near black, one quiet accent.", graphite: "Neutral greys; colour only where it matters." }
        for (const m of page.moods || [])
            colours.push({ kind: "mood", key: "mood:" + m, mood: m, name: m[0].toUpperCase() + m.slice(1), current: mood === m,
                           meta: [mood === m ? "Hand-picked" : "A mood"], desc: moodWords[m] || "" })
        for (const r of ["primary", "secondary", "tertiary"])
            colours.push({ kind: "accent", key: "accent:" + r, role: r, name: r[0].toUpperCase() + r.slice(1), hex: draft["accent:" + r] || String(tm.rice[r]),
                           current: !!ov[r], meta: [ov[r] ? "Hand-picked" : "From the wallpaper"],
                           desc: "Pick your own to mismatch on purpose; a new wallpaper on that screen brings the automatic one back." })
        out.push({ id: "colours", title: "Colours", items: colours })
        // the sizes, each a slider in steps of 0.05 on each screen's standard size (how big a pixel looks from where
        // you sit): the launcher's, the top bar's, the taskbar's (ui: also the same size everywhere, "Automatic" off)
        const ui = page.ui || {}
        const Sl = (key, kind, name, v, def, desc, meta, defLabel) => ({
            kind: kind, key: key, slider: true, name: name, v: v,
            min: Math.min(0.6, Math.floor(v * 20) / 20),
            max: Math.max(2.0, Math.ceil(v * 20) / 20),
            step: 0.05, def: def, defLabel: defLabel || "Standard", current: false, meta: meta, desc: desc,
        })
        const lnow = draft["slider:lsize"] ?? launcher.homeSize
        out.push({ id: "lsize", title: "Launcher size", items: [
            Sl("lsize", "lsize", "Launcher size", lnow, 1.0, "This launcher and its pages on every screen, on each screen's standard size. The desktop keeps its own sizes.",
               [sizeText(lnow), "Each screen's standard size × this"]) ] })
        // which launcher this is (settings launcher.style): picking the other closes this one and opens it (main.qml restyle)
        const ls = Shell.styleOverride || Prefs.launcherStyle
        const L = (style, name, desc) => ({ kind: "launcherstyle", key: "lstyle:" + style, style: style, name: name, current: ls === style,
                                            meta: [ls === style ? "Now" : "Opens at once"], desc: desc })
        out.push({ id: "lstyle", title: "Launcher style", items: [
            L("simplified", "Simplified", "Rows of your apps and games under a big picture of the one in focus."),
            L("atom", "Atom's", "Your apps as an atom: rings round a glass core you turn, games as banners, your wallpapers as a colour wheel."),
        ] })
        // its backdrop (Atom Backdrop), the power page's too: they always wear the same one
        const bd = Prefs.backdropStyle
        const D = (style, desc) => ({ kind: "backdrop", key: "backdrop:" + style, style: style, name: backdropNames[style], current: bd === style,
                                      meta: [bd === style ? "Now" : "The launcher and the power page"], desc: desc })
        out.push({ id: "backdrop", title: "Backdrop", items: [
            D("solid", "Clean obsidian or sunlit alabaster tonal gradient matched to your screen's palette. Zero distraction."),
            D("satin", "Bead-blasted anodized solid with a soft directional sheen and fine tactile micro-grain."),
            D("aurora", "Velvety ambient silk mesh woven smoothly from your wallpaper's three palette accents."),
            D("matte", "Softly frosted wallpaper under fine sandblasted grain: warm, architectural, zero banding."),
            D("clear", "Clean real-time KWin blur of whatever sits behind, open windows included."),
            D("liquid", "Optical liquid glass with Snell's-law refraction, chromatic dispersion, and curved Fresnel highlights."),
            D("none", "Your sharp wallpaper as it is, with no blur or texture — just an adaptive readability veil."),
        ] })
        // the focus's highlight (Rice Selector: settings selector.style): the built-in styles, then the user's own
        const sn = Prefs.selectorStyle, sels = ((page.selector || {}).styles || [])
        out.push({ id: "selector", title: "Selector", items: sels.map(st => ({
            kind: "selector", key: "selector:" + st.id, style: st.id, name: st.name, current: sn === st.id, user: !st.builtin,
            meta: [sn === st.id ? "Now" : st.builtin ? "The launcher and Atom Settings" : "Yours"], desc: st.description || "" })) })
        // the top bar (Glimpse's band): its own size
        const tnow = draft["slider:top"] ?? ((page.top || {}).size || 1.05)
        out.push({ id: "top", title: "Top bar size", items: [
            Sl("top", "top", "Top bar size", tnow, 1.05, "The bar at the top of every screen: its strip and the window shelf it opens, on each screen's standard size.",
               [sizeText(tnow), "Each screen's standard size × this"], "Default") ] })
        // the taskbar: its size (its popups and the desk's clocks follow it), then its islands' glass
        // If this screen has its own size override (displays.<id>.size), the slider edits it directly
        // and the "This screen" toggle lets the user switch between per-screen and global sizing.
        const uiScr = (ui.screens || []).find(s => s.name === screenName) || (ui.screens || [])[0] || null
        const ownRaw = draft["ui:own"] !== undefined ? draft["ui:own"] : (uiScr ? uiScr.own : null)
        const ownOn = ownRaw !== null && ownRaw !== undefined && Number(ownRaw) > 0
        const ownLabel = uiScr ? uiScr.label : ""
        const auto = draft["ui:auto"] ?? !!ui.auto
        const bnow = draft["slider:tsize"] ?? (ownOn ? Number(ownRaw) : (ui.size || 1))
        const bDef = ownOn ? (uiScr && uiScr.standard ? uiScr.standard : 1.0) : 1.0
        const otherOwn = (ui.screens || []).filter(x => x.own && (!uiScr || x.name !== uiScr.name))
            .map(x => String(x.label) + " keeps its own " + sizeText(x.own))
        const tsizeItem = Object.assign(Sl("tsize", "tsize", "Taskbar size", bnow, bDef,
               ownOn ? ("This screen's own size (" + ownLabel + "). Turn off This screen to follow every screen.")
                     : (auto ? "The taskbar, its popups and the desk's clocks, on each screen's standard size."
                             : "The taskbar, its popups and the desk's clocks, this size on every screen.")
                       + (otherOwn.length ? " (" + otherOwn.join(", ") + ".)" : ""),
               [sizeText(bnow), ownOn ? (ownLabel + " only") : auto ? "Each screen's standard size × this" : "The same on every screen"],
               ownOn ? "Standard" : auto ? "Standard" : "1×"),
               { own: ownOn, screen: uiScr ? uiScr.name : screenName, screenLabel: ownLabel, otherOwn: otherOwn,
                 min: Math.min(0.8, Math.floor(bnow * 20) / 20), max: Math.max(1.8, Math.ceil(bnow * 20) / 20) })
        out.push({ id: "tsize", title: "Taskbar size", items: [tsizeItem],
            tools: [{ id: "ui:auto", kind: "toggle", icon: "auto_awesome", label: "Automatic", on: auto,
                      tip: auto ? "On: each screen at its standard size × this" : "Off: this size on every screen" },
                    { id: "ui:own", kind: "toggle", icon: "desktop_windows", label: "This screen", on: ownOn,
                      screenLabel: ownLabel,
                      tip: ownOn ? ("On: only the " + ownLabel + " uses this size") : ("Off: the " + ownLabel + " follows the global size") }] })
        // the taskbar's islands: their glass (rice.py bar style: Panel Colorizer looks, on every bar)
        const bs = Prefs.barStyle
        const B = (style, name, desc) => ({ kind: "barstyle", key: "bar:" + style, style: style, name: name, current: bs === style,
                                            meta: [bs === style ? "Now" : "Every bar"], desc: desc })
        out.push({ id: "bar", title: "Island style", items: [
            B("solid", "Solid", "Deep obsidian or alabaster glass notches with a subtle top sheen: clean and high contrast."),
            B("satin", "Satin", "Bead-blasted anodized solid islands with tactile micro-grain and crisp top edge highlight."),
            B("aurora", "Aurora", "Silky translucent palette mesh islands & popups tinted smoothly across your screen's accents."),
            B("matte", "Sanded glass", "Frosted wallpaper softly through fine sandblasted grain over live blur."),
            B("clear", "Blur", "Clean real-time blur of what's behind, lightly tinted, with no grain."),
            B("liquid", "Liquid glass", "Clear lens islands that bend the wallpaper at their rims, and popups in frosted liquid cards."),
            B("none", "Clear", "A sleek translucent tint straight over the sharp wallpaper with no blur."),
        ] })
        // keyboard lighting: one row per keyboard, each its own: which screen it follows (its colours come from that
        // screen's palette), how it shows them (styles), or its own effect and colour (manual), its brightness, on/off
        const kbs = tm.lights && tm.lights.devices ? tm.lights.devices : []
        for (const d of kbs) {
            const ds = Object.assign({}, d.settings || {}, kbDraft(d.id))
            const on = ds.on !== false, auto = ds.mode === "auto"
            const short = d.id === "laptop" ? "Laptop" : String(d.name || d.id).split(" ")[0]
            const follow = ds.follow || "lead"
            const fname = follow === "lead" ? "the theme's screen" : "the " + screenLabel(follow)
            const items = []
            const styleWords = { solid: ["Match screen", "The screen's accent, solid."], gradient: ["Gradient", "The screen's two accents across the keys."],
                                 breathe: ["Breathing", "The screen's accents, slowly brighter, then dimmer."], starlight: ["Starlight", "The accents twinkling, key by key."] }
            for (const st of d.styles || []) {
                const w = styleWords[st.id] || [st.name, ""]
                items.push({ kind: "kb", key: "kb:" + d.id + ":style:" + st.id, dev: d.id, name: w[0], effect: st.id === "solid" ? "auto" : st.id,
                             args: ["--mode", "auto", "--style", st.id, "--on", "true"], current: on && auto && ds.style === st.id,
                             meta: [on && auto && ds.style === st.id ? "Now" : "From " + fname], desc: w[1] + " It follows " + fname + "." })
            }
            const effWords = { static: null, spectrum: ["Spectrum", "Every colour in turn."], wave: ["Rainbow wave", "A rainbow rolling across the keys."],
                               reactive: ["Reactive", "Keys light up as you type."], pulse: ["Pulse", "Your colour, pulsing."] }
            for (const ef of d.effects || []) {
                const w = effWords[ef.id]
                if (!w || ef.colours > 1) continue      // (colour effects come through "Your colour"; two-colour ones are the styles')
                items.push({ kind: "kb", key: "kb:" + d.id + ":fx:" + ef.id, dev: d.id, name: w[0], effect: ef.id === "wave" ? "spectrum" : ef.id,
                             args: ["--mode", "manual", "--effect", ef.id, "--on", "true"], current: on && !auto && ds.effect === ef.id,
                             meta: [on && !auto && ds.effect === ef.id ? "Now" : "Its own"], desc: w[1] })
            }
            const mine = on && !auto && ds.effect === "static"
            items.push({ kind: "accent", key: "kb:" + d.id + ":colour", role: "kb:" + d.id, dev: d.id, name: "Your colour", editTitle: short + " keyboard colour",
                         hex: ds.colour || "#ff3355", current: mine, meta: [mine ? "Now" : "Its own"],
                         desc: "One colour of your own on the " + short.toLowerCase() + " keyboard, whatever the screens wear." })
            items.push({ kind: "kb", key: "kb:" + d.id + ":off", dev: d.id, name: "Off", effect: "off", args: ["--on", "false"], current: !on,
                         meta: [!on ? "Now" : ""].filter(Boolean), desc: "Dark." })
            out.push({ id: "kb-" + d.id, title: short + " keyboard", items: d.ready ? items : [] })
        }
        rows = out
        rev++
    }
    onTargetChanged: build()
    // Dropping slider:lsize does not call build() so GPU-shader cards stay instantiated while zooming
    Connections { target: tm.launcher; function onHomeSizeChanged() { tm.dropDraft("slider:lsize", tm.launcher.homeSize) } }
    Connections { target: Prefs; function onBackdropStyleChanged() { tm.build() } function onBarStyleChanged() { tm.build() } function onLauncherStyleChanged() { tm.build() } function onSelectorStyleChanged() { tm.build() } }
}
