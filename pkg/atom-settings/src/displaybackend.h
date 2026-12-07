#pragma once

#include <QFileSystemWatcher>
#include <QObject>
#include <QString>
#include <QStringList>
#include <QTimer>
#include <QVariant>
#include <QVariantList>

class SkinTheme;

class DisplayBackend : public QObject
{
    Q_OBJECT

    Q_PROPERTY(QVariantList outputs READ outputs NOTIFY outputsChanged)
    Q_PROPERTY(int selectedIndex READ selectedIndex WRITE setSelectedIndex NOTIFY selectedIndexChanged)
    Q_PROPERTY(int xwaylandScale READ xwaylandScale NOTIFY xwaylandScaleChanged)
    Q_PROPERTY(bool allowTearing READ allowTearing NOTIFY allowTearingChanged)
    Q_PROPERTY(QString arrangementMode READ arrangementMode NOTIFY arrangementModeChanged)
    Q_PROPERTY(QString arrangementHint READ arrangementHint NOTIFY arrangementHintChanged)
    Q_PROPERTY(bool dirty READ dirty NOTIFY dirtyChanged)
    Q_PROPERTY(bool pendingRevert READ pendingRevert NOTIFY pendingRevertChanged)
    Q_PROPERTY(int revertSeconds READ revertSeconds NOTIFY revertSecondsChanged)
    Q_PROPERTY(QString revertSummary READ revertSummary NOTIFY revertSummaryChanged)

public:
    explicit DisplayBackend(SkinTheme *skinTheme, QObject *parent = nullptr);

    QVariantList outputs() const;
    int selectedIndex() const { return m_selectedIndex; }
    int xwaylandScale() const { return m_stagedXwaylandScale; }
    bool allowTearing() const { return m_stagedAllowTearing; }
    QString arrangementMode() const { return m_arrangementMode; }
    QString arrangementHint() const { return m_arrangementHint; }
    bool dirty() const { return m_dirty; }
    bool pendingRevert() const { return m_pendingRevert; }
    int revertSeconds() const { return m_revertSeconds; }
    QString revertSummary() const { return m_revertSummary; }

    Q_INVOKABLE void reload();
    Q_INVOKABLE void setSelectedIndex(int index);
    Q_INVOKABLE void setResolution(int index, const QString &res);
    Q_INVOKABLE void setRefreshRate(int index, const QVariant &hz);
    Q_INVOKABLE void setScale(int index, double scale);
    Q_INVOKABLE void setPrimary(int index, bool primary = true);
    Q_INVOKABLE void setEnabled(int index, bool enabled);
    Q_INVOKABLE void setBrightness(int index, const QVariant &pct);
    Q_INVOKABLE void setVrrPolicy(int index, const QVariant &policy);
    Q_INVOKABLE void setHdr(int index, bool enabled);
    Q_INVOKABLE void setColorProfile(int index, const QVariant &profile);
    Q_INVOKABLE void setRotation(int index, const QVariant &rotation);
    Q_INVOKABLE void moveOutput(int index, double x, double y, bool snap = true);
    Q_INVOKABLE void setXwaylandScale(const QVariant &mode);
    Q_INVOKABLE void setAllowTearing(bool allow);
    Q_INVOKABLE void alignArrangement(const QVariant &mode);
    Q_INVOKABLE void identifyScreens();
    Q_INVOKABLE void applyChanges();
    Q_INVOKABLE void discardChanges();
    Q_INVOKABLE void keepChanges();
    Q_INVOKABLE void revertChanges();

Q_SIGNALS:
    void outputsChanged();
    void selectedIndexChanged();
    void globalSettingsChanged();
    void xwaylandScaleChanged();
    void allowTearingChanged();
    void arrangementChanged();
    void arrangementModeChanged();
    void arrangementHintChanged();
    void dirtyChanged();
    void revertChanged();
    void pendingRevertChanged();
    void revertSecondsChanged();
    void revertSummaryChanged();
    void identifyRequested(const QVariantList &labels);
    void applied();

private:
    struct ModeInfo {
        QString id;
        int width = 0;
        int height = 0;
        double hz = 0.0;
    };

    struct OutputState {
        int kscreenId = 0;
        QString id;
        QString connector;
        QString name;
        QString baseLabel;
        QString label;
        QString model;
        QString maker;
        QString serial;
        QString product;
        QString wallpaper;
        bool internal = false;
        bool isTv = false;
        bool primary = false;
        bool enabled = true;
        bool mirror = false;

        double x = 0.0;
        double y = 0.0;
        double w = 0.0;
        double h = 0.0;
        int pxW = 0;
        int pxH = 0;
        double hz = 0.0;
        int mmW = 0;
        int mmH = 0;

        double scale = 1.0;
        int suggestedScalePct = 100;
        int rotation = 1; // 1=none, 2=left, 4=inverted, 8=right
        int brightness = -1; // 0..100, -1 if unsupported
        int vrrPolicy = 0; // 0=Never, 1=Always, 2=Automatic (KScreen enum)
        bool vrrCapable = false;
        bool hdr = false;
        bool hdrCapable = false;
        QString colorProfile = QStringLiteral("sRGB"); // sRGB | EDID | ICC
        QString iccProfilePath;
        QString currentModeId;
        QString preferredModeId;
        QList<ModeInfo> modes;

        void recomputeLogical();
        bool operator==(const OutputState &o) const;
    };

    struct ProbeResult {
        QList<OutputState> outputs;
        int xwaylandScale = 0;
        bool allowTearing = true;
    };

    static ProbeResult probeSync(const QString &stateDir);
    static void assignUniqueLabels(QList<OutputState> &list);
    void updateWatches();
    void refreshWallpapers();
    void scheduleReload(int delayMs = 350);
    void recomputeArrangementAndDirty();
    void applyStateList(const QList<OutputState> &target,
                        const QList<OutputState> &baseline,
                        int targetXwayland,
                        int baselineXwayland,
                        bool targetTearing,
                        bool baselineTearing);
    QString buildRevertSummary() const;

    SkinTheme *m_skinTheme = nullptr;
    QFileSystemWatcher m_watcher;
    QTimer m_reloadDebounce;
    QTimer m_wallDebounce;
    bool m_probeInFlight = false;
    bool m_reloadQueued = false;
    QList<OutputState> m_live;
    QList<OutputState> m_staged;
    QList<OutputState> m_revertSnapshot;

    int m_selectedIndex = 0;
    int m_liveXwaylandScale = 0;
    int m_stagedXwaylandScale = 0;
    int m_revertXwaylandScale = 0;
    bool m_liveAllowTearing = true;
    bool m_stagedAllowTearing = true;
    bool m_revertAllowTearing = true;

    QString m_arrangementMode = QStringLiteral("fine");
    QString m_arrangementHint = QStringLiteral("Arrangement looks good");
    void emitGlobalSignals();
    void emitRevertSignals();
    bool m_dirty = false;
    bool m_pendingRevert = false;
    int m_revertSeconds = 0;
    QString m_revertSummary;
    QTimer m_revertTimer;
};
