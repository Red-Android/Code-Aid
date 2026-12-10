"""Command-line interface for CodeAid zero-token triage and surgical debugging."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from codeaid.analyzer import analyze_repository
from codeaid.models import PriorityReport
from codeaid.packer import pack_context
from codeaid.provider import request_diagnosis
from codeaid.test_runner import DEMO_PROJECT, run_tests_isolated


def _report_to_dict(report: PriorityReport, top_n: int | None = None) -> dict:
    segs = report.segments[:top_n] if top_n else report.segments
    return {
        "root_path": report.root_path,
        "total_files": report.total_files,
        "skipped_files": report.skipped_files,
        "total_repo_tokens": report.total_repo_tokens,
        "total_segments": len(report.segments),
        "total_findings": report.total_findings,
        "test_passed": report.test_result.passed if report.test_result else None,
        "segments": [
            {
                "id": s.id,
                "tier": s.priority_tier,
                "priority_score": s.priority_score,
                "slop_score": s.slop_score,
                "bug_risk_score": s.bug_risk_score,
                "tokens_est": s.tokens_est,
                "lines": f"{s.start_line}-{s.end_line}",
                "findings": [
                    {
                        "code": f.code,
                        "category": f.category,
                        "severity": f.severity,
                        "line": f.line,
                        "message": f.message,
                        "suggestion": f.suggestion,
                    }
                    for f in s.findings
                ],
            }
            for s in segs
        ],
    }


def _gui_report_to_dict(
    report: PriorityReport,
    top_k: int,
    token_budget: int,
    is_demo: bool = False,
) -> dict:
    packed = pack_context(report, top_k=max(1, top_k), token_budget=max(100, token_budget))
    tr = report.test_result
    test_payload = (
        {
            "ran": True,
            "passed": tr.passed,
            "timed_out": tr.timed_out,
            "duration_seconds": round(tr.duration_seconds, 3),
            "stdout": tr.stdout,
            "stderr": tr.stderr,
            "hits": [
                {"rel_path": h.rel_path, "line": h.line, "test_name": h.test_name}
                for h in tr.hits
            ],
        }
        if tr is not None
        else {
            "ran": False,
            "passed": None,
            "timed_out": False,
            "duration_seconds": 0.0,
            "stdout": "",
            "stderr": "",
            "hits": [],
        }
    )

    return {
        "root_path": report.root_path,
        "is_demo": is_demo,
        "total_files": report.total_files,
        "skipped_files": report.skipped_files,
        "total_repo_tokens": report.total_repo_tokens,
        "total_segments": len(report.segments),
        "total_findings": report.total_findings,
        "parse_errors": list(report.parse_errors),
        "test_result": test_payload,
        "packed": {
            "selected_ids": [s.id for s in packed.selected_segments],
            "dependency_stubs": [
                {
                    "id": stub.id,
                    "rel_path": stub.rel_path,
                    "signature": stub.signature,
                    "tokens_est": stub.tokens_est,
                }
                for stub in packed.dependency_stubs
            ],
            "full_repo_tokens": packed.full_repo_tokens,
            "packed_tokens": packed.packed_tokens,
            "saved_tokens": packed.saved_tokens,
            "reduction_pct": packed.reduction_pct,
            "prompt": packed.prompt,
        },
        "segments": [
            {
                "id": s.id,
                "rel_path": s.rel_path,
                "name": s.name,
                "kind": s.kind,
                "start_line": s.start_line,
                "end_line": s.end_line,
                "lines": f"{s.start_line}-{s.end_line}",
                "tier": s.priority_tier,
                "priority_score": s.priority_score,
                "slop_score": s.slop_score,
                "bug_risk_score": s.bug_risk_score,
                "test_boost": s.test_boost,
                "tokens_est": s.tokens_est,
                "signature": s.signature,
                "code": s.code,
                "findings": [
                    {
                        "code": f.code,
                        "category": f.category,
                        "severity": f.severity,
                        "line": f.line,
                        "weight": f.weight,
                        "message": f.message,
                        "suggestion": f.suggestion,
                    }
                    for f in s.findings
                ],
            }
            for s in report.segments
        ],
    }


def _print_scan_table(report: PriorityReport, top_n: int, token_budget: int) -> None:
    packed = pack_context(report, top_k=min(3, max(1, top_n)), token_budget=token_budget)
    print(f"CodeAid Priority Triage — {report.root_path}")
    print(
        f"Files: {report.total_files} | Segments: {len(report.segments)} | "
        f"Findings: {report.total_findings} | Full Repo: ~{report.total_repo_tokens} tok"
    )
    print(
        f"Surgical Pack (top {len(packed.selected_segments)}): ~{packed.packed_tokens} tok "
        f"(saves {packed.saved_tokens} tok / {packed.reduction_pct:.1f}%)"
    )
    if report.test_result:
        status = "PASSED" if report.test_result.passed else "FAILED"
        print(
            f"Tests: {status} ({report.test_result.duration_seconds:.2f}s, "
            f"traceback hits: {len(report.test_result.hits)})"
        )
    print("")
    print(f"{'TIER':<4} {'PRI':>3} {'SLOP':>4} {'RISK':>4} {'TOK':>5}  {'SEGMENT':<44} TOP FINDING")
    print("-" * 100)
    for seg in report.segments[:top_n]:
        top_msg = seg.findings[0].message if seg.findings else "Clean"
        if len(top_msg) > 42:
            top_msg = top_msg[:39] + "..."
        print(
            f"{seg.priority_tier:<4} {seg.priority_score:>3} {seg.slop_score:>4} "
            f"{seg.bug_risk_score:>4} {seg.tokens_est:>5}  {seg.id:<44} {top_msg}"
        )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="codeaid",
        description="Zero-token AST segmenter, AI slop detector, and priority debugger.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    for name in ("scan", "pack", "diagnose"):
        p = sub.add_parser(name, help=f"{name.capitalize()} a Python repository")
        p.add_argument("path", nargs="?", default=".", help="Path to Python repository (default: .)")
        p.add_argument("--run-tests", action="store_true", help="Run tests in an isolated temp copy first")
        p.add_argument("--top", type=int, default=10, help="Number of ranked segments to display/pack")
        p.add_argument("--budget", type=int, default=1200, help="Token budget for surgical packing")
        if name == "scan":
            p.add_argument("--json", action="store_true", help="Output JSON report")
        if name == "pack":
            p.add_argument("--out", type=Path, help="Optional file path to save the packed prompt")

    demo_p = sub.add_parser("demo", help="Run CodeAid on the bundled sloppy_order_service fixture")
    demo_p.add_argument("--no-tests", action="store_true", help="Skip running fixture tests")
    demo_p.add_argument("--top", type=int, default=10, help="Number of segments to show")
    demo_p.add_argument("--budget", type=int, default=1200, help="Token budget for surgical pack")

    gui_p = sub.add_parser("gui-report", help="Emit complete JSON triage & packed context for desktop UI")
    gui_p.add_argument("path", nargs="?", default=".", help="Path to Python repository")
    gui_p.add_argument("--demo", action="store_true", help="Analyze the bundled AI-slop demo fixture")
    gui_p.add_argument("--run-tests", action="store_true", help="Run tests in an isolated temp copy first")
    gui_p.add_argument("--top-k", type=int, default=2, help="Max priority segments to pack")
    gui_p.add_argument("--budget", type=int, default=900, help="Token budget for surgical pack")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    is_demo = args.command == "demo" or (args.command == "gui-report" and getattr(args, "demo", False))
    if is_demo:
        target = DEMO_PROJECT
        if not target.is_dir():
            print(f"Error: bundled demo fixture is not included in this build: {target}", file=sys.stderr)
            return 2
        run_tests = (not args.no_tests) if args.command == "demo" else bool(args.run_tests)
    else:
        target = Path(args.path).resolve()
        if not target.is_dir():
            print(f"Error: directory not found: {target}", file=sys.stderr)
            return 2
        run_tests = bool(args.run_tests)

    test_res = run_tests_isolated(target) if run_tests else None
    report = analyze_repository(target, test_result=test_res)

    if args.command == "gui-report":
        print(
            json.dumps(
                _gui_report_to_dict(
                    report,
                    top_k=args.top_k,
                    token_budget=args.budget,
                    is_demo=is_demo,
                )
            )
        )
        return 0

    if args.command in ("scan", "demo"):
        if getattr(args, "json", False):
            print(json.dumps(_report_to_dict(report, top_n=args.top), indent=2))
        else:
            _print_scan_table(report, top_n=args.top, token_budget=args.budget)
        return 0

    packed = pack_context(report, top_k=min(3, max(1, args.top)), token_budget=args.budget)

    if args.command == "pack":
        if args.out:
            args.out.write_text(packed.prompt, encoding="utf-8")
            print(
                f"Saved surgical prompt to {args.out} "
                f"({packed.packed_tokens} tok; saved {packed.reduction_pct:.1f}% vs full repo)."
            )
        else:
            print(packed.prompt)
        return 0

    if args.command == "diagnose":
        resp = request_diagnosis(packed)
        print(f"[mode={resp.mode}]")
        print(resp.content)
        return 0 if resp.ok or resp.mode == "offline" else 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
