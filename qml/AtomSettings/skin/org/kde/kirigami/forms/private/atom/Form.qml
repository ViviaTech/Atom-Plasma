// Atom Kirigami.Form: open sanded-glass full-width form, left-aligned to match the Atom hero title,
// with zero narrow centered card island. Inherits FT.Form directly so `entries` and
// FormAlignmentGroup work identically to upstream KDE.
import QtQuick
import QtQuick.Layouts
import org.kde.kirigami.forms.private.templates as FT

FT.Form {
    id: root

    Layout.fillWidth: true
    __collapsed: true

    function expandInnerLayout() {
        if (root.children.length === 0)
            return
        const col = root.children[0]
        if (!col)
            return
        col.anchors.horizontalCenter = undefined
        col.anchors.left = root.left
        col.anchors.right = root.right
        col.anchors.top = root.top
        col.anchors.topMargin = 0
        col.spacing = 8
        col.width = Qt.binding(() => root.width)
    }

    onWidthChanged: expandInnerLayout()
    Component.onCompleted: expandInnerLayout()
}
