import QtQuick
import QtCore

// The selector: the highlight that marks where the keys', the pad's or the pointer's focus is. A page keeps ONE and
// tells it where the focus is (place); SelectorLayers draw it (a glow under the content, the ring over it, or both).
// How it gets from item to item is the STYLE's (settings selector.style, Prefs.selectorStyle, rice.py selector NAME):
//   qml/Rice/selectors/<id>/                  built in: fade (the default), glide
//   ~/.config/atom-plasma/selectors/<id>/     your own (a built-in id always means the built-in one)
// each a selector.json (name, description) and a Motion.qml; the contract is in qml/Rice/selectors/README.md.
// A style that fails to load falls back to fade (one warning).
//
//   Selector { id: sel; style: Prefs.selectorStyle; unit: page.d(1) }
//   sel.place({ x, y, w, h, radius }, how, item, sub, carry)
//       how    "key" | "pointer" (moved there), "jump" (just be there), "appear" (show up there: it was out of sight)
//       item   what has the focus (+ sub: which of its parts, a grid's tile): the same item and part again is the
//              same focus MOVING (a scroll, a layout): the selector stays glued to it, in every style
//       carry  (that move) also carry the rest of the style's marks along (they're in the same scrolling content)
//   sel.hide()
//   SelectorLayer { selector: sel; part: "ring"; ink: fg; glow: C.alpha(primary, 0.55) }
Item {
    id: sel
    visible: false
    property string style: "fade"
    property real unit: 1                   // one design px (the page's d(1)): the style's sizes are in these
    readonly property var builtins: ["fade", "glide"]
    readonly property string home: String(StandardPaths.writableLocation(StandardPaths.HomeLocation)).replace(/^file:\/\//, "")
    property bool failed: false
    onStyleChanged: failed = false
    readonly property string styleId: !failed && /^[a-z0-9-]+$/.test(style) ? style : "fade"
    readonly property url motionUrl: builtins.indexOf(styleId) >= 0 ? Qt.resolvedUrl("selectors/" + styleId + "/Motion.qml")
                                     : "file://" + home + "/.config/atom-plasma/selectors/" + styleId + "/Motion.qml"

    readonly property Item motion: loader.status === Loader.Ready ? loader.item : null
    readonly property var marks: motion ? motion.marks : []
    readonly property var current: motion ? motion.current : null      // the mark on the focused item (page extras ride it)
    readonly property bool moving: !!motion && motion.moving
    readonly property int settle: motion ? motion.settle : 150         // ms: for what reacts to the focus (a card's zoom)
    readonly property url markUrl: motion && String(motion.mark) !== "" ? motion.mark : Qt.resolvedUrl("SelectorMark.qml")
    property bool shown: false

    property var lastRect: null
    property var lastItem: null
    property int lastSub: -1
    function place(r, how, item, sub, carry) {
        if (!r || !(r.w > 0) || !(r.h > 0)) return
        const rr = { x: r.x, y: r.y, w: r.w, h: r.h, radius: Math.max(0, r.radius || 0) }
        const it = item === undefined ? null : item, s = sub === undefined ? -1 : sub
        const same = shown && it === lastItem && s === lastSub
        lastRect = rr; lastItem = it; lastSub = s
        shown = true
        if (!motion) return
        if (same && how !== "jump" && how !== "appear") motion.follow(rr, carry !== false)
        else motion.moveTo(rr, how || "key")
    }
    function hide() {
        if (!shown) return
        shown = false
        lastItem = null; lastSub = -1
        if (motion) motion.hide()
    }

    Loader {
        id: loader
        source: sel.motionUrl
        onStatusChanged: {
            if (status !== Loader.Error) return
            if (sel.styleId !== "fade") console.warn("Atom selector: the style \"" + sel.style + "\" didn't load (" + sel.motionUrl + "): using fade")
            sel.failed = true
        }
        onLoaded: {
            item.unit = Qt.binding(() => sel.unit)
            if (sel.shown && sel.lastRect) item.moveTo(sel.lastRect, "jump")      // (a new style takes over where the focus is)
        }
    }
}
