#include "enginebundle.h"

#include <QCoreApplication>
#include <QDir>
#include <QDirIterator>
#include <QFile>
#include <QFileInfo>
#include <QSaveFile>
#include <QSet>
#include <QStandardPaths>

namespace EngineBundle {

QString ensureExtracted(QString *error) {
    const QString overrideDir = qEnvironmentVariable("CODEAID_ENGINE_DIR");
    if (!overrideDir.isEmpty() && QFileInfo::exists(overrideDir + "/codeaid/__init__.py"))
        return overrideDir;

    QString baseCache = QStandardPaths::writableLocation(QStandardPaths::GenericCacheLocation);
    if (baseCache.isEmpty())
        baseCache = QDir::tempPath();

    const QString version = QCoreApplication::applicationVersion().isEmpty()
                              ? QStringLiteral("0.1.0")
                              : QCoreApplication::applicationVersion();
    const QString targetRoot = baseCache + "/codeaid/engine-" + version;

    QDirIterator it(QStringLiteral(":/engine"), QDir::Files, QDirIterator::Subdirectories);
    QSet<QString> expectedPaths;
    int extractedCount = 0;
    while (it.hasNext()) {
        const QString resPath = it.next();
        const QString relPath = resPath.mid(QStringLiteral(":/engine/").size());
        const QString destPath = QFileInfo(targetRoot + "/" + relPath).absoluteFilePath();
        expectedPaths.insert(destPath);

        QFile src(resPath);
        if (!src.open(QIODevice::ReadOnly)) {
            if (error)
                *error = QObject::tr("Failed to read embedded engine file: %1").arg(resPath);
            return {};
        }
        const QByteArray data = src.readAll();

        bool upToDate = false;
        QFile existing(destPath);
        if (existing.exists() && existing.size() == data.size() && existing.open(QIODevice::ReadOnly))
            upToDate = (existing.readAll() == data);

        if (!upToDate) {
            QDir().mkpath(QFileInfo(destPath).absolutePath());
            QSaveFile out(destPath);
            out.setDirectWriteFallback(false);
            if (!out.open(QIODevice::WriteOnly) || out.write(data) != data.size() || !out.commit()) {
                if (error)
                    *error = QObject::tr("Failed to extract engine file to cache: %1").arg(destPath);
                return {};
            }
        }
        ++extractedCount;
    }

    if (extractedCount == 0) {
        if (error)
            *error = QObject::tr("Embedded CodeAid Python engine resources are missing.");
        return {};
    }

    QDirIterator existingIt(targetRoot, QDir::Files, QDirIterator::Subdirectories);
    while (existingIt.hasNext()) {
        const QString filePath = QFileInfo(existingIt.next()).absoluteFilePath();
        if (!expectedPaths.contains(filePath))
            QFile::remove(filePath);
    }
    QDir(targetRoot + "/fixtures").removeRecursively();

    return targetRoot;
}

QString findPythonExecutable() {
    const QString overrideExe = qEnvironmentVariable("CODEAID_PYTHON");
    if (!overrideExe.isEmpty())
        return overrideExe;
    QString exe = QStandardPaths::findExecutable(QStringLiteral("python3"));
    if (exe.isEmpty())
        exe = QStandardPaths::findExecutable(QStringLiteral("python"));
    return exe;
}

} // namespace EngineBundle
