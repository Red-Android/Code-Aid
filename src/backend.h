#pragma once

#include <QObject>
#include <QPointer>
#include <QProcess>
#include <QTimer>
#include <QVariantList>
#include <QVariantMap>

class FilePicker;
class QNetworkAccessManager;
class QNetworkReply;

class Backend : public QObject {
    Q_OBJECT

    Q_PROPERTY(QString folderPath READ folderPath WRITE setFolderPath NOTIFY configChanged)
    Q_PROPERTY(bool runTests READ runTests WRITE setRunTests NOTIFY configChanged)
    Q_PROPERTY(int topK READ topK WRITE setTopK NOTIFY configChanged)
    Q_PROPERTY(int tokenBudget READ tokenBudget WRITE setTokenBudget NOTIFY configChanged)

    Q_PROPERTY(bool analyzing READ analyzing NOTIFY analyzingChanged)
    Q_PROPERTY(bool hasReport READ hasReport NOTIFY reportChanged)
    Q_PROPERTY(QString statusError READ statusError NOTIFY statusChanged)
    Q_PROPERTY(QString statusNotice READ statusNotice NOTIFY statusChanged)

    Q_PROPERTY(QString analyzedRoot READ analyzedRoot NOTIFY reportChanged)
    Q_PROPERTY(int totalFiles READ totalFiles NOTIFY reportChanged)
    Q_PROPERTY(int skippedFiles READ skippedFiles NOTIFY reportChanged)
    Q_PROPERTY(int totalSegments READ totalSegments NOTIFY reportChanged)
    Q_PROPERTY(int totalFindings READ totalFindings NOTIFY reportChanged)
    Q_PROPERTY(int fullRepoTokens READ fullRepoTokens NOTIFY reportChanged)
    Q_PROPERTY(int packedTokens READ packedTokens NOTIFY reportChanged)
    Q_PROPERTY(int savedTokens READ savedTokens NOTIFY reportChanged)
    Q_PROPERTY(double reductionPct READ reductionPct NOTIFY reportChanged)

    Q_PROPERTY(bool testRan READ testRan NOTIFY reportChanged)
    Q_PROPERTY(bool testPassed READ testPassed NOTIFY reportChanged)
    Q_PROPERTY(bool testTimedOut READ testTimedOut NOTIFY reportChanged)
    Q_PROPERTY(double testDurationSeconds READ testDurationSeconds NOTIFY reportChanged)
    Q_PROPERTY(int testHitsCount READ testHitsCount NOTIFY reportChanged)
    Q_PROPERTY(QString testOutput READ testOutput NOTIFY reportChanged)

    Q_PROPERTY(QVariantList segments READ segments NOTIFY reportChanged)
    Q_PROPERTY(int selectedSegmentIndex READ selectedSegmentIndex WRITE setSelectedSegmentIndex NOTIFY selectionChanged)
    Q_PROPERTY(QVariantMap selectedSegment READ selectedSegment NOTIFY selectionChanged)

    Q_PROPERTY(int packedSegmentsCount READ packedSegmentsCount NOTIFY reportChanged)
    Q_PROPERTY(int dependencyStubsCount READ dependencyStubsCount NOTIFY reportChanged)
    Q_PROPERTY(QString dependencyStubsText READ dependencyStubsText NOTIFY reportChanged)
    Q_PROPERTY(QString surgicalPrompt READ surgicalPrompt NOTIFY reportChanged)

    Q_PROPERTY(QString nebiusBaseUrl READ nebiusBaseUrl WRITE setNebiusBaseUrl NOTIFY nebiusChanged)
    Q_PROPERTY(QString nebiusModel READ nebiusModel WRITE setNebiusModel NOTIFY nebiusChanged)
    Q_PROPERTY(QString nebiusApiKey READ nebiusApiKey WRITE setNebiusApiKey NOTIFY nebiusChanged)
    Q_PROPERTY(bool nebiusConfigured READ nebiusConfigured NOTIFY nebiusChanged)
    Q_PROPERTY(bool diagnosing READ diagnosing NOTIFY diagnosisChanged)
    Q_PROPERTY(bool diagnosisOk READ diagnosisOk NOTIFY diagnosisChanged)
    Q_PROPERTY(QString diagnosisMode READ diagnosisMode NOTIFY diagnosisChanged)
    Q_PROPERTY(QString diagnosisContent READ diagnosisContent NOTIFY diagnosisChanged)
    Q_PROPERTY(int diagnosisPromptTokens READ diagnosisPromptTokens NOTIFY diagnosisChanged)
    Q_PROPERTY(int diagnosisCompletionTokens READ diagnosisCompletionTokens NOTIFY diagnosisChanged)

public:
    explicit Backend(FilePicker *picker = nullptr, const QString &pythonExecutable = {},
                     const QString &engineDir = {}, QNetworkAccessManager *nam = nullptr,
                     QObject *parent = nullptr);
    ~Backend() override;

    QString folderPath() const { return m_folderPath; }
    void setFolderPath(const QString &path);

    bool runTests() const { return m_runTests; }
    void setRunTests(bool value);

    int topK() const { return m_topK; }
    void setTopK(int value);

    int tokenBudget() const { return m_tokenBudget; }
    void setTokenBudget(int value);

    bool analyzing() const { return m_analyzing; }
    bool hasReport() const { return m_hasReport; }
    QString statusError() const { return m_statusError; }
    QString statusNotice() const { return m_statusNotice; }

    QString analyzedRoot() const { return m_analyzedRoot; }
    int totalFiles() const { return m_totalFiles; }
    int skippedFiles() const { return m_skippedFiles; }
    int totalSegments() const { return m_totalSegments; }
    int totalFindings() const { return m_totalFindings; }
    int fullRepoTokens() const { return m_fullRepoTokens; }
    int packedTokens() const { return m_packedTokens; }
    int savedTokens() const { return m_savedTokens; }
    double reductionPct() const { return m_reductionPct; }

    bool testRan() const { return m_testRan; }
    bool testPassed() const { return m_testPassed; }
    bool testTimedOut() const { return m_testTimedOut; }
    double testDurationSeconds() const { return m_testDurationSeconds; }
    int testHitsCount() const { return m_testHitsCount; }
    QString testOutput() const { return m_testOutput; }

    QVariantList segments() const { return m_segments; }
    int selectedSegmentIndex() const { return m_selectedSegmentIndex; }
    void setSelectedSegmentIndex(int index);
    QVariantMap selectedSegment() const;

    int packedSegmentsCount() const { return m_packedSegmentsCount; }
    int dependencyStubsCount() const { return m_dependencyStubsCount; }
    QString dependencyStubsText() const { return m_dependencyStubsText; }
    QString surgicalPrompt() const { return m_surgicalPrompt; }

    QString nebiusBaseUrl() const { return m_nebiusBaseUrl; }
    void setNebiusBaseUrl(const QString &url);
    QString nebiusModel() const { return m_nebiusModel; }
    void setNebiusModel(const QString &model);
    QString nebiusApiKey() const { return m_nebiusApiKey; }
    void setNebiusApiKey(const QString &key);
    bool nebiusConfigured() const;

    bool diagnosing() const { return m_diagnosing; }
    bool diagnosisOk() const { return m_diagnosisOk; }
    QString diagnosisMode() const { return m_diagnosisMode; }
    QString diagnosisContent() const { return m_diagnosisContent; }
    int diagnosisPromptTokens() const { return m_diagnosisPromptTokens; }
    int diagnosisCompletionTokens() const { return m_diagnosisCompletionTokens; }

    Q_INVOKABLE void analyze();
    Q_INVOKABLE void browseFolder();
    Q_INVOKABLE void copyPrompt();
    Q_INVOKABLE void savePrompt();
    Q_INVOKABLE void runDiagnosis();
    Q_INVOKABLE void selectPreviousSegment();
    Q_INVOKABLE void selectNextSegment();
    Q_INVOKABLE void clearNotice();

    bool savePromptToPath(const QString &path);
    void loadEnvConfig();

signals:
    void configChanged();
    void analyzingChanged();
    void reportChanged();
    void selectionChanged();
    void statusChanged();
    void nebiusChanged();
    void diagnosisChanged();

private slots:
    void onProcessFinished(int exitCode, QProcess::ExitStatus exitStatus);
    void onProcessError(QProcess::ProcessError error);
    void onDiagnosisFinished();

private:
    void scheduleRepackAnalyze();
    void applyJsonReport(const QByteArray &jsonBytes);
    void setError(const QString &message);
    void setNotice(const QString &message);
    void readDotEnvFile(const QString &path);

    FilePicker *m_picker = nullptr;
    QNetworkAccessManager *m_nam = nullptr;
    QString m_pythonOverride;
    QString m_engineDirOverride;

    QString m_folderPath;
    bool m_runTests = false;
    int m_topK = 2;
    int m_tokenBudget = 900;

    QProcess m_process;
    QTimer m_processTimeout;
    QTimer m_repackDebounce;
    bool m_restartQueued = false;
    bool m_analyzing = false;
    bool m_hasReport = false;
    QString m_statusError;
    QString m_statusNotice;

    QString m_analyzedRoot;
    int m_totalFiles = 0;
    int m_skippedFiles = 0;
    int m_totalSegments = 0;
    int m_totalFindings = 0;
    int m_fullRepoTokens = 0;
    int m_packedTokens = 0;
    int m_savedTokens = 0;
    double m_reductionPct = 0.0;

    bool m_testRan = false;
    bool m_testPassed = false;
    bool m_testTimedOut = false;
    double m_testDurationSeconds = 0.0;
    int m_testHitsCount = 0;
    QString m_testOutput;

    QVariantList m_segments;
    int m_selectedSegmentIndex = -1;

    int m_packedSegmentsCount = 0;
    int m_dependencyStubsCount = 0;
    QString m_dependencyStubsText;
    QString m_surgicalPrompt;

    QString m_nebiusBaseUrl;
    QString m_nebiusModel;
    QString m_nebiusApiKey;
    bool m_nebiusEdited = false;

    QPointer<QNetworkReply> m_reply;
    QTimer m_networkTimeout;
    bool m_diagnosing = false;
    bool m_diagnosisOk = false;
    QString m_diagnosisMode = QStringLiteral("idle");
    QString m_diagnosisContent;
    int m_diagnosisPromptTokens = -1;
    int m_diagnosisCompletionTokens = -1;
};
