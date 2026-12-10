"""Streamlit dashboard for CodeAid priority-segmented slop removal and low-token debugging."""

from __future__ import annotations

from pathlib import Path

import streamlit as st

from codeaid.analyzer import analyze_repository
from codeaid.packer import pack_context
from codeaid.provider import load_provider_config, request_diagnosis
from codeaid.test_runner import DEMO_PROJECT, run_tests_isolated

st.set_page_config(page_title="CodeAid — Priority Slop & Bug Triage", layout="wide")
st.title("CodeAid")
st.caption(
    "Zero-token AST segmentation, AI slop detection, and priority-ranked debugging "
    "before spending LLM tokens."
)

with st.sidebar:
    st.header("Scan Target")
    source_mode = st.radio(
        "Repository source",
        ["Bundled AI-slop demo", "Local Python folder"],
    )
    if source_mode == "Bundled AI-slop demo":
        target_dir = DEMO_PROJECT
        run_tests = st.checkbox("Run demo tests (isolated copy)", value=True)
    else:
        raw_path = st.text_input("Folder path", value=".")
        target_dir = Path(raw_path).expanduser()
        run_tests = st.checkbox(
            "Run tests in isolated copy (executes project test code)",
            value=False,
        )

    st.divider()
    st.header("Surgical Budget")
    top_k = st.slider("Max priority segments", min_value=1, max_value=6, value=2)
    token_budget = st.slider("Token budget", min_value=300, max_value=3000, value=900, step=100)

    scan_clicked = st.button("Analyze & Rank Segments", type="primary", use_container_width=True)

if scan_clicked or "codeaid_report" not in st.session_state:
    if not target_dir.is_dir():
        st.error(f"Directory not found: {target_dir}")
        st.stop()
    with st.spinner("Segmenting AST and scoring slop + bug risk (0 LLM tokens)..."):
        test_result = run_tests_isolated(target_dir) if run_tests else None
        report = analyze_repository(target_dir, test_result=test_result)
        st.session_state["codeaid_report"] = report

report = st.session_state["codeaid_report"]
packed = pack_context(report, top_k=top_k, token_budget=token_budget)

m1, m2, m3, m4, m5 = st.columns(5)
m1.metric("Segments", len(report.segments))
m2.metric("Slop & Risk Findings", report.total_findings)
m3.metric("Full Repo Tokens", f"~{packed.full_repo_tokens:,}")
m4.metric("Surgical Pack", f"~{packed.packed_tokens:,}")
m5.metric("Tokens Saved", f"{packed.reduction_pct:.1f}%")

triage_tab, inspect_tab, prompt_tab, nebius_tab = st.tabs(
    ["Priority Queue", "Segment Inspector", "Surgical Prompt (No API)", "Nebius Token Factory"]
)

with triage_tab:
    if report.test_result is not None:
        tr = report.test_result
        if tr.timed_out:
            st.error(f"Tests timed out after {tr.duration_seconds:.1f}s.")
        elif tr.passed:
            st.success(f"Isolated test run passed in {tr.duration_seconds:.2f}s.")
        else:
            st.warning(
                f"Tests failed ({len(tr.hits)} traceback hit(s) boosted failing segments to top priority)."
            )
            with st.expander("View test output"):
                st.code("\n".join(p for p in (tr.stdout, tr.stderr) if p), language="text")

    rows = [
        {
            "Tier": s.priority_tier,
            "Priority": s.priority_score,
            "Slop": s.slop_score,
            "Bug Risk": s.bug_risk_score,
            "Tokens": s.tokens_est,
            "Segment": s.id,
            "Lines": f"{s.start_line}-{s.end_line}",
            "Top Finding": s.findings[0].message if s.findings else "Clean",
        }
        for s in report.segments
    ]
    st.dataframe(rows, use_container_width=True, hide_index=True)

with inspect_tab:
    if not report.segments:
        st.info("No Python segments found in the target folder.")
    else:
        labels = [f"[{s.priority_tier} | {s.priority_score}] {s.id}" for s in report.segments]
        choice = st.selectbox("Select a segment", range(len(report.segments)), format_func=lambda i: labels[i])
        seg = report.segments[choice]

        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Priority", f"{seg.priority_score} ({seg.priority_tier})")
        c2.metric("Slop Score", seg.slop_score)
        c3.metric("Bug Risk", seg.bug_risk_score)
        c4.metric("Est. Tokens", seg.tokens_est)

        if seg.findings:
            st.subheader("Detected Slop & Risk Signals")
            for f in seg.findings:
                st.markdown(
                    f"- **Line {f.line}** `{f.category}:{f.code}` ({f.severity}, +{f.weight}) — "
                    f"{f.message}  \n  *Fix:* {f.suggestion}"
                )
        else:
            st.success("No slop or bug-risk findings detected in this segment.")

        st.subheader("Segment Source")
        st.code(seg.code, language="python")

with prompt_tab:
    st.write(
        f"Packed **{len(packed.selected_segments)}** top-priority segment(s) and "
        f"**{len(packed.dependency_stubs)}** signature-only dependency stub(s) "
        f"(**{packed.saved_tokens:,} tokens saved**, **{packed.reduction_pct:.1f}% reduction**)."
    )
    if packed.dependency_stubs:
        with st.expander("Signature-only dependency stubs included"):
            st.code("\n\n".join(s.signature for s in packed.dependency_stubs), language="python")

    st.code(packed.prompt, language="markdown")
    st.download_button(
        "Download surgical prompt (.md)",
        data=packed.prompt,
        file_name="codeaid-surgical-prompt.md",
        mime="text/markdown",
    )

with nebius_tab:
    cfg = load_provider_config()
    st.write(f"**Endpoint:** `{cfg.base_url}` | **Model:** `{cfg.model}`")
    if cfg.configured:
        st.success("Nebius API key detected. Ready to send ONLY the surgical prompt.")
    else:
        st.info(
            "Nebius API key is not set yet (`NEBIUS_API_KEY` empty). "
            "Use the **Surgical Prompt (No API)** tab today, or add `NEBIUS_API_KEY` to `.env` later."
        )

    if st.button("Run surgical diagnosis with Nebius"):
        with st.spinner("Sending minimal surgical prompt to Nebius Token Factory..."):
            resp = request_diagnosis(packed, cfg)
        if resp.ok:
            st.markdown(resp.content)
            if resp.prompt_tokens is not None:
                st.caption(
                    f"API usage — prompt: {resp.prompt_tokens} tokens, "
                    f"completion: {resp.completion_tokens} tokens."
                )
        elif resp.mode == "offline":
            st.info(resp.content)
        else:
            st.error(resp.content)
