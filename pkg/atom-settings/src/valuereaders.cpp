#include "valuereaders.h"

#include <KConfig>
#include <KConfigGroup>

#include <QDateTime>
#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QHash>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QProcess>
#include <QRegularExpression>
#include <QSet>
#include <QSettings>
#include <QStandardPaths>
#include <cmath>

namespace {

QString runCmd(const QString &program, const QStringList &args, int timeoutMs = 1500)
{
    QProcess proc;
    proc.start(program, args);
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

QJsonObject readJsonFile(const QString &path)
{
    QFile f(path);
    if (!f.open(QIODevice::ReadOnly)) {
        return {};
    }
    const QJsonDocument doc = QJsonDocument::fromJson(f.readAll());
    return doc.isObject() ? doc.object() : QJsonObject{};
}

QString stateDir()
{
    const QString xdg = qEnvironmentVariable("XDG_STATE_HOME");
    return QDir(xdg.isEmpty() ? QDir::home().filePath(QStringLiteral(".local/state")) : xdg)
        .filePath(QStringLiteral("rice"));
}

QString cacheDir()
{
    const QString xdg = qEnvironmentVariable("XDG_CACHE_HOME");
    return QDir(xdg.isEmpty() ? QDir::home().filePath(QStringLiteral(".cache")) : xdg)
        .filePath(QStringLiteral("rice"));
}

QString configFile(const QString &name)
{
    const QString xdg = qEnvironmentVariable("XDG_CONFIG_HOME");
    const QString base = xdg.isEmpty() ? QDir::home().filePath(QStringLiteral(".config")) : xdg;
    return QDir(base).filePath(name);
}

QString makerNameForPnp(const QString &pnp)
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

struct BriefEdid {
    QString maker;
    QString model;
    int mmW = 0;
    int mmH = 0;
};

QHash<QString, BriefEdid> readBriefSysfsEdids()
{
    QHash<QString, BriefEdid> out;
    QHash<QString, BriefEdid> fallback;
    static const QByteArray header("\x00\xff\xff\xff\xff\xff\xff\x00", 8);
    const QDir drm(QStringLiteral("/sys/class/drm"));
    for (const QFileInfo &entry : drm.entryInfoList(QDir::Dirs | QDir::NoDotAndDotDot, QDir::Name)) {
        const QString dirName = entry.fileName();
        const int dash = dirName.indexOf(QLatin1Char('-'));
        if (!dirName.startsWith(QLatin1String("card")) || dash < 0) {
            continue;
        }
        const QString conn = dirName.mid(dash + 1);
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
        const QByteArray b = f.readAll();
        if (b.size() < 128 || b.left(8) != header) {
            continue;
        }
        const auto u8 = [&](int i) -> unsigned int {
            return static_cast<unsigned char>(b[i]);
        };
        BriefEdid ed;
        const unsigned int m = (u8(8) << 8) | u8(9);
        QString maker;
        maker.append(QChar(((m >> 10) & 31) + 64));
        maker.append(QChar(((m >> 5) & 31) + 64));
        maker.append(QChar((m & 31) + 64));
        if (maker[0].isLetter() && maker[1].isLetter() && maker[2].isLetter()) {
            ed.maker = maker;
        }
        ed.mmW = static_cast<int>(u8(21)) * 10;
        ed.mmH = static_cast<int>(u8(22)) * 10;
        for (int i = 54; i < 126; i += 18) {
            if (u8(i) == 0 && u8(i + 1) == 0 && u8(i + 3) == 0xFC) {
                QByteArray chunk = b.mid(i + 5, 13);
                const int nl = chunk.indexOf('\n');
                if (nl >= 0) chunk = chunk.left(nl);
                ed.model = QString::fromLatin1(chunk).trimmed();
                break;
            }
        }
        if (ed.maker.isEmpty() && ed.model.isEmpty()) {
            continue;
        }
        if (status == QLatin1String("connected")) {
            out.insert(conn, ed);
        } else if (!fallback.contains(conn)) {
            fallback.insert(conn, ed);
        }
    }
    for (auto it = fallback.cbegin(); it != fallback.cend(); ++it) {
        if (!out.contains(it.key())) {
            out.insert(it.key(), it.value());
        }
    }
    return out;
}

QString readDisplayValue()
{
    const QString out = runCmd(QStringLiteral("kscreen-doctor"), {QStringLiteral("-j")}, 2000);
    if (out.isEmpty()) {
        return {};
    }
    const QJsonObject root = QJsonDocument::fromJson(out.toUtf8()).object();
    const QJsonArray outputs = root.value(QStringLiteral("outputs")).toArray();
    const QHash<QString, BriefEdid> eds = readBriefSysfsEdids();

    struct Item {
        QString connector;
        QString maker;
        QString baseLabel;
        QString label;
        bool primary = false;
    };
    QList<Item> items;
    static const QRegularExpression tvRx(QStringLiteral(R"(\btv\b)"), QRegularExpression::CaseInsensitiveOption);

    for (const QJsonValue &v : outputs) {
        const QJsonObject o = v.toObject();
        if (!o.value(QStringLiteral("enabled")).toBool() || !o.value(QStringLiteral("connected")).toBool(true)) {
            continue;
        }
        const QString name = o.value(QStringLiteral("name")).toString();
        const bool internal = name.startsWith(QLatin1String("eDP"))
            || name.startsWith(QLatin1String("LVDS"))
            || name.startsWith(QLatin1String("DSI"))
            || o.value(QStringLiteral("type")).toInt() == 7;

        int pw = 0;
        int ph = 0;
        const QString curId = o.value(QStringLiteral("currentModeId")).toString();
        for (const QJsonValue &mv : o.value(QStringLiteral("modes")).toArray()) {
            const QJsonObject m = mv.toObject();
            if (m.value(QStringLiteral("id")).toString() == curId) {
                const QJsonObject sz = m.value(QStringLiteral("size")).toObject();
                pw = sz.value(QStringLiteral("width")).toInt();
                ph = sz.value(QStringLiteral("height")).toInt();
                break;
            }
        }
        if (pw == 0) {
            const QJsonObject sz = o.value(QStringLiteral("size")).toObject();
            pw = sz.value(QStringLiteral("width")).toInt();
            ph = sz.value(QStringLiteral("height")).toInt();
        }
        const BriefEdid ed = eds.value(name);
        const QJsonObject mm = o.value(QStringLiteral("sizeMM")).toObject();
        const int mmW = mm.value(QStringLiteral("width")).toInt(ed.mmW);
        const int mmH = mm.value(QStringLiteral("height")).toInt(ed.mmH);
        const bool isTv = !internal
            && ((mmW >= 100 && mmH >= 60 && std::hypot(mmW, mmH) > 1100.0) || tvRx.match(ed.model).hasMatch());
        const int rot = o.value(QStringLiteral("rotation")).toInt(1);
        const bool portrait = (rot == 2 || rot == 8) ? (pw > ph) : (ph > pw);

        QString label;
        if (internal) {
            label = QStringLiteral("Laptop");
        } else {
            const int shortEdge = qMin(pw, ph);
            if (shortEdge == 2160) label = QStringLiteral("4K");
            else if (shortEdge == 2880) label = QStringLiteral("5K");
            else if (shortEdge == 4320) label = QStringLiteral("8K");
            else if (shortEdge > 0) label = QStringLiteral("%1p").arg(shortEdge);
            else label = name;
            if (isTv) label += QStringLiteral(" TV");
            if (portrait) label += QStringLiteral(" portrait");
        }
        items.append(Item{name, ed.maker, label, label, o.value(QStringLiteral("priority")).toInt() == 1});
    }

    if (items.isEmpty()) {
        return {};
    }

    QHash<QString, QList<int>> groups;
    for (int i = 0; i < items.size(); ++i) {
        groups[items[i].baseLabel].append(i);
    }
    for (auto it = groups.cbegin(); it != groups.cend(); ++it) {
        if (it.value().size() < 2) continue;
        QSet<QString> makers;
        bool allDistinct = true;
        for (int idx : it.value()) {
            const QString m = makerNameForPnp(items[idx].maker);
            if (m.isEmpty() || makers.contains(m)) {
                allDistinct = false;
                break;
            }
            makers.insert(m);
        }
        for (int idx : it.value()) {
            items[idx].label = allDistinct
                ? QStringLiteral("%1 %2").arg(makerNameForPnp(items[idx].maker), items[idx].baseLabel)
                : QStringLiteral("%1 · %2").arg(items[idx].baseLabel, items[idx].connector);
        }
    }

    QString mainTag = items.first().label;
    for (const Item &it : items) {
        if (it.primary) {
            mainTag = it.label;
            break;
        }
    }
    const int count = static_cast<int>(items.size());
    return QStringLiteral("%1 %2 · %3 main")
        .arg(count)
        .arg(count == 1 ? QStringLiteral("screen") : QStringLiteral("screens"))
        .arg(mainTag);
}

QString readSoundValue()
{
    const QString volOut = runCmd(QStringLiteral("wpctl"),
                                  {QStringLiteral("get-volume"), QStringLiteral("@DEFAULT_AUDIO_SINK@")}, 1200);
    if (volOut.isEmpty()) {
        return {};
    }
    static const QRegularExpression volRx(QStringLiteral(R"(Volume:\s*([0-9.]+))"));
    const auto m = volRx.match(volOut);
    if (!m.hasMatch()) {
        return {};
    }
    const int pct = static_cast<int>(std::lround(m.captured(1).toDouble() * 100.0));
    const bool muted = volOut.contains(QLatin1String("MUTED"));

    QString sinkName;
    const QString inspectOut = runCmd(QStringLiteral("wpctl"),
                                      {QStringLiteral("inspect"), QStringLiteral("@DEFAULT_AUDIO_SINK@")}, 1200);
    if (!inspectOut.isEmpty()) {
        static const QRegularExpression nickRx(QStringLiteral(R"rx((?:node\.nick|node\.description)\s*=\s*"([^"]+)")rx"));
        auto it = nickRx.globalMatch(inspectOut);
        while (it.hasNext()) {
            const auto match = it.next();
            const QString candidate = match.captured(1).trimmed();
            if (!candidate.isEmpty()) {
                sinkName = candidate;
                if (match.captured(0).contains(QLatin1String("node.nick"))) {
                    break;
                }
            }
        }
    }

    if (sinkName.size() > 26) {
        sinkName = sinkName.left(25).trimmed() + QStringLiteral("…");
    }
    const QString volPart = muted ? QStringLiteral("%1% · muted").arg(pct) : QStringLiteral("%1%").arg(pct);
    return sinkName.isEmpty() ? volPart : QStringLiteral("%1 · %2").arg(sinkName, volPart);
}

QString readKeyboardValue()
{
    QString layout = QStringLiteral("US");
    {
        KConfig cfg(configFile(QStringLiteral("kxkbrc")), KConfig::SimpleConfig);
        const KConfigGroup grp(&cfg, QStringLiteral("Layout"));
        const QString list = grp.readEntry(QStringLiteral("LayoutList"), QString());
        if (!list.isEmpty()) {
            layout = list.split(QLatin1Char(',')).first().trimmed().toUpper();
        }
    }
    int delay = 600;
    {
        KConfig cfg(configFile(QStringLiteral("kcminputrc")), KConfig::SimpleConfig);
        const KConfigGroup grp(&cfg, QStringLiteral("Keyboard"));
        delay = grp.readEntry(QStringLiteral("RepeatDelay"), 600);
    }
    return QStringLiteral("%1 · %2 ms repeat").arg(layout).arg(delay);
}

QString readMouseValue()
{
    KConfig cfg(configFile(QStringLiteral("kcminputrc")), KConfig::SimpleConfig);
    int profile = 2;
    double speed = 0.0;
    bool found = false;

    const KConfigGroup mouseGrp(&cfg, QStringLiteral("Mouse"));
    if (mouseGrp.hasKey(QStringLiteral("XLbInptAccelProfileFlat"))) {
        profile = mouseGrp.readEntry(QStringLiteral("XLbInptAccelProfileFlat"), false) ? 1 : 2;
        found = true;
    }
    if (mouseGrp.hasKey(QStringLiteral("XLbInptPointerAcceleration"))) {
        speed = mouseGrp.readEntry(QStringLiteral("XLbInptPointerAcceleration"), 0.0);
        found = true;
    }

    if (!found) {
        for (const QString &g : cfg.groupList()) {
            if (!g.startsWith(QLatin1String("Libinput"))) {
                continue;
            }
            const KConfigGroup lg(&cfg, g);
            if (lg.hasKey(QStringLiteral("PointerAccelerationProfile"))) {
                profile = lg.readEntry(QStringLiteral("PointerAccelerationProfile"), 2);
                found = true;
            }
            if (lg.hasKey(QStringLiteral("PointerAcceleration"))) {
                speed = lg.readEntry(QStringLiteral("PointerAcceleration"), 0.0);
                found = true;
            }
            if (found) {
                break;
            }
        }
    }
    const QString profStr = (profile == 1) ? QStringLiteral("Flat") : QStringLiteral("Adaptive");
    return QStringLiteral("%1 · %2").arg(profStr, QString::number(speed, 'f', 1));
}

QString readNightLightValue()
{
    KConfig cfg(configFile(QStringLiteral("kwinrc")), KConfig::SimpleConfig);
    const KConfigGroup grp(&cfg, QStringLiteral("NightColor"));
    const bool active = grp.readEntry(QStringLiteral("Active"), false);
    if (!active) {
        return QStringLiteral("Off");
    }
    const QString mode = grp.readEntry(QStringLiteral("Mode"), QStringLiteral("Automatic"));
    const int temp = grp.readEntry(QStringLiteral("NightTemperature"), 4500);
    QString modeLabel = QStringLiteral("Sunset to sunrise");
    if (mode == QLatin1String("Constant")) {
        modeLabel = QStringLiteral("Always on");
    } else if (mode == QLatin1String("Times")) {
        modeLabel = QStringLiteral("Custom times");
    } else if (mode == QLatin1String("Location")) {
        modeLabel = QStringLiteral("Fixed location");
    }
    return QStringLiteral("%1 · %2 K").arg(modeLabel).arg(temp);
}

QString readScreenLockerValue()
{
    KConfig cfg(configFile(QStringLiteral("kscreenlockerrc")), KConfig::SimpleConfig);
    const KConfigGroup grp(&cfg, QStringLiteral("Daemon"));
    const bool autolock = grp.readEntry(QStringLiteral("Autolock"), true);
    const int timeout = grp.readEntry(QStringLiteral("Timeout"), 5);
    if (!autolock || timeout <= 0) {
        return QStringLiteral("Never");
    }
    return QStringLiteral("After %1 min").arg(timeout);
}

QString readNotificationsValue()
{
    KConfig cfg(configFile(QStringLiteral("plasmanotifyrc")), KConfig::SimpleConfig);
    const KConfigGroup grp(&cfg, QStringLiteral("DoNotDisturb"));
    const QString untilStr = grp.readEntry(QStringLiteral("Until"), QString());
    if (!untilStr.isEmpty()) {
        const QDateTime until = QDateTime::fromString(untilStr, Qt::ISODate);
        if (until.isValid() && until > QDateTime::currentDateTimeUtc()) {
            return QStringLiteral("Do not disturb on");
        }
    }
    return QStringLiteral("Do not disturb off");
}

QString readRegionValue()
{
    KConfig cfg(configFile(QStringLiteral("plasma-localerc")), KConfig::SimpleConfig);
    const KConfigGroup grp(&cfg, QStringLiteral("Formats"));
    QString lang = grp.readEntry(QStringLiteral("LANG"), qEnvironmentVariable("LANG"));
    const QString timeLoc = grp.readEntry(QStringLiteral("LC_TIME"), QString());
    auto cleanLoc = [](QString loc) {
        const int dot = loc.indexOf(QLatin1Char('.'));
        if (dot > 0) {
            loc = loc.left(dot);
        }
        return loc;
    };
    lang = cleanLoc(lang);
    const QString reg = cleanLoc(timeLoc);
    if (lang.isEmpty()) {
        return {};
    }
    if (!reg.isEmpty() && reg != lang) {
        return QStringLiteral("%1 · %2").arg(lang, reg);
    }
    return lang;
}

QString readUsersValue()
{
    QString user = qEnvironmentVariable("USER");
    if (user.isEmpty()) {
        user = qEnvironmentVariable("LOGNAME");
    }
    if (user.isEmpty()) {
        return {};
    }
    bool isAdmin = false;
    QFile groupFile(QStringLiteral("/etc/group"));
    if (groupFile.open(QIODevice::ReadOnly)) {
        const QByteArray data = groupFile.readAll();
        for (const QByteArray &line : data.split('\n')) {
            if (line.startsWith("wheel:") || line.startsWith("sudo:")) {
                const auto parts = line.split(':');
                if (parts.size() >= 4) {
                    const auto members = parts[3].split(',');
                    if (members.contains(user.toUtf8())) {
                        isAdmin = true;
                        break;
                    }
                }
            }
        }
    }
    return QStringLiteral("%1 · %2").arg(user, isAdmin ? QStringLiteral("administrator") : QStringLiteral("standard"));
}

QString readPowerValue()
{
    const QString prof = runCmd(QStringLiteral("powerprofilesctl"), {QStringLiteral("get")}, 1000);
    if (!prof.isEmpty()) {
        if (prof == QLatin1String("power-saver")) {
            return QStringLiteral("Power save");
        }
        if (prof == QLatin1String("performance")) {
            return QStringLiteral("Performance");
        }
        if (prof == QLatin1String("balanced")) {
            return QStringLiteral("Balanced");
        }
        return prof;
    }
    KConfig cfg(configFile(QStringLiteral("powerdevilrc")), KConfig::SimpleConfig);
    const KConfigGroup ac(&cfg, QStringLiteral("AC"));
    const int dim = ac.group(QStringLiteral("Display")).readEntry(QStringLiteral("TurnOffDisplayIdleTimeoutSec"), 0);
    if (dim > 0) {
        return QStringLiteral("Screen off after %1 min").arg(qMax(1, dim / 60));
    }
    return QStringLiteral("Balanced");
}

QString readAutostartValue()
{
    int apps = 0;
    QDir autoDir(configFile(QStringLiteral("autostart")));
    if (autoDir.exists()) {
        for (const QFileInfo &fi : autoDir.entryInfoList({QStringLiteral("*.desktop")}, QDir::Files)) {
            QFile f(fi.absoluteFilePath());
            if (!f.open(QIODevice::ReadOnly)) {
                continue;
            }
            const QByteArray txt = f.readAll();
            if (txt.contains("Hidden=true") || txt.contains("X-GNOME-Autostart-enabled=false")) {
                continue;
            }
            ++apps;
        }
    }
    int scripts = 0;
    QDir scriptDir(configFile(QStringLiteral("autostart-scripts")));
    if (scriptDir.exists()) {
        scripts = static_cast<int>(scriptDir.entryInfoList(QDir::Files | QDir::NoDotAndDotDot).size());
    }
    if (apps == 0 && scripts == 0) {
        return QStringLiteral("None");
    }
    QStringList parts;
    if (apps > 0) {
        parts << QStringLiteral("%1 %2").arg(apps).arg(apps == 1 ? QStringLiteral("app") : QStringLiteral("apps"));
    }
    if (scripts > 0) {
        parts << QStringLiteral("%1 %2").arg(scripts).arg(scripts == 1 ? QStringLiteral("script") : QStringLiteral("scripts"));
    }
    return parts.join(QStringLiteral(" · "));
}

QString readFontsValue()
{
    KConfig cfg(configFile(QStringLiteral("kdeglobals")), KConfig::SimpleConfig);
    const KConfigGroup grp(&cfg, QStringLiteral("General"));
    const QString font = grp.readEntry(QStringLiteral("font"), QString());
    if (font.isEmpty()) {
        return {};
    }
    const QStringList parts = font.split(QLatin1Char(','));
    if (parts.size() >= 2) {
        return QStringLiteral("%1 %2 pt").arg(parts[0].trimmed(), parts[1].trimmed());
    }
    return parts.first().trimmed();
}

QString readCursorValue()
{
    KConfig cfg(configFile(QStringLiteral("kcminputrc")), KConfig::SimpleConfig);
    const KConfigGroup grp(&cfg, QStringLiteral("Mouse"));
    const QString theme = grp.readEntry(QStringLiteral("cursorTheme"), QString());
    const int size = grp.readEntry(QStringLiteral("cursorSize"), 24);
    if (theme.isEmpty()) {
        return {};
    }
    return QStringLiteral("%1 · %2").arg(theme).arg(size);
}

QString readVirtualDesktopsValue()
{
    KConfig cfg(configFile(QStringLiteral("kwinrc")), KConfig::SimpleConfig);
    const KConfigGroup grp(&cfg, QStringLiteral("Desktops"));
    const int count = grp.readEntry(QStringLiteral("Number"), 1);
    return QStringLiteral("%1 %2").arg(count).arg(count == 1 ? QStringLiteral("desktop") : QStringLiteral("desktops"));
}

QString readBalooValue()
{
    KConfig cfg(configFile(QStringLiteral("baloofilerc")), KConfig::SimpleConfig);
    const KConfigGroup grp(&cfg, QStringLiteral("Basic Settings"));
    const bool enabled = grp.readEntry(QStringLiteral("Indexing-Enabled"), true);
    return enabled ? QStringLiteral("Indexing on") : QStringLiteral("Indexing off");
}

QString readComponentChooserValue()
{
    QStringList items;
    QFile mimeFile(configFile(QStringLiteral("mimeapps.list")));
    QString browser;
    QString files;
    if (mimeFile.open(QIODevice::ReadOnly)) {
        bool inDefault = false;
        while (!mimeFile.atEnd()) {
            const QString line = QString::fromUtf8(mimeFile.readLine()).trimmed();
            if (line.startsWith(QLatin1Char('['))) {
                inDefault = (line == QLatin1String("[Default Applications]"));
                continue;
            }
            if (!inDefault || !line.contains(QLatin1Char('='))) {
                continue;
            }
            const int eq = line.indexOf(QLatin1Char('='));
            const QString key = line.left(eq).trimmed();
            const QString val = line.mid(eq + 1).split(QLatin1Char(';')).first().trimmed();
            auto pretty = [](QString d) {
                d.remove(QStringLiteral(".desktop"));
                if (d.contains(QLatin1Char('.'))) {
                    d = d.section(QLatin1Char('.'), -1);
                }
                if (!d.isEmpty()) {
                    d[0] = d[0].toUpper();
                }
                return d;
            };
            if (browser.isEmpty() && (key == QLatin1String("x-scheme-handler/http") || key == QLatin1String("x-scheme-handler/https"))) {
                browser = pretty(val);
            } else if (files.isEmpty() && key == QLatin1String("inode/directory")) {
                files = pretty(val);
            }
        }
    }
    KConfig kdeglobals(configFile(QStringLiteral("kdeglobals")), KConfig::SimpleConfig);
    QString term = kdeglobals.group(QStringLiteral("General")).readEntry(QStringLiteral("TerminalApplication"), QStringLiteral("Konsole"));
    if (!term.isEmpty()) {
        term = QFileInfo(term).baseName();
        if (!term.isEmpty()) {
            term[0] = term[0].toUpper();
        }
    }
    if (!browser.isEmpty()) {
        items << browser;
    }
    if (!files.isEmpty()) {
        items << files;
    }
    if (!term.isEmpty()) {
        items << term;
    }
    return items.join(QStringLiteral(" · "));
}

QString readBluetoothValue()
{
    const QString out = runCmd(QStringLiteral("bluetoothctl"), {QStringLiteral("show")}, 1000);
    if (out.isEmpty()) {
        return {};
    }
    const bool powered = out.contains(QLatin1String("Powered: yes"));
    if (!powered) {
        return QStringLiteral("Off");
    }
    const QString devs = runCmd(QStringLiteral("bluetoothctl"), {QStringLiteral("devices"), QStringLiteral("Connected")}, 1000);
    const int connected = devs.isEmpty() ? 0 : static_cast<int>(devs.split(QLatin1Char('\n'), Qt::SkipEmptyParts).size());
    if (connected > 0) {
        return QStringLiteral("On · %1 connected").arg(connected);
    }
    return QStringLiteral("On");
}

QString readAtomThemeValue()
{
    const QJsonObject pal = readJsonFile(QDir(stateDir()).filePath(QStringLiteral("palette.json")));
    const QString mood = pal.value(QStringLiteral("_mood")).toString();
    const QString scheme = pal.value(QStringLiteral("_scheme")).toString();
    if (!mood.isEmpty() && !scheme.isEmpty()) {
        QString m = mood;
        m[0] = m[0].toUpper();
        return QStringLiteral("%1 · %2").arg(m, scheme);
    }
    return QStringLiteral("Wallpapers · colours · launcher");
}

QString readAtomManagerValue()
{
    const QJsonObject st = readJsonFile(QDir(cacheDir()).filePath(QStringLiteral("manager-status.json")));
    const QString ver = st.value(QStringLiteral("version")).toString();
    if (ver.isEmpty()) {
        return QStringLiteral("Updates · health · credits");
    }
    const bool avail = st.value(QStringLiteral("available")).toBool();
    const bool crit = st.value(QStringLiteral("critical")).toBool();
    if (crit) {
        return QStringLiteral("%1 · critical update").arg(ver);
    }
    if (avail) {
        return QStringLiteral("%1 · update waiting").arg(ver);
    }
    return QStringLiteral("%1 · up to date").arg(ver);
}

QString readAtomFeaturesValue(const QString &repoRoot)
{
    const QJsonObject defCfg = readJsonFile(QDir(repoRoot).filePath(QStringLiteral("settings.default.json")));
    const QJsonObject userCfg = readJsonFile(configFile(QStringLiteral("atom-plasma/settings.json")));
    const QJsonObject feats = userCfg.contains(QStringLiteral("features"))
        ? userCfg.value(QStringLiteral("features")).toObject()
        : defCfg.value(QStringLiteral("features")).toObject();
    const QJsonObject mods = userCfg.value(QStringLiteral("modules")).toObject();

    static const QStringList nativeIds{
        QStringLiteral("tiling"), QStringLiteral("islands"), QStringLiteral("keyboard_lights"),
        QStringLiteral("battery_saver"), QStringLiteral("boot_theme"), QStringLiteral("login_theme"),
        QStringLiteral("gamekeeper"), QStringLiteral("tv_focus"), QStringLiteral("room"),
    };
    int manualCount = 0;
    for (QString id : nativeIds) {
        if (id == QLatin1String("gamekeeper") && !mods.contains(id) && !feats.contains(id)) {
            id = QStringLiteral("gamepad");     // (its id before it became Game Keeper)
        }
        QString m;
        const QJsonObject mo = mods.value(id).toObject();
        if (mo.contains(QStringLiteral("mode"))) {
            m = mo.value(QStringLiteral("mode")).toString().toLower();
        } else if (mo.contains(QStringLiteral("enabled")) && mo.value(QStringLiteral("enabled")).isBool()) {
            m = mo.value(QStringLiteral("enabled")).toBool() ? QStringLiteral("on") : QStringLiteral("off");
        } else if (feats.contains(id)) {
            m = feats.value(id).toString().toLower();
        }
        if (m == QLatin1String("on") || m == QLatin1String("off")) {
            ++manualCount;
        }
    }
    return manualCount == 0
        ? QStringLiteral("All automatic")
        : QStringLiteral("%1 set by hand").arg(manualCount);
}

QString readAtomBatteryValue()
{
    const QJsonObject st = readJsonFile(QDir(stateDir()).filePath(QStringLiteral("battery-saver.json")));
    if (st.value(QStringLiteral("on")).toBool()) {
        return QStringLiteral("On now");
    }
    return QStringLiteral("On battery only · off now");
}

QString readAtomPadValue(const QString &repoRoot)
{
    const QString out = runCmd(QStringLiteral("python3"),
                               {QDir(repoRoot).filePath(QStringLiteral("bin/pad.py")), QStringLiteral("status")},
                               1200);
    if (!out.isEmpty()) {
        const QJsonObject obj = QJsonDocument::fromJson(out.toUtf8()).object();
        QString mode = obj.value(QStringLiteral("forced")).toString();
        if (mode.isEmpty()) {
            mode = QStringLiteral("Automatic");
        } else {
            mode[0] = mode[0].toUpper();
        }
        const QJsonArray pads = obj.value(QStringLiteral("pads")).toArray();
        if (!pads.isEmpty()) {
            QString name = pads.first().toObject().value(QStringLiteral("name")).toString();
            if (name.size() > 22) {
                name = name.left(21).trimmed() + QStringLiteral("…");
            }
            return QStringLiteral("%1 · %2").arg(mode, name);
        }
        return QStringLiteral("%1 · no controller").arg(mode);
    }
    const QJsonObject userCfg = readJsonFile(configFile(QStringLiteral("atom-plasma/settings.json")));
    const QString mode = userCfg.value(QStringLiteral("pad")).toObject().value(QStringLiteral("mode")).toString(QStringLiteral("auto"));
    QString label = (mode == QLatin1String("desktop")) ? QStringLiteral("Desktop")
                  : (mode == QLatin1String("game"))    ? QStringLiteral("Game")
                                                       : QStringLiteral("Automatic");
    return label;
}

} // namespace

namespace ValueReaders {

QVariantMap readValues(const QString &repoRoot, const QString &onlyPageId)
{
    QVariantMap out;
    auto maybeRead = [&](const QString &id, auto &&fn) {
        if (!onlyPageId.isEmpty() && onlyPageId != id) {
            return;
        }
        const QString val = fn();
        if (!val.isEmpty()) {
            out.insert(id, val);
        }
    };

    maybeRead(QStringLiteral("kcm_kscreen"), readDisplayValue);
    maybeRead(QStringLiteral("kcm_pulseaudio"), readSoundValue);
    maybeRead(QStringLiteral("kcm_keyboard"), readKeyboardValue);
    maybeRead(QStringLiteral("kcm_mouse"), readMouseValue);
    maybeRead(QStringLiteral("kcm_nightlight"), readNightLightValue);
    maybeRead(QStringLiteral("kcm_screenlocker"), readScreenLockerValue);
    maybeRead(QStringLiteral("kcm_notifications"), readNotificationsValue);
    maybeRead(QStringLiteral("kcm_regionandlang"), readRegionValue);
    maybeRead(QStringLiteral("kcm_users"), readUsersValue);
    maybeRead(QStringLiteral("kcm_powerdevilprofilesconfig"), readPowerValue);
    maybeRead(QStringLiteral("kcm_autostart"), readAutostartValue);
    maybeRead(QStringLiteral("kcm_fonts"), readFontsValue);
    maybeRead(QStringLiteral("kcm_cursortheme"), readCursorValue);
    maybeRead(QStringLiteral("kcm_kwin_virtualdesktops"), readVirtualDesktopsValue);
    maybeRead(QStringLiteral("kcm_baloofile"), readBalooValue);
    maybeRead(QStringLiteral("kcm_componentchooser"), readComponentChooserValue);
    maybeRead(QStringLiteral("kcm_bluetooth"), readBluetoothValue);

    maybeRead(QStringLiteral("atom_theme"), readAtomThemeValue);
    maybeRead(QStringLiteral("atom_manager"), readAtomManagerValue);
    maybeRead(QStringLiteral("atom_features"), [&] { return readAtomFeaturesValue(repoRoot); });
    maybeRead(QStringLiteral("atom_battery"), readAtomBatteryValue);
    maybeRead(QStringLiteral("atom_pad"), [&] { return readAtomPadValue(repoRoot); });

    return out;
}

} // namespace ValueReaders
