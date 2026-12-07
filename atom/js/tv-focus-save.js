// Snapshot every real user window's output, geometry and state before TV focus disables non-TV screens,
// and minimize the ones on screens being turned off so they don't pile onto the TV.
// ARGS: {disable: [connector...], minimize: bool, idMap: {connector: displayId}}
function isUserWindow(w) {
    if (!w || !w.normalWindow || w.specialWindow || w.desktopWindow || w.dock) return false;
    if (w.skipTaskbar || !w.minimizable) return false;
    var cls = String(w.resourceClass || "");
    return cls !== "plasmashell" && cls !== "kwin_wayland" && cls !== "ksmserver";
}

var disableSet = {};
(ARGS.disable || []).forEach(function (c) { disableSet[c] = true; });
var idMap = ARGS.idMap || {};
var wins = typeof workspace.windowList === "function" ? workspace.windowList() : workspace.stackingOrder;
var saved = [];

for (var i = 0; i < wins.length; i++) {
    var w = wins[i];
    if (!isUserWindow(w)) continue;
    var out = w.output ? String(w.output.name) : "";
    var fg = w.frameGeometry;
    var sg = w.output && w.output.geometry ? w.output.geometry : null;
    var hide = !!(ARGS.minimize && disableSet[out] && !w.minimized);
    saved.push({
        id: String(w.internalId),
        cls: String(w.resourceClass || ""),
        output: out,
        display_id: idMap[out] || "",
        minimized: !!w.minimized,
        auto_minimized: hide,
        maximizeMode: Number(w.maximizeMode || 0),
        fullScreen: !!w.fullScreen,
        frame: fg ? {
            x: Math.round(fg.x),
            y: Math.round(fg.y),
            width: Math.round(fg.width),
            height: Math.round(fg.height)
        } : null,
        rel: (fg && sg) ? {
            x: Math.round(fg.x - sg.x),
            y: Math.round(fg.y - sg.y)
        } : null
    });
    if (hide) w.minimized = true;
}

var active = workspace.activeWindow && isUserWindow(workspace.activeWindow)
    ? String(workspace.activeWindow.internalId) : "";
answer(JSON.stringify({windows: saved, active: active}));
