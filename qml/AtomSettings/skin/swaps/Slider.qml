// Atom Slider swap (inherits QtQuick.Templates.Slider directly):
// - Horizontal: Atom tick ruler glass capsule (ticks every 21px, bright vertical handle bar;
//   no value text inside so we never duplicate a KCM's sibling Label/SpinBox).
// - Vertical: clean thin glass track + bright handle.
import QtQuick
import QtQuick.Templates as T
import AtomSkin 1.0

T.Slider {
    id: control

    readonly property real atomLensRadius: control.horizontal ? 16 : 8

    hoverEnabled: true
    wheelEnabled: true
    snapMode: T.Slider.SnapOnRelease

    leftPadding: control.horizontal ? 20 : 6
    rightPadding: control.horizontal ? 20 : 6
    topPadding: control.horizontal ? 8 : 12
    bottomPadding: control.horizontal ? 8 : 12

    implicitWidth: control.horizontal ? 320 : 28
    implicitHeight: control.horizontal ? 54 : 180

    background: Item {
        id: bgItem
        anchors.fill: parent
        opacity: control.enabled ? 1.0 : 0.45

        // Horizontal Atom tick ruler capsule
        Rectangle {
            visible: control.horizontal
            anchors.fill: parent
            radius: 16
            color: (control.hovered || control.pressed)
                ? (Skin.glass2 ?? Qt.rgba(1, 1, 1, 0.11))
                : (Skin.glass ?? Qt.rgba(1, 1, 1, 0.07))
            border.width: 1
            border.color: Skin.rim ?? Qt.rgba(1, 1, 1, 0.11)

            Behavior on color { ColorAnimation { duration: 140 } }

            Canvas {
                id: tickCanvas
                anchors {
                    left: parent.left
                    right: parent.right
                    verticalCenter: parent.verticalCenter
                    leftMargin: control.leftPadding
                    rightMargin: control.rightPadding
                }
                height: 22

                readonly property real pos: control.visualPosition
                readonly property color inkCol: Skin.ink ?? "#e6e8f0"
                onPosChanged: requestPaint()
                onInkColChanged: requestPaint()
                onWidthChanged: requestPaint()

                onPaint: {
                    const ctx = getContext("2d")
                    ctx.clearRect(0, 0, width, height)
                    if (width <= 2) return
                    const c = Qt.lighter(inkCol, 1)
                    const activeX = pos * width
                    const step = 21
                    for (let x = 0; x <= width + 0.5; x += step) {
                        const lit = control.mirrored ? (x >= activeX) : (x <= activeX)
                        ctx.fillStyle = Qt.rgba(c.r, c.g, c.b, lit ? 0.92 : 0.30)
                        ctx.fillRect(Math.round(x), 4, 1.5, height - 8)
                    }
                }
            }
        }

        // Vertical fallback track
        Rectangle {
            visible: !control.horizontal
            anchors.horizontalCenter: parent.horizontalCenter
            y: control.topPadding
            width: 6
            height: control.availableHeight
            radius: 3
            color: Skin.glass2 ?? Qt.rgba(1, 1, 1, 0.14)

            Rectangle {
                anchors.left: parent.left
                anchors.right: parent.right
                y: control.visualPosition * parent.height
                height: parent.height - y
                radius: 3
                color: Skin.primary ?? "#7aa2f7"
            }
        }
    }

    handle: Rectangle {
        x: control.horizontal
            ? (control.leftPadding + control.visualPosition * (control.availableWidth - width))
            : ((control.width - width) / 2)
        y: control.horizontal
            ? ((control.height - height) / 2)
            : (control.topPadding + control.visualPosition * (control.availableHeight - height))
        width: control.horizontal ? 3 : 16
        height: control.horizontal ? 28 : 16
        radius: control.horizontal ? 1.5 : 8
        color: Skin.ink ?? "#e6e8f0"
        opacity: control.enabled ? 1.0 : 0.45
    }
}
