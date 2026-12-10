"""Data models for CodeAid segmentation, slop/risk scoring, and surgical packing."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(slots=True)
class SlopFinding:
    """Single deterministic slop or bug-risk finding inside a segment."""

    code: str
    category: str  # "slop" | "bug_risk" | "test_failure"
    severity: str  # "critical" | "high" | "medium" | "low"
    line: int
    weight: int
    message: str
    suggestion: str


@dataclass(slots=True)
class Segment:
    """Atomic AST-extracted code unit (function, method, class, or module block)."""

    id: str
    rel_path: str
    name: str
    kind: str  # "function" | "async_function" | "method" | "class" | "module"
    start_line: int
    end_line: int
    code: str
    signature: str
    calls: list[str] = field(default_factory=list)
    imports: list[str] = field(default_factory=list)
    tokens_est: int = 0
    slop_score: int = 0
    bug_risk_score: int = 0
    test_boost: int = 0
    priority_score: int = 0
    priority_tier: str = "P3"
    findings: list[SlopFinding] = field(default_factory=list)

    @property
    def line_count(self) -> int:
        return max(1, self.end_line - self.start_line + 1)


@dataclass(slots=True)
class TestHit:
    """Failing file and optional line number parsed from test runner output."""

    rel_path: str
    line: int | None
    test_name: str = ""


@dataclass(slots=True)
class TestRunResult:
    """Outcome of running tests in an isolated temporary workspace."""

    command: list[str]
    return_code: int | None
    passed: bool
    timed_out: bool
    duration_seconds: float
    stdout: str
    stderr: str
    hits: list[TestHit] = field(default_factory=list)


@dataclass(slots=True)
class PriorityReport:
    """Complete zero-token triage output for a Python repository."""

    root_path: str
    total_files: int
    skipped_files: int
    total_repo_tokens: int
    segments: list[Segment]
    test_result: TestRunResult | None = None
    parse_errors: list[str] = field(default_factory=list)

    @property
    def total_findings(self) -> int:
        return sum(len(seg.findings) for seg in self.segments)


@dataclass(slots=True)
class DependencyStub:
    """Minimal signature-only dependency context for a selected segment."""

    id: str
    rel_path: str
    signature: str
    tokens_est: int


@dataclass(slots=True)
class PackedContext:
    """Token-budgeted surgical prompt bundle built from top-priority segments."""

    selected_segments: list[Segment]
    dependency_stubs: list[DependencyStub]
    full_repo_tokens: int
    packed_tokens: int
    saved_tokens: int
    reduction_pct: float
    prompt: str
