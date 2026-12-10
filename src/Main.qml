import QtQuick
import QtQuick.Controls
import QtQuick.Controls.Material
import QtQuick.Layouts

ApplicationWindow {
    id: win
    width: 1140
    height: 760
    minimumWidth: 760
    minimumHeight: 540
    visible: true
    title: "CodeAid"
    color: theme.background

    Material.theme: theme.light ? Material.Light : Material.Dark
    Material.accent: theme.accent
    Material.background: theme.background
    Material.foreground: theme.foreground

    readonly property bool rightToLeft: Qt.application.layoutDirection === Qt.RightToLeft
    // 0 = Priority Queue, 1 = Segment Inspector, 2 = Surgical Prompt, 3 = Nebius AI
    property int mode: 0
    property bool showTestOutput: false
    property bool showStubs: false

    readonly property bool typing: pathField.activeFocus || apiKeyField.activeFocus
                                   || baseUrlField.activeFocus || modelField.activeFocus
                                   || help.opened

    function tierColor(tier) {
        if (tier === "P0")
            return theme.colors.red || "#f7768e"
        if (tier === "P1")
            return theme.colors.orange || "#ff9e64"
        if (tier === "P2")
            return theme.colors.blue || "#7aa2f7"
        return theme.colors.muted || "#5c5c66"
    }

    function cardSurface() {
        return theme.light
               ? Qt.darker(theme.background, 1.04)
               : Qt.lighter(theme.background, 1.25)
    }

    function codeSurface() {
        return theme.light
               ? Qt.darker(theme.background, 1.06)
               : Qt.darker(theme.background, 1.35)
    }

    Shortcut { sequence: "?"; enabled: !win.typing || help.opened; onActivated: help.opened ? help.close() : help.open() }
    Shortcut { sequence: "F1"; onActivated: help.opened ? help.close() : help.open() }
    Shortcut { sequence: "Ctrl+?"; onActivated: help.opened ? help.close() : help.open() }
    Shortcut { sequence: "Q"; enabled: !win.typing; onActivated: Qt.quit() }
    Shortcut { sequence: "Ctrl+Q"; onActivated: Qt.quit() }
    Shortcut { sequence: "Space"; enabled: !win.typing; onActivated: backend.analyze() }
    Shortcut { sequence: "1"; enabled: !win.typing; onActivated: win.mode = 0 }
    Shortcut { sequence: "2"; enabled: !win.typing; onActivated: win.mode = 1 }
    Shortcut { sequence: "3"; enabled: !win.typing; onActivated: win.mode = 2 }
    Shortcut { sequence: "4"; enabled: !win.typing; onActivated: win.mode = 3 }
    Shortcut { sequence: "Up"; enabled: !win.typing && backend.segments.length > 0; onActivated: backend.selectPreviousSegment() }
    Shortcut { sequence: "Down"; enabled: !win.typing && backend.segments.length > 0; onActivated: backend.selectNextSegment() }
    Shortcut { sequence: "Return"; enabled: !win.typing && win.mode === 0 && backend.segments.length > 0; onActivated: win.mode = 1 }
    Shortcut { sequence: "C"; enabled: !win.typing; onActivated: backend.copyPrompt() }
    Shortcut { sequence: "S"; enabled: !win.typing; onActivated: backend.savePrompt() }
    Shortcut { sequence: "B"; enabled: !win.typing; onActivated: backend.browseFolder() }

    Item {
        anchors.fill: parent
        LayoutMirroring.enabled: win.rightToLeft
        LayoutMirroring.childrenInherit: true

        RowLayout {
            anchors.fill: parent
            spacing: 0

            // Left control sidebar
            Rectangle {
                Layout.preferredWidth: 276
                Layout.fillHeight: true
                color: win.cardSurface()

                ColumnLayout {
                    anchors.fill: parent
                    anchors.margins: 18
                    spacing: 14

                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 2

                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 10

                            Rectangle {
                                Layout.preferredWidth: 28
                                Layout.preferredHeight: 28
                                radius: Math.min(6, Math.max(4, theme.radius))
                                color: theme.accent

                                Label {
                                    anchors.centerIn: parent
                                    text: "</>"
                                    font.bold: true
                                    font.pixelSize: 11
                                    color: theme.accentForeground
                                }
                            }

                            Label {
                                Layout.fillWidth: true
                                text: "CodeAid"
                                font.pixelSize: 20
                                font.bold: true
                            }
                        }

                        Label {
                            Layout.fillWidth: true
                            text: qsTr("Zero-token AST & slop triage")
                            font.pixelSize: 12
                            color: theme.colors.muted || theme.foreground
                            wrapMode: Text.Wrap
                        }
                    }

                    Rectangle {
                        Layout.fillWidth: true
                        Layout.preferredHeight: 1
                        color: theme.colors.selection
                    }

                    Label {
                        Layout.fillWidth: true
                        text: qsTr("Scan Target")
                        font.pixelSize: 12
                        font.bold: true
                        color: theme.colors.muted || theme.foreground
                    }

                    TextField {
                        id: pathField
                        objectName: "pathField"
                        Layout.fillWidth: true
                        text: backend.folderPath
                        placeholderText: qsTr("Python repository path")
                        Material.roundedScale: theme.radius
                        onTextEdited: backend.folderPath = text
                        onAccepted: backend.analyze()
                    }

                    Button {
                        id: browseButton
                        objectName: "browseButton"
                        Layout.fillWidth: true
                        text: qsTr("Browse Folder...")
                        focusPolicy: Qt.NoFocus
                        Material.roundedScale: theme.radius
                        onClicked: backend.browseFolder()
                        background: Rectangle {
                            implicitHeight: 36
                            radius: Math.min(4, theme.radius)
                            color: win.codeSurface()
                            border.color: theme.colors.selection
                            opacity: browseButton.down ? 0.85 : 1.0
                        }
                        contentItem: Label {
                            text: browseButton.text
                            color: theme.foreground
                            horizontalAlignment: Text.AlignHCenter
                            verticalAlignment: Text.AlignVCenter
                        }
                    }

                    CheckBox {
                        objectName: "runTestsCheck"
                        Layout.fillWidth: true
                        text: qsTr("Run tests (isolated copy)")
                        checked: backend.runTests
                        focusPolicy: Qt.NoFocus
                        onClicked: backend.runTests = checked
                    }

                    Rectangle {
                        Layout.fillWidth: true
                        Layout.preferredHeight: 1
                        color: theme.colors.selection
                    }

                    Label {
                        Layout.fillWidth: true
                        text: qsTr("Surgical Budget")
                        font.pixelSize: 12
                        font.bold: true
                        color: theme.colors.muted || theme.foreground
                    }

                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 2

                        RowLayout {
                            Layout.fillWidth: true
                            Label {
                                Layout.fillWidth: true
                                text: qsTr("Max priority segments")
                                font.pixelSize: 12
                            }
                            Label {
                                text: backend.topK.toString()
                                font.pixelSize: 12
                                font.bold: true
                                color: theme.accent
                            }
                        }

                        Slider {
                            Layout.fillWidth: true
                            from: 1
                            to: 6
                            stepSize: 1
                            value: backend.topK
                            focusPolicy: Qt.NoFocus
                            onMoved: backend.topK = Math.round(value)
                        }
                    }

                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 2

                        RowLayout {
                            Layout.fillWidth: true
                            Label {
                                Layout.fillWidth: true
                                text: qsTr("Token budget")
                                font.pixelSize: 12
                            }
                            Label {
                                text: backend.tokenBudget.toLocaleString(Qt.locale(), 'f', 0)
                                font.pixelSize: 12
                                font.bold: true
                                color: theme.accent
                            }
                        }

                        Slider {
                            Layout.fillWidth: true
                            from: 300
                            to: 3000
                            stepSize: 100
                            value: backend.tokenBudget
                            focusPolicy: Qt.NoFocus
                            onMoved: backend.tokenBudget = Math.round(value)
                        }
                    }

                    Button {
                        id: analyzeButton
                        objectName: "analyzeButton"
                        Layout.fillWidth: true
                        text: backend.analyzing ? qsTr("Analyzing...") : qsTr("Analyze & Rank")
                        enabled: !backend.analyzing
                        highlighted: true
                        focusPolicy: Qt.NoFocus
                        Material.roundedScale: theme.radius
                        onClicked: backend.analyze()
                        background: Rectangle {
                            implicitHeight: 40
                            radius: Math.min(4, theme.radius)
                            color: analyzeButton.enabled ? theme.accent : theme.colors.selection
                            opacity: analyzeButton.down ? 0.85 : 1.0
                        }
                        contentItem: Label {
                            text: analyzeButton.text
                            font.bold: true
                            color: analyzeButton.enabled ? theme.accentForeground : theme.foreground
                            horizontalAlignment: Text.AlignHCenter
                            verticalAlignment: Text.AlignVCenter
                        }
                    }

                    Item { Layout.fillHeight: true }

                    Label {
                        Layout.fillWidth: true
                        text: backend.analyzedRoot !== ""
                              ? qsTr("Root: %1").arg(backend.analyzedRoot)
                              : qsTr("Ready (0 LLM tokens)")
                        font.pixelSize: 11
                        color: theme.colors.muted || theme.foreground
                        elide: Text.ElideMiddle
                    }

                    Label {
                        Layout.fillWidth: true
                        text: qsTr("? Shortcuts · Q Quit")
                        font.pixelSize: 11
                        color: theme.colors.muted || theme.foreground
                    }
                }
            }

            Rectangle {
                Layout.preferredWidth: 1
                Layout.fillHeight: true
                color: theme.colors.selection
            }

            // Right main workspace
            ColumnLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                spacing: 0

                // Top status & metrics header
                ColumnLayout {
                    Layout.fillWidth: true
                    Layout.margins: 18
                    spacing: 12

                    // Error or notice banner
                    Rectangle {
                        Layout.fillWidth: true
                        Layout.preferredHeight: statusLabel.implicitHeight + 16
                        visible: backend.statusError !== "" || backend.statusNotice !== ""
                        radius: Math.min(4, theme.radius)
                        color: backend.statusError !== ""
                               ? Qt.rgba(0.96, 0.46, 0.56, 0.16)
                               : Qt.rgba(0.62, 0.81, 0.42, 0.16)
                        border.color: backend.statusError !== ""
                                      ? (theme.colors.red || "#f7768e")
                                      : (theme.colors.green || "#9ece6a")

                        RowLayout {
                            anchors.fill: parent
                            anchors.leftMargin: 12
                            anchors.rightMargin: 12
                            spacing: 8

                            Label {
                                id: statusLabel
                                Layout.fillWidth: true
                                text: backend.statusError !== "" ? backend.statusError : backend.statusNotice
                                wrapMode: Text.Wrap
                                font.pixelSize: 12
                            }

                            ToolButton {
                                text: "×"
                                focusPolicy: Qt.NoFocus
                                onClicked: backend.clearNotice()
                            }
                        }
                    }

                    // 5 Metric Cards
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 10

                        Repeater {
                            model: [
                                {
                                    label: qsTr("Segments"),
                                    value: backend.hasReport ? backend.totalSegments.toLocaleString(Qt.locale(), 'f', 0) : "—",
                                    accented: false
                                },
                                {
                                    label: qsTr("Findings"),
                                    value: backend.hasReport ? backend.totalFindings.toLocaleString(Qt.locale(), 'f', 0) : "—",
                                    accented: false
                                },
                                {
                                    label: qsTr("Full Repo"),
                                    value: backend.hasReport ? qsTr("~%1 tok").arg(backend.fullRepoTokens.toLocaleString(Qt.locale(), 'f', 0)) : "—",
                                    accented: false
                                },
                                {
                                    label: qsTr("Surgical Pack"),
                                    value: backend.hasReport ? qsTr("~%1 tok").arg(backend.packedTokens.toLocaleString(Qt.locale(), 'f', 0)) : "—",
                                    accented: false
                                },
                                {
                                    label: qsTr("Tokens Saved"),
                                    value: backend.hasReport ? qsTr("%1%").arg(backend.reductionPct.toLocaleString(Qt.locale(), 'f', 1)) : "—",
                                    accented: true
                                }
                            ]
                            delegate: Rectangle {
                                required property var modelData
                                Layout.fillWidth: true
                                Layout.preferredHeight: 64
                                radius: Math.min(4, theme.radius)
                                color: win.cardSurface()
                                border.color: modelData.accented ? theme.accent : theme.colors.selection

                                ColumnLayout {
                                    anchors.fill: parent
                                    anchors.margins: 10
                                    spacing: 2

                                    Label {
                                        Layout.fillWidth: true
                                        text: modelData.label
                                        font.pixelSize: 11
                                        color: theme.colors.muted || theme.foreground
                                        elide: Text.ElideRight
                                    }

                                    Label {
                                        Layout.fillWidth: true
                                        text: modelData.value
                                        font.pixelSize: 18
                                        font.bold: true
                                        color: modelData.accented ? theme.accent : theme.foreground
                                        elide: Text.ElideRight
                                    }
                                }
                            }
                        }
                    }

                    // Mode tabs
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 8

                        Repeater {
                            model: [
                                { idx: 0, label: qsTr("1 · Priority Queue") },
                                { idx: 1, label: qsTr("2 · Segment Inspector") },
                                { idx: 2, label: qsTr("3 · Surgical Prompt") },
                                { idx: 3, label: qsTr("4 · Nebius AI") }
                            ]
                            delegate: Button {
                                id: tabButton
                                required property var modelData
                                readonly property bool active: win.mode === modelData.idx
                                text: modelData.label
                                highlighted: active
                                focusPolicy: Qt.NoFocus
                                Material.roundedScale: theme.radius
                                onClicked: win.mode = modelData.idx
                                background: Rectangle {
                                    implicitHeight: 36
                                    radius: Math.min(4, theme.radius)
                                    color: tabButton.active ? theme.accent : win.cardSurface()
                                    border.color: tabButton.active ? theme.accent : theme.colors.selection
                                }
                                contentItem: Label {
                                    text: modelData.label
                                    font.bold: tabButton.active
                                    color: tabButton.active ? theme.accentForeground : theme.foreground
                                    horizontalAlignment: Text.AlignHCenter
                                    verticalAlignment: Text.AlignVCenter
                                    leftPadding: 10
                                    rightPadding: 10
                                }
                            }
                        }

                        Item { Layout.fillWidth: true }
                    }
                }

                Rectangle {
                    Layout.fillWidth: true
                    Layout.preferredHeight: 1
                    color: theme.colors.selection
                }

                StackLayout {
                    id: mainStack
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    currentIndex: win.mode

                    // Mode 0: Priority Queue
                    Item {
                        ColumnLayout {
                            anchors.fill: parent
                            anchors.margins: 18
                            spacing: 12

                            // Test status strip
                            Rectangle {
                                Layout.fillWidth: true
                                Layout.preferredHeight: testCol.implicitHeight + 16
                                visible: backend.hasReport && backend.testRan
                                radius: Math.min(4, theme.radius)
                                color: win.cardSurface()
                                border.color: backend.testTimedOut || !backend.testPassed
                                              ? (theme.colors.orange || "#ff9e64")
                                              : (theme.colors.green || "#9ece6a")

                                ColumnLayout {
                                    id: testCol
                                    anchors.fill: parent
                                    anchors.margins: 10
                                    spacing: 8

                                    RowLayout {
                                        Layout.fillWidth: true
                                        spacing: 10

                                        Label {
                                            Layout.fillWidth: true
                                            wrapMode: Text.Wrap
                                            text: backend.testTimedOut
                                                  ? qsTr("Tests timed out after %1s.").arg(backend.testDurationSeconds.toLocaleString(Qt.locale(), 'f', 1))
                                                  : backend.testPassed
                                                    ? qsTr("Isolated test run passed in %1s.").arg(backend.testDurationSeconds.toLocaleString(Qt.locale(), 'f', 2))
                                                    : qsTr("Tests failed (%1 traceback hit(s) boosted failing segments to P0).").arg(backend.testHitsCount)
                                            font.bold: true
                                        }

                                        Button {
                                            visible: backend.testOutput !== ""
                                            text: win.showTestOutput ? qsTr("Hide output") : qsTr("View output")
                                            focusPolicy: Qt.NoFocus
                                            Material.roundedScale: theme.radius
                                            onClicked: win.showTestOutput = !win.showTestOutput
                                        }
                                    }

                                    ScrollView {
                                        id: testOutputScroll
                                        Layout.fillWidth: true
                                        Layout.preferredHeight: 140
                                        visible: win.showTestOutput && backend.testOutput !== ""
                                        clip: true

                                        background: Rectangle {
                                            color: win.codeSurface()
                                            radius: Math.min(4, theme.radius)
                                        }

                                        TextArea {
                                            width: testOutputScroll.availableWidth
                                            readOnly: true
                                            selectByMouse: true
                                            wrapMode: TextEdit.Wrap
                                            text: backend.testOutput
                                            font.family: "monospace"
                                            font.pixelSize: 12
                                            color: theme.foreground
                                            background: Item {}
                                        }
                                    }
                                }
                            }

                            // Column headers
                            RowLayout {
                                Layout.fillWidth: true
                                Layout.leftMargin: 12
                                Layout.rightMargin: 12
                                spacing: 10
                                visible: backend.segments.length > 0

                                Label { Layout.preferredWidth: 48; text: qsTr("TIER"); font.pixelSize: 11; font.bold: true; color: theme.colors.muted || theme.foreground }
                                Label { Layout.preferredWidth: 44; text: qsTr("PRI"); font.pixelSize: 11; font.bold: true; color: theme.colors.muted || theme.foreground }
                                Label { Layout.preferredWidth: 44; text: qsTr("SLOP"); font.pixelSize: 11; font.bold: true; color: theme.colors.muted || theme.foreground }
                                Label { Layout.preferredWidth: 44; text: qsTr("RISK"); font.pixelSize: 11; font.bold: true; color: theme.colors.muted || theme.foreground }
                                Label { Layout.preferredWidth: 52; text: qsTr("TOK"); font.pixelSize: 11; font.bold: true; color: theme.colors.muted || theme.foreground }
                                Label { Layout.preferredWidth: 260; text: qsTr("SEGMENT"); font.pixelSize: 11; font.bold: true; color: theme.colors.muted || theme.foreground }
                                Label { Layout.preferredWidth: 70; text: qsTr("LINES"); font.pixelSize: 11; font.bold: true; color: theme.colors.muted || theme.foreground }
                                Label { Layout.fillWidth: true; text: qsTr("TOP FINDING"); font.pixelSize: 11; font.bold: true; color: theme.colors.muted || theme.foreground }
                            }

                            Item {
                                Layout.fillWidth: true
                                Layout.fillHeight: true

                                ListView {
                                    id: queueList
                                    objectName: "queueList"
                                    anchors.fill: parent
                                    clip: true
                                    spacing: 4
                                    model: backend.segments
                                    currentIndex: backend.selectedSegmentIndex

                                    delegate: Rectangle {
                                        required property int index
                                        required property var modelData
                                        width: ListView.view.width
                                        height: 44
                                        radius: Math.min(4, theme.radius)
                                        color: backend.selectedSegmentIndex === index
                                               ? theme.colors.selection
                                               : (index % 2 === 0 ? win.cardSurface() : "transparent")

                                        RowLayout {
                                            anchors.fill: parent
                                            anchors.leftMargin: 12
                                            anchors.rightMargin: 12
                                            spacing: 10

                                            Rectangle {
                                                Layout.preferredWidth: 48
                                                Layout.preferredHeight: 24
                                                radius: Math.min(4, theme.radius)
                                                color: win.tierColor(modelData.tier)

                                                Label {
                                                    anchors.centerIn: parent
                                                    text: modelData.tier
                                                    font.pixelSize: 11
                                                    font.bold: true
                                                    color: "#0e0e10"
                                                }
                                            }

                                            Label { Layout.preferredWidth: 44; text: modelData.priorityScore.toString(); font.bold: true }
                                            Label { Layout.preferredWidth: 44; text: modelData.slopScore.toString() }
                                            Label { Layout.preferredWidth: 44; text: modelData.bugRiskScore.toString() }
                                            Label { Layout.preferredWidth: 52; text: modelData.tokensEst.toString(); color: theme.colors.muted || theme.foreground }
                                            Label { Layout.preferredWidth: 260; text: modelData.id; elide: Text.ElideMiddle; font.family: "monospace"; font.pixelSize: 12 }
                                            Label { Layout.preferredWidth: 70; text: modelData.lines; color: theme.colors.muted || theme.foreground; font.pixelSize: 12 }
                                            Label { Layout.fillWidth: true; text: modelData.topFinding; elide: Text.ElideRight; font.pixelSize: 12 }
                                        }

                                        MouseArea {
                                            anchors.fill: parent
                                            onClicked: backend.selectedSegmentIndex = index
                                            onDoubleClicked: {
                                                backend.selectedSegmentIndex = index
                                                win.mode = 1
                                            }
                                        }
                                    }
                                }

                                Label {
                                    anchors.centerIn: parent
                                    visible: backend.segments.length === 0
                                    text: backend.analyzing
                                          ? qsTr("Segmenting AST and scoring slop + bug risk (0 LLM tokens)...")
                                          : (backend.hasReport
                                             ? qsTr("No Python segments found in the target folder.")
                                             : qsTr("Choose a Python repository folder (B) and click Analyze & Rank."))
                                    color: theme.colors.muted || theme.foreground
                                }
                            }
                        }
                    }

                    // Mode 1: Segment Inspector
                    Item {
                        RowLayout {
                            anchors.fill: parent
                            spacing: 0

                            Rectangle {
                                Layout.preferredWidth: 270
                                Layout.fillHeight: true
                                color: win.cardSurface()

                                ListView {
                                    id: inspectorList
                                    objectName: "inspectorList"
                                    anchors.fill: parent
                                    anchors.margins: 8
                                    clip: true
                                    spacing: 3
                                    model: backend.segments
                                    currentIndex: backend.selectedSegmentIndex

                                    delegate: Rectangle {
                                        required property int index
                                        required property var modelData
                                        width: ListView.view.width
                                        height: 48
                                        radius: Math.min(4, theme.radius)
                                        color: backend.selectedSegmentIndex === index ? theme.colors.selection : "transparent"

                                        ColumnLayout {
                                            anchors.fill: parent
                                            anchors.leftMargin: 10
                                            anchors.rightMargin: 10
                                            anchors.topMargin: 6
                                            anchors.bottomMargin: 6
                                            spacing: 2

                                            RowLayout {
                                                Layout.fillWidth: true
                                                spacing: 6

                                                Label {
                                                    text: "[" + modelData.tier + " | " + modelData.priorityScore + "]"
                                                    font.pixelSize: 11
                                                    font.bold: true
                                                    color: win.tierColor(modelData.tier)
                                                }
                                                Label {
                                                    Layout.fillWidth: true
                                                    text: modelData.name
                                                    font.pixelSize: 12
                                                    font.bold: true
                                                    elide: Text.ElideRight
                                                }
                                            }

                                            Label {
                                                Layout.fillWidth: true
                                                text: modelData.relPath + ":" + modelData.lines
                                                font.pixelSize: 11
                                                color: theme.colors.muted || theme.foreground
                                                elide: Text.ElideMiddle
                                            }
                                        }

                                        MouseArea {
                                            anchors.fill: parent
                                            onClicked: backend.selectedSegmentIndex = index
                                        }
                                    }
                                }

                                Label {
                                    anchors.centerIn: parent
                                    visible: backend.segments.length === 0
                                    text: qsTr("No segments loaded")
                                    color: theme.colors.muted || theme.foreground
                                }
                            }

                            Rectangle {
                                Layout.preferredWidth: 1
                                Layout.fillHeight: true
                                color: theme.colors.selection
                            }

                            Item {
                                id: inspectorDetail
                                Layout.fillWidth: true
                                Layout.fillHeight: true

                                readonly property var seg: backend.selectedSegment

                                ColumnLayout {
                                    anchors.fill: parent
                                    anchors.margins: 18
                                    spacing: 12
                                    visible: backend.selectedSegmentIndex >= 0

                                    RowLayout {
                                        Layout.fillWidth: true
                                        spacing: 10

                                        Label {
                                            Layout.fillWidth: true
                                            text: inspectorDetail.seg.id || ""
                                            font.pixelSize: 18
                                            font.bold: true
                                            font.family: "monospace"
                                            elide: Text.ElideMiddle
                                        }

                                        Label {
                                            text: qsTr("Priority %1 (%2) · Slop %3 · Risk %4 · ~%5 tok")
                                                  .arg(inspectorDetail.seg.priorityScore || 0)
                                                  .arg(inspectorDetail.seg.tier || "P3")
                                                  .arg(inspectorDetail.seg.slopScore || 0)
                                                  .arg(inspectorDetail.seg.bugRiskScore || 0)
                                                  .arg(inspectorDetail.seg.tokensEst || 0)
                                            font.pixelSize: 12
                                            color: theme.colors.muted || theme.foreground
                                        }
                                    }

                                    Label {
                                        Layout.fillWidth: true
                                        text: qsTr("Detected Slop & Risk Signals")
                                        font.pixelSize: 13
                                        font.bold: true
                                    }

                                    Rectangle {
                                        Layout.fillWidth: true
                                        Layout.preferredHeight: 38
                                        visible: (inspectorDetail.seg.findings || []).length === 0
                                        radius: Math.min(4, theme.radius)
                                        color: win.cardSurface()
                                        border.color: theme.colors.green || "#9ece6a"

                                        Label {
                                            anchors.verticalCenter: parent.verticalCenter
                                            anchors.left: parent.left
                                            anchors.leftMargin: 12
                                            text: qsTr("No slop or bug-risk findings detected in this segment.")
                                        }
                                    }

                                    ListView {
                                        Layout.fillWidth: true
                                        Layout.preferredHeight: Math.min(180, contentHeight)
                                        visible: (inspectorDetail.seg.findings || []).length > 0
                                        clip: true
                                        spacing: 6
                                        model: inspectorDetail.seg.findings || []

                                        delegate: Rectangle {
                                            required property var modelData
                                            width: ListView.view.width
                                            height: findingCol.implicitHeight + 14
                                            radius: Math.min(4, theme.radius)
                                            color: win.cardSurface()

                                            ColumnLayout {
                                                id: findingCol
                                                anchors.fill: parent
                                                anchors.margins: 8
                                                spacing: 3

                                                Label {
                                                    Layout.fillWidth: true
                                                    text: qsTr("Line %1 · %2:%3 (%4, +%5) — %6")
                                                          .arg(modelData.line)
                                                          .arg(modelData.category)
                                                          .arg(modelData.code)
                                                          .arg(modelData.severity)
                                                          .arg(modelData.weight)
                                                          .arg(modelData.message)
                                                    wrapMode: Text.Wrap
                                                    font.pixelSize: 12
                                                    font.bold: true
                                                }

                                                Label {
                                                    Layout.fillWidth: true
                                                    text: qsTr("Fix: %1").arg(modelData.suggestion)
                                                    wrapMode: Text.Wrap
                                                    font.pixelSize: 12
                                                    color: theme.colors.muted || theme.foreground
                                                }
                                            }
                                        }
                                    }

                                    Label {
                                        Layout.fillWidth: true
                                        text: qsTr("Segment Source")
                                        font.pixelSize: 13
                                        font.bold: true
                                    }

                                    ScrollView {
                                        id: codeScroll
                                        Layout.fillWidth: true
                                        Layout.fillHeight: true
                                        clip: true

                                        background: Rectangle {
                                            color: win.codeSurface()
                                            radius: Math.min(4, theme.radius)
                                            border.color: theme.colors.selection
                                        }

                                        TextArea {
                                            width: codeScroll.availableWidth
                                            readOnly: true
                                            selectByMouse: true
                                            wrapMode: TextEdit.Wrap
                                            text: inspectorDetail.seg.code || ""
                                            font.family: "monospace"
                                            font.pixelSize: 13
                                            color: theme.foreground
                                            background: Item {}
                                        }
                                    }
                                }

                                Label {
                                    anchors.centerIn: parent
                                    visible: backend.selectedSegmentIndex < 0
                                    text: qsTr("Select a segment to inspect its findings and source.")
                                    color: theme.colors.muted || theme.foreground
                                }
                            }
                        }
                    }

                    // Mode 2: Surgical Prompt
                    Item {
                        ColumnLayout {
                            anchors.fill: parent
                            anchors.margins: 18
                            spacing: 12

                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 10

                                Label {
                                    Layout.fillWidth: true
                                    wrapMode: Text.Wrap
                                    text: backend.hasReport
                                          ? qsTr("Packed %1 top-priority segment(s) and %2 dependency stub(s) (%3 tokens saved, %4% reduction).")
                                            .arg(backend.packedSegmentsCount)
                                            .arg(backend.dependencyStubsCount)
                                            .arg(backend.savedTokens.toLocaleString(Qt.locale(), 'f', 0))
                                            .arg(backend.reductionPct.toLocaleString(Qt.locale(), 'f', 1))
                                          : qsTr("Run analysis to generate a surgical prompt.")
                                }

                                Button {
                                    visible: backend.dependencyStubsCount > 0
                                    text: win.showStubs ? qsTr("Hide stubs") : qsTr("View stubs")
                                    focusPolicy: Qt.NoFocus
                                    Material.roundedScale: theme.radius
                                    onClicked: win.showStubs = !win.showStubs
                                }

                                Button {
                                    objectName: "copyPromptButton"
                                    text: qsTr("Copy Prompt")
                                    enabled: backend.surgicalPrompt !== ""
                                    focusPolicy: Qt.NoFocus
                                    Material.roundedScale: theme.radius
                                    onClicked: backend.copyPrompt()
                                }

                                Button {
                                    id: savePromptButton
                                    objectName: "savePromptButton"
                                    text: qsTr("Save .md")
                                    enabled: backend.surgicalPrompt !== ""
                                    highlighted: true
                                    focusPolicy: Qt.NoFocus
                                    Material.roundedScale: theme.radius
                                    onClicked: backend.savePrompt()
                                    background: Rectangle {
                                        implicitHeight: 36
                                        radius: Math.min(4, theme.radius)
                                        color: savePromptButton.enabled ? theme.accent : theme.colors.selection
                                        opacity: savePromptButton.down ? 0.85 : 1.0
                                    }
                                    contentItem: Label {
                                        text: savePromptButton.text
                                        font.bold: true
                                        color: savePromptButton.enabled ? theme.accentForeground : theme.foreground
                                        horizontalAlignment: Text.AlignHCenter
                                        verticalAlignment: Text.AlignVCenter
                                        leftPadding: 12
                                        rightPadding: 12
                                    }
                                }
                            }

                            ScrollView {
                                id: stubsScroll
                                Layout.fillWidth: true
                                Layout.preferredHeight: 140
                                visible: win.showStubs && backend.dependencyStubsText !== ""
                                clip: true

                                background: Rectangle {
                                    color: win.codeSurface()
                                    radius: Math.min(4, theme.radius)
                                    border.color: theme.colors.selection
                                }

                                TextArea {
                                    width: stubsScroll.availableWidth
                                    readOnly: true
                                    selectByMouse: true
                                    wrapMode: TextEdit.Wrap
                                    text: backend.dependencyStubsText
                                    font.family: "monospace"
                                    font.pixelSize: 12
                                    color: theme.foreground
                                    background: Item {}
                                }
                            }

                            ScrollView {
                                id: promptScroll
                                Layout.fillWidth: true
                                Layout.fillHeight: true
                                clip: true

                                background: Rectangle {
                                    color: win.codeSurface()
                                    radius: Math.min(4, theme.radius)
                                    border.color: theme.colors.selection
                                }

                                TextArea {
                                    objectName: "promptArea"
                                    width: promptScroll.availableWidth
                                    readOnly: true
                                    selectByMouse: true
                                    wrapMode: TextEdit.Wrap
                                    text: backend.surgicalPrompt
                                    font.family: "monospace"
                                    font.pixelSize: 13
                                    color: theme.foreground
                                    background: Item {}
                                }
                            }
                        }
                    }

                    // Mode 3: Nebius AI Diagnosis
                    Item {
                        ColumnLayout {
                            anchors.fill: parent
                            anchors.margins: 18
                            spacing: 12

                            Rectangle {
                                Layout.fillWidth: true
                                Layout.preferredHeight: nebiusForm.implicitHeight + 24
                                radius: Math.min(4, theme.radius)
                                color: win.cardSurface()
                                border.color: theme.colors.selection

                                ColumnLayout {
                                    id: nebiusForm
                                    anchors.fill: parent
                                    anchors.margins: 12
                                    spacing: 10

                                    RowLayout {
                                        Layout.fillWidth: true
                                        spacing: 10

                                        TextField {
                                            id: baseUrlField
                                            Layout.fillWidth: true
                                            text: backend.nebiusBaseUrl
                                            placeholderText: qsTr("Nebius Base URL")
                                            Material.roundedScale: theme.radius
                                            onTextEdited: backend.nebiusBaseUrl = text
                                        }

                                        TextField {
                                            id: modelField
                                            Layout.fillWidth: true
                                            text: backend.nebiusModel
                                            placeholderText: qsTr("Model")
                                            Material.roundedScale: theme.radius
                                            onTextEdited: backend.nebiusModel = text
                                        }
                                    }

                                    RowLayout {
                                        Layout.fillWidth: true
                                        spacing: 10

                                        TextField {
                                            id: apiKeyField
                                            Layout.fillWidth: true
                                            text: backend.nebiusApiKey
                                            echoMode: TextInput.Password
                                            placeholderText: qsTr("Optional NEBIUS_API_KEY (or configure in .env)")
                                            Material.roundedScale: theme.radius
                                            onTextEdited: backend.nebiusApiKey = text
                                        }

                                        Button {
                                            id: diagnoseButton
                                            objectName: "diagnoseButton"
                                            text: backend.diagnosing ? qsTr("Diagnosing...") : qsTr("Run Surgical Diagnosis")
                                            enabled: !backend.diagnosing && backend.hasReport
                                            highlighted: true
                                            focusPolicy: Qt.NoFocus
                                            Material.roundedScale: theme.radius
                                            onClicked: backend.runDiagnosis()
                                            background: Rectangle {
                                                implicitHeight: 40
                                                radius: Math.min(4, theme.radius)
                                                color: diagnoseButton.enabled ? theme.accent : theme.colors.selection
                                                opacity: diagnoseButton.down ? 0.85 : 1.0
                                            }
                                            contentItem: Label {
                                                text: diagnoseButton.text
                                                font.bold: true
                                                color: diagnoseButton.enabled ? theme.accentForeground : theme.foreground
                                                horizontalAlignment: Text.AlignHCenter
                                                verticalAlignment: Text.AlignVCenter
                                                leftPadding: 14
                                                rightPadding: 14
                                            }
                                        }
                                    }

                                    Label {
                                        Layout.fillWidth: true
                                        wrapMode: Text.Wrap
                                        font.pixelSize: 12
                                        color: backend.nebiusConfigured
                                               ? (theme.colors.green || "#9ece6a")
                                               : (theme.colors.muted || theme.foreground)
                                        text: backend.nebiusConfigured
                                              ? qsTr("Nebius API key detected. Ready to send ONLY the surgical prompt.")
                                              : qsTr("Offline mode: no API key set. Use the Surgical Prompt tab at 0 tokens, or enter a key to diagnose.")
                                    }
                                }
                            }

                            ScrollView {
                                id: diagnosisScroll
                                Layout.fillWidth: true
                                Layout.fillHeight: true
                                clip: true

                                background: Rectangle {
                                    color: win.codeSurface()
                                    radius: Math.min(4, theme.radius)
                                    border.color: theme.colors.selection
                                }

                                TextArea {
                                    objectName: "diagnosisArea"
                                    width: diagnosisScroll.availableWidth
                                    readOnly: true
                                    selectByMouse: true
                                    wrapMode: TextEdit.Wrap
                                    text: backend.diagnosisContent !== ""
                                          ? backend.diagnosisContent
                                          : qsTr("Click Run Surgical Diagnosis to inspect offline status or query Nebius Token Factory.")
                                    font.pixelSize: 13
                                    color: theme.foreground
                                    background: Item {}
                                }
                            }

                            Label {
                                Layout.fillWidth: true
                                visible: backend.diagnosisOk && backend.diagnosisPromptTokens >= 0
                                font.pixelSize: 12
                                color: theme.colors.muted || theme.foreground
                                text: qsTr("API usage — prompt: %1 tokens, completion: %2 tokens.")
                                      .arg(backend.diagnosisPromptTokens)
                                      .arg(backend.diagnosisCompletionTokens)
                            }
                        }
                    }
                }
            }
        }
    }

    Popup {
        id: help
        objectName: "help"
        anchors.centerIn: Overlay.overlay
        modal: true
        focus: true
        padding: 24
        background: Rectangle {
            color: theme.background
            border.color: theme.colors.selection
            radius: theme.radius
        }

        ColumnLayout {
            spacing: 8
            LayoutMirroring.enabled: win.rightToLeft
            LayoutMirroring.childrenInherit: true

            Label {
                text: qsTr("Keyboard Shortcuts")
                font.pixelSize: 16
                font.bold: true
            }

            Repeater {
                model: [
                    { keys: "Space", action: qsTr("Analyze and rank segments") },
                    { keys: "1 – 4", action: qsTr("Switch workspace tab") },
                    { keys: "Up / Down", action: qsTr("Select previous or next segment") },
                    { keys: "Enter", action: qsTr("Open selected segment in inspector") },
                    { keys: "B", action: qsTr("Browse for a local Python folder") },
                    { keys: "C", action: qsTr("Copy surgical prompt to clipboard") },
                    { keys: "S", action: qsTr("Save surgical prompt as Markdown") },
                    { keys: "? / F1", action: qsTr("Show or hide the shortcuts") },
                    { keys: "Q / Ctrl+Q", action: qsTr("Quit") }
                ]
                delegate: RowLayout {
                    required property var modelData
                    spacing: 24

                    Label {
                        Layout.preferredWidth: 88
                        text: modelData.keys
                        color: theme.accent
                        font.bold: true
                    }
                    Label { text: modelData.action }
                }
            }
        }
    }
}
