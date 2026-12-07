// Older Qt Widgets KCM page view matching guide/11-widgets-page.jpg & settings-final.html .ext.
// Explains KDE draws it with its older toolkit and offers a solid ink "Open it" pill -> kcmshell6.
import QtQuick
import QtQuick.Layouts
import AtomSkin 1.0
import AtomSettingsBackend 1.0
import "controls"

Item {
    id: widgetsPage

    required property var nav
    required property var pageData

    implicitWidth: 960
    implicitHeight: card.implicitHeight + 30

    Rectangle {
        id: card
        anchors {
            left: parent.left
            top: parent.top
            topMargin: 24
        }
        width: Math.min(parent.width, 1000)
        implicitHeight: Math.max(96, row.implicitHeight + 52)
        height: implicitHeight
        radius: 20
        color: Skin.panel ?? Qt.rgba(0.08, 0.08, 0.12, 0.52)
        border.width: 1
        border.color: Skin.rim ?? Qt.rgba(1, 1, 1, 0.11)

        RowLayout {
            id: row
            anchors {
                left: parent.left
                right: parent.right
                verticalCenter: parent.verticalCenter
                leftMargin: 28
                rightMargin: 28
            }
            spacing: 22

            Text {
                Layout.alignment: Qt.AlignVCenter
                text: "open_in_new"
                color: Skin.ink2 ?? "#a9b1d6"
                font.family: Skin.iconFont || "Material Symbols Rounded"
                font.pixelSize: 40
                font.variableAxes: ({ "opsz": 48, "wght": 400 })
            }

            Text {
                Layout.fillWidth: true
                Layout.alignment: Qt.AlignVCenter
                textFormat: Text.RichText
                wrapMode: Text.WordWrap
                lineHeight: 1.45
                color: Skin.ink2 ?? "#a9b1d6"
                font.family: Skin.uiFont || "Inter"
                font.pixelSize: 15
                text: {
                    const inkHex = String(Qt.lighter(Skin.ink ?? "#e6e8f0", 1)).slice(0, 7)
                    const extra = (widgetsPage.pageData && widgetsPage.pageData.id === "kcm_networkmanagement")
                        ? " Joining a network is on the bar's Control panel; this page edits connections."
                        : ""
                    return "<b style=\"color:" + inkHex + "\">KDE draws this page with its older toolkit</b>, so it opens in its own window, in KDE's look." + extra
                }
            }

            AtomPill {
                Layout.alignment: Qt.AlignVCenter
                nav: widgetsPage.nav
                fkey: "x:" + (widgetsPage.pageData ? widgetsPage.pageData.id : "")
                zone: "main"
                glyph: "open_in_new"
                text: "Open it"
                tip: "Open it"
                help: "In KDE's own window (kcmshell6)."
                primaryStyle: true
                onTriggered: {
                    if (widgetsPage.pageData && widgetsPage.pageData.id)
                        Host.openWidgetsPage(widgetsPage.pageData.id)
                }
            }
        }
    }
}
