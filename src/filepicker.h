#pragma once

#include <QObject>
#include <QString>

// Abstract file/folder picker so tests can inject a fake without D-Bus portals.
class FilePicker : public QObject {
    Q_OBJECT

public:
    explicit FilePicker(QObject *parent = nullptr) : QObject(parent) {}
    ~FilePicker() override = default;

    virtual void pickFolder(const QString &title, const QString &startDir) = 0;
    virtual void saveFile(const QString &title, const QString &suggestedName, const QString &startDir) = 0;

signals:
    void folderPicked(const QString &path);
    void saveFilePicked(const QString &path);
    void cancelled();
    void failed(const QString &message);
};
