// codeaid — Zero-token AST segmentation, AI slop detection, and priority-ranked Python debugging.

#include <QCoreApplication>
#include <QDir>
#include <QFileInfo>
#include <QGuiApplication>
#include <QIcon>
#include <QKeySequence>
#include <QProcess>
#include <QProcessEnvironment>
#include <QQmlApplicationEngine>
#include <QQmlContext>
#include <QQuickStyle>
#include <QQuickWindow>
#include <QTimer>
#include <QUrl>
#include <iostream>

#include "backend.h"
#include "enginebundle.h"
#include "portalfilepicker.h"
#include "theme.h"
#include "translator.h"

namespace {

constexpr auto kVersion = "0.1.0";

bool isCliSubcommand(const QString &arg) {
    return arg == QLatin1String("scan") || arg == QLatin1String("pack")
        || arg == QLatin1String("demo") || arg == QLatin1String("diagnose")
        || arg == QLatin1String("gui-report");
}

int runHeadlessCli(int argc, char *argv[]) {
    QCoreApplication cliApp(argc, argv);
    cliApp.setApplicationName(QStringLiteral("codeaid"));
    cliApp.setApplicationVersion(QString::fromLatin1(kVersion));

    const QStringList rawArgs = cliApp.arguments().mid(1);
    if (rawArgs.contains(QStringLiteral("--version")) || rawArgs.contains(QStringLiteral("-v"))) {
        std::cout << "codeaid " << kVersion << '\n';
        return 0;
    }

    const QString pythonExe = EngineBundle::findPythonExecutable();
    if (pythonExe.isEmpty()) {
        std::cerr << "Error: python3 interpreter not found on PATH.\n";
        return 1;
    }

    QString engineError;
    const QString engineDir = EngineBundle::ensureExtracted(&engineError);
    if (engineDir.isEmpty()) {
        std::cerr << "Error: " << engineError.toStdString() << '\n';
        return 1;
    }

    QStringList pyArgs{QStringLiteral("-B"), QStringLiteral("-m"), QStringLiteral("codeaid")};
    pyArgs.append(rawArgs);

    QProcess proc;
    QProcessEnvironment env = QProcessEnvironment::systemEnvironment();
    env.insert(QStringLiteral("PYTHONPATH"), engineDir);
    env.insert(QStringLiteral("PYTHONDONTWRITEBYTECODE"), QStringLiteral("1"));
    proc.setProcessEnvironment(env);
    proc.setProcessChannelMode(QProcess::ForwardedChannels);
    proc.start(pythonExe, pyArgs);
    if (!proc.waitForStarted()) {
        std::cerr << "Error: failed to launch python3 engine.\n";
        return 1;
    }
    proc.waitForFinished(-1);
    return proc.exitStatus() == QProcess::NormalExit ? proc.exitCode() : 1;
}

} // namespace

int main(int argc, char *argv[]) {
    if (argc > 1) {
        const QString first = QString::fromLocal8Bit(argv[1]);
        if (first == QLatin1String("--help") || first == QLatin1String("-h")
            || first == QLatin1String("--version") || first == QLatin1String("-v")
            || isCliSubcommand(first)) {
            return runHeadlessCli(argc, argv);
        }
    }

    QGuiApplication app(argc, argv);
    app.setApplicationName(QStringLiteral("codeaid"));
    app.setApplicationVersion(QString::fromLatin1(kVersion));

    // Matches the window to codeaid.desktop, so the compositor (Wayland app_id)
    // and the launcher pick up the installed icon.
    app.setDesktopFileName(QStringLiteral("codeaid"));
    app.setWindowIcon(QIcon::fromTheme(QStringLiteral("codeaid"), QIcon(QStringLiteral(":/codeaid.svg"))));

    QQuickStyle::setStyle(QStringLiteral("Material"));

    Translator translator;
    app.installTranslator(&translator);

    Theme theme;
    PortalFilePicker picker;
    Backend backend(&picker);

    bool openInitialDir = false;
    if (argc > 1) {
        const QString candidate = QString::fromLocal8Bit(argv[1]);
        const QFileInfo info(candidate);
        if (info.exists() && info.isDir()) {
            backend.setFolderPath(info.absoluteFilePath());
            openInitialDir = true;
        }
    }

    QQmlApplicationEngine engine;
    QObject::connect(&translator, &Translator::changed, &engine, &QQmlEngine::retranslate);
    engine.rootContext()->setContextProperty(QStringLiteral("translator"), &translator);
    engine.rootContext()->setContextProperty(QStringLiteral("theme"), &theme);
    engine.rootContext()->setContextProperty(QStringLiteral("backend"), &backend);
    engine.load(QUrl(QStringLiteral("qrc:/Main.qml")));
    if (engine.rootObjects().isEmpty())
        return 1;

    if (openInitialDir)
        QTimer::singleShot(0, &backend, &Backend::analyze);

    if (const QString shot = qEnvironmentVariable("OMARCHY_LOOK_SCREENSHOT"); !shot.isEmpty()) {
        const QStringList size = qEnvironmentVariable("OMARCHY_LOOK_SIZE").split('x');
        if (auto *window = qobject_cast<QQuickWindow *>(engine.rootObjects().constFirst()); window && size.size() == 2)
            window->resize(size[0].toInt(), size[1].toInt());
        const QStringList keys = qEnvironmentVariable("OMARCHY_LOOK_KEYS").split(' ', Qt::SkipEmptyParts);
        for (int i = 0; i < keys.size(); ++i) {
            QTimer::singleShot(800 + i * 300, &app, [&engine, key = QKeySequence(keys[i])] {
                for (QObject *shortcut : engine.rootObjects().constFirst()->findChildren<QObject *>()) {
                    if (qstrcmp(shortcut->metaObject()->className(), "QQuickShortcut") == 0
                        && shortcut->property("enabled").toBool()
                        && QKeySequence(shortcut->property("sequence").toString()) == key) {
                        QMetaObject::invokeMethod(shortcut, "activated");
                        break;
                    }
                }
            });
        }
        const int delay = qEnvironmentVariableIsSet("OMARCHY_LOOK_DELAY_MS") ? qEnvironmentVariableIntValue("OMARCHY_LOOK_DELAY_MS") : 1500;
        QTimer::singleShot(800 + keys.size() * 300 + delay, &app, [&engine, shot] {
            if (auto *window = qobject_cast<QQuickWindow *>(engine.rootObjects().constFirst()))
                window->grabWindow().save(shot);
            QCoreApplication::quit();
        });
    }

    return app.exec();
}
