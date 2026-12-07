#include "atombackend.h"
#include "displaybackend.h"
#include "settingshost.h"
#include "skintheme.h"
#include "urlinterceptor.h"

#include <KLocalizedString>

#include <QApplication>
#include <QCommandLineOption>
#include <QCommandLineParser>
#include <QDir>
#include <QFileInfo>
#include <QFontDatabase>
#include <QQmlComponent>
#include <QQmlEngine>
#include <QQuickItem>
#include <QQuickWindow>
#include <QTimer>

#include <cstdio>
#include <memory>
#include <unistd.h>

namespace {

bool hasArg(int argc, char **argv, const char *flag)
{
    for (int i = 1; i < argc; ++i) {
        if (qstrcmp(argv[i], flag) == 0) {
            return true;
        }
    }
    return false;
}

void setEnvDefault(const char *name, const char *value)
{
    if (qEnvironmentVariableIsEmpty(name)) {
        qputenv(name, value);
    }
}

QString resolveRepoRoot()
{
    const QString envRoot = qEnvironmentVariable("ATOM_RICE_ROOT");
    if (!envRoot.isEmpty()) {
        return QDir(envRoot).absolutePath();
    }
    return QDir::home().filePath(QStringLiteral(".config/plasma-rice"));
}

QString loadHubotFont(const QString &repoRoot)
{
    const QString fontPath = QDir(repoRoot).filePath(
        QStringLiteral("plasmoids/com.viviatech.launcher/contents/fonts/HubotSans.ttf"));
    if (QFileInfo::exists(fontPath)) {
        const int id = QFontDatabase::addApplicationFont(fontPath);
        if (id >= 0) {
            const QStringList families = QFontDatabase::applicationFontFamilies(id);
            if (!families.isEmpty()) {
                return families.first();
            }
        }
    }
    return QStringLiteral("Inter Display");
}

} // namespace

int main(int argc, char **argv)
{
    const bool preNoSkin = hasArg(argc, argv, "--no-skin");

    // Must be set before creating QApplication / first QQuickWindow
    QQuickWindow::setDefaultAlphaBuffer(true);
    setEnvDefault("QML_XHR_ALLOW_FILE_READ", "1");
    if (!preNoSkin) {
        setEnvDefault("QT_QUICK_CONTROLS_STYLE", "org.kde.union");
        setEnvDefault("UNION_STYLE_NAME", "atom");
        setEnvDefault("KDE_KIRIGAMI_FORMS_STYLE", "atom");
    }

    QApplication app(argc, argv);
    QCoreApplication::setOrganizationName(QStringLiteral("atom-settings"));
    QCoreApplication::setApplicationName(QStringLiteral("atom-settings"));
    QGuiApplication::setDesktopFileName(QStringLiteral("systemsettings"));
    KLocalizedString::setApplicationDomain("systemsettings");

    QCommandLineParser parser;
    parser.setApplicationDescription(QStringLiteral("Atom Settings — Atom Desktop's settings host"));
    parser.addHelpOption();
    parser.addPositionalArgument(QStringLiteral("kcm_id"),
                                 QStringLiteral("Optional KCM or Atom page ID to open directly."),
                                 QStringLiteral("[kcm_id]"));

    const QCommandLineOption groupOpt(QStringLiteral("group"),
                                      QStringLiteral("Initial category group ID to select."),
                                      QStringLiteral("id"));
    const QCommandLineOption searchOpt(QStringLiteral("search"),
                                       QStringLiteral("Initial search query."),
                                       QStringLiteral("query"));
    const QCommandLineOption noSkinOpt(QStringLiteral("no-skin"),
                                       QStringLiteral("Disable Atom URL swaps and Union style overrides."));
    const QCommandLineOption grabOpt(QStringLiteral("grab"),
                                     QStringLiteral("Grab window PNG to path after settle delay and exit."),
                                     QStringLiteral("pngPath"));
    const QCommandLineOption grabMsOpt(QStringLiteral("grab-ms"),
                                       QStringLiteral("Delay in ms before grabbing (default 2500)."),
                                       QStringLiteral("ms"),
                                       QStringLiteral("2500"));
    const QCommandLineOption widthOpt(QStringLiteral("width"),
                                      QStringLiteral("Override initial window width."),
                                      QStringLiteral("w"));
    const QCommandLineOption heightOpt(QStringLiteral("height"),
                                       QStringLiteral("Override initial window height."),
                                       QStringLiteral("h"));
    const QCommandLineOption conformanceOpt(QStringLiteral("conformance"),
                                            QStringLiteral("Load a single KCM in isolation and report LOAD_OK/LOAD_FAIL."),
                                            QStringLiteral("kcm_id"));

    parser.addOptions({groupOpt, searchOpt, noSkinOpt, grabOpt, grabMsOpt, widthOpt, heightOpt, conformanceOpt});
    parser.process(app);

    const QString repoRoot = resolveRepoRoot();
    const QString wideFont = loadHubotFont(repoRoot);
    const bool noSkin = parser.isSet(noSkinOpt);
    const QString grabPath = parser.value(grabOpt);
    const int grabMs = qMax(100, parser.value(grabMsOpt).toInt());
    const int reqW = parser.isSet(widthOpt) ? parser.value(widthOpt).toInt() : 0;
    const int reqH = parser.isSet(heightOpt) ? parser.value(heightOpt).toInt() : 0;
    const QString conformanceId = parser.value(conformanceOpt);
    const QStringList posArgs = parser.positionalArguments();

    // Single shared QQmlEngine for the host and every KCM
    auto engine = std::make_shared<QQmlEngine>();
    QObject::connect(engine.get(), &QQmlEngine::quit, &app, &QCoreApplication::quit);

    // addImportPath prepends to the front, so add in reverse priority order:
    // final search order: [skin, qml, ~/.local/lib/qt6/qml, system...]
    engine->addImportPath(QDir::home().filePath(QStringLiteral(".local/lib/qt6/qml")));
    engine->addImportPath(QDir(repoRoot).filePath(QStringLiteral("qml")));
    engine->addImportPath(QDir(repoRoot).filePath(QStringLiteral("qml/AtomSettings/skin")));

    UrlInterceptor interceptor(repoRoot);
    interceptor.enabled = !noSkin;
    engine->addUrlInterceptor(&interceptor);

    SkinTheme skinTheme(repoRoot, wideFont, noSkin);
    PickerBridge pickerBridge;

    SettingsHost::Options hostOpts;
    hostOpts.repoRoot = repoRoot;
    hostOpts.initialPage = !conformanceId.isEmpty() ? conformanceId : (posArgs.isEmpty() ? QString() : posArgs.first());
    hostOpts.initialGroup = parser.value(groupOpt);
    hostOpts.initialSearch = parser.value(searchOpt);
    hostOpts.grabMode = !grabPath.isEmpty();
    hostOpts.noSkin = noSkin;

    SettingsHost host(engine, &interceptor, &skinTheme, hostOpts);
    DisplayBackend displayBackend(&skinTheme);
    AtomBackend atomBackend(repoRoot, host.themeShotPath());

    QObject::connect(&displayBackend, &DisplayBackend::applied, &host, [&host]() {
        host.refreshValues(QStringLiteral("kcm_kscreen"));
    });
    QObject::connect(&atomBackend, &AtomBackend::applied, &host, [&host]() {
        host.refreshValues(QStringLiteral("atom_features"));
        host.refreshValues(QStringLiteral("atom_battery"));
        host.refreshValues(QStringLiteral("atom_pad"));
    });
    QObject::connect(&app, &QCoreApplication::aboutToQuit, &host, &SettingsHost::prepareQuit);

    // Ensure C++ owns all singletons
    QQmlEngine::setObjectOwnership(skinTheme.skinMap(), QQmlEngine::CppOwnership);
    QQmlEngine::setObjectOwnership(&pickerBridge, QQmlEngine::CppOwnership);
    QQmlEngine::setObjectOwnership(&host, QQmlEngine::CppOwnership);
    QQmlEngine::setObjectOwnership(&displayBackend, QQmlEngine::CppOwnership);
    QQmlEngine::setObjectOwnership(&atomBackend, QQmlEngine::CppOwnership);

    qmlRegisterSingletonInstance("AtomSkin", 1, 0, "Skin", skinTheme.skinMap());
    qmlRegisterSingletonInstance("AtomSkin", 1, 0, "PickerBridge", &pickerBridge);
    qmlRegisterSingletonInstance("AtomSettingsBackend", 1, 0, "Host", &host);
    qmlRegisterSingletonInstance("AtomSettingsBackend", 1, 0, "DisplayBackend", &displayBackend);
    qmlRegisterSingletonInstance("AtomSettingsBackend", 1, 0, "AtomBackend", &atomBackend);

    // Conformance test mode: load a single KCM into a bare host window, report clearly, optional grab
    if (!conformanceId.isEmpty()) {
        host.loadPage(conformanceId);
        const bool ok = (host.activeMainUi() != nullptr) && host.loadError().isEmpty();
        if (!ok) {
            std::fprintf(stdout, "LOAD_FAIL %s: %s\n",
                         qPrintable(conformanceId), qPrintable(host.loadError()));
            std::fflush(nullptr);
            _exit(1);
        }

        const QByteArray bareQml =
            "import QtQuick\n"
            "import AtomSettingsBackend 1.0\n"
            "Window {\n"
            "    id: win\n"
            "    visible: true\n"
            "    width: 1112\n"
            "    height: 760\n"
            "    color: \"transparent\"\n"
            "    title: Host.activePageId\n"
            "    Item { id: slot; anchors.fill: parent }\n"
            "    Component.onCompleted: {\n"
            "        const ui = Host.activeMainUi\n"
            "        if (ui) { ui.parent = slot; ui.anchors.fill = slot }\n"
            "    }\n"
            "}\n";

        QQmlComponent comp(engine.get());
        comp.setData(bareQml, QUrl(QStringLiteral("qrc:/atom-settings/ConformanceHost.qml")));
        QObject *obj = comp.create();
        QQuickWindow *win = qobject_cast<QQuickWindow *>(obj);
        if (!win) {
            for (const QQmlError &e : comp.errors()) {
                std::fprintf(stderr, "QML error: %s\n", qPrintable(e.toString()));
            }
            std::fprintf(stdout, "LOAD_FAIL %s: host window failed\n", qPrintable(conformanceId));
            std::fflush(nullptr);
            _exit(1);
        }
        if (reqW > 0 && reqH > 0) {
            win->resize(reqW, reqH);
        }

        const int waitMs = !grabPath.isEmpty() ? grabMs : 800;
        QTimer::singleShot(waitMs, &app, [win, grabPath, conformanceId, &host]() {
            if (!grabPath.isEmpty()) {
                const QImage img = win->grabWindow();
                QDir().mkpath(QFileInfo(grabPath).absolutePath());
                img.save(grabPath);
                std::fprintf(stdout, "GRAB %s %dx%d dpr %.2f\n",
                             qPrintable(grabPath), img.width(), img.height(), img.devicePixelRatio());
            }
            if (host.usedFallback()) {
                std::fprintf(stdout, "LOAD_OK %s FALLBACK\n", qPrintable(conformanceId));
            } else {
                std::fprintf(stdout, "LOAD_OK %s\n", qPrintable(conformanceId));
            }
            std::fflush(nullptr);
            _exit(0);
        });

        return app.exec();
    }

    // Normal full Atom Settings UI
    const QString mainQmlPath = QDir(repoRoot).filePath(QStringLiteral("qml/AtomSettings/Main.qml"));
    QQmlComponent component(engine.get(), QUrl::fromLocalFile(mainQmlPath));
    if (component.isError()) {
        for (const QQmlError &err : component.errors()) {
            std::fprintf(stderr, "%s\n", qPrintable(err.toString()));
        }
        return 1;
    }

    QObject *rootObj = component.create();
    if (!rootObj) {
        for (const QQmlError &err : component.errors()) {
            std::fprintf(stderr, "%s\n", qPrintable(err.toString()));
        }
        return 1;
    }

    QQuickWindow *win = qobject_cast<QQuickWindow *>(rootObj);
    if (win) {
        if (reqW > 0) {
            win->setWidth(reqW);
        }
        if (reqH > 0) {
            win->setHeight(reqH);
        }
        if (win->screen()) {
            host.setActiveScreenName(win->screen()->name());
        }
        QObject::connect(win, &QWindow::screenChanged, &host, [&host](QScreen *scr) {
            if (scr) {
                host.setActiveScreenName(scr->name());
            }
        });
    }

    if (!grabPath.isEmpty() && win) {
        QTimer::singleShot(grabMs, &app, [win, grabPath]() {
            const QImage img = win->grabWindow();
            QDir().mkpath(QFileInfo(grabPath).absolutePath());
            img.save(grabPath);
            std::fprintf(stdout, "GRAB %s %dx%d dpr %.2f\n",
                         qPrintable(grabPath), img.width(), img.height(), img.devicePixelRatio());
            std::fflush(nullptr);
            _exit(0);
        });
    }

    return app.exec();
}
