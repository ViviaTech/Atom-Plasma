#pragma once

#include <QString>
#include <QVariantMap>

namespace ValueReaders {

// Runs completely off the GUI thread; never loads any KCM plugin.
// When onlyPageId is empty, refreshes every known page reader.
QVariantMap readValues(const QString &repoRoot, const QString &onlyPageId = QString());

} // namespace ValueReaders
