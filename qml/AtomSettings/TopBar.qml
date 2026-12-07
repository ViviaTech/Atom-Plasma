// Top bar matching studies/settings-final.html & guide/01-14:
// x=34, right=22, y=22, h=44; 34x34 primary->tertiary jewel + glow; "Settings" Hubot Sans 21px;
// 330x42 radius 21 search pill; 34x34 circular glass minimize/maximize/close buttons;
// drag-to-move window + double-click maximize/restore.
import QtQuick
import QtQuick.Window
import QtQuick.Layouts
import QtQuick.Effects
import AtomSkin 1.0
import Rice
import "controls"

Item {
    id: topBar

    required property Window hostWindow
    required property var nav
    property string searchText: ""
    property bool searchTyping: false

    signal searchEdited(string text)
    signal searchStarted()
    signal searchSubmitted(string key)
    signal searchCleared()
    signal closeRequested()

    readonly property alias searchField: searchInput
    readonly property alias searchMark: searchFocusMark

    height: 44

    function focusSearchInput(appendChar) {
        if (appendChar && appendChar.length > 0)
            searchInput.text = searchInput.text + appendChar
        searchInput.forceActiveFocus()
        searchInput.cursorPosition = searchInput.text.length
        topBar.searchStarted()
    }

    function blurSearchInput() {
        searchInput.focus = false
    }

    function clearSearchInput() {
        searchInput.text = ""
        searchInput.focus = false
    }

    // Window drag & double-click maximize/restore on empty top bar space
    MouseArea {
        anchors.fill: parent
        acceptedButtons: Qt.LeftButton
        onPressed: {
            if (topBar.hostWindow)
                topBar.hostWindow.startSystemMove()
        }
        onDoubleClicked: {
            if (!topBar.hostWindow) return
            if (topBar.hostWindow.visibility === Window.Maximized)
                topBar.hostWindow.showNormal()
            else
                topBar.hostWindow.showMaximized()
        }
    }

    RowLayout {
        anchors.fill: parent
        spacing: 14

        // 34x34 jewel with primary -> tertiary gradient + soft primary glow
        Item {
            Layout.preferredWidth: 34
            Layout.preferredHeight: 34
            Layout.alignment: Qt.AlignVCenter

            RectangularShadow {
                anchors.fill: jewelCircle
                radius: 17
                blur: 18
                color: C.alpha(Skin.primary ?? "#7aa2f7", 0.45)
            }

            Rectangle {
                id: jewelCircle
                anchors.fill: parent
                radius: 17
                gradient: Gradient {
                    orientation: Gradient.Horizontal
                    GradientStop { position: 0; color: Skin.primary ?? "#7aa2f7" }
                    GradientStop { position: 1; color: Skin.tertiary ?? "#bb9af7" }
                }
            }
        }

        // "Settings" Hubot Sans 21px weight 600 wdth 112
        Text {
            Layout.alignment: Qt.AlignVCenter
            text: "Settings"
            color: Skin.ink ?? "#e6e8f0"
            font.family: Skin.wideFont || "Hubot Sans"
            font.pixelSize: 21
            font.weight: Font.DemiBold
            font.variableAxes: ({ "wdth": 112, "wght": 600 })
        }

        Item { Layout.fillWidth: true }

        // Search pill (330x42, radius 21)
        Item {
            id: searchBox
            Layout.preferredWidth: 330
            Layout.preferredHeight: 42
            Layout.alignment: Qt.AlignVCenter

            Rectangle {
                anchors.fill: parent
                radius: 21
                color: (searchFocusMark.hovered || topBar.searchTyping)
                    ? (Skin.glass2 ?? Qt.rgba(1, 1, 1, 0.12))
                    : (Skin.glass ?? Qt.rgba(1, 1, 1, 0.07))
                border.width: topBar.searchTyping ? 1.5 : 1
                border.color: topBar.searchTyping ? (Skin.ink ?? "#e6e8f0") : (Skin.rim ?? Qt.rgba(1, 1, 1, 0.11))

                Behavior on color { ColorAnimation { duration: 140 } }
            }

            FocusMark {
                id: searchFocusMark
                anchors.fill: parent
                nav: topBar.nav
                fkey: "t:search"
                zone: "top"
                actionKind: "search"
                tip: "Search"
                help: "Every page and every single setting. Just start typing."
                lensRadius: 21
                onActivated: topBar.focusSearchInput("")
            }

            RowLayout {
                anchors {
                    fill: parent
                    leftMargin: 16
                    rightMargin: 12
                }
                spacing: 10

                Text {
                    Layout.alignment: Qt.AlignVCenter
                    text: "search"
                    color: Skin.ink2 ?? "#a9b1d6"
                    font.family: Skin.iconFont || "Material Symbols Rounded"
                    font.pixelSize: 20
                    font.variableAxes: ({ "opsz": 24, "wght": 400 })
                }

                Item {
                    Layout.fillWidth: true
                    Layout.fillHeight: true

                    Text {
                        anchors.verticalCenter: parent.verticalCenter
                        anchors.left: parent.left
                        visible: searchInput.text.length === 0
                        text: "Type to search"
                        color: Skin.ink2 ?? "#a9b1d6"
                        font.family: Skin.uiFont || "Inter"
                        font.pixelSize: 15
                        font.weight: Font.Medium
                    }

                    TextInput {
                        id: searchInput
                        anchors {
                            left: parent.left
                            right: parent.right
                            verticalCenter: parent.verticalCenter
                        }
                        clip: true
                        color: Skin.ink ?? "#e6e8f0"
                        selectionColor: Skin.primary ?? "#7aa2f7"
                        selectedTextColor: Skin.onPrimary ?? "#12131a"
                        font.family: Skin.uiFont || "Inter"
                        font.pixelSize: 15
                        font.weight: Font.Medium
                        selectByMouse: true

                        onActiveFocusChanged: {
                            if (activeFocus)
                                topBar.searchStarted()
                        }
                        onTextEdited: topBar.searchEdited(text)
                        Keys.onEscapePressed: event => {
                            event.accepted = true
                            topBar.searchCleared()
                        }
                        Keys.onReturnPressed: event => {
                            event.accepted = true
                            topBar.searchSubmitted("enter")
                        }
                        Keys.onEnterPressed: event => {
                            event.accepted = true
                            topBar.searchSubmitted("enter")
                        }
                        Keys.onDownPressed: event => {
                            event.accepted = true
                            topBar.searchSubmitted("down")
                        }
                        Keys.onTabPressed: event => {
                            event.accepted = true
                            topBar.searchSubmitted("tab")
                        }
                    }
                }

                // Clear button when query is non-empty
                Rectangle {
                    visible: searchInput.text.length > 0
                    Layout.preferredWidth: 24
                    Layout.preferredHeight: 24
                    Layout.alignment: Qt.AlignVCenter
                    radius: 12
                    color: clearMouse.containsMouse ? (Skin.glass2 ?? Qt.rgba(1, 1, 1, 0.14)) : "transparent"

                    Text {
                        anchors.centerIn: parent
                        text: "close"
                        color: Skin.ink2 ?? "#a9b1d6"
                        font.family: Skin.iconFont || "Material Symbols Rounded"
                        font.pixelSize: 16
                        font.variableAxes: ({ "opsz": 20, "wght": 400 })
                    }

                    MouseArea {
                        id: clearMouse
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: topBar.searchCleared()
                    }
                }
            }
        }

        // Window controls: minimize, maximize/restore, close (34x34 circles)
        Row {
            Layout.alignment: Qt.AlignVCenter
            spacing: 8

            Rectangle {
                width: 34
                height: 34
                radius: 17
                color: minMouse.containsMouse ? (Skin.glass2 ?? Qt.rgba(1, 1, 1, 0.14)) : (Skin.glass ?? Qt.rgba(1, 1, 1, 0.07))
                Behavior on color { ColorAnimation { duration: 120 } }

                Text {
                    anchors.centerIn: parent
                    text: "remove"
                    color: minMouse.containsMouse ? (Skin.ink ?? "#e6e8f0") : (Skin.ink2 ?? "#a9b1d6")
                    font.family: Skin.iconFont || "Material Symbols Rounded"
                    font.pixelSize: 18
                    font.variableAxes: ({ "opsz": 20, "wght": 400 })
                }

                MouseArea {
                    id: minMouse
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: if (topBar.hostWindow) topBar.hostWindow.showMinimized()
                }
            }

            Rectangle {
                width: 34
                height: 34
                radius: 17
                color: maxMouse.containsMouse ? (Skin.glass2 ?? Qt.rgba(1, 1, 1, 0.14)) : (Skin.glass ?? Qt.rgba(1, 1, 1, 0.07))
                Behavior on color { ColorAnimation { duration: 120 } }

                Text {
                    anchors.centerIn: parent
                    text: (topBar.hostWindow && topBar.hostWindow.visibility === Window.Maximized) ? "filter_none" : "crop_square"
                    color: maxMouse.containsMouse ? (Skin.ink ?? "#e6e8f0") : (Skin.ink2 ?? "#a9b1d6")
                    font.family: Skin.iconFont || "Material Symbols Rounded"
                    font.pixelSize: 17
                    font.variableAxes: ({ "opsz": 20, "wght": 400 })
                }

                MouseArea {
                    id: maxMouse
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: {
                        if (!topBar.hostWindow) return
                        if (topBar.hostWindow.visibility === Window.Maximized)
                            topBar.hostWindow.showNormal()
                        else
                            topBar.hostWindow.showMaximized()
                    }
                }
            }

            Rectangle {
                width: 34
                height: 34
                radius: 17
                color: closeMouse.containsMouse ? (Skin.glass2 ?? Qt.rgba(1, 1, 1, 0.16)) : (Skin.glass ?? Qt.rgba(1, 1, 1, 0.07))
                Behavior on color { ColorAnimation { duration: 120 } }

                Text {
                    anchors.centerIn: parent
                    text: "close"
                    color: closeMouse.containsMouse ? (Skin.ink ?? "#e6e8f0") : (Skin.ink2 ?? "#a9b1d6")
                    font.family: Skin.iconFont || "Material Symbols Rounded"
                    font.pixelSize: 18
                    font.variableAxes: ({ "opsz": 20, "wght": 400 })
                }

                MouseArea {
                    id: closeMouse
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: topBar.closeRequested()
                }
            }
        }
    }
}
