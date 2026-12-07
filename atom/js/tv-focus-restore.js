// Put saved windows back on their original screens with their previous geometry and state after TV focus ends.
// ARGS: {windows: [...], active: internalId, connMap: {displayId: connector}}
var screens = {};
workspace.screens.forEach(function (s) { screens[String(s.name)] = s; });

var wins = typeof workspace.windowList === "function" ? workspace.windowList() : workspace.stackingOrder;
var byId = {};
for (var i = 0; i < wins.length; i++) {
    if (wins[i]) byId[String(wins[i].internalId)] = wins[i];
}

var connMap = ARGS.connMap || {};
var restored = 0;

(ARGS.windows || []).forEach(function (s) {
    var w = byId[s.id];
    if (!w) return;
    var target = (s.display_id && connMap[s.display_id]) || s.output;
    var scr = screens[target];
    if (!scr) {
        if (s.auto_minimized && w.minimized) w.minimized = false;
        return;
    }
    if (s.auto_minimized && w.minimized) w.minimized = false;
    if (w.fullScreen && !s.fullScreen) w.fullScreen = false;
    if (w.maximizeMode) w.setMaximize(false, false);
    if (w.output !== scr) workspace.sendClientToScreen(w, scr);
    if (s.frame && !s.maximizeMode && !s.fullScreen) {
        var sg = scr.geometry;
        var gx = (s.rel && sg) ? Math.round(sg.x + s.rel.x) : s.frame.x;
        var gy = (s.rel && sg) ? Math.round(sg.y + s.rel.y) : s.frame.y;
        try {
            w.frameGeometry = {
                x: gx,
                y: gy,
                width: s.frame.width,
                height: s.frame.height
            };
        } catch (e) {}
    }
    if (s.maximizeMode) {
        w.setMaximize((s.maximizeMode & 1) !== 0, (s.maximizeMode & 2) !== 0);
    }
    if (s.fullScreen) w.fullScreen = true;
    if (s.minimized && !s.auto_minimized) w.minimized = true;
    restored += 1;
});

if (ARGS.active && byId[ARGS.active] && !byId[ARGS.active].minimized) {
    workspace.activeWindow = byId[ARGS.active];
}
answer(JSON.stringify({restored: restored}));
