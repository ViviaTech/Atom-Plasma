import QtQuick

// One layer of a Selector: each of its style's marks drawn by the style's look (part "glow" under the page's content,
// "ring" over it, or "both" in one layer), in the coordinates the page placed them in. Whatever the page puts inside
// rides on the CURRENT mark (the mark on the focused item), sized to it and fading with it: the Theme page's
// wallpaper name.
Item {
    id: sl
    required property Item selector
    property string part: "ring"                // glow | ring | both
    property color ink: "#ffffff"               // the ring
    property real line: 2.5                     // its width
    property color glow: "transparent"          // the soft light round it
    property real blur: 30
    property real spread: 2
    property color hairline: "transparent"      // a fine line just inside the ring (Atom Settings)
    default property alias extras: onCurrent.data

    Repeater {
        model: sl.selector.marks
        Loader {
            required property var modelData
            source: sl.selector.markUrl
            onLoaded: { item.look = sl; item.mark = modelData }
        }
    }
    Item {
        id: onCurrent
        readonly property var m: sl.selector.current
        x: m ? m.x : 0
        y: m ? m.y : 0
        width: m ? Math.max(0, m.w) : 0
        height: m ? Math.max(0, m.h) : 0
        opacity: m ? m.opacity : 0
        visible: opacity > 0.01
    }
}
