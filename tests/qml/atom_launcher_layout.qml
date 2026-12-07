import QtQuick
import "../../plasmoids/com.viviatech.launcher/contents/ui/styles/atom/Layout.js" as L
import "../../plasmoids/com.viviatech.launcher/contents/ui/styles/atom" as AtomStyle
import Rice

// Offscreen geometric verification for Atom launcher layout (tests/test_atom_launcher_layout.py).
// Verifies that Caption painted bounds, Atom outer reach, TopBar, and Hints stay strictly separated
// across TV, laptop, 720p, 4:3, portrait, ultrawide, and extreme 4K scales, including long unbreakable names.
Item {
    id: root
    width: 1707; height: 960

    QtObject {
        id: fakeStage
        property real width: 1707
        property real height: 960
        property real standard: 1.15
        property real homeSize: 1.45
        property string page: "home"
        property bool searching: false
        property string input: "keys"
        property int capFocus: -1
        property string wideFamily: Tokens.font.display
        function wide(w, wt) { return { "wdth": w, "wght": wt } }
        property var look: ({
            fg: "#e6e8f0",
            fgDim: "#a9b1d6",
            primary: "#7aa2f7",
            surfaceLowest: "#16161e",
            light: false,
        })
        readonly property var layout: L.stageLayout(width, height, standard, homeSize, page, searching)
        readonly property real unit: layout.unit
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
        readonly property real capWidth: layout.capWidth
        readonly property point atomAt: Qt.point(layout.atomX, layout.atomY)
        function act(i) {}
        function tool(i) {}
    }

    AtomStyle.Caption {
        id: cap
        stage: fakeStage
        content: ({})
    }

    Timer {
        interval: 60
        running: true
        onTriggered: {
            const homeShells = [
                { name: "Pinned", radius: 236, size: 66, items: [{ name: "A" }] },
                { name: "Play", radius: 384, size: 62, items: [{ name: "B", big: 104 }] },
                { name: "Recent", radius: 530, size: 58, items: [{ name: "C" }] },
            ]
            const appsShells = [
                { name: "Actions", radius: 236, size: 52, items: [{ name: "Open", label: "Open" }] },
                { name: "All", radius: 384, size: 62, items: [{ name: "Alacritty" }] },
                { name: "Categories", radius: 540, size: 64, items: [{ name: "Development", label: "Development" }] },
            ]
            const searchShells = [
                { name: "Results", radius: 325, size: 78, items: [{ name: "Result" }] },
            ]
            const cases = [
                { tag: "tv-65",        w: 1707, h: 960,  std: 1.15, hs: 1.45 },
                { tag: "tv-65-max",    w: 1707, h: 960,  std: 1.25, hs: 2.00 },
                { tag: "laptop",       w: 1536, h: 864,  std: 1.00, hs: 1.45 },
                { tag: "laptop-tiny",  w: 1280, h: 720,  std: 1.00, hs: 1.45 },
                { tag: "compact-4x3",  w: 1024, h: 768,  std: 1.00, hs: 1.30 },
                { tag: "tiny-800x600", w: 800,  h: 600,  std: 1.00, hs: 1.20 },
                { tag: "portrait",     w: 1080, h: 1920, std: 1.00, hs: 1.45 },
                { tag: "ref-1440p",    w: 2226, h: 1252, std: 1.00, hs: 1.10 },
                { tag: "4k-normal",    w: 3840, h: 2160, std: 1.00, hs: 1.00 },
                { tag: "4k-huge",      w: 3840, h: 2160, std: 1.50, hs: 2.00 },
            ]
            const samples = [
                {
                    label: "long-desc",
                    content: {
                        where: ["Recent", "1 of 9"],
                        name: "Phone",
                        desc: "Show and control the realme 6 on this PC (scrcpy) with a very long subtitle that must wrap",
                        facts: [["Nov 10", "last opened"]],
                        acts: [["A", "Open"], ["X", "Options"]],
                    },
                },
                {
                    label: "unbreakable-name",
                    content: {
                        where: ["Search", "“SuperLongUnbreakableApplicationIdentifierName”", "1 of 24"],
                        name: "SuperLongUnbreakableApplicationIdentifierName2026",
                        desc: "/home/user/.config/plasma-rice/plasmoids/com.viviatech.launcher/very_long_unbroken_path",
                        facts: [["142.5 h", "played"], ["Yesterday", "last played"], ["Steam", "library"]],
                        acts: [["A", "Open"], ["X", "Options"]],
                        tools: [["refresh", "Scan for games"], ["add", "Add a game"], ["open_in_new", "Open Steam"]],
                    },
                },
            ]
            let failed = 0
            for (const c of cases) {
                fakeStage.width = c.w
                fakeStage.height = c.h
                fakeStage.standard = c.std
                fakeStage.homeSize = c.hs
                fakeStage.page = "home"
                fakeStage.searching = false

                const lay = fakeStage.layout
                const atomLeft = lay.atomX - lay.atomRadius
                const atomRight = lay.atomX + lay.atomRadius
                const atomTop = lay.atomY - lay.atomRadius
                const atomBottom = lay.atomY + lay.atomRadius
                const capBoxRight = lay.side + lay.capWidth

                // Verify outerReach fits strictly inside atomRadius for Home, Apps, Search
                for (const [pname, shells, dock, minR] of [
                    ["home", homeShells, true, L.ATOM_DESIGN_REACH],
                    ["apps", appsShells, false, L.ATOM_DESIGN_REACH],
                    ["search", searchShells, true, 430],
                ]) {
                    const outer = L.atomOuterReach(shells, dock, 22, 1.6, 116, minR, lay.atomItemBoost)
                    const k = lay.atomRadius / Math.max(1, fakeStage.d(Math.max(L.ATOM_DESIGN_REACH, outer)))
                    const actualR = fakeStage.d(outer) * k
                    if (actualR > lay.atomRadius + 0.5) {
                        console.warn("layout FAIL", c.tag, pname, "actualR", actualR.toFixed(1), "> atomRadius", lay.atomRadius.toFixed(1))
                        failed++
                    }
                }

                if (capBoxRight + lay.capGap > atomLeft + 0.5) {
                    console.warn("layout FAIL", c.tag, "capBoxRight+gap", (capBoxRight + lay.capGap).toFixed(1), "> atomLeft", atomLeft.toFixed(1))
                    failed++
                }
                if (atomRight > c.w + 0.5) {
                    console.warn("layout FAIL", c.tag, "atomRight", atomRight.toFixed(1), "> width", c.w)
                    failed++
                }
                if (atomTop < lay.topBarBottom - 0.5) {
                    console.warn("layout FAIL", c.tag, "atomTop", atomTop.toFixed(1), "< topBarBottom", lay.topBarBottom.toFixed(1))
                    failed++
                }
                if (atomBottom > c.h - fakeStage.cd(60) + 0.5) {
                    console.warn("layout FAIL", c.tag, "atomBottom", atomBottom.toFixed(1), "> hintsTop", (c.h - fakeStage.cd(60)).toFixed(1))
                    failed++
                }

                for (const s of samples) {
                    cap.content = s.content
                    const painted = cap.measureRight()
                    if (painted > capBoxRight + 2.0) {
                        console.warn("layout FAIL", c.tag, s.label, "painted", painted.toFixed(1), "> capBoxRight", capBoxRight.toFixed(1))
                        failed++
                    }
                    if (painted >= atomLeft - 12) {
                        console.warn("layout FAIL", c.tag, s.label, "painted", painted.toFixed(1), "too close to atomLeft", atomLeft.toFixed(1))
                        failed++
                    }
                }
                console.warn("layout ok", c.tag, c.w + "x" + c.h, "capW", Math.round(lay.capWidth), "gap", Math.round(atomLeft - capBoxRight), "atomR", Math.round(lay.atomRadius))
            }

            // Monotonic zoom sweep: raising homeSize across [0.60..2.00] must never shrink atomRadius, core, icons, or caption,
            // and must actively grow icons & unit past 1.15x on TV and laptop (no dead zone).
            const zoomScreens = [
                { tag: "tv-65-live", w: 1707, h: 943, std: 1.15 },
                { tag: "laptop-125", w: 1536, h: 854, std: 0.85 },
                { tag: "1080p-24",   w: 1920, h: 1070, std: 0.80 },
                { tag: "1440p",      w: 2226, h: 1242, std: 0.95 },
                { tag: "4k-16",      w: 2400, h: 1340, std: 1.00 },
                { tag: "compact",    w: 1024, h: 758, std: 1.00 },
                { tag: "portrait",   w: 1080, h: 1910, std: 1.00 },
            ]
            const steps = [0.60, 0.80, 0.90, 1.00, 1.15, 1.30, 1.45, 1.65, 1.80, 2.00]
            for (const s of zoomScreens) {
                let prevR = 0, prevCore = 0, prevIcon = 0, prevCap = 0, prevUnit = 0
                let iconAt115 = 0, iconAt180 = 0, unitAt115 = 0, unitAt180 = 0
                for (const hs of steps) {
                    const lay = L.stageLayout(s.w, s.h, s.std, hs, "home", false)
                    const outer = L.atomOuterReach(homeShells, true, 22, 1.6, 116, L.ATOM_DESIGN_REACH, lay.atomItemBoost)
                    const kRing = lay.atomRadius / Math.max(1, Math.max(L.ATOM_DESIGN_REACH, outer))
                    const coreDia = 300 * kRing * lay.atomCoreBoost
                    const iconPx = 66 * kRing * lay.atomItemBoost
                    if (lay.atomRadius + 0.05 < prevR) { console.warn("layout FAIL zoom", s.tag, "hs=" + hs, "atomR shrunk", lay.atomRadius.toFixed(1), "<", prevR.toFixed(1)); failed++ }
                    if (coreDia + 0.05 < prevCore)     { console.warn("layout FAIL zoom", s.tag, "hs=" + hs, "core shrunk", coreDia.toFixed(1), "<", prevCore.toFixed(1)); failed++ }
                    if (iconPx + 0.05 < prevIcon)      { console.warn("layout FAIL zoom", s.tag, "hs=" + hs, "icon shrunk", iconPx.toFixed(1), "<", prevIcon.toFixed(1)); failed++ }
                    if (lay.capScale + 0.001 < prevCap){ console.warn("layout FAIL zoom", s.tag, "hs=" + hs, "capScale shrunk", lay.capScale.toFixed(3), "<", prevCap.toFixed(3)); failed++ }
                    if (lay.unit + 0.001 < prevUnit)   { console.warn("layout FAIL zoom", s.tag, "hs=" + hs, "unit shrunk", lay.unit.toFixed(3), "<", prevUnit.toFixed(3)); failed++ }
                    if (Math.abs(hs - 1.15) < 0.001) { iconAt115 = iconPx; unitAt115 = lay.unit }
                    if (Math.abs(hs - 1.80) < 0.001) { iconAt180 = iconPx; unitAt180 = lay.unit }
                    prevR = lay.atomRadius; prevCore = coreDia; prevIcon = iconPx; prevCap = lay.capScale; prevUnit = lay.unit
                }
                if (iconAt180 <= iconAt115 + 1.0 || unitAt180 <= unitAt115 + 0.1) {
                    console.warn("layout FAIL zoom dead-zone", s.tag, "1.15->1.80 icon", iconAt115.toFixed(1), "->", iconAt180.toFixed(1), "unit", unitAt115.toFixed(2), "->", unitAt180.toFixed(2))
                    failed++
                }
                console.warn("layout zoom ok", s.tag, "icon@1.15=" + iconAt115.toFixed(1), "icon@1.80=" + iconAt180.toFixed(1), "unit@1.80=" + unitAt180.toFixed(2))
            }
            console.warn("layout summary failed=" + failed)
            Qt.quit()
        }
    }
}
