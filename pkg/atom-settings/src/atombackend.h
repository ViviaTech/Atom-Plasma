#pragma once

#include <QJsonArray>
#include <QJsonObject>
#include <QObject>
#include <QString>
#include <QVariant>
#include <QVariantList>
#include <QVariantMap>

class AtomBackend : public QObject
{
    Q_OBJECT

    Q_PROPERTY(QVariantList features READ features NOTIFY featuresChanged)
    Q_PROPERTY(QVariantMap battery READ battery NOTIFY batteryChanged)
    Q_PROPERTY(QVariantMap pad READ pad NOTIFY padChanged)
    Q_PROPERTY(QVariantMap keeper READ keeper NOTIFY keeperChanged)
    Q_PROPERTY(QVariantMap doors READ doors NOTIFY doorsChanged)
    Q_PROPERTY(bool dirty READ dirty NOTIFY dirtyChanged)

public:
    AtomBackend(const QString &repoRoot, const QString &themeShotPath, QObject *parent = nullptr);

    QVariantList features() const;
    QVariantMap battery() const { return m_stagedBattery; }
    QVariantMap pad() const { return m_stagedPad; }
    QVariantMap keeper() const { return m_stagedKeeper; }
    QVariantMap doors() const { return m_doors; }
    bool dirty() const { return m_dirty; }

    Q_INVOKABLE void reload();
    Q_INVOKABLE void setFeatureMode(const QString &id, const QString &mode);
    Q_INVOKABLE void setBatteryOption(const QString &key, const QVariant &value);
    Q_INVOKABLE void setPadOption(const QString &key, const QVariant &value);
    Q_INVOKABLE void setKeeperOption(const QString &key, bool value);
    Q_INVOKABLE void applyChanges();
    Q_INVOKABLE void discardChanges();
    Q_INVOKABLE void openThemeDoor(const QString &tab = QStringLiteral("walls"));
    Q_INVOKABLE void openManagerDoor(const QString &section = QStringLiteral("updates"));

Q_SIGNALS:
    void featuresChanged();
    void batteryChanged();
    void padChanged();
    void keeperChanged();
    void doorsChanged();
    void dirtyChanged();
    void applied();

private:
    struct FeatureSpec {
        QString id;
        QString name;
        QString glyph;
        QString desc;
        bool found = false;
        QString foundText;
        QString liveMode = QStringLiteral("auto");
        QString stagedMode = QStringLiteral("auto");
        QString settingsPage;
        bool isModule = false;
    };

    struct ProbeData {
        QString version;
        QJsonObject mergedSettings;
        QVariantMap capsFound;
        QJsonArray nativeModules;
        QJsonArray optionalModules;
        QJsonObject batteryStatus;
        QJsonObject padStatus;
        QJsonObject keeperStatus;
        QJsonObject managerStatus;
    };

    static ProbeData probeSync(const QString &repoRoot);
    void applyProbe(const ProbeData &data);
    void rebuildDoors(const ProbeData &data);
    void recomputeDirty();
    static QString settingsFilePath();

    QString m_repoRoot;
    QString m_themeShotPath;
    QList<FeatureSpec> m_features;

    QVariantMap m_liveBattery;
    QVariantMap m_stagedBattery;
    QVariantMap m_livePad;
    QVariantMap m_stagedPad;
    QVariantMap m_liveKeeper;      // Game Keeper's options (settings.json "gamekeeper") + its status
    QVariantMap m_stagedKeeper;
    QVariantMap m_doors;
    bool m_dirty = false;
};
