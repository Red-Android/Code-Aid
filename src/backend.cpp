#include "backend.h"

#include "enginebundle.h"
#include "filepicker.h"

#include <QClipboard>
#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QGuiApplication>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QNetworkAccessManager>
#include <QNetworkReply>
#include <QNetworkRequest>
#include <QProcessEnvironment>
#include <QSaveFile>
#include <QUrl>
#include <algorithm>

namespace {

constexpr auto kDefaultNebiusBaseUrl = "https://api.tokenfactory.nebius.com/v1";
constexpr auto kDefaultNebiusModel = "nvidia/NVIDIA-Nemotron-3-Super-120B-A12B";

QString stripMatchingQuotes(QString value) {
    value = value.trimmed();
    if (value.size() >= 2) {
        const QChar first = value.front();
        const QChar last = value.back();
        if ((first == '"' && last == '"') || (first == '\'' && last == '\''))
            return value.mid(1, value.size() - 2);
    }
    return value;
}

} // namespace

Backend::Backend(FilePicker *picker, const QString &pythonExecutable, const QString &engineDir,
                 QNetworkAccessManager *nam, QObject *parent)
    : QObject(parent),
      m_picker(picker),
      m_nam(nam ? nam : new QNetworkAccessManager(this)),
      m_pythonOverride(pythonExecutable),
      m_engineDirOverride(engineDir) {
    m_processTimeout.setSingleShot(true);
    m_processTimeout.setInterval(45000);
    connect(&m_processTimeout, &QTimer::timeout, this, [this] {
        if (m_process.state() != QProcess::NotRunning) {
            m_process.kill();
            setError(tr("Analysis timed out while scanning repository."));
        }
    });

    connect(&m_process, &QProcess::finished, this, &Backend::onProcessFinished);
    connect(&m_process, &QProcess::errorOccurred, this, &Backend::onProcessError);

    m_repackDebounce.setSingleShot(true);
    m_repackDebounce.setInterval(180);
    connect(&m_repackDebounce, &QTimer::timeout, this, &Backend::analyze);

    m_networkTimeout.setSingleShot(true);
    m_networkTimeout.setInterval(60000);
    connect(&m_networkTimeout, &QTimer::timeout, this, [this] {
        if (m_reply) {
            m_reply->abort();
        }
    });

    if (m_picker) {
        connect(m_picker, &FilePicker::folderPicked, this, [this](const QString &path) {
            setFolderPath(path);
            analyze();
        });
        connect(m_picker, &FilePicker::saveFilePicked, this, [this](const QString &path) {
            savePromptToPath(path);
        });
        connect(m_picker, &FilePicker::failed, this, [this](const QString &message) {
            setError(message);
        });
    }

    loadEnvConfig();
}

Backend::~Backend() {
    m_process.disconnect();
    if (m_process.state() != QProcess::NotRunning) {
        m_process.kill();
        m_process.waitForFinished(1000);
    }
    if (m_reply) {
        m_reply->disconnect();
        m_reply->abort();
        m_reply->deleteLater();
        m_reply = nullptr;
    }
}

void Backend::setFolderPath(const QString &path) {
    if (m_folderPath == path)
        return;
    m_folderPath = path;
    if (!m_nebiusEdited)
        loadEnvConfig();
    emit configChanged();
}

void Backend::setRunTests(bool value) {
    if (m_runTests == value)
        return;
    m_runTests = value;
    emit configChanged();
}

void Backend::setTopK(int value) {
    const int clamped = std::clamp(value, 1, 6);
    if (m_topK == clamped)
        return;
    m_topK = clamped;
    emit configChanged();
    if (m_hasReport)
        scheduleRepackAnalyze();
}

void Backend::setTokenBudget(int value) {
    const int clamped = std::clamp(value, 300, 3000);
    if (m_tokenBudget == clamped)
        return;
    m_tokenBudget = clamped;
    emit configChanged();
    if (m_hasReport)
        scheduleRepackAnalyze();
}

void Backend::setSelectedSegmentIndex(int index) {
    const int clamped = m_segments.isEmpty() ? -1 : std::clamp(index, 0, static_cast<int>(m_segments.size()) - 1);
    if (m_selectedSegmentIndex == clamped)
        return;
    m_selectedSegmentIndex = clamped;
    emit selectionChanged();
}

QVariantMap Backend::selectedSegment() const {
    if (m_selectedSegmentIndex >= 0 && m_selectedSegmentIndex < m_segments.size())
        return m_segments.at(m_selectedSegmentIndex).toMap();
    return {};
}

void Backend::setNebiusBaseUrl(const QString &url) {
    const QString trimmed = url.trimmed();
    if (m_nebiusBaseUrl == trimmed)
        return;
    m_nebiusBaseUrl = trimmed;
    m_nebiusEdited = true;
    emit nebiusChanged();
}

void Backend::setNebiusModel(const QString &model) {
    const QString trimmed = model.trimmed();
    if (m_nebiusModel == trimmed)
        return;
    m_nebiusModel = trimmed;
    m_nebiusEdited = true;
    emit nebiusChanged();
}

void Backend::setNebiusApiKey(const QString &key) {
    const QString trimmed = key.trimmed();
    if (m_nebiusApiKey == trimmed)
        return;
    m_nebiusApiKey = trimmed;
    m_nebiusEdited = true;
    emit nebiusChanged();
}

bool Backend::nebiusConfigured() const {
    return !m_nebiusApiKey.trimmed().isEmpty() && !m_nebiusModel.trimmed().isEmpty();
}

void Backend::scheduleRepackAnalyze() {
    m_repackDebounce.start();
}

void Backend::analyze() {
    m_repackDebounce.stop();
    if (!m_statusError.isEmpty() || !m_statusNotice.isEmpty()) {
        m_statusError.clear();
        m_statusNotice.clear();
        emit statusChanged();
    }

    const QString trimmed = m_folderPath.trimmed();
    QFileInfo info(trimmed);
    if (trimmed.isEmpty() || !info.exists() || !info.isDir()) {
        setError(tr("Folder not found: %1").arg(trimmed.isEmpty() ? tr("(empty path)") : trimmed));
        return;
    }

    if (m_process.state() != QProcess::NotRunning) {
        m_restartQueued = true;
        return;
    }

    const QString pythonExe = m_pythonOverride.isEmpty() ? EngineBundle::findPythonExecutable() : m_pythonOverride;
    if (pythonExe.isEmpty()) {
        setError(tr("Python 3 interpreter not found on PATH."));
        return;
    }

    QString engineError;
    const QString engineDir = !m_engineDirOverride.isEmpty() ? m_engineDirOverride
                                                             : EngineBundle::ensureExtracted(&engineError);
    if (engineDir.isEmpty()) {
        setError(engineError.isEmpty() ? tr("Failed to prepare CodeAid Python engine.") : engineError);
        return;
    }

    QStringList args{
        QStringLiteral("-B"),
        QStringLiteral("-m"),
        QStringLiteral("codeaid"),
        QStringLiteral("gui-report"),
        m_folderPath.trimmed(),
    };

    if (m_runTests)
        args << QStringLiteral("--run-tests");
    args << QStringLiteral("--top-k") << QString::number(m_topK);
    args << QStringLiteral("--budget") << QString::number(m_tokenBudget);

    QProcessEnvironment env = QProcessEnvironment::systemEnvironment();
    env.insert(QStringLiteral("PYTHONPATH"), engineDir);
    env.insert(QStringLiteral("PYTHONDONTWRITEBYTECODE"), QStringLiteral("1"));
    m_process.setProcessEnvironment(env);

    m_analyzing = true;
    emit analyzingChanged();

    m_processTimeout.start();
    m_process.start(pythonExe, args);
}

void Backend::onProcessFinished(int exitCode, QProcess::ExitStatus exitStatus) {
    m_processTimeout.stop();
    m_analyzing = false;
    emit analyzingChanged();

    const QByteArray stdoutBytes = m_process.readAllStandardOutput();
    const QByteArray stderrBytes = m_process.readAllStandardError();

    if (m_restartQueued) {
        m_restartQueued = false;
        analyze();
        return;
    }

    if (exitStatus != QProcess::NormalExit || exitCode != 0) {
        const QString err = QString::fromUtf8(stderrBytes).trimmed();
        setError(err.isEmpty() ? tr("Analysis failed with exit code %1.").arg(exitCode) : err);
        return;
    }

    applyJsonReport(stdoutBytes);
}

void Backend::onProcessError(QProcess::ProcessError error) {
    if (error == QProcess::FailedToStart) {
        m_processTimeout.stop();
        m_analyzing = false;
        emit analyzingChanged();
        setError(tr("Failed to start Python engine process."));
    }
}

void Backend::applyJsonReport(const QByteArray &jsonBytes) {
    QJsonParseError parseErr;
    const QJsonDocument doc = QJsonDocument::fromJson(jsonBytes, &parseErr);
    if (parseErr.error != QJsonParseError::NoError || !doc.isObject()) {
        setError(tr("Invalid analysis JSON output: %1").arg(parseErr.errorString()));
        return;
    }

    const QJsonObject root = doc.object();
    m_analyzedRoot = root.value(QStringLiteral("root_path")).toString();
    m_totalFiles = root.value(QStringLiteral("total_files")).toInt();
    m_skippedFiles = root.value(QStringLiteral("skipped_files")).toInt();
    m_totalSegments = root.value(QStringLiteral("total_segments")).toInt();
    m_totalFindings = root.value(QStringLiteral("total_findings")).toInt();

    const QJsonObject testObj = root.value(QStringLiteral("test_result")).toObject();
    m_testRan = testObj.value(QStringLiteral("ran")).toBool();
    m_testPassed = testObj.value(QStringLiteral("passed")).toBool();
    m_testTimedOut = testObj.value(QStringLiteral("timed_out")).toBool();
    m_testDurationSeconds = testObj.value(QStringLiteral("duration_seconds")).toDouble();
    m_testHitsCount = testObj.value(QStringLiteral("hits")).toArray().size();
    const QString out = testObj.value(QStringLiteral("stdout")).toString().trimmed();
    const QString err = testObj.value(QStringLiteral("stderr")).toString().trimmed();
    m_testOutput = out.isEmpty() ? err : (err.isEmpty() ? out : out + QStringLiteral("\n") + err);

    const QJsonObject packedObj = root.value(QStringLiteral("packed")).toObject();
    m_fullRepoTokens = packedObj.value(QStringLiteral("full_repo_tokens")).toInt();
    m_packedTokens = packedObj.value(QStringLiteral("packed_tokens")).toInt();
    m_savedTokens = packedObj.value(QStringLiteral("saved_tokens")).toInt();
    m_reductionPct = packedObj.value(QStringLiteral("reduction_pct")).toDouble();
    m_packedSegmentsCount = packedObj.value(QStringLiteral("selected_ids")).toArray().size();

    const QJsonArray stubsArray = packedObj.value(QStringLiteral("dependency_stubs")).toArray();
    m_dependencyStubsCount = stubsArray.size();
    QStringList stubLines;
    for (const QJsonValue &val : stubsArray) {
        const QJsonObject stub = val.toObject();
        stubLines << QStringLiteral("# %1 :: %2").arg(stub.value(QStringLiteral("rel_path")).toString(),
                                                      stub.value(QStringLiteral("id")).toString());
        stubLines << stub.value(QStringLiteral("signature")).toString();
    }
    m_dependencyStubsText = stubLines.join(QStringLiteral("\n"));
    m_surgicalPrompt = packedObj.value(QStringLiteral("prompt")).toString();

    const QString previousId = selectedSegment().value(QStringLiteral("id")).toString();
    QVariantList nextSegments;
    const QJsonArray segArray = root.value(QStringLiteral("segments")).toArray();
    int restoredIndex = 0;

    for (int i = 0; i < segArray.size(); ++i) {
        const QJsonObject seg = segArray.at(i).toObject();
        QVariantList findingsList;
        const QJsonArray fArray = seg.value(QStringLiteral("findings")).toArray();
        for (const QJsonValue &fVal : fArray) {
            const QJsonObject fObj = fVal.toObject();
            QVariantMap fMap;
            fMap.insert(QStringLiteral("code"), fObj.value(QStringLiteral("code")).toString());
            fMap.insert(QStringLiteral("category"), fObj.value(QStringLiteral("category")).toString());
            fMap.insert(QStringLiteral("severity"), fObj.value(QStringLiteral("severity")).toString());
            fMap.insert(QStringLiteral("line"), fObj.value(QStringLiteral("line")).toInt());
            fMap.insert(QStringLiteral("weight"), fObj.value(QStringLiteral("weight")).toInt());
            fMap.insert(QStringLiteral("message"), fObj.value(QStringLiteral("message")).toString());
            fMap.insert(QStringLiteral("suggestion"), fObj.value(QStringLiteral("suggestion")).toString());
            findingsList.append(fMap);
        }

        const QString segId = seg.value(QStringLiteral("id")).toString();
        if (!previousId.isEmpty() && segId == previousId)
            restoredIndex = i;

        QVariantMap segMap;
        segMap.insert(QStringLiteral("id"), segId);
        segMap.insert(QStringLiteral("relPath"), seg.value(QStringLiteral("rel_path")).toString());
        segMap.insert(QStringLiteral("name"), seg.value(QStringLiteral("name")).toString());
        segMap.insert(QStringLiteral("kind"), seg.value(QStringLiteral("kind")).toString());
        segMap.insert(QStringLiteral("startLine"), seg.value(QStringLiteral("start_line")).toInt());
        segMap.insert(QStringLiteral("endLine"), seg.value(QStringLiteral("end_line")).toInt());
        segMap.insert(QStringLiteral("lines"), seg.value(QStringLiteral("lines")).toString());
        segMap.insert(QStringLiteral("tier"), seg.value(QStringLiteral("tier")).toString());
        segMap.insert(QStringLiteral("priorityScore"), seg.value(QStringLiteral("priority_score")).toInt());
        segMap.insert(QStringLiteral("slopScore"), seg.value(QStringLiteral("slop_score")).toInt());
        segMap.insert(QStringLiteral("bugRiskScore"), seg.value(QStringLiteral("bug_risk_score")).toInt());
        segMap.insert(QStringLiteral("testBoost"), seg.value(QStringLiteral("test_boost")).toInt());
        segMap.insert(QStringLiteral("tokensEst"), seg.value(QStringLiteral("tokens_est")).toInt());
        segMap.insert(QStringLiteral("signature"), seg.value(QStringLiteral("signature")).toString());
        segMap.insert(QStringLiteral("code"), seg.value(QStringLiteral("code")).toString());
        segMap.insert(QStringLiteral("findings"), findingsList);
        segMap.insert(QStringLiteral("topFinding"),
                      findingsList.isEmpty()
                          ? tr("Clean")
                          : findingsList.constFirst().toMap().value(QStringLiteral("message")).toString());
        nextSegments.append(segMap);
    }

    m_segments = nextSegments;
    m_hasReport = true;
    m_selectedSegmentIndex = m_segments.isEmpty() ? -1 : restoredIndex;

    emit reportChanged();
    emit selectionChanged();
}

void Backend::browseFolder() {
    if (!m_picker) {
        setError(tr("Native folder picker is unavailable."));
        return;
    }
    const QString startDir = (!m_folderPath.isEmpty() && QDir(m_folderPath).exists()) ? m_folderPath : QDir::homePath();
    m_picker->pickFolder(tr("Select Python Repository Folder"), startDir);
}

void Backend::copyPrompt() {
    if (m_surgicalPrompt.isEmpty()) {
        setError(tr("No surgical prompt available yet. Run analysis first."));
        return;
    }
    if (auto *clipboard = QGuiApplication::clipboard()) {
        clipboard->setText(m_surgicalPrompt);
        setNotice(tr("Surgical prompt copied to clipboard."));
    }
}

void Backend::savePrompt() {
    if (m_surgicalPrompt.isEmpty()) {
        setError(tr("No surgical prompt available yet. Run analysis first."));
        return;
    }
    if (!m_picker) {
        setError(tr("Native file saver is unavailable."));
        return;
    }
    const QString startDir = (!m_folderPath.isEmpty() && QDir(m_folderPath).exists()) ? m_folderPath : QDir::homePath();
    m_picker->saveFile(tr("Save Surgical Prompt"), QStringLiteral("codeaid-surgical-prompt.md"), startDir);
}

bool Backend::savePromptToPath(const QString &path) {
    if (path.isEmpty())
        return false;

    QSaveFile file(path);
    file.setDirectWriteFallback(false);
    if (!file.open(QIODevice::WriteOnly)) {
        setError(tr("Could not save prompt to %1: %2").arg(path, file.errorString()));
        return false;
    }
    const QByteArray utf8 = m_surgicalPrompt.toUtf8();
    if (file.write(utf8) != utf8.size() || !file.commit()) {
        setError(tr("Failed writing prompt to %1: %2").arg(path, file.errorString()));
        return false;
    }
    setNotice(tr("Saved surgical prompt to %1").arg(path));
    return true;
}

void Backend::runDiagnosis() {
    if (!m_hasReport || m_surgicalPrompt.isEmpty()) {
        setError(tr("Run analysis first to build a surgical prompt."));
        return;
    }
    if (!nebiusConfigured()) {
        m_diagnosisOk = false;
        m_diagnosisMode = QStringLiteral("offline");
        m_diagnosisPromptTokens = -1;
        m_diagnosisCompletionTokens = -1;
        m_diagnosisContent = tr(
            "Nebius API key is not configured yet. CodeAid already completed local AST "
            "segmentation, slop scoring, and packed a surgical prompt (%1 tokens, saving %2% vs full repo). "
            "Copy or export the surgical prompt to use any model now, or set NEBIUS_API_KEY later.")
                                 .arg(m_packedTokens)
                                 .arg(QString::number(m_reductionPct, 'f', 1));
        emit diagnosisChanged();
        return;
    }

    if (m_reply) {
        m_reply->disconnect();
        m_reply->abort();
        m_reply->deleteLater();
        m_reply = nullptr;
    }

    QString base = m_nebiusBaseUrl.trimmed();
    if (base.isEmpty())
        base = QString::fromLatin1(kDefaultNebiusBaseUrl);
    while (base.endsWith('/'))
        base.chop(1);
    const QUrl endpoint(base + QStringLiteral("/chat/completions"));
    if (!endpoint.isValid()) {
        m_diagnosisOk = false;
        m_diagnosisMode = QStringLiteral("error");
        m_diagnosisContent = tr("Invalid Nebius base URL: %1").arg(m_nebiusBaseUrl);
        emit diagnosisChanged();
        return;
    }

    QJsonObject sysMsg;
    sysMsg.insert(QStringLiteral("role"), QStringLiteral("system"));
    sysMsg.insert(QStringLiteral("content"),
                  QStringLiteral("You are a surgical Python debugger. Fix root bugs and strip AI slop "
                                 "only in the provided priority segments. Output concise explanation + unified diff."));

    QJsonObject userMsg;
    userMsg.insert(QStringLiteral("role"), QStringLiteral("user"));
    userMsg.insert(QStringLiteral("content"), m_surgicalPrompt);

    QJsonObject payload;
    payload.insert(QStringLiteral("model"), m_nebiusModel.trimmed());
    payload.insert(QStringLiteral("temperature"), 0.1);
    payload.insert(QStringLiteral("messages"), QJsonArray{sysMsg, userMsg});

    QNetworkRequest req(endpoint);
    req.setHeader(QNetworkRequest::ContentTypeHeader, QStringLiteral("application/json"));
    req.setRawHeader("Authorization", QByteArray("Bearer ") + m_nebiusApiKey.trimmed().toUtf8());

    m_diagnosing = true;
    m_diagnosisMode = QStringLiteral("pending");
    emit diagnosisChanged();

    m_reply = m_nam->post(req, QJsonDocument(payload).toJson(QJsonDocument::Compact));
    connect(m_reply, &QNetworkReply::finished, this, &Backend::onDiagnosisFinished);
    m_networkTimeout.start();
}

void Backend::onDiagnosisFinished() {
    m_networkTimeout.stop();
    m_diagnosing = false;
    if (!m_reply) {
        emit diagnosisChanged();
        return;
    }

    QNetworkReply *reply = m_reply;
    m_reply = nullptr;
    const QByteArray body = reply->readAll();
    const int httpStatus = reply->attribute(QNetworkRequest::HttpStatusCodeAttribute).toInt();
    const QNetworkReply::NetworkError netErr = reply->error();
    const QString errStr = reply->errorString();
    reply->deleteLater();

    if (netErr != QNetworkReply::NoError || httpStatus >= 400) {
        m_diagnosisOk = false;
        m_diagnosisMode = QStringLiteral("error");
        m_diagnosisPromptTokens = -1;
        m_diagnosisCompletionTokens = -1;
        const QString snippet = QString::fromUtf8(body).trimmed().left(400);
        m_diagnosisContent = snippet.isEmpty()
                                 ? tr("Nebius request failed: %1").arg(errStr)
                                 : tr("Nebius request failed (HTTP %1): %2").arg(httpStatus).arg(snippet);
        emit diagnosisChanged();
        return;
    }

    QJsonParseError jsonErr;
    const QJsonDocument doc = QJsonDocument::fromJson(body, &jsonErr);
    if (jsonErr.error != QJsonParseError::NoError || !doc.isObject()) {
        m_diagnosisOk = false;
        m_diagnosisMode = QStringLiteral("error");
        m_diagnosisContent = tr("Invalid response from Nebius endpoint: %1").arg(jsonErr.errorString());
        emit diagnosisChanged();
        return;
    }

    const QJsonObject obj = doc.object();
    const QJsonArray choices = obj.value(QStringLiteral("choices")).toArray();
    const QString content = choices.isEmpty()
                                ? QString()
                                : choices.at(0).toObject().value(QStringLiteral("message")).toObject().value(QStringLiteral("content")).toString();
    const QJsonObject usage = obj.value(QStringLiteral("usage")).toObject();
    m_diagnosisPromptTokens = usage.contains(QStringLiteral("prompt_tokens"))
                                  ? usage.value(QStringLiteral("prompt_tokens")).toInt(-1)
                                  : -1;
    m_diagnosisCompletionTokens = usage.contains(QStringLiteral("completion_tokens"))
                                      ? usage.value(QStringLiteral("completion_tokens")).toInt(-1)
                                      : -1;
    m_diagnosisOk = true;
    m_diagnosisMode = QStringLiteral("nebius");
    m_diagnosisContent = content;
    emit diagnosisChanged();
}

void Backend::selectPreviousSegment() {
    if (m_segments.isEmpty())
        return;
    setSelectedSegmentIndex(std::max(0, m_selectedSegmentIndex - 1));
}

void Backend::selectNextSegment() {
    if (m_segments.isEmpty())
        return;
    setSelectedSegmentIndex(std::min(static_cast<int>(m_segments.size()) - 1, m_selectedSegmentIndex + 1));
}

void Backend::clearNotice() {
    if (m_statusError.isEmpty() && m_statusNotice.isEmpty())
        return;
    m_statusError.clear();
    m_statusNotice.clear();
    emit statusChanged();
}

void Backend::setError(const QString &message) {
    m_statusError = message;
    m_statusNotice.clear();
    emit statusChanged();
}

void Backend::setNotice(const QString &message) {
    m_statusError.clear();
    m_statusNotice = message;
    emit statusChanged();
}

void Backend::readDotEnvFile(const QString &path) {
    QFile file(path);
    if (!file.open(QIODevice::ReadOnly))
        return;
    while (!file.atEnd()) {
        const QString line = QString::fromUtf8(file.readLine()).trimmed();
        if (line.isEmpty() || line.startsWith('#'))
            continue;
        const qsizetype eq = line.indexOf('=');
        if (eq <= 0)
            continue;
        const QString key = line.left(eq).trimmed();
        const QString val = stripMatchingQuotes(line.mid(eq + 1));
        if (key == QLatin1String("NEBIUS_API_KEY") && !val.isEmpty())
            m_nebiusApiKey = val;
        else if (key == QLatin1String("NEBIUS_BASE_URL") && !val.isEmpty())
            m_nebiusBaseUrl = val;
        else if (key == QLatin1String("NEBIUS_MODEL") && !val.isEmpty())
            m_nebiusModel = val;
    }
}

void Backend::loadEnvConfig() {
    m_nebiusBaseUrl = QString::fromLatin1(kDefaultNebiusBaseUrl);
    m_nebiusModel = QString::fromLatin1(kDefaultNebiusModel);
    m_nebiusApiKey.clear();

    readDotEnvFile(QDir::homePath() + QStringLiteral("/.config/codeaid/.env"));
    readDotEnvFile(QDir::currentPath() + QStringLiteral("/.env"));
    if (!m_folderPath.isEmpty())
        readDotEnvFile(m_folderPath + QStringLiteral("/.env"));

    if (const QString envKey = qEnvironmentVariable("NEBIUS_API_KEY").trimmed(); !envKey.isEmpty())
        m_nebiusApiKey = envKey;
    if (const QString envUrl = qEnvironmentVariable("NEBIUS_BASE_URL").trimmed(); !envUrl.isEmpty())
        m_nebiusBaseUrl = envUrl;
    if (const QString envModel = qEnvironmentVariable("NEBIUS_MODEL").trimmed(); !envModel.isEmpty())
        m_nebiusModel = envModel;

    emit nebiusChanged();
}
