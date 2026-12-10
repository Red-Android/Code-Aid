# CodeAid

Zero-token-first **AST segmentation, AI slop removal, and priority-ranked debugging** for Python repositories.

Instead of burning LLM tokens by sending entire files or inspecting clean boilerplate equally, CodeAid splits a project into atomic AST segments, scores every segment locally (**0 LLM tokens**) for **AI slop/bloat** and **bug risk**, boosts segments hit by failing tests, and packs only the highest-priority segment(s) plus signature-only dependency stubs into a surgical debug prompt.

## How it works (0 tokens until you actually call a model)

1. **Segment (`codeaid/segmenter.py`)**: Parses Python files into functions, async functions, methods, small classes, and module-level blocks while ignoring `.git`, `.venv`, `.env*`, keys, and binaries, and redacting credential patterns.
2. **Score & Prioritize (`codeaid/analyzer.py`)**: Assigns each segment a `0–100` Priority Score (`P0`–`P3`) across:
   - **AI Slop / Bloat**: unused imports, unused local variables, unreachable code after `return`/`raise`, trivial pass-through wrappers, structural AST duplicate functions, redundant `if/else return True/False`, and AI filler comments.
   - **Bug Risk**: mutable default arguments, broad/bare `except` swallowing errors, deep nesting, high branch complexity, shadowed builtins, and syntax errors.
   - **Test Traceback Boost (`codeaid/test_runner.py`)**: Optional isolated test run in a disposable temp copy boosts failing files/lines straight to `P0`.
3. **Surgical Pack (`codeaid/packer.py`)**: Packs only top-ranked segments fitting your token budget + minimal signature stubs (`def helper(...) -> ...: ...`) for called local functions, reporting exact token savings vs. full-repo context.
4. **Offline or Nebius (`codeaid/provider.py`)**: Works completely without an API key (export or copy the surgical prompt for any model), and integrates directly with Nebius Token Factory (`NEBIUS_API_KEY`) when configured.

## Quickstart (no API key required)

Requires Python 3.11+. The core package and CLI use only the Python standard library:

```bash
# Run on the bundled messy AI-generated fixture (runs isolated tests + scores + shows token savings)
python3 -m codeaid demo

# Scan any local Python repository without running tests
python3 -m codeaid scan /path/to/repo

# Scan with isolated test execution and export a minimal surgical debug prompt
python3 -m codeaid pack /path/to/repo --run-tests --budget 1000 --out surgical_prompt.md
```

## Standalone Linux Desktop App (Qt Quick)

CodeAid ships as a native Linux Qt Quick desktop application (`codeaid`) that embeds the Python AST engine directly inside the compiled binary, follows your Omarchy theme and language live, and also supports headless CLI subcommands (`codeaid scan`, `codeaid pack`, `codeaid diagnose`).

### Build, Test, and Install Locally (Linux)

Requires `cmake`, `base-devel`, `qt6-base`, `qt6-declarative`, `qt6-svg`, `qt6-wayland`, and `python` (Python 3.11+):

```bash
# Build native executable and run C++/Qt + Python test suites
./bin/test -V

# Install executable, .desktop entry, and icon to ~/.local (appears in app launcher)
cmake --install build --prefix ~/.local

# Launch the desktop app (or pass a folder path)
codeaid
codeaid /path/to/python/repo
```

### Package & Publish Linux Executable (`.deb` & `.tar.gz`)

```bash
# Build, verify tests, and emit .deb, .tar.gz, standalone binary, and combined bundle in dist/
./scripts/package_linux.sh
```

Push a `v*` tag (e.g. `git tag v0.1.0 && git push origin v0.1.0`) to trigger `.github/workflows/release.yml` and publish the `.deb` package, `.tar.gz` archive, standalone Linux executable, and combined bundle to GitHub Releases.

### Desktop Keyboard Shortcuts

| Key | Action |
| --- | --- |
| `Space` | Analyze and rank segments |
| `1` – `4` | Switch workspace tab |
| `Up` / `Down` | Select previous or next segment |
| `Enter` | Open selected segment in inspector |
| `B` | Browse for a local Python folder |
| `C` | Copy surgical prompt to clipboard |
| `S` | Save surgical prompt as Markdown |
| `?` / `F1` | Show or hide the shortcuts overlay |
| `Q` / `Ctrl+Q` | Quit |

### Streamlit Dashboard (optional fallback UI)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

### Nebius Token Factory (optional, when ready)

Copy `.env.example` to `.env` and set your credentials:

```dotenv
NEBIUS_API_KEY=your_key_here
NEBIUS_BASE_URL=https://api.tokenfactory.nebius.com/v1
NEBIUS_MODEL=nvidia/NVIDIA-Nemotron-3-Super-120B-A12B
```

## Project Layout

```text
app.py                          Streamlit triage & prompt-builder UI
codeaid/
  models.py                     Segment, SlopFinding, PriorityReport, PackedContext dataclasses
  segmenter.py                  AST splitter + secret redaction + safe file walker
  analyzer.py                   0-token slop & bug-risk scorer + AST duplicate detector
  test_runner.py                Isolated temp-copy test runner + traceback line mapper
  packer.py                     Token-budgeted surgical prompt packer + dependency stubs
  provider.py                   Optional Nebius Token Factory client (offline-safe)
  cli.py                        CLI (`demo`, `scan`, `pack`, `diagnose`)
fixtures/sloppy_order_service/  Bundled AI-slop + failing-test Python fixture
tests/                          Unit & CLI test suite
```

## Safety Boundaries

- Test execution copies the project into a temporary directory, scrubs API/cloud key environment variables, and enforces a timeout.
- `.env*`, private keys/certificates, `.git`, `.venv`, and files over 256 KB are skipped; common secret literals are redacted before packing prompts.
