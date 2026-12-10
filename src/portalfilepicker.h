#pragma once

#include "filepicker.h"

#include <QDBusObjectPath>
#include <QPointer>
#include <QTimer>

class QDBusPendingCallWatcher;

// Native folder and save-file dialogs via org.freedesktop.portal.FileChooser.
class PortalFilePicker : public FilePicker {
    Q_OBJECT

public:
    explicit PortalFilePicker(QObject *parent = nullptr);
    ~PortalFilePicker() override;

    void pickFolder(const QString &title, const QString &startDir) override;
    void saveFile(const QString &title, const QString &suggestedName, const QString &startDir) override;

private slots:
    void onCallFinished(QDBusPendingCallWatcher *watcher);
    void onPortalResponse(uint response, const QVariantMap &results);

private:
    enum class Mode { None, PickFolder, SaveFile };

    void startRequest(Mode mode, const QString &method, const QString &title, const QVariantMap &options);
    void cleanupActive();

    Mode m_mode = Mode::None;
    QString m_requestPath;
    bool m_connected = false;
    QPointer<QDBusPendingCallWatcher> m_pendingCall;
    QTimer m_timeout;
    quint64 m_counter = 0;
};
