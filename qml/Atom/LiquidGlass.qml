import QtQuick
import QtQuick.Window

// Atom's Liquid Glass: one surface of it (a bar island, a button, a panel), drawn by liquid_glass.frag.
//
// Two materials, as Liquid Glass UI tunes them (github.com/bilalgursen/liquid-glass, MIT):
//   "lens"  controls: what lies behind bends inwards near the rim with a faint colour split, under a
//           60% tint; a studio light on the rim, a fresnel glow, a darker top reflection, inner
//           shading, a warm caustic at the bottom, and a rim that mirrors the colours around it.
//   "card"  panels: a steep pull towards the centre right at the rim, under a 3 px frost, 1.5x
//           saturated, behind a heavy tint (85% white; dark: 62% of #282828 with a white hairline
//           just inside the rim and a faint black outline on the edge). No light.
//   "tinted" a control in a colour of its own (tintColor): the colour thins a little towards the
//           rim and takes the lens's light; nothing shows through and the rim mirrors nothing.
// Every optic is scaled on the glass's rest height (unit = restHeight / 120 logical px), so the look
// is the same at every size and density.
//
// It reads what lies behind it from `backdrop`, a MIPMAPPED picture (Image { mipmap: true }) lying
// at `backdropRect` on the screen; `screenPos` says where this item is on that screen. The rim's
// mirror reads `surroundings` (the backdrop unless told). Size it like any item; `body` is the glass
// inside it (by default all of it). A body may reach past the item: a notch flush with a screen edge
// carries its body on past that edge, so that side shows no rim. Where the item reaches past the
// body, the glass casts its drop shadow.
ShaderEffect {
    id: lg

    // ---- the glass
    property rect body: Qt.rect(0, 0, width, height)
    // corner radii, logical px: top left, top right, bottom right, bottom left (a pill by default)
    property real radius: Math.min(body.width, body.height) / 2
    property vector4d radii: Qt.vector4d(radius, radius, radius, radius)
    // the height every optic is scaled on (a notch: its height on screen, not its body's)
    property real restHeight: body.height
    property string material: "lens"
    readonly property bool card: material === "card"
    readonly property bool tinted: material === "tinted"
    // on a dark page the glass is dark
    property bool dark: true
    property color tintColor: card ? (dark ? "#282828" : "#ffffff") : (dark ? "#000000" : "#ffffff")
    // how much of the tint covers what shows through (0 = clear, 1 = solid)
    property real tintAmount: card ? (dark ? 0.62 : 0.85) : 0.6
    // what an empty picture shows (the page colour)
    property color pageColor: dark ? "#000000" : "#ffffff"
    // x the lighting (0..3); x the drop shadow; the frost's deviation (logical px, 0 = sharp)
    property real light: card ? 0 : 1
    property real shadow: card ? 0 : 1
    property real frost: card ? 3 : 0
    // a hairline just inside the rim and an outline on the very edge (alpha 0 = none)
    property color lineColor: "#ffffff"
    property real lineAlpha: card && dark ? 0.45 : 0
    property real lineWidth: 0.95
    property color outlineColor: "#000000"
    property real outlineAlpha: card && dark ? 0.17 : 0
    property real outlineWidth: 0.1
    // the rim light leans towards a direction (x, y: y down) by z (0..1; 0 = the studio light alone)
    property vector3d lean: Qt.vector3d(0, -1, 0)

    // ---- where it is and what lies behind it
    property var backdrop: null
    property rect backdropRect: Qt.rect(0, 0, 1, 1)
    property var surroundings: backdrop
    property rect surroundingsRect: backdropRect
    property point screenPos: Qt.point(0, 0)
    // the screen's logical size: a card's pull at the rim is a share of it
    property size viewport: Qt.size(1920, 1080)

    // ---- the material's own numbers (the reference's tuning; change with care)
    readonly property var optics: tinted ? ({
        bendMode: 2, refraction: 0, radial: 0, magnify: 0, dispersion: 0,
        blurCenter: 0, blurEdge: 0, bendCurve: 1.6, bendDepth: 1, saturation: 1, frostEdge: 1,
    }) : card ? ({
        bendMode: 1, refraction: 44, radial: 0.065, magnify: 0, dispersion: 0,
        blurCenter: 0.35, blurEdge: 2.2, bendCurve: 12, bendDepth: 0.7, saturation: 1.5, frostEdge: 1,
    }) : ({
        bendMode: 0, refraction: 44, radial: 0, magnify: 0, dispersion: 0.12,
        blurCenter: 0.35, blurEdge: 2.2, bendCurve: 1.6, bendDepth: 1, saturation: 1, frostEdge: 1,
    })

    fragmentShader: Qt.resolvedUrl("liquid_glass.frag.qsb")

    // ---- what the shader takes (names match liquid_glass.frag)
    readonly property size itemSize: Qt.size(width, height)
    readonly property point itemPos: screenPos
    readonly property real unit: Math.max(1, restHeight) / 120
    readonly property real dpr: Window.window && Window.window.devicePixelRatio ? Window.window.devicePixelRatio : 1
    readonly property real hx: body.width / 2
    readonly property real hy: body.height / 2
    readonly property point center: Qt.point((body.x + hx) / unit, (body.y + hy) / unit)
    readonly property size halfSize: Qt.size(Math.max(hx / unit, 0.5), Math.max(hy / unit, 0.5))
    // A pill when every corner is as round as it can be. Glass with squarer corners keeps its bevel
    // within them (shading bands would meet in diagonal seams) but bends as deep as a pill, following
    // corners at least as round as that band.
    readonly property bool pill: Math.min(radii.x, radii.y, radii.z, radii.w) >= Math.min(hx, hy) - 0.5
    readonly property real bevel: Math.max(2, pill ? 50.4 : Math.min(50.4, Math.max(radii.x, radii.y, radii.z, radii.w) / unit * 1.2))
    readonly property real band: pill ? 0 : 50.4 * 0.35 * optics.bendDepth
    function cornerU(r) { return Math.max(0, Math.min(r, hx - 0.5, hy - 0.5)) / unit }
    function fieldU(c) { return Math.min(Math.max(c, band), Math.max(0, (Math.min(hx, hy) - 0.5) / unit)) }
    readonly property vector4d corners: Qt.vector4d(cornerU(radii.x), cornerU(radii.y), cornerU(radii.z), cornerU(radii.w))
    readonly property vector4d fieldCorners: Qt.vector4d(fieldU(corners.x), fieldU(corners.y), fieldU(corners.z), fieldU(corners.w))

    readonly property real bendMode: optics.bendMode
    readonly property real refraction: optics.refraction
    readonly property real magnify: optics.magnify
    readonly property real dispersion: optics.dispersion
    readonly property real blurCenter: optics.blurCenter
    readonly property real blurEdge: optics.blurEdge
    readonly property size radial: Qt.size(optics.radial * viewport.width / unit, optics.radial * viewport.height / unit)
    readonly property real bendCurve: optics.bendCurve
    readonly property real edgeBand: 0.35 * optics.bendDepth
    readonly property real frostBlur: Math.max(0, frost) / unit
    readonly property real frostEdge: optics.frostEdge
    readonly property real frostMix: 1
    readonly property real saturation: optics.saturation
    readonly property vector4d tint: Qt.vector4d(tintColor.r, tintColor.g, tintColor.b, Math.max(0, Math.min(1, tintAmount)))
    readonly property real edgeClear: 0.2
    readonly property vector4d surface: Qt.vector4d(pageColor.r, pageColor.g, pageColor.b, 1)

    readonly property real strength: Math.max(Math.min(light, 3), 0)
    readonly property real rim: 0.55 * strength
    readonly property real rimWidth: 1
    readonly property real fresnel: 0.02
    readonly property real inner: 0.1 * strength
    readonly property real topReflection: 0.3 * strength
    readonly property real topBase: 0.02 * strength
    readonly property real caustic: 0.08 * strength
    readonly property point lightDir: {
        const l = Math.hypot(lean.x, lean.y)
        return l > 1e-6 ? Qt.point(lean.x / l, lean.y / l) : Qt.point(0, -1)
    }
    readonly property real lightMix: Math.max(0, Math.min(1, lean.z))

    // The rim mirrors its surroundings in full while the tint covers no more than 60%, less as it
    // grows, and not at all once the glass is its own colour; unlit glass mirrors nothing.
    readonly property real clearness: tinted ? 0 : Math.max(0, Math.min(1, (1 - tintAmount) / 0.4))
    readonly property real mirrorAmount: strength * clearness > 1e-3 ? strength * clearness : 0
    // how far the rim's edge looks: 0.55 x the glass's height, 24..96 px
    readonly property real reached: Math.max(24, Math.min(96, restHeight * 0.55))
    readonly property vector4d mirror: Qt.vector4d(mirrorAmount, 0.7 * mirrorAmount,
        0.58 * Math.max(1, Math.min(hx, hy, reached)) / unit, 0.65)
    readonly property vector4d seen: Qt.vector4d(0.25, 0.35, 0.4, 1.8)
    readonly property size bounce: Qt.size(0.6, clearness)
    readonly property real mirrorFall: 1
    readonly property real mirrorSoft: reached / unit
    readonly property real mirrorReach: mirrorAmount > 0 ? reached / unit : 0
    readonly property size underCount: Qt.size(0.08, 0.24)

    readonly property vector4d line: Qt.vector4d(lineColor.r, lineColor.g, lineColor.b, lineAlpha)
    readonly property real lineSize: lineAlpha > 0 ? (lineWidth + (outlineAlpha > 0 ? outlineWidth : 0)) / unit : 0
    readonly property vector4d outline: Qt.vector4d(outlineColor.r, outlineColor.g, outlineColor.b, outlineAlpha)
    readonly property real outlineSize: outlineAlpha > 0 ? outlineWidth / unit : 0

    readonly property real shadowAmount: 0.066 * Math.max(0, shadow)
    readonly property real shadowSoft: 20.4
    readonly property real shadowOffset: 11
    readonly property real shadowFlush: 0

    readonly property var backTex: backdrop
    readonly property var aroundTex: surroundings
    readonly property rect backRect: backdropRect
    readonly property rect aroundRect: surroundingsRect
}
