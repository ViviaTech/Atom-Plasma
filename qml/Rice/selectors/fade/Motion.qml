import QtQuick
import Rice

// Fade: no travel. The ring lands on the new item where it is, fading in fast while it settles a few px onto it, and
// the one on the old item fades out round that item, opening a little as it goes. Snappy under a held key or D-pad
// (one ring landing, at most two leaving). The default.
// (Also a type, SelectorFade: a style of your own can be `SelectorFade { outMs: 260 }`.)
Item {
    id: m
    visible: false
    property real unit: 1                   // (given) one design px
    property int inMs: 110                  // the new ring: fully in
    property int settleMs: 200              //   and settled onto its item
    property real landFrom: 4               //   from this far off it (design px)
    property int outMs: 170                 // the old ring: gone
    property real leaveTo: 8                //   this far off its item by then
    property int settle: 140                // ms, for what reacts to the focus (a card's zoom)
    property url mark: ""                   // its own look (a Mark.qml), or the selector's ring
    property Item current: null
    readonly property var marks: [g0, g1, g2]
    readonly property bool moving: g0.busy || g1.busy || g2.busy

    component Ghost: Item {
        id: gh
        visible: false
        property real bx: 0                 // its item's box
        property real by: 0
        property real bw: 0
        property real bh: 0
        property real br: 0
        property real g: 0                  // how far it stands off it
        property double stamp: 0
        x: bx - g
        y: by - g
        readonly property real w: bw + 2 * g
        readonly property real h: bh + 2 * g
        readonly property real radius: br + g
        opacity: 0
        readonly property bool busy: oa.running || ga.running
        NumberAnimation { id: oa; target: gh; property: "opacity" }
        NumberAnimation { id: ga; target: gh; property: "g" }
        function put(r) { bx = r.x; by = r.y; bw = r.w; bh = r.h; br = r.radius }
        function run(a, to, ms, curve) {
            a.stop()
            if (ms <= 0 || Tokens.speed <= 0) { gh[a.property] = to; return }
            a.from = gh[a.property]; a.to = to; a.duration = Tokens.ms(ms); a.easing.type = curve; a.start()
        }
        function land(quick, inMs, settleMs, from) {
            if (quick) { run(oa, 1, 0); run(ga, 0, 0); return }
            g = from
            run(oa, 1, inMs, Easing.OutCubic)
            run(ga, 0, settleMs, Easing.OutQuart)
        }
        function leave(quick, outMs, to) {
            if (quick) { run(oa, 0, 0); run(ga, 0, 0); return }
            run(oa, 0, outMs, Easing.OutCubic)
            run(ga, g + to, outMs, Easing.OutCubic)
        }
    }
    Ghost { id: g0 }
    Ghost { id: g1 }
    Ghost { id: g2 }

    function near(o, r) { return Math.abs(o.bx - r.x) < 0.5 && Math.abs(o.by - r.y) < 0.5 && Math.abs(o.bw - r.w) < 0.5 && Math.abs(o.bh - r.h) < 0.5 }
    function spare() {      // a free ring, else the one that left first
        let best = null
        for (const o of marks) {
            if (o === current) continue
            if (!o.busy && o.opacity < 0.01) return o
            if (!best || o.stamp < best.stamp) best = o
        }
        return best
    }
    function moveTo(r, how) {
        const quick = how === "jump"
        const was = current
        if (was && !quick && was.opacity > 0.5 && near(was, r)) { was.put(r); return }      // (the same place: nothing to show)
        if (was) { was.stamp = Date.now(); was.leave(quick || how === "appear", outMs, leaveTo * unit) }
        const n = spare()
        n.leave(true)
        n.put(r)
        current = n
        n.land(quick, inMs, settleMs, landFrom * unit)
    }
    function follow(r, carry) {
        const c = current
        if (!c) return
        if (carry) {        // (the rings still leaving ride along: they're round items of the same content)
            const dx = r.x - c.bx, dy = r.y - c.by
            for (const o of marks) if (o !== c && o.opacity > 0) { o.bx += dx; o.by += dy }
        }
        c.put(r)
    }
    function hide() {
        if (!current) return
        current.stamp = Date.now()
        current.leave(false, outMs, leaveTo * unit)
        current = null
    }
}
