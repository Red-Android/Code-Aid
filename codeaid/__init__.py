"""CodeAid: zero-token AST segmentation, slop detection, and priority debugging."""

from codeaid.analyzer import analyze_repository
from codeaid.models import (
    DependencyStub,
    PackedContext,
    PriorityReport,
    Segment,
    SlopFinding,
    TestHit,
    TestRunResult,
)
from codeaid.packer import pack_context
from codeaid.provider import DiagnosisResponse, ProviderConfig, load_provider_config, request_diagnosis
from codeaid.test_runner import DEMO_PROJECT, run_bundled_demo, run_tests_isolated

__all__ = [
    "DEMO_PROJECT",
    "DependencyStub",
    "DiagnosisResponse",
    "PackedContext",
    "PriorityReport",
    "ProviderConfig",
    "Segment",
    "SlopFinding",
    "TestHit",
    "TestRunResult",
    "analyze_repository",
    "load_provider_config",
    "pack_context",
    "request_diagnosis",
    "run_bundled_demo",
    "run_tests_isolated",
]
