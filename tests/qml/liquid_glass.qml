import QtQuick
import QtQuick.Window

// Atom's Liquid Glass (qml/Atom/LiquidGlass.qml), each material once over a test picture, saved for
// tests/test_liquid_glass.py to hold against its golden image. LiquidGlass comes from THIS file's folder:
// the test copies it (and its .qsb) beside this file, because `import Atom` loads every Atom singleton,
// and some need Plasma (CI has none). It also keeps LiquidGlass honest: QtQuick alone.
//   qml6 <folder>/liquid_glass.qml -- <backdrop.png> <out.png>
Window {
    id: win
    readonly property var args: Qt.application.arguments.slice(Qt.application.arguments.indexOf("--") + 1)
    width: 480; height: 260
    visible: true
    color: "black"
    Image { id: back; visible: false; source: "file://" + win.args[0]; mipmap: true; smooth: true; cache: false }
    Image { anchors.fill: parent; source: "file://" + win.args[0]; smooth: true; cache: false }

    component Glass: LiquidGlass {
        backdrop: back
        backdropRect: Qt.rect(0, 0, win.width, win.height)
        screenPos: Qt.point(x, y)
        viewport: Qt.size(win.width, win.height)
    }
    // a clear lens, dark and light, with room for its shadow
    Glass { x: 10; y: 10; width: 220; height: 110; body: Qt.rect(20, 20, 180, 56) }
    Glass { x: 250; y: 10; width: 220; height: 110; body: Qt.rect(20, 20, 180, 56); dark: false; lean: Qt.vector3d(1, -1, 1) }
    // a bar notch in tinted glass, its body on past the bottom edge
    Glass { x: 20; y: 204; width: 200; height: 56; body: Qt.rect(0, 0, 200, 84); radii: Qt.vector4d(14, 14, 0, 0); restHeight: 56
            material: "tinted"; tintColor: "#7aa2f7"; pageColor: "#0b0c12" }
    // a card
    Glass { x: 260; y: 130; width: 200; height: 120; material: "card"; radius: 18 }

    Timer {
        interval: 600
        running: back.status === Image.Ready
        onTriggered: win.contentItem.grabToImage(r => { r.saveToFile(win.args[1]); Qt.quit() })
    }
    Timer { interval: 20000; running: true; onTriggered: { console.warn("liquid glass: timed out"); Qt.quit() } }
}
