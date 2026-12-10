"""AST-based Python segmenter and secret-safe repository file collector."""

from __future__ import annotations

import ast
import os
import re
from pathlib import Path

from codeaid.models import Segment

IGNORED_DIRS = {
    ".git",
    ".hg",
    ".svn",
    ".venv",
    "venv",
    "env",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    "node_modules",
    "dist",
    "build",
    ".eggs",
    ".tox",
}

SENSITIVE_SUFFIXES = {".pem", ".key", ".p12", ".pfx", ".crt", ".der"}
MAX_FILE_BYTES = 256 * 1024

SECRET_PATTERNS = [
    re.compile(r"(?i)(api[_-]?key|secret|token|password|passwd)\s*([:=])\s*(['\"])[^'\"\n]{6,}\3"),
    re.compile(r"\b(?:sk|pk|rk|ghp|gho|ghu|ghs|glpat)-[A-Za-z0-9_\-]{12,}\b"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\bAIza[0-9A-Za-z\-_]{30,}\b"),
]


def redact_secrets(text: str) -> str:
    """Mask likely credential literals before preparing LLM prompts."""
    redacted = text
    for pattern in SECRET_PATTERNS:
        if pattern.groups >= 3:
            redacted = pattern.sub(r"\1\2\3[REDACTED]\3", redacted)
        else:
            redacted = pattern.sub("[REDACTED]", redacted)
    return redacted


def estimate_tokens(text: str) -> int:
    """Fast dependency-free token estimate (~4 characters per token)."""
    if not text:
        return 0
    return max(1, (len(text) + 3) // 4)


def iter_python_files(root: Path) -> tuple[list[Path], int]:
    """Walk a project directory safely and return (python_files, skipped_count)."""
    root_resolved = root.resolve()
    py_files: list[Path] = []
    skipped = 0

    for dirpath, dirnames, filenames in os.walk(root_resolved):
        dirnames[:] = sorted(
            d for d in dirnames
            if d not in IGNORED_DIRS and not d.endswith(".egg-info")
        )
        for fname in sorted(filenames):
            fpath = Path(dirpath) / fname
            if fpath.is_symlink():
                try:
                    fpath.resolve().relative_to(root_resolved)
                except ValueError:
                    skipped += 1
                    continue

            if fname.startswith(".env") or fpath.suffix.lower() in SENSITIVE_SUFFIXES:
                skipped += 1
                continue

            if fpath.suffix != ".py":
                continue

            try:
                size = fpath.stat().st_size
            except OSError:
                skipped += 1
                continue

            if size > MAX_FILE_BYTES:
                skipped += 1
                continue

            py_files.append(fpath)

    return py_files, skipped


def _extract_signature(node: ast.AST) -> str:
    """Build a compact signature-only stub without body statements."""
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        prefix = "async def " if isinstance(node, ast.AsyncFunctionDef) else "def "
        args = ast.unparse(node.args)
        ret = f" -> {ast.unparse(node.returns)}" if node.returns else ""
        decs = "".join(f"@{ast.unparse(d)}\n" for d in node.decorator_list)
        return f"{decs}{prefix}{node.name}({args}){ret}: ..."
    if isinstance(node, ast.ClassDef):
        bases = ", ".join(ast.unparse(b) for b in node.bases)
        base_str = f"({bases})" if bases else ""
        return f"class {node.name}{base_str}: ..."
    return ""


def _collect_calls(node: ast.AST) -> list[str]:
    """Collect unique callee names referenced within an AST node."""
    calls: list[str] = []
    seen: set[str] = set()
    for child in ast.walk(node):
        if isinstance(child, ast.Call):
            name = ""
            if isinstance(child.func, ast.Name):
                name = child.func.id
            elif isinstance(child.func, ast.Attribute):
                name = child.func.attr
            if name and name not in seen:
                seen.add(name)
                calls.append(name)
    return calls


def _collect_imports(tree: ast.Module) -> list[str]:
    """Collect top-level imported symbol or module names for a file."""
    imports: list[str] = []
    for stmt in tree.body:
        if isinstance(stmt, ast.Import):
            for alias in stmt.names:
                imports.append(alias.asname or alias.name.split(".")[0])
        elif isinstance(stmt, ast.ImportFrom):
            for alias in stmt.names:
                if alias.name != "*":
                    imports.append(alias.asname or alias.name)
    return imports


def _is_docstring_expr(stmt: ast.stmt) -> bool:
    return (
        isinstance(stmt, ast.Expr)
        and isinstance(stmt.value, ast.Constant)
        and isinstance(stmt.value.value, str)
    )


def _slice_lines(lines: list[str], start: int, end: int) -> str:
    chunk = "\n".join(lines[start - 1 : end])
    return redact_secrets(chunk)


def segment_file(fpath: Path, root: Path) -> tuple[list[Segment], int, str | None]:
    """Parse one Python file into AST segments.

    Returns (segments, file_token_estimate, parse_error_or_none).
    """
    rel_path = fpath.resolve().relative_to(root.resolve()).as_posix()
    try:
        raw = fpath.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        return [], 0, f"{rel_path}: {type(exc).__name__}"

    file_tokens = estimate_tokens(raw)
    try:
        tree = ast.parse(raw, filename=rel_path)
    except SyntaxError as exc:
        # Preserve syntax-broken files as a P0-eligible module segment so bugs aren't hidden.
        safe_code = redact_secrets(raw)
        seg = Segment(
            id=f"{rel_path}::<syntax_error>",
            rel_path=rel_path,
            name="<syntax_error>",
            kind="module",
            start_line=1,
            end_line=max(1, len(raw.splitlines())),
            code=safe_code,
            signature=f"# SyntaxError at line {exc.lineno}: {exc.msg}",
            tokens_est=estimate_tokens(safe_code),
        )
        return [seg], file_tokens, f"{rel_path}:{exc.lineno}: {exc.msg}"

    lines = raw.splitlines()
    file_imports = _collect_imports(tree)
    segments: list[Segment] = []
    module_stmt_lines: list[tuple[int, int]] = []

    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            start = min([node.lineno, *(d.lineno for d in node.decorator_list)])
            end = node.end_lineno or node.lineno
            code = _slice_lines(lines, start, end)
            kind = "async_function" if isinstance(node, ast.AsyncFunctionDef) else "function"
            segments.append(
                Segment(
                    id=f"{rel_path}::{node.name}",
                    rel_path=rel_path,
                    name=node.name,
                    kind=kind,
                    start_line=start,
                    end_line=end,
                    code=code,
                    signature=_extract_signature(node),
                    calls=_collect_calls(node),
                    imports=file_imports,
                    tokens_est=estimate_tokens(code),
                )
            )
        elif isinstance(node, ast.ClassDef):
            methods = [
                child for child in node.body
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef))
            ]
            if not methods:
                start = min([node.lineno, *(d.lineno for d in node.decorator_list)])
                end = node.end_lineno or node.lineno
                code = _slice_lines(lines, start, end)
                segments.append(
                    Segment(
                        id=f"{rel_path}::{node.name}",
                        rel_path=rel_path,
                        name=node.name,
                        kind="class",
                        start_line=start,
                        end_line=end,
                        code=code,
                        signature=_extract_signature(node),
                        calls=_collect_calls(node),
                        imports=file_imports,
                        tokens_est=estimate_tokens(code),
                    )
                )
            else:
                for method in methods:
                    start = min([method.lineno, *(d.lineno for d in method.decorator_list)])
                    end = method.end_lineno or method.lineno
                    code = _slice_lines(lines, start, end)
                    qual = f"{node.name}.{method.name}"
                    segments.append(
                        Segment(
                            id=f"{rel_path}::{qual}",
                            rel_path=rel_path,
                            name=qual,
                            kind="method",
                            start_line=start,
                            end_line=end,
                            code=code,
                            signature=f"{_extract_signature(node)}\n  {_extract_signature(method)}",
                            calls=_collect_calls(method),
                            imports=file_imports,
                            tokens_est=estimate_tokens(code),
                        )
                    )
        elif not isinstance(node, (ast.Import, ast.ImportFrom)) and not _is_docstring_expr(node):
            end = node.end_lineno or node.lineno
            module_stmt_lines.append((node.lineno, end))

    if module_stmt_lines:
        start = module_stmt_lines[0][0]
        end = module_stmt_lines[-1][1]
        code = _slice_lines(lines, start, end)
        segments.append(
            Segment(
                id=f"{rel_path}::<module>",
                rel_path=rel_path,
                name="<module>",
                kind="module",
                start_line=start,
                end_line=end,
                code=code,
                signature=f"# module-level statements in {rel_path}",
                calls=_collect_calls(ast.Module(body=[
                    n for n in tree.body
                    if not isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Import, ast.ImportFrom))
                    and not _is_docstring_expr(n)
                ], type_ignores=[])),
                imports=file_imports,
                tokens_est=estimate_tokens(code),
            )
        )

    return segments, file_tokens, None


def segment_repository(root: Path) -> tuple[list[Segment], int, int, int, list[str]]:
    """Segment all Python files under `root`.

    Returns (segments, total_files, skipped_files, total_repo_tokens, parse_errors).
    """
    py_files, skipped = iter_python_files(root)
    all_segments: list[Segment] = []
    total_tokens = 0
    parse_errors: list[str] = []

    for fpath in py_files:
        segs, ftokens, err = segment_file(fpath, root)
        all_segments.extend(segs)
        total_tokens += ftokens
        if err:
            parse_errors.append(err)

    return all_segments, len(py_files), skipped, total_tokens, parse_errors
