import QtQuick
import Rice

// Glide: one ring that travels from item to item, its place, size and corners on critically damped springs (Rice
// Spring: never overshoots, keeps its speed when the focus moves on mid-way). Atom's selector up to 1.2.
// (Also a type, SelectorGlide: a style of your own can be `SelectorGlide { stiffness: 30 }`.)
Item {
    id: m
    visible: false
    property real unit: 1                   // (given) one design px
    property real stiffness: 22             // rad/s: about 2.4 / stiffness s to get 90% of the way
    property int settle: 300                // ms, for what reacts to the focus (a card's zoom)
    property url mark: ""                   // its own look (a Mark.qml), or the selector's ring
    readonly property QtObject current: mk
    readonly property var marks: [mk]
    readonly property bool moving: sx.moving || sy.moving || sw.moving || sh.moving || sr.moving || fader.running

    QtObject {
        id: mk
        readonly property real x: sx.value
        readonly property real y: sy.value
        readonly property real w: sw.value
        readonly property real h: sh.value
        readonly property real radius: sr.value
        property real opacity: 0
    }
    Spring { id: sx; stiffness: m.stiffness; epsilon: 0.25 }
    Spring { id: sy; stiffness: m.stiffness; epsilon: 0.25 }
    Spring { id: sw; stiffness: m.stiffness; epsilon: 0.25 }
    Spring { id: sh; stiffness: m.stiffness; epsilon: 0.25 }
    Spring { id: sr; stiffness: m.stiffness; epsilon: 0.25 }
    NumberAnimation { id: fader; target: mk; property: "opacity"; easing.type: Easing.OutCubic }

    function fadeTo(v, ms) {
        fader.stop()
        if (ms <= 0 || Tokens.speed <= 0) { mk.opacity = v; return }
        fader.from = mk.opacity; fader.to = v; fader.duration = Tokens.ms(ms); fader.start()
    }
    function aim(r) { sx.to = r.x; sy.to = r.y; sw.to = r.w; sh.to = r.h; sr.to = r.radius }
    function snap() { sx.jump(sx.to); sy.jump(sy.to); sw.jump(sw.to); sh.jump(sh.to); sr.jump(sr.to) }

    function moveTo(r, how) {
        const fresh = mk.opacity < 0.01          // nothing showing: it doesn't glide in from where it last was
        aim(r)
        if (how === "jump" || how === "appear" || fresh) snap()
        if (how === "appear" || (fresh && how !== "jump")) { mk.opacity = 0; fadeTo(1, 160) }
        else fadeTo(1, 0)
    }
    function follow(r, carry) {
        if (carry) {        // (in lockstep with the content: a glide under way keeps going, from where it is now)
            sx.value += r.x - sx.to; sy.value += r.y - sy.to; sw.value += r.w - sw.to; sh.value += r.h - sh.to
            sr.value += r.radius - sr.to
        }
        aim(r)
        if (mk.opacity < 0.01) snap()
    }
    function hide() { fadeTo(0, 180) }
}
