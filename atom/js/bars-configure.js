// Every bar gets the same islands (atom/panel.py TEMPLATE): they show on one screen at a time (KWin's
// rice_islands), so each bar is the whole set, pins included (the main bar's, copied to the others; Glimpse
// keeps them in step from then on).
var SETTINGS = ARGS.settings;
var out = {};
var mainPins = null;
panels().forEach(function (p) {
    if (p.screen !== 0) return;
    p.widgets(ARGS.tasks).forEach(function (w) {
        w.currentConfigGroup = ["General"];
        var l = w.readConfig("launchers");
        if (typeof l === "string") l = l ? l.split(",") : [];
        if (mainPins === null && l && l.length) mainPins = l;
    });
});
function add(p, plugin, cfg) {
    var w = p.addWidget(plugin);
    for (var group in (cfg || {})) {
        w.currentConfigGroup = group.split("/");
        for (var k in cfg[group]) w.writeConfig(k, cfg[group][k]);
    }
    return w;
}
function spacer(p) { return add(p, ARGS.spacer, {"General": {"expanding": false, "length": ARGS.spacer_px}}); }
panels().forEach(function (p) {
    var main = p.screen === 0;
    var have = {};
    p.widgets().forEach(function (w) { (have[w.type] = have[w.type] || []).push(w); });
    var ids = {};
    function one(plugin, cfg) {
        var w = (have[plugin] || [])[0] || add(p, plugin, cfg);
        ids[plugin] = w.id;
        return w;
    }
    // existing pieces
    one(ARGS.launcher); one(ARGS.clock);
    // the clock island replaces the stock clock (its calendar lives on the shell's sheet)
    // ... and the status island replaces Plasma's system tray (its applets go with it: the control center,
    // the notifications and the tray icons are the shell's now)
    ["org.kde.plasma.kickoff", "org.kde.plasma.digitalclock", "org.kde.plasma.systemtray"].forEach(function (t) {
        (have[t] || []).forEach(function (w) { w.remove(); });
    });
    // tasks: Glimpse takes over a stock task manager, pinned apps included
    var LEGACY = ARGS.legacy, old = [];
    LEGACY.forEach(function (t) { old = old.concat(have[t] || []); });
    var legacy = old[0], pins = [];
    if (legacy) {
        legacy.currentConfigGroup = ["General"];
        pins = legacy.readConfig("launchers") || [];
        if (typeof pins === "string") pins = pins ? pins.split(",") : [];
    }
    var tasks = one(ARGS.tasks, {"General": {"launchers": pins}});
    if (!main && mainPins) {
        tasks.currentConfigGroup = ["General"];
        tasks.writeConfig("launchers", mainPins);
    }
    // the wallpaper picker lives inside the launcher now (Meta+Shift+W)
    Object.keys(have).filter(k => k.endsWith(".wallpicker")).forEach(k => { old = old.concat(have[k] || []); });
    old.forEach(function (w) { w.remove(); });
    if (ARGS.with_tiling) one(ARGS.tiling);
    var st = one(ARGS.status);
    // Meta+V: the clipboard's history (plasmashell's own binding is released first, atom/panel.py); a global
    // shortcut belongs to one widget: the main bar's
    if (main && !st.globalShortcut) st.globalShortcut = "Meta+V";
    (ARGS.meters || []).forEach(function (plugin) { one(plugin); });
    one("com.viviatech.sysstats");
    one("com.viviatech.session");
    // the old secondary bars' show-desktop button isn't one of the islands
    (have["org.kde.plasma.showdesktop"] || []).forEach(function (w) { w.remove(); });
    one(ARGS.shell);            // the panels' host (no width on the bar)
    var pc = one(ARGS.colorizer);
    var settings = JSON.parse(JSON.stringify(SETTINGS));
    settings.configurationOverrides.associations = [];      // the clock island pads itself
    pc.currentConfigGroup = ["General"];
    pc.writeConfig("globalSettings", JSON.stringify(settings));
    pc.writeConfig("islandsEnabled", true);
    pc.writeConfig("islandSeparatorWidget", ARGS.spacer);
    pc.writeConfig("hideWidget", true);
    pc.writeConfig("isEnabled", true);
    pc.writeConfig("animatePropertyChanges", true);     // hover and popup states ease in
    pc.writeConfig("animationDuration", 220);
    // spacers: keep one expanding, make sure there are enough small ones
    var spacers = have[ARGS.spacer] || [];
    // the expanding one is the one set to expand (else the first): the rest are the small ones
    var expanding = spacers.filter(function (w) {
        w.currentConfigGroup = ["General"];
        var e = w.readConfig("expanding");
        return e === true || e === "true";
    })[0] || spacers[0] || add(p, ARGS.spacer);
    spacers = [expanding].concat(spacers.filter(function (w) { return w.id !== expanding.id; }));
    expanding.currentConfigGroup = ["General"];
    expanding.writeConfig("expanding", true);
    var small = spacers.slice(1).map(function (w) {
        w.currentConfigGroup = ["General"];
        w.writeConfig("length", ARGS.spacer_px);        // (the gaps between islands)
        return w.id;
    });
    var need = 4;            // (atom/panel.py order_for: s[0..3]; spare ones wait in the stretch)
    while (small.length < need) small.push(spacer(p).id);
    ids.expanding = expanding.id;
    ids.small = small;
    out[p.id] = ids;
});
print(JSON.stringify(out));
