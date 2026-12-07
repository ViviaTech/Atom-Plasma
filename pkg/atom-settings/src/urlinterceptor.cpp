#include "urlinterceptor.h"

#include <QDir>
#include <QFileInfo>
#include <QLoggingCategory>

UrlInterceptor::UrlInterceptor(const QString &repoRoot)
    : log(qEnvironmentVariableIsSet("ATOM_SWAP_LOG"))
{
    const QString swapsDir = QDir(repoRoot).filePath(QStringLiteral("qml/AtomSettings/skin/swaps"));

    auto addLocal = [this, &swapsDir](const QString &suffix, const QString &fileName) {
        const QString fullPath = QDir(swapsDir).filePath(fileName);
        m_rules.append(Rule{suffix, QUrl::fromLocalFile(fullPath), true});
    };

    auto addQrc = [this](const QString &suffix, const QString &qrcUrl) {
        m_rules.append(Rule{suffix, QUrl(qrcUrl), false});
    };

    // Kirigami layout & chrome swaps
    addLocal(QStringLiteral("kirigami/layouts/FormLayout.qml"), QStringLiteral("FormLayout.qml"));
    addLocal(QStringLiteral("kirigami/primitives/Separator.qml"), QStringLiteral("Separator.qml"));
    addQrc(QStringLiteral("swaps/KdeSeparator.qml"),
           QStringLiteral("qrc:/qt/qml/org/kde/kirigami/primitives/Separator.qml?kde"));
    addLocal(QStringLiteral("kirigami/controls/ListSectionHeader.qml"), QStringLiteral("ListSectionHeader.qml"));
    addLocal(QStringLiteral("kirigami/controls/InlineMessage.qml"), QStringLiteral("InlineMessage.qml"));
    addQrc(QStringLiteral("swaps/KdeInlineMessage.qml"),
           QStringLiteral("qrc:/qt/qml/org/kde/kirigami/controls/InlineMessage.qml?kde"));

    // Kirigami Forms (KDE's new Kirigami.Form API — 13 pages including Night Light, Accessibility, Touchpad, etc.)
    const QString formsDir = QDir(repoRoot).filePath(
        QStringLiteral("qml/AtomSettings/skin/org/kde/kirigami/forms/private/atom"));
    auto addForm = [this, &formsDir](const QString &styleName, const QString &fileName) {
        const QString fullPath = QDir(formsDir).filePath(fileName);
        m_rules.append(Rule{
            QStringLiteral("kirigami/forms/private/%1/%2").arg(styleName, fileName),
            QUrl::fromLocalFile(fullPath),
            true,
        });
    };
    for (const QString &styleName : {QStringLiteral("cards"), QStringLiteral("flat")}) {
        addForm(styleName, QStringLiteral("Form.qml"));
        addForm(styleName, QStringLiteral("FormGroup.qml"));
        addForm(styleName, QStringLiteral("FormEntry.qml"));
        addForm(styleName, QStringLiteral("FormAction.qml"));
        addForm(styleName, QStringLiteral("FormSeparator.qml"));
    }

    // Union control swaps (with ?kde inheritance escape hatches)
    addLocal(QStringLiteral("org/kde/union/ComboBox.qml"), QStringLiteral("ComboBox.qml"));
    addQrc(QStringLiteral("swaps/KdeComboBox.qml"),
           QStringLiteral("qrc:/qt/qml/org/kde/union/ComboBox.qml?kde"));
    addLocal(QStringLiteral("org/kde/union/CheckBox.qml"), QStringLiteral("CheckBox.qml"));
    addQrc(QStringLiteral("swaps/KdeCheckBox.qml"),
           QStringLiteral("qrc:/qt/qml/org/kde/union/CheckBox.qml?kde"));
    addLocal(QStringLiteral("org/kde/union/Switch.qml"), QStringLiteral("Switch.qml"));
    addQrc(QStringLiteral("swaps/KdeSwitch.qml"),
           QStringLiteral("qrc:/qt/qml/org/kde/union/Switch.qml?kde"));
    addLocal(QStringLiteral("org/kde/union/Slider.qml"), QStringLiteral("Slider.qml"));
    addQrc(QStringLiteral("swaps/KdeSlider.qml"),
           QStringLiteral("qrc:/qt/qml/org/kde/union/Slider.qml?kde"));
    addLocal(QStringLiteral("org/kde/union/RadioButton.qml"), QStringLiteral("RadioButton.qml"));
    addQrc(QStringLiteral("swaps/KdeRadioButton.qml"),
           QStringLiteral("qrc:/qt/qml/org/kde/union/RadioButton.qml?kde"));
}

QUrl UrlInterceptor::intercept(const QUrl &url, DataType type)
{
    if (!enabled || type != DataType::QmlFile) {
        return url;
    }

    const QString s = url.toString();
    if (s.contains(QLatin1String("?kde"))) {
        return url;
    }

    for (const Rule &rule : m_rules) {
        if (s.endsWith(rule.suffix)) {
            if (rule.checkExists && !QFileInfo::exists(rule.target.toLocalFile())) {
                continue;
            }
            if (log) {
                qInfo("SWAP %s -> %s", qPrintable(s), qPrintable(rule.target.toString()));
            }
            return rule.target;
        }
    }

    if (log) {
        qInfo("QML %s", qPrintable(s));
    }
    return url;
}
