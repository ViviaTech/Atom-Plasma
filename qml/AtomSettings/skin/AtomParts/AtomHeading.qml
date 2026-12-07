// Atom Settings section heading: Hubot Sans 24px (wght 600, wdth 108) matching settings-final.html .sec.
// Strips trailing colons from KDE section labels; no ruled lines.
import QtQuick
import AtomSkin 1.0

Text {
    id: heading

    property string title: ""
    property string subtitle: ""
    property real topSpace: 34
    property real bottomSpace: 6

    text: {
        const clean = String(heading.title || "").replace(/:\s*$/, "").trim()
        return clean
    }
    visible: text.length > 0
    color: Skin.ink ?? "#e6e8f0"
    font.family: Skin.wideFont || "Hubot Sans"
    font.pixelSize: 24
    font.weight: Font.DemiBold
    font.variableAxes: ({ "wdth": 108, "wght": 600 })
    lineHeight: 1.08
    wrapMode: Text.WordWrap
    topPadding: heading.topSpace
    bottomPadding: heading.bottomSpace
    Accessible.role: Accessible.Heading
}
