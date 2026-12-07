#pragma once

#include <QFileSystemWatcher>
#include <QJsonObject>
#include <QObject>
#include <QQmlPropertyMap>
#include <QString>
#include <QTimer>
#include <QVariantList>

class PickerBridge : public QObject
{
    Q_OBJECT
    Q_PROPERTY(bool hostActive READ hostActive WRITE setHostActive NOTIFY hostActiveChanged)

public:
    explicit PickerBridge(QObject *parent = nullptr);

    bool hostActive() const { return m_hostActive; }
    void setHostActive(bool active);

    Q_INVOKABLE void requestPicker(const QString &title,
                                   const QVariantList &options,
                                   int currentIndex,
                                   QObject *targetObject);
    Q_INVOKABLE void completePicker(QObject *targetObject, int chosenIndex);

Q_SIGNALS:
    void hostActiveChanged();
    void pickerRequested(const QString &title,
                         const QVariantList &options,
                         int currentIndex,
                         QObject *targetObject);
    void pickerCompleted(QObject *targetObject, int chosenIndex);

private:
    bool m_hostActive = false;
};

class SkinTheme : public QObject
{
    Q_OBJECT

public:
    SkinTheme(const QString &repoRoot,
              const QString &wideFontFamily,
              bool noSkin,
              QObject *parent = nullptr);

    QQmlPropertyMap *skinMap() const { return m_skin; }
    QString screenName() const { return m_screenName; }
    void setScreenName(const QString &name);

    QString stateDir() const { return m_stateDir; }
    QString wallpaperForScreen(const QString &connector) const;
    QString currentWallpaper() const { return m_currentWallpaper; }

    void reload();

Q_SIGNALS:
    void themeReloaded();

private:
    void updateWatches();
    QJsonObject loadPaletteJson(const QString &screenName) const;
    void applyGlassScheme(const QJsonObject &pal);
    void ensureUnionStyle(const QJsonObject &pal);
    QString buildGlassSchemeText(const QJsonObject &pal) const;
    QString buildUnionCssText(const QJsonObject &pal) const;
    static bool writeIfChanged(const QString &path, const QByteArray &content);

    QString m_repoRoot;
    QString m_wideFont;
    bool m_noSkin = false;
    QString m_stateDir;
    QString m_unionDir;
    QString m_screenName;
    QString m_currentWallpaper;
    QQmlPropertyMap *m_skin = nullptr;
    QFileSystemWatcher m_watcher;
    QTimer m_reloadTimer;
};
