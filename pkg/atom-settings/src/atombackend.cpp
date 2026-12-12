#include "atombackend.h"

#include <QDateTime>
#include <QDBusConnection>
#include <QDBusMessage>
#include <QDBusPendingCall>
#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QFutureWatcher>
#include <QJsonArray>
#include <QJsonDocument>
#include <QProcess>
#include <QSaveFile>
#include <QtConcurrent/QtConcurrentRun>
#include <cmath>

namespace {

QJsonObject readJsonObj(const QString &path)
{
    QFile f(path);
    if (!f.open(QIODevice::ReadOnly)) {
        return {};
    }
    const QJsonDocument doc = QJsonDocument::fromJson(f.readAll());
    return doc.isObject() ? doc.object() : QJsonObject{};
}

QString runPython(const QStringList &args, int timeoutMs = 2000)
{
    QProcess proc;
    proc.start(QStringLiteral("python3"), args);
    if (!proc.waitForStarted(timeoutMs)) {
        return {};
    }
    if (!proc.waitForFinished(timeoutMs)) {
        proc.kill();
        proc.waitForFinished(200);
        return {};
    }
    if (proc.exitStatus() != QProcess::NormalExit || proc.exitCode() != 0) {
        return {};
    }
    return QString::fromUtf8(proc.readAllStandardOutput()).trimmed();
}

QString normalizeFeatureMode(const QString &raw)
{
    const QString s = raw.trimmed().toLower();
    if (s == QLatin1String("on") || s == QLatin1String("1") || s == QLatin1String("true")) {
        return QStringLiteral("on");
    }
    if (s == QLatin1String("off") || s == QLatin1String("2") || s == QLatin1String("false")) {
        return QStringLiteral("off");
    }
    return QStringLiteral("auto");
}

int modeToIndex(const QString &mode)
{
    if (mode == QLatin1String("on")) return 1;
    if (mode == QLatin1String("off")) return 2;
    return 0;
}

// Game Keeper's options: QML key, settings.json "gamekeeper" key, default. atom/gamekeeper/options.py has the
// same keys and defaults (keep them in step); what is specific to a setup is opt-in (false).
struct KeeperOpt {
    const char *qml;
    const char *key;
    bool def;
};
const KeeperOpt kKeeperOpts[] = {
    {"notify", "notify", true},
    {"driverNotice", "driver_notice", true},
    {"cacheWatch", "cache_watch", true},
    {"protonAutoupdate", "proton_autoupdate", false},
    {"nvidiaCacheEnv", "nvidia_cache_env", false},
    {"performance", "performance", true},
    {"sessionLog", "session_log", true},
    {"fpsLog", "fps_log", false},
};

QString normalizePadMode(const QString &raw)
{
    const QString s = raw.trimmed().toLower();
    if (s == QLatin1String("desktop") || s == QLatin1String("1")) {
        return QStringLiteral("desktop");
    }
    if (s == QLatin1String("game") || s == QLatin1String("2")) {
        return QStringLiteral("game");
    }
    return QStringLiteral("auto");
}

QString padModeLabel(const QString &mode)
{
    if (mode == QLatin1String("desktop")) return QStringLiteral("Desktop");
    if (mode == QLatin1String("game")) return QStringLiteral("Game");
    return QStringLiteral("Automatic");
}

} // namespace

AtomBackend::AtomBackend(const QString &repoRoot, const QString &themeShotPath, QObject *parent)
    : QObject(parent)
    , m_repoRoot(repoRoot)
    , m_themeShotPath(themeShotPath)
{
    // Populate sensible defaults immediately so QML never renders empty on frame 1
    m_liveBattery = QVariantMap{
        {QStringLiteral("powerProfile"), true},
        {QStringLiteral("keyboardLights"), true},
        {QStringLiteral("laptopScreen"), true},
        {QStringLiteral("autoStart"), false},
        {QStringLiteral("autoOnUnplug"), false},
        {QStringLiteral("startMode"), QStringLiteral("manual")},
        {QStringLiteral("onNow"), false},
        {QStringLiteral("onBattery"), false},
        {QStringLiteral("hasBattery"), false},
        {QStringLiteral("summary"), QStringLiteral("On battery only · off now")},
    };
    m_stagedBattery = m_liveBattery;

    m_livePad = QVariantMap{
        {QStringLiteral("mode"), QStringLiteral("auto")},
        {QStringLiteral("speed"), 1700},
        {QStringLiteral("scroll"), 18},
        {QStringLiteral("deadzone"), 0.14},
        {QStringLiteral("oskAuto"), true},
        {QStringLiteral("oskPosition"), QStringLiteral("bottom")},
        {QStringLiteral("running"), false},
        {QStringLiteral("liveMode"), QStringLiteral("desktop")},
        {QStringLiteral("pads"), QVariantList{}},
        {QStringLiteral("padName"), QString()},
        {QStringLiteral("summary"), QStringLiteral("Automatic")},
    };
    m_stagedPad = m_livePad;

    for (const KeeperOpt &o : kKeeperOpts) {
        m_liveKeeper.insert(QString::fromLatin1(o.qml), o.def);
    }
    m_stagedKeeper = m_liveKeeper;

    ProbeData empty;
    empty.version = QStringLiteral("1.1.5");
    rebuildDoors(empty);

    reload();
}

QString AtomBackend::settingsFilePath()
{
    const QString xdg = qEnvironmentVariable("XDG_CONFIG_HOME");
    const QString base = xdg.isEmpty() ? QDir::home().filePath(QStringLiteral(".config")) : xdg;
    return QDir(base).filePath(QStringLiteral("atom-plasma/settings.json"));
}

AtomBackend::ProbeData AtomBackend::probeSync(const QString &repoRoot)
{
    ProbeData data;

    // 1. Settings merged over settings.default.json
    const QJsonObject defaults = readJsonObj(QDir(repoRoot).filePath(QStringLiteral("settings.default.json")));
    const QJsonObject user = readJsonObj(settingsFilePath());
    data.mergedSettings = defaults;
    for (auto it = user.begin(); it != user.end(); ++it) {
        data.mergedSettings.insert(it.key(), it.value());
    }

    // 2. Unified tiered module registry + capabilities + version from atom.modules / atom.caps
    const QString pyCode = QStringLiteral(
        "import json, sys; sys.path.insert(0, sys.argv[1]); "
        "import atom; from atom import caps, modules; "
        "print(json.dumps({"
        "'version': getattr(atom, '__version__', ''), "
        "'found': caps.found(), "
        "'native': modules.state_list(tiers=('native',)), "
        "'optional': modules.state_list(tiers=modules.EXTERNAL_TIERS)"
        "}))");
    const QString capsOut = runPython({QStringLiteral("-c"), pyCode, repoRoot}, 4000);
    if (!capsOut.isEmpty()) {
        const QJsonObject obj = QJsonDocument::fromJson(capsOut.toUtf8()).object();
        data.version = obj.value(QStringLiteral("version")).toString();
        data.capsFound = obj.value(QStringLiteral("found")).toObject().toVariantMap();
        data.nativeModules = obj.value(QStringLiteral("native")).toArray();
        data.optionalModules = obj.value(QStringLiteral("optional")).toArray();
    }

    // 3. Battery saver status
    const QString battScript = QDir(repoRoot).filePath(QStringLiteral("bin/battery-saver.py"));
    if (QFileInfo::exists(battScript)) {
        const QString out = runPython({battScript, QStringLiteral("status")}, 2000);
        if (!out.isEmpty()) {
            data.batteryStatus = QJsonDocument::fromJson(out.toUtf8()).object();
        }
    }

    // 4. Pad daemon status
    const QString padScript = QDir(repoRoot).filePath(QStringLiteral("bin/pad.py"));
    if (QFileInfo::exists(padScript)) {
        const QString out = runPython({padScript, QStringLiteral("status")}, 1500);
        if (!out.isEmpty()) {
            data.padStatus = QJsonDocument::fromJson(out.toUtf8()).object();
        }
    }

    // 5. Game Keeper's status (Proton builds, games handed over, last sessions)
    const QString keeperBin = QDir(repoRoot).filePath(QStringLiteral("bin/gamekeeper"));
    if (QFileInfo::exists(keeperBin)) {
        const QString out = runPython({keeperBin, QStringLiteral("status"), QStringLiteral("--json")}, 4000);
        if (!out.isEmpty()) {
            data.keeperStatus = QJsonDocument::fromJson(out.toUtf8()).object();
        }
    }

    // 6. Manager status cache
    const QString xdgCache = qEnvironmentVariable("XDG_CACHE_HOME");
    const QString cacheBase = xdgCache.isEmpty() ? QDir::home().filePath(QStringLiteral(".cache")) : xdgCache;
    data.managerStatus = readJsonObj(QDir(cacheBase).filePath(QStringLiteral("rice/manager-status.json")));
    if (data.version.isEmpty()) {
        data.version = data.managerStatus.value(QStringLiteral("version")).toString(QStringLiteral("1.1.5"));
    }

    return data;
}

void AtomBackend::reload()
{
    const QString root = m_repoRoot;
    auto *watcher = new QFutureWatcher<ProbeData>(this);
    connect(watcher, &QFutureWatcher<ProbeData>::finished, this, [this, watcher]() {
        const ProbeData res = watcher->result();
        watcher->deleteLater();
        applyProbe(res);
    });
    watcher->setFuture(QtConcurrent::run([root]() {
        return probeSync(root);
    }));
}

void AtomBackend::applyProbe(const ProbeData &data)
{
    const auto has = [&](const QString &cap) {
        return data.capsFound.value(cap, false).toBool();
    };
    const QJsonObject featsCfg = data.mergedSettings.value(QStringLiteral("features")).toObject();
    const QJsonObject modsCfg = data.mergedSettings.value(QStringLiteral("modules")).toObject();

    // Populate Native Modules dynamically from atom.modules (tier: "native")
    m_features.clear();
    for (const QJsonValue &mv : data.nativeModules) {
        const QJsonObject mo = mv.toObject();
        const QString id = mo.value(QStringLiteral("id")).toString();
        if (id.isEmpty()) {
            continue;
        }
        FeatureSpec fs;
        fs.id = id;
        fs.name = mo.value(QStringLiteral("name")).toString(id);
        fs.glyph = mo.value(QStringLiteral("icon")).toString(QStringLiteral("toggle_on"));
        fs.desc = mo.value(QStringLiteral("subtitle")).toString();
        fs.found = mo.value(QStringLiteral("detected")).toBool(true);
        fs.foundText = mo.value(QStringLiteral("foundText")).toString(fs.found ? QStringLiteral("Available") : QStringLiteral("Not detected"));
        QString rawMode = mo.value(QStringLiteral("mode")).toString();
        if (rawMode.isEmpty()) {
            const QJsonObject mc = modsCfg.value(id).toObject();
            rawMode = mc.value(QStringLiteral("mode")).toString();
            if (rawMode.isEmpty()) {
                rawMode = featsCfg.value(id).toString(QStringLiteral("auto"));
            }
        }
        fs.liveMode = normalizeFeatureMode(rawMode);
        fs.stagedMode = fs.liveMode;
        fs.settingsPage = mo.value(QStringLiteral("ui")).toObject().value(QStringLiteral("settings_page")).toString();
        fs.isModule = false;
        m_features.append(fs);
    }

    // Battery saver staged/live options
    const QJsonObject battCfg = data.mergedSettings.value(QStringLiteral("battery_saver")).toObject();
    const bool autoStart = battCfg.value(QStringLiteral("auto_start")).toBool(false);
    const bool onNow = data.batteryStatus.value(QStringLiteral("on")).toBool(false);
    const bool onBatt = data.batteryStatus.value(QStringLiteral("battery")).toBool(false);
    m_liveBattery = QVariantMap{
        {QStringLiteral("powerProfile"), battCfg.value(QStringLiteral("power_profile")).toBool(true)},
        {QStringLiteral("keyboardLights"), battCfg.value(QStringLiteral("keyboard_lights")).toBool(true)},
        {QStringLiteral("laptopScreen"), battCfg.value(QStringLiteral("laptop_screen")).toBool(true)},
        {QStringLiteral("autoStart"), autoStart},
        {QStringLiteral("autoOnUnplug"), autoStart},
        {QStringLiteral("startMode"), autoStart ? QStringLiteral("unplug") : QStringLiteral("manual")},
        {QStringLiteral("onNow"), onNow},
        {QStringLiteral("onBattery"), onBatt},
        {QStringLiteral("hasBattery"), has(QStringLiteral("battery"))},
        {QStringLiteral("summary"), onNow ? QStringLiteral("On now")
                                          : (onBatt ? QStringLiteral("On battery · off now")
                                                    : QStringLiteral("On battery only · off now"))},
    };
    m_stagedBattery = m_liveBattery;

    // Controller (pad) staged/live options
    const QJsonObject padCfg = data.mergedSettings.value(QStringLiteral("pad")).toObject();
    QString mode = normalizePadMode(padCfg.value(QStringLiteral("mode")).toString(QStringLiteral("auto")));
    const bool padRunning = !data.padStatus.isEmpty();
    if (padRunning) {
        const QString forced = data.padStatus.value(QStringLiteral("forced")).toString();
        mode = forced.isEmpty() ? QStringLiteral("auto") : normalizePadMode(forced);
    }
    QVariantList padList;
    QString padName;
    for (const QJsonValue &pv : data.padStatus.value(QStringLiteral("pads")).toArray()) {
        const QJsonObject po = pv.toObject();
        const QString nm = po.value(QStringLiteral("name")).toString();
        if (padName.isEmpty()) {
            padName = nm;
        }
        padList.append(QVariantMap{
            {QStringLiteral("name"), nm},
            {QStringLiteral("path"), po.value(QStringLiteral("path")).toString()},
            {QStringLiteral("grabbed"), po.value(QStringLiteral("grabbed")).toBool()},
        });
    }
    const QString oskPos = (padCfg.value(QStringLiteral("osk_position")).toString() == QLatin1String("top"))
        ? QStringLiteral("top")
        : QStringLiteral("bottom");
    const QString padSummary = padName.isEmpty()
        ? QStringLiteral("%1 · no controller").arg(padModeLabel(mode))
        : QStringLiteral("%1 · %2").arg(padModeLabel(mode), padName);

    m_livePad = QVariantMap{
        {QStringLiteral("mode"), mode},
        {QStringLiteral("speed"), qBound(600, padCfg.value(QStringLiteral("speed")).toInt(1700), 3000)},
        {QStringLiteral("scroll"), qBound(6, padCfg.value(QStringLiteral("scroll")).toInt(18), 40)},
        {QStringLiteral("deadzone"), qBound(0.05, padCfg.value(QStringLiteral("deadzone")).toDouble(0.14), 0.30)},
        {QStringLiteral("oskAuto"), padCfg.value(QStringLiteral("osk_auto")).toBool(true)},
        {QStringLiteral("oskPosition"), oskPos},
        {QStringLiteral("running"), padRunning},
        {QStringLiteral("liveMode"), data.padStatus.value(QStringLiteral("mode")).toString(QStringLiteral("desktop"))},
        {QStringLiteral("pads"), padList},
        {QStringLiteral("padName"), padName},
        {QStringLiteral("summary"), padSummary},
    };
    m_stagedPad = m_livePad;

    // Game Keeper: options + status
    const QJsonObject keeperCfg = data.mergedSettings.value(QStringLiteral("gamekeeper")).toObject();
    m_liveKeeper.clear();
    for (const KeeperOpt &o : kKeeperOpts) {
        m_liveKeeper.insert(QString::fromLatin1(o.qml), keeperCfg.value(QString::fromLatin1(o.key)).toBool(o.def));
    }
    const QJsonObject ks = data.keeperStatus;
    m_liveKeeper.insert(QStringLiteral("steam"), ks.value(QStringLiteral("steam")).toBool(false));
    m_liveKeeper.insert(QStringLiteral("nvidia"), ks.value(QStringLiteral("nvidia")).toBool(false));
    m_liveKeeper.insert(QStringLiteral("driver"), ks.value(QStringLiteral("driver")).toString());
    m_liveKeeper.insert(QStringLiteral("lastCheck"), ks.value(QStringLiteral("lastCheck")).toString());
    m_liveKeeper.insert(QStringLiteral("proton"), ks.value(QStringLiteral("proton")).toArray().toVariantList());
    m_liveKeeper.insert(QStringLiteral("games"), ks.value(QStringLiteral("games")).toArray().toVariantList());
    m_liveKeeper.insert(QStringLiteral("nearLimit"), ks.value(QStringLiteral("nearLimit")).toArray().toVariantList());
    m_stagedKeeper = m_liveKeeper;

    rebuildDoors(data);
    recomputeDirty();

    Q_EMIT featuresChanged();
    Q_EMIT batteryChanged();
    Q_EMIT padChanged();
    Q_EMIT keeperChanged();
    Q_EMIT doorsChanged();
}

void AtomBackend::rebuildDoors(const ProbeData &data)
{
    const QString ver = data.version.isEmpty() ? QStringLiteral("1.1.5") : data.version;
    const bool avail = data.managerStatus.value(QStringLiteral("available")).toBool(false);
    const bool crit = data.managerStatus.value(QStringLiteral("critical")).toBool(false);
    const QString latest = data.managerStatus.value(QStringLiteral("latest")).toString(ver);
    const QString channel = data.mergedSettings.value(QStringLiteral("updates")).toObject()
        .value(QStringLiteral("channel")).toString(QStringLiteral("stable"));
    QString chanLabel = channel;
    if (!chanLabel.isEmpty()) chanLabel[0] = chanLabel[0].toUpper();

    const QString updateDesc = crit
        ? QStringLiteral("%1 channel · %2 · critical update %3 waiting").arg(chanLabel, ver, latest)
        : (avail ? QStringLiteral("%1 channel · %2 · update %3 available").arg(chanLabel, ver, latest)
                 : QStringLiteral("%1 channel · %2 · up to date").arg(chanLabel, ver));

    QStringList optionalNames;
    int optionalOn = 0;
    for (const QJsonValue &ov : data.optionalModules) {
        const QJsonObject oo = ov.toObject();
        const QString nm = oo.value(QStringLiteral("name")).toString();
        if (!nm.isEmpty()) {
            optionalNames << nm;
        }
        if (oo.value(QStringLiteral("enabled")).toBool(false)) {
            ++optionalOn;
        }
    }
    QString optionalDesc;
    if (optionalNames.isEmpty()) {
        optionalDesc = QStringLiteral("Optional & custom desktop extensions");
    } else {
        const QString listStr = optionalNames.size() <= 4
            ? optionalNames.join(QStringLiteral(", "))
            : QStringLiteral("%1 +%2 more").arg(optionalNames.mid(0, 3).join(QStringLiteral(", "))).arg(optionalNames.size() - 3);
        optionalDesc = QStringLiteral("%1 · %2 on").arg(listStr).arg(optionalOn);
    }

    const QVariantList themeParts{
        QVariantMap{{QStringLiteral("id"), QStringLiteral("walls")}, {QStringLiteral("tab"), QStringLiteral("walls")},
                    {QStringLiteral("glyph"), QStringLiteral("image")},
                    {QStringLiteral("name"), QStringLiteral("Wallpapers")}, {QStringLiteral("desc"), QStringLiteral("Every screen's picture, from yours or wallhaven")}},
        QVariantMap{{QStringLiteral("id"), QStringLiteral("colours")}, {QStringLiteral("tab"), QStringLiteral("colours")},
                    {QStringLiteral("glyph"), QStringLiteral("palette")},
                    {QStringLiteral("name"), QStringLiteral("Colours")}, {QStringLiteral("desc"), QStringLiteral("Automatic from the wallpaper, or yours")}},
        QVariantMap{{QStringLiteral("id"), QStringLiteral("looks")}, {QStringLiteral("tab"), QStringLiteral("looks")},
                    {QStringLiteral("glyph"), QStringLiteral("bookmarks")},
                    {QStringLiteral("name"), QStringLiteral("Saved looks")}, {QStringLiteral("desc"), QStringLiteral("Themes to come back to")}},
        QVariantMap{{QStringLiteral("id"), QStringLiteral("launcher")}, {QStringLiteral("tab"), QStringLiteral("launcher")},
                    {QStringLiteral("glyph"), QStringLiteral("apps")},
                    {QStringLiteral("name"), QStringLiteral("Launcher")}, {QStringLiteral("desc"), QStringLiteral("Its style, size and backdrop")}},
        QVariantMap{{QStringLiteral("id"), QStringLiteral("desktop")}, {QStringLiteral("tab"), QStringLiteral("desktop")},
                    {QStringLiteral("glyph"), QStringLiteral("desktop_windows")},
                    {QStringLiteral("name"), QStringLiteral("Desktop")}, {QStringLiteral("desc"), QStringLiteral("The bar, the top bar, the desk")}},
        QVariantMap{{QStringLiteral("id"), QStringLiteral("lights")}, {QStringLiteral("tab"), QStringLiteral("lights")},
                    {QStringLiteral("glyph"), QStringLiteral("keyboard")},
                    {QStringLiteral("name"), QStringLiteral("Lighting")}, {QStringLiteral("desc"), QStringLiteral("The keyboards' colours")}},
        QVariantMap{{QStringLiteral("id"), QStringLiteral("modules")}, {QStringLiteral("tab"), QStringLiteral("modules")},
                    {QStringLiteral("glyph"), QStringLiteral("extension")},
                    {QStringLiteral("name"), QStringLiteral("Misc Modules")}, {QStringLiteral("desc"), optionalDesc}},
    };

    const QVariantList managerCards{
        QVariantMap{{QStringLiteral("id"), QStringLiteral("updates")}, {QStringLiteral("glyph"), QStringLiteral("update")},
                    {QStringLiteral("name"), QStringLiteral("Updates")}, {QStringLiteral("desc"), updateDesc}},
        QVariantMap{{QStringLiteral("id"), QStringLiteral("health")}, {QStringLiteral("glyph"), QStringLiteral("health_and_safety")},
                    {QStringLiteral("name"), QStringLiteral("Health")}, {QStringLiteral("desc"), QStringLiteral("Run doctor health checks")}},
        QVariantMap{{QStringLiteral("id"), QStringLiteral("credits")}, {QStringLiteral("glyph"), QStringLiteral("favorite")},
                    {QStringLiteral("name"), QStringLiteral("Credits")}, {QStringLiteral("desc"), QStringLiteral("Who made Atom, what it stands on")}},
        QVariantMap{{QStringLiteral("id"), QStringLiteral("system")}, {QStringLiteral("glyph"), QStringLiteral("memory")},
                    {QStringLiteral("name"), QStringLiteral("System")}, {QStringLiteral("desc"), QStringLiteral("This machine, ready for a bug report")}},
    };

    m_doors = QVariantMap{
        // Flat top-level keys consumed by AtomDoorPage.qml & AtomFeaturesPage.qml
        {QStringLiteral("themeShot"), m_themeShotPath},
        {QStringLiteral("themeSummary"), QStringLiteral("Wallpapers, colours, launcher, desktop, lighting, modules")},
        {QStringLiteral("optionalSummary"), optionalDesc},
        {QStringLiteral("optionalCount"), optionalNames.size()},
        {QStringLiteral("version"), ver},
        {QStringLiteral("updateState"), updateDesc},
        {QStringLiteral("healthState"), QStringLiteral("Run doctor health checks")},
        {QStringLiteral("theme"), QVariantMap{
            {QStringLiteral("id"), QStringLiteral("atom_theme")},
            {QStringLiteral("title"), QStringLiteral("Theme")},
            {QStringLiteral("openLabel"), QStringLiteral("Open the Theme page")},
            {QStringLiteral("shortcut"), QStringList{QStringLiteral("Meta"), QStringLiteral("Shift"), QStringLiteral("W")}},
            {QStringLiteral("where"), QStringLiteral("the launcher")},
            {QStringLiteral("shot"), m_themeShotPath},
            {QStringLiteral("parts"), themeParts},
        }},
        {QStringLiteral("manager"), QVariantMap{
            {QStringLiteral("id"), QStringLiteral("atom_manager")},
            {QStringLiteral("title"), QStringLiteral("Atom Manager")},
            {QStringLiteral("openLabel"), QStringLiteral("Open Atom Manager")},
            {QStringLiteral("shortcut"), QStringList{QStringLiteral("F1")}},
            {QStringLiteral("where"), QStringLiteral("the launcher")},
            {QStringLiteral("version"), ver},
            {QStringLiteral("available"), avail},
            {QStringLiteral("critical"), crit},
            {QStringLiteral("latest"), latest},
            {QStringLiteral("channel"), channel},
            {QStringLiteral("cards"), managerCards},
        }},
    };
}

QVariantList AtomBackend::features() const
{
    QVariantList list;
    for (const FeatureSpec &f : m_features) {
        const bool effective = (f.stagedMode == QLatin1String("on"))
            || (f.stagedMode == QLatin1String("auto") && f.found);
        list.append(QVariantMap{
            {QStringLiteral("id"), f.id},
            {QStringLiteral("name"), f.name},
            {QStringLiteral("glyph"), f.glyph},
            {QStringLiteral("desc"), f.desc},
            {QStringLiteral("what"), f.desc},
            {QStringLiteral("found"), f.foundText},
            {QStringLiteral("detected"), f.found},
            {QStringLiteral("foundText"), f.foundText},
            {QStringLiteral("mode"), f.stagedMode},
            {QStringLiteral("modeIndex"), modeToIndex(f.stagedMode)},
            {QStringLiteral("active"), effective},
            {QStringLiteral("effective"), effective},
            {QStringLiteral("settingsPage"), f.settingsPage},
            {QStringLiteral("isModule"), f.isModule},
        });
    }
    return list;
}

void AtomBackend::setFeatureMode(const QString &id, const QString &mode)
{
    const QString norm = normalizeFeatureMode(mode);
    for (FeatureSpec &f : m_features) {
        if (f.id == id) {
            if (f.stagedMode == norm) {
                return;
            }
            f.stagedMode = norm;
            recomputeDirty();
            Q_EMIT featuresChanged();
            return;
        }
    }
}

void AtomBackend::setBatteryOption(const QString &key, const QVariant &value)
{
    if (key == QLatin1String("powerProfile")
        || key == QLatin1String("keyboardLights")
        || key == QLatin1String("laptopScreen")) {
        const bool b = value.toBool();
        if (m_stagedBattery.value(key).toBool() == b) {
            return;
        }
        m_stagedBattery.insert(key, b);
    } else if (key == QLatin1String("autoStart") || key == QLatin1String("autoOnUnplug")) {
        const bool b = value.toBool();
        if (m_stagedBattery.value(QStringLiteral("autoStart")).toBool() == b) {
            return;
        }
        m_stagedBattery.insert(QStringLiteral("autoStart"), b);
        m_stagedBattery.insert(QStringLiteral("autoOnUnplug"), b);
        m_stagedBattery.insert(QStringLiteral("startMode"), b ? QStringLiteral("unplug") : QStringLiteral("manual"));
    } else if (key == QLatin1String("startMode")) {
        const QString s = value.toString().trimmed().toLower();
        const bool b = (s == QLatin1String("unplug") || s == QLatin1String("1") || s == QLatin1String("true"));
        if (m_stagedBattery.value(QStringLiteral("autoStart")).toBool() == b) {
            return;
        }
        m_stagedBattery.insert(QStringLiteral("autoStart"), b);
        m_stagedBattery.insert(QStringLiteral("autoOnUnplug"), b);
        m_stagedBattery.insert(QStringLiteral("startMode"), b ? QStringLiteral("unplug") : QStringLiteral("manual"));
    } else {
        return;
    }

    recomputeDirty();
    Q_EMIT batteryChanged();
}

void AtomBackend::setPadOption(const QString &key, const QVariant &value)
{
    if (key == QLatin1String("mode")) {
        const QString m = normalizePadMode(value.toString());
        if (m_stagedPad.value(QStringLiteral("mode")).toString() == m) {
            return;
        }
        m_stagedPad.insert(QStringLiteral("mode"), m);
    } else if (key == QLatin1String("speed")) {
        const int v = qBound(600, static_cast<int>(std::lround(value.toDouble())), 3000);
        if (m_stagedPad.value(QStringLiteral("speed")).toInt() == v) {
            return;
        }
        m_stagedPad.insert(QStringLiteral("speed"), v);
    } else if (key == QLatin1String("scroll")) {
        const int v = qBound(6, static_cast<int>(std::lround(value.toDouble())), 40);
        if (m_stagedPad.value(QStringLiteral("scroll")).toInt() == v) {
            return;
        }
        m_stagedPad.insert(QStringLiteral("scroll"), v);
    } else if (key == QLatin1String("deadzone")) {
        const double v = qBound(0.05, std::round(value.toDouble() * 100.0) / 100.0, 0.30);
        if (std::abs(m_stagedPad.value(QStringLiteral("deadzone")).toDouble() - v) < 0.001) {
            return;
        }
        m_stagedPad.insert(QStringLiteral("deadzone"), v);
    } else if (key == QLatin1String("oskAuto")) {
        const bool b = value.toBool();
        if (m_stagedPad.value(QStringLiteral("oskAuto")).toBool() == b) {
            return;
        }
        m_stagedPad.insert(QStringLiteral("oskAuto"), b);
    } else if (key == QLatin1String("oskPosition")) {
        const QString s = value.toString().trimmed().toLower();
        const QString pos = (s == QLatin1String("top") || s == QLatin1String("1"))
            ? QStringLiteral("top")
            : QStringLiteral("bottom");
        if (m_stagedPad.value(QStringLiteral("oskPosition")).toString() == pos) {
            return;
        }
        m_stagedPad.insert(QStringLiteral("oskPosition"), pos);
    } else {
        return;
    }

    recomputeDirty();
    Q_EMIT padChanged();
}

void AtomBackend::setKeeperOption(const QString &key, bool value)
{
    if (!m_stagedKeeper.contains(key) || m_stagedKeeper.value(key).toBool() == value) {
        return;
    }
    m_stagedKeeper.insert(key, value);
    recomputeDirty();
    Q_EMIT keeperChanged();
}

void AtomBackend::recomputeDirty()
{
    bool isDirty = false;
    for (const FeatureSpec &f : m_features) {
        if (f.stagedMode != f.liveMode) {
            isDirty = true;
            break;
        }
    }
    if (!isDirty) {
        for (const QString &k : {QStringLiteral("powerProfile"), QStringLiteral("keyboardLights"),
                                 QStringLiteral("laptopScreen"), QStringLiteral("autoStart")}) {
            if (m_stagedBattery.value(k) != m_liveBattery.value(k)) {
                isDirty = true;
                break;
            }
        }
    }
    if (!isDirty) {
        for (const QString &k : {QStringLiteral("mode"), QStringLiteral("speed"), QStringLiteral("scroll"),
                                 QStringLiteral("oskAuto"), QStringLiteral("oskPosition")}) {
            if (m_stagedPad.value(k) != m_livePad.value(k)) {
                isDirty = true;
                break;
            }
        }
        if (std::abs(m_stagedPad.value(QStringLiteral("deadzone")).toDouble()
                     - m_livePad.value(QStringLiteral("deadzone")).toDouble()) >= 0.001) {
            isDirty = true;
        }
    }
    if (!isDirty) {
        for (const KeeperOpt &o : kKeeperOpts) {
            const QString k = QString::fromLatin1(o.qml);
            if (m_stagedKeeper.value(k).toBool() != m_liveKeeper.value(k).toBool()) {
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

void AtomBackend::applyChanges()
{
    if (!m_dirty) {
        return;
    }

    const QString path = settingsFilePath();
    QJsonObject userCfg = readJsonObj(path);

    // 1. Update native modules in both `modules.<id>` and legacy `features.<id>` (preserving unknown keys)
    QJsonObject featsObj = userCfg.value(QStringLiteral("features")).toObject();
    QJsonObject modsObj = userCfg.value(QStringLiteral("modules")).toObject();
    QList<QPair<QString, QString>> changedModes;
    for (FeatureSpec &f : m_features) {
        if (f.stagedMode != f.liveMode) {
            changedModes.append({f.id, f.stagedMode});
        }
        if (f.stagedMode == QLatin1String("auto")) {
            featsObj.remove(f.id);
        } else {
            featsObj.insert(f.id, f.stagedMode);
        }
        QJsonObject entry = modsObj.value(f.id).toObject();
        entry.insert(QStringLiteral("mode"), f.stagedMode);
        if (f.stagedMode == QLatin1String("auto")) {
            entry.remove(QStringLiteral("enabled"));
        } else {
            entry.insert(QStringLiteral("enabled"), f.stagedMode == QLatin1String("on"));
        }
        modsObj.insert(f.id, entry);
        f.liveMode = f.stagedMode;
    }
    userCfg.insert(QStringLiteral("features"), featsObj);
    userCfg.insert(QStringLiteral("modules"), modsObj);

    // 2. Update battery_saver options
    QJsonObject battObj = userCfg.value(QStringLiteral("battery_saver")).toObject();
    battObj.insert(QStringLiteral("power_profile"), m_stagedBattery.value(QStringLiteral("powerProfile"), true).toBool());
    battObj.insert(QStringLiteral("keyboard_lights"), m_stagedBattery.value(QStringLiteral("keyboardLights"), true).toBool());
    battObj.insert(QStringLiteral("laptop_screen"), m_stagedBattery.value(QStringLiteral("laptopScreen"), true).toBool());
    battObj.insert(QStringLiteral("auto_start"), m_stagedBattery.value(QStringLiteral("autoStart"), false).toBool());
    userCfg.insert(QStringLiteral("battery_saver"), battObj);

    // 3. Update pad options
    const bool padModeChanged = m_stagedPad.value(QStringLiteral("mode")) != m_livePad.value(QStringLiteral("mode"));
    QJsonObject padObj = userCfg.value(QStringLiteral("pad")).toObject();
    padObj.insert(QStringLiteral("mode"), m_stagedPad.value(QStringLiteral("mode"), QStringLiteral("auto")).toString());
    padObj.insert(QStringLiteral("speed"), m_stagedPad.value(QStringLiteral("speed"), 1700).toInt());
    padObj.insert(QStringLiteral("scroll"), m_stagedPad.value(QStringLiteral("scroll"), 18).toInt());
    padObj.insert(QStringLiteral("deadzone"), m_stagedPad.value(QStringLiteral("deadzone"), 0.14).toDouble());
    padObj.insert(QStringLiteral("osk_auto"), m_stagedPad.value(QStringLiteral("oskAuto"), true).toBool());
    padObj.insert(QStringLiteral("osk_position"), m_stagedPad.value(QStringLiteral("oskPosition"), QStringLiteral("bottom")).toString());
    userCfg.insert(QStringLiteral("pad"), padObj);

    // 4. Game Keeper's options: only what differs from the defaults is written (a default changed later
    // still reaches everyone who never touched that option)
    bool keeperChangedNow = false;
    QJsonObject keeperObj = userCfg.value(QStringLiteral("gamekeeper")).toObject();
    for (const KeeperOpt &o : kKeeperOpts) {
        const QString k = QString::fromLatin1(o.qml);
        const bool v = m_stagedKeeper.value(k, o.def).toBool();
        keeperChangedNow = keeperChangedNow || v != m_liveKeeper.value(k, o.def).toBool();
        if (v == o.def) {
            keeperObj.remove(QString::fromLatin1(o.key));
        } else {
            keeperObj.insert(QString::fromLatin1(o.key), v);
        }
    }
    if (keeperObj.isEmpty()) {
        userCfg.remove(QStringLiteral("gamekeeper"));
    } else {
        userCfg.insert(QStringLiteral("gamekeeper"), keeperObj);
    }

    // Atomic write to ~/.config/atom-plasma/settings.json
    QDir().mkpath(QFileInfo(path).absolutePath());
    QSaveFile out(path);
    if (out.open(QIODevice::WriteOnly)) {
        out.write(QJsonDocument(userCfg).toJson(QJsonDocument::Indented));
        out.commit();
    }

    // Sync live units/hooks for any native module whose mode changed
    const QString ricePy = QDir(m_repoRoot).filePath(QStringLiteral("rice.py"));
    if (!changedModes.isEmpty() && QFileInfo::exists(ricePy)) {
        for (const auto &pair : changedModes) {
            QProcess::startDetached(QStringLiteral("python3"),
                                    {ricePy, QStringLiteral("modules"), QStringLiteral("mode"), pair.first, pair.second});
        }
    }

    // Push live pad mode change to running daemon if reachable
    if (padModeChanged) {
        QDBusMessage msg = QDBusMessage::createMethodCall(
            QStringLiteral("org.viviatech.AtomPad"),
            QStringLiteral("/Pad"),
            QStringLiteral("org.viviatech.AtomPad"),
            QStringLiteral("Mode"));
        msg << m_stagedPad.value(QStringLiteral("mode"), QStringLiteral("auto")).toString();
        QDBusConnection::sessionBus().asyncCall(msg);
    }

    // Game Keeper acts on its options when its watcher runs: run it now (an opt-in switched off takes its
    // change back, one switched on starts)
    if (keeperChangedNow && m_stagedKeeper.value(QStringLiteral("steam")).toBool()) {
        QProcess::startDetached(QStringLiteral("systemctl"),
                                {QStringLiteral("--user"), QStringLiteral("start"), QStringLiteral("--no-block"),
                                 QStringLiteral("atom-plasma-gamekeeper.service")});
    }

    m_liveBattery = m_stagedBattery;
    m_livePad = m_stagedPad;
    m_liveKeeper = m_stagedKeeper;
    recomputeDirty();

    Q_EMIT featuresChanged();
    Q_EMIT batteryChanged();
    Q_EMIT padChanged();
    Q_EMIT keeperChanged();
    Q_EMIT applied();
}

void AtomBackend::discardChanges()
{
    for (FeatureSpec &f : m_features) {
        f.stagedMode = f.liveMode;
    }
    m_stagedBattery = m_liveBattery;
    m_stagedPad = m_livePad;
    m_stagedKeeper = m_liveKeeper;
    recomputeDirty();
    Q_EMIT featuresChanged();
    Q_EMIT batteryChanged();
    Q_EMIT padChanged();
    Q_EMIT keeperChanged();
}

void AtomBackend::openThemeDoor(const QString &tab)
{
    const QString target = tab.isEmpty() ? QStringLiteral("walls") : tab;
    const qint64 nowSec = QDateTime::currentSecsSinceEpoch();
    const QString payload = QString::fromUtf8(QJsonDocument(QJsonObject{
        {QStringLiteral("tab"), target},
        {QStringLiteral("at"), nowSec},
    }).toJson(QJsonDocument::Compact));

    QDBusMessage post = QDBusMessage::createMethodCall(
        QStringLiteral("org.kde.plasmashell"),
        QStringLiteral("/Atom"),
        QStringLiteral("org.viviatech.Atom"),
        QStringLiteral("Post"));
    post << QStringLiteral("themeOpen") << payload;
    QDBusConnection::sessionBus().call(post, QDBus::NoBlock);

    QDBusMessage invoke = QDBusMessage::createMethodCall(
        QStringLiteral("org.kde.kglobalaccel"),
        QStringLiteral("/component/plasmashell"),
        QStringLiteral("org.kde.kglobalaccel.Component"),
        QStringLiteral("invokeShortcut"));
    invoke << QStringLiteral("activate application launcher");
    QDBusConnection::sessionBus().call(invoke, QDBus::NoBlock);
}

void AtomBackend::openManagerDoor(const QString &section)
{
    const QString target = section.isEmpty() ? QStringLiteral("updates") : section;
    const qint64 nowSec = QDateTime::currentSecsSinceEpoch();
    const QString payload = QString::fromUtf8(QJsonDocument(QJsonObject{
        {QStringLiteral("sec"), target},
        {QStringLiteral("section"), target},
        {QStringLiteral("at"), nowSec},
    }).toJson(QJsonDocument::Compact));

    QDBusMessage post = QDBusMessage::createMethodCall(
        QStringLiteral("org.kde.plasmashell"),
        QStringLiteral("/Atom"),
        QStringLiteral("org.viviatech.Atom"),
        QStringLiteral("Post"));
    post << QStringLiteral("managerOpen") << payload;
    QDBusConnection::sessionBus().call(post, QDBus::NoBlock);

    QDBusMessage invoke = QDBusMessage::createMethodCall(
        QStringLiteral("org.kde.kglobalaccel"),
        QStringLiteral("/component/plasmashell"),
        QStringLiteral("org.kde.kglobalaccel.Component"),
        QStringLiteral("invokeShortcut"));
    invoke << QStringLiteral("activate application launcher");
    QDBusConnection::sessionBus().call(invoke, QDBus::NoBlock);
}
