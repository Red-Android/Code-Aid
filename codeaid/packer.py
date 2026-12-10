"""Surgical low-token context packer for prioritized debugging."""

from __future__ import annotations

from codeaid.models import DependencyStub, PackedContext, PriorityReport, Segment
from codeaid.segmenter import estimate_tokens


def _resolve_dependency_stubs(
    selected: list[Segment],
    all_segments: list[Segment],
    max_stubs: int = 8,
) -> list[DependencyStub]:
    """Attach signature-only stubs for local functions/methods called by selected segments."""
    selected_ids = {seg.id for seg in selected}
    by_short_name: dict[str, list[Segment]] = {}
    for seg in all_segments:
        short = seg.name.split(".")[-1]
        by_short_name.setdefault(short, []).append(seg)

    stubs: list[DependencyStub] = []
    seen_ids: set[str] = set()

    for seg in selected:
        for call_name in seg.calls:
            for target in by_short_name.get(call_name, []):
                if target.id in selected_ids or target.id in seen_ids:
                    continue
                if not target.signature:
                    continue
                seen_ids.add(target.id)
                stubs.append(
                    DependencyStub(
                        id=target.id,
                        rel_path=target.rel_path,
                        signature=target.signature,
                        tokens_est=estimate_tokens(target.signature),
                    )
                )
                if len(stubs) >= max_stubs:
                    return stubs
    return stubs


def _build_surgical_prompt(
    report: PriorityReport,
    selected: list[Segment],
    stubs: list[DependencyStub],
) -> str:
    sections: list[str] = [
        "# CodeAid Surgical Debug & Slop-Removal Request",
        "",
        "Fix bugs and remove flagged AI slop/bloat ONLY in the prioritized segments below.",
        "Preserve intended public behavior and return a minimal unified diff.",
        "",
    ]

    if report.test_result and not report.test_result.passed:
        tail = "\n".join(
            part.strip()
            for part in (report.test_result.stdout, report.test_result.stderr)
            if part.strip()
        )
        # Keep failure excerpt compact so it doesn't eat the token budget.
        excerpt = tail[-350:]
        sections.extend(
            [
                "## Failing Test Excerpt",
                "```text",
                excerpt or "Test run failed without output.",
                "```",
                "",
            ]
        )

    if stubs:
        sections.append("## Referenced Local Signatures (bodies omitted to save tokens)")
        sections.append("```python")
        for stub in stubs:
            sections.append(f"# {stub.rel_path} :: {stub.id}")
            sections.append(stub.signature)
        sections.extend(["```", ""])

    sections.append("## Prioritized Segments (Highest Risk/Slop First)")
    for idx, seg in enumerate(selected, start=1):
        sections.append(
            f"### {idx}. `{seg.id}` — {seg.priority_tier} "
            f"(Priority {seg.priority_score}/100 | Slop {seg.slop_score} | Risk {seg.bug_risk_score})"
        )
        if seg.findings:
            sections.append("Findings:")
            for f in seg.findings[:6]:
                sections.append(f"- L{f.line} [{f.code}] {f.message}")
        sections.extend(
            [
                f"```python",
                f"# {seg.rel_path}:{seg.start_line}-{seg.end_line}",
                seg.code,
                "```",
                "",
            ]
        )

    return "\n".join(sections).strip() + "\n"


def pack_context(
    report: PriorityReport,
    top_k: int = 3,
    token_budget: int = 1200,
    min_priority: int = 15,
) -> PackedContext:
    """Pack only top-priority segments and signature stubs within a token budget."""
    candidates = [s for s in report.segments if s.priority_score >= min_priority]
    if not candidates and report.segments:
        candidates = [report.segments[0]]

    selected: list[Segment] = []
    used_tokens = 120  # Base prompt framing overhead

    for seg in candidates:
        if len(selected) >= max(1, top_k):
            break
        seg_cost = seg.tokens_est + 40
        if selected and used_tokens + seg_cost > token_budget:
            continue
        selected.append(seg)
        used_tokens += seg_cost

    stubs = _resolve_dependency_stubs(selected, report.segments)
    prompt = _build_surgical_prompt(report, selected, stubs)
    packed_tokens = estimate_tokens(prompt)
    full_tokens = max(report.total_repo_tokens, packed_tokens)
    saved_tokens = max(0, full_tokens - packed_tokens)
    reduction_pct = round((saved_tokens / full_tokens) * 100.0, 1) if full_tokens > 0 else 0.0

    return PackedContext(
        selected_segments=selected,
        dependency_stubs=stubs,
        full_repo_tokens=full_tokens,
        packed_tokens=packed_tokens,
        saved_tokens=saved_tokens,
        reduction_pct=reduction_pct,
        prompt=prompt,
    )
