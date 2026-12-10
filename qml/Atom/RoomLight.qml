pragma Singleton
import QtQuick
import QtCore
import Rice

// Generic Smart Room Lighting connector for the whole shell (one shared singleton: status island button,
// Control Center rows, and Room panel all observe the same state).
//
// Atom Core ships NO hardware-specific light/lamp/strip/display drivers. Local drivers are configured by
// the user in `~/.config/atom-plasma/room.json` (watched live via WatchedJson) using generic HTTP driver
// contracts (`lamp_http_v1` and `room_hub_v1`). When `room.json` is absent or empty, or the native `room`
// module is turned off in settings, this connector stays completely idle (zero polling, zero network calls)
// and every room UI surface hides itself.
//
// Per driver one request runs at a time, and each slot keeps only its latest intent so slider drags never
// queue up; changes patch optimistically and suppress stale poll answers briefly so sliders stay steady.
//
//   RoomLight.watch("control/" + screenName, visible)     RoomLight.lampOn, RoomLight.setStrip(true) ...
Item {
    id: rl
    visible: false

    // ------------------------------------------------------------------ user-local driver config
    WatchedJson {
        id: cfgFile
        path: String(StandardPaths.writableLocation(StandardPaths.HomeLocation)).replace(/^file:\/\//, "")
              + "/.config/atom-plasma/room.json"
    }
    readonly property var cfg: cfgFile.value && typeof cfgFile.value === "object" ? cfgFile.value : ({})
    readonly property var driverList: Array.isArray(cfg.drivers) ? cfg.drivers : []
    function _findDriver(kind, protocol, fallbackKey) {
        for (let i = 0; i < driverList.length; i++) {
            const d = driverList[i]
            if (!d || typeof d !== "object" || d.enabled === false) continue
            if (d.kind === kind || d.protocol === protocol) return d
        }
        const direct = cfg[fallbackKey]
        if (direct && typeof direct === "object" && direct.enabled !== false) return direct
        return null
    }
    readonly property var lampCfg: _findDriver("lamp", "lamp_http_v1", "lamp")
    readonly property var hubCfg: _findDriver("hub", "room_hub_v1", "hub")
    readonly property var stripCfg: hubCfg && hubCfg.strip && typeof hubCfg.strip === "object" ? hubCfg.strip : ({})
    readonly property var displayCfg: hubCfg && hubCfg.display && typeof hubCfg.display === "object" ? hubCfg.display : ({})
    // the hub's extra lights (`hub.lights`: [{id, label, shortLabel, icon, offIcon, swatches, effects}]), each
    // answering in /api/state as `lights.<id>` {on, mode, color, bright, speed, status, error} and changed by
    // POST /api/lights/<id>. An effect is {id, text, colour}: colour true = it shows the picked colour.
    readonly property var lightCfgs: hubCfg && Array.isArray(hubCfg.lights)
        ? hubCfg.lights.filter(l => l && typeof l === "object" && /^[a-z0-9_-]+$/.test(String(l.id || "")) && l.enabled !== false)
        : []

    readonly property string lampBase: lampCfg && lampCfg.baseUrl ? String(lampCfg.baseUrl).replace(/\/+$/, "") : ""
    readonly property string lampHeader: lampCfg && lampCfg.header ? String(lampCfg.header) : "X-Atom-Room"
    readonly property string roomBase: hubCfg && hubCfg.baseUrl ? String(hubCfg.baseUrl).replace(/\/+$/, "") : ""
    readonly property string roomHeader: hubCfg && hubCfg.header ? String(hubCfg.header) : "X-Atom-Room"

    readonly property bool moduleAllowed: Prefs.moduleEnabled("room", true)
    readonly property bool configured: lampBase !== "" || roomBase !== ""
    readonly property bool active: moduleAllowed && configured
    readonly property bool lampConfigured: active && lampBase !== ""
    readonly property bool roomConfigured: active && roomBase !== ""

    // Generic UI metadata (overridable per local driver in room.json)
    readonly property string roomTitle: String(cfg.title || "Room")

    readonly property string lampLabel: String((lampCfg && lampCfg.label) || "Light")
    readonly property string lampShortLabel: String((lampCfg && lampCfg.shortLabel) || lampLabel)
    readonly property string lampIcon: String((lampCfg && lampCfg.icon) || "light")
    readonly property string lampOffIcon: String((lampCfg && lampCfg.offIcon) || "light_off")
    readonly property int lampKelvinMin: Number((lampCfg && lampCfg.kelvinMin) || 1700)
    readonly property int lampKelvinMax: Number((lampCfg && lampCfg.kelvinMax) || 6500)
    readonly property var defaultLampSwatches: [
        { hue: 0, sat: 90 }, { hue: 22, sat: 100 }, { hue: 40, sat: 100 }, { hue: 140, sat: 80 },
        { hue: 188, sat: 90 }, { hue: 224, sat: 85 }, { hue: 268, sat: 80 }, { hue: 332, sat: 68 }
    ]
    readonly property var defaultLampScenes: [
        { id: "night", glyph: "bedtime", text: "Night" },
        { id: "cozy", glyph: "chair", text: "Cozy" },
        { id: "reading", glyph: "menu_book", text: "Reading" },
        { id: "focus", glyph: "center_focus_strong", text: "Focus" }
    ]
    readonly property var defaultLampFlows: [
        { id: "candle", glyph: "local_fire_department", text: "Candle", inMoods: true },
        { id: "breathe", text: "Breathe" },
        { id: "drift", text: "Drift", summary: "Colour drift" },
        { id: "sunset", text: "Sunset" },
        { id: "ocean", text: "Ocean" },
        { id: "aurora", text: "Aurora" }
    ]
    readonly property var lampSwatches: lampCfg && Array.isArray(lampCfg.swatches) && lampCfg.swatches.length
        ? lampCfg.swatches : defaultLampSwatches
    readonly property var lampScenes: lampCfg && Array.isArray(lampCfg.scenes)
        ? lampCfg.scenes : defaultLampScenes
    readonly property var lampFlows: lampCfg && Array.isArray(lampCfg.flows)
        ? lampCfg.flows : defaultLampFlows
    readonly property var lampMoodFlows: lampFlows.filter(f => f && f.inMoods === true)
    readonly property var lampAnimFlows: lampFlows.filter(f => f && f.inMoods !== true)

    readonly property string stripLabel: String(stripCfg.label || "Accent strip")
    readonly property string stripShortLabel: String(stripCfg.shortLabel || stripLabel)
    readonly property string stripIcon: String(stripCfg.icon || "wb_iridescent")
    readonly property int stripKelvinMin: Number(stripCfg.kelvinMin || 2000)
    readonly property int stripKelvinMax: Number(stripCfg.kelvinMax || 6500)
    readonly property var defaultStripSwatches: [
        "#ff1a1a", "#ff6a00", "#ffb000", "#33e07a", "#1ad1ff", "#3a6bff", "#9b4dff", "#ff4fa3"
    ]
    readonly property var defaultStripMoods: [
        { glyph: "bedtime", text: "Night", look: { color: "#ff7a1a", bright: 8 } },
        { glyph: "chair", text: "Cozy", look: { kelvin: 2700, bright: 35 } },
        { glyph: "menu_book", text: "Reading", look: { kelvin: 4000, bright: 80 } },
        { glyph: "center_focus_strong", text: "Focus", look: { kelvin: 5500, bright: 100 } }
    ]
    readonly property var stripSwatches: Array.isArray(stripCfg.swatches) && stripCfg.swatches.length
        ? stripCfg.swatches : defaultStripSwatches
    readonly property var stripMoods: Array.isArray(stripCfg.moods)
        ? stripCfg.moods : defaultStripMoods
    readonly property string calibrateUrl: roomConfigured && stripCfg.calibratePath
        ? (roomBase + String(stripCfg.calibratePath)) : ""
    readonly property string calibrateLabel: String(stripCfg.calibrateLabel || "Calibrate colours")

    readonly property string displayLabel: String(displayCfg.label || "Display")
    readonly property string displayShortLabel: String(displayCfg.shortLabel || displayLabel)
    readonly property string displayIcon: String(displayCfg.icon || "grid_view")
    readonly property string studioUrl: roomConfigured && displayCfg.studioPath
        ? (roomBase + String(displayCfg.studioPath)) : ""
    readonly property string studioLabel: String(displayCfg.studioLabel || "Open studio")

    readonly property var pollCfg: cfg.pollMs && typeof cfg.pollMs === "object" ? cfg.pollMs : ({})
    readonly property int pollWatchedMs: Math.max(400, Number(pollCfg.watched || 2000))
    readonly property int pollBusyMs: Math.max(250, Number(pollCfg.busy || 400))
    readonly property int pollIdleMs: Math.max(2000, Number(pollCfg.idle || 10000))
    readonly property int pollOfflineMs: Math.max(5000, Number(pollCfg.offline || 60000))

    function _resetLamp() {
        lamp = null
        lampLoaded = false
        lampProblem = ""
        lampQueue = ({})
    }
    function _resetRoom() {
        room = null
        roomLoaded = false
        roomProblem = ""
        roomQueue = ({})
        screenItems = []
    }
    onLampConfiguredChanged: { _resetLamp(); if (lampConfigured) refresh() }
    onRoomConfiguredChanged: { _resetRoom(); if (roomConfigured) { refresh(); loadScreenItems() } }
    onLampBaseChanged: { if (lampConfigured) { _resetLamp(); refresh() } }
    onRoomBaseChanged: { if (roomConfigured) { _resetRoom(); refresh(); loadScreenItems() } }

    // ------------------------------------------------------------------ who's looking
    property var viewers: ({})
    readonly property bool watched: Object.keys(viewers).length > 0
    function watch(key, on) {
        if (!!viewers[key] === !!on) return
        const next = Object.assign({}, viewers)
        if (on) next[key] = true
        else delete next[key]
        viewers = next
        if (on && active) { refresh(); wake(); loadScreenItems() }
    }

    // ------------------------------------------------------------------ primary light (lamp_http_v1)
    property var lamp: null                     // the driver's last /state answer
    property bool lampLoaded: false
    property string lampProblem: ""             // why it can't be reached; "" when it can
    readonly property bool lampReachable: lampConfigured && lampLoaded && lampProblem === ""
    readonly property bool lampOn: lampReachable && !!lamp && lamp.power === true
    readonly property int lampBright: lamp ? lamp.bright : 50
    readonly property string lampMode: lamp ? lamp.mode : "white"     // white, colour, night
    readonly property int lampCt: lamp ? lamp.ct : 2700
    readonly property int lampHue: lamp ? lamp.hue : 0
    readonly property int lampSat: lamp ? lamp.sat : 100
    readonly property string lampRgb: lamp ? lamp.rgb : "#ffffff"
    readonly property string lampScene: lamp ? (lamp.scene || "") : ""
    readonly property string lampFlow: lamp && lamp.flow ? lamp.flow.name : ""
    property string lampSpeed: "normal"         // for the next animation
    readonly property var flowNames: {
        const map = { other: "Animation" }
        for (let i = 0; i < lampFlows.length; i++) {
            const f = lampFlows[i]
            if (f && f.id) map[f.id] = f.summary || f.text || f.id
        }
        return map
    }
    readonly property string lampSummary: {
        if (!lampConfigured) return "Not configured"
        if (!lampLoaded) return "Connecting…"
        if (lampProblem) return lampProblem
        if (!lampOn) return "Off"
        if (lampMode === "night") {
            const nightScene = lampScenes.find(s => s && s.id === "night")
            return nightScene && nightScene.text ? nightScene.text : "Night"
        }
        if (lampFlow) return (flowNames[lampFlow] || "Animation") + " · " + lampBright + "%"
        return lampBright + "% · " + (lampMode === "white" ? lampCt + " K" : "colour")
    }

    function lampPatch(fields) { lamp = Object.assign({}, lamp, fields) }
    // a colour, white, scene or animation picked by hand ends wallpaper sync
    function lampManual() { if (sync.on) setSync({ on: false }) }
    function setLamp(on) {
        if (!lampConfigured) return
        if (on && !lampOn && sync.on) syncLamp.restart()
        lampPatch({ power: on })
        lampPost("action", { power: on ? "on" : "off" })
    }
    function setLampBright(v) {
        if (!lampConfigured) return
        const level = Math.max(1, Math.min(100, Math.round(v)))
        const flowing = lamp && lamp.flow
        lampPatch({ bright: level, power: true, scene: null, mode: lampMode === "night" ? "white" : lampMode,
                    flow: flowing ? Object.assign({}, lamp.flow, { level: level }) : null })
        lampPost("bright", { bright: level, fade: 200 })
    }
    function setLampCt(kelvin) {
        if (!lampConfigured) return
        lampManual()
        lampPatch({ ct: kelvin, mode: "white", power: true, scene: null, flow: null })
        lampPost("colour", { ct: kelvin, fade: 200 })
    }
    function setLampHsv(h, s) {
        if (!lampConfigured) return
        lampManual()
        lampPatch({ hue: h, sat: s, rgb: String(Qt.hsva(h / 360, s / 100, 1, 1)), mode: "colour", power: true, scene: null, flow: null })
        lampPost("colour", { hsv: [h, s], fade: 200 })
    }
    function setLampScene(name) {
        if (!lampConfigured) return
        lampManual()
        lampPatch({ scene: name, power: true, flow: null, mode: name === "night" ? "night" : "white" })
        lampPost("action", { scene: name })
    }
    function startLampFlow(name) {
        if (!lampConfigured) return
        lampManual()
        lampPatch({ flow: { name: name, speed: lampSpeed, level: lampBright }, scene: null, power: true })
        lampPost("action", { flow: name, speed: lampSpeed })
    }
    function stopLampFlow() {
        if (!lampConfigured) return
        lampPatch({ flow: null })
        lampPost("action", { stop: true })
    }
    function setLampSpeed(v) {
        lampSpeed = v
        if (lampConfigured && lampFlow && lampFlow !== "other") startLampFlow(lampFlow)
    }
    Timer { id: syncLamp; interval: 1500; onTriggered: rl.applySync() }

    // ------------------------------------------------------------------ hub: accent strip, sync, presence (room_hub_v1)
    property var room: null                     // the driver's last /api/state answer
    property bool roomLoaded: false
    property string roomProblem: ""
    readonly property bool roomReachable: roomConfigured && roomLoaded && roomProblem === ""
    readonly property bool home: !roomReachable || !room || room.home !== false
    readonly property var strip: room && room.strip ? room.strip
        : ({ on: false, mode: "colour", color: "#ffffff", kelvin: 4000, bright: 80, status: "idle", error: null })
    readonly property var sync: room && room.sync ? room.sync
        : ({ on: false, screen: "theme", vivid: true, screens: [], colours: null, problem: null })
    readonly property bool stripEnabled: roomReachable && strip.enabled !== false
    readonly property bool stripOn: stripEnabled && !!strip.on
    readonly property int stripBright: strip.bright || 0
    readonly property bool stripTrouble: strip.status === "error"
    readonly property bool stripBusy: strip.status === "connecting"
    readonly property bool stripStuck: strip.stuck === true      // failing with other devices on the adapter
    readonly property string stripSummary: {
        if (!roomConfigured) return "Not configured"
        if (!roomLoaded) return "Connecting…"
        if (roomProblem) return roomProblem
        if (stripTrouble) return strip.error || "Not answering."
        if (stripBusy) return "Connecting…"
        if (!stripOn) return "Off"
        return strip.bright + "% · " + (strip.mode === "white" ? strip.kelvin + " K" : "colour")
    }

    function roomPatch(part, fields) {
        const next = Object.assign({}, room || { home: true, strip: strip, sync: sync })
        next[part] = Object.assign({}, next[part], fields)
        room = next
    }
    function setStrip(on) {
        if (!roomConfigured) return
        roomPatch("strip", { on: on })
        roomPost("power", "/api/strip", { on: on })
    }
    function setStripBright(v) {
        if (!roomConfigured) return
        const level = Math.max(1, Math.min(100, Math.round(v)))
        roomPatch("strip", { bright: level, on: true })
        roomPost("bright", "/api/strip", { bright: level, on: true })
    }
    function setStripColour(hex) {
        if (!roomConfigured) return
        roomPatch("strip", { mode: "colour", color: hex, on: true })
        roomPatch("sync", { on: false })
        roomPost("look", "/api/strip", { color: hex, on: true })
    }
    function setStripKelvin(kelvin) {
        if (!roomConfigured) return
        roomPatch("strip", { mode: "white", kelvin: kelvin, on: true })
        roomPatch("sync", { on: false })
        roomPost("look", "/api/strip", { kelvin: kelvin, on: true })
    }
    function setStripLook(look) {               // a preset: { color } or { kelvin }, plus { bright }
        if (!roomConfigured) return
        const fields = Object.assign({ on: true }, look)
        roomPatch("strip", Object.assign({ mode: look.kelvin ? "white" : "colour" }, fields))
        roomPatch("sync", { on: false })
        delete roomQueue["bright"]
        roomPost("look", "/api/strip", fields)
    }
    function setSync(fields) {
        if (!roomConfigured) return
        roomPatch("sync", fields)
        roomPost("sync", "/api/sync", fields)
    }
    function applySync() { if (roomConfigured) roomPost("apply", "/api/sync/apply", {}) }
    function wake() { if (roomReachable && home) { roomPost("wake", "/api/wake", {}, 250); screenCheck.restart() } }
    // ask the hub driver to reset its local wireless adapter if it reported a stuck link
    function resetBluetooth() {
        if (!roomConfigured) return
        roomPatch("strip", { status: "connecting", stuck: false })
        roomPost("reset", "/api/reset", {})
    }

    // ------------------------------------------------------------------ hub: auxiliary display (room_hub_v1)
    readonly property var screen: room && room.screen && room.screen.status ? room.screen : null
    readonly property bool screenEnabled: roomReachable && screen !== null
    readonly property bool screenOn: screenEnabled && !!screen.on
    readonly property int screenBright: screen ? screen.bright : 0
    readonly property bool screenFlipped: screenEnabled && !!screen.flip
    readonly property bool screenTrouble: screenEnabled && screen.status === "error"
    readonly property bool screenBusy: screenEnabled && (screen.status === "connecting" || screen.status === "sending")
    readonly property var screenShow: screen && screen.show ? screen.show : ({})
    property var screenItems: []                // library: [{id, name, frames, ms, updated}]
    function itemGif(item) { return roomConfigured ? (roomBase + "/api/screen/items/" + item.id + ".gif?v=" + item.updated) : "" }
    readonly property string screenShowing: {
        if (screenShow.clock !== undefined) return "Clock"
        if (screenShow.live) return "Studio preview"
        const it = screenItems.find(i => i.id === screenShow.item)
        return it ? it.name : ""
    }
    readonly property string screenSummary: {
        if (!roomConfigured) return "Not configured"
        if (!roomLoaded) return "Connecting…"
        if (roomProblem) return roomProblem
        if (!screen) return "Off in driver settings"
        if (screenTrouble) return screen.error || "Not answering."
        if (screen.status === "sending") return "Sending " + Math.round((screen.progress || 0) * 100) + "%"
        if (screen.status === "connecting") return "Connecting…"
        if (!screenOn) return "Off"
        return (screenShowing ? screenShowing + " · " : "") + screenBright + "%"
    }
    function setScreen(on) {
        if (!roomConfigured) return
        roomPatch("screen", { on: on, progress: on ? (screen ? screen.progress : null) : null })
        roomPost("screen-power", "/api/screen", { on: on }, 300)
        screenCheck.restart()
    }
    function setScreenBright(v) {
        if (!roomConfigured) return
        const level = Math.max(1, Math.min(100, Math.round(v)))
        roomPatch("screen", { bright: level, on: true })
        roomPost("screen-bright", "/api/screen", { bright: level, on: true })
    }
    function setScreenFlip(want) {
        if (!roomConfigured) return
        roomPatch("screen", { flip: want })
        roomPost("screen-flip", "/api/screen", { flip: want }, 300)
        screenCheck.restart()
    }
    function showOnScreen(id) {
        if (!roomConfigured) return
        roomPatch("screen", { show: { item: id }, on: true })
        roomPost("screen-show", "/api/screen", { show: { item: id } }, 300)
        screenCheck.restart()
    }
    function showClock(style) {
        if (!roomConfigured) return
        roomPatch("screen", { show: { clock: style || 1 }, on: true })
        roomPost("screen-show", "/api/screen", { show: { clock: style || 1 } }, 300)
        screenCheck.restart()
    }
    function resendScreen() {
        if (!roomConfigured) return
        roomPatch("screen", { status: "connecting" })
        roomPost("screen-resend", "/api/screen", { resend: true }, 300)
        screenCheck.restart()
    }
    function loadScreenItems() {
        if (!roomConfigured || (!roomReachable && roomLoaded)) return
        request(roomBase, "GET", "/api/screen/items", "", null, 8000, (ok, data) => {
            if (!ok || !data || !data.items) return
            const next = data.items.map(i => ({ id: i.id, name: i.name, frames: i.frames, ms: i.ms, updated: i.updated }))
            if (JSON.stringify(next) !== JSON.stringify(screenItems)) screenItems = next
        })
    }

    // ------------------------------------------------------------------ hub: extra lights (room_hub_v1 `lights`)
    readonly property var defaultLightSwatches: [
        "#ff1a1a", "#ff6a00", "#ffb000", "#33e07a", "#1ad1ff", "#3a6bff", "#9b4dff", "#ff4fa3"
    ]
    // the configured lights the hub answers for, merged: config (labels, swatches, effects) + live state
    readonly property var extraLights: {
        const live = roomReachable && room && room.lights && typeof room.lights === "object" ? room.lights : ({})
        const out = []
        for (let i = 0; i < lightCfgs.length; i++) {
            const c = lightCfgs[i]
            const st = live[c.id]
            if (!st || typeof st !== "object" || st.enabled === false) continue
            const effects = Array.isArray(c.effects) ? c.effects.filter(e => e && e.id) : []
            const fx = effects.find(e => e.id === st.mode)
            const label = String(c.label || c.id)
            out.push({
                id: String(c.id), label: label, shortLabel: String(c.shortLabel || label),
                icon: String(c.icon || "lightbulb"), offIcon: String(c.offIcon || c.icon || "lightbulb"),
                swatches: Array.isArray(c.swatches) && c.swatches.length ? c.swatches : defaultLightSwatches,
                effects: effects,
                on: !!st.on && st.status !== "unplugged" && st.status !== "error",
                wantOn: !!st.on,
                mode: String(st.mode || ""),
                coloured: !fx || fx.colour !== false,          // the picked colour shows in this effect
                color: String(st.color || "#ffffff"),
                bright: Number(st.bright) || 0,
                speed: Number(st.speed) || 50,
                status: String(st.status || "ok"),
                error: st.error ? String(st.error) : "",
                trouble: st.status === "error",
                unplugged: st.status === "unplugged",
                busy: st.status === "starting",
                summary: st.status === "unplugged" ? (st.error || "Unplugged")
                       : st.status === "error" ? (st.error || "Not answering.")
                       : !st.on ? "Off"
                       : (Number(st.bright) || 0) + "% · " + (fx ? (fx.summary || fx.text || fx.id) : "colour")
            })
        }
        return out
    }
    readonly property bool lightsOn: extraLights.some(l => l.on)
    function lightPatch(id, fields) {
        const next = Object.assign({}, room || { home: true, strip: strip, sync: sync })
        next.lights = Object.assign({}, next.lights)
        next.lights[id] = Object.assign({}, next.lights[id], fields)
        room = next
    }
    // fields: {on} | {bright} | {color} | {mode} | {speed}; a look (colour, effect, speed) switches it on
    function setLight(id, fields) {
        if (!roomConfigured || !/^[a-z0-9_-]+$/.test(String(id))) return
        const look = fields.color !== undefined || fields.mode !== undefined || fields.speed !== undefined
                     || fields.bright !== undefined
        lightPatch(id, look && fields.on === undefined ? Object.assign({ on: true }, fields) : fields)
        if (fields.color !== undefined) roomPatch("sync", { on: false })     // a colour by hand ends the sync
        const slot = "light-" + id + "-" + (fields.on !== undefined && !look ? "power" : fields.bright !== undefined ? "bright"
                     : fields.speed !== undefined ? "speed" : "look")
        roomPost(slot, "/api/lights/" + id, fields)
    }
    function setLightBright(id, v) { setLight(id, { bright: Math.max(1, Math.min(100, Math.round(v))) }) }

    // ------------------------------------------------------------------ aggregate controls
    readonly property bool present: active && (roomReachable ? home : lampReachable)
    readonly property bool anyOn: lampOn || stripOn || screenOn || lightsOn
    function setAll(on) {
        if (lampReachable) setLamp(on)
        if (stripEnabled) setStrip(on)
        if (screenEnabled) setScreen(on)
        for (const l of extraLights) if (!l.unplugged) setLight(l.id, { on: on })
    }
    function nudge(delta) {                     // wheel: dims (or brightens) whatever is on
        if (lampOn) setLampBright(lampBright + delta)
        if (stripOn) setStripBright(stripBright + delta)
        if (screenOn) setScreenBright(screenBright + delta)
        for (const l of extraLights) if (l.on) setLightBright(l.id, l.bright + delta)
    }

    // ------------------------------------------------------------------ HTTP driver plumbing
    property var lampQueue: ({})
    property bool lampSending: false
    property double lampQuiet: 0
    property var roomQueue: ({})
    property bool roomSending: false
    property double roomQuiet: 0

    function lampPost(slot, body) {
        if (!lampConfigured) return
        lampQueue[slot] = body
        lampQuiet = Date.now() + 1500
        lampPump()
    }
    function lampPump() {
        if (lampSending || !lampConfigured) return
        const slot = Object.keys(lampQueue)[0]
        if (slot === undefined) return
        const body = lampQueue[slot]
        delete lampQueue[slot]
        lampSending = true
        request(lampBase, "POST", "/set", lampHeader, body, 9000, (ok, data) => {
            lampSending = false
            if (!ok) lampGone()
            else if (Object.keys(lampQueue).length === 0) lampTake(data)
            lampPump()
        })
    }
    function lampTake(data) {
        lampLoaded = true
        if (data.online === false) { lampProblem = data.error || (lampLabel + " isn't answering."); return }
        lampProblem = ""
        lamp = data
        if (data.flow && data.flow.speed) lampSpeed = data.flow.speed
    }
    function lampGone() { lampLoaded = true; lampProblem = lampLabel + " driver isn't running." }

    function roomPost(slot, path, body, quietMs) {
        if (!roomConfigured) return
        roomQueue[slot] = { path: path, body: body }
        roomQuiet = Math.max(roomQuiet, Date.now() + (quietMs !== undefined ? quietMs : 1500))
        roomPump()
    }
    function roomPump() {
        if (roomSending || !roomConfigured) return
        const slot = Object.keys(roomQueue)[0]
        if (slot === undefined) return
        const job = roomQueue[slot]
        delete roomQueue[slot]
        roomSending = true
        request(roomBase, "POST", job.path, roomHeader, job.body, 8000, (ok, data) => {
            roomSending = false
            if (!ok) roomGone()
            else if (data && Object.keys(roomQueue).length === 0) roomTake(data)
            roomPump()
        })
    }
    function roomTake(data) { roomLoaded = true; roomProblem = ""; room = data }
    function roomGone() { roomLoaded = true; roomProblem = "The room driver isn't running." }

    // when unwatched, poll lamp drivers every fourth round to avoid waking hardware unnecessarily
    property int round: 0
    function refresh() {
        if (!active) return
        round++
        if (roomConfigured && watched && round % 5 === 0) loadScreenItems()
        if (roomConfigured && !roomSending && Date.now() >= roomQuiet)
            request(roomBase, "GET", "/api/state", "", null, 8000, (ok, data) => {
                if (roomSending || Date.now() < roomQuiet) return
                if (ok && data) roomTake(data); else roomGone()
            })
        if (lampConfigured && home && (watched || round % 4 === 1) && !lampSending && Date.now() >= lampQuiet)
            request(lampBase, "GET", "/state", "", null, 9000, (ok, data) => {
                if (lampSending || Date.now() < lampQuiet) return
                if (ok && data) lampTake(data); else lampGone()
            })
    }
    // a refused value (400) isn't an outage
    function request(base, method, path, header, body, limit, done) {
        if (!base) { done(false, null); return }
        const x = new XMLHttpRequest()
        let finished = false
        const guard = guardTimer.createObject(rl, { interval: limit })
        const finish = (ok, data) => {
            if (finished) return
            finished = true
            guard.destroy()
            done(ok, data)
        }
        guard.triggered.connect(() => { x.abort(); finish(false, null) })
        x.onreadystatechange = () => {
            if (x.readyState !== XMLHttpRequest.DONE) return
            if (x.status !== 200) { finish(x.status === 400, null); return }
            try { finish(true, JSON.parse(x.responseText)) } catch (e) { finish(false, null) }
        }
        x.open(method, base + path)
        if (body === null) x.send()
        else {
            x.setRequestHeader("Content-Type", "application/json")
            if (header) x.setRequestHeader(header, "1")
            x.send(JSON.stringify(body))
        }
    }
    Component { id: guardTimer; Timer { running: true } }

    // quick follow-up after a display click so "Sending xx%" / errors appear right away
    Timer { id: screenCheck; interval: 350; onTriggered: rl.refresh() }

    // runs ONLY while active with at least one local driver in ~/.config/atom-plasma/room.json
    Timer {
        id: poll
        interval: rl.watched
            ? ((rl.screenBusy || rl.stripBusy) ? rl.pollBusyMs : rl.pollWatchedMs)
            : (rl.roomReachable || rl.lampReachable) ? rl.pollIdleMs : rl.pollOfflineMs
        repeat: true
        running: rl.active
        triggeredOnStart: true
        onTriggered: rl.refresh()
    }
}
