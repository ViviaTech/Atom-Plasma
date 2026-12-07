#pragma once

#include <KPluginMetaData>
#include <KQuickConfigModule>

#include <QFutureWatcher>
#include <QHash>
#include <QObject>
#include <QPointer>
#include <QQmlEngine>
#include <QQuickItem>
#include <QString>
#include <QVariantList>
#include <QVariantMap>
#include <memory>

class SkinTheme;
class UrlInterceptor;

class SettingsHost : public QObject
{
    Q_OBJECT

    Q_PROPERTY(QVariantList groups READ groups NOTIFY groupsChanged)
    Q_PROPERTY(QVariantMap values READ values NOTIFY valuesChanged)
    Q_PROPERTY(QString initialPage READ initialPage CONSTANT)
    Q_PROPERTY(QString initialGroup READ initialGroup CONSTANT)
    Q_PROPERTY(QString initialSearch READ initialSearch CONSTANT)
    Q_PROPERTY(bool grabMode READ grabMode CONSTANT)
    Q_PROPERTY(QString activePageId READ activePageId NOTIFY activePageIdChanged)
    Q_PROPERTY(QQuickItem *activeMainUi READ activeMainUi NOTIFY activeMainUiChanged)
    Q_PROPERTY(QQuickItem *activeSubUi READ activeSubUi NOTIFY activeSubUiChanged)
    Q_PROPERTY(int subDepth READ subDepth NOTIFY subDepthChanged)
    Q_PROPERTY(QString subTitle READ subTitle NOTIFY subTitleChanged)
    Q_PROPERTY(bool loading READ loading NOTIFY loadingChanged)
    Q_PROPERTY(QString loadError READ loadError NOTIFY loadErrorChanged)
    Q_PROPERTY(bool usedFallback READ usedFallback NOTIFY usedFallbackChanged)
    Q_PROPERTY(bool needsSave READ needsSave NOTIFY needsSaveChanged)
    Q_PROPERTY(bool representsDefaults READ representsDefaults NOTIFY representsDefaultsChanged)
    Q_PROPERTY(bool canDefaults READ canDefaults NOTIFY canDefaultsChanged)
    Q_PROPERTY(QVariantList pageActions READ pageActions NOTIFY pageActionsChanged)
    Q_PROPERTY(QString activeScreenName READ activeScreenName WRITE setActiveScreenName NOTIFY activeScreenNameChanged)
    Q_PROPERTY(QString repoRoot READ repoRoot CONSTANT)
    Q_PROPERTY(QString themeShotPath READ themeShotPath CONSTANT)

public:
    struct Options {
        QString repoRoot;
        QString initialPage;
        QString initialGroup;
        QString initialSearch;
        bool grabMode = false;
        bool noSkin = false;
    };

    SettingsHost(std::shared_ptr<QQmlEngine> engine,
                 UrlInterceptor *interceptor,
                 SkinTheme *skinTheme,
                 const Options &opts,
                 QObject *parent = nullptr);
    ~SettingsHost() override;

    QVariantList groups() const { return m_groups; }
    QVariantMap values() const { return m_values; }
    QString initialPage() const { return m_initialPage; }
    QString initialGroup() const { return m_initialGroup; }
    QString initialSearch() const { return m_initialSearch; }
    bool grabMode() const { return m_grabMode; }

    QString activePageId() const { return m_activePageId; }
    QQuickItem *activeMainUi() const { return m_activeMainUi.data(); }
    QQuickItem *activeSubUi() const { return m_activeSubUi.data(); }
    int subDepth() const { return m_subDepth; }
    QString subTitle() const { return m_subTitle; }
    bool loading() const { return m_loading; }
    QString loadError() const { return m_loadError; }
    bool usedFallback() const { return m_usedFallback; }
    bool needsSave() const;
    bool representsDefaults() const;
    bool canDefaults() const;
    QVariantList pageActions() const { return m_pageActions; }

    QString activeScreenName() const { return m_activeScreenName; }
    void setActiveScreenName(const QString &name);

    QString repoRoot() const { return m_repoRoot; }
    QString themeShotPath() const { return m_themeShotPath; }

    Q_INVOKABLE QVariantMap pageInfo(const QString &pageId) const;
    Q_INVOKABLE QVariantMap search(const QString &query) const;
    Q_INVOKABLE void loadPage(const QString &pageId);
    Q_INVOKABLE void unloadPage();
    Q_INVOKABLE void applyPage();
    Q_INVOKABLE void discardPage();
    Q_INVOKABLE void defaultsPage();
    Q_INVOKABLE void popSubPage();
    Q_INVOKABLE void triggerPageAction(int index);
    Q_INVOKABLE void openWidgetsPage(const QString &pageId);
    Q_INVOKABLE void refreshValues(const QString &pageId = QString());
    Q_INVOKABLE void prepareQuit();

Q_SIGNALS:
    void groupsChanged();
    void valuesChanged();
    void activePageChanged();
    void activePageIdChanged();
    void activeMainUiChanged();
    void activeSubUiChanged();
    void subPageChanged();
    void subDepthChanged();
    void subTitleChanged();
    void loadingChanged();
    void loadErrorChanged();
    void usedFallbackChanged();
    void stateChanged();
    void needsSaveChanged();
    void representsDefaultsChanged();
    void canDefaultsChanged();
    void pageActionsChanged();
    void activeScreenNameChanged();
    void toastRequested(const QString &text, const QString &glyph);

private:
    void emitActivePageSignals();
    void emitSubPageSignals();
    void emitStateSignals();
    struct SettingIndexEntry {
        QString pageId;
        QString pageName;
        QString section;
        QString label;
        QString crumb;
        QString searchBlob;
        QString group;
        QString groupName;
        QString icon;
        QString glyph;
    };

    void discoverMetadata();
    void buildSearchIndex();
    QString resolveThemeShotPath() const;
    bool tryLoadKcm(const KPluginMetaData &md, QString &errorOut);
    void extractPageActions();
    void updateSubPageState();

    std::shared_ptr<QQmlEngine> m_engine;
    UrlInterceptor *m_interceptor = nullptr;
    SkinTheme *m_skinTheme = nullptr;

    QString m_repoRoot;
    QString m_initialPage;
    QString m_initialGroup;
    QString m_initialSearch;
    bool m_grabMode = false;
    bool m_noSkin = false;
    QString m_themeShotPath;

    QVariantList m_groups;
    QHash<QString, QVariantMap> m_pagesById;
    QHash<QString, KPluginMetaData> m_qmlPlugins;
    QList<SettingIndexEntry> m_settingIndex;
    QVariantMap m_values;

    QString m_activePageId;
    QPointer<KQuickConfigModule> m_kcm;
    QPointer<QQuickItem> m_activeMainUi;
    QPointer<QQuickItem> m_activeSubUi;
    int m_subDepth = 0;
    QString m_subTitle;
    bool m_loading = false;
    QString m_loadError;
    bool m_usedFallback = false;
    QVariantList m_pageActions;
    QList<QPointer<QObject>> m_actionObjects;
    QString m_activeScreenName;
    bool m_shuttingDown = false;
};
