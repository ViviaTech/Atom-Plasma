import QtQuick
import QtQuick.Window
import Atom

// A look at Atom's Liquid Glass (qml/Atom/LiquidGlass.qml) over a screen's wallpaper, at the screen's
// own size: the bar's notch islands, buttons from 64 to 32 px, and a card. Drag the glass around;
// the rim light leans towards the pointer. D: dark / light glass. Esc: quit.
// Run it through preview.py, which finds the main screen's wallpaper (and can save a shot).
//
//   qml6 -I qml tools/glass/preview.qml -- <wallpaper> <width> <height> <dark 0|1> [shot.png]
Window {
    id: win
    readonly property var args: Qt.application.arguments.slice(Qt.application.arguments.indexOf("--") + 1)
    readonly property string wall: args[0] || ""
    readonly property string shot: args[4] || ""
    property bool dark: args[3] !== "0"
    width: Number(args[1] || 1600)
    height: Number(args[2] || 900)
    visible: true
    color: "black"
    title: "Liquid glass"

    // what lies behind every glass: the wallpaper, mipmapped (the glass reads it blurred by mip level)
    Image {
        id: wallTex
        visible: false
        source: win.wall ? "file://" + win.wall : ""
        mipmap: true
        smooth: true
        cache: false
    }
    Image {
        anchors.fill: parent
        source: win.wall ? "file://" + win.wall : ""
        fillMode: Image.PreserveAspectCrop
        smooth: true
        cache: false
    }

    // the pointer, for the rim light's lean
    property point pointer: Qt.point(-1, -1)
    HoverHandler { onPointChanged: win.pointer = point.position }

    component Glass: LiquidGlass {
        dark: win.dark
        backdrop: wallTex
        backdropRect: Qt.rect(0, 0, win.width, win.height)
        viewport: Qt.size(win.width, win.height)
        // the rim light leans towards the pointer
        lean: win.pointer.x < 0 ? Qt.vector3d(0, -1, 0)
            : Qt.vector3d(win.pointer.x - screenPos.x - body.x - body.width / 2, win.pointer.y - screenPos.y - body.y - body.height / 2, 1)
    }
    component Label: Text {
        anchors.centerIn: parent
        color: win.dark ? "white" : "#111111"
        font.pixelSize: Math.round(parent.height * 0.36)
        font.weight: Font.Medium
    }

    // ---- the bar: notch islands flush with the bottom, launcher and clock flush with the corners
    readonly property real barH: 52
    readonly property real r: 14
    readonly property var islands: [
        { x: 0, w: 64, l: 0, rr: r }, { x: 80, w: 420, l: r, rr: r },
        { x: width - 600, w: 160, l: r, rr: r }, { x: width - 424, w: 248, l: r, rr: r }, { x: width - 160, w: 160, l: r, rr: 0 }]
    Repeater {
        model: win.islands
        Glass {
            required property var modelData
            // the body goes on past the screen's edges, so no rim shows along them
            readonly property real ext: 24
            x: modelData.x; y: win.height - win.barH; width: modelData.w; height: win.barH
            screenPos: Qt.point(x, y)
            body: Qt.rect(modelData.l > 0 ? 0 : -ext, 0, width + (modelData.l > 0 ? 0 : ext) + (modelData.rr > 0 ? 0 : ext), height + ext)
            radii: Qt.vector4d(modelData.l > 0 ? modelData.l : win.r, modelData.rr > 0 ? modelData.rr : win.r, 0, 0)
            restHeight: win.barH
        }
    }

    // ---- buttons: drag them over the wallpaper
    Repeater {
        model: [{ h: 64, w: 240, t: "Liquid glass" }, { h: 48, w: 140, t: "Button" }, { h: 40, w: 112, t: "Smaller" }, { h: 32, w: 32, t: "" }]
        Item {
            id: btn
            required property var modelData
            required property int index
            // room for the drop shadow below and around
            readonly property real pad: Math.round(modelData.h * 0.5)
            x: win.width * 0.30 + index * 280 - pad
            y: win.height * 0.42 - pad
            width: modelData.w + 2 * pad
            height: modelData.h + 3 * pad
            Glass {
                anchors.fill: parent
                screenPos: Qt.point(btn.x, btn.y)
                body: Qt.rect(btn.pad, btn.pad, btn.modelData.w, btn.modelData.h)
                Item {
                    x: btn.pad; y: btn.pad; width: btn.modelData.w; height: btn.modelData.h
                    Label { text: btn.modelData.t }
                }
            }
            DragHandler { target: btn }
        }
    }

    // ---- a card (a panel)
    Item {
        id: card
        x: win.width * 0.58
        y: win.height * 0.10
        width: 420; height: 260
        Glass {
            anchors.fill: parent
            material: "card"
            radius: 24
            screenPos: Qt.point(card.x, card.y)
            Text {
                x: 28; y: 24
                color: win.dark ? "white" : "#111111"
                font.pixelSize: 26; font.weight: Font.DemiBold
                text: "A card"
            }
            Text {
                x: 28; y: 66; width: parent.width - 56
                color: win.dark ? Qt.rgba(1, 1, 1, 0.72) : Qt.rgba(0, 0, 0, 0.62)
                font.pixelSize: 16; wrapMode: Text.Wrap
                text: "A panel's glass: a frost over the wallpaper, a steep pull at the rim, and a hairline. Drag it over the bright parts."
            }
        }
        DragHandler { target: card }
    }

    Shortcut { sequence: "D"; onActivated: win.dark = !win.dark }
    Shortcut { sequence: "Esc"; onActivated: Qt.quit() }
    Timer {
        interval: 1500
        running: win.shot !== "" && wallTex.status === Image.Ready
        onTriggered: win.contentItem.grabToImage(r => { r.saveToFile(win.shot); Qt.quit() })
    }
}
