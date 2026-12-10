"""Zero-token static AST analyzer for AI slop, bug risk, and priority scoring."""

from __future__ import annotations

import ast
import copy
import hashlib
import io
import re
import tokenize
from collections import defaultdict
from pathlib import Path

from codeaid.models import PriorityReport, Segment, SlopFinding, TestRunResult
from codeaid.segmenter import iter_python_files, segment_repository

COMMON_BUILTINS = {
    "list",
    "dict",
    "set",
    "str",
    "int",
    "float",
    "id",
    "type",
    "input",
    "sum",
    "len",
    "filter",
    "map",
    "open",
    "file",
}

AI_FILLER_COMMENT_RE = re.compile(
    r"^#\s*(?:"
    r"initialize\b|"
    r"return\s+the\b|"
    r"check\s+if\b|"
    r"loop\s+through\b|"
    r"iterate\s+over\b|"
    r"handle\s+(?:any\s+)?errors?\b|"
    r"perform\s+(?:the\s+)?\w+|"
    r"helper\s+function\b|"
    r"todo:\s*implement\b|"
    r"placeholder\b|"
    r"define\s+(?:the\s+)?\w+"
    r")",
    re.IGNORECASE,
)

TERMINATOR_STMTS = (ast.Return, ast.Raise, ast.Break, ast.Continue)
CONTROL_NODES = (ast.If, ast.For, ast.AsyncFor, ast.While, ast.With, ast.AsyncWith, ast.Try)


class _AstNormalizer(ast.NodeTransformer):
    """Strip identifier names and docstrings so copy-pasted AI functions hash identically."""

    def visit_Name(self, node: ast.Name) -> ast.AST:
        return ast.copy_location(ast.Name(id="VAR", ctx=node.ctx), node)

    def visit_arg(self, node: ast.arg) -> ast.AST:
        return ast.copy_location(ast.arg(arg="ARG", annotation=None, type_comment=None), node)

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.AST:
        body = _strip_leading_docstring(node.body)
        visited_body = [self.visit(stmt) for stmt in body]
        return ast.FunctionDef(
            name="FN",
            args=self.visit(node.args),
            body=visited_body,
            decorator_list=[],
            returns=None,
            type_comment=None,
            type_params=[],
        )

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> ast.AST:
        body = _strip_leading_docstring(node.body)
        visited_body = [self.visit(stmt) for stmt in body]
        return ast.AsyncFunctionDef(
            name="FN",
            args=self.visit(node.args),
            body=visited_body,
            decorator_list=[],
            returns=None,
            type_comment=None,
            type_params=[],
        )


def _strip_leading_docstring(body: list[ast.stmt]) -> list[ast.stmt]:
    if (
        body
        and isinstance(body[0], ast.Expr)
        and isinstance(body[0].value, ast.Constant)
        and isinstance(body[0].value.value, str)
    ):
        return body[1:]
    return body


def _normalized_body_hash(node: ast.FunctionDef | ast.AsyncFunctionDef) -> str | None:
    effective = _strip_leading_docstring(node.body)
    if len(effective) < 3:
        return None
    cloned = copy.deepcopy(node)
    normalized = _AstNormalizer().visit(ast.fix_missing_locations(cloned))
    if sum(1 for _ in ast.walk(normalized)) < 14:
        return None
    dumped = ast.dump(normalized, include_attributes=False)
    return hashlib.sha256(dumped.encode("utf-8")).hexdigest()[:16]


def _max_nesting_depth(node: ast.AST, depth: int = 0) -> int:
    best = depth
    for child in ast.iter_child_nodes(node):
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and child is not node:
            continue
        next_depth = depth + 1 if isinstance(child, CONTROL_NODES) else depth
        best = max(best, _max_nesting_depth(child, next_depth))
    return best


def _branch_complexity(node: ast.AST) -> int:
    score = 1
    for child in ast.walk(node):
        if isinstance(child, (ast.If, ast.For, ast.AsyncFor, ast.While, ast.ExceptHandler, ast.IfExp)):
            score += 1
        elif isinstance(child, ast.BoolOp):
            score += max(1, len(child.values) - 1)
    return score


def _collect_ai_comments(code: str, start_line: int) -> list[tuple[int, str]]:
    """Find AI-style filler comments using Python's tokenizer."""
    hits: list[tuple[int, str]] = []
    try:
        tokens = tokenize.generate_tokens(io.StringIO(code).readline)
        for tok in tokens:
            if tok.type == tokenize.COMMENT:
                text = tok.string.strip()
                if AI_FILLER_COMMENT_RE.match(text):
                    hits.append((start_line + tok.start[0] - 1, text))
    except tokenize.TokenError:
        pass
    return hits


def _is_trivial_swallow(handler: ast.ExceptHandler) -> bool:
    if not handler.body:
        return True
    if len(handler.body) > 2:
        return False
    for stmt in handler.body:
        if isinstance(stmt, ast.Pass):
            continue
        if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant) and stmt.value.value is Ellipsis:
            continue
        if isinstance(stmt, ast.Return) and (
            stmt.value is None or (isinstance(stmt.value, ast.Constant) and stmt.value.value is None)
        ):
            continue
        if (
            isinstance(stmt, ast.Expr)
            and isinstance(stmt.value, ast.Call)
            and isinstance(stmt.value.func, ast.Name)
            and stmt.value.func.id == "print"
        ):
            continue
        return False
    return True


def _check_unreachable(stmts: list[ast.stmt], findings: list[SlopFinding]) -> None:
    terminated = False
    for stmt in stmts:
        if terminated:
            findings.append(
                SlopFinding(
                    code="unreachable_code",
                    category="slop",
                    severity="high",
                    line=stmt.lineno,
                    weight=22,
                    message="Unreachable statement after return/raise/break/continue.",
                    suggestion="Delete the dead statement or fix the control-flow condition.",
                )
            )
            break
        if isinstance(stmt, TERMINATOR_STMTS):
            terminated = True
        for field_name in ("body", "orelse", "finalbody"):
            sub = getattr(stmt, field_name, None)
            if isinstance(sub, list):
                _check_unreachable(sub, findings)
        if isinstance(stmt, ast.Try):
            for handler in stmt.handlers:
                _check_unreachable(handler.body, findings)


BUILTIN_EXPR_CALLS = {
    "abs", "all", "any", "bool", "dict", "enumerate", "filter", "float",
    "int", "isinstance", "len", "list", "map", "max", "min", "range",
    "repr", "round", "set", "sorted", "str", "sum", "tuple", "zip",
}


def _check_passthrough_wrapper(node: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    dec_names = {
        d.id if isinstance(d, ast.Name) else getattr(d, "attr", "")
        for d in node.decorator_list
    }
    if dec_names & {"property", "abstractmethod", "overload"}:
        return False
    if node.name.startswith("__") and node.name.endswith("__"):
        return False
    body = _strip_leading_docstring(node.body)
    if len(body) != 1:
        return False
    stmt = body[0]
    call_node = None
    if isinstance(stmt, ast.Return) and isinstance(stmt.value, ast.Call):
        call_node = stmt.value
    elif isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call):
        call_node = stmt.value
    if call_node is None:
        return False
    # Ignore direct builtin expressions (e.g. `max(0, min(...))`) or method chains (e.g. `s.strip().upper()`).
    if isinstance(call_node.func, ast.Name) and call_node.func.id in BUILTIN_EXPR_CALLS:
        return False
    if isinstance(call_node.func, ast.Attribute) and isinstance(call_node.func.value, ast.Call):
        return False
    # Require forwarded args to be simple names/constants/attributes (not transformed sub-calls).
    for arg in (*call_node.args, *(kw.value for kw in call_node.keywords)):
        if isinstance(arg, ast.Call):
            return False
    return True


def _collect_local_unused_vars(node: ast.FunctionDef | ast.AsyncFunctionDef) -> list[tuple[str, int]]:
    """Find local variables assigned inside `node` and never loaded."""
    assigned: dict[str, int] = {}
    loaded: set[str] = set()

    def _walk_scope(stmts: list[ast.stmt]) -> None:
        for stmt in stmts:
            if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                # Still inspect nested scopes for Loads of outer variables.
                for sub in ast.walk(stmt):
                    if isinstance(sub, ast.Name) and isinstance(sub.ctx, ast.Load):
                        loaded.add(sub.id)
                continue

            if isinstance(stmt, ast.Assign):
                for target in stmt.targets:
                    if isinstance(target, ast.Name):
                        assigned.setdefault(target.id, target.lineno)
            elif isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name) and stmt.value is not None:
                assigned.setdefault(stmt.target.id, stmt.target.lineno)

            for child in ast.walk(stmt):
                if isinstance(child, ast.Name) and isinstance(child.ctx, (ast.Load, ast.Del)):
                    loaded.add(child.id)

    _walk_scope(node.body)
    unused: list[tuple[str, int]] = []
    for name, lineno in assigned.items():
        if name.startswith("_") or name in ("self", "cls"):
            continue
        if name not in loaded:
            unused.append((name, lineno))
    return unused


def _check_over_defensive_bool(node: ast.AST, findings: list[SlopFinding]) -> None:
    for child in ast.walk(node):
        if isinstance(child, ast.Compare):
            for comp in child.comparators:
                if isinstance(comp, ast.Constant) and comp.value in (True, False, None):
                    if any(isinstance(op, (ast.Eq, ast.NotEq)) for op in child.ops):
                        findings.append(
                            SlopFinding(
                                code="redundant_bool_or_none_eq",
                                category="slop",
                                severity="low",
                                line=child.lineno,
                                weight=8,
                                message="Redundant equality check against True/False/None.",
                                suggestion="Use `is None` / `is not None` or direct boolean truthiness.",
                            )
                        )
        elif isinstance(child, ast.If):
            if (
                len(child.body) == 1
                and len(child.orelse) == 1
                and isinstance(child.body[0], ast.Return)
                and isinstance(child.orelse[0], ast.Return)
                and isinstance(child.body[0].value, ast.Constant)
                and isinstance(child.orelse[0].value, ast.Constant)
                and isinstance(child.body[0].value.value, bool)
                and isinstance(child.orelse[0].value.value, bool)
            ):
                findings.append(
                    SlopFinding(
                        code="over_defensive_bool_return",
                        category="slop",
                        severity="low",
                        line=child.lineno,
                        weight=12,
                        message="Verbose `if ...: return True else: return False` block.",
                        suggestion="Replace with `return bool(<condition>)` or `return <condition>`.",
                    )
                )


def _analyze_function_node(
    node: ast.FunctionDef | ast.AsyncFunctionDef,
    seg: Segment,
) -> list[SlopFinding]:
    findings: list[SlopFinding] = []

    # 1. Mutable default arguments (high bug risk)
    all_defaults = [d for d in node.args.defaults if d is not None] + [
        d for d in node.args.kw_defaults if d is not None
    ]
    for default in all_defaults:
        is_mutable = isinstance(default, (ast.List, ast.Dict, ast.Set)) or (
            isinstance(default, ast.Call)
            and isinstance(default.func, ast.Name)
            and default.func.id in {"list", "dict", "set"}
        )
        if is_mutable:
            findings.append(
                SlopFinding(
                    code="mutable_default_arg",
                    category="bug_risk",
                    severity="high",
                    line=default.lineno,
                    weight=32,
                    message=f"Mutable default argument in `{node.name}` leaks state across calls.",
                    suggestion="Default to `None` and initialize inside the function body.",
                )
            )

    # 2. Shadowed builtins in parameters
    arg_names = [a.arg for a in (*node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs)]
    if node.args.vararg:
        arg_names.append(node.args.vararg.arg)
    if node.args.kwarg:
        arg_names.append(node.args.kwarg.arg)
    for arg_name in arg_names:
        if arg_name in COMMON_BUILTINS:
            findings.append(
                SlopFinding(
                    code="shadowed_builtin",
                    category="bug_risk",
                    severity="medium",
                    line=node.lineno,
                    weight=14,
                    message=f"Parameter `{arg_name}` shadows Python builtin `{arg_name}`.",
                    suggestion=f"Rename `{arg_name}` to a domain-specific parameter name.",
                )
            )

    # 3. Broad / bare except swallowing
    for child in ast.walk(node):
        if isinstance(child, ast.ExceptHandler):
            is_bare_or_broad = child.type is None or (
                isinstance(child.type, ast.Name) and child.type.id in {"Exception", "BaseException"}
            )
            if is_bare_or_broad and _is_trivial_swallow(child):
                findings.append(
                    SlopFinding(
                        code="swallowed_exception",
                        category="bug_risk",
                        severity="high",
                        line=child.lineno,
                        weight=28,
                        message="Broad `except` silently swallows errors without handling or re-raising.",
                        suggestion="Catch specific exceptions and surface or re-raise failures.",
                    )
                )

    # 4. Nesting & branch complexity
    nesting = _max_nesting_depth(node)
    if nesting >= 4:
        findings.append(
            SlopFinding(
                code="deep_nesting",
                category="bug_risk",
                severity="medium",
                line=node.lineno,
                weight=18,
                message=f"Deep control-flow nesting (depth {nesting}) increases bug risk.",
                suggestion="Flatten with early returns or extract cohesive helper logic.",
            )
        )

    complexity = _branch_complexity(node)
    if complexity >= 8:
        findings.append(
            SlopFinding(
                code="high_complexity",
                category="bug_risk",
                severity="medium",
                line=node.lineno,
                weight=16,
                message=f"High branch complexity ({complexity}) in `{node.name}`.",
                suggestion="Simplify branching or split distinct responsibilities.",
            )
        )

    if seg.line_count > 50:
        findings.append(
            SlopFinding(
                code="long_function",
                category="slop",
                severity="medium",
                line=node.lineno,
                weight=14,
                message=f"Oversized function ({seg.line_count} lines) inflates token usage.",
                suggestion="Break into focused units or trim redundant code.",
            )
        )

    # 5. Slop checks: unreachable code, unused locals, passthrough wrapper, filler comments, bool checks
    _check_unreachable(node.body, findings)

    for var_name, vline in _collect_local_unused_vars(node):
        findings.append(
            SlopFinding(
                code="unused_variable",
                category="slop",
                severity="medium",
                line=vline,
                weight=15,
                message=f"Unused local variable `{var_name}`.",
                suggestion=f"Remove `{var_name}` or use it where intended.",
            )
        )

    if _check_passthrough_wrapper(node):
        findings.append(
            SlopFinding(
                code="passthrough_wrapper",
                category="slop",
                severity="medium",
                line=node.lineno,
                weight=18,
                message=f"`{node.name}` is a trivial pass-through wrapper adding indirection.",
                suggestion="Inline the call site and delete the unnecessary wrapper.",
            )
        )

    for cline, ctext in _collect_ai_comments(seg.code, seg.start_line):
        findings.append(
            SlopFinding(
                code="ai_filler_comment",
                category="slop",
                severity="low",
                line=cline,
                weight=8,
                message=f"Redundant AI-style filler comment: `{ctext[:48]}`.",
                suggestion="Remove comments that merely narrate obvious syntax.",
            )
        )

    _check_over_defensive_bool(node, findings)
    return findings


def _find_unused_imports(tree: ast.Module, rel_path: str) -> list[SlopFinding]:
    """Detect unused top-level imports in non-__init__ files."""
    if Path(rel_path).name == "__init__.py":
        return []

    exported: set[str] = set()
    imported: dict[str, int] = {}
    used_names: set[str] = set()

    for stmt in tree.body:
        if isinstance(stmt, ast.Assign):
            for tgt in stmt.targets:
                if isinstance(tgt, ast.Name) and tgt.id == "__all__":
                    if isinstance(stmt.value, (ast.List, ast.Tuple, ast.Set)):
                        for elt in stmt.value.elts:
                            if isinstance(elt, ast.Constant) and isinstance(elt.value, str):
                                exported.add(elt.value)
        elif isinstance(stmt, ast.Import):
            for alias in stmt.names:
                bound = alias.asname or alias.name.split(".")[0]
                imported.setdefault(bound, stmt.lineno)
        elif isinstance(stmt, ast.ImportFrom):
            if stmt.module == "__future__":
                continue
            for alias in stmt.names:
                if alias.name == "*":
                    continue
                bound = alias.asname or alias.name
                imported.setdefault(bound, stmt.lineno)

    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            continue
        if isinstance(node, ast.Name):
            used_names.add(node.id)
        elif isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            used_names.add(node.value.id)

    findings: list[SlopFinding] = []
    for name, lineno in imported.items():
        if name not in used_names and name not in exported and not name.startswith("_"):
            findings.append(
                SlopFinding(
                    code="unused_import",
                    category="slop",
                    severity="low",
                    line=lineno,
                    weight=10,
                    message=f"Unused import `{name}`.",
                    suggestion=f"Remove unused import `{name}`.",
                )
            )
    return findings


def _priority_tier(score: int) -> str:
    if score >= 65:
        return "P0"
    if score >= 40:
        return "P1"
    if score >= 18:
        return "P2"
    return "P3"


def analyze_repository(
    root: Path,
    test_result: TestRunResult | None = None,
) -> PriorityReport:
    """Segment a Python project and score every segment for slop and bug risk (0 LLM tokens)."""
    root_resolved = root.resolve()
    segments, total_files, skipped_files, total_repo_tokens, parse_errors = segment_repository(root_resolved)

    # Parse files once for AST inspection & duplicate detection
    py_files, _ = iter_python_files(root_resolved)
    ast_nodes_by_id: dict[str, ast.FunctionDef | ast.AsyncFunctionDef] = {}
    unused_imports_by_file: dict[str, list[SlopFinding]] = {}
    dup_groups: dict[str, list[str]] = defaultdict(list)

    for fpath in py_files:
        rel_path = fpath.resolve().relative_to(root_resolved).as_posix()
        try:
            raw = fpath.read_text(encoding="utf-8")
            tree = ast.parse(raw, filename=rel_path)
        except (OSError, UnicodeDecodeError, SyntaxError):
            continue

        unused_imports = _find_unused_imports(tree, rel_path)
        if unused_imports:
            unused_imports_by_file[rel_path] = unused_imports

        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                seg_id = f"{rel_path}::{node.name}"
                ast_nodes_by_id[seg_id] = node
                h = _normalized_body_hash(node)
                if h:
                    dup_groups[h].append(seg_id)
            elif isinstance(node, ast.ClassDef):
                for child in node.body:
                    if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        seg_id = f"{rel_path}::{node.name}.{child.name}"
                        ast_nodes_by_id[seg_id] = child
                        h = _normalized_body_hash(child)
                        if h:
                            dup_groups[h].append(seg_id)

    duplicate_ids: dict[str, list[str]] = {}
    for seg_ids in dup_groups.values():
        if len(seg_ids) > 1:
            for sid in seg_ids:
                duplicate_ids[sid] = [other for other in seg_ids if other != sid]

    # Index segments by file so file-level findings attach cleanly
    segs_by_file: dict[str, list[Segment]] = defaultdict(list)
    for seg in segments:
        segs_by_file[seg.rel_path].append(seg)

    for seg in segments:
        if seg.name == "<syntax_error>":
            seg.findings.append(
                SlopFinding(
                    code="syntax_error",
                    category="bug_risk",
                    severity="critical",
                    line=1,
                    weight=85,
                    message="Python syntax error prevents module execution.",
                    suggestion="Fix the syntax error before running downstream checks.",
                )
            )
        elif seg.id in ast_nodes_by_id:
            seg.findings.extend(_analyze_function_node(ast_nodes_by_id[seg.id], seg))
            if seg.id in duplicate_ids:
                peers = ", ".join(duplicate_ids[seg.id][:2])
                seg.findings.append(
                    SlopFinding(
                        code="duplicate_logic",
                        category="slop",
                        severity="medium",
                        line=seg.start_line,
                        weight=24,
                        message=f"Structural duplicate of `{peers}` (typical AI copy-paste bloat).",
                        suggestion="Consolidate into one shared parameterized helper.",
                    )
                )

    # Attach file-level unused imports to <module> if present, else first segment in that file
    for rel_path, imp_findings in unused_imports_by_file.items():
        file_segs = segs_by_file.get(rel_path, [])
        if not file_segs:
            continue
        target = next((s for s in file_segs if s.name == "<module>"), file_segs[0])
        target.findings.extend(imp_findings)

    # Apply failing test traceback hits (and propagate from failing tests to called production segments)
    if test_result and not test_result.passed:
        def _is_test_seg(seg: Segment) -> bool:
            name = Path(seg.rel_path).name
            return (
                seg.rel_path.startswith("tests/")
                or "/tests/" in seg.rel_path
                or name.startswith("test_")
                or name.endswith("_test.py")
            )

        prod_by_short_name: dict[str, list[Segment]] = defaultdict(list)
        for seg in segments:
            if not _is_test_seg(seg):
                prod_by_short_name[seg.name.split(".")[-1]].append(seg)

        propagated_ids: set[str] = set()
        for hit in test_result.hits:
            file_segs = segs_by_file.get(hit.rel_path, [])
            if not file_segs:
                continue
            matched_direct = False
            if hit.line is not None:
                for seg in file_segs:
                    if seg.start_line <= hit.line <= seg.end_line:
                        matched_direct = True
                        if _is_test_seg(seg):
                            seg.test_boost = max(seg.test_boost, 12)
                            for callee in seg.calls:
                                for target_seg in prod_by_short_name.get(callee, []):
                                    if target_seg.id in propagated_ids:
                                        continue
                                    propagated_ids.add(target_seg.id)
                                    target_seg.test_boost = max(target_seg.test_boost, 42)
                                    target_seg.findings.append(
                                        SlopFinding(
                                            code="failing_test_callee",
                                            category="test_failure",
                                            severity="critical",
                                            line=target_seg.start_line,
                                            weight=42,
                                            message=f"Called by failing test `{seg.name}` ({hit.rel_path}:{hit.line}).",
                                            suggestion="Inspect and fix root behavior in this segment first.",
                                        )
                                    )
                        else:
                            seg.test_boost = max(seg.test_boost, 45)
                            seg.findings.append(
                                SlopFinding(
                                    code="traceback_hit",
                                    category="test_failure",
                                    severity="critical",
                                    line=hit.line,
                                    weight=45,
                                    message=f"Failing test traceback hits line {hit.line}"
                                    + (f" ({hit.test_name})" if hit.test_name else "."),
                                    suggestion="Inspect failing assertion and fix logic in this segment first.",
                                )
                            )
            if not matched_direct:
                if not _is_test_seg(file_segs[0]):
                    file_segs[0].test_boost = max(file_segs[0].test_boost, 18)

    # Compute final bounded scores & sort descending by priority
    for seg in segments:
        seg.slop_score = min(100, sum(f.weight for f in seg.findings if f.category == "slop"))
        seg.bug_risk_score = min(
            100,
            sum(f.weight for f in seg.findings if f.category in ("bug_risk", "test_failure")),
        )
        raw_priority = round(seg.slop_score * 0.7 + seg.bug_risk_score * 0.85 + seg.test_boost * 0.5)
        seg.priority_score = min(100, int(raw_priority))
        seg.priority_tier = _priority_tier(seg.priority_score)

    segments.sort(
        key=lambda s: (s.priority_score, s.bug_risk_score, s.slop_score, -s.tokens_est),
        reverse=True,
    )

    return PriorityReport(
        root_path=str(root_resolved),
        total_files=total_files,
        skipped_files=skipped_files,
        total_repo_tokens=total_repo_tokens,
        segments=segments,
        test_result=test_result,
        parse_errors=parse_errors,
    )
