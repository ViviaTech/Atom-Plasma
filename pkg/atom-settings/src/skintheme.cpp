#include "skintheme.h"

#include <KColorScheme>
#include <KSharedConfig>

#include <QApplication>
#include <QColor>
#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QJsonDocument>
#include <QSaveFile>
#include <QStandardPaths>
#include <cmath>

namespace {

QString resolveStateDir()
{
    const QString xdgState = qEnvironmentVariable("XDG_STATE_HOME");
    const QString base = xdgState.isEmpty()
        ? QDir::home().filePath(QStringLiteral(".local/state"))
        : xdgState;
    return QDir(base).filePath(QStringLiteral("rice"));
}

QString resolveUnionDir()
{
    const QString xdgData = qEnvironmentVariable("XDG_DATA_HOME");
    const QString base = xdgData.isEmpty()
        ? QDir::home().filePath(QStringLiteral(".local/share"))
        : xdgData;
    return QDir(base).filePath(QStringLiteral("union/styles/atom"));
}

QJsonObject fallbackPalette()
{
    return QJsonObject{
        {QStringLiteral("surface_lowest"), QStringLiteral("#16161e")},
        {QStringLiteral("background"), QStringLiteral("#1a1b26")},
        {QStringLiteral("surface"), QStringLiteral("#1a1b26")},
        {QStringLiteral("surface_low"), QStringLiteral("#1f2030")},
        {QStringLiteral("surface_container"), QStringLiteral("#24283b")},
        {QStringLiteral("surface_high"), QStringLiteral("#292e42")},
        {QStringLiteral("surface_highest"), QStringLiteral("#343a52")},
        {QStringLiteral("outline_variant"), QStringLiteral("#3b4261")},
        {QStringLiteral("outline"), QStringLiteral("#565f89")},
        {QStringLiteral("muted"), QStringLiteral("#737aa2")},
        {QStringLiteral("on_surface"), QStringLiteral("#c0caf5")},
        {QStringLiteral("on_surface_variant"), QStringLiteral("#a9b1d6")},
        {QStringLiteral("primary"), QStringLiteral("#7aa2f7")},
        {QStringLiteral("primary_dim"), QStringLiteral("#5d7ec4")},
        {QStringLiteral("on_primary"), QStringLiteral("#16161e")},
        {QStringLiteral("secondary"), QStringLiteral("#9aa5ce")},
        {QStringLiteral("tertiary"), QStringLiteral("#bb9af7")},
        {QStringLiteral("red"), QStringLiteral("#f7768e")},
        {QStringLiteral("yellow"), QStringLiteral("#e0af68")},
        {QStringLiteral("green"), QStringLiteral("#9ece6a")},
        {QStringLiteral("blue"), QStringLiteral("#7aa2f7")},
        {QStringLiteral("magenta"), QStringLiteral("#bb9af7")},
        {QStringLiteral("_scheme"), QStringLiteral("dark")},
    };
}

QString palStr(const QJsonObject &pal, const QString &key, const QString &fallback)
{
    const QString v = pal.value(key).toString();
    return v.isEmpty() ? fallback : v;
}

QColor parseColor(const QString &hex, const QColor &fallback = QColor(0xc0, 0xca, 0xf5))
{
    const QColor c(hex);
    return c.isValid() ? c : fallback;
}

QString argbHex(const QColor &c, double alpha)
{
    const int a = qBound(0, static_cast<int>(std::lround(alpha * 255.0)), 255);
    return QStringLiteral("#%1%2%3%4")
        .arg(a, 2, 16, QLatin1Char('0'))
        .arg(c.red(), 2, 16, QLatin1Char('0'))
        .arg(c.green(), 2, 16, QLatin1Char('0'))
        .arg(c.blue(), 2, 16, QLatin1Char('0'));
}

QString blendHex(const QColor &a, double wa, const QColor &b, double wb)
{
    const double sum = wa + wb;
    const double fa = sum > 0.0 ? wa / sum : 0.5;
    const double fb = 1.0 - fa;
    const int r = qBound(0, static_cast<int>(std::lround(a.red() * fa + b.red() * fb)), 255);
    const int g = qBound(0, static_cast<int>(std::lround(a.green() * fa + b.green() * fb)), 255);
    const int bl = qBound(0, static_cast<int>(std::lround(a.blue() * fa + b.blue() * fb)), 255);
    return QStringLiteral("#%1%2%3")
        .arg(r, 2, 16, QLatin1Char('0'))
        .arg(g, 2, 16, QLatin1Char('0'))
        .arg(bl, 2, 16, QLatin1Char('0'));
}

QString rgbCsv(const QString &hex)
{
    const QColor c = parseColor(hex);
    return QStringLiteral("%1,%2,%3").arg(c.red()).arg(c.green()).arg(c.blue());
}

QString rgbaCss(const QColor &c, double alpha = 1.0)
{
    return QStringLiteral("rgba(%1, %2, %3, %4)")
        .arg(c.red())
        .arg(c.green())
        .arg(c.blue())
        .arg(QString::number(alpha, 'g', 4));
}

QString rgbaCssHex(const QString &hex, double alpha = 1.0)
{
    return rgbaCss(parseColor(hex), alpha);
}

} // namespace

// -----------------------------------------------------------------------------
// PickerBridge
// -----------------------------------------------------------------------------

PickerBridge::PickerBridge(QObject *parent)
    : QObject(parent)
{
}

void PickerBridge::setHostActive(bool active)
{
    if (m_hostActive == active) {
        return;
    }
    m_hostActive = active;
    Q_EMIT hostActiveChanged();
}

void PickerBridge::requestPicker(const QString &title,
                                 const QVariantList &options,
                                 int currentIndex,
                                 QObject *targetObject)
{
    Q_EMIT pickerRequested(title, options, currentIndex, targetObject);
}

void PickerBridge::completePicker(QObject *targetObject, int chosenIndex)
{
    Q_EMIT pickerCompleted(targetObject, chosenIndex);
}

// -----------------------------------------------------------------------------
// SkinTheme
// -----------------------------------------------------------------------------

SkinTheme::SkinTheme(const QString &repoRoot,
                     const QString &wideFontFamily,
                     bool noSkin,
                     QObject *parent)
    : QObject(parent)
    , m_repoRoot(repoRoot)
    , m_wideFont(wideFontFamily.isEmpty() ? QStringLiteral("Inter Display") : wideFontFamily)
    , m_noSkin(noSkin)
    , m_stateDir(resolveStateDir())
    , m_unionDir(resolveUnionDir())
    , m_skin(QQmlPropertyMap::create(this))
{
    m_reloadTimer.setSingleShot(true);
    m_reloadTimer.setInterval(50);
    connect(&m_reloadTimer, &QTimer::timeout, this, &SkinTheme::reload);

    connect(&m_watcher, &QFileSystemWatcher::fileChanged, this, [this](const QString &) {
        updateWatches();
        m_reloadTimer.start();
    });
    connect(&m_watcher, &QFileSystemWatcher::directoryChanged, this, [this](const QString &) {
        updateWatches();
        m_reloadTimer.start();
    });

    updateWatches();
    reload();
}

void SkinTheme::setScreenName(const QString &name)
{
    const QString trimmed = name.trimmed();
    if (m_screenName == trimmed) {
        return;
    }
    m_screenName = trimmed;
    updateWatches();
    reload();
}

void SkinTheme::updateWatches()
{
    if (!m_watcher.files().isEmpty()) {
        m_watcher.removePaths(m_watcher.files());
    }
    if (!m_watcher.directories().isEmpty()) {
        m_watcher.removePaths(m_watcher.directories());
    }
    if (QDir(m_stateDir).exists()) {
        m_watcher.addPath(m_stateDir);
    }
    const QString globalPal = QDir(m_stateDir).filePath(QStringLiteral("palette.json"));
    if (QFileInfo::exists(globalPal)) {
        m_watcher.addPath(globalPal);
    }
    if (!m_screenName.isEmpty()) {
        const QString scrPal = QDir(m_stateDir).filePath(QStringLiteral("palette-%1.json").arg(m_screenName));
        if (QFileInfo::exists(scrPal)) {
            m_watcher.addPath(scrPal);
        }
    }
}

QJsonObject SkinTheme::loadPaletteJson(const QString &screenName) const
{
    QJsonObject merged = fallbackPalette();

    auto mergeFile = [&merged](const QString &path) {
        QFile f(path);
        if (!f.open(QIODevice::ReadOnly)) {
            return false;
        }
        const QJsonDocument doc = QJsonDocument::fromJson(f.readAll());
        if (!doc.isObject()) {
            return false;
        }
        const QJsonObject obj = doc.object();
        for (auto it = obj.begin(); it != obj.end(); ++it) {
            merged.insert(it.key(), it.value());
        }
        return true;
    };

    const QString globalPath = QDir(m_stateDir).filePath(QStringLiteral("palette.json"));
    mergeFile(globalPath);
    if (!screenName.isEmpty()) {
        const QString screenPath = QDir(m_stateDir).filePath(QStringLiteral("palette-%1.json").arg(screenName));
        mergeFile(screenPath);
    }
    return merged;
}

QString SkinTheme::wallpaperForScreen(const QString &connector) const
{
    const QJsonObject pal = loadPaletteJson(connector);
    const QString fit = pal.value(QStringLiteral("_wallFit")).toString();
    if (!fit.isEmpty() && QFileInfo::exists(fit)) {
        return fit;
    }
    const QString wall = pal.value(QStringLiteral("_wallpaper")).toString();
    if (!wall.isEmpty() && QFileInfo::exists(wall)) {
        return wall;
    }
    return {};
}

void SkinTheme::reload()
{
    const QJsonObject pal = loadPaletteJson(m_screenName);
    const bool isLight = palStr(pal, QStringLiteral("_scheme"), QStringLiteral("dark")) == QLatin1String("light");
    const bool isDark = !isLight;

    const QString inkHex = palStr(pal, QStringLiteral("on_surface"), QStringLiteral("#c0caf5"));
    const QString ink2Hex = palStr(pal, QStringLiteral("on_surface_variant"), QStringLiteral("#a9b1d6"));
    const QString primaryHex = palStr(pal, QStringLiteral("primary"), QStringLiteral("#7aa2f7"));
    const QString onPrimaryHex = palStr(pal, QStringLiteral("on_primary"), QStringLiteral("#16161e"));
    const QString secondaryHex = palStr(pal, QStringLiteral("secondary"), QStringLiteral("#9aa5ce"));
    const QString tertiaryHex = palStr(pal, QStringLiteral("tertiary"), QStringLiteral("#bb9af7"));
    const QString surfaceLowestHex = palStr(pal, QStringLiteral("surface_lowest"), QStringLiteral("#16161e"));
    const QString surfaceContainerHex = palStr(pal, QStringLiteral("surface_container"), QStringLiteral("#24283b"));
    const QString surfaceHighHex = palStr(pal, QStringLiteral("surface_high"), QStringLiteral("#292e42"));

    const QColor ink = parseColor(inkHex);
    const QColor primary = parseColor(primaryHex);
    const QColor tertiary = parseColor(tertiaryHex);
    const QColor surfaceLowest = parseColor(surfaceLowestHex);
    const QColor white(255, 255, 255);

    const QString glass = argbHex(ink, 0.07);
    const QString glass2 = argbHex(ink, 0.12);
    const QString rim = argbHex(ink, 0.11);
    const QString panel = isDark ? argbHex(surfaceLowest, 0.52) : QStringLiteral("#8cffffff");
    const QString fill = isDark ? argbHex(surfaceLowest, 0.46) : argbHex(white, 0.52);
    const QString rimA = isDark ? argbHex(primary, 0.30) : QStringLiteral("#d9ffffff");
    const QString rimB = isDark ? argbHex(tertiary, 0.18) : QStringLiteral("#66ffffff");
    const double sheen = isDark ? 0.05 : 0.0;
    const QString lens = isDark ? blendHex(ink, 0.86, primary, 0.14)
                                : blendHex(primary, 0.70, ink, 0.30);

    m_currentWallpaper = pal.value(QStringLiteral("_wallpaper")).toString();

    // Populate every key required by AtomSettings QML & skin swaps
    m_skin->insert(QStringLiteral("dark"), isDark);
    m_skin->insert(QStringLiteral("light"), isLight);
    m_skin->insert(QStringLiteral("ink"), inkHex);
    m_skin->insert(QStringLiteral("ink2"), ink2Hex);
    m_skin->insert(QStringLiteral("primary"), primaryHex);
    m_skin->insert(QStringLiteral("onPrimary"), onPrimaryHex);
    m_skin->insert(QStringLiteral("secondary"), secondaryHex);
    m_skin->insert(QStringLiteral("tertiary"), tertiaryHex);
    m_skin->insert(QStringLiteral("surfaceLowest"), surfaceLowestHex);
    m_skin->insert(QStringLiteral("surfaceContainer"), surfaceContainerHex);
    m_skin->insert(QStringLiteral("surfaceHigh"), surfaceHighHex);
    m_skin->insert(QStringLiteral("accent"), primaryHex);
    m_skin->insert(QStringLiteral("onAccent"), onPrimaryHex);
    m_skin->insert(QStringLiteral("glass"), glass);
    m_skin->insert(QStringLiteral("glass2"), glass2);
    m_skin->insert(QStringLiteral("rim"), rim);
    m_skin->insert(QStringLiteral("panel"), panel);
    m_skin->insert(QStringLiteral("fill"), fill);
    m_skin->insert(QStringLiteral("rimA"), rimA);
    m_skin->insert(QStringLiteral("rimB"), rimB);
    m_skin->insert(QStringLiteral("sheen"), sheen);
    m_skin->insert(QStringLiteral("lens"), lens);
    m_skin->insert(QStringLiteral("warm"), QStringLiteral("#ff9f4a"));
    m_skin->insert(QStringLiteral("radius"), 20);
    m_skin->insert(QStringLiteral("wideFont"), m_wideFont);
    m_skin->insert(QStringLiteral("uiFont"), QStringLiteral("Inter"));
    m_skin->insert(QStringLiteral("iconFont"), QStringLiteral("Material Symbols Rounded"));
    m_skin->insert(QStringLiteral("look"), QStringLiteral("cards"));

    // Additional convenience tokens from lab skin.py / palette metadata
    m_skin->insert(QStringLiteral("inset"), 16);
    m_skin->insert(QStringLiteral("maxWidth"), 0);
    m_skin->insert(QStringLiteral("rowH"), 36);
    m_skin->insert(QStringLiteral("rowPad"), 7);
    m_skin->insert(QStringLiteral("wallpaper"), m_currentWallpaper);
    m_skin->insert(QStringLiteral("glassFull"), pal.value(QStringLiteral("_glassFull")).toString());
    m_skin->insert(QStringLiteral("wallFit"), pal.value(QStringLiteral("_wallFit")).toString());

    if (!m_noSkin) {
        ensureUnionStyle(pal);
        applyGlassScheme(pal);
    }

    Q_EMIT themeReloaded();
}

bool SkinTheme::writeIfChanged(const QString &path, const QByteArray &content)
{
    QFileInfo fi(path);
    QDir().mkpath(fi.absolutePath());
    {
        QFile existing(path);
        if (existing.open(QIODevice::ReadOnly) && existing.readAll() == content) {
            return false;
        }
    }
    QSaveFile out(path);
    if (!out.open(QIODevice::WriteOnly)) {
        return false;
    }
    out.write(content);
    return out.commit();
}

QString SkinTheme::buildGlassSchemeText(const QJsonObject &pal) const
{
    const QString surface = palStr(pal, QStringLiteral("surface"), QStringLiteral("#1a1b26"));
    const QString surfaceLow = palStr(pal, QStringLiteral("surface_low"), QStringLiteral("#1f2030"));
    const QString surfaceLowest = palStr(pal, QStringLiteral("surface_lowest"), QStringLiteral("#16161e"));
    const QString surfaceContainer = palStr(pal, QStringLiteral("surface_container"), QStringLiteral("#24283b"));
    const QString surfaceHigh = palStr(pal, QStringLiteral("surface_high"), QStringLiteral("#292e42"));
    const QString bg = palStr(pal, QStringLiteral("background"), surface);
    const QString onSurface = palStr(pal, QStringLiteral("on_surface"), QStringLiteral("#c0caf5"));
    const QString onSurfaceVar = palStr(pal, QStringLiteral("on_surface_variant"), QStringLiteral("#a9b1d6"));
    const QString primary = palStr(pal, QStringLiteral("primary"), QStringLiteral("#7aa2f7"));
    const QString primaryDim = palStr(pal, QStringLiteral("primary_dim"), primary);
    const QString onPrimary = palStr(pal, QStringLiteral("on_primary"), QStringLiteral("#16161e"));
    const QString outlineVar = palStr(pal, QStringLiteral("outline_variant"), QStringLiteral("#3b4261"));
    const QString muted = palStr(pal, QStringLiteral("muted"), onSurfaceVar);
    const QString red = palStr(pal, QStringLiteral("red"), QStringLiteral("#f7768e"));
    const QString yellow = palStr(pal, QStringLiteral("yellow"), QStringLiteral("#e0af68"));
    const QString green = palStr(pal, QStringLiteral("green"), QStringLiteral("#9ece6a"));
    const QString blue = palStr(pal, QStringLiteral("blue"), primary);
    const QString magenta = palStr(pal, QStringLiteral("magenta"), QStringLiteral("#bb9af7"));

    auto appendFg = [&](QStringList &out, const QString &fgNormal, const QString &fgInactive,
                        const QString &fgActive, const QString &fgLink) {
        out << QStringLiteral("ForegroundNormal=%1").arg(rgbCsv(fgNormal))
            << QStringLiteral("ForegroundInactive=%1").arg(rgbCsv(fgInactive))
            << QStringLiteral("ForegroundActive=%1").arg(rgbCsv(fgActive))
            << QStringLiteral("ForegroundLink=%1").arg(rgbCsv(fgLink))
            << QStringLiteral("ForegroundVisited=%1").arg(rgbCsv(magenta))
            << QStringLiteral("ForegroundNegative=%1").arg(rgbCsv(red))
            << QStringLiteral("ForegroundNeutral=%1").arg(rgbCsv(yellow))
            << QStringLiteral("ForegroundPositive=%1").arg(rgbCsv(green))
            << QStringLiteral("DecorationFocus=%1").arg(rgbCsv(primary))
            << QStringLiteral("DecorationHover=%1").arg(rgbCsv(primary));
    };

    auto appendGroup = [&](QStringList &out, const QString &name, const QString &b1, const QString &b2, bool transparent) {
        out << QStringLiteral("[Colors:%1]").arg(name);
        const QString suffix = transparent ? QStringLiteral(",0") : QString();
        out << QStringLiteral("BackgroundNormal=%1%2").arg(rgbCsv(b1), suffix)
            << QStringLiteral("BackgroundAlternate=%1%2").arg(rgbCsv(b2), suffix);
        appendFg(out, onSurface, onSurfaceVar, primary, blue);
        out << QString();
    };

    QStringList out;
    out << QStringLiteral("# Generated by atom-settings for this process only. Do not edit.")
        << QStringLiteral("[ColorEffects:Disabled]")
        << QStringLiteral("Color=56,56,56")
        << QStringLiteral("ColorAmount=0")
        << QStringLiteral("ColorEffect=0")
        << QStringLiteral("ContrastAmount=0.65")
        << QStringLiteral("ContrastEffect=1")
        << QStringLiteral("IntensityAmount=0.1")
        << QStringLiteral("IntensityEffect=2")
        << QString()
        << QStringLiteral("[ColorEffects:Inactive]")
        << QStringLiteral("ChangeSelectionColor=true")
        << QStringLiteral("Color=112,111,110")
        << QStringLiteral("ColorAmount=0.025")
        << QStringLiteral("ColorEffect=2")
        << QStringLiteral("ContrastAmount=0.1")
        << QStringLiteral("ContrastEffect=2")
        << QStringLiteral("Enable=false")
        << QStringLiteral("IntensityAmount=0")
        << QStringLiteral("IntensityEffect=0")
        << QString();

    appendGroup(out, QStringLiteral("Window"), surface, surfaceLow, true);
    appendGroup(out, QStringLiteral("View"), bg, surface, true);
    appendGroup(out, QStringLiteral("Button"), surfaceHigh, surfaceContainer, false);
    appendGroup(out, QStringLiteral("Header"), bg, surface, false);
    appendGroup(out, QStringLiteral("Header][Inactive"), bg, surface, false);
    appendGroup(out, QStringLiteral("Tooltip"), surfaceContainer, surfaceHigh, false);
    appendGroup(out, QStringLiteral("Complementary"), surfaceLowest, bg, false);

    out << QStringLiteral("[Colors:Selection]")
        << QStringLiteral("BackgroundNormal=%1").arg(rgbCsv(primary))
        << QStringLiteral("BackgroundAlternate=%1").arg(rgbCsv(primaryDim));
    appendFg(out, onPrimary, onPrimary, onPrimary, onPrimary);

    out << QString()
        << QStringLiteral("[General]")
        << QStringLiteral("ColorScheme=AtomGlass")
        << QStringLiteral("Name=Atom Desktop (Glass)")
        << QStringLiteral("accentActiveTitlebar=false")
        << QStringLiteral("accentInactiveTitlebar=false")
        << QStringLiteral("shadeSortColumn=true")
        << QStringLiteral("TitlebarIsAccentColored=false")
        << QString()
        << QStringLiteral("[KDE]")
        << QStringLiteral("contrast=4")
        << QString()
        << QStringLiteral("[WM]")
        << QStringLiteral("activeBackground=%1").arg(rgbCsv(bg))
        << QStringLiteral("activeBlend=%1").arg(rgbCsv(primary))
        << QStringLiteral("activeForeground=%1").arg(rgbCsv(onSurface))
        << QStringLiteral("inactiveBackground=%1").arg(rgbCsv(bg))
        << QStringLiteral("inactiveBlend=%1").arg(rgbCsv(outlineVar))
        << QStringLiteral("inactiveForeground=%1").arg(rgbCsv(muted))
        << QString();

    return out.join(QLatin1Char('\n'));
}

QString SkinTheme::buildUnionCssText(const QJsonObject &pal) const
{
    const bool isDark = palStr(pal, QStringLiteral("_scheme"), QStringLiteral("dark")) != QLatin1String("light");
    const QString ink = palStr(pal, QStringLiteral("on_surface"), QStringLiteral("#c0caf5"));
    const QString accent = palStr(pal, QStringLiteral("primary"), QStringLiteral("#7aa2f7"));
    const QString onAccent = palStr(pal, QStringLiteral("on_primary"), QStringLiteral("#16161e"));
    const QString surfaceLowest = palStr(pal, QStringLiteral("surface_lowest"), QStringLiteral("#16161e"));
    const QString surfaceContainer = palStr(pal, QStringLiteral("surface_container"), QStringLiteral("#24283b"));
    const QString surface = palStr(pal, QStringLiteral("surface"), QStringLiteral("#1a1b26"));
    const QString white = QStringLiteral("#ffffff");

    const QString ctrl = isDark ? rgbaCssHex(white, 0.07) : rgbaCssHex(white, 0.62);
    const QString ctrlHover = isDark ? rgbaCssHex(white, 0.12) : rgbaCssHex(white, 0.85);
    const QString ctrlRim = isDark ? rgbaCssHex(white, 0.10) : rgbaCssHex(ink, 0.08);
    const QString well = isDark ? rgbaCssHex(surfaceLowest, 0.55) : rgbaCssHex(white, 0.75);
    const QString track = isDark ? rgbaCssHex(white, 0.14) : rgbaCssHex(ink, 0.12);
    const QString knob = rgbaCssHex(isDark ? ink : white);
    const QString popup = rgbaCssHex(isDark ? surfaceContainer : surface);

    return QStringLiteral(
R"(/* Generated by atom-settings from the active palette. Do not edit. */
@import "/usr/share/union/styles/breeze/contents/css/style.css";

:root {
    --corner-radius: 12px;
    --button-default-size: 36px;
    --button-padding: 12px;
    --highlight-color: %1;
    --highlight-text-color: %2;

    --button-active-text-color: %3;
    --button-active-background-color: %4;
    --button-active-border-color: %5;
    --button-active-highlight-color: %6;
    --button-active-border-highlight-color: %7;
    --button-active-checked-color: %1;
    --button-shadow: 0px 0px 0px 0px rgba(0, 0, 0, 0);
    --button-border: 1px solid %5;

    --checkable-indicator-active-background-color: %8;
    --checkable-indicator-active-border-color: %5;
    --checkable-indicator-active-text-color: %2;

    --switch-indicator-active-background-color: %9;
    --switch-indicator-active-border-color: rgba(0, 0, 0, 0);
    --switch-handle-active-background-color: %10;
    --switch-handle-active-border-color: rgba(0, 0, 0, 0);

    --bar-active-background-color: %9;
    --bar-active-border-color: rgba(0, 0, 0, 0);
    --bar-track-active-background-color: %1;
    --bar-track-active-border-color: rgba(0, 0, 0, 0);
    --bar-handle-active-background-color: %10;
    --bar-handle-active-border-color: rgba(0, 0, 0, 0);
    --bar-handle-size: 18px;

    --combobox-popup-background-color: %11;
    --combobox-popup-text-color: %3;
}

button, toolbutton, combobox, roundbutton, delaybutton {
    border-radius: 18px;
    background-color: %4;
    border: 1px solid %5;
    color: %3;
    &:hovered { background-color: %6; border-color: %5; }
    &:checked { background-color: %1; color: %2; border-color: rgba(0, 0, 0, 0); }
}
button.flat, toolbutton { background-color: rgba(0, 0, 0, 0); border-color: rgba(0, 0, 0, 0); }

textfield, spinbox, searchfield, textarea {
    border-radius: 12px;
    border: 1px solid %5;
    background-color: %8;
    color: %3;
    &:hovered, &:active-focus { border: 1px solid %7; }
}

checkbox, checkdelegate {
    & > indicator { border-radius: 5px; }
    &:checked > indicator { background-color: %1; border-color: rgba(0, 0, 0, 0); }
}

switch, switchdelegate {
    & > indicator {
        width: 40px; height: 22px; border-radius: 11px;
        & > handle { width: 16px; height: 16px; border-radius: 8px; }
    }
    &:checked > indicator {
        background-color: %1;
        & > handle { background-color: rgba(255, 255, 255, 0.95); }
    }
}

slider {
    border-radius: 3px;
    & > fill { border-radius: 3px; }
    & > handle { border-radius: 9px; box-shadow: 0px 1px 4px 0px rgba(0, 0, 0, 0.35); }
}

menu, popup.combobox, dialog {
    background-color: %11;
    border: 1px solid %5;
    border-radius: 14px;
}
menuitem { border-radius: 9px; }
scrollbar {
    width: 14px; height: 14px; padding: 4px;
    &.vertical, &.horizontal { border: none; }
    & > handle { background-color: %9; border: none; border-radius: 3px;
        &:hovered, &:pressed { background-color: %12; border: none; } }
}
scrollview.framed-background { background-color: rgba(0, 0, 0, 0); border-color: rgba(0, 0, 0, 0); }
)")
        .arg(rgbaCssHex(accent),
             rgbaCssHex(onAccent),
             rgbaCssHex(ink),
             ctrl,
             ctrlRim,
             ctrlHover,
             rgbaCssHex(accent, 0.7),
             well,
             track,
             knob,
             popup,
             rgbaCssHex(accent, 0.8));
}

void SkinTheme::ensureUnionStyle(const QJsonObject &pal)
{
    const QString metaPath = QDir(m_unionDir).filePath(QStringLiteral("metadata.json"));
    const QString cssPath = QDir(m_unionDir).filePath(QStringLiteral("contents/css/style.css"));

    if (!QFileInfo::exists(metaPath)) {
        const QByteArray meta =
            "{\n"
            "  \"input-type\": \"css\",\n"
            "  \"input-version\": 1,\n"
            "  \"name\": \"Atom\",\n"
            "  \"version\": \"1.0\",\n"
            "  \"description\": \"Generated by Atom Settings from the active palette\",\n"
            "  \"license\": \"BSD-2-Clause\",\n"
            "  \"authors\": [\"ViVia Technologies\"]\n"
            "}\n";
        writeIfChanged(metaPath, meta);
    }

    writeIfChanged(cssPath, buildUnionCssText(pal).toUtf8());
}

void SkinTheme::applyGlassScheme(const QJsonObject &pal)
{
    const QString schemePath = QDir(m_stateDir).filePath(QStringLiteral("atom-settings-glass.colors"));
    writeIfChanged(schemePath, buildGlassSchemeText(pal).toUtf8());

    if (qApp) {
        qApp->setProperty("KDE_COLOR_SCHEME_PATH", schemePath);
        const KSharedConfigPtr cfg = KSharedConfig::openConfig(schemePath, KConfig::SimpleConfig);
        QApplication::setPalette(KColorScheme::createApplicationPalette(cfg));
    }
}
