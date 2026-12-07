// Kirigami Separator swap: inherits KDE's Separator via KdeSeparator (?kde marker),
// invisible because Atom uses spacing instead of ruled lines.
import QtQuick

KdeSeparator {
    enum Weight { Light, Normal }
    opacity: 0
}
