"""Safe isolated test runner and traceback locator for Python repositories."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from codeaid.models import TestHit, TestRunResult
from codeaid.segmenter import IGNORED_DIRS, redact_secrets

SENSITIVE_ENV_PREFIXES = ("NEBIUS_", "OPENAI_", "ANTHROPIC_", "GEMINI_", "AWS_", "GH_", "GITHUB_")
TRACEBACK_PYTEST_RE = re.compile(r"^([^\s:]+\.py):(\d+):", re.MULTILINE)
TRACEBACK_STD_RE = re.compile(r'File\s+"([^"]+\.py)",\s+line\s+(\d+)')
TEST_NAME_RE = re.compile(r"^(?:FAILED|ERROR)\s+([^\s]+)", re.MULTILINE)

DEMO_PROJECT = Path(__file__).resolve().parent.parent / "fixtures" / "sloppy_order_service"


def _sanitized_env() -> dict[str, str]:
    env: dict[str, str] = {}
    for key, val in os.environ.items():
        if key.startswith(SENSITIVE_ENV_PREFIXES):
            continue
        if any(word in key.upper() for word in ("KEY", "TOKEN", "SECRET", "PASSWORD")):
            continue
        env[key] = val
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return env


def _copy_project_for_run(src: Path, dst: Path) -> None:
    def _ignore(_dir: str, names: list[str]) -> set[str]:
        return {
            name for name in names
            if name in IGNORED_DIRS or name.startswith(".env")
        }

    shutil.copytree(src, dst, ignore=_ignore, dirs_exist_ok=True)


def _detect_test_command(work_dir: Path) -> list[str]:
    """Use pytest when installed; otherwise fall back to stdlib unittest discover."""
    probe = subprocess.run(
        [sys.executable, "-c", "import pytest"],
        capture_output=True,
        text=True,
    )
    if probe.returncode == 0:
        return [sys.executable, "-m", "pytest", "-q", "--tb=short"]

    tests_dir = work_dir / "tests"
    start_dir = "tests" if tests_dir.is_dir() else "."
    return [sys.executable, "-m", "unittest", "discover", "-s", start_dir, "-p", "test_*.py"]


def _parse_traceback_hits(output: str, work_dir: Path, source_root: Path) -> list[TestHit]:
    hits: list[TestHit] = []
    seen: set[tuple[str, int | None]] = set()
    test_names = TEST_NAME_RE.findall(output)
    default_test = test_names[0] if test_names else ""

    work_resolved = work_dir.resolve()
    source_resolved = source_root.resolve()

    def _normalize_rel(raw_path: str) -> str | None:
        candidate = Path(raw_path)
        for base in (work_resolved, source_resolved):
            try:
                resolved = candidate.resolve() if candidate.is_absolute() else (base / candidate).resolve()
                return resolved.relative_to(base).as_posix()
            except ValueError:
                continue
        if not candidate.is_absolute() and (source_resolved / candidate).exists():
            return candidate.as_posix()
        return None

    for pattern in (TRACEBACK_PYTEST_RE, TRACEBACK_STD_RE):
        for raw_path, line_str in pattern.findall(output):
            rel = _normalize_rel(raw_path)
            if not rel:
                continue
            line_no = int(line_str)
            key = (rel, line_no)
            if key not in seen:
                seen.add(key)
                hits.append(TestHit(rel_path=rel, line=line_no, test_name=default_test))

    return hits


def run_tests_isolated(project_dir: Path, timeout_seconds: int = 20) -> TestRunResult:
    """Execute tests inside a disposable temp copy with a scrubbed environment."""
    source_root = project_dir.resolve()
    start = time.monotonic()

    with tempfile.TemporaryDirectory(prefix="codeaid-run-") as tmp:
        work_dir = Path(tmp) / "repo"
        _copy_project_for_run(source_root, work_dir)
        cmd = _detect_test_command(work_dir)
        env = _sanitized_env()
        env["PYTHONPATH"] = str(work_dir)

        try:
            proc = subprocess.run(
                cmd,
                cwd=work_dir,
                env=env,
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
            )
            duration = time.monotonic() - start
            stdout = redact_secrets(proc.stdout[-8000:])
            stderr = redact_secrets(proc.stderr[-4000:])
            combined = "\n".join(part for part in (stdout, stderr) if part)
            hits = _parse_traceback_hits(combined, work_dir, source_root) if proc.returncode != 0 else []
            return TestRunResult(
                command=cmd,
                return_code=proc.returncode,
                passed=proc.returncode == 0,
                timed_out=False,
                duration_seconds=duration,
                stdout=stdout,
                stderr=stderr,
                hits=hits,
            )
        except subprocess.TimeoutExpired as exc:
            duration = time.monotonic() - start
            stdout = redact_secrets((exc.stdout or "")[-4000:])
            stderr = redact_secrets((exc.stderr or "")[-2000:])
            return TestRunResult(
                command=cmd,
                return_code=None,
                passed=False,
                timed_out=True,
                duration_seconds=duration,
                stdout=stdout,
                stderr=stderr,
                hits=[],
            )


def run_bundled_demo(timeout_seconds: int = 20) -> TestRunResult:
    """Run the bundled sloppy_order_service fixture safely."""
    return run_tests_isolated(DEMO_PROJECT, timeout_seconds=timeout_seconds)
