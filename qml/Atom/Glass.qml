import QtQuick
import QtQuick.Effects
import QtQuick.Shapes
import QtQuick.Window

// The rice's one glass for every shell panel (the sheet, notification cards, the launcher's cards):
// obsidian over KWin's blur (BlurBehind on the window, set by whoever owns it), a breath of white light
// along the top, a hairline rim running rimA -> rimB like the bar's islands, and a soft neutral shadow.
// With a shader style (`glassStyle` "liquid" | "aurora", or `liquid`) and `pal` + `screenSize`, it is drawn by
// that style's shader instead, aligned to the wallpaper at `screenPos`: liquid = LiquidGlass's card material.
// Size it like a Rectangle. Colours are plain values: Glass knows nothing of palettes unless `liquid` is set.
Item {
    id: g
    property real radius: 24
    property color fill: "#12131a"
    property real fillAlpha: 0.8
    property color rimA: "white"
    property color rimB: "white"
    property real rimAlpha: 0.5
    property real sheen: 0.06               // the white light at the top (0 = none)
    property real lift: 1                   // 0..1: how far it stands off what's below (shadow strength)
    property bool liquid: false
    property string glassStyle: ""          // "liquid" | "aurora" (empty: standard obsidian/frost glass)
    property var pal: null
    property size screenSize: Qt.size(0, 0)
    property point screenPos: Qt.point(0, 0)
    readonly property string activeStyle: glassStyle !== "" ? glassStyle : (liquid ? "liquid" : "")
    readonly property bool liquidActive: activeStyle !== "" && !!pal && screenSize.width > 1 && screenSize.height > 1
    readonly property real shaderMode: activeStyle === "aurora" ? 1 : 0

    readonly property bool liquidCard: liquidActive && shaderMode < 0.5
    RectangularShadow {
        anchors.fill: parent
        visible: g.lift > 0.01
        radius: g.radius
        blur: g.liquidCard ? 36 : 34
        spread: g.liquidCard ? 0 : -6
        offset.y: g.liquidCard ? 16.5 : 10
        color: Qt.rgba(0, 0, 0, (g.liquidCard ? 0.08 : 0.42) * g.lift)
    }
    RectangularShadow {
        anchors.fill: parent
        visible: g.liquidCard && g.lift > 0.01
        radius: g.radius
        blur: 56
        offset.y: 26.4
        color: Qt.rgba(0, 0, 0, 0.08 * g.lift)
    }
    Rectangle {
        anchors.fill: parent
        visible: !g.liquidActive
        radius: g.radius
        color: Qt.rgba(g.fill.r, g.fill.g, g.fill.b, g.fillAlpha)
    }
    Rectangle {
        visible: !g.liquidActive && g.sheen > 0
        anchors { left: parent.left; right: parent.right; top: parent.top; margins: 1 }
        height: Math.min(parent.height * 0.4, 96)
        radius: Math.max(0, g.radius - 1)
        gradient: Gradient {
            GradientStop { position: 0; color: Qt.rgba(1, 1, 1, g.sheen) }
            GradientStop { position: 1; color: "transparent" }
        }
    }
    Shape {
        anchors.fill: parent
        visible: !g.liquidActive && g.width > 2 && g.height > 2
        preferredRendererType: Shape.CurveRenderer
        ShapePath {
            fillColor: "transparent"
            strokeWidth: 1
            strokeColor: "white"
            strokeGradient: LinearGradient {
                x1: 0; y1: 0; x2: g.width; y2: g.height * 0.3
                GradientStop { position: 0; color: Qt.rgba(g.rimA.r, g.rimA.g, g.rimA.b, g.rimAlpha) }
                GradientStop { position: 1; color: Qt.rgba(g.rimB.r, g.rimB.g, g.rimB.b, g.rimAlpha) }
            }
            PathRectangle {
                x: 0.5; y: 0.5
                width: Math.max(0, g.width - 1); height: Math.max(0, g.height - 1)
                radius: Math.max(0, g.radius - 0.5)
            }
        }
    }

    // Liquid glass (LiquidGlass.qml, the "card" material) or aurora (aurora_glass.frag): only while a
    // shader style is on. Liquid reads the screen-fitted wallpaper, mipmapped; aurora the frosted one.
    Loader {
        anchors.fill: parent
        active: g.liquidActive
        sourceComponent: g.shaderMode > 0.5 ? auroraComp : liquidComp
    }
    Component {
        id: liquidComp
        Item {
            id: lq
            readonly property var vals: g.pal && g.pal.values ? g.pal.values : ({})
            readonly property bool fitted: !!vals._wallFit
            Image {
                id: wallTex
                visible: false
                source: lq.fitted ? "file://" + lq.vals._wallFit : (g.pal && g.pal.wallpaper ? "file://" + g.pal.wallpaper : "")
                // the screen at its logical size: the card's frost and pull never read finer than that
                sourceSize: Qt.size(Math.ceil(g.screenSize.width), Math.ceil(g.screenSize.height))
                mipmap: true
                smooth: true
                cache: false
                asynchronous: true
            }
            LiquidGlass {
                anchors.fill: parent
                visible: g.width > 2 && g.height > 2
                material: "card"
                radius: Math.min(g.radius, Math.min(width, height) / 2)
                dark: !(g.pal && g.pal.light)
                backdrop: wallTex
                backdropRect: Qt.rect(0, 0, g.screenSize.width, g.screenSize.height)
                screenPos: g.screenPos
                viewport: g.screenSize
            }
        }
    }
    Component {
        id: auroraComp
        Item {
            id: au
            readonly property var vals: g.pal && g.pal.values ? g.pal.values : ({})
            readonly property bool hasFrost: !!vals._glassFull
            readonly property string frostSource: hasFrost ? "file://" + vals._glassFull : (g.pal && g.pal.wallpaper ? "file://" + g.pal.wallpaper : "")
            Item {
                id: gBlurHolder
                width: Math.max(1, Math.round(g.screenSize.width / 4))
                height: Math.max(1, Math.round(g.screenSize.height / 4))
                Image {
                    anchors.fill: parent
                    fillMode: Image.PreserveAspectCrop
                    asynchronous: true
                    smooth: true
                    source: au.frostSource
                    sourceSize.width: au.hasFrost ? 0 : 480
                    layer.enabled: !au.hasFrost
                    layer.effect: MultiEffect { autoPaddingEnabled: false; blurEnabled: true; blur: 1; blurMax: 64; saturation: 0.3 }
                    onStatusChanged: if (status === Image.Ready) Qt.callLater(() => gBlurSrc.scheduleUpdate())
                }
            }
            ShaderEffectSource {
                id: gBlurSrc
                sourceItem: gBlurHolder
                hideSource: true
                live: false
                smooth: true
            }
            onFrostSourceChanged: Qt.callLater(() => gBlurSrc.scheduleUpdate())
            Connections {
                target: g
                function onScreenSizeChanged() { Qt.callLater(() => gBlurSrc.scheduleUpdate()) }
            }
            Component.onCompleted: Qt.callLater(() => gBlurSrc.scheduleUpdate())
            ShaderEffect {
                anchors.fill: parent
                visible: g.width > 2 && g.height > 2
                fragmentShader: Prefs.auroraGlassShader
                readonly property size boxSize: Qt.size(width, height)
                readonly property point rectPos: g.screenPos
                readonly property size screenSize: g.screenSize
                readonly property real bevel: Math.min(18, Math.max(10, Math.min(width, height) * 0.14))
                readonly property real dpr: g.Window.window && g.Window.window.devicePixelRatio ? g.Window.window.devicePixelRatio : 1
                readonly property vector4d radii: Qt.vector4d(g.radius, g.radius, g.radius, g.radius)
                readonly property color tintColor: g.fill
                readonly property color rimA: g.rimA
                readonly property color rimB: g.rimB
                readonly property color rimC: g.pal ? g.pal.secondary : g.rimB
                readonly property real glassAlpha: 0.90
                readonly property real isLight: g.pal && g.pal.light ? 1 : 0
                readonly property real isJewel: 0
                readonly property real flatBottom: 0
                readonly property var blurTex: gBlurSrc
            }
        }
    }
}
