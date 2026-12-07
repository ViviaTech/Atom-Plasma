#pragma once

#include <QList>
#include <QPair>
#include <QQmlAbstractUrlInterceptor>
#include <QString>
#include <QUrl>

class UrlInterceptor : public QQmlAbstractUrlInterceptor
{
public:
    explicit UrlInterceptor(const QString &repoRoot);

    QUrl intercept(const QUrl &url, DataType type) override;

    bool enabled = true;
    bool log = false;

private:
    struct Rule {
        QString suffix;
        QUrl target;
        bool checkExists = false;
    };

    QList<Rule> m_rules;
};
