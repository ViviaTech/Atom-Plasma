#include "displaybackend.h"

#include "skintheme.h"

#include <KConfig>
#include <KConfigGroup>

#include <QDBusConnection>
#include <QDBusMessage>
#include <QDBusPendingCall>
#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QFutureWatcher>
#include <QGuiApplication>
#include <QHash>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QProcess>
#include <QRegularExpression>
#include <QScreen>
#include <QSet>
#include <QtConcurrent/QtConcurrentRun>
#include <algorithm>
#include <cmath>

namespace {

struct EdidInfo {
    QString maker;
    QString product;
    QString serial;
    QString model;
    int mmW = 0;
    int mmH = 0;
};

struct KwinOutputExtra {
    QString colorProfileSource;
    QString edidMaker;
};

QString makerName(const QString &pnp)
{
    static const QHash<QString, QString> makers{
        {QStringLiteral("AUS"), QStringLiteral("ASUS")},
        {QStringLiteral("ACR"), QStringLiteral("Acer")},
        {QStringLiteral("AOC"), QStringLiteral("AOC")},
        {QStringLiteral("APP"), QStringLiteral("Apple")},
        {QStringLiteral("AUO"), QStringLiteral("AU Optronics")},
        {QStringLiteral("BNQ"), QStringLiteral("BenQ")},
        {QStringLiteral("BOE"), QStringLiteral("BOE")},
        {QStringLiteral("CMN"), QStringLiteral("Innolux")},
        {QStringLiteral("COR"), QStringLiteral("Corsair")},
        {QStringLiteral("CSO"), QStringLiteral("CSOT")},
        {QStringLiteral("DEL"), QStringLiteral("Dell")},
        {QStringLiteral("ENC"), QStringLiteral("Eizo")},
        {QStringLiteral("GBT"), QStringLiteral("Gigabyte")},
        {QStringLiteral("GSM"), QStringLiteral("LG")},
        {QStringLiteral("HIS"), QStringLiteral("Hisense")},
        {QStringLiteral("HKC"), QStringLiteral("HKC")},
        {QStringLiteral("HPN"), QStringLiteral("HP")},
        {QStringLiteral("HWP"), QStringLiteral("HP")},
        {QStringLiteral("IVM"), QStringLiteral("iiyama")},
        {QStringLiteral("KOS"), QStringLiteral("KOIOS")},
        {QStringLiteral("KTC"), QStringLiteral("KTC")},
        {QStringLiteral("LEN"), QStringLiteral("Lenovo")},
        {QStringLiteral("LGD"), QStringLiteral("LG Display")},
        {QStringLiteral("LGE"), QStringLiteral("LG")},
        {QStringLiteral("MEI"), QStringLiteral("Panasonic")},
        {QStringLiteral("MSI"), QStringLiteral("MSI")},
        {QStringLiteral("NEC"), QStringLiteral("NEC")},
        {QStringLiteral("PHL"), QStringLiteral("Philips")},
        {QStringLiteral("RAZ"), QStringLiteral("Razer")},
        {QStringLiteral("SAM"), QStringLiteral("Samsung")},
        {QStringLiteral("SDC"), QStringLiteral("Samsung Display")},
        {QStringLiteral("SHP"), QStringLiteral("Sharp")},
        {QStringLiteral("SKG"), QStringLiteral("Skyworth")},
        {QStringLiteral("SNY"), QStringLiteral("Sony")},
        {QStringLiteral("TCL"), QStringLiteral("TCL")},
        {QStringLiteral("VIZ"), QStringLiteral("Vizio")},
        {QStringLiteral("VSC"), QStringLiteral("ViewSonic")},
        {QStringLiteral("XMD"), QStringLiteral("Xiaomi")},
        {QStringLiteral("XMI"), QStringLiteral("Xiaomi")},
    };
    return makers.value(pnp, pnp);
}

bool isTvDisplay(bool internal, int mmW, int mmH, const QString &model)
{
    if (internal) {
        return false;
    }
    if (mmW >= 100 && mmH >= 60 && std::hypot(mmW, mmH) > 1100.0) {
        return true;
    }
    static const QRegularExpression tvRx(QStringLiteral(R"(\btv\b)"), QRegularExpression::CaseInsensitiveOption);
    return tvRx.match(model).hasMatch();
}

QString formatMonitorName(const QString &niceMaker, const QString &model, const QString &connector)
{
    if (!niceMaker.isEmpty() && !model.isEmpty()) {
        if (model.compare(niceMaker, Qt::CaseInsensitive) == 0
            || model.startsWith(niceMaker + QLatin1Char(' '), Qt::CaseInsensitive)) {
            return model;
        }
        return niceMaker + QLatin1Char(' ') + model;
    }
    const QString combined = QStringList{niceMaker, model}.join(QLatin1Char(' ')).trimmed();
    return combined.isEmpty() ? connector : combined;
}

EdidInfo parseEdidBytes(const QByteArray &b)
{
    EdidInfo info;
    static const QByteArray header("\x00\xff\xff\xff\xff\xff\xff\x00", 8);
    if (b.size() < 128 || b.left(8) != header) {
        return info;
    }
    const auto u8 = [&](int i) -> unsigned int {
        return static_cast<unsigned char>(b[i]);
    };
    const unsigned int m = (u8(8) << 8) | u8(9);
    QString maker;
    maker.append(QChar(((m >> 10) & 31) + 64));
    maker.append(QChar(((m >> 5) & 31) + 64));
    maker.append(QChar((m & 31) + 64));
    bool allAlpha = true;
    for (QChar ch : maker) {
        if (!ch.isLetter()) {
            allAlpha = false;
            break;
        }
    }
    info.maker = allAlpha ? maker : QString();
    const unsigned int prod = u8(10) | (u8(11) << 8);
    info.product = QStringLiteral("%1").arg(prod, 4, 16, QLatin1Char('0'));
    info.mmW = static_cast<int>(u8(21)) * 10;
    info.mmH = static_cast<int>(u8(22)) * 10;

    const quint32 num = u8(12) | (u8(13) << 8) | (u8(14) << 16) | (u8(15) << 24);
    for (int i = 54; i < 126; i += 18) {
        if (u8(i) == 0 && u8(i + 1) == 0 && (u8(i + 3) == 0xFC || u8(i + 3) == 0xFF)) {
            QByteArray chunk = b.mid(i + 5, 13);
            const int nl = chunk.indexOf('\n');
            if (nl >= 0) {
                chunk = chunk.left(nl);
            }
            const QString text = QString::fromLatin1(chunk).trimmed();
            if (u8(i + 3) == 0xFC) {
                info.model = text;
            } else {
                info.serial = text;
            }
        }
    }
    if (info.serial.isEmpty() && num != 0 && num != 0x01010101u && num != 0xFFFFFFFFu) {
        info.serial = QString::number(num);
    }
    return info;
}

QHash<QString, EdidInfo> readSysfsEdids()
{
    QHash<QString, EdidInfo> out;
    QHash<QString, EdidInfo> fallback;
    const QDir drm(QStringLiteral("/sys/class/drm"));
    for (const QFileInfo &entry : drm.entryInfoList(QDir::Dirs | QDir::NoDotAndDotDot, QDir::Name)) {
        const QString dirName = entry.fileName();
        const int dash = dirName.indexOf(QLatin1Char('-'));
        if (!dirName.startsWith(QLatin1String("card")) || dash < 0) {
            continue;
        }
        const QString connector = dirName.mid(dash + 1);
        QString status;
        {
            QFile sf(entry.absoluteFilePath() + QStringLiteral("/status"));
            if (sf.open(QIODevice::ReadOnly)) {
                status = QString::fromLatin1(sf.readAll()).trimmed();
            }
        }
        QFile f(entry.absoluteFilePath() + QStringLiteral("/edid"));
        if (!f.open(QIODevice::ReadOnly)) {
            continue;
        }
        const EdidInfo ed = parseEdidBytes(f.readAll());
        if (ed.maker.isEmpty() && ed.model.isEmpty()) {
            continue;
        }
        if (status == QLatin1String("connected")) {
            out.insert(connector, ed);
        } else if (!fallback.contains(connector)) {
            fallback.insert(connector, ed);
        }
    }
    for (auto it = fallback.cbegin(); it != fallback.cend(); ++it) {
        if (!out.contains(it.key())) {
            out.insert(it.key(), it.value());
        }
    }
    return out;
}

QHash<QString, KwinOutputExtra> readKwinOutputExtras(const QString &kwinCfgPath)
{
    QHash<QString, KwinOutputExtra> out;
    QFile f(kwinCfgPath);
    if (!f.open(QIODevice::ReadOnly)) {
        return out;
    }
    const QJsonDocument doc = QJsonDocument::fromJson(f.readAll());
    if (!doc.isArray()) {
        return out;
    }
    for (const QJsonValue &bv : doc.array()) {
        const QJsonObject block = bv.toObject();
        if (block.value(QStringLiteral("name")).toString() != QLatin1String("outputs")) {
            continue;
        }
        for (const QJsonValue &ov : block.value(QStringLiteral("data")).toArray()) {
            const QJsonObject o = ov.toObject();
            const QString conn = o.value(QStringLiteral("connectorName")).toString();
            if (conn.isEmpty()) {
                continue;
            }
            KwinOutputExtra ex;
            ex.colorProfileSource = o.value(QStringLiteral("colorProfileSource")).toString();
            ex.edidMaker = o.value(QStringLiteral("edidIdentifier")).toString().section(QLatin1Char(' '), 0, 0);
            if (!ex.edidMaker.isEmpty()) {
                out.insert(conn + QLatin1Char('|') + ex.edidMaker, ex);
            }
            out.insert(conn, ex);
        }
    }
    return out;
}

QString normalizeColorProfile(const QJsonValue &val, const QString &fallback)
{
    if (val.isDouble()) {
        const int cps = val.toInt(0);
        if (cps == 1) return QStringLiteral("ICC");
        if (cps == 2) return QStringLiteral("EDID");
        return QStringLiteral("sRGB");
    }
    const QString s = val.isString() ? val.toString().trimmed() : fallback.trimmed();
    if (s.compare(QLatin1String("ICC"), Qt::CaseInsensitive) == 0) return QStringLiteral("ICC");
    if (s.compare(QLatin1String("EDID"), Qt::CaseInsensitive) == 0) return QStringLiteral("EDID");
    return QStringLiteral("sRGB");
}

QString readWallpaperFromState(const QString &stateDir, const QString &connector)
{
    auto tryRead = [](const QString &path) -> QString {
        QFile f(path);
        if (!f.open(QIODevice::ReadOnly)) {
            return {};
        }
        const QJsonObject obj = QJsonDocument::fromJson(f.readAll()).object();
        const QString wallFit = obj.value(QStringLiteral("_wallFit")).toString();
        if (!wallFit.isEmpty() && QFileInfo::exists(wallFit)) {
            return wallFit;
        }
        const QString thumb = obj.value(QStringLiteral("_thumb")).toString();
        if (!thumb.isEmpty() && QFileInfo::exists(thumb)) {
            return thumb;
        }
        const QString wall = obj.value(QStringLiteral("_wallpaper")).toString();
        if (!wall.isEmpty() && QFileInfo::exists(wall)) {
            return wall;
        }
        return {};
    };
    QString found = tryRead(QDir(stateDir).filePath(QStringLiteral("palette-%1.json").arg(connector)));
    if (found.isEmpty()) {
        found = tryRead(QDir(stateDir).filePath(QStringLiteral("palette.json")));
    }
    return found;
}

int suggestedScaleFor(int pxW, int pxH, int mmW, int mmH, bool internal)
{
    constexpr double kRefRad = 0.0213 * M_PI / 180.0;
    const bool physKnown = (mmW >= 100 && mmH >= 60);
    double widthMm = 0.0;
    double distMm = 700.0;
    if (physKnown) {
        widthMm = mmW;
        const double diag = std::hypot(mmW, mmH);
        if (internal) {
            distMm = 500.0;
        } else if (diag > 1100.0) {
            distMm = diag * 1.6;
        } else {
            distMm = qBound(600.0, diag, 900.0);
        }
    } else {
        const int shortEdge = qMin(pxW, pxH);
        const double diagIn = internal ? 15.6 : (shortEdge <= 1200 ? 24.0 : (shortEdge <= 2160 ? 27.0 : 32.0));
        widthMm = diagIn * 25.4 * 16.0 / std::hypot(16.0, 9.0);
        distMm = internal ? 500.0 : 700.0;
    }
    if (pxW <= 0 || widthMm <= 0.0) {
        return 100;
    }
    // Ideal logical width so 1 logical px = 1 CSS reference pixel at distMm
    const double idealLogicalW = widthMm / (distMm * kRefRad);
    const double rawScale = (idealLogicalW > 1.0) ? (pxW / idealLogicalW) : 1.0;
    const int pct = qBound(100, static_cast<int>(std::lround(rawScale * 20.0)) * 5, 300);
    return pct;
}

QString rotationToCli(int rot)
{
    switch (rot) {
    case 2: return QStringLiteral("left");
    case 4: return QStringLiteral("inverted");
    case 8: return QStringLiteral("right");
    default: return QStringLiteral("none");
    }
}

QString vrrToCli(int vrr)
{
    switch (vrr) {
    case 0: return QStringLiteral("never");
    case 1: return QStringLiteral("always");
    case 2:
    default: return QStringLiteral("automatic");
    }
}

QString configFilePath(const QString &name)
{
    const QString xdg = qEnvironmentVariable("XDG_CONFIG_HOME");
    return QDir(xdg.isEmpty() ? QDir::home().filePath(QStringLiteral(".config")) : xdg).filePath(name);
}

constexpr double kEps = 0.5;

bool rectOverlap(double ax, double ay, double aw, double ah,
                 double bx, double by, double bw, double bh,
                 double *owOut = nullptr, double *ohOut = nullptr)
{
    const double ow = qMin(ax + aw, bx + bw) - qMax(ax, bx);
    const double oh = qMin(ay + ah, by + bh) - qMax(ay, by);
    if (ow > kEps && oh > kEps) {
        if (owOut) *owOut = ow;
        if (ohOut) *ohOut = oh;
        return true;
    }
    return false;
}

bool rectTouching(double ax, double ay, double aw, double ah,
                  double bx, double by, double bw, double bh)
{
    const double gx = qMax(ax - (bx + bw), bx - (ax + aw));
    const double gy = qMax(ay - (by + bh), by - (ay + ah));
    return (gx <= 1.5 && gy < -1.0) || (gy <= 1.5 && gx < -1.0)
        || rectOverlap(ax, ay, aw, ah, bx, by, bw, bh);
}

QString formatRes(int w, int h)
{
    return QStringLiteral("%1 × %2").arg(w).arg(h);
}

} // namespace

// -----------------------------------------------------------------------------
// OutputState helpers
// -----------------------------------------------------------------------------

void DisplayBackend::OutputState::recomputeLogical()
{
    const bool swapped = (rotation == 2 || rotation == 8);
    const double lw = swapped ? pxH : pxW;
    const double lh = swapped ? pxW : pxH;
    const double sc = (scale > 0.1) ? scale : 1.0;
    w = lw / sc;
    h = lh / sc;

    isTv = isTvDisplay(internal, mmW, mmH, model);
    if (internal) {
        baseLabel = QStringLiteral("Laptop");
    } else {
        const int shortEdge = qMin(pxW, pxH);
        QString tag;
        if (shortEdge == 2160) tag = QStringLiteral("4K");
        else if (shortEdge == 2880) tag = QStringLiteral("5K");
        else if (shortEdge == 4320) tag = QStringLiteral("8K");
        else if (shortEdge > 0) tag = QStringLiteral("%1p").arg(shortEdge);
        else tag = connector;
        if (isTv) {
            tag += QStringLiteral(" TV");
        }
        baseLabel = (h > w) ? (tag + QStringLiteral(" portrait")) : tag;
    }
    label = baseLabel;
}

bool DisplayBackend::OutputState::operator==(const OutputState &o) const
{
    return connector == o.connector
        && enabled == o.enabled
        && primary == o.primary
        && currentModeId == o.currentModeId
        && std::abs(scale - o.scale) < 0.001
        && rotation == o.rotation
        && std::abs(x - o.x) < 0.5
        && std::abs(y - o.y) < 0.5
        && brightness == o.brightness
        && vrrPolicy == o.vrrPolicy
        && hdr == o.hdr
        && colorProfile == o.colorProfile;
}

void DisplayBackend::assignUniqueLabels(QList<OutputState> &list)
{
    QHash<QString, QList<int>> groups;
    for (int i = 0; i < list.size(); ++i) {
        list[i].label = list[i].baseLabel;
        groups[list[i].baseLabel].append(i);
    }
    for (auto it = groups.cbegin(); it != groups.cend(); ++it) {
        const QList<int> &idxs = it.value();
        if (idxs.size() < 2) {
            continue;
        }
        QSet<QString> makers;
        bool allHaveDistinctMakers = true;
        for (int idx : idxs) {
            const QString m = makerName(list[idx].maker);
            if (m.isEmpty() || makers.contains(m)) {
                allHaveDistinctMakers = false;
                break;
            }
            makers.insert(m);
        }
        for (int idx : idxs) {
            if (allHaveDistinctMakers) {
                list[idx].label = QStringLiteral("%1 %2").arg(makerName(list[idx].maker), list[idx].baseLabel);
            } else {
                list[idx].label = QStringLiteral("%1 · %2").arg(list[idx].baseLabel, list[idx].connector);
            }
        }
    }
}

// -----------------------------------------------------------------------------
// DisplayBackend
// -----------------------------------------------------------------------------

DisplayBackend::DisplayBackend(SkinTheme *skinTheme, QObject *parent)
    : QObject(parent)
    , m_skinTheme(skinTheme)
{
    m_revertTimer.setInterval(1000);
    connect(&m_revertTimer, &QTimer::timeout, this, [this]() {
        if (!m_pendingRevert) {
            m_revertTimer.stop();
            return;
        }
        --m_revertSeconds;
        emitRevertSignals();
        if (m_revertSeconds <= 0) {
            revertChanges();
        }
    });

    m_reloadDebounce.setSingleShot(true);
    connect(&m_reloadDebounce, &QTimer::timeout, this, [this]() {
        if (!m_dirty && !m_pendingRevert) {
            reload();
        }
    });

    m_wallDebounce.setSingleShot(true);
    m_wallDebounce.setInterval(200);
    connect(&m_wallDebounce, &QTimer::timeout, this, &DisplayBackend::refreshWallpapers);

    connect(&m_watcher, &QFileSystemWatcher::fileChanged, this, [this](const QString &path) {
        updateWatches();
        if (path.endsWith(QLatin1String("kwinoutputconfig.json"))) {
            scheduleReload(350);
        } else {
            m_wallDebounce.start();
        }
    });
    connect(&m_watcher, &QFileSystemWatcher::directoryChanged, this, [this](const QString &) {
        updateWatches();
        m_wallDebounce.start();
    });

    if (qGuiApp) {
        connect(qGuiApp, &QGuiApplication::screenAdded, this, [this](QScreen *) {
            scheduleReload(500);
        });
        connect(qGuiApp, &QGuiApplication::screenRemoved, this, [this](QScreen *) {
            scheduleReload(500);
        });
    }

    updateWatches();
    reload();
}

void DisplayBackend::updateWatches()
{
    const QString stDir = m_skinTheme ? m_skinTheme->stateDir()
                                      : QDir::home().filePath(QStringLiteral(".local/state/rice"));
    const QString kwinOut = configFilePath(QStringLiteral("kwinoutputconfig.json"));
    if (QDir(stDir).exists() && !m_watcher.directories().contains(stDir)) {
        m_watcher.addPath(stDir);
    }
    if (QFileInfo::exists(kwinOut) && !m_watcher.files().contains(kwinOut)) {
        m_watcher.addPath(kwinOut);
    }
}

void DisplayBackend::scheduleReload(int delayMs)
{
    m_reloadDebounce.start(qMax(100, delayMs));
}

void DisplayBackend::refreshWallpapers()
{
    const QString stDir = m_skinTheme ? m_skinTheme->stateDir()
                                      : QDir::home().filePath(QStringLiteral(".local/state/rice"));
    bool changed = false;
    for (OutputState &s : m_live) {
        const QString w = readWallpaperFromState(stDir, s.connector);
        if (s.wallpaper != w) {
            s.wallpaper = w;
            changed = true;
        }
    }
    for (OutputState &s : m_staged) {
        const QString w = readWallpaperFromState(stDir, s.connector);
        if (s.wallpaper != w) {
            s.wallpaper = w;
            changed = true;
        }
    }
    if (changed) {
        Q_EMIT outputsChanged();
    }
}

void DisplayBackend::emitGlobalSignals()
{
    Q_EMIT xwaylandScaleChanged();
    Q_EMIT allowTearingChanged();
    Q_EMIT globalSettingsChanged();
}

void DisplayBackend::emitRevertSignals()
{
    Q_EMIT pendingRevertChanged();
    Q_EMIT revertSecondsChanged();
    Q_EMIT revertSummaryChanged();
    Q_EMIT revertChanged();
}

DisplayBackend::ProbeResult DisplayBackend::probeSync(const QString &stateDir)
{
    ProbeResult result;
    const QHash<QString, EdidInfo> eds = readSysfsEdids();
    const QHash<QString, KwinOutputExtra> kwinExtras = readKwinOutputExtras(configFilePath(QStringLiteral("kwinoutputconfig.json")));

    QProcess proc;
    proc.start(QStringLiteral("kscreen-doctor"), {QStringLiteral("-j")});
    if (proc.waitForStarted(2000) && proc.waitForFinished(3000) && proc.exitCode() == 0) {
        const QJsonObject root = QJsonDocument::fromJson(proc.readAllStandardOutput()).object();
        const QJsonArray outputs = root.value(QStringLiteral("outputs")).toArray();

        for (const QJsonValue &v : outputs) {
            const QJsonObject o = v.toObject();
            if (!o.value(QStringLiteral("connected")).toBool(true)) {
                continue;
            }
            OutputState st;
            st.kscreenId = o.value(QStringLiteral("id")).toInt();
            st.connector = o.value(QStringLiteral("name")).toString();
            st.enabled = o.value(QStringLiteral("enabled")).toBool(true);
            st.internal = st.connector.startsWith(QLatin1String("eDP"))
                || st.connector.startsWith(QLatin1String("LVDS"))
                || st.connector.startsWith(QLatin1String("DSI"))
                || o.value(QStringLiteral("type")).toInt() == 7;
            st.primary = st.enabled && (o.value(QStringLiteral("priority")).toInt() == 1);
            st.mirror = o.value(QStringLiteral("replicationSource")).toInt() != 0;
            st.scale = o.value(QStringLiteral("scale")).toDouble(1.0);
            if (st.scale <= 0.1) {
                st.scale = 1.0;
            }
            st.rotation = o.value(QStringLiteral("rotation")).toInt(1);
            st.currentModeId = o.value(QStringLiteral("currentModeId")).toString();
            const QJsonArray prefArr = o.value(QStringLiteral("preferredModes")).toArray();
            if (!prefArr.isEmpty()) {
                st.preferredModeId = prefArr.first().toString();
            }

            const QJsonObject pos = o.value(QStringLiteral("pos")).toObject();
            st.x = pos.value(QStringLiteral("x")).toDouble();
            st.y = pos.value(QStringLiteral("y")).toDouble();

            if (o.contains(QStringLiteral("brightness"))) {
                const double b = o.value(QStringLiteral("brightness")).toDouble(-1.0);
                if (b >= 0.0) {
                    st.brightness = qBound(0, static_cast<int>(std::lround(b <= 1.05 ? b * 100.0 : b)), 100);
                }
            }
            st.vrrCapable = o.contains(QStringLiteral("vrrPolicy"));
            st.vrrPolicy = st.vrrCapable ? o.value(QStringLiteral("vrrPolicy")).toInt(2) : 0;
            st.hdrCapable = o.contains(QStringLiteral("hdr")) || o.contains(QStringLiteral("hdrEnabled"));
            st.hdr = o.contains(QStringLiteral("hdr"))
                ? o.value(QStringLiteral("hdr")).toBool(false)
                : o.value(QStringLiteral("hdrEnabled")).toBool(false);
            st.iccProfilePath = o.value(QStringLiteral("iccProfilePath")).toString();

            for (const QJsonValue &mv : o.value(QStringLiteral("modes")).toArray()) {
                const QJsonObject m = mv.toObject();
                const QJsonObject sz = m.value(QStringLiteral("size")).toObject();
                ModeInfo mi;
                mi.id = m.value(QStringLiteral("id")).toString();
                mi.width = sz.value(QStringLiteral("width")).toInt();
                mi.height = sz.value(QStringLiteral("height")).toInt();
                mi.hz = m.value(QStringLiteral("refreshRate")).toDouble();
                if (mi.width > 0 && mi.height > 0) {
                    st.modes.append(mi);
                    if (mi.id == st.currentModeId) {
                        st.pxW = mi.width;
                        st.pxH = mi.height;
                        st.hz = mi.hz;
                    }
                }
            }
            if (st.pxW == 0) {
                const QJsonObject sz = o.value(QStringLiteral("size")).toObject();
                st.pxW = sz.value(QStringLiteral("width")).toInt();
                st.pxH = sz.value(QStringLiteral("height")).toInt();
            }
            if (st.pxW == 0 && !st.modes.isEmpty()) {
                const ModeInfo *pick = nullptr;
                for (const ModeInfo &mi : st.modes) {
                    if (!st.preferredModeId.isEmpty() && mi.id == st.preferredModeId) {
                        pick = &mi;
                        break;
                    }
                    if (!pick
                        || qint64(mi.width) * mi.height > qint64(pick->width) * pick->height
                        || (mi.width == pick->width && mi.height == pick->height && mi.hz > pick->hz)) {
                        pick = &mi;
                    }
                }
                if (pick) {
                    st.pxW = pick->width;
                    st.pxH = pick->height;
                    st.hz = pick->hz;
                    if (st.currentModeId.isEmpty()) {
                        st.currentModeId = pick->id;
                    }
                }
            }

            const EdidInfo ed = eds.value(st.connector);
            const QJsonObject mm = o.value(QStringLiteral("sizeMM")).toObject();
            st.mmW = mm.value(QStringLiteral("width")).toInt(ed.mmW);
            st.mmH = mm.value(QStringLiteral("height")).toInt(ed.mmH);
            st.maker = ed.maker;
            st.product = ed.product;
            st.serial = ed.serial;

            const QString extraKey = st.maker.isEmpty()
                ? st.connector
                : (st.connector + QLatin1Char('|') + st.maker);
            const KwinOutputExtra extra = kwinExtras.contains(extraKey)
                ? kwinExtras.value(extraKey)
                : kwinExtras.value(st.connector);
            st.colorProfile = normalizeColorProfile(
                o.contains(QStringLiteral("colorProfileSource")) ? o.value(QStringLiteral("colorProfileSource")) : QJsonValue(),
                extra.colorProfileSource);

            QString model = ed.model;
            if (model.startsWith(st.connector + QLatin1Char('-'))) {
                model = model.mid(st.connector.size() + 1);
            }
            const QString niceMaker = makerName(ed.maker);
            if (st.internal) {
                st.name = QStringLiteral("Laptop");
                const double diagIn = (st.mmW > 0 && st.mmH > 0) ? (std::hypot(st.mmW, st.mmH) / 25.4) : 0.0;
                st.model = diagIn > 5.0
                    ? QStringLiteral("Built-in %1 inch").arg(QString::number(diagIn, 'f', 1))
                    : (model.isEmpty() ? st.connector : model);
            } else {
                const QString full = formatMonitorName(niceMaker, model, st.connector);
                st.name = full;
                st.model = full;
            }
            st.id = !st.maker.isEmpty()
                ? (st.serial.isEmpty() ? QStringLiteral("%1-%2").arg(st.maker, st.product)
                                       : QStringLiteral("%1-%2-%3").arg(st.maker, st.product, st.serial))
                : QStringLiteral("conn:%1").arg(st.connector);

            st.suggestedScalePct = suggestedScaleFor(st.pxW, st.pxH, st.mmW, st.mmH, st.internal);
            st.wallpaper = readWallpaperFromState(stateDir, st.connector);
            st.recomputeLogical();
            result.outputs.append(st);
        }
    }

    if (!result.outputs.isEmpty()) {
        bool hasPrimary = false;
        int firstEnabled = -1;
        for (int i = 0; i < result.outputs.size(); ++i) {
            if (result.outputs[i].enabled) {
                if (firstEnabled < 0) firstEnabled = i;
                if (result.outputs[i].primary) hasPrimary = true;
            }
        }
        if (!hasPrimary) {
            result.outputs[firstEnabled >= 0 ? firstEnabled : 0].primary = true;
        }

        // Park disabled outputs neatly to the right of active outputs if they overlap them
        double maxActiveRight = 0.0;
        double minActiveTop = 0.0;
        bool haveActive = false;
        for (const OutputState &s : result.outputs) {
            if (!s.enabled) continue;
            if (!haveActive) {
                maxActiveRight = s.x + s.w;
                minActiveTop = s.y;
                haveActive = true;
            } else {
                maxActiveRight = qMax(maxActiveRight, s.x + s.w);
                minActiveTop = qMin(minActiveTop, s.y);
            }
        }
        if (haveActive) {
            double parkX = std::ceil(maxActiveRight);
            for (OutputState &s : result.outputs) {
                if (s.enabled) continue;
                bool overlaps = false;
                for (const OutputState &other : result.outputs) {
                    if (&other == &s || !other.enabled) continue;
                    if (rectOverlap(s.x, s.y, s.w, s.h, other.x, other.y, other.w, other.h)) {
                        overlaps = true;
                        break;
                    }
                }
                if (overlaps || (std::abs(s.x) < 0.5 && std::abs(s.y) < 0.5)) {
                    s.x = parkX;
                    s.y = std::round(minActiveTop);
                    parkX += std::ceil(qMax(320.0, s.w));
                }
            }
        }

        std::sort(result.outputs.begin(), result.outputs.end(), [](const OutputState &a, const OutputState &b) {
            if (a.enabled != b.enabled) {
                return a.enabled;
            }
            if (std::abs(a.x - b.x) > 1.0) {
                return a.x < b.x;
            }
            return a.y < b.y;
        });
        assignUniqueLabels(result.outputs);
    }

    // Read KWin Xwayland scaling & AllowTearing from kwinrc
    KConfig kwinCfg(configFilePath(QStringLiteral("kwinrc")), KConfig::SimpleConfig);
    const KConfigGroup xw(&kwinCfg, QStringLiteral("Xwayland"));
    double maxScale = 1.0;
    for (const OutputState &s : result.outputs) {
        if (s.enabled) {
            maxScale = qMax(maxScale, s.scale);
        }
    }
    const double xwScale = xw.readEntry(QStringLiteral("Scale"), maxScale);
    result.xwaylandScale = (maxScale > 1.05 && std::abs(xwScale - 1.0) < 0.05) ? 1 : 0;

    const KConfigGroup comp(&kwinCfg, QStringLiteral("Compositing"));
    result.allowTearing = comp.readEntry(QStringLiteral("AllowTearing"), true);

    return result;
}

void DisplayBackend::reload()
{
    if (m_probeInFlight) {
        m_reloadQueued = true;
        return;
    }
    m_probeInFlight = true;
    m_reloadQueued = false;

    const QString stDir = m_skinTheme ? m_skinTheme->stateDir()
                                      : QDir::home().filePath(QStringLiteral(".local/state/rice"));
    const QString keepConn = (m_selectedIndex >= 0 && m_selectedIndex < m_staged.size())
        ? m_staged.at(m_selectedIndex).connector
        : QString();

    auto *watcher = new QFutureWatcher<ProbeResult>(this);
    connect(watcher, &QFutureWatcher<ProbeResult>::finished, this, [this, watcher, keepConn]() {
        const ProbeResult res = watcher->result();
        watcher->deleteLater();
        m_probeInFlight = false;

        if (!m_dirty && !m_pendingRevert) {
            m_live = res.outputs;
            m_staged = res.outputs;
            m_liveXwaylandScale = res.xwaylandScale;
            m_stagedXwaylandScale = res.xwaylandScale;
            m_liveAllowTearing = res.allowTearing;
            m_stagedAllowTearing = res.allowTearing;

            int nextSel = 0;
            bool matched = false;
            if (!keepConn.isEmpty()) {
                for (int i = 0; i < m_staged.size(); ++i) {
                    if (m_staged[i].connector == keepConn) {
                        nextSel = i;
                        matched = true;
                        break;
                    }
                }
            }
            if (!matched) {
                for (int i = 0; i < m_staged.size(); ++i) {
                    if (m_staged[i].primary && m_staged[i].enabled) {
                        nextSel = i;
                        matched = true;
                        break;
                    }
                }
            }
            if (!matched) {
                for (int i = 0; i < m_staged.size(); ++i) {
                    if (m_staged[i].enabled) {
                        nextSel = i;
                        break;
                    }
                }
            }
            m_selectedIndex = m_staged.isEmpty() ? 0 : nextSel;

            recomputeArrangementAndDirty();
            Q_EMIT outputsChanged();
            Q_EMIT selectedIndexChanged();
            emitGlobalSignals();
        }

        if (m_reloadQueued && !m_dirty && !m_pendingRevert) {
            m_reloadQueued = false;
            reload();
        }
    });
    watcher->setFuture(QtConcurrent::run([stDir]() {
        return probeSync(stDir);
    }));
}

QVariantList DisplayBackend::outputs() const
{
    int enabledCount = 0;
    for (const OutputState &s : m_staged) {
        if (s.enabled) {
            ++enabledCount;
        }
    }

    QVariantList list;
    for (int i = 0; i < m_staged.size(); ++i) {
        const OutputState &s = m_staged.at(i);

        QPair<int, int> prefRes{0, 0};
        if (!s.preferredModeId.isEmpty()) {
            for (const ModeInfo &m : s.modes) {
                if (m.id == s.preferredModeId) {
                    prefRes = {m.width, m.height};
                    break;
                }
            }
        }

        // Unique resolutions with preferred native resolution first, then descending by pixel area
        QList<QPair<int, int>> uniqueRes;
        for (const ModeInfo &m : s.modes) {
            const QPair<int, int> key{m.width, m.height};
            if (!uniqueRes.contains(key)) {
                uniqueRes.append(key);
            }
        }
        std::sort(uniqueRes.begin(), uniqueRes.end(), [prefRes](const auto &a, const auto &b) {
            const bool aPref = (prefRes.first > 0 && a == prefRes);
            const bool bPref = (prefRes.first > 0 && b == prefRes);
            if (aPref != bPref) return aPref;
            const qint64 pa = qint64(a.first) * a.second;
            const qint64 pb = qint64(b.first) * b.second;
            if (pa != pb) return pa > pb;
            return a.first > b.first;
        });
        QStringList allResStrings;
        for (const auto &[rw, rh] : uniqueRes) {
            allResStrings << formatRes(rw, rh);
        }

        const QString resNow = formatRes(s.pxW, s.pxH);
        QStringList topResStrings = allResStrings.mid(0, 3);
        if (!resNow.isEmpty() && !topResStrings.contains(resNow) && allResStrings.contains(resNow)) {
            if (topResStrings.size() >= 3) {
                topResStrings[2] = resNow;
            } else {
                topResStrings.append(resNow);
            }
        }

        // Refresh rates for current resolution sorted descending as display strings ("144 Hz", "60 Hz")
        QList<double> rates;
        for (const ModeInfo &m : s.modes) {
            if (m.width == s.pxW && m.height == s.pxH) {
                bool dup = false;
                for (double r : rates) {
                    if (std::abs(r - m.hz) < 0.5) {
                        dup = true;
                        break;
                    }
                }
                if (!dup) {
                    rates.append(m.hz);
                }
            }
        }
        std::sort(rates.begin(), rates.end(), std::greater<double>());
        QStringList rateStrings;
        for (double r : rates) {
            rateStrings << QStringLiteral("%1 Hz").arg(static_cast<int>(std::lround(r)));
        }

        const int scalePct = static_cast<int>(std::lround(s.scale * 100.0));
        const int hzRounded = static_cast<int>(std::lround(s.hz));
        const QString hzNow = hzRounded > 0 ? QStringLiteral("%1 Hz").arg(hzRounded) : QString();
        const QString summary = !s.enabled
            ? QStringLiteral("%1 · off").arg(resNow)
            : QStringLiteral("%1 · %2 Hz · %3%%4")
                  .arg(resNow)
                  .arg(hzRounded)
                  .arg(scalePct)
                  .arg(s.primary ? QStringLiteral(" · main") : QString());

        const int rotIdx = (s.rotation == 2) ? 1 : (s.rotation == 4) ? 2 : (s.rotation == 8) ? 3 : 0;
        const QString vrrLabel = (s.vrrPolicy == 0) ? QStringLiteral("Never")
                               : (s.vrrPolicy == 1) ? QStringLiteral("Always")
                                                    : QStringLiteral("Automatic");
        const int vrrUiIndex = (s.vrrPolicy == 0) ? 0 : (s.vrrPolicy == 2) ? 1 : 2; // Never, Automatic, Always

        list.append(QVariantMap{
            {QStringLiteral("index"), i},
            {QStringLiteral("id"), s.id},
            {QStringLiteral("kscreenId"), s.kscreenId},
            {QStringLiteral("connector"), s.connector},
            {QStringLiteral("name"), s.name},
            {QStringLiteral("label"), s.label},
            {QStringLiteral("model"), s.model},
            {QStringLiteral("glyph"), s.internal ? QStringLiteral("laptop")
                                                 : (s.isTv ? QStringLiteral("tv")
                                                           : (s.primary ? QStringLiteral("desktop_windows") : QStringLiteral("monitor")))},
            {QStringLiteral("internal"), s.internal},
            {QStringLiteral("isTv"), s.isTv},
            {QStringLiteral("primary"), s.primary},
            {QStringLiteral("enabled"), s.enabled},
            {QStringLiteral("canDisable"), s.enabled && enabledCount > 1},
            {QStringLiteral("mirror"), s.mirror},
            {QStringLiteral("x"), s.x},
            {QStringLiteral("y"), s.y},
            {QStringLiteral("w"), s.w},
            {QStringLiteral("h"), s.h},
            {QStringLiteral("logicalW"), s.w},
            {QStringLiteral("logicalH"), s.h},
            {QStringLiteral("pxW"), s.pxW},
            {QStringLiteral("pxH"), s.pxH},
            {QStringLiteral("hz"), s.hz},
            {QStringLiteral("hzRounded"), hzRounded},
            {QStringLiteral("currentHz"), hzNow},
            {QStringLiteral("scale"), s.scale},
            {QStringLiteral("scalePct"), scalePct},
            {QStringLiteral("suggestedScale"), s.suggestedScalePct},
            {QStringLiteral("suggestedScalePct"), s.suggestedScalePct},
            {QStringLiteral("brightness"), s.brightness},
            {QStringLiteral("hasBrightness"), s.brightness >= 0},
            {QStringLiteral("brightnessSupported"), s.brightness >= 0},
            {QStringLiteral("vrrPolicy"), s.vrrPolicy},
            {QStringLiteral("vrrUiIndex"), vrrUiIndex},
            {QStringLiteral("vrrLabel"), vrrLabel},
            {QStringLiteral("hasVrr"), s.vrrCapable},
            {QStringLiteral("vrrCapable"), s.vrrCapable},
            {QStringLiteral("hdr"), s.hdr},
            {QStringLiteral("hasHdr"), s.hdrCapable},
            {QStringLiteral("hdrCapable"), s.hdrCapable},
            {QStringLiteral("colorProfile"), s.colorProfile},
            {QStringLiteral("iccProfilePath"), s.iccProfilePath},
            {QStringLiteral("rotation"), s.rotation},
            {QStringLiteral("rotationIndex"), rotIdx},
            {QStringLiteral("currentRes"), resNow},
            {QStringLiteral("resolution"), resNow},
            {QStringLiteral("resolutions"), topResStrings},
            {QStringLiteral("allResolutions"), allResStrings},
            {QStringLiteral("refreshRates"), rateStrings},
            {QStringLiteral("currentModeId"), s.currentModeId},
            {QStringLiteral("wallpaper"), s.wallpaper},
            {QStringLiteral("thumb"), s.wallpaper},
            {QStringLiteral("summary"), summary},
        });
    }
    return list;
}

void DisplayBackend::setSelectedIndex(int index)
{
    if (index < 0 || index >= m_staged.size() || m_selectedIndex == index) {
        return;
    }
    m_selectedIndex = index;
    Q_EMIT selectedIndexChanged();
}

void DisplayBackend::setResolution(int index, const QString &res)
{
    if (index < 0 || index >= m_staged.size()) {
        return;
    }
    static const QRegularExpression rx(QStringLiteral(R"((\d+)\s*[×xX]\s*(\d+))"));
    const auto m = rx.match(res);
    if (!m.hasMatch()) {
        return;
    }
    const int wantW = m.captured(1).toInt();
    const int wantH = m.captured(2).toInt();

    OutputState &st = m_staged[index];
    const ModeInfo *best = nullptr;
    for (const ModeInfo &mode : st.modes) {
        if (mode.width == wantW && mode.height == wantH) {
            if (!best || std::abs(mode.hz - st.hz) < std::abs(best->hz - st.hz)) {
                best = &mode;
            }
        }
    }
    if (!best) {
        return;
    }
    st.currentModeId = best->id;
    st.pxW = best->width;
    st.pxH = best->height;
    st.hz = best->hz;
    st.recomputeLogical();
    assignUniqueLabels(m_staged);
    recomputeArrangementAndDirty();
    Q_EMIT outputsChanged();
}

void DisplayBackend::setRefreshRate(int index, const QVariant &hzVar)
{
    if (index < 0 || index >= m_staged.size()) {
        return;
    }
    double wantHz = 0.0;
    if (hzVar.typeId() == QMetaType::QString) {
        static const QRegularExpression rx(QStringLiteral(R"(([0-9]+(?:\.[0-9]+)?))"));
        const auto m = rx.match(hzVar.toString());
        if (m.hasMatch()) {
            wantHz = m.captured(1).toDouble();
        }
    } else {
        wantHz = hzVar.toDouble();
    }
    if (wantHz <= 0.0) {
        return;
    }

    OutputState &st = m_staged[index];
    const ModeInfo *best = nullptr;
    for (const ModeInfo &mode : st.modes) {
        if (mode.width == st.pxW && mode.height == st.pxH) {
            if (!best || std::abs(mode.hz - wantHz) < std::abs(best->hz - wantHz)) {
                best = &mode;
            }
        }
    }
    if (!best) {
        return;
    }
    st.currentModeId = best->id;
    st.hz = best->hz;
    recomputeArrangementAndDirty();
    Q_EMIT outputsChanged();
}

void DisplayBackend::setScale(int index, double scale)
{
    if (index < 0 || index >= m_staged.size()) {
        return;
    }
    double normalized = (scale > 10.0) ? (scale / 100.0) : scale;
    normalized = qBound(0.5, std::round(normalized * 20.0) / 20.0, 3.0);
    OutputState &st = m_staged[index];
    if (std::abs(st.scale - normalized) < 0.001) {
        return;
    }
    st.scale = normalized;
    st.recomputeLogical();
    recomputeArrangementAndDirty();
    Q_EMIT outputsChanged();
}

void DisplayBackend::setPrimary(int index, bool primary)
{
    if (index < 0 || index >= m_staged.size() || !primary || !m_staged[index].enabled) {
        return;
    }
    for (int i = 0; i < m_staged.size(); ++i) {
        m_staged[i].primary = (i == index);
    }
    recomputeArrangementAndDirty();
    Q_EMIT outputsChanged();
}

void DisplayBackend::setEnabled(int index, bool enabled)
{
    if (index < 0 || index >= m_staged.size() || m_staged[index].enabled == enabled) {
        return;
    }
    if (!enabled) {
        int enabledCount = 0;
        for (const OutputState &s : m_staged) {
            if (s.enabled) {
                ++enabledCount;
            }
        }
        if (enabledCount <= 1) {
            return;
        }
        m_staged[index].enabled = false;
        if (m_staged[index].primary) {
            m_staged[index].primary = false;
            for (OutputState &s : m_staged) {
                if (s.enabled) {
                    s.primary = true;
                    break;
                }
            }
        }
    } else {
        OutputState &st = m_staged[index];
        st.enabled = true;
        if ((st.pxW <= 0 || st.currentModeId.isEmpty()) && !st.modes.isEmpty()) {
            const ModeInfo *pick = &st.modes.first();
            for (const ModeInfo &mi : st.modes) {
                if (!st.preferredModeId.isEmpty() && mi.id == st.preferredModeId) {
                    pick = &mi;
                    break;
                }
            }
            st.currentModeId = pick->id;
            st.pxW = pick->width;
            st.pxH = pick->height;
            st.hz = pick->hz;
            st.recomputeLogical();
        }
        // Make sure newly re-enabled output doesn't overlap or float away from other active outputs
        bool overlaps = false;
        bool touchesAny = false;
        bool hasOther = false;
        double maxRight = 0.0;
        double alignY = 0.0;
        for (int i = 0; i < m_staged.size(); ++i) {
            if (i == index || !m_staged[i].enabled) continue;
            const OutputState &o = m_staged[i];
            if (!hasOther || o.x + o.w > maxRight) {
                maxRight = o.x + o.w;
                alignY = o.y;
            }
            hasOther = true;
            if (rectOverlap(st.x, st.y, st.w, st.h, o.x, o.y, o.w, o.h)) {
                overlaps = true;
            }
            if (rectTouching(st.x, st.y, st.w, st.h, o.x, o.y, o.w, o.h)) {
                touchesAny = true;
            }
        }
        if (hasOther && (overlaps || !touchesAny)) {
            st.x = std::ceil(maxRight);
            st.y = std::round(alignY);
        }
    }

    // Keep active desktop origin normalized at (0, 0)
    bool haveActive = false;
    double minX = 0.0;
    double minY = 0.0;
    for (const OutputState &s : m_staged) {
        if (!s.enabled) continue;
        if (!haveActive) {
            minX = s.x;
            minY = s.y;
            haveActive = true;
        } else {
            minX = qMin(minX, s.x);
            minY = qMin(minY, s.y);
        }
    }
    if (haveActive && (std::abs(minX) >= 0.5 || std::abs(minY) >= 0.5)) {
        for (OutputState &s : m_staged) {
            s.x = std::round(s.x - minX);
            s.y = std::round(s.y - minY);
        }
    }

    assignUniqueLabels(m_staged);
    recomputeArrangementAndDirty();
    Q_EMIT outputsChanged();
}

void DisplayBackend::setBrightness(int index, const QVariant &pctVar)
{
    if (index < 0 || index >= m_staged.size()) {
        return;
    }
    double raw = pctVar.toDouble();
    const int pct = qBound(0, static_cast<int>(std::lround((raw > 0.0 && raw <= 1.0) ? (raw * 100.0) : raw)), 100);
    if (m_staged[index].brightness == pct) {
        return;
    }
    m_staged[index].brightness = pct;
    recomputeArrangementAndDirty();
    Q_EMIT outputsChanged();
}

void DisplayBackend::setVrrPolicy(int index, const QVariant &policy)
{
    if (index < 0 || index >= m_staged.size()) {
        return;
    }
    int kscreenVrr = m_staged[index].vrrPolicy;
    if (policy.typeId() == QMetaType::QString) {
        const QString s = policy.toString().trimmed().toLower();
        if (s == QLatin1String("never")) kscreenVrr = 0;
        else if (s == QLatin1String("always")) kscreenVrr = 1;
        else if (s == QLatin1String("automatic")) kscreenVrr = 2;
    } else {
        const int v = policy.toInt();
        if (v >= 0 && v <= 2) {
            kscreenVrr = v;
        }
    }
    if (m_staged[index].vrrPolicy == kscreenVrr) {
        return;
    }
    m_staged[index].vrrPolicy = kscreenVrr;
    recomputeArrangementAndDirty();
    Q_EMIT outputsChanged();
}

void DisplayBackend::setHdr(int index, bool enabled)
{
    if (index < 0 || index >= m_staged.size() || m_staged[index].hdr == enabled) {
        return;
    }
    m_staged[index].hdr = enabled;
    recomputeArrangementAndDirty();
    Q_EMIT outputsChanged();
}

void DisplayBackend::setColorProfile(int index, const QVariant &profile)
{
    if (index < 0 || index >= m_staged.size()) {
        return;
    }
    QString val = QStringLiteral("sRGB");
    if (profile.typeId() == QMetaType::QString) {
        const QString s = profile.toString().trimmed().toLower();
        if (s.contains(QLatin1String("edid"))) val = QStringLiteral("EDID");
        else if (s.contains(QLatin1String("icc"))) val = QStringLiteral("ICC");
        else val = QStringLiteral("sRGB");
    } else {
        const int idx = profile.toInt();
        if (idx == 1) val = QStringLiteral("EDID");
        else if (idx == 2) val = QStringLiteral("ICC");
        else val = QStringLiteral("sRGB");
    }
    if (m_staged[index].colorProfile == val) {
        return;
    }
    m_staged[index].colorProfile = val;
    recomputeArrangementAndDirty();
    Q_EMIT outputsChanged();
}

void DisplayBackend::setRotation(int index, const QVariant &rotation)
{
    if (index < 0 || index >= m_staged.size()) {
        return;
    }
    int rot = 1;
    if (rotation.typeId() == QMetaType::QString) {
        const QString s = rotation.toString().trimmed().toLower();
        if (s == QLatin1String("left") || s == QLatin1String("portrait")) rot = 2;
        else if (s == QLatin1String("inverted") || s == QLatin1String("upside down")) rot = 4;
        else if (s == QLatin1String("right")) rot = 8;
        else rot = 1;
    } else {
        const int v = rotation.toInt();
        // Support both KScreen bitmask (1, 2, 4, 8) and UI index (0, 1, 2, 3)
        if (v == 0) rot = 1;
        else if (v == 1 || v == 2 || v == 4 || v == 8) rot = v;
        else if (v == 3) rot = 8;
    }
    OutputState &st = m_staged[index];
    if (st.rotation == rot) {
        return;
    }
    st.rotation = rot;
    st.recomputeLogical();
    assignUniqueLabels(m_staged);
    recomputeArrangementAndDirty();
    Q_EMIT outputsChanged();
}

void DisplayBackend::moveOutput(int index, double x, double y, bool snap)
{
    if (index < 0 || index >= m_staged.size() || !m_staged[index].enabled) {
        return;
    }
    OutputState &cur = m_staged[index];
    double nx = std::round(x);
    double ny = std::round(y);

    QList<int> others;
    for (int i = 0; i < m_staged.size(); ++i) {
        if (i != index && m_staged[i].enabled && !m_staged[i].mirror) {
            others.append(i);
        }
    }
    if (others.isEmpty()) {
        cur.x = 0.0;
        cur.y = 0.0;
        recomputeArrangementAndDirty();
        Q_EMIT outputsChanged();
        return;
    }

    auto overlapsAnyOther = [&](double tx, double ty) -> bool {
        for (int i : others) {
            const OutputState &o = m_staged.at(i);
            if (rectOverlap(tx, ty, cur.w, cur.h, o.x, o.y, o.w, o.h)) {
                return true;
            }
        }
        return false;
    };

    if (snap) {
        // Magnetic edge snap against every other enabled output on the desk
        constexpr double kSnap = 120.0;
        double bestDx = kSnap + 1.0;
        double bestDy = kSnap + 1.0;
        double snappedX = nx;
        double snappedY = ny;

        for (int i : others) {
            const OutputState &o = m_staged.at(i);
            const bool nearY = (ny < o.y + o.h + cur.h) && (ny + cur.h > o.y - o.h);
            const bool nearX = (nx < o.x + o.w + cur.w) && (nx + cur.w > o.x - o.w);
            if (nearY) {
                const double xCands[] = {o.x + o.w, o.x - cur.w, o.x, o.x + o.w - cur.w};
                for (double cx : xCands) {
                    const double d = std::abs(nx - cx);
                    if (d < bestDx) {
                        bestDx = d;
                        snappedX = std::round(cx);
                    }
                }
            }
            if (nearX) {
                const double yCands[] = {o.y + o.h, o.y - cur.h, o.y, o.y + o.h - cur.h};
                for (double cy : yCands) {
                    const double d = std::abs(ny - cy);
                    if (d < bestDy) {
                        bestDy = d;
                        snappedY = std::round(cy);
                    }
                }
            }
        }

        if (bestDx <= kSnap) nx = snappedX;
        if (bestDy <= kSnap) ny = snappedY;
    }

    // Resolve overlaps respecting drag direction (normalized center separation) and supporting
    // clean horizontal insertion between monitors in a row.
    {
        int bestHit = -1;
        double bestArea = 0.0;
        for (int i : others) {
            const OutputState &o = m_staged.at(i);
            double ow = 0.0, oh = 0.0;
            if (rectOverlap(nx, ny, cur.w, cur.h, o.x, o.y, o.w, o.h, &ow, &oh)) {
                const double area = ow * oh;
                if (area > bestArea) {
                    bestArea = area;
                    bestHit = i;
                }
            }
        }
        if (bestHit >= 0) {
            const OutputState &hit = m_staged.at(bestHit);
            const double dcx = (nx + cur.w * 0.5) - (hit.x + hit.w * 0.5);
            const double dcy = (ny + cur.h * 0.5) - (hit.y + hit.h * 0.5);
            const double normX = std::abs(dcx) / ((cur.w + hit.w) * 0.5);
            const double normY = std::abs(dcy) / ((cur.h + hit.h) * 0.5);

            if (normX >= normY || std::abs(dcy) <= qMin(cur.h, hit.h) * 0.35) {
                const double candX = (dcx < 0.0) ? std::floor(hit.x - cur.w) : std::ceil(hit.x + hit.w);
                if (!overlapsAnyOther(candX, ny)) {
                    nx = candX;
                } else {
                    // Horizontal insertion between monitors: open a slot at the seam
                    const double seamX = (dcx < 0.0) ? hit.x : std::ceil(hit.x + hit.w);
                    const double shift = std::ceil(cur.w);
                    for (int i : others) {
                        if (m_staged[i].x >= seamX - 1.0) {
                            m_staged[i].x = std::round(m_staged[i].x + shift);
                        }
                    }
                    nx = std::round(seamX);
                }
            } else {
                ny = (dcy < 0.0) ? std::floor(hit.y - cur.h) : std::ceil(hit.y + hit.h);
            }
        }
    }

    // Bounded directional fallback if any residual overlap remains (e.g. mixed 2D layouts)
    for (int iter = 0; iter < 4 * m_staged.size(); ++iter) {
        bool hitAny = false;
        for (int i : others) {
            const OutputState &o = m_staged.at(i);
            if (!rectOverlap(nx, ny, cur.w, cur.h, o.x, o.y, o.w, o.h)) {
                continue;
            }
            hitAny = true;
            const double dcx = (nx + cur.w * 0.5) - (o.x + o.w * 0.5);
            const double dcy = (ny + cur.h * 0.5) - (o.y + o.h * 0.5);
            const double normX = std::abs(dcx) / ((cur.w + o.w) * 0.5);
            const double normY = std::abs(dcy) / ((cur.h + o.h) * 0.5);
            const QPair<double, double> hFirst = (dcx < 0.0)
                ? QPair<double, double>{o.x - (nx + cur.w), 0.0}
                : QPair<double, double>{o.x + o.w - nx, 0.0};
            const QPair<double, double> hSecond = (dcx < 0.0)
                ? QPair<double, double>{o.x + o.w - nx, 0.0}
                : QPair<double, double>{o.x - (nx + cur.w), 0.0};
            const QPair<double, double> vFirst = (dcy < 0.0)
                ? QPair<double, double>{0.0, o.y - (ny + cur.h)}
                : QPair<double, double>{0.0, o.y + o.h - ny};
            const QPair<double, double> vSecond = (dcy < 0.0)
                ? QPair<double, double>{0.0, o.y + o.h - ny}
                : QPair<double, double>{0.0, o.y - (ny + cur.h)};

            QList<QPair<double, double>> order = (normX >= normY)
                ? QList<QPair<double, double>>{hFirst, hSecond, vFirst, vSecond}
                : QList<QPair<double, double>>{vFirst, vSecond, hFirst, hSecond};
            auto chosen = order.first();
            for (const auto &mv : order) {
                const double tx = (mv.first > 0.0) ? std::ceil(nx + mv.first) : std::floor(nx + mv.first);
                const double ty = (mv.second > 0.0) ? std::ceil(ny + mv.second) : std::floor(ny + mv.second);
                if (!overlapsAnyOther(tx, ty)) {
                    chosen = mv;
                    break;
                }
            }
            nx = (chosen.first > 0.0) ? std::ceil(nx + chosen.first) : std::floor(nx + chosen.first);
            ny = (chosen.second > 0.0) ? std::ceil(ny + chosen.second) : std::floor(ny + chosen.second);
            break;
        }
        if (!hitAny) break;
    }

    // If snapping is enabled and the dragged screen ended up detached in empty space, pull it flush
    if (snap) {
        bool touchesAny = false;
        for (int i : others) {
            const OutputState &o = m_staged.at(i);
            if (rectTouching(nx, ny, cur.w, cur.h, o.x, o.y, o.w, o.h)) {
                touchesAny = true;
                break;
            }
        }
        if (!touchesAny) {
            bool found = false;
            double bestDist2 = 0.0;
            double bestX = nx;
            double bestY = ny;
            for (int i : others) {
                const OutputState &o = m_staged.at(i);
                const double minOverlapY = qMin(64.0, qMin(cur.h, o.h) * 0.5);
                const double minOverlapX = qMin(64.0, qMin(cur.w, o.w) * 0.5);
                const double clampY = qBound(o.y - cur.h + minOverlapY, ny, o.y + o.h - minOverlapY);
                const double clampX = qBound(o.x - cur.w + minOverlapX, nx, o.x + o.w - minOverlapX);
                const QPair<double, double> cands[] = {
                    {std::ceil(o.x + o.w), std::round(clampY)},
                    {std::floor(o.x - cur.w), std::round(clampY)},
                    {std::round(clampX), std::ceil(o.y + o.h)},
                    {std::round(clampX), std::floor(o.y - cur.h)},
                };
                for (const auto &[cx, cy] : cands) {
                    if (overlapsAnyOther(cx, cy)) continue;
                    const double dx = cx - nx;
                    const double dy = cy - ny;
                    const double dist2 = dx * dx + dy * dy;
                    if (!found || dist2 < bestDist2) {
                        found = true;
                        bestDist2 = dist2;
                        bestX = cx;
                        bestY = cy;
                    }
                }
            }
            if (found) {
                nx = bestX;
                ny = bestY;
            }
        }
    }

    cur.x = nx;
    cur.y = ny;

    // Close any gap left behind in the remaining monitors (e.g. after dragging a middle monitor to an end)
    if (snap && others.size() >= 2) {
        QList<int> allActive = others;
        allActive.prepend(index);
        for (int pass = 0; pass < allActive.size(); ++pass) {
            QSet<int> visited;
            QList<int> stack{index};
            while (!stack.isEmpty()) {
                const int u = stack.takeLast();
                if (visited.contains(u)) continue;
                visited.insert(u);
                for (int v : allActive) {
                    if (!visited.contains(v)
                        && rectTouching(m_staged[u].x, m_staged[u].y, m_staged[u].w, m_staged[u].h,
                                        m_staged[v].x, m_staged[v].y, m_staged[v].w, m_staged[v].h)) {
                        stack.append(v);
                    }
                }
            }
            if (visited.size() == allActive.size()) {
                break;
            }
            // Find the closest unvisited output to the visited component and slide its entire sub-component flush
            int bestU = -1;
            int bestV = -1;
            double bestGap = 1e18;
            for (int u : allActive) {
                if (visited.contains(u)) continue;
                for (int v : visited) {
                    const double gx = qMax(0.0, qMax(m_staged[u].x - (m_staged[v].x + m_staged[v].w),
                                                     m_staged[v].x - (m_staged[u].x + m_staged[u].w)));
                    const double gy = qMax(0.0, qMax(m_staged[u].y - (m_staged[v].y + m_staged[v].h),
                                                     m_staged[v].y - (m_staged[u].y + m_staged[u].h)));
                    const double gap = gx + gy;
                    if (gap < bestGap) {
                        bestGap = gap;
                        bestU = u;
                        bestV = v;
                    }
                }
            }
            if (bestU < 0 || bestV < 0) {
                break;
            }
            // Collect connected component containing bestU among unvisited outputs
            QSet<int> comp;
            QList<int> cstack{bestU};
            while (!cstack.isEmpty()) {
                const int a = cstack.takeLast();
                if (comp.contains(a)) continue;
                comp.insert(a);
                for (int b : allActive) {
                    if (!visited.contains(b) && !comp.contains(b)
                        && rectTouching(m_staged[a].x, m_staged[a].y, m_staged[a].w, m_staged[a].h,
                                        m_staged[b].x, m_staged[b].y, m_staged[b].w, m_staged[b].h)) {
                        cstack.append(b);
                    }
                }
            }
            const OutputState &u = m_staged.at(bestU);
            const OutputState &v = m_staged.at(bestV);
            const double gx = qMax(0.0, qMax(u.x - (v.x + v.w), v.x - (u.x + u.w)));
            const double gy = qMax(0.0, qMax(u.y - (v.y + v.h), v.y - (u.y + u.h)));
            double tx = 0.0;
            double ty = 0.0;
            if (gx >= gy) {
                tx = (u.x >= v.x + v.w) ? (std::ceil(v.x + v.w) - u.x) : (std::floor(v.x - u.w) - u.x);
                const double minOvY = qMin(64.0, qMin(u.h, v.h) * 0.5);
                const double clampedY = qBound(v.y - u.h + minOvY, u.y, v.y + v.h - minOvY);
                ty = std::round(clampedY - u.y);
            } else {
                ty = (u.y >= v.y + v.h) ? (std::ceil(v.y + v.h) - u.y) : (std::floor(v.y - u.h) - u.y);
                const double minOvX = qMin(64.0, qMin(u.w, v.w) * 0.5);
                const double clampedX = qBound(v.x - u.w + minOvX, u.x, v.x + v.w - minOvX);
                tx = std::round(clampedX - u.x);
            }
            bool bad = false;
            for (int a : comp) {
                for (int b : visited) {
                    if (rectOverlap(m_staged[a].x + tx, m_staged[a].y + ty, m_staged[a].w, m_staged[a].h,
                                    m_staged[b].x, m_staged[b].y, m_staged[b].w, m_staged[b].h)) {
                        bad = true;
                        break;
                    }
                }
                if (bad) break;
            }
            if (bad) {
                break;
            }
            for (int a : comp) {
                m_staged[a].x = std::round(m_staged[a].x + tx);
                m_staged[a].y = std::round(m_staged[a].y + ty);
            }
        }
    }

    // Normalize coordinates so top-left of active desktop bounding box is (0, 0)
    double minX = cur.x;
    double minY = cur.y;
    for (const OutputState &s : m_staged) {
        if (!s.enabled) continue;
        minX = qMin(minX, s.x);
        minY = qMin(minY, s.y);
    }
    if (std::abs(minX) >= 0.5 || std::abs(minY) >= 0.5) {
        for (OutputState &s : m_staged) {
            s.x = std::round(s.x - minX);
            s.y = std::round(s.y - minY);
        }
    }

    if (m_arrangementMode != QLatin1String("fine")) {
        m_arrangementMode = QStringLiteral("fine");
        Q_EMIT arrangementModeChanged();
        Q_EMIT arrangementChanged();
    }
    recomputeArrangementAndDirty();
    Q_EMIT outputsChanged();
}

void DisplayBackend::setXwaylandScale(const QVariant &mode)
{
    int val = 0;
    if (mode.typeId() == QMetaType::Bool) {
        val = mode.toBool() ? 1 : 0;
    } else if (mode.typeId() == QMetaType::QString) {
        const QString s = mode.toString().trimmed().toLower();
        val = (s.contains(QLatin1String("themselves")) || s == QLatin1String("apps") || s == QLatin1String("1")) ? 1 : 0;
    } else {
        val = mode.toInt() ? 1 : 0;
    }
    if (m_stagedXwaylandScale == val) {
        return;
    }
    m_stagedXwaylandScale = val;
    recomputeArrangementAndDirty();
    emitGlobalSignals();
}

void DisplayBackend::setAllowTearing(bool allow)
{
    if (m_stagedAllowTearing == allow) {
        return;
    }
    m_stagedAllowTearing = allow;
    recomputeArrangementAndDirty();
    emitGlobalSignals();
}

void DisplayBackend::alignArrangement(const QVariant &modeVar)
{
    QString modeStr = QStringLiteral("fine");
    if (modeVar.typeId() == QMetaType::QString) {
        const QString s = modeVar.toString().trimmed().toLower();
        if (s.contains(QLatin1String("top"))) modeStr = QStringLiteral("top");
        else if (s.contains(QLatin1String("bottom"))) modeStr = QStringLiteral("bottom");
        else modeStr = QStringLiteral("fine");
    } else {
        const int idx = modeVar.toInt();
        if (idx == 1) modeStr = QStringLiteral("top");
        else if (idx == 2) modeStr = QStringLiteral("bottom");
        else modeStr = QStringLiteral("fine");
    }

    QList<int> order;
    for (int i = 0; i < m_staged.size(); ++i) {
        if (m_staged[i].enabled) {
            order.append(i);
        }
    }
    if (order.size() < 2) {
        if (m_arrangementMode != modeStr) {
            m_arrangementMode = modeStr;
            Q_EMIT arrangementModeChanged();
            Q_EMIT arrangementChanged();
        }
        recomputeArrangementAndDirty();
        return;
    }

    std::sort(order.begin(), order.end(), [this](int a, int b) {
        if (std::abs(m_staged[a].x - m_staged[b].x) > 1.0) {
            return m_staged[a].x < m_staged[b].x;
        }
        return m_staged[a].y < m_staged[b].y;
    });

    double curX = 0.0;
    if (modeStr == QLatin1String("top")) {
        for (int idx : order) {
            m_staged[idx].x = std::round(curX);
            m_staged[idx].y = 0.0;
            curX += std::ceil(m_staged[idx].w);
        }
    } else if (modeStr == QLatin1String("bottom")) {
        double maxH = 0.0;
        for (int idx : order) {
            maxH = qMax(maxH, m_staged[idx].h);
        }
        for (int idx : order) {
            m_staged[idx].x = std::round(curX);
            m_staged[idx].y = std::round(maxH - m_staged[idx].h);
            curX += std::ceil(m_staged[idx].w);
        }
    } else {
        double minY = 0.0;
        for (int k = 0; k < order.size(); ++k) {
            OutputState &s = m_staged[order[k]];
            s.x = std::round(curX);
            if (k == 0) {
                minY = s.y;
            } else {
                const OutputState &prev = m_staged[order[k - 1]];
                s.y = qBound(prev.y - s.h + 64.0, s.y, prev.y + prev.h - 64.0);
                minY = qMin(minY, s.y);
            }
            curX += std::ceil(s.w);
        }
        for (int idx : order) {
            m_staged[idx].y = std::round(m_staged[idx].y - minY);
        }
    }

    // Keep any disabled outputs parked neatly to the right of the aligned active row
    double parkX = std::ceil(curX);
    for (OutputState &s : m_staged) {
        if (!s.enabled) {
            s.x = parkX;
            s.y = 0.0;
            parkX += std::ceil(qMax(320.0, s.w));
        }
    }

    if (m_arrangementMode != modeStr) {
        m_arrangementMode = modeStr;
        Q_EMIT arrangementModeChanged();
        Q_EMIT arrangementChanged();
    }
    recomputeArrangementAndDirty();
    Q_EMIT outputsChanged();
}

void DisplayBackend::identifyScreens()
{
    QVariantList labels;
    for (const OutputState &s : m_staged) {
        labels.append(QVariantMap{
            {QStringLiteral("connector"), s.connector},
            {QStringLiteral("name"), s.name},
            {QStringLiteral("label"), s.label},
            {QStringLiteral("model"), s.model},
            {QStringLiteral("primary"), s.primary},
            {QStringLiteral("enabled"), s.enabled},
        });
    }
    Q_EMIT identifyRequested(labels);
}

void DisplayBackend::recomputeArrangementAndDirty()
{
    // Arrangement check (matches atom/displays.py, over enabled non-mirror outputs)
    QList<int> active;
    for (int i = 0; i < m_staged.size(); ++i) {
        if (m_staged[i].enabled && !m_staged[i].mirror) {
            active.append(i);
        }
    }

    QStringList problems;
    for (int ai = 0; ai < active.size(); ++ai) {
        const int i = active.at(ai);
        for (int aj = ai + 1; aj < active.size(); ++aj) {
            const int j = active.at(aj);
            double ow = 0.0, oh = 0.0;
            if (rectOverlap(m_staged[i].x, m_staged[i].y, m_staged[i].w, m_staged[i].h,
                            m_staged[j].x, m_staged[j].y, m_staged[j].w, m_staged[j].h,
                            &ow, &oh)) {
                problems << QStringLiteral("%1 and %2 overlap by %3 × %4 px")
                    .arg(m_staged[i].label, m_staged[j].label)
                    .arg(static_cast<int>(std::lround(ow)))
                    .arg(static_cast<int>(std::lround(oh)));
            }
        }
    }

    if (active.size() > 1) {
        QSet<int> visited;
        QList<int> stack{active.first()};
        for (int i : active) {
            if (m_staged[i].primary) {
                stack = {i};
                break;
            }
        }
        while (!stack.isEmpty()) {
            const int cur = stack.takeLast();
            if (visited.contains(cur)) continue;
            visited.insert(cur);
            for (int j : active) {
                if (!visited.contains(j)
                    && rectTouching(m_staged[cur].x, m_staged[cur].y, m_staged[cur].w, m_staged[cur].h,
                                    m_staged[j].x, m_staged[j].y, m_staged[j].w, m_staged[j].h)) {
                    stack.append(j);
                }
            }
        }
        for (int i : active) {
            if (!visited.contains(i)) {
                problems << QStringLiteral("%1 doesn't touch the other screens").arg(m_staged[i].label);
            }
        }
    }

    const QString newHint = problems.isEmpty()
        ? QStringLiteral("Arrangement looks good")
        : problems.join(QStringLiteral("; "));
    if (m_arrangementHint != newHint) {
        m_arrangementHint = newHint;
        Q_EMIT arrangementHintChanged();
        Q_EMIT arrangementChanged();
    }

    bool isDirty = (m_staged.size() != m_live.size())
        || (m_stagedXwaylandScale != m_liveXwaylandScale)
        || (m_stagedAllowTearing != m_liveAllowTearing);
    if (!isDirty) {
        for (int i = 0; i < m_staged.size(); ++i) {
            if (!(m_staged[i] == m_live[i])) {
                isDirty = true;
                break;
            }
        }
    }
    if (m_dirty != isDirty) {
        m_dirty = isDirty;
        Q_EMIT dirtyChanged();
    }
}

void DisplayBackend::applyStateList(const QList<OutputState> &target,
                                    const QList<OutputState> &baseline,
                                    int targetXwayland,
                                    int baselineXwayland,
                                    bool targetTearing,
                                    bool baselineTearing)
{
    auto findBaseline = [&baseline](const QString &connector) -> const OutputState * {
        for (const OutputState &cand : baseline) {
            if (cand.connector == connector) {
                return &cand;
            }
        }
        return nullptr;
    };

    bool priorityChanged = false;
    for (const OutputState &t : target) {
        const OutputState *b = findBaseline(t.connector);
        if (!b || t.primary != b->primary || t.enabled != b->enabled) {
            priorityChanged = true;
            break;
        }
    }

    QHash<QString, int> priorities;
    int nextPrio = 2;
    for (const OutputState &t : target) {
        if (!t.enabled) continue;
        priorities.insert(t.connector, t.primary ? 1 : nextPrio++);
    }

    QStringList kscreenArgs;
    for (int i = 0; i < target.size(); ++i) {
        const OutputState &t = target.at(i);
        const OutputState *b = findBaseline(t.connector);
        const QString pfx = QStringLiteral("output.%1.").arg(t.connector);

        if (!b || t.enabled != b->enabled) {
            kscreenArgs << (pfx + (t.enabled ? QStringLiteral("enable") : QStringLiteral("disable")));
        }
        if (!t.enabled) {
            continue;
        }

        const bool forceFull = (!b || !b->enabled);
        if (forceFull || t.currentModeId != b->currentModeId) {
            if (!t.currentModeId.isEmpty()) {
                kscreenArgs << (pfx + QStringLiteral("mode.") + t.currentModeId);
            }
        }
        if (forceFull || std::abs(t.scale - b->scale) >= 0.001) {
            kscreenArgs << (pfx + QStringLiteral("scale.") + QString::number(t.scale, 'g', 4));
        }
        if (forceFull || t.rotation != b->rotation) {
            kscreenArgs << (pfx + QStringLiteral("rotation.") + rotationToCli(t.rotation));
        }
        if (forceFull || std::abs(t.x - b->x) >= 0.5 || std::abs(t.y - b->y) >= 0.5) {
            kscreenArgs << (pfx + QStringLiteral("position.%1,%2")
                                .arg(static_cast<int>(std::lround(t.x)))
                                .arg(static_cast<int>(std::lround(t.y))));
        }
        if (priorityChanged && priorities.contains(t.connector)) {
            kscreenArgs << (pfx + QStringLiteral("priority.%1").arg(priorities.value(t.connector)));
        }
        if (t.brightness >= 0 && (forceFull || t.brightness != b->brightness)) {
            kscreenArgs << (pfx + QStringLiteral("brightness.%1").arg(t.brightness));
        }
        if (t.vrrCapable && (forceFull || t.vrrPolicy != b->vrrPolicy)) {
            kscreenArgs << (pfx + QStringLiteral("vrrpolicy.") + vrrToCli(t.vrrPolicy));
        }
        if (t.hdrCapable && (forceFull || t.hdr != b->hdr)) {
            kscreenArgs << (pfx + QStringLiteral("hdr.") + (t.hdr ? QStringLiteral("enable") : QStringLiteral("disable")));
        }
        if (forceFull || t.colorProfile != b->colorProfile) {
            kscreenArgs << (pfx + QStringLiteral("colorProfileSource.") + t.colorProfile);
        }
    }

    if (!kscreenArgs.isEmpty()) {
        QProcess::execute(QStringLiteral("kscreen-doctor"), kscreenArgs);
    }

    bool kwinChanged = false;
    if (targetXwayland != baselineXwayland) {
        double maxScale = 1.0;
        for (const OutputState &s : target) {
            if (s.enabled) {
                maxScale = qMax(maxScale, s.scale);
            }
        }
        const QString scaleStr = (targetXwayland == 1)
            ? QStringLiteral("1")
            : QString::number(maxScale, 'g', 4);
        QProcess::execute(QStringLiteral("kwriteconfig6"), {
            QStringLiteral("--file"), QStringLiteral("kwinrc"),
            QStringLiteral("--group"), QStringLiteral("Xwayland"),
            QStringLiteral("--key"), QStringLiteral("Scale"),
            QStringLiteral("--notify"),
            scaleStr,
        });
        kwinChanged = true;
    }
    if (targetTearing != baselineTearing) {
        QProcess::execute(QStringLiteral("kwriteconfig6"), {
            QStringLiteral("--file"), QStringLiteral("kwinrc"),
            QStringLiteral("--group"), QStringLiteral("Compositing"),
            QStringLiteral("--key"), QStringLiteral("AllowTearing"),
            QStringLiteral("--notify"),
            targetTearing ? QStringLiteral("true") : QStringLiteral("false"),
        });
        kwinChanged = true;
    }
    if (kwinChanged) {
        QDBusMessage msg = QDBusMessage::createMethodCall(
            QStringLiteral("org.kde.KWin"),
            QStringLiteral("/KWin"),
            QStringLiteral("org.kde.KWin"),
            QStringLiteral("reconfigure"));
        QDBusConnection::sessionBus().asyncCall(msg);
    }
}

QString DisplayBackend::buildRevertSummary() const
{
    QStringList parts;
    for (const OutputState &s : m_staged) {
        const OutputState *lp = nullptr;
        for (const OutputState &cand : m_live) {
            if (cand.connector == s.connector) {
                lp = &cand;
                break;
            }
        }
        if (!lp) continue;
        const OutputState &l = *lp;
        QStringList changes;
        if (s.enabled != l.enabled) {
            changes << (s.enabled ? QStringLiteral("turned on") : QStringLiteral("turned off"));
        }
        if (s.enabled) {
            if (s.currentModeId != l.currentModeId) {
                changes << QStringLiteral("%1 @ %2 Hz").arg(formatRes(s.pxW, s.pxH)).arg(static_cast<int>(std::lround(s.hz)));
            }
            if (std::abs(s.scale - l.scale) >= 0.001) {
                changes << QStringLiteral("%1% scale").arg(static_cast<int>(std::lround(s.scale * 100.0)));
            }
            if (s.rotation != l.rotation) {
                changes << QStringLiteral("rotation %1").arg(rotationToCli(s.rotation));
            }
            if (std::abs(s.x - l.x) >= 0.5 || std::abs(s.y - l.y) >= 0.5) {
                changes << QStringLiteral("position");
            }
            if (s.primary && !l.primary) {
                changes << QStringLiteral("main screen");
            }
            if (s.hdrCapable && s.hdr != l.hdr) {
                changes << (s.hdr ? QStringLiteral("HDR on") : QStringLiteral("HDR off"));
            }
        }
        if (!changes.isEmpty()) {
            parts << QStringLiteral("%1: %2").arg(s.label, changes.join(QStringLiteral(", ")));
        }
    }
    return parts.isEmpty() ? QStringLiteral("Display configuration updated") : parts.join(QStringLiteral(" · "));
}

void DisplayBackend::applyChanges()
{
    if (!m_dirty) {
        return;
    }

    // Determine whether risky display geometry/mode changes require the 15-second Keep/Revert prompt
    bool needsConfirm = false;
    for (const OutputState &s : m_staged) {
        const OutputState *lp = nullptr;
        for (const OutputState &cand : m_live) {
            if (cand.connector == s.connector) {
                lp = &cand;
                break;
            }
        }
        if (!lp) continue;
        const OutputState &l = *lp;
        if (s.enabled != l.enabled
            || s.currentModeId != l.currentModeId
            || std::abs(s.scale - l.scale) >= 0.001
            || s.rotation != l.rotation
            || std::abs(s.x - l.x) >= 0.5
            || std::abs(s.y - l.y) >= 0.5
            || s.primary != l.primary
            || (s.hdrCapable && s.hdr != l.hdr)) {
            needsConfirm = true;
            break;
        }
    }

    m_revertSnapshot = m_live;
    m_revertXwaylandScale = m_liveXwaylandScale;
    m_revertAllowTearing = m_liveAllowTearing;
    m_revertSummary = buildRevertSummary();

    applyStateList(m_staged, m_live,
                   m_stagedXwaylandScale, m_liveXwaylandScale,
                   m_stagedAllowTearing, m_liveAllowTearing);

    if (needsConfirm) {
        m_pendingRevert = true;
        m_revertSeconds = 15;
        m_revertTimer.start();
        emitRevertSignals();
    } else {
        m_live = m_staged;
        m_liveXwaylandScale = m_stagedXwaylandScale;
        m_liveAllowTearing = m_stagedAllowTearing;
        recomputeArrangementAndDirty();
        Q_EMIT applied();
        scheduleReload(500);
    }
}

void DisplayBackend::discardChanges()
{
    m_staged = m_live;
    m_stagedXwaylandScale = m_liveXwaylandScale;
    m_stagedAllowTearing = m_liveAllowTearing;
    recomputeArrangementAndDirty();
    Q_EMIT outputsChanged();
    emitGlobalSignals();
}

void DisplayBackend::keepChanges()
{
    m_revertTimer.stop();
    m_pendingRevert = false;
    m_revertSeconds = 0;
    m_revertSummary.clear();
    m_live = m_staged;
    m_liveXwaylandScale = m_stagedXwaylandScale;
    m_liveAllowTearing = m_stagedAllowTearing;
    m_revertSnapshot.clear();
    recomputeArrangementAndDirty();
    emitRevertSignals();
    Q_EMIT applied();
    scheduleReload(500);
}

void DisplayBackend::revertChanges()
{
    m_revertTimer.stop();
    const bool hadPending = m_pendingRevert;
    m_pendingRevert = false;
    m_revertSeconds = 0;
    m_revertSummary.clear();

    if (!m_revertSnapshot.isEmpty()) {
        applyStateList(m_revertSnapshot, m_staged,
                       m_revertXwaylandScale, m_stagedXwaylandScale,
                       m_revertAllowTearing, m_stagedAllowTearing);
        m_live = m_revertSnapshot;
        m_staged = m_revertSnapshot;
        m_liveXwaylandScale = m_revertXwaylandScale;
        m_stagedXwaylandScale = m_revertXwaylandScale;
        m_liveAllowTearing = m_revertAllowTearing;
        m_stagedAllowTearing = m_revertAllowTearing;
        m_revertSnapshot.clear();
    } else {
        m_staged = m_live;
        m_stagedXwaylandScale = m_liveXwaylandScale;
        m_stagedAllowTearing = m_liveAllowTearing;
    }

    recomputeArrangementAndDirty();
    if (hadPending) {
        emitRevertSignals();
    }
    Q_EMIT outputsChanged();
    emitGlobalSignals();
    scheduleReload(500);
}
