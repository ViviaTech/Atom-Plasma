var byScreen = {};
if (typeof screenForConnector === "function" && typeof ARGS === "object" && ARGS && ARGS.conns) {
    ARGS.conns.forEach(function (c) {
        var idx = screenForConnector(c);
        if (idx >= 0) byScreen[idx] = c;
    });
}
var out = [];
desktops().forEach(function (d) {
    // a desktop keeps its screen index while that screen is unplugged, and screenGeometry() answers
    // an index past the last screen with screen 0's place
    if (d.screen < 0 || d.screen >= screenCount) return;
    var g = screenGeometry(d.screen);
    d.currentConfigGroup = ["Wallpaper", "org.kde.image", "General"];
    out.push({id: d.id, screen: d.screen, connector: byScreen[d.screen] || "",
              x: g.x, y: g.y, w: g.width, h: g.height,
              image: d.wallpaperPlugin === "org.kde.image" ? d.readConfig("Image") : ""});
});
print(JSON.stringify(out));
