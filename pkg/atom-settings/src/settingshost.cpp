#include "settingshost.h"

#include "skintheme.h"
#include "urlinterceptor.h"
#include "valuereaders.h"

#include <KConfig>
#include <KConfigGroup>
#include <KQuickConfigModuleLoader>

#include <QDir>
#include <QFileInfo>
#include <QMetaObject>
#include <QProcess>
#include <QQmlListReference>
#include <QSet>
#include <QTimer>
#include <QtConcurrent/QtConcurrentRun>
#include <algorithm>

namespace {

struct CategoryMeta {
    QString id;
    QString name;
    QString parent;
    QString icon;
    int weight = 100;
};

QString groupGlyphFor(const QString &categoryId)
{
    static const QHash<QString, QString> map{
        {QStringLiteral("input-devices"), QStringLiteral("keyboard")},
        {QStringLiteral("hardware"), QStringLiteral("devices")},
        {QStringLiteral("network"), QStringLiteral("wifi")},
        {QStringLiteral("appearance"), QStringLiteral("palette")},
        {QStringLiteral("applications"), QStringLiteral("select_window")},
        {QStringLiteral("workspace"), QStringLiteral("space_dashboard")},
        {QStringLiteral("personalization"), QStringLiteral("person")},
        {QStringLiteral("security-privacy"), QStringLiteral("shield_lock")},
        {QStringLiteral("regionalsettings"), QStringLiteral("language")},
        {QStringLiteral("system-administration"), QStringLiteral("settings")},
    };
    return map.value(categoryId, QStringLiteral("tune"));
}

bool isHiddenKcm(const QString &id)
{
    static const QSet<QString> hidden{
        QStringLiteral("kcm_lookandfeel"),
        QStringLiteral("kcm_colors"),
        QStringLiteral("kcm_desktoptheme"),
        QStringLiteral("kcm_wallpaper"),
        QStringLiteral("kcm_splashscreen"),
        QStringLiteral("kcm_plymouth"),
        QStringLiteral("kcm_icons"),
        QStringLiteral("kcm_landingpage"),
        QStringLiteral("kcm_mobile_power"),
        QStringLiteral("kcm_cellular_network"),
        QStringLiteral("kcm_mobile_wired"),
        QStringLiteral("kcm_mobile_hotspot"),
        QStringLiteral("kcm_mobile_wifi"),
    };
    return hidden.contains(id) || id.startsWith(QLatin1String("kcm_mobile_"));
}

QString extractIconName(QObject *actionObj)
{
    if (!actionObj) {
        return {};
    }
    const QVariant iconVar = actionObj->property("icon");
    if (iconVar.isValid()) {
        // Qt Quick Controls Action.icon is a QQuickIcon gadget; read its name via metaobject or QVariantMap
        if (iconVar.canConvert<QVariantMap>()) {
            const QString n = iconVar.toMap().value(QStringLiteral("name")).toString();
            if (!n.isEmpty()) {
                return n;
            }
        }
        const QMetaType mt = iconVar.metaType();
        if (const QMetaObject *mo = mt.metaObject()) {
            const int idx = mo->indexOfProperty("name");
            if (idx >= 0) {
                const QVariant n = mo->property(idx).readOnGadget(iconVar.constData());
                if (!n.toString().isEmpty()) {
                    return n.toString();
                }
            }
        }
    }
    const QString iconName = actionObj->property("iconName").toString();
    return iconName;
}

} // namespace

SettingsHost::SettingsHost(std::shared_ptr<QQmlEngine> engine,
                           UrlInterceptor *interceptor,
                           SkinTheme *skinTheme,
                           const Options &opts,
                           QObject *parent)
    : QObject(parent)
    , m_engine(std::move(engine))
    , m_interceptor(interceptor)
    , m_skinTheme(skinTheme)
    , m_repoRoot(opts.repoRoot)
    , m_initialPage(opts.initialPage)
    , m_initialGroup(opts.initialGroup)
    , m_initialSearch(opts.initialSearch)
    , m_grabMode(opts.grabMode)
    , m_noSkin(opts.noSkin)
    , m_themeShotPath(resolveThemeShotPath())
{
    discoverMetadata();
    buildSearchIndex();
    refreshValues();
}

SettingsHost::~SettingsHost()
{
    prepareQuit();
}

QString SettingsHost::resolveThemeShotPath() const
{
    const QStringList candidates{
        QDir(m_repoRoot).filePath(QStringLiteral("assets/theme-page.jpg")),
        QDir(m_repoRoot).filePath(QStringLiteral("docs/showcase/theme-launcher.jpg")),
        QDir(m_repoRoot).filePath(QStringLiteral("docs/theme-page.jpg")),
        QDir::home().filePath(QStringLiteral("Projects/personal/atom-lab/assets/theme-page.jpg")),
    };
    for (const QString &p : candidates) {
        if (QFileInfo::exists(p)) {
            return p;
        }
    }
    if (m_skinTheme && !m_skinTheme->currentWallpaper().isEmpty() && QFileInfo::exists(m_skinTheme->currentWallpaper())) {
        return m_skinTheme->currentWallpaper();
    }
    return {};
}

void SettingsHost::discoverMetadata()
{
    m_groups.clear();
    m_pagesById.clear();
    m_qmlPlugins.clear();

    // 1. Discover KDE System Settings category tree from /usr/share/systemsettings/categories/*.desktop
    QHash<QString, CategoryMeta> categories;
    const QDir catDir(QStringLiteral("/usr/share/systemsettings/categories"));
    if (catDir.exists()) {
        for (const QFileInfo &fi : catDir.entryInfoList({QStringLiteral("*.desktop")}, QDir::Files)) {
            KConfig cfg(fi.absoluteFilePath(), KConfig::SimpleConfig);
            const KConfigGroup de(&cfg, QStringLiteral("Desktop Entry"));
            const QString catId = de.readEntry(QStringLiteral("X-KDE-System-Settings-Category"), QString());
            if (catId.isEmpty() || catId == QLatin1String("rootcategory")) {
                continue;
            }
            CategoryMeta cm;
            cm.id = catId;
            cm.name = de.readEntry(QStringLiteral("Name"), catId);
            cm.parent = de.readEntry(QStringLiteral("X-KDE-System-Settings-Parent-Category"), QString());
            cm.icon = de.readEntry(QStringLiteral("Icon"), QString());
            cm.weight = de.readEntry(QStringLiteral("X-KDE-Weight"), 100);
            categories.insert(catId, cm);
        }
    }

    auto rootCategoryOf = [&categories](const QString &catId) -> QString {
        QString cur = catId;
        QSet<QString> seen;
        while (!cur.isEmpty() && categories.contains(cur) && !seen.contains(cur)) {
            seen.insert(cur);
            const QString parent = categories.value(cur).parent;
            if (parent.isEmpty() || parent == QLatin1String("rootcategory")) {
                return cur;
            }
            cur = parent;
        }
        return cur;
    };

    // 2. Discover QML and Widgets KCM plugins at runtime
    struct RawModule {
        QString id;
        QString name;
        QString desc;
        QString icon;
        QString cat;
        QString keys;
        int weight = 100;
        bool isWidgets = false;
        KPluginMetaData meta;
    };

    QList<RawModule> modules;
    QSet<QString> seenIds;

    auto scanDir = [&](const QString &pluginDir, bool isWidgets) {
        const auto found = KPluginMetaData::findPlugins(pluginDir);
        for (const KPluginMetaData &md : found) {
            const QString id = md.pluginId();
            if (id.isEmpty() || isHiddenKcm(id) || seenIds.contains(id)) {
                continue;
            }
            seenIds.insert(id);

            RawModule rm;
            rm.id = id;
            rm.name = md.name().isEmpty() ? id : md.name();
            rm.desc = md.description();
            rm.icon = md.iconName();
            rm.cat = md.value(QStringLiteral("X-KDE-System-Settings-Parent-Category"));
            rm.weight = md.value(QStringLiteral("X-KDE-Weight"), 100);
            rm.keys = md.value(QStringLiteral("X-KDE-Keywords"));
            rm.isWidgets = isWidgets;
            rm.meta = md;

            if (!isWidgets) {
                m_qmlPlugins.insert(id, md);
            }
            modules.append(rm);
        }
    };

    scanDir(QStringLiteral("plasma/kcms/systemsettings"), false);
    scanDir(QStringLiteral("plasma/kcms/systemsettings_qwidgets"), true);

    // 3. Build Atom's own group (always first)
    auto makeAtomPage = [](const QString &id, const QString &name, const QString &glyph,
                           const QString &desc, bool door, bool custom, int weight, const QString &keys) {
        return QVariantMap{
            {QStringLiteral("id"), id},
            {QStringLiteral("name"), name},
            {QStringLiteral("desc"), desc},
            {QStringLiteral("icon"), QString()},
            {QStringLiteral("glyph"), glyph},
            {QStringLiteral("cat"), QStringLiteral("atom")},
            {QStringLiteral("catName"), QString()},
            {QStringLiteral("subCat"), QStringLiteral("atom")},
            {QStringLiteral("subCatName"), QString()},
            {QStringLiteral("catWeight"), 0},
            {QStringLiteral("weight"), weight},
            {QStringLiteral("keys"), keys},
            {QStringLiteral("group"), QStringLiteral("atom")},
            {QStringLiteral("groupName"), QStringLiteral("Atom")},
            {QStringLiteral("ext"), false},
            {QStringLiteral("custom"), custom},
            {QStringLiteral("door"), door},
            {QStringLiteral("kind"), door ? QStringLiteral("door") : QStringLiteral("custom")},
        };
    };

    QVariantList atomPages{
        makeAtomPage(QStringLiteral("atom_theme"), QStringLiteral("Theme"), QStringLiteral("palette"),
                     QStringLiteral("Wallpapers, colours, the launcher, the desktop, lighting, modules"),
                     true, false, 10, QStringLiteral("wallpaper,theme,colors,colours,launcher,bar,backdrop,lighting,rgb,modules,extensions,addons,meters")),
        makeAtomPage(QStringLiteral("atom_manager"), QStringLiteral("Atom Manager"), QStringLiteral("deployed_code"),
                     QStringLiteral("Updates, health, credits, this machine"),
                     true, false, 20, QStringLiteral("updates,update,doctor,health,credits,system,version,channel,rollback")),
        makeAtomPage(QStringLiteral("atom_features"), QStringLiteral("Features"), QStringLiteral("toggle_on"),
                     QStringLiteral("Native desktop modules on this machine, each on its own"),
                     false, true, 30, QStringLiteral("features,native,modules,tiling,krohnkite,islands,colorizer,keyboard lights,boot,login,game keeper,gamekeeper,gamepad,tv focus,room,lights,capabilities")),
        makeAtomPage(QStringLiteral("atom_battery"), QStringLiteral("Battery saver"), QStringLiteral("battery_saver"),
                     QStringLiteral("What changes while the laptop saves its battery"),
                     false, true, 40, QStringLiteral("battery,saver,power,refresh rate,60hz,laptop,unplug")),
        makeAtomPage(QStringLiteral("atom_pad"), QStringLiteral("Game Keeper"), QStringLiteral("sports_esports"),
                     QStringLiteral("The controller, and Steam games kept tuned"),
                     false, true, 50, QStringLiteral("game keeper,gamekeeper,games,controller,gamepad,xbox,pad,pointer,scroll,deadzone,osk,keyboard,couch,steam,proton,shader,cache")),
    };

    for (const QVariant &pv : atomPages) {
        const QVariantMap pm = pv.toMap();
        m_pagesById.insert(pm.value(QStringLiteral("id")).toString(), pm);
    }

    m_groups.append(QVariantMap{
        {QStringLiteral("id"), QStringLiteral("atom")},
        {QStringLiteral("name"), QStringLiteral("Atom")},
        {QStringLiteral("glyph"), QStringLiteral("auto_awesome")},
        {QStringLiteral("jewel"), true},
        {QStringLiteral("icon"), QStringLiteral("preferences-desktop-theme")},
        {QStringLiteral("weight"), 0},
        {QStringLiteral("pages"), atomPages},
        {QStringLiteral("subCategories"), QVariantMap{}},
    });

    // 4. Collect top-level KDE categories ordered by weight
    QList<CategoryMeta> topCats;
    for (auto it = categories.cbegin(); it != categories.cend(); ++it) {
        if (it->parent.isEmpty() || it->parent == QLatin1String("rootcategory")) {
            topCats.append(*it);
        }
    }
    std::sort(topCats.begin(), topCats.end(), [](const CategoryMeta &a, const CategoryMeta &b) {
        if (a.weight != b.weight) {
            return a.weight < b.weight;
        }
        return a.name.compare(b.name, Qt::CaseInsensitive) < 0;
    });

    for (const CategoryMeta &top : topCats) {
        QList<RawModule> groupMods;
        for (const RawModule &rm : modules) {
            if (rootCategoryOf(rm.cat) == top.id) {
                groupMods.append(rm);
            }
        }
        if (groupMods.isEmpty()) {
            continue;
        }

        std::sort(groupMods.begin(), groupMods.end(), [&](const RawModule &a, const RawModule &b) {
            const int aw = (a.cat != top.id && categories.contains(a.cat)) ? categories.value(a.cat).weight : 0;
            const int bw = (b.cat != top.id && categories.contains(b.cat)) ? categories.value(b.cat).weight : 0;
            if (aw != bw) {
                return aw < bw;
            }
            if (a.weight != b.weight) {
                return a.weight < b.weight;
            }
            return a.name.compare(b.name, Qt::CaseInsensitive) < 0;
        });

        QVariantList pagesList;
        QVariantMap subCats;
        for (const RawModule &rm : groupMods) {
            QString subName;
            int subWeight = 0;
            if (!rm.cat.isEmpty() && rm.cat != top.id && categories.contains(rm.cat)) {
                const CategoryMeta sub = categories.value(rm.cat);
                subName = sub.name;
                subWeight = sub.weight;
                subCats.insert(sub.id, QVariantMap{
                    {QStringLiteral("id"), sub.id},
                    {QStringLiteral("name"), sub.name},
                    {QStringLiteral("weight"), sub.weight},
                    {QStringLiteral("icon"), sub.icon},
                });
            }

            const bool isCustom = (rm.id == QLatin1String("kcm_kscreen"));
            const QVariantMap pm{
                {QStringLiteral("id"), rm.id},
                {QStringLiteral("name"), rm.name},
                {QStringLiteral("desc"), rm.desc},
                {QStringLiteral("icon"), rm.icon},
                {QStringLiteral("glyph"), QString()},
                {QStringLiteral("cat"), rm.cat},
                {QStringLiteral("catName"), subName},
                {QStringLiteral("subCat"), rm.cat},
                {QStringLiteral("subCatName"), subName},
                {QStringLiteral("catWeight"), subWeight},
                {QStringLiteral("weight"), rm.weight},
                {QStringLiteral("keys"), rm.keys},
                {QStringLiteral("group"), top.id},
                {QStringLiteral("groupName"), top.name},
                {QStringLiteral("ext"), rm.isWidgets},
                {QStringLiteral("custom"), isCustom},
                {QStringLiteral("door"), false},
                {QStringLiteral("kind"), isCustom ? QStringLiteral("custom")
                                                  : (rm.isWidgets ? QStringLiteral("widgets") : QStringLiteral("qml"))},
            };
            pagesList.append(pm);
            m_pagesById.insert(rm.id, pm);
        }

        m_groups.append(QVariantMap{
            {QStringLiteral("id"), top.id},
            {QStringLiteral("name"), top.name},
            {QStringLiteral("glyph"), groupGlyphFor(top.id)},
            {QStringLiteral("jewel"), false},
            {QStringLiteral("icon"), top.icon},
            {QStringLiteral("weight"), top.weight},
            {QStringLiteral("pages"), pagesList},
            {QStringLiteral("subCategories"), subCats},
        });
    }

    Q_EMIT groupsChanged();
}

void SettingsHost::buildSearchIndex()
{
    m_settingIndex.clear();
    QSet<QString> dedupe;

    auto addEntry = [&](const QString &pageId, const QString &section, const QString &label, const QString &extraTerms) {
        if (!m_pagesById.contains(pageId)) {
            return;
        }
        const QString key = pageId + QLatin1Char('|') + label.toLower();
        if (dedupe.contains(key)) {
            return;
        }
        dedupe.insert(key);
        const QVariantMap pm = m_pagesById.value(pageId);
        const QString pageName = pm.value(QStringLiteral("name")).toString();
        SettingIndexEntry e;
        e.pageId = pageId;
        e.pageName = pageName;
        e.section = section;
        e.label = label;
        e.crumb = section.isEmpty() ? pageName : QStringLiteral("%1 › %2").arg(pageName, section);
        e.searchBlob = QStringLiteral("%1 %2 %3 %4").arg(label, section, pageName, extraTerms).toLower();
        e.group = pm.value(QStringLiteral("group")).toString();
        e.groupName = pm.value(QStringLiteral("groupName")).toString();
        e.icon = pm.value(QStringLiteral("icon")).toString();
        e.glyph = pm.value(QStringLiteral("glyph")).toString();
        m_settingIndex.append(e);
    };

    // Curated single-setting entries for key pages (matching settings-final.html)
    // Display Configuration
    addEntry(QStringLiteral("kcm_kscreen"), QStringLiteral("Display"), QStringLiteral("Resolution"), QStringLiteral("pixels 4k 1440p 1080p size"));
    addEntry(QStringLiteral("kcm_kscreen"), QStringLiteral("Display"), QStringLiteral("Refresh rate"), QStringLiteral("hz fps 144 160 120 60 framerate"));
    addEntry(QStringLiteral("kcm_kscreen"), QStringLiteral("Display"), QStringLiteral("Scale"), QStringLiteral("scaling dpi fractional zoom size"));
    addEntry(QStringLiteral("kcm_kscreen"), QStringLiteral("Display"), QStringLiteral("Brightness"), QStringLiteral("dim backlight luminance"));
    addEntry(QStringLiteral("kcm_kscreen"), QStringLiteral("Display"), QStringLiteral("Adaptive sync"), QStringLiteral("vrr freesync g-sync variable refresh"));
    addEntry(QStringLiteral("kcm_kscreen"), QStringLiteral("Display"), QStringLiteral("HDR"), QStringLiteral("high dynamic range highlights"));
    addEntry(QStringLiteral("kcm_kscreen"), QStringLiteral("Display"), QStringLiteral("Colour profile"), QStringLiteral("color srgb icc edid accuracy"));
    addEntry(QStringLiteral("kcm_kscreen"), QStringLiteral("Display"), QStringLiteral("Rotation"), QStringLiteral("orientation portrait landscape inverted"));
    addEntry(QStringLiteral("kcm_kscreen"), QStringLiteral("All screens"), QStringLiteral("Older X11 apps"), QStringLiteral("xwayland scaling legacy blurry steam"));
    addEntry(QStringLiteral("kcm_kscreen"), QStringLiteral("All screens"), QStringLiteral("Screen tearing"), QStringLiteral("latency fullscreen games tearing"));
    addEntry(QStringLiteral("kcm_kscreen"), QStringLiteral("All screens"), QStringLiteral("Arrangement"), QStringLiteral("desk map drag position monitor layout"));

    // Sound
    addEntry(QStringLiteral("kcm_pulseaudio"), QStringLiteral("Playback"), QStringLiteral("Output device"), QStringLiteral("headphones speakers hdmi audio sink"));
    addEntry(QStringLiteral("kcm_pulseaudio"), QStringLiteral("Playback"), QStringLiteral("Volume"), QStringLiteral("loudness mute sound level"));
    addEntry(QStringLiteral("kcm_pulseaudio"), QStringLiteral("Recording"), QStringLiteral("Microphone"), QStringLiteral("input mic recording level"));
    addEntry(QStringLiteral("kcm_pulseaudio"), QStringLiteral("Apps"), QStringLiteral("Application volumes"), QStringLiteral("streams playing now per app"));

    // Keyboard
    addEntry(QStringLiteral("kcm_keyboard"), QStringLiteral("Layouts"), QStringLiteral("Keyboard layouts"), QStringLiteral("language us pt switch"));
    addEntry(QStringLiteral("kcm_keyboard"), QStringLiteral("Typing"), QStringLiteral("Repeat delay"), QStringLiteral("typing held key ms"));
    addEntry(QStringLiteral("kcm_keyboard"), QStringLiteral("Typing"), QStringLiteral("Repeat rate"), QStringLiteral("typing speed keys per second"));
    addEntry(QStringLiteral("kcm_keyboard"), QStringLiteral("Typing"), QStringLiteral("NumLock at login"), QStringLiteral("numlock boot startup"));
    addEntry(QStringLiteral("kcm_keyboard"), QStringLiteral("Keys"), QStringLiteral("Caps Lock & Compose key"), QStringLiteral("remap ctrl escape compose"));

    // Mouse
    addEntry(QStringLiteral("kcm_mouse"), QStringLiteral("Pointer"), QStringLiteral("Pointer speed"), QStringLiteral("sensitivity cursor dpi"));
    addEntry(QStringLiteral("kcm_mouse"), QStringLiteral("Pointer"), QStringLiteral("Acceleration profile"), QStringLiteral("flat adaptive pointer"));
    addEntry(QStringLiteral("kcm_mouse"), QStringLiteral("Buttons"), QStringLiteral("Left-handed mode"), QStringLiteral("swap buttons middle click"));
    addEntry(QStringLiteral("kcm_mouse"), QStringLiteral("Scrolling"), QStringLiteral("Natural scrolling"), QStringLiteral("invert wheel scroll speed"));

    // Night Light
    addEntry(QStringLiteral("kcm_nightlight"), QStringLiteral("Mode"), QStringLiteral("Night Light mode"), QStringLiteral("sunset sunrise schedule blue light"));
    addEntry(QStringLiteral("kcm_nightlight"), QStringLiteral("Colour"), QStringLiteral("Night temperature"), QStringLiteral("warm kelvin 4500k 3000k eye strain"));
    addEntry(QStringLiteral("kcm_nightlight"), QStringLiteral("Colour"), QStringLiteral("Day temperature"), QStringLiteral("neutral kelvin 6500k"));

    // Notifications
    addEntry(QStringLiteral("kcm_notifications"), QStringLiteral("Do not disturb"), QStringLiteral("Do not disturb"), QStringLiteral("dnd mute silence fullscreen sharing"));
    addEntry(QStringLiteral("kcm_notifications"), QStringLiteral("Popups"), QStringLiteral("Notification popups"), QStringLiteral("position timeout critical"));
    addEntry(QStringLiteral("kcm_notifications"), QStringLiteral("Apps"), QStringLiteral("Per-app notifications"), QStringLiteral("discord steam sound badge"));

    // Default Applications
    addEntry(QStringLiteral("kcm_componentchooser"), QStringLiteral("Internet"), QStringLiteral("Web browser"), QStringLiteral("default links http url zen firefox"));
    addEntry(QStringLiteral("kcm_componentchooser"), QStringLiteral("Tools"), QStringLiteral("File manager"), QStringLiteral("dolphin default files"));
    addEntry(QStringLiteral("kcm_componentchooser"), QStringLiteral("Tools"), QStringLiteral("Terminal emulator"), QStringLiteral("konsole alacritty default shell"));

    // Screen Locking
    addEntry(QStringLiteral("kcm_screenlocker"), QStringLiteral("When"), QStringLiteral("Lock screen timeout"), QStringLiteral("autolock sleep wake idle password"));
    addEntry(QStringLiteral("kcm_screenlocker"), QStringLiteral("Shortcut"), QStringLiteral("Lock now shortcut"), QStringLiteral("meta+l lockscreen"));

    // Autostart
    addEntry(QStringLiteral("kcm_autostart"), QStringLiteral("Apps"), QStringLiteral("Login apps & scripts"), QStringLiteral("startup autostart login logout"));

    // Region & Language
    addEntry(QStringLiteral("kcm_regionandlang"), QStringLiteral("Language"), QStringLiteral("System language"), QStringLiteral("locale english translate"));
    addEntry(QStringLiteral("kcm_regionandlang"), QStringLiteral("Formats"), QStringLiteral("Numbers, time, date & currency"), QStringLiteral("metric imperial paper a4 region"));

    // Users
    addEntry(QStringLiteral("kcm_users"), QStringLiteral("Account"), QStringLiteral("User profile & password"), QStringLiteral("name email avatar administrator fingerprint"));
    addEntry(QStringLiteral("kcm_users"), QStringLiteral("Signing in"), QStringLiteral("Automatic login"), QStringLiteral("autologin sign in"));

    // Power Management
    addEntry(QStringLiteral("kcm_powerdevilprofilesconfig"), QStringLiteral("Power"), QStringLiteral("Power profile"), QStringLiteral("balanced performance power save cpu"));
    addEntry(QStringLiteral("kcm_powerdevilprofilesconfig"), QStringLiteral("Power"), QStringLiteral("Screen dim & sleep"), QStringLiteral("suspend lid close battery low critical"));

    // Atom pages
    addEntry(QStringLiteral("atom_theme"), QStringLiteral("Theme"), QStringLiteral("Wallpapers & colours"), QStringLiteral("wallhaven mood accent palette preset"));
    addEntry(QStringLiteral("atom_theme"), QStringLiteral("Theme"), QStringLiteral("Launcher & desktop look"), QStringLiteral("backdrop matte clear bar style islands"));
    addEntry(QStringLiteral("atom_theme"), QStringLiteral("Theme"), QStringLiteral("Keyboard lighting"), QStringLiteral("rgb asus razer keyboard"));
    addEntry(QStringLiteral("atom_theme"), QStringLiteral("Theme"), QStringLiteral("Misc Modules"), QStringLiteral("optional modules extensions addons meters custom"));
    addEntry(QStringLiteral("atom_manager"), QStringLiteral("Atom Manager"), QStringLiteral("Updates & release channel"), QStringLiteral("stable beta alpha rollback changelog"));
    addEntry(QStringLiteral("atom_manager"), QStringLiteral("Atom Manager"), QStringLiteral("System health (doctor)"), QStringLiteral("checks diagnostics bug report"));
    addEntry(QStringLiteral("atom_features"), QStringLiteral("This machine"), QStringLiteral("Tiling (Krohnkite)"), QStringLiteral("auto tiling window layout"));
    addEntry(QStringLiteral("atom_features"), QStringLiteral("This machine"), QStringLiteral("Bar islands"), QStringLiteral("panel colorizer glass notch"));
    addEntry(QStringLiteral("atom_features"), QStringLiteral("This machine"), QStringLiteral("Boot & login theme"), QStringLiteral("limine plymouth splash plasmalogin"));
    addEntry(QStringLiteral("atom_features"), QStringLiteral("This machine"), QStringLiteral("TV Focus & Room lights"), QStringLiteral("tv display switch room smart lights connector"));
    addEntry(QStringLiteral("atom_battery"), QStringLiteral("While it's on"), QStringLiteral("Battery saver actions"), QStringLiteral("60hz keyboard lights power save unplug"));
    addEntry(QStringLiteral("atom_pad"), QStringLiteral("Game and desktop"), QStringLiteral("Switch between the game and the desktop"), QStringLiteral("view menu hold game mode desktop pointer mouse launcher frozen stuck exit escape quit"));
    addEntry(QStringLiteral("atom_pad"), QStringLiteral("Mode"), QStringLiteral("Controller mode"), QStringLiteral("automatic desktop game mode xbox"));
    addEntry(QStringLiteral("atom_pad"), QStringLiteral("Buttons"), QStringLiteral("What each controller button does"), QStringLiteral("buttons help how guide share map xbox gamepad launcher shortcuts"));
    addEntry(QStringLiteral("atom_pad"), QStringLiteral("Sticks"), QStringLiteral("Stick speed & dead zone"), QStringLiteral("pointer scroll left right stick"));
    addEntry(QStringLiteral("atom_pad"), QStringLiteral("On-screen keyboard"), QStringLiteral("Controller keyboard"), QStringLiteral("osk virtual keyboard top bottom"));
    addEntry(QStringLiteral("atom_pad"), QStringLiteral("Steam games"), QStringLiteral("Proton and shader caches"), QStringLiteral("steam proton dw-proton update shader cache stutter nvidia driver 4 gib"));
    addEntry(QStringLiteral("atom_pad"), QStringLiteral("Steam games"), QStringLiteral("Games handed over to Game Keeper"), QStringLiteral("adopt launch options profile performance mangohud fps session log report"));

    // Also index clean top keywords ONLY for KCMs without curated setting entries above
    QSet<QString> curatedPages;
    for (const SettingIndexEntry &e : m_settingIndex) {
        curatedPages.insert(e.pageId);
    }
    for (auto it = m_pagesById.cbegin(); it != m_pagesById.cend(); ++it) {
        const QString pageId = it.key();
        if (curatedPages.contains(pageId)) {
            continue;
        }
        const QVariantMap pm = it.value();
        const QString pageName = pm.value(QStringLiteral("name")).toString();
        const QString keysStr = pm.value(QStringLiteral("keys")).toString();
        if (keysStr.isEmpty()) {
            continue;
        }
        const QStringList rawKeys = keysStr.split(QLatin1Char(','), Qt::SkipEmptyParts);
        QSet<QString> seenKw;
        int addedForPage = 0;
        for (const QString &rk : rawKeys) {
            const QString kw = rk.trimmed();
            const QString lowKw = kw.toLower();
            if (kw.size() < 3 || kw.size() > 36 || seenKw.contains(lowKw)) {
                continue;
            }
            if (kw.compare(pageName, Qt::CaseInsensitive) == 0) {
                continue;
            }
            seenKw.insert(lowKw);
            QString nice = kw;
            nice[0] = nice[0].toUpper();
            addEntry(pageId, pm.value(QStringLiteral("catName")).toString(), nice, keysStr);
            if (++addedForPage >= 6) {
                break;
            }
        }
    }
}

void SettingsHost::setActiveScreenName(const QString &name)
{
    const QString trimmed = name.trimmed();
    if (m_activeScreenName == trimmed) {
        return;
    }
    m_activeScreenName = trimmed;
    if (m_skinTheme) {
        m_skinTheme->setScreenName(trimmed);
    }
    Q_EMIT activeScreenNameChanged();
}

QVariantMap SettingsHost::pageInfo(const QString &pageId) const
{
    return m_pagesById.value(pageId);
}

QVariantMap SettingsHost::search(const QString &query) const
{
    const QString q = query.trimmed().toLower();
    if (q.isEmpty()) {
        return QVariantMap{
            {QStringLiteral("pages"), QVariantList{}},
            {QStringLiteral("settings"), QVariantList{}},
            {QStringLiteral("total"), 0},
        };
    }

    struct ScoredPage {
        int score;
        QVariantMap map;
    };
    QList<ScoredPage> pageHits;

    for (auto it = m_pagesById.cbegin(); it != m_pagesById.cend(); ++it) {
        const QVariantMap pm = it.value();
        const QString name = pm.value(QStringLiteral("name")).toString().toLower();
        const QString desc = pm.value(QStringLiteral("desc")).toString().toLower();
        const QString keys = pm.value(QStringLiteral("keys")).toString().toLower();
        const QString id = it.key().toLower();

        int score = 99;
        if (name == q) {
            score = 0;
        } else if (name.startsWith(q)) {
            score = 1;
        } else if (name.contains(q)) {
            score = 2;
        } else if (desc.contains(q)) {
            score = 3;
        } else if (keys.contains(q) || id.contains(q)) {
            score = 4;
        }
        if (score < 99) {
            QVariantMap entry = pm;
            entry.insert(QStringLiteral("pageId"), it.key());
            entry.insert(QStringLiteral("kind"), QStringLiteral("page"));
            entry.insert(QStringLiteral("value"), m_values.value(it.key()).toString());
            pageHits.append({score, entry});
        }
    }

    std::sort(pageHits.begin(), pageHits.end(), [](const ScoredPage &a, const ScoredPage &b) {
        if (a.score != b.score) {
            return a.score < b.score;
        }
        return a.map.value(QStringLiteral("name")).toString().compare(
                   b.map.value(QStringLiteral("name")).toString(), Qt::CaseInsensitive)
            < 0;
    });

    QVariantList pagesOut;
    for (int i = 0; i < pageHits.size() && i < 10; ++i) {
        pagesOut.append(pageHits[i].map);
    }

    struct ScoredSetting {
        int score;
        const SettingIndexEntry *entry;
    };
    QList<ScoredSetting> settingHits;
    for (const SettingIndexEntry &e : m_settingIndex) {
        const QString lowLabel = e.label.toLower();
        int score = 99;
        if (lowLabel == q) {
            score = 0;
        } else if (lowLabel.startsWith(q)) {
            score = 1;
        } else if (lowLabel.contains(q)) {
            score = 2;
        } else if (e.searchBlob.contains(q)) {
            score = 3;
        }
        if (score < 99) {
            settingHits.append({score, &e});
        }
    }

    std::sort(settingHits.begin(), settingHits.end(), [](const ScoredSetting &a, const ScoredSetting &b) {
        if (a.score != b.score) {
            return a.score < b.score;
        }
        return a.entry->label.compare(b.entry->label, Qt::CaseInsensitive) < 0;
    });

    QVariantList settingsOut;
    for (int i = 0; i < settingHits.size() && i < 16; ++i) {
        const SettingIndexEntry *e = settingHits[i].entry;
        settingsOut.append(QVariantMap{
            {QStringLiteral("id"), e->pageId + QLatin1Char(':') + e->label.toLower()},
            {QStringLiteral("pageId"), e->pageId},
            {QStringLiteral("pageName"), e->pageName},
            {QStringLiteral("section"), e->section},
            {QStringLiteral("label"), e->label},
            {QStringLiteral("name"), e->label},
            {QStringLiteral("crumb"), e->crumb},
            {QStringLiteral("desc"), e->crumb},
            {QStringLiteral("group"), e->group},
            {QStringLiteral("groupName"), e->groupName},
            {QStringLiteral("icon"), e->icon},
            {QStringLiteral("glyph"), e->glyph},
            {QStringLiteral("value"), m_values.value(e->pageId).toString()},
            {QStringLiteral("kind"), QStringLiteral("setting")},
        });
    }

    return QVariantMap{
        {QStringLiteral("pages"), pagesOut},
        {QStringLiteral("settings"), settingsOut},
        {QStringLiteral("total"), static_cast<int>(pagesOut.size() + settingsOut.size())},
    };
}

bool SettingsHost::needsSave() const
{
    return m_kcm && m_kcm->needsSave();
}

bool SettingsHost::representsDefaults() const
{
    return !m_kcm || m_kcm->representsDefaults();
}

bool SettingsHost::canDefaults() const
{
    return m_kcm
        && m_kcm->buttons().testFlag(KAbstractConfigModule::Default)
        && !m_kcm->representsDefaults();
}

void SettingsHost::emitActivePageSignals()
{
    Q_EMIT activePageIdChanged();
    Q_EMIT activeMainUiChanged();
    Q_EMIT loadErrorChanged();
    Q_EMIT usedFallbackChanged();
    Q_EMIT activePageChanged();
}

void SettingsHost::emitSubPageSignals()
{
    Q_EMIT activeSubUiChanged();
    Q_EMIT subDepthChanged();
    Q_EMIT subTitleChanged();
    Q_EMIT subPageChanged();
}

void SettingsHost::emitStateSignals()
{
    Q_EMIT needsSaveChanged();
    Q_EMIT representsDefaultsChanged();
    Q_EMIT canDefaultsChanged();
    Q_EMIT stateChanged();
}

bool SettingsHost::tryLoadKcm(const KPluginMetaData &md, QString &errorOut)
{
    auto res = KQuickConfigModuleLoader::loadModule(md, nullptr, {}, m_engine);
    if (!res || !res.plugin) {
        errorOut = res.errorString.isEmpty() ? QStringLiteral("Failed to instantiate KCM plugin") : res.errorString;
        return false;
    }

    KQuickConfigModule *kcm = res.plugin;
    // CRITICAL INVARIANT: ALWAYS call mainUi() BEFORE load() (kcm_fonts crashes the other way round!)
    QQuickItem *ui = kcm->mainUi();
    if (!ui || !kcm->errorString().isEmpty()) {
        errorOut = kcm->errorString().isEmpty() ? QStringLiteral("KCM mainUi() returned null") : kcm->errorString();
        kcm->disconnect(this);
        if (ui) {
            ui->setVisible(false);
            ui->setParentItem(nullptr);
        }
        kcm->deleteLater();
        return false;
    }

    m_kcm = kcm;
    m_activeMainUi = ui;
    kcm->load();

    connect(kcm, &KAbstractConfigModule::needsSaveChanged, this, &SettingsHost::emitStateSignals);
    connect(kcm, &KAbstractConfigModule::representsDefaultsChanged, this, &SettingsHost::emitStateSignals);
    connect(kcm, &KAbstractConfigModule::buttonsChanged, this, &SettingsHost::emitStateSignals);
    connect(kcm, &KQuickConfigModule::depthChanged, this, &SettingsHost::updateSubPageState);
    connect(kcm, &KQuickConfigModule::currentIndexChanged, this, &SettingsHost::updateSubPageState);
    connect(kcm, &KQuickConfigModule::pagePushed, this, &SettingsHost::updateSubPageState);
    connect(kcm, &KQuickConfigModule::pageRemoved, this, &SettingsHost::updateSubPageState);

    extractPageActions();
    updateSubPageState();

    // Re-extract actions on the next tick in case QML Component.onCompleted populates actions lazily
    const QPointer<KQuickConfigModule> guard(kcm);
    QTimer::singleShot(0, this, [this, guard]() {
        if (guard && guard == m_kcm) {
            extractPageActions();
        }
    });

    return true;
}

void SettingsHost::loadPage(const QString &pageId)
{
    unloadPage();

    if (pageId.isEmpty()) {
        return;
    }

    m_activePageId = pageId;
    m_loadError.clear();
    m_usedFallback = false;

    const QVariantMap info = m_pagesById.value(pageId);
    // Doors, custom pages (Display, Atom pages), and Widgets pages do not load a KCM in-process
    if (info.value(QStringLiteral("door")).toBool()
        || info.value(QStringLiteral("custom")).toBool()
        || info.value(QStringLiteral("ext")).toBool()) {
        emitActivePageSignals();
        emitStateSignals();
        return;
    }

    KPluginMetaData md = m_qmlPlugins.value(pageId);
    if (!md.isValid()) {
        md = KPluginMetaData(QStringLiteral("plasma/kcms/systemsettings/") + pageId);
    }
    if (!md.isValid()) {
        m_loadError = QStringLiteral("Settings module '%1' was not found.").arg(pageId);
        emitActivePageSignals();
        emitStateSignals();
        return;
    }

    m_loading = true;
    Q_EMIT loadingChanged();

    QString err;
    bool ok = tryLoadKcm(md, err);

    // Unskinned safety fallback: if skinned load fails while URL swaps are enabled, retry once unskinned
    if (!ok && m_interceptor && m_interceptor->enabled && !m_noSkin) {
        qWarning("AtomSettings: skinned load of %s failed (%s); retrying without URL swaps",
                 qPrintable(pageId), qPrintable(err));
        const bool wasEnabled = m_interceptor->enabled;
        m_interceptor->enabled = false;
        QString fallbackErr;
        ok = tryLoadKcm(md, fallbackErr);
        m_interceptor->enabled = wasEnabled;
        if (ok) {
            m_usedFallback = true;
            m_loadError.clear();
        } else {
            m_loadError = fallbackErr.isEmpty() ? err : fallbackErr;
        }
    } else if (!ok) {
        m_loadError = err;
    }

    m_loading = false;
    Q_EMIT loadingChanged();
    emitActivePageSignals();
    emitStateSignals();
}

void SettingsHost::unloadPage()
{
    const bool hadAnything = !m_activePageId.isEmpty() || m_kcm || m_activeMainUi || m_activeSubUi
        || !m_loadError.isEmpty() || !m_pageActions.isEmpty() || m_subDepth > 0;

    KQuickConfigModule *oldKcm = m_kcm.data();
    if (oldKcm) {
        oldKcm->disconnect(this);
    }

    if (m_activeSubUi) {
        m_activeSubUi->setVisible(false);
        m_activeSubUi->setParentItem(nullptr);
    }
    if (m_activeMainUi) {
        m_activeMainUi->setVisible(false);
        m_activeMainUi->setParentItem(nullptr);
    }

    m_kcm = nullptr;
    m_activeMainUi = nullptr;
    m_activeSubUi = nullptr;
    m_activePageId.clear();
    m_loadError.clear();
    m_usedFallback = false;
    m_subDepth = 0;
    m_subTitle.clear();
    m_actionObjects.clear();
    m_pageActions.clear();

    if (hadAnything && !m_shuttingDown) {
        Q_EMIT pageActionsChanged();
        emitSubPageSignals();
        emitActivePageSignals();
        emitStateSignals();
    }

    if (oldKcm) {
        oldKcm->deleteLater();
    }
}

void SettingsHost::extractPageActions()
{
    m_actionObjects.clear();
    m_pageActions.clear();

    if (!m_activeMainUi) {
        Q_EMIT pageActionsChanged();
        return;
    }

    QList<QObject *> rawActions;
    const QQmlListReference listRef(m_activeMainUi.data(), "actions");
    if (listRef.isValid() && listRef.canCount() && listRef.canAt()) {
        for (int i = 0; i < listRef.count(); ++i) {
            if (QObject *obj = listRef.at(i)) {
                rawActions.append(obj);
            }
        }
    } else {
        const QVariant actsVar = m_activeMainUi->property("actions");
        if (actsVar.canConvert<QVariantList>()) {
            for (const QVariant &v : actsVar.toList()) {
                if (QObject *obj = v.value<QObject *>()) {
                    rawActions.append(obj);
                }
            }
        } else if (QObject *single = actsVar.value<QObject *>()) {
            rawActions.append(single);
        }
    }

    // Also inspect Kirigami.Page actions.main / actions.left / actions.right if present on older pages
    for (QObject *act : rawActions) {
        if (!act) {
            continue;
        }
        const QVariant visVar = act->property("visible");
        if (visVar.isValid() && !visVar.toBool()) {
            continue;
        }
        const QVariant sepVar = act->property("separator");
        if (sepVar.isValid() && sepVar.toBool()) {
            continue;
        }
        QString text = act->property("text").toString().trimmed();
        text.remove(QLatin1Char('&'));
        if (text.isEmpty()) {
            continue;
        }
        const bool enabled = !act->property("enabled").isValid() || act->property("enabled").toBool();
        const bool checkable = act->property("checkable").toBool();
        const bool checked = act->property("checked").toBool();
        const QString tooltip = act->property("tooltip").toString();
        const QString icon = extractIconName(act);

        const int idx = static_cast<int>(m_actionObjects.size());
        m_actionObjects.append(act);
        m_pageActions.append(QVariantMap{
            {QStringLiteral("index"), idx},
            {QStringLiteral("text"), text},
            {QStringLiteral("icon"), icon},
            {QStringLiteral("tooltip"), tooltip},
            {QStringLiteral("enabled"), enabled},
            {QStringLiteral("checkable"), checkable},
            {QStringLiteral("checked"), checked},
        });
    }

    Q_EMIT pageActionsChanged();
}

void SettingsHost::updateSubPageState()
{
    QQuickItem *newSub = nullptr;
    int newDepth = 0;
    QString newTitle;

    if (m_kcm) {
        const int depth = m_kcm->depth();
        if (depth > 1) {
            // KQuickConfigModule::subPage(index): depth 2 => subPage(0)
            newDepth = depth - 1;
            newSub = m_kcm->subPage(depth - 2);
            if (newSub) {
                newTitle = newSub->property("title").toString();
            }
        }
    }

    if (m_activeSubUi != newSub || m_subDepth != newDepth || m_subTitle != newTitle) {
        if (m_activeSubUi && m_activeSubUi != newSub) {
            m_activeSubUi->setVisible(false);
            m_activeSubUi->setParentItem(nullptr);
        }
        m_activeSubUi = newSub;
        m_subDepth = newDepth;
        m_subTitle = newTitle;
        emitSubPageSignals();
    }
}

void SettingsHost::applyPage()
{
    if (!m_kcm) {
        return;
    }
    m_kcm->save();
    emitStateSignals();
    refreshValues(m_activePageId);
}

void SettingsHost::discardPage()
{
    if (!m_kcm) {
        return;
    }
    m_kcm->load();
    emitStateSignals();
    refreshValues(m_activePageId);
}

void SettingsHost::defaultsPage()
{
    if (!m_kcm) {
        return;
    }
    m_kcm->defaults();
    emitStateSignals();
}

void SettingsHost::popSubPage()
{
    if (!m_kcm || m_kcm->depth() <= 1) {
        return;
    }
    m_kcm->pop();
    updateSubPageState();
}

void SettingsHost::triggerPageAction(int index)
{
    if (index < 0 || index >= m_actionObjects.size()) {
        return;
    }
    QObject *act = m_actionObjects.at(index).data();
    if (!act) {
        return;
    }
    if (!QMetaObject::invokeMethod(act, "trigger", Qt::DirectConnection)) {
        QMetaObject::invokeMethod(act, "triggered", Qt::DirectConnection);
    }
    QTimer::singleShot(50, this, [this]() {
        extractPageActions();
    });
}

void SettingsHost::openWidgetsPage(const QString &pageId)
{
    if (pageId.isEmpty()) {
        return;
    }
    if (QProcess::startDetached(QStringLiteral("kcmshell6"), {pageId})) {
        const QString name = m_pagesById.value(pageId).value(QStringLiteral("name"), pageId).toString();
        Q_EMIT toastRequested(QStringLiteral("%1 opened in its own window").arg(name), QStringLiteral("open_in_new"));
    }
}

void SettingsHost::refreshValues(const QString &pageId)
{
    if (m_shuttingDown) {
        return;
    }

    auto *watcher = new QFutureWatcher<QVariantMap>(this);
    const QString root = m_repoRoot;
    const QString target = pageId;

    connect(watcher, &QFutureWatcher<QVariantMap>::finished, this, [this, watcher, target]() {
        const QVariantMap fresh = watcher->result();
        watcher->deleteLater();
        if (m_shuttingDown) {
            return;
        }
        bool changed = false;
        if (target.isEmpty()) {
            for (auto it = fresh.cbegin(); it != fresh.cend(); ++it) {
                if (m_values.value(it.key()) != it.value()) {
                    m_values.insert(it.key(), it.value());
                    changed = true;
                }
            }
        } else {
            if (fresh.contains(target)) {
                if (m_values.value(target) != fresh.value(target)) {
                    m_values.insert(target, fresh.value(target));
                    changed = true;
                }
            }
        }
        if (changed) {
            Q_EMIT valuesChanged();
        }
    });

    watcher->setFuture(QtConcurrent::run([root, target]() {
        return ValueReaders::readValues(root, target);
    }));
}

void SettingsHost::prepareQuit()
{
    m_shuttingDown = true;
    unloadPage();
}
