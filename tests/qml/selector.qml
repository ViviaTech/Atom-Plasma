import QtQuick
import Rice

// Rice Selector with each built-in style, a missing style (falls back to fade) and a user's own (HOME given by the
// test: ~/.config/atom-plasma/selectors/mine = SelectorFade with its own timing). Prints "sel <what> <json>" lines,
// then quits (tests/test_selector.py).
Item {
    id: top
    width: 800; height: 600
    Item { id: a }
    Item { id: b }
    Selector { id: fade; style: "fade" }
    Selector { id: glide; style: "glide" }
    Selector { id: nope; style: "nope" }
    Selector { id: mine; style: "mine" }
    SelectorLayer { selector: fade; part: "both"; anchors.fill: parent; Item { objectName: "extra" } }
    function say(what, s) {
        const ms = (s.marks || []).map(o => ({ x: Math.round(o.x), y: Math.round(o.y), w: Math.round(o.w), h: Math.round(o.h), o: Math.round(o.opacity * 100) / 100 }))
        const c = s.current
        console.log("sel " + what + " " + JSON.stringify({ moving: s.moving, cur: c ? { x: Math.round(c.x), y: Math.round(c.y), w: Math.round(c.w), o: Math.round(c.opacity * 100) / 100 } : null, marks: ms }))
    }
    readonly property var r1: ({ x: 10, y: 20, w: 100, h: 50, radius: 8 })
    readonly property var r2: ({ x: 300, y: 20, w: 120, h: 60, radius: 8 })
    readonly property var r2down: ({ x: 300, y: 70, w: 120, h: 60, radius: 8 })
    property int step: 0
    Timer {
        interval: 450; repeat: true; running: true
        onTriggered: {
            const s = top.step++
            if (s === 0) {
                for (const x of [fade, glide]) x.place(top.r1, "jump", a)
                top.say("fade-jump", fade); top.say("glide-jump", glide)
                for (const x of [fade, glide]) x.place(top.r2, "key", b)
                top.say("fade-moving", fade); top.say("glide-moving", glide)
                console.log("sel styles " + JSON.stringify({ nope: nope.styleId, mine: mine.styleId, mineOut: mine.motion ? mine.motion.outMs : -1, fadeOut: fade.motion ? fade.motion.outMs : -1 }))
            } else if (s === 1) {
                top.say("fade-moved", fade); top.say("glide-moved", glide)
                for (const x of [fade, glide]) x.place(top.r2down, "key", b)     // the same item, moved: glued
                top.say("fade-follow", fade); top.say("glide-follow", glide)
            } else if (s === 2) {
                for (const x of [fade, glide]) x.hide()
            } else {
                top.say("fade-hidden", fade); top.say("glide-hidden", glide)
                Qt.quit()
            }
        }
    }
}
