#include "portalfilepicker.h"

#include <QDBusConnection>
#include <QDBusInterface>
#include <QDBusMessage>
#include <QDBusPendingCall>
#include <QDBusPendingCallWatcher>
#include <QDBusPendingReply>
#include <QDir>
#include <QUrl>

namespace {

QByteArray encodePortalFolder(const QString &dir) {
    if (dir.isEmpty())
        return {};
    QByteArray utf8 = QDir::toNativeSeparators(dir).toUtf8();
    utf8.append('\0');
    return utf8;
}

} // namespace

PortalFilePicker::PortalFilePicker(QObject *parent) : FilePicker(parent) {
    m_timeout.setSingleShot(true);
    m_timeout.setInterval(120000);
    connect(&m_timeout, &QTimer::timeout, this, [this] {
        cleanupActive();
        emit failed(tr("File chooser timed out waiting for desktop portal."));
    });
}

PortalFilePicker::~PortalFilePicker() {
    cleanupActive();
}

void PortalFilePicker::pickFolder(const QString &title, const QString &startDir) {
    QVariantMap options;
    options.insert("directory", true);
    options.insert("modal", true);
    if (!startDir.isEmpty())
        options.insert("current_folder", encodePortalFolder(startDir));
    startRequest(Mode::PickFolder, "OpenFile", title, options);
}

void PortalFilePicker::saveFile(const QString &title, const QString &suggestedName, const QString &startDir) {
    QVariantMap options;
    options.insert("modal", true);
    if (!suggestedName.isEmpty())
        options.insert("current_name", suggestedName);
    if (!startDir.isEmpty())
        options.insert("current_folder", encodePortalFolder(startDir));
    startRequest(Mode::SaveFile, "SaveFile", title, options);
}

void PortalFilePicker::startRequest(Mode mode, const QString &method, const QString &title, const QVariantMap &options) {
    cleanupActive();

    QDBusConnection bus = QDBusConnection::sessionBus();
    if (!bus.isConnected()) {
        emit failed(tr("D-Bus session bus is not available for native file dialog."));
        return;
    }

    QString sender = bus.baseService();
    if (sender.startsWith(':'))
        sender.remove(0, 1);
    sender.replace('.', '_');

    const QString token = QString("codeaid_%1").arg(++m_counter);
    m_requestPath = QString("/org/freedesktop/portal/desktop/request/%1/%2").arg(sender, token);
    m_mode = mode;

    QVariantMap opts = options;
    opts.insert("handle_token", token);

    m_connected = bus.connect(
        "org.freedesktop.portal.Desktop",
        m_requestPath,
        "org.freedesktop.portal.Request",
        "Response",
        this,
        SLOT(onPortalResponse(uint,QVariantMap)));

    QDBusMessage msg = QDBusMessage::createMethodCall(
        "org.freedesktop.portal.Desktop",
        "/org/freedesktop/portal/desktop",
        "org.freedesktop.portal.FileChooser",
        method);
    msg << QString() << title << opts;

    QDBusPendingCall call = bus.asyncCall(msg, 10000);
    m_pendingCall = new QDBusPendingCallWatcher(call, this);
    connect(m_pendingCall, &QDBusPendingCallWatcher::finished, this, &PortalFilePicker::onCallFinished);
    m_timeout.start();
}

void PortalFilePicker::onCallFinished(QDBusPendingCallWatcher *watcher) {
    if (watcher != m_pendingCall) {
        watcher->deleteLater();
        return;
    }
    QDBusPendingReply<QDBusObjectPath> reply = *watcher;
    watcher->deleteLater();
    m_pendingCall = nullptr;

    if (reply.isError()) {
        cleanupActive();
        emit failed(tr("Desktop file portal error: %1").arg(reply.error().message()));
        return;
    }

    const QString actualPath = reply.value().path();
    if (!actualPath.isEmpty() && actualPath != m_requestPath) {
        QDBusConnection bus = QDBusConnection::sessionBus();
        if (m_connected)
            bus.disconnect("org.freedesktop.portal.Desktop", m_requestPath, "org.freedesktop.portal.Request",
                           "Response", this, SLOT(onPortalResponse(uint,QVariantMap)));
        m_requestPath = actualPath;
        m_connected = bus.connect(
            "org.freedesktop.portal.Desktop",
            m_requestPath,
            "org.freedesktop.portal.Request",
            "Response",
            this,
            SLOT(onPortalResponse(uint,QVariantMap)));
    }
}

void PortalFilePicker::onPortalResponse(uint response, const QVariantMap &results) {
    const Mode finishedMode = m_mode;
    cleanupActive();

    if (response != 0) {
        emit cancelled();
        return;
    }

    const QStringList uris = results.value("uris").toStringList();
    if (uris.isEmpty()) {
        emit cancelled();
        return;
    }

    const QString localPath = QUrl(uris.constFirst()).toLocalFile();
    if (localPath.isEmpty()) {
        emit failed(tr("Selected location is not a local filesystem path."));
        return;
    }

    if (finishedMode == Mode::PickFolder)
        emit folderPicked(localPath);
    else if (finishedMode == Mode::SaveFile)
        emit saveFilePicked(localPath);
}

void PortalFilePicker::cleanupActive() {
    m_timeout.stop();
    if (m_pendingCall) {
        m_pendingCall->deleteLater();
        m_pendingCall = nullptr;
    }
    if (m_connected && !m_requestPath.isEmpty()) {
        QDBusConnection::sessionBus().disconnect(
            "org.freedesktop.portal.Desktop",
            m_requestPath,
            "org.freedesktop.portal.Request",
            "Response",
            this,
            SLOT(onPortalResponse(uint,QVariantMap)));
    }
    m_connected = false;
    m_requestPath.clear();
    m_mode = Mode::None;
}
