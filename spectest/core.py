from __future__ import annotations

import hashlib
import json
import math
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from functools import lru_cache, partial
from pathlib import Path
from typing import Any

from .errors import FieldLayoutMismatch, JobError
from .itp_schedule import admitted_instance, decision_itp_task
from .modes import (
    execution_semantics,
    normalize_execution_strategy,
    vc_label,
)
from .verdict import CASE_STATUSES, _executor_result, _executor_target_layout

COQ_VERSION_RE = re.compile(r"\bversion 8\.20\.1(?=\s|$)")
_C_SOURCE_ENCODINGS = ("utf-8-sig", "gb18030")
_C_COMMENT_PATTERN = r"/\*.*?\*/|//[^\n]*(?:\n|$)"
_C_LEXICAL_TRIVIA = re.compile(
    r"""(?:'(?:\\.|[^'\\\n])*'|"(?:\\.|[^"\\\n])*"|"""
    + _C_COMMENT_PATTERN + r")",
    re.DOTALL,
)


def _qcp_comments(text: str):
    """Yield annotation comments without interpreting ordinary comment contents."""
    for match in re.finditer(_C_COMMENT_PATTERN, text, re.DOTALL):
        if match.group().startswith("/*@"):
            yield match, match.group()[3:-2]


def _read_source_snapshot(path: Path) -> tuple[str, str]:
    """Decode C sources without silently replacing specification text.

    QCIP corpora contain both UTF-8 and legacy GBK-family source files.
    GB18030 is a strict superset of GBK, so it is a deterministic fallback
    after UTF-8 while still rejecting byte streams that are valid in neither
    encoding.
    """

    resolved = path.expanduser().resolve()
    try:
        data = resolved.read_bytes()
    except OSError as error:
        raise JobError(f"cannot read source {resolved}: {error}") from error
    failures: list[str] = []
    for encoding in _C_SOURCE_ENCODINGS:
        try:
            return data.decode(encoding), hashlib.sha256(data).hexdigest()
        except UnicodeDecodeError as error:
            failures.append(f"{encoding}: byte {error.start}")
    raise JobError(
        f"cannot decode source {resolved}; tried "
        + ", ".join(_C_SOURCE_ENCODINGS)
        + " ("
        + "; ".join(failures)
        + ")"
    )


def read_source_text(path: Path) -> str:
    return _read_source_snapshot(path)[0]


def prepared_guard_activation(job, binary_sha256):
    context = job.get("field_layout_context")
    if isinstance(context, dict) and "guard_projection" in context:
        from .layout_guards import guard_activation
        return guard_activation(context["guard_projection"], binary_sha256)
    return "", []


def qcp_annotations(source: str, *, include_line: bool = False):
    """Yield QCP annotations while skipping ordinary comments and C literals."""
    tokens = re.finditer(
        _C_COMMENT_PATTERN + r"""|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'""",
        source, re.DOTALL,
    )
    prefixes = ("/*@", "//@") if include_line else ("/*@",)
    return (token for token in tokens if token[0].startswith(prefixes))


def extern_declarations(source: str):
    """Yield parenthesized declarations from QCP's shared Extern syntax."""
    prefix = re.compile(
        r"\s*Extern\b(?:[ \t]+(?:Coq|Lean|Isabelle)\b)?\s*(?:Field\s*)?(?=\()"
    )
    for token in qcp_annotations(source, include_line=True):
        comment = token[0]
        body = comment[3:-2] if comment.startswith("/*@") else comment[3:]
        match = prefix.match(body)
        if match:
            yield body[match.end() :]


def _relocate_strategy_includes(source: str, original: Path) -> str:
    """Preserve source-relative strategy imports after moving a translation unit."""
    pattern = re.compile(r'(/\*@\s*include\s+strategies\s+")([^"\n]+)("\s*\*/)', re.IGNORECASE)

    def replace(match: re.Match[str]) -> str:
        path = Path(match.group(2))
        if path.is_absolute():
            return match.group(0)
        resolved = (original.parent / path).resolve()
        if not resolved.is_file():
            return match.group(0)
        return match.group(1) + str(resolved) + match.group(3)

    return pattern.sub(replace, source)


def _function_definitions(source: str, function: str):
    # Find declarators at file scope. Mask trivia and literals without moving
    # offsets so callers can retrieve the original parameter and annotation text.
    ignored = (
        _C_COMMENT_PATTERN
        + r"""|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'"""
        + r"|^[ \t]*#(?:\\\r?\n|[^\n])*"
    )
    code = re.sub(ignored, lambda m: " " * len(m[0]), source, flags=re.DOTALL | re.MULTILINE)
    heads_and_braces = re.compile(
        rf"(?P<head>\b{re.escape(function)}\s*\([^;{{}}]*\))\s*(?P<body>{{)|[{{}}]"
    )
    depth = 0
    for match in heads_and_braces.finditer(code):
        if match["body"] and depth == 0:
            yield match
        depth += 1 if match[0].endswith("{") else -1


def attach_spec_to_source(source: str, spec: str, function: str) -> str:
    """Attach a separate full QCP spec to one C function definition.

    Some workflows keep implementation and specification as separate inputs.
    QCP consumes one annotated translation unit, so this deterministic adapter
    performs the mechanical assembly before analysis or execution.
    """

    if _NAME_RE.fullmatch(function) is None:
        raise JobError(f"invalid C function name: {function!r}")
    stripped = spec.strip()
    if not stripped:
        raise JobError("spec file is empty")
    full_comment = re.fullmatch(r"/\*@(?P<body>.*?)\*/", stripped, re.DOTALL)
    if full_comment is not None:
        body = full_comment.group("body").strip()
    else:
        if "/*" in stripped or "*/" in stripped:
            raise JobError(
                "separate spec must be a raw QCP body or one complete /*@ ... */ block"
            )
        body = stripped
    if re.search(r"\bRequire\b", body) is None:
        raise JobError("separate spec has no Require clause")
    if re.search(r"\bEnsure\b", body) is None:
        raise JobError("separate spec has no Ensure clause")

    matches = list(_function_definitions(source, function))
    if len(matches) != 1:
        raise JobError(
            f"expected exactly one definition of function {function!r}, "
            f"found {len(matches)}"
        )
    match = matches[0]
    if any(
        re.search(r"\bRequire\b", body)
        for _, body in _qcp_comments(source[match.end("head") : match.start("body")])
    ):
        raise JobError(
            f"function {function!r} already has a full QCP spec; "
            "do not also pass spec_file"
        )
    annotation = f"\n/*@ {body}\n*/"
    insertion = match.end("head")
    return source[:insertion] + annotation + source[insertion:]


_NAME_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\Z")
_LOGIC_NAME_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*(?:::[A-Za-z_][A-Za-z0-9_]*)*\Z")
_FORBIDDEN_EXPR_PARTS = (
    "/*",
    "*/",
    "//",
    ";",
    "\x00",
)


@dataclass(frozen=True)
class QcpConfig:
    qcip_root: Path
    binary: Path
    include_dirs: tuple[Path, ...]
    timeout_seconds: float
    call_vc: bool
    assertion_vc: bool
    invariant_vc: bool
    instance_trace: bool
    loop_unroll_limit: int
    call_depth_limit: int
    architecture_bits: int
    execution_strategy: str = "inline"


@dataclass(frozen=True)
class WithAnalysis:
    values: dict[str, str | None]
    types: tuple[tuple[str, str | None], ...]
    derived: dict[str, str]


@dataclass(frozen=True)
class SpecCandidate:
    start: int
    end: int
    body: str
    parameters: str
    name: str | None
    derived_by: str | None


@dataclass(frozen=True)
class CParameter:
    name: str
    declaration: str
    pointer_like: bool


@dataclass(frozen=True)
class BindCase:
    case_id: str
    arguments: dict[str, Any]
    values: dict[str, Any]
    types: dict[str, Any]
    spec: str | None
    memory: list[dict[str, Any]] | None = None
    externals: dict[str, str] | None = None


def bundled_qcip_root() -> Path:
    """Return the relocatable QCIP runtime shipped beside the Python package."""

    return Path(__file__).resolve().parents[1] / "runtime" / "qcip"


def bundled_qcp_binary() -> Path:
    """Return the modified QCP executor shipped beside the Python package."""

    return Path(__file__).resolve().parents[1] / "bin" / "tespec-symexec"


def _require_object(value: Any, label: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise JobError(f"{label} must be a JSON object")
    return value


def _resolve(base: Path, raw: str, label: str) -> Path:
    if not isinstance(raw, str) or not raw:
        raise JobError(f"{label} must be a non-empty path string")
    path = Path(raw).expanduser()
    if not path.is_absolute():
        path = base / path
    return path.resolve()


def _validate_expression(expression: Any, variable: str) -> str:
    if not isinstance(expression, str):
        raise JobError(f"binding {variable!r} must be a QCP expression string")
    expression = expression.strip()
    if not expression or len(expression) > 16384:
        raise JobError(f"binding {variable!r} is empty or too long")
    if any(part in expression for part in _FORBIDDEN_EXPR_PARTS):
        raise JobError(f"binding {variable!r} contains forbidden syntax")
    pairs = {")": "(", "]": "[", "}": "{"}
    stack: list[str] = []
    quote: str | None = None
    escaped = False
    for char in expression:
        if quote is not None:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                quote = None
            continue
        if char in "\"'":
            quote = char
            continue
        if char in "([{":
            stack.append(char)
        elif char in ")]}" and (not stack or stack.pop() != pairs[char]):
            raise JobError(f"binding {variable!r} has unbalanced delimiters")
    if stack or quote is not None:
        raise JobError(f"binding {variable!r} has unbalanced delimiters")
    return expression


def _normalize_type(logic_type: str | None) -> str | None:
    if logic_type is None:
        return None
    return " ".join(logic_type.split())


def _validate_logic_type(logic_type: Any, label: str) -> str:
    if not isinstance(logic_type, str) or not logic_type.strip():
        raise JobError(f"{label} must be a non-empty Coq/QCP type")
    normalized = _normalize_type(logic_type)
    assert normalized is not None
    if len(normalized) > 4096 or any(
        part in normalized for part in _FORBIDDEN_EXPR_PARTS
    ):
        raise JobError(f"{label} contains unsafe type syntax")
    # Reuse the delimiter/quote validator without imposing a closed set of
    # type constructors.  QCP remains the authority for the actual Coq type.
    _validate_expression(normalized, label)
    return normalized


def _strip_outer_parentheses(value: str) -> str:
    value = value.strip()
    while value.startswith("(") and value.endswith(")"):
        depth = 0
        closes_at_end = False
        for index, char in enumerate(value):
            if char == "(":
                depth += 1
            elif char == ")":
                depth -= 1
                if depth == 0:
                    closes_at_end = index == len(value) - 1
                    break
        if not closes_at_end:
            break
        value = value[1:-1].strip()
    return value


def _list_element_type(logic_type: str | None) -> str | None:
    normalized = _normalize_type(logic_type)
    if normalized is None:
        return None
    normalized = _strip_outer_parentheses(normalized)
    match = re.fullmatch(r"list\s+(.+)", normalized)
    return _strip_outer_parentheses(match.group(1)) if match is not None else None


def _is_symbolic_binding(value: Any) -> bool:
    return isinstance(value, dict) and value == {"symbolic": True}


def _format_qcp_list(items: list[str]) -> str:
    """Build a nested QCP list in linear time."""

    return "".join(f"cons({item}, " for item in items) + "nil" + ")" * len(items)


def _format_native_binding(value: Any, logic_type: str | None, variable: str) -> str:
    if isinstance(value, dict):
        if set(value) == {"repeat", "count"}:
            element_type = _list_element_type(logic_type)
            if element_type is None:
                raise JobError(
                    f"binding {variable!r}: repeat/count requires a declared 'list T' type"
                )
            count = value["count"]
            if isinstance(count, bool) or not isinstance(count, int) or count < 0:
                raise JobError(
                    f"binding {variable!r}: repeat count must be a non-negative integer"
                )
            if count > 100000:
                raise JobError(
                    f"binding {variable!r}: repeat count exceeds the 100000 element limit"
                )
            item_expression = _format_native_binding(
                value["repeat"], element_type, f"{variable}.repeat"
            )
            return _format_qcp_list([item_expression] * count)
        if set(value) == {"qcp"}:
            return _validate_expression(value["qcp"], variable)
        if set(value) == {"type", "qcp"}:
            _validate_logic_type(value["type"], f"binding {variable!r} type")
            return _validate_expression(value["qcp"], variable)
        if set(value) == {"type", "value"}:
            explicit_type = _validate_logic_type(
                value["type"], f"binding {variable!r} type"
            )
            return _format_native_binding(value["value"], explicit_type, variable)
        allowed_constructor_keys = {"ctor", "args", "type_args"}
        if "ctor" in value and set(value) <= allowed_constructor_keys:
            constructor = value["ctor"]
            if (
                not isinstance(constructor, str)
                or _LOGIC_NAME_RE.fullmatch(constructor) is None
            ):
                raise JobError(f"binding {variable!r}: ctor must be a QCP logic name")
            arguments = value.get("args", [])
            if not isinstance(arguments, list):
                raise JobError(
                    f"binding {variable!r}: constructor args must be an array"
                )
            raw_type_arguments = value.get("type_args", [])
            if not isinstance(raw_type_arguments, list):
                raise JobError(
                    f"binding {variable!r}: constructor type_args must be an array"
                )
            for index, item in enumerate(raw_type_arguments):
                _validate_logic_type(
                    item, f"binding {variable!r} constructor type_args[{index}]"
                )
            head = constructor
            # Type arguments are metadata for validating/documenting the
            # constructor tree.  QCP's C-assertion parser infers them from the
            # bound With type and does not accept the strategy-DSL `f{T}(...)`
            # spelling here.
            if not arguments:
                return head
            formatted_arguments = [
                _format_native_binding(item, None, f"{variable}.{constructor}[{index}]")
                for index, item in enumerate(arguments)
            ]
            return f"{head}({', '.join(formatted_arguments)})"
        raise JobError(
            f"binding {variable!r} object form must be raw/typed QCP, "
            "a typed value, {'repeat': value, 'count': n}, or "
            "{'ctor': C, 'args': [...], 'type_args': [...]}"
        )
    if isinstance(value, str):
        return _validate_expression(value, variable)
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)) and logic_type in {"fp32", "fp64"}:
        if not math.isfinite(value):
            raise JobError(
                f"binding {variable!r}: use an explicit QCP term for NaN or infinity"
            )
        # Serialization only: floating evaluation remains in the executor.
        literal = str(value) if isinstance(value, float) else f"{value}.0"
        return f"{logic_type}({literal})"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, list):
        element_type = _list_element_type(logic_type)
        if element_type is None:
            raise JobError(
                f"binding {variable!r}: JSON arrays require a declared 'list T' type"
            )
        items = [
            _format_native_binding(item, element_type, f"{variable}[{index}]")
            for index, item in enumerate(value)
        ]
        return _format_qcp_list(items)
    raise JobError(
        f"binding {variable!r} must be an integer, boolean, typed list, "
        "generic constructor, or QCP expression"
    )


def _spec_header(spec_body: str) -> tuple[str | None, str | None]:
    markers = [
        match.start()
        for match in (
            re.search(r"\bDeclare\b", spec_body),
            re.search(r"\bWith\b", spec_body),
            re.search(r"\bRequire\b", spec_body),
        )
        if match is not None
    ]
    header = spec_body[: min(markers)].strip() if markers else spec_body.strip()
    if not header:
        return None, None
    match = re.fullmatch(
        r"(?P<name>[A-Za-z_][A-Za-z0-9_]*)"
        r"(?:\s*<=\s*(?P<base>[A-Za-z_][A-Za-z0-9_]*))?",
        header,
    )
    if match is None:
        raise JobError(f"cannot parse function spec header: {header!r}")
    return match.group("name"), match.group("base")


@lru_cache(maxsize=32)
def _code_positions(source: str) -> str:
    """Mask non-code tokens while retaining offsets into the original file."""
    return _C_LEXICAL_TRIVIA.sub(lambda m: " " * len(m[0]), source)


def _function_specs(source: str, function: str) -> list[SpecCandidate]:
    if _NAME_RE.fullmatch(function) is None:
        raise JobError(f"invalid C function name: {function!r}")
    # A call in a prose example can precede the real declaration, with
    # further parentheses in its imports or annotations. Match each header
    # independently and consume exactly its balanced parameter list.
    code = _code_positions(source)
    candidates: list[SpecCandidate] = []
    for header in re.finditer(rf"\b{re.escape(function)}\s*\(", code):
        try:
            parameters, start = _consume_balanced(code, header.end() - 1, "(", ")")
        except JobError:
            continue
        end = re.compile(r"\s*[;{]").match(code, start)
        if end is None:
            continue
        for comment, body in _qcp_comments(source[start : end.end() - 1]):
            if re.search(r"\bRequire\b", body) is None:
                continue
            if re.search(r"\bEnsure\b", body) is None:
                raise JobError(f"spec for {function!r} has Require but no Ensure")
            name, derived_by = _spec_header(body)
            candidates.append(
                SpecCandidate(
                    start=start + comment.start(),
                    end=start + comment.end(),
                    body=body,
                    parameters=parameters,
                    name=name,
                    derived_by=derived_by,
                )
            )
    return candidates


def _find_function_spec(
    source: str, function: str, spec_name: str | None = None
) -> SpecCandidate:
    all_candidates = _function_specs(source, function)
    candidates = all_candidates
    if spec_name is not None:
        if _NAME_RE.fullmatch(spec_name) is None:
            raise JobError(f"invalid spec name: {spec_name!r}")
        candidates = [item for item in candidates if item.name == spec_name]
    if len(candidates) != 1:
        available = sorted(
            "<unnamed>" if item.name is None else item.name for item in all_candidates
        )
        raise JobError(
            f"expected exactly one full spec for function {function!r}"
            + (f" named {spec_name!r}" if spec_name is not None else "")
            + f", found {len(candidates)}; available: "
            + (", ".join(available) if available else "none")
        )
    return candidates[0]


def _consume_balanced(
    text: str, start: int, opening: str, closing: str
) -> tuple[str, int]:
    if start >= len(text) or text[start] != opening:
        raise JobError(f"expected {opening!r} in With clause")
    depth = 0
    for index in range(start, len(text)):
        char = text[index]
        if char == opening:
            depth += 1
        elif char == closing:
            depth -= 1
            if depth == 0:
                return text[start + 1 : index], index + 1
    raise JobError(f"unclosed {opening!r} group in With clause")


def _top_level_colon(text: str) -> int | None:
    depths = {"(": 0, "[": 0, "{": 0}
    closing = {")": "(", "]": "[", "}": "{"}
    for index, char in enumerate(text):
        if char in depths:
            depths[char] += 1
        elif char in closing:
            depths[closing[char]] -= 1
        elif char == ":" and not any(depths.values()):
            if text.startswith("::", index) or (index and text[index - 1] == ":"):
                continue
            return index
    return None


def _split_top_level(text: str, separator: str) -> list[str]:
    parts: list[str] = []
    start = 0
    depths = {"(": 0, "[": 0, "{": 0}
    closing = {")": "(", "]": "[", "}": "{"}
    index = 0
    while index < len(text):
        char = text[index]
        if char in depths:
            depths[char] += 1
        elif char in closing:
            depths[closing[char]] -= 1
        elif not any(depths.values()) and text.startswith(separator, index):
            parts.append(text[start:index].strip())
            index += len(separator)
            start = index
            continue
        index += 1
    parts.append(text[start:].strip())
    return parts


_C_DECLARATION_QUALIFIERS = {
    "const",
    "restrict",
    "volatile",
    "_Atomic",
    "signed",
    "unsigned",
    "short",
    "long",
    "void",
    "char",
    "int",
    "float",
    "double",
    "struct",
    "union",
    "enum",
}


def _c_parameters(candidate: SpecCandidate) -> tuple[CParameter, ...]:
    text = candidate.parameters.strip()
    if not text or text == "void":
        return ()
    parameters: list[CParameter] = []
    for index, declaration in enumerate(_split_top_level(text, ",")):
        declaration = declaration.strip()
        if not declaration:
            raise JobError(f"empty C parameter declaration at position {index + 1}")
        if declaration == "...":
            raise JobError("variadic target functions cannot be concretely bound")

        function_pointer = re.search(
            r"\(\s*\*\s*(?:const\s+|restrict\s+|volatile\s+)*"
            r"(?P<name>[A-Za-z_][A-Za-z0-9_]*)\s*\)",
            declaration,
        )
        if function_pointer is not None:
            name = function_pointer.group("name")
        else:
            match = re.search(
                r"(?P<name>[A-Za-z_][A-Za-z0-9_]*)"
                r"\s*(?:\[[^\]]*\]\s*)*\Z",
                declaration,
                re.DOTALL,
            )
            if match is None or match.group("name") in _C_DECLARATION_QUALIFIERS:
                raise JobError(
                    "cannot identify the name of C parameter "
                    f"{declaration!r} at position {index + 1}"
                )
            name = match.group("name")
        if any(item.name == name for item in parameters):
            raise JobError(f"duplicate C parameter name: {name}")
        parameters.append(
            CParameter(
                name=name,
                declaration=" ".join(declaration.split()),
                pointer_like=(
                    "*" in declaration
                    or "[" in declaration
                    or function_pointer is not None
                ),
            )
        )
    return tuple(parameters)


_QUOTED_INCLUDE_RE = re.compile(r'(?m)^\s*#\s*include\s*"(?P<path>[^"\r\n]+)"')


def source_with_local_includes(
    source_path: Path,
    include_dirs: tuple[Path, ...] | list[Path] = (),
    *,
    primary_source: str | None = None,
    ordered: bool = False,
) -> str:
    """Collect a source and recursively reachable quoted headers for analysis.

    This is intentionally a read-only signature view.  The generated test
    source remains unchanged and QCP performs its own preprocessing.
    """

    source_path = source_path.expanduser().resolve()
    roots = tuple(Path(item).expanduser().resolve() for item in include_dirs)
    seen: set[Path] = set()
    chunks: list[str] = []
    total_bytes = 0

    def visit(path: Path, supplied: str | None = None) -> None:
        nonlocal total_bytes
        resolved = path.resolve()
        if resolved in seen:
            return
        if len(seen) >= 512:
            raise JobError("local include analysis exceeded 512 files")
        seen.add(resolved)
        try:
            text = supplied if supplied is not None else read_source_text(resolved)
        except OSError as error:
            raise JobError(f"cannot read source/include {resolved}: {error}") from error
        total_bytes += len(text.encode("utf-8", errors="replace"))
        if total_bytes > 16 * 1024 * 1024:
            raise JobError("local include analysis exceeded 16 MiB")
        chunks.append(f"\n/* qcp-spectest source: {resolved} */\n" + ("" if ordered else text))
        cursor = 0

        for match in _QUOTED_INCLUDE_RE.finditer(text):
            relative = Path(match.group("path"))
            candidates = (
                resolved.parent / relative,
                # Some generated QCIP OUTPUT sources retain a worktree-relative
                # path while copying the referenced header beside the source.
                resolved.parent / relative.name,
            ) + tuple(root / relative for root in roots)
            included = next(
                (
                    candidate.resolve()
                    for candidate in candidates
                    if candidate.is_file()
                ),
                None,
            )
            # Missing headers are left to QCP's own preprocessor.  They may be
            # system/provider headers irrelevant to With type inference.
            if included is not None:
                if ordered:
                    chunks.append(text[cursor:match.start()])
                    cursor = match.end()
                visit(included)
        if ordered:
            chunks.append(text[cursor:])

    visit(source_path, primary_source)
    return "\n".join(chunks)


class _LogicSignatures(dict):
    """Argument types plus the information needed to build closed input terms."""

    def __init__(self, builtins):
        super().__init__(builtins)
        self.generic: set[tuple[str, int]] = set()
        self.parameters: dict[str, frozenset[str]] = {}
        self.producers: dict[str, list[tuple[str, tuple[str, ...]]]] = {}


def _extern_logic_signatures(source: str) -> _LogicSignatures:
    signatures = _LogicSignatures(
        {
            "IntArray::full": ("Z", "Z", "list Z"),
            "IntArray::seg": ("Z", "Z", "Z", "list Z"),
            "UIntArray::full": ("Z", "Z", "list Z"),
            "CharArray::full": ("Z", "Z", "list Z"),
            "LongArray::full": ("Z", "Z", "list Z"),
            "sll": ("Z", "list Z"),
        }
    )
    for body in extern_declarations(source):
        index = 0
        while index < len(body):
            if body[index] != "(":
                index += 1
                continue
            declaration, index = _consume_balanced(body, index, "(", ")")
            colon = _top_level_colon(declaration)
            if colon is None:
                continue
            raw_names = declaration[:colon].strip()
            raw_type = declaration[colon + 1 :].strip()
            names = re.findall(
                r"[A-Za-z_][A-Za-z0-9_]*(?:::[A-Za-z_][A-Za-z0-9_]*)?",
                raw_names,
            )
            arrows = _split_top_level(raw_type, "->")
            parameters = set()
            for part in arrows[:-1]:
                if part.lstrip().startswith("{"):
                    parameters.update(re.findall(r"\w+", part.split(":")[0]))
            arguments = tuple(
                _normalize_type(item)
                for item in arrows[:-1]
                if not item.lstrip().startswith("{")
            )
            for name in names:
                if len(arrows) >= 2:
                    signatures[name] = arguments
                    if parameters:
                        signatures.parameters[name] = frozenset(parameters)
                    else:
                        signatures.parameters.pop(name, None)
                    for i, typ in enumerate(arguments):
                        key = (name, i)
                        if parameters.intersection(re.findall(r"\w+", typ)):
                            signatures.generic.add(key)
                        else:
                            signatures.generic.discard(key)
                if not parameters and arrows:
                    result = _strip_outer_parentheses(_normalize_type(arrows[-1]))
                    signatures.producers.setdefault(result, []).append(
                        (name, arguments)
                    )
    return signatures


# Weak monomorphic hints for standard operations without a visible signature.
# A nested application is a single operand of its parent, so no hint propagates
# from the parent's argument slot to variables inside that operand.
_LIST_OPERANDS = {
    "Zlength": (0,),
    "rev": (0,),
    "sll": (1,),
    "cons": (1,),
    "IntArray::full": (2,),
    "UIntArray::full": (2,),
    "CharArray::full": (2,),
    "app": (0, 1),
    "Permutation": (0, 1),
    "increasing": (0,),
}


def _logic_argument_types(
    spec_body: str, signatures: dict[str, tuple[str, ...]]
) -> dict[str, str]:
    """Read direct variable uses once, preferring declarations over hints."""
    uses: dict[str, str] = {}
    generic: dict[str, str] = {}
    hints: dict[str, str] = {}
    for match in re.finditer(r"\b([A-Za-z_]\w*(?:::\w+)*)\s*\(", spec_body):
        function = match[1]
        signature = signatures.get(function, ())
        slots = _LIST_OPERANDS.get(function, ())
        if not signature and not slots:
            continue
        try:
            arguments, _ = _consume_balanced(spec_body, match.end() - 1, "(", ")")
        except JobError:
            continue
        for index, argument in enumerate(_split_top_level(arguments, ",")):
            name = _strip_outer_parentheses(argument)
            if not re.fullmatch(r"[A-Za-z_]\w*", name):
                continue
            if index < len(signature):
                if (function, index) in getattr(signatures, "generic", ()):
                    generic.setdefault(name, signature[index])
                else:
                    uses.setdefault(name, signature[index])
            elif index in slots:
                hints[name] = "list Z"
            elif function == "cons" and index == 0:
                hints.setdefault(name, "Z")
    return hints | generic | uses


def _numeric_hint(name: str, spec_body: str) -> str | None:
    escaped = re.escape(name)
    numeric_patterns = (
        rf"\b{escaped}\b\s*(?:==|!=|<=|>=|<|>|\+|-|\*|/|%)\s*-?[0-9]",
        rf"-?[0-9]\s*(?:==|!=|<=|>=|<|>|\+|-|\*|/|%)\s*\b{escaped}\b",
    )
    if any(re.search(pattern, spec_body) for pattern in numeric_patterns):
        return "Z"
    return None


def _require_span(body: str) -> tuple[int, int]:
    """Find the outer precondition, including any nested callback contracts."""
    start = None
    depth = 0
    for token in re.finditer(r'"(?:\\.|[^"\\])*"|//[^\n]*|\b(?:Require|Ensure)\b', body):
        if token[0] == "Require":
            if depth == 0:
                start = token.end()
            depth += 1
        elif token[0] == "Ensure" and depth:
            depth -= 1
            if not depth and start is not None:
                return start, token.start()
    raise JobError("target function spec has no matching Require and Ensure clauses")


def _derived_with_bindings(
    spec_body: str, variables: dict[str, str | None]
) -> dict[str, str]:
    require = re.search(r"\bRequire\b(?P<body>.*?)\bEnsure\b", spec_body, re.DOTALL)
    if require is None:
        return {}
    text = require.group("body")
    derived: dict[str, str] = {}
    atom = (
        r"(?:"
        r"[A-Za-z_][A-Za-z0-9_]*"
        r"|[-+]?[0-9]+"
        r"|Zlength\s*\([^()]*\)"
        r")"
    )
    for name in variables:
        escaped = re.escape(name)
        patterns = (
            rf"\b{escaped}\b\s*==\s*(?P<expr>{atom})",
            rf"(?P<expr>{atom})\s*==\s*\b{escaped}\b",
        )
        for pattern in patterns:
            match = re.search(pattern, text)
            if match is None:
                continue
            expression = match.group("expr").strip()
            dependency = re.fullmatch(
                r"Zlength\s*\(\s*([A-Za-z_][A-Za-z0-9_]*)\s*\)",
                expression,
            )
            is_derivable = (
                re.fullmatch(r"[-+]?[0-9]+", expression) is not None
                or expression in variables
                or (dependency is not None and dependency.group(1) in variables)
            )
            if expression != name and is_derivable:
                derived[name] = expression
                break
    # Equality aliases do not identify which side is input.  Break every
    # alias cycle deterministically so at least one representative remains a
    # user binding and the rest can be derived from it.
    while True:
        removed = False
        for start in sorted(derived):
            order: list[str] = []
            current = start
            while current in derived and derived[current] in variables:
                if current in order:
                    cycle = order[order.index(current) :]
                    del derived[min(cycle)]
                    removed = True
                    break
                order.append(current)
                current = derived[current]
            if removed:
                break
        if not removed:
            break
    return derived


def _with_analysis(
    spec_body: str,
    signatures: dict[str, tuple[str, ...]] | None = None,
    *,
    infer: bool = True,
) -> WithAnalysis:
    require_match = re.search(r"\bRequire\b", spec_body)
    if require_match is None:
        raise JobError("target function spec has no Require clause")
    prefix = spec_body[: require_match.start()]
    with_match = re.search(r"\bWith\b(?P<body>.*)\Z", prefix, re.DOTALL)
    if with_match is None:
        return WithAnalysis(values={}, types=(), derived={})
    body = with_match.group("body")
    type_variables: list[tuple[str, str | None]] = []
    variables: dict[str, str | None] = {}
    index = 0
    while index < len(body):
        if body[index].isspace():
            index += 1
            continue
        if body[index] == "{":
            declaration, index = _consume_balanced(body, index, "{", "}")
            if "::" in declaration:
                names, kind = declaration.split("::", 1)
                kind = _normalize_type(kind)
            else:
                names, kind = declaration, None
            found = re.findall(r"\b[A-Za-z_][A-Za-z0-9_]*\b", names)
            if not found:
                raise JobError("empty type-variable group in With clause")
            type_variables.extend((name, kind) for name in found)
            continue
        if body[index] == "(":
            declaration, index = _consume_balanced(body, index, "(", ")")
            colon = _top_level_colon(declaration)
            if colon is None:
                names, logic_type = declaration, None
            else:
                names = declaration[:colon]
                logic_type = _normalize_type(declaration[colon + 1 :])
            found = re.findall(r"\b[A-Za-z_][A-Za-z0-9_]*\b", names)
            if not found:
                raise JobError("empty value-variable group in With clause")
            for name in found:
                variables[name] = logic_type
            continue
        match = re.match(r"[A-Za-z_][A-Za-z0-9_]*", body[index:])
        if match is None:
            raise JobError(
                f"cannot parse With clause near {body[index : index + 30]!r}"
            )
        name = match.group(0)
        variables[name] = None
        index += len(name)

    if infer and None in variables.values():
        inferred = _logic_argument_types(spec_body, signatures or {})
        for name, logic_type in variables.items():
            if logic_type is None:
                variables[name] = inferred.get(name) or _numeric_hint(name, spec_body)
    return WithAnalysis(
        values=variables,
        types=tuple(dict.fromkeys(type_variables)),
        derived=_derived_with_bindings(spec_body, variables),
    )


def _input_hint(logic_type: str | None) -> tuple[str, Any]:
    normalized = _normalize_type(logic_type)
    if normalized in {"Z", "nat", "int"}:
        return "JSON integer or raw QCP expression", 0
    if _list_element_type(normalized) is not None:
        element_type = _list_element_type(normalized)
        if element_type in {"Z", "nat", "int"}:
            return (
                ("JSON array or {'repeat': value, 'count': n}; "
                "automatically encoded as cons(..., nil)"),
                [1, 2, 3],
            )
        return (
            "JSON array when its elements are supported, otherwise raw QCP expression",
            {"qcp": "nil"},
        )
    return (
        ("generic {'ctor': C, 'args': [...]}, raw {'qcp': term}, "
        "or typed {'type': T, 'qcp'|'value'|'rocq': ...}"),
        {
            "type": normalized or "<Coq type>",
            "qcp": "<well-typed QCP term>",
        },
    )


def _analyze_candidate(
    function: str,
    candidate: SpecCandidate,
    signatures: dict[str, tuple[str, ...]],
) -> dict[str, Any]:
    spec_body = candidate.body
    analysis = _with_analysis(spec_body, signatures)
    parameters = _c_parameters(candidate)
    variables: list[dict[str, Any]] = []
    argument_bindings: list[dict[str, Any]] = []
    for parameter in parameters:
        argument_bindings.append(
            {
                "name": parameter.name,
                "declaration": parameter.declaration,
                "required": False,
                "example": 4096 if parameter.pointer_like else 0,
                "input": "numeric address" if parameter.pointer_like else "JSON number",
                "pointer_like": parameter.pointer_like,
            }
        )
    for name, logic_type in analysis.values.items():
        hint, example = _input_hint(logic_type)
        declared_type = re.search(rf"\([^)]*\b{re.escape(name)}\b[^)]*:", spec_body)
        variables.append(
            {
                "name": name,
                "type": logic_type,
                "required": False,
                "example": example,
                "binding_mode": "derived" if name in analysis.derived else "inferred",
                "derived_from": analysis.derived.get(name),
                "input": hint,
                "type_source": (
                    "declared"
                    if declared_type is not None
                    else "inferred"
                    if logic_type is not None
                    else "unknown"
                ),
            }
        )
    return {
        "schema": "qcp-spectest-analysis/v1",
        "function": function,
        "spec": candidate.name,
        "derived_by": candidate.derived_by,
        "argument_bindings": argument_bindings,
        "value_bindings": variables,
        "type_bindings": [
            {
                "name": name,
                "kind": kind,
                "required": False,
                "mode": "optionally instantiate in binds.types",
                "input": "Coq/QCP type expression",
            }
            for name, kind in analysis.types
        ],
        "supported": True,
        "requires_spec_selection": False,
        "unsupported_reason": None,
        "binds_template": [
            {
                "id": "case_001",
                **({"spec": candidate.name} if candidate.name is not None else {}),
                "args": {},
                "values": {},
                **({"types": {}} if analysis.types else {}),
            }
        ],
    }


def analyze_source(
    source: str,
    function: str,
    spec_name: str | None = None,
    *,
    signature_source: str | None = None,
) -> dict[str, Any]:
    """Describe the bindable With variables and produce a friendly template."""

    all_candidates = _function_specs(source, function)
    if spec_name is None and len(all_candidates) > 1:
        return {
            "schema": "qcp-spectest-analysis/v1",
            "function": function,
            "supported": False,
            "requires_spec_selection": True,
            "available_specs": [
                {"name": item.name, "derived_by": item.derived_by}
                for item in all_candidates
            ],
            "argument_bindings": [],
            "value_bindings": [],
            "type_bindings": [],
            "binds_template": [],
            "unsupported_reason": "multiple specs found; select one by name",
        }
    candidate = _find_function_spec(source, function, spec_name)
    return _analyze_candidate(
        function,
        candidate,
        _extern_logic_signatures(signature_source or source),
    )


def analyze_catalog(
    source: str, *, signature_source: str | None = None
) -> dict[str, Any]:
    """Find every full function spec in a source file and analyze its bindings."""

    name_pattern = re.compile(r"\b(?P<name>[A-Za-z_][A-Za-z0-9_]*)\s*\(")
    ignored = {"if", "for", "while", "switch", "sizeof"}
    names = list(
        dict.fromkeys(
            match.group("name")
            for match in name_pattern.finditer(_code_positions(source))
            if match.group("name") not in ignored
        )
    )
    functions: list[dict[str, Any]] = []
    signatures = _extern_logic_signatures(signature_source or source)
    for name in names:
        candidates = _function_specs(source, name)
        if not candidates:
            continue
        functions.append(
            {
                "function": name,
                "specs": [
                    _analyze_candidate(name, candidate, signatures)
                    for candidate in candidates
                ],
            }
        )
    return {
        "schema": "qcp-spectest-catalog/v1",
        "supported": True,
        "function_count": len(functions),
        "spec_count": sum(len(item["specs"]) for item in functions),
        "functions": functions,
    }


def _substitute_type_names(text: str, type_bindings: dict[str, str]) -> str:
    # Substitute simultaneously so that a newly inserted type does not
    # become an accidental reference to another type parameter.
    def replace(match):
        value = type_bindings.get(match[0])
        if value is None:
            return match[0]
        if text[: match.start()].rstrip().endswith(":") and text[
            match.end() :
        ].lstrip().startswith(")"):
            return value
        return _type_argument(value)

    return re.sub(r"\b[A-Za-z_]\w*\b", replace, text)


def _type_argument(name):
    """A compound type must stay a single argument to its type constructor."""
    return (
        name
        if _NAME_RE.fullmatch(name) or _strip_outer_parentheses(name) != name
        else f"({name})"
    )


def _instantiate_spec_type_variables(
    spec_body: str,
    declared_types: tuple[tuple[str, str | None], ...],
    type_bindings: dict[str, Any],
) -> str:
    if not type_bindings:
        return spec_body
    declared = {name for name, _kind in declared_types}
    invalid = sorted(name for name in type_bindings if _NAME_RE.fullmatch(name) is None)
    if invalid:
        raise JobError(f"invalid type binding names: {', '.join(invalid)}")
    unknown = sorted(set(type_bindings) - declared)
    if unknown:
        raise JobError("type bindings not declared by With: " + ", ".join(unknown))
    normalized = {
        name: _validate_logic_type(raw_type, f"type binding {name!r}")
        for name, raw_type in type_bindings.items()
    }

    require = re.search(r"\bRequire\b", spec_body)
    with_keyword = re.search(r"\bWith\b", spec_body)
    if require is None or with_keyword is None or with_keyword.end() > require.start():
        raise JobError("cannot locate With type declarations in target spec")

    before = _substitute_type_names(spec_body[: with_keyword.end()], normalized)
    region = spec_body[with_keyword.end() : require.start()]
    rebuilt: list[str] = []
    index = 0
    while index < len(region):
        if region[index] != "{":
            start = index
            while index < len(region) and region[index] != "{":
                index += 1
            rebuilt.append(_substitute_type_names(region[start:index], normalized))
            continue
        declaration, after = _consume_balanced(region, index, "{", "}")
        if "::" in declaration:
            names_text, kind = declaration.split("::", 1)
            suffix = " :: " + kind.strip()
        else:
            names_text = declaration
            suffix = ""
        names = re.findall(r"\b[A-Za-z_][A-Za-z0-9_]*\b", names_text)
        remaining = [name for name in names if name not in normalized]
        if remaining:
            rebuilt.append("{" + " ".join(remaining) + suffix + "}")
        index = after

    after = _substitute_type_names(spec_body[require.start() :], normalized)
    return before + "".join(rebuilt) + after


def specialize_source(
    source: str,
    function: str,
    bindings: dict[str, Any],
    spec_name: str | None = None,
    *,
    type_bindings: dict[str, Any] | None = None,
    signature_source: str | None = None,
    argument_bindings: dict[str, Any] | None = None,
) -> str:
    """Serialize bindings into Require; unbound logical inputs stay symbolic."""

    bindings = _require_object(bindings, "bindings")
    type_bindings = _require_object(type_bindings or {}, "type bindings")
    candidate = _find_function_spec(source, function, spec_name)
    parameters = _c_parameters(candidate)
    normalized_arguments: dict[str, str] = {}
    if argument_bindings is not None:
        argument_bindings = _require_object(argument_bindings, "argument bindings")
        declared_arguments = {parameter.name for parameter in parameters}
        provided_arguments = set(argument_bindings)
        invalid_arguments = sorted(
            name for name in provided_arguments if _NAME_RE.fullmatch(name) is None
        )
        unknown_arguments = sorted(provided_arguments - declared_arguments)
        missing_arguments = sorted(
            parameter.name
            for parameter in parameters
            if not parameter.pointer_like and parameter.name not in provided_arguments
        )
        if invalid_arguments:
            raise JobError(
                "invalid C argument binding names: " + ", ".join(invalid_arguments)
            )
        if unknown_arguments:
            raise JobError(
                "bindings not declared as C parameters: " + ", ".join(unknown_arguments)
            )
        if missing_arguments:
            raise JobError(
                "missing C argument bindings: " + ", ".join(missing_arguments)
            )
        normalized_arguments = {
            (
                "&" + parameter.name
                if not parameter.pointer_like
                and re.search(r"\bstruct\s+", parameter.declaration)
                else parameter.name
            ): _format_native_binding(
                argument_bindings[parameter.name],
                (
                    "fp32"
                    if re.search(r"\bfloat\b", parameter.declaration)
                    else "fp64"
                    if re.search(r"\bdouble\b", parameter.declaration)
                    else None
                )
                if not parameter.pointer_like
                else None,
                f"C argument {parameter.name}",
            )
            for parameter in parameters
            if parameter.name in argument_bindings
            and not _is_symbolic_binding(argument_bindings[parameter.name])
        }
    start, end, spec_body = candidate.start, candidate.end, candidate.body
    signatures = _extern_logic_signatures(signature_source or source)
    initial_analysis = _with_analysis(spec_body, signatures)
    spec_body = _instantiate_spec_type_variables(
        spec_body, initial_analysis.types, type_bindings
    )
    analysis = _with_analysis(spec_body, signatures)
    declared = set(analysis.values)
    provided = set(bindings)

    invalid_names = sorted(
        name for name in provided if _NAME_RE.fullmatch(name) is None
    )
    if invalid_names:
        raise JobError(f"invalid binding names: {', '.join(invalid_names)}")
    unknown = sorted(provided - declared)
    if unknown:
        raise JobError(f"bindings not declared by With: {', '.join(unknown)}")
    if not declared and not normalized_arguments:
        if spec_body == candidate.body:
            return source
        specialized_comment = "/*@" + spec_body + "*/"
        return source[:start] + specialized_comment + source[end:]

    normalized = {
        name: _format_native_binding(bindings[name], analysis.values[name], name)
        for name in sorted(bindings)
        if not _is_symbolic_binding(bindings[name])
    }
    constraints = " && ".join(
        [
            *(
                f"({name} == ({expression}))"
                for name, expression in normalized_arguments.items()
            ),
            *(f"({name} == ({expression}))" for name, expression in normalized.items()),
        ]
    )
    if not constraints:
        if spec_body == candidate.body:
            return source
        specialized_comment = "/*@" + spec_body + "*/"
        return source[:start] + specialized_comment + source[end:]
    insertion, end_pre = _require_span(spec_body)
    pre = spec_body[insertion:end_pre]
    # Keep byte-identical input for existing certificates where conjunction
    # already has the right scope. Disjunction, implication and iff bind looser.
    if "||" in pre or "=>" in pre:
        pre = " (" + pre.strip() + ") "
    specialized_body = (
        spec_body[:insertion] + "\n      " + constraints + " &&" + pre + spec_body[end_pre:]
    )
    specialized_comment = "/*@" + specialized_body + "*/"
    return source[:start] + specialized_comment + source[end:]


def _logic_inputs(source, bindings, signatures):
    """Expose closed mathematical values to QCP as fresh typed constants.

    Keep the original With equality in the entry. The QCP printer renders
    this occurrence as a term in the actual Rocq namespace of the goal.
    """
    result = dict(bindings)
    declarations = []
    used = set(re.findall(r"\b[A-Za-z_]\w*\b", signatures or source))
    for key, item in sorted(bindings.items()):
        if not isinstance(item, dict) or set(item) != {"type", "rocq"}:
            continue
        ty = _validate_logic_type(item["type"], key)
        term = _validate_expression(item["rocq"], key)
        if (
            not re.fullmatch(r"[A-Za-z0-9_ ()*\->]+", ty)
            or "(*" in ty
            or "*)" in ty
            or not re.fullmatch(r"[A-Za-z0-9_ @():.,=<>+*/\\-]+", term)
            or re.search(r"(?<!\w)\.|\.(?![A-Za-z_])|\(\*|\*\)|\bltac\d*\b", term)
        ):
            raise JobError("expected a single Rocq value expression and QCP type")
        name = (
            "__tespec_value_"
            + hashlib.sha256(json.dumps([key, ty, term]).encode()).hexdigest()[:16]
        )
        while name in used:
            name += "_"
        used.add(name)
        result[key] = {"qcp": name}
        declarations.append(
            f"/*@ Extern Coq ({name} : {ty}) */\n"
            f"/*@ Printing Coq Name {name} := ({term}) */\n"
        )
    if not declarations:
        return source, bindings
    pos = max((m.end() for m in _QUOTED_INCLUDE_RE.finditer(source)), default=0)
    if pos:
        pos = source.index("\n", pos) + 1
    return source[:pos] + "".join(declarations) + source[pos:], result


def _instantiate_call_types(source, function, types):
    """Specialize the caller's type arguments on the RHS of where clauses."""
    if not types:
        return source
    definition = next(_function_definitions(source, function), None)
    if not definition:
        return source
    start = definition.start("body")
    _, end = _consume_balanced(definition.string, start, "{", "}")
    body = source[start:end]

    def specialize(match):
        def apply(value):
            return (
                value[1] + _type_argument(types[value[2]])
                if value[2] in types
                else value[0]
            )

        return re.sub(r"(=\s*)(\w+)\b", apply, match[0])

    for comment in reversed(list(qcp_annotations(body, include_line=True))):
        clause = re.sub(r"^/[*/]@\s*where\s*\{[^{}]*\}", specialize, comment[0])
        body = body[: comment.start()] + clause + body[comment.end() :]
    return source[:start] + body + source[end:]


def specialize_entry_source(
    source: str,
    function: str,
    bindings: dict[str, Any],
    spec_name: str | None = None,
    **kwargs: Any,
) -> tuple[str, str | None]:
    """Constrain the root entry without specializing contracts used by calls.

    QCP selects the named entry for initial execution; ordinary and explicitly
    named calls still see the original contracts in their original order.
    Declaration-only checks keep their single original goal interface.
    """
    source, bindings = _logic_inputs(source, bindings, kwargs.get("signature_source"))
    specialized = specialize_source(source, function, bindings, spec_name, **kwargs)
    if specialized == source:
        return specialized, spec_name
    definition = next(_function_definitions(source, function), None)
    if definition is None:
        return specialized, spec_name
    candidate = _find_function_spec(source, function, spec_name)
    entry = _find_function_spec(specialized, function, spec_name)
    start = re.search(r"\b(?:With|Require)\b", entry.body)
    assert start is not None
    names = set(re.findall(r"\b[A-Za-z_][A-Za-z0-9_]*\b", source))
    name = "__tespec_entry"
    while name in names:
        name += "_"
    comment = "\n/*@ " + name + " " + entry.body[start.start() :] + "*/"
    # sac preserves declaration contracts in source order and prepends contracts
    # attached to a definition. Keep the original ahead of the entry in the
    # executor's lookup order for ordinary recursive calls in either form.
    on_definition = definition.end("head") <= candidate.start < definition.start("body")
    insertion = candidate.start if on_definition else candidate.end
    return source[:insertion] + comment + "\n" + source[insertion:], name


def _parse_qcp_config(job: dict[str, Any], base: Path, source_dir: Path) -> QcpConfig:
    raw = _require_object(job.get("qcp", {}), "qcp")
    qcip_root = (
        _resolve(base, raw["qcip_root"], "qcp.qcip_root")
        if "qcip_root" in raw
        else bundled_qcip_root().resolve()
    )
    binary = (
        _resolve(qcip_root, raw["binary"], "qcp.binary")
        if "binary" in raw
        else bundled_qcp_binary().resolve()
    )
    if not binary.is_file():
        raise JobError(f"QCP binary does not exist: {binary}")

    # Strategy and domain headers belong to the source/case that declares
    # them.  Keeping only the source directory implicit makes dependencies
    # relocatable and prevents an unrelated project-level provider from
    # silently changing a case's execution semantics.
    includes = [source_dir]
    for index, item in enumerate(raw.get("include_dirs", [])):
        includes.append(_resolve(qcip_root, item, f"qcp.include_dirs[{index}]"))

    timeout = raw.get("timeout_seconds", 30)
    if not isinstance(timeout, (int, float)) or timeout <= 0:
        raise JobError("qcp.timeout_seconds must be positive")

    def setting(name, legacy, normalize, default):
        try:
            value = normalize(raw.get(name, raw.get(legacy, default)))
            if name not in raw or legacy not in raw or normalize(raw[legacy]) == value:
                return value
        except ValueError as error:
            raise JobError(f"qcp.{name}: {error}") from error
        raise JobError(f"conflicting qcp.{name} and qcp.{legacy}")

    for misplaced in ("call_vc", "assertion_vc", "invariant_vc", "execution"):
        if misplaced in job:
            raise JobError(f"Use qcp.{misplaced} inside the job")
    for old in ("vc_scope", "execution_mode", "annotation_policy", "auto_bind"):
        if old in raw or old in job:
            raise JobError(f"qcp.{old} was removed. Use qcp.call_vc, qcp.assertion_vc and qcp.invariant_vc for inline")
    execution_strategy = setting("execution", "execution_strategy", normalize_execution_strategy, "inline")
    if "modular_instantiation" in raw:
        raise JobError("qcp.modular_instantiation was removed; select qcp.execution=modular")
    architecture_bits = raw.get("architecture_bits", 32)
    if raw.get("memory_scope", "owned") not in ("owned", "caller"):
        raise JobError("qcp.memory_scope must be owned or caller")
    if type(architecture_bits) is not int or architecture_bits not in (32, 64):
        raise JobError("qcp.architecture_bits must be 32 or 64")
    for name in ("spatial_smt", "spatial_smt_timeout_ms"):
        if name in raw:
            raise JobError(f"qcp.{name} was removed. Auto is the default backend.")
    instance_trace = raw.get("instance_trace", False)
    if not isinstance(instance_trace, bool):
        raise JobError("qcp.instance_trace must be a boolean")
    modular = execution_strategy == "modular"
    for key in ("call_vc", "assertion_vc", "invariant_vc"):
        if key in raw and type(raw[key]) is not bool:
            raise JobError(f"qcp.{key} must be a boolean")
        if modular and raw.get(key) is False:
            raise JobError(f"modular always checks qcp.{key}")
    loop_unroll_limit = raw.get("loop_unroll_limit", 0)
    if (
        isinstance(loop_unroll_limit, bool)
        or not isinstance(loop_unroll_limit, int)
        or loop_unroll_limit < 0
        or loop_unroll_limit > 1_000_000
    ):
        raise JobError("qcp.loop_unroll_limit must be an integer from 0 to 1000000")
    call_depth_limit = raw.get("call_depth_limit", 64)
    if (
        isinstance(call_depth_limit, bool)
        or not isinstance(call_depth_limit, int)
        or call_depth_limit < 1
        or call_depth_limit > 1_000_000
    ):
        raise JobError("qcp.call_depth_limit must be an integer from 1 to 1000000")
    return QcpConfig(
        qcip_root=qcip_root,
        binary=binary,
        include_dirs=tuple(dict.fromkeys(includes)),
        timeout_seconds=float(timeout),
        call_vc=raw.get("call_vc", modular),
        execution_strategy=execution_strategy,
        assertion_vc=raw.get("assertion_vc", modular),
        invariant_vc=raw.get("invariant_vc", True),
        instance_trace=instance_trace,
        loop_unroll_limit=loop_unroll_limit,
        call_depth_limit=call_depth_limit,
        architecture_bits=architecture_bits,
    )


def _qcp_command(
    config: QcpConfig,
    generated_source: Path,
    function: str,
    spec_name: str | None,
    vc_dir: Path,
) -> list[str]:
    command = [
        str(config.binary),
        f"--arch={config.architecture_bits}",
        f"--input-file={generated_source}",
        "--full-auto",
        "--Json-output",
        "--emit-residual-vc",
        "--no-strategy-gen",
        "--gen-and-backup",
        "--coq-output-dir",
        str(vc_dir),
        "--no-logic-path",
        "--disable-solver-info",
        "--no-exec-info",
        "--function",
        function,
    ]
    command.extend(("--concrete-bindings", "--execution-strategy", config.execution_strategy))
    if config.call_vc:
        command.append("--call-vc")
    if config.assertion_vc:
        command.append("--assertion-vc")
    if config.invariant_vc:
        command.append("--invariant-vc")
    if config.instance_trace:
        command.append("--instance-trace")
    if spec_name is not None:
        command.extend(("--spec", spec_name))
    command.extend(f"-I{path}" for path in config.include_dirs)
    if config.loop_unroll_limit:
        command.extend(("--loop-unroll-limit", str(config.loop_unroll_limit)))
    command.extend(("--call-depth-limit", str(config.call_depth_limit)))
    return command


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _wait4_darwin(process, timeout):
    """Reap a non-piped child and collect Darwin byte RSS with a deadline."""
    deadline = time.monotonic() + timeout
    while True:
        pid, status, usage = os.wait4(process.pid, os.WNOHANG)
        if pid:
            process.returncode = os.waitstatus_to_exitcode(status)
            return {
                "max_process_rss_kib": (usage.ru_maxrss + 1023) // 1024,
                "user_seconds": usage.ru_utime,
                "system_seconds": usage.ru_stime,
            }
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise subprocess.TimeoutExpired(process.args, timeout)
        time.sleep(min(0.01, remaining))


def _run_measured(
    command: list[str], *, cwd: Path, timeout: float, metrics_path: Path, query_fd=None
) -> tuple[subprocess.CompletedProcess[str], int | None, float | None]:
    """Measure executor and children with GNU time (RSS is max, not tree sum)."""

    time_binary = shutil.which("gtime" if sys.platform == "darwin" else "/usr/bin/time")
    metrics_path.unlink(missing_ok=True)
    measured_command = (
        [time_binary, "-q", "-f", "%M %U %S", "-o", str(metrics_path), "--", *command]
        if time_binary
        else command
    )
    if query_fd is not None:
        measured_command = [*measured_command, "--effect-query-fd", str(query_fd)]
    process = subprocess.Popen(
        measured_command,
        pass_fds=() if query_fd is None else (query_fd,),
        cwd=cwd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        start_new_session=True,
    )
    try:
        stdout, stderr = process.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        # Kill the executor and all subprocesses, not only the time wrapper.
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        stdout, stderr = process.communicate()
        raise subprocess.TimeoutExpired(command, timeout, output=stdout, stderr=stderr)
    completed = subprocess.CompletedProcess(command, process.returncode, stdout, stderr)
    try:
        rss, user, system = metrics_path.read_text(encoding="utf-8").split()
        peak_rss_kb = int(rss)
        cpu_seconds = round(float(user) + float(system), 6)
    except (OSError, ValueError):
        peak_rss_kb = None
        cpu_seconds = None
    finally:
        metrics_path.unlink(missing_ok=True)
    return completed, peak_rss_kb, cpu_seconds


_SOURCE_COQ_IMPORT_RE = re.compile(
    r"/\*@\s*Import\s+Coq\s+"
    r"(?:(?:From\s+(?P<prefix>[A-Za-z_][A-Za-z0-9_.]*)\s+)?"
    r"Require\s+(?:(?:Import|Export)\s+)?)"
    r"(?P<modules>.*?)\*/",
    re.DOTALL,
)
_COQ_LOGICAL_NAME = r"[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*"
_COQ_REQUIRE_RE = re.compile(
    rf"\b(?:(?:From\s+(?P<prefix>{_COQ_LOGICAL_NAME})\s+)?"
    r"Require\s+(?:(?:Import|Export)\s+)?)"
    rf"(?P<modules>{_COQ_LOGICAL_NAME}"
    rf"(?:\s+{_COQ_LOGICAL_NAME})*)\s*\.",
)
_COQ_MODULE_RE = re.compile(rf"{_COQ_LOGICAL_NAME}\Z")


def _qualified_modules(prefix: str | None, body: str) -> list[str]:
    modules: list[str] = []
    for token in body.split():
        if _COQ_MODULE_RE.fullmatch(token) is None:
            continue
        modules.append(f"{prefix}.{token}" if prefix is not None else token)
    return modules


def _source_coq_imports(source: str) -> list[str]:
    """Extract direct and ``From`` Coq imports from QCP annotations."""

    modules: list[str] = []
    for match in _SOURCE_COQ_IMPORT_RE.finditer(source):
        modules.extend(
            _qualified_modules(match.group("prefix"), match.group("modules"))
        )
    return list(dict.fromkeys(modules))


_COQ_OPEN = re.compile(r'\(\*|"')
_COQ_COMMENT = re.compile(r"\(\*|\*\)")


def _coq_dependency_code(source: str) -> str:
    """Mask comments and strings, preserving offsets, even inside nested comments."""
    # Scan between delimiters rather than copying a whole VC into a list of
    # characters. String delimiters in comments and vice versa are inert.
    parts = []
    start = 0
    while opening := _COQ_OPEN.search(source, start):
        parts.append(source[start:opening.start()])
        end = opening.end()
        if opening[0] == '"':
            # Doubled quotes can be treated as closing and immediately
            # opening another string. Both delimiters are masked.
            close = source.find('"', end)
            if close < 0:
                raise JobError("unterminated Rocq comment or string in dependency source")
            end = close + 1
        else:
            depth = 1
            while depth:
                token = _COQ_COMMENT.search(source, end)
                if not token:
                    raise JobError("unterminated Rocq comment or string in dependency source")
                depth += 1 if token[0] == "(*" else -1
                end = token.end()
        span = source[opening.start():end]
        parts.append(re.sub(r"[^\n]+", lambda m: " " * len(m[0]), span))
        start = end
    if not parts:
        return source
    parts.append(source[start:])
    return "".join(parts)


def _coq_required_modules(source: str) -> list[str]:
    """Extract Coq source dependencies for case-local recursive staging."""
    # Keep the command hot set independent of module-sized queries. Only
    # immutable syntax is shared. Resolution always uses the current paths.
    if len(source) <= 1024:
        return list(_cached_imports(source))
    if len(source) <= 64 * 1024:
        return list(_module_imports(source))
    return list(_parse_imports(source))


def _parse_imports(source: str) -> tuple[str, ...]:
    modules: list[str] = []
    for match in _COQ_REQUIRE_RE.finditer(_coq_dependency_code(source)):
        modules.extend(
            _qualified_modules(match.group("prefix"), match.group("modules"))
        )
    return tuple(dict.fromkeys(modules))


_cached_imports = lru_cache(maxsize=512)(_parse_imports)
_module_imports = lru_cache(maxsize=64)(_parse_imports)


def _resolve_source_coq_module(
    module: str,
    original_source: Path,
    qcip_root: Path,
) -> Path | None:
    """Resolve a source-declared Coq module without case-name knowledge."""
    for candidate in _module_candidates(module, original_source.parent, qcip_root):
        if candidate.is_file():
            return candidate.resolve()
    return None


@lru_cache(maxsize=512)
def _module_candidates(module: str, directory: Path, qcip_root: Path) -> tuple[Path, ...]:
    """Cache lexical search paths only. Files and symlink targets can change."""
    relative = Path(*module.split(".")).with_suffix(".v")

    # A case owns its domain modules.  Resolve the exact logical path before
    # consulting shared QCP libraries, so two cases may carry different
    # definitions without contaminating each other.
    paths = [
        root / relative
        for parent in (directory, *directory.parents[:4])
        for root in (parent / "dependencies" / "coq", parent / "coq")
    ]
    paths.extend((
        directory / relative.name,
        directory.parent / "qciplib" / relative.name,
        directory.parent / "rocq" / relative.name,
    ))
    if module.startswith("SimpleC.EE."):
        subpath = Path(*module.removeprefix("SimpleC.EE.").split(".")).with_suffix(".v")
        paths.append(qcip_root / "SeparationLogic/examples" / subpath)
    return tuple(paths)


def _runtime_coq_module(module: str, qcip_root: Path) -> Path | None:
    """Resolve a runtime source by the same logical roots used by coqc."""
    runtime = qcip_root / "SeparationLogic"
    args = _runtime_load_paths(runtime)
    for index, flag in enumerate(args):
        if flag not in {"-R", "-Q"}:
            continue
        physical, logical = args[index + 1 : index + 3]
        if logical and module.startswith(logical + "."):
            relative = module[len(logical) + 1 :]
            path = Path(physical) / Path(*relative.split(".")).with_suffix(".v")
            if path.is_file():
                return path.resolve()
            # Some packaged examples add a distribution directory between
            # SimpleC.EE and the original logical subdirectory. Only a missing
            # source-only module can be rebuilt under the declared name.
            if (logical == "SimpleC.EE" and "." in relative
                    and not path.with_suffix(".vo").exists()):
                candidate = _example_coq_source(
                    Path(*relative.split(".")).with_suffix(".v"), qcip_root
                )
                if candidate and not candidate.with_suffix(".vo").exists():
                    return candidate
    return None


def _runtime_short_import(name: str, qcip_root: Path) -> str | None:
    """Pin a unique compiled library visible by its short name under -R.

    Keep the Require command unchanged. The compiler can still select a Coq
    library of the same name, and the .glob audit checks what it actually used.
    """
    if "." in name:
        return None
    args = _runtime_load_paths(qcip_root / "SeparationLogic")
    candidates = []
    for index in range(0, len(args), 3):
        flag, physical, logical = args[index:index + 3]
        if flag == "-R" and (Path(physical) / f"{name}.vo").is_file():
            candidates.append(f"{logical}.{name}")
    if len(candidates) == 1 and _runtime_coq_module(candidates[0], qcip_root):
        return candidates[0]
    return None


def _runtime_sibling(module: str, imported: str, qcip_root: Path) -> str | None:
    """Rocq -R roots permit unqualified imports of a sibling library."""
    if "." in imported or "." not in module:
        return None
    sibling = module.rpartition(".")[0] + "." + imported
    args = _runtime_load_paths(qcip_root / "SeparationLogic")
    if any(flag == "-R" and sibling.startswith(args[i + 2] + ".")
           for i, flag in enumerate(args)) and _runtime_coq_module(sibling, qcip_root):
        return sibling
    return None


def _example_coq_source(relative: Path, qcip_root: Path) -> Path | None:
    """Find a legacy example library only if all distributions agree."""
    examples = qcip_root / "SeparationLogic/examples"
    if not examples.is_dir():
        return None
    matches = sorted(
        path.resolve() for base in examples.iterdir()
        if (path := base / relative).is_file()
    )
    if matches and len({_sha256(path) for path in matches}) == 1:
        return matches[0]
    return None


def _stage_source_coq_dependencies(
    generated_source: Path,
    original_source: Path,
    qcip_root: Path,
    vc_dir: Path,
    dependency_source: str | None = None,
    runtime_dependencies: list[dict[str, Any]] | None = None,
    *,
    include_dirs: tuple[Path, ...] | list[Path] = (),
) -> list[dict[str, str]]:
    """Copy explicit source-level Coq imports into an immutable VC-local tree.

    QCIP OUTPUT cases sometimes keep their library beside the C source rather
    than under SeparationLogic/examples, and those directories often contain
    only a .v file.  Staging the exact imported source lets the proof checker
    compile it under the logical module name without writing .vo files back
    into QCIP.
    """

    source = (
        dependency_source
        if dependency_source is not None
        else generated_source.read_text(encoding="utf-8", errors="replace")
    )
    modules = _source_coq_imports(source)
    dependencies: list[dict[str, str]] = []
    dependency_root = vc_dir / "dependencies"
    visiting: set[str] = set()
    staged_modules: set[str] = set()

    def stage(module: str) -> None:
        if module in staged_modules or module in visiting:
            return
        physical = _resolve_source_coq_module(module, original_source, qcip_root)
        runtime_source = _runtime_coq_module(module, qcip_root)
        if runtime_source is not None:
            if physical is not None and _sha256(physical) != _sha256(runtime_source):
                raise JobError(
                    "source dependency shadows pinned runtime module: " + module
                )
            if runtime_dependencies is not None:
                compiled = runtime_source.with_suffix(".vo")
                # Source-only libraries are built in a private directory. Pin
                # their runtime imports too, without allowing task paths to
                # supply dependencies of a trusted library.
                if not compiled.is_file():
                    visiting.add(module)
                    code = runtime_source.read_text(encoding="utf-8")
                    for required in _coq_required_modules(code):
                        if _runtime_coq_module(required, qcip_root) is not None:
                            stage(required)
                        elif sibling := _runtime_sibling(module, required, qcip_root):
                            stage(sibling)
                    visiting.remove(module)
                runtime_dependencies.append(
                    {
                        "module": module,
                        "source": str(runtime_source),
                        "sha256": _sha256(runtime_source),
                        "compiled": str(compiled) if compiled.is_file() else None,
                        "compiled_sha256": _sha256(compiled)
                        if compiled.is_file()
                        else None,
                        "origin": "pinned-runtime",
                    }
                )
            staged_modules.add(module)
            return
        if physical is None:
            relative = Path(*module.split(".")).with_suffix(".v")
            candidates = sorted({(root / relative).resolve() for root in include_dirs
                                 if (root / relative).is_file()})
            # A C include directory does not establish Coq search precedence.
            # Pin an exact declaration only when candidates agree byte-for-byte.
            if len(candidates) == 1 or (
                candidates and len({_sha256(item) for item in candidates}) == 1
            ):
                physical = candidates[0]
            elif not candidates and "." not in module and original_source.parent.name:
                # Old C examples import an unqualified sibling library. Keep
                # the source directory in the lookup to avoid basename matches.
                physical = _example_coq_source(
                    Path(original_source.parent.name) / relative, qcip_root
                )
                if physical is None and original_source.parent.name == "examples":
                    physical = _example_coq_source(relative, qcip_root)
        if physical is None:
            if runtime_dependencies is not None:
                short = _runtime_short_import(module, qcip_root)
                if short:
                    stage(short)
            return
        visiting.add(module)
        coq_source = physical.read_text(encoding="utf-8", errors="replace")
        for required in _coq_required_modules(coq_source):
            stage(required)
        visiting.remove(module)

        staged = dependency_root / Path(*module.split(".")).with_suffix(".v")
        staged.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(physical, staged)
        dependencies.append(
            {
                "module": module,
                "source": str(physical),
                "staged": str(staged),
                "sha256": _sha256(staged),
            }
        )
        staged_modules.add(module)

    for module in modules:
        stage(module)
    return dependencies


def _write_vc_manifest(
    vc_dir: Path,
    generated_source: Path,
    original_source: Path,
    qcip_root: Path,
    function: str,
    case_id: str,
    dependency_source: str | None = None,
    executor_output: str | None = None,
    *,
    include_dirs: tuple[Path, ...] | list[Path] = (),
    opaque_imports: dict | None = None,
) -> dict[str, Any]:
    stem = generated_source.stem
    paths = {
        "goal": vc_dir / f"{stem}_goal.v",
        "proof_auto": vc_dir / f"{stem}_proof_auto.v",
        "proof_manual": vc_dir / f"{stem}_proof_manual.v",
        "goal_check": vc_dir / f"{stem}_goal_check.v",
    }
    missing = [name for name, path in paths.items() if not path.is_file()]
    residual_goals: list[str] = []
    if not missing:
        manual = paths["proof_manual"].read_text(encoding="utf-8", errors="replace")
        residual_goals = re.findall(
            r"(?m)^\s*Lemma\s+(proof_of_[A-Za-z_][A-Za-z0-9_]*)\s*:",
            manual,
        )
    counterexample_goals: list[str] = []
    runtime_dependencies: list[dict[str, Any]] = []
    coq_dependencies = _stage_source_coq_dependencies(
        generated_source,
        original_source,
        qcip_root,
        vc_dir,
        dependency_source,
        runtime_dependencies,
        include_dirs=include_dirs,
    )
    generated = vc_dir / f"{stem}_def.v"
    generated_dependencies = []
    if generated.is_file():
        generated_dependencies.append({
            "module": generated.stem,
            "staged": str(generated),
            "sha256": _sha256(generated),
        })
    manifest = {
        "schema": "qcp-spectest-vc-manifest/v1",
        "case_id": case_id,
        "function": function,
        "source": str(generated_source),
        "qcip_root": str(qcip_root),
        "status": (
            "not_generated"
            if missing
            else "counterexample"
            if counterexample_goals
            else "residual"
            if residual_goals
            else "auto_proved"
        ),
        "residual_goals": residual_goals,
        "counterexample_goals": counterexample_goals,
        "files": {
            name: str(path) if path.is_file() else None for name, path in paths.items()
        },
        "missing_files": missing,
        "immutable_sha256": {
            name: _sha256(paths[name])
            for name in ("goal", "proof_auto", "goal_check")
            if paths[name].is_file()
        },
        "coq_dependencies": coq_dependencies,
        "generated_coq_dependencies": generated_dependencies,
        "runtime_dependencies": runtime_dependencies,
        # Embedded in the immutable certificate manifest during preparation.
        # This records the selected interpretation, not a proof of frontend
        # correctness or compatibility of legacy imported predicates.
        "target_layout": _executor_target_layout(executor_output),
    }
    if opaque_imports:
        manifest["opaque_imports"] = opaque_imports
    vc_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = vc_dir / "manifest.json"
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    manifest["manifest"] = str(manifest_path)
    return manifest


def _safe_case_id(raw: Any, index: int) -> str:
    if raw is None:
        return f"case_{index + 1:03d}"
    if not isinstance(raw, str) or _NAME_RE.fullmatch(raw) is None:
        raise JobError(f"binds[{index}].id must be a C-identifier-like string")
    return raw


def _bind_externals(source, target, bodies):
    """Supply the body of a declared dependency, keeping its contract intact."""
    for name, body in sorted((bodies or {}).items()):
        if name == target or next(_function_definitions(source, name), None):
            raise JobError(f"cannot override function {name!r}")
        spec = _find_function_spec(source, name)
        stop = re.compile(r"\s*;").match(source, spec.end)
        if not stop or not isinstance(body, str) or not body.strip():
            raise JobError(f"expected body for a declaration of {name!r}")
        if not re.fullmatch(r"[A-Za-z0-9_ \n\t(){};.,+*/%=!&|<>?:\[\]-]+", body) or any(
            x in body for x in ("/*", "//", "*/", "??")
        ):
            raise JobError(f"invalid C statements for {name!r}")
        block = "{\n" + body + "\n}"
        _, end = _consume_balanced(block, 0, "{", "}")
        if end != len(block):
            raise JobError(f"expected one body for {name!r}")
        source = source[: spec.end] + "\n" + block + source[stop.end() :]
    return source


def _parse_bind_cases(raw_binds: list[Any], default_spec: Any) -> tuple[BindCase, ...]:
    cases: list[BindCase] = []
    seen_ids: set[str] = set()
    for index, raw_case in enumerate(raw_binds):
        case = _require_object(raw_case, f"binds[{index}]")
        unknown = case.keys() - {
            "id",
            "args",
            "values",
            "types",
            "spec",
            "memory",
            "externals",
        }
        if unknown:
            raise JobError(f"binds[{index}] has unknown fields: {', '.join(sorted(unknown))}")
        case_id = _safe_case_id(case.get("id"), index)
        if case_id in seen_ids:
            raise JobError(f"duplicate bind case id: {case_id}")
        seen_ids.add(case_id)

        selected_spec = case.get("spec", default_spec)
        if selected_spec is not None and not isinstance(selected_spec, str):
            raise JobError(f"binds[{index}].spec must be a string")
        if "memory" in case and not isinstance(case["memory"], list):
            raise JobError(f"binds[{index}].memory must be a list of typed cells")
        cases.append(
            BindCase(
                memory=case.get("memory"),
                externals=_require_object(
                    case.get("externals", {}), f"binds[{index}].externals"
                ),
                case_id=case_id,
                arguments=_require_object(case.get("args", {}), f"binds[{index}].args"),
                values=_require_object(
                    case.get("values", {}), f"binds[{index}].values"
                ),
                types=_require_object(case.get("types", {}), f"binds[{index}].types"),
                spec=selected_spec,
            )
        )
    return tuple(cases)


def _job_bind_cases(job: dict[str, Any]) -> tuple[BindCase, ...]:
    if "auto_bind" in job:
        raise JobError("auto_bind was removed. Supplied bindings are fixed and missing inputs are inferred")
    misplaced = job.keys() & {"args", "values", "types", "memory"}
    if misplaced:
        raise JobError("Place args, values and types inside a binds item, along with optional memory")
    if "bind" in job:
        raise JobError("Use binds, a non-empty array of binding objects")
    raw = job.get("binds", [{"id": "auto"}])
    if not isinstance(raw, list) or not raw:
        raise JobError("binds must be a non-empty array")
    return _parse_bind_cases(raw, job.get("spec"))


def _subprocess_text(value: str | bytes | None) -> str:
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return value


@lru_cache(maxsize=8)
def _supports_entry_cells(binary: Path, binary_sha256: str) -> bool:
    """Older pinned executors accept only logical arguments."""
    return b"--entry-cells" in binary.read_bytes()


@lru_cache(maxsize=8)
def _supports_result_projections(binary: Path, binary_sha256: str) -> bool:
    return b"result_projections" in binary.read_bytes()


@lru_cache(maxsize=8)
def _supports_effect_columns(binary: Path, binary_sha256: str) -> bool:
    return b"guarded-columns/v1" in binary.read_bytes()


@lru_cache(maxsize=8)
def _supports_effect_queries(binary: Path, binary_sha256: str) -> bool:
    return os.name == "posix" and b"--effect-query-fd" in binary.read_bytes()


@lru_cache(maxsize=8)
def _runtime_source_digest(root: Path) -> str:
    """Pin the source runtime at the start of this controller process."""
    digest = hashlib.sha256()
    for directory in (root / "SeparationLogic", root / "QCP_examples"):
        for path in sorted(directory.rglob("*")):
            if path.is_file() and (
                path.suffix in {".v", ".h", ".strategies"} or path.name == "_CoqProject"
            ):
                digest.update(str(path.relative_to(root)).encode())
                digest.update(b"\0")
                digest.update(hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def _report_provenance(
    source_path, job_path, binary, runtime, signature_source, spec_file=None
):
    """Use the same provenance vocabulary for ordinary and checked execution."""
    return {
        "source_sha256": _sha256(source_path),
        "job_sha256": _sha256(job_path),
        "binary_sha256": _sha256(binary),
        "runtime_source_sha256": _runtime_source_digest(runtime),
        "runtime_digest_scope": "SeparationLogic and QCP_examples: .v, .h, .strategies, _CoqProject",
        "included_source_sha256": hashlib.sha256(signature_source.encode()).hexdigest(),
        "spec_sha256": _sha256(spec_file) if spec_file else None,
    }


def resolved_binding(result):
    """Export exactly the values chosen for one concrete test, including its spec."""
    return {
        "id": result["id"],
        "args": result["arguments"],
        "values": result["bindings"],
        "types": result["type_bindings"],
        "spec": result["spec"],
        **({"externals": result["externals"]} if result.get("externals") else {}),
        **(
            {"memory": result["memory_search"]["plan"]["cells"]}
            if (
                result.get("entry_match", {}).get("status") == "MATCHED"
                or result.get("memory_search", {}).get("fixed")
            )
            else {}
        ),
    }


def _write_resolved_binds(folder, results):
    resolved = [resolved_binding(r) for r in results if "generated_inputs" in r]
    replay = folder / "resolved-binds.json"
    replay.write_text(json.dumps(resolved, indent=2) + "\n", encoding="utf-8")
    return str(replay)


def run_job(
    job_path: Path, output_override: Path | None = None, *,
    backend: str = "auto", smt_timeout_ms: int | None = None, rocq_timeout_ms: int | None = None,
) -> dict[str, Any]:
    return _run_job(job_path, output_override, backend=backend,
                    smt_timeout_ms=smt_timeout_ms, rocq_timeout_ms=rocq_timeout_ms)


def _run_job(job_path, output_override, *, backend, smt_timeout_ms=None,
             rocq_timeout_ms=None, entry_attempts=None, owned_attempts=None):
    job_path = job_path.expanduser().resolve()
    output_dir = output_override.expanduser().resolve() if output_override is not None else None
    # A retry must not expose a previous successful report when validation or
    # execution fails. Keep original artifacts; only retire the old verdict.
    if output_dir is not None:
        (output_dir / "report.json").unlink(missing_ok=True)
    try:
        job_bytes = job_path.read_bytes()
        job = json.loads(job_bytes.decode("utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise JobError(f"cannot read job file {job_path}: {error}") from error
    job = _require_object(job, "job")
    base = job_path.parent
    if output_dir is None:
        output_dir = _resolve(base, job.get("output_dir", ".spectest"), "output_dir")
        (output_dir / "report.json").unlink(missing_ok=True)

    if job.get("query") == "contract":
        if backend != "auto":
            raise JobError("contract queries require Auto")
        from .contract_query import run as check_contract
        return check_contract(job, base, output_dir, smt_timeout_ms, rocq_timeout_ms)
    if "query" in job:
        raise JobError("unknown query; use contract or omit for execution")
    config = _require_object(job.get("qcp", {}), "qcp")
    execution = config.get("execution", config.get("execution_strategy"))
    if execution == "both" or (
        backend == "auto" and not config.keys() & {
            "execution", "execution_strategy", "call_vc", "assertion_vc", "invariant_vc"
        }
    ):
        if backend != "auto":
            raise JobError("paired execution requires Auto")
        from .execution_pair import run_pair
        return run_pair(job_path, job_bytes, job, output_dir, smt_timeout_ms, rocq_timeout_ms)
    if "itp" in job:
        raise JobError("ITP fallback settings require paired execution")
    if backend == "auto":
        from .auto_job import run_auto_job
        return run_auto_job(job_path, output_dir, smt_timeout_ms, rocq_timeout_ms)
    if backend != "native":
        raise JobError("backend must be auto or native")
    if smt_timeout_ms is not None or rocq_timeout_ms is not None:
        raise JobError("solver timeouts require the Auto backend")

    source_path = _resolve(base, job.get("source"), "source")
    source, source_sha256 = _read_source_snapshot(source_path)
    function = job.get("function")
    if not isinstance(function, str):
        raise JobError("function must be a string")
    spec_file_value = job.get("spec_file")
    spec_file_path: Path | None = None
    spec_sha256 = None
    if spec_file_value is not None:
        spec_file_path = _resolve(base, spec_file_value, "spec_file")
        spec_text, spec_sha256 = _read_source_snapshot(spec_file_path)
        source = attach_spec_to_source(
            source,
            spec_text,
            function,
        )

    from .concrete_search import project_entry, search
    from .instance import NoInstance, check_observation

    bind_cases = _job_bind_cases(job)

    output_dir.mkdir(parents=True, exist_ok=True)
    config = _parse_qcp_config(job, base, source_path.parent)
    signature_source = source_with_local_includes(
        source_path,
        config.include_dirs,
        primary_source=source,
    )

    provenance = _report_provenance(
        source_path, job_path, config.binary, config.qcip_root, signature_source, spec_file_path)
    provenance.update(source_sha256=source_sha256,
                      job_sha256=hashlib.sha256(job_bytes).hexdigest(),
                      spec_sha256=spec_sha256)
    inputs = {"source_sha256": source_path, "job_sha256": job_path,
              "binary_sha256": config.binary}
    if spec_file_path is not None:
        inputs["spec_sha256"] = spec_file_path

    results: list[dict[str, Any]] = []
    signatures = _extern_logic_signatures(signature_source)
    started = time.monotonic()
    # A bound entry can require several native runs. Keep their charge
    # together even when an import or layout retry stages another job.
    from .paired_entry import active_pair
    native_charges = {}
    share_native_timeout = False
    if (branch := active_pair()) is not None:
        pair, arm = branch
        share_native_timeout = pair.share_native_timeout
        with pair.lock:
            native_charges = pair.native_charges.setdefault(arm, {})

    def check_inputs():
        # Do not publish a verdict for old execution bytes under newly edited inputs.
        for name, path in inputs.items():
            try:
                unchanged = _sha256(path) == provenance[name]
            except OSError as error:
                raise JobError(f"run input unavailable during execution: {path}") from error
            if not unchanged:
                raise JobError(f"run input changed during execution: {path}")

    def execute_case(case, case_dir, *, candidate=None, replay_layout=None, replay_owned=None,
                     replay_vc=None, probe=False, witness=None, entry_cut=None):
        if candidate is not None:
            check_inputs()
        if case_dir.is_symlink() or (case_dir.exists() and not case_dir.is_dir()):
            raise JobError(f"case output path is not a directory: {case_dir}")
        if case_dir.exists():
            shutil.rmtree(case_dir)
        case_dir.mkdir(parents=True, exist_ok=True)
        generated_source = case_dir / "input.c"
        stdout_path = case_dir / "executor.json"
        stderr_path = case_dir / "stderr.log"
        vc_dir = case_dir / "vc"

        case_result: dict[str, Any] = {
            "id": case.case_id,
            "arguments": case.arguments,
            "bindings": case.values,
            "type_bindings": case.types,
            "spec": case.spec,
            "generated_source": str(generated_source),
        }
        if case.externals:
            case_result["externals"] = case.externals
        run_started = None
        try:
            unit = _bind_externals(source, function, case.externals)
            info = case_result["memory_search"] = {}
            if candidate is None:
                alternatives = [] if entry_attempts is not None else None
                case, generated, memory = search(
                    unit,
                    signature_source,
                    signatures,
                    source_path,
                    function,
                    case,
                    config,
                    case_dir,
                    info,
                    alternatives=alternatives,
                )
            else:
                case, generated, memory = candidate
                info["plan"] = memory.receipt()
            if case.memory is not None:
                info["fixed"] = True
                if job.get("qcp", {}).get("memory_scope") == "caller":
                    info["memory_scope"] = "caller"
            case_result.update(
                arguments=case.arguments,
                bindings=case.values,
                type_bindings=case.types,
                spec=case.spec,
                generated_inputs=generated,
            )
            # Only the proved footprint enters Require and the executor.
            # Keep the full caller snapshot for both frame checks and export.
            entry_memory = memory if replay_owned is None else replay_owned
            if replay_layout is not None:
                spec = _find_function_spec(unit, function, case.spec)
                specialized, entry_spec = project_entry(
                    unit,
                    spec,
                    function,
                    case,
                    signature_source,
                    entry_memory,
                    [],
                    entry="__tespec_bound",
                    replay_layout=replay_layout,
                )
            else:
                specialized, entry_spec = specialize_entry_source(
                    unit,
                    function,
                    case.values,
                    case.spec,
                    type_bindings=case.types,
                    signature_source=signature_source,
                    argument_bindings=case.arguments,
                )
            if witness is not None:
                from .body_witness import extend

                if not entry_spec or entry_spec == case.spec:
                    raise JobError("missing private entry for body witnesses")
                specialized = extend(specialized, function, entry_spec, witness, signature_source)
            specialized = _instantiate_call_types(specialized, function, case.types)
            specialized = _relocate_strategy_includes(specialized, source_path)
            annotation, guard_args = prepared_guard_activation(job, provenance["binary_sha256"])
            specialized += annotation
            if entry_cut is not None:
                if config.execution_strategy != "modular" or specialized != entry_cut.physical:
                    raise JobError("changed physical source before entry cut")
                specialized = entry_cut.source
            generated_source.write_text(specialized, encoding="utf-8")
            command = _qcp_command(
                config,
                generated_source,
                function,
                entry_spec,
                vc_dir,
            )
            command.extend(guard_args)
            command.append("--concrete-entry" if config.execution_strategy == "modular" else "--concrete-instance")
            if entry_memory is not None and (cells := entry_memory.entry_cells()) and (
                _supports_entry_cells(config.binary, provenance["binary_sha256"])
            ):
                command.extend(["--entry-cells", cells])
            run_started = time.monotonic()
            deadline = run_started + config.timeout_seconds
            if share_native_timeout or entry_cut is not None:
                deadline -= native_charges.get(case.case_id, 0.0)
                if entry_cut is not None:
                    deadline = min(deadline, entry_cut.deadline)
                if deadline <= run_started:
                    raise subprocess.TimeoutExpired(command, 0)
            values = {}
            attempts = []
            base_command = command
            queries = None
            duration = 0.0
            if (replay_vc and config.call_vc
                    and _supports_result_projections(config.binary, provenance["binary_sha256"])):
                from .effect_words import scalar_proposals

                try:
                    if _supports_effect_queries(config.binary, provenance["binary_sha256"]):
                        from .effect_queries import prepare
                        queries = prepare(replay_vc, signature_source, function, signatures)
                    proposals = scalar_proposals(
                        replay_vc, signature_source, function, signatures, case,
                        entry_memory, min(deadline, run_started + 4.0),
                    )
                except (JobError, ValueError, OSError, subprocess.SubprocessError) as error:
                    case_result["projection_query_error"] = str(error)
                    proposals = {}
                if proposals and time.monotonic() < deadline:
                    check_inputs()
                    if generated_source.read_bytes() != specialized.encode():
                        raise JobError("changed source during call projection")
                    values.update(proposals)
                    encoded = ";".join(f"{term}={v}" for term, v in values.items())
                    command = [*base_command, "--effect-values", encoded]
                    case_result["projection_query"] = {
                        "manifest": replay_vc["manifest"], "proposals": proposals,
                        "duration_seconds": round(time.monotonic() - run_started, 6),
                    }

            def run(command, **options):
                remaining = max(0, deadline - time.monotonic())
                if (share_native_timeout or entry_cut is not None) and not remaining:
                    raise subprocess.TimeoutExpired(command, 0)
                return _run_measured(
                    command, cwd=config.binary.parent.parent,
                    timeout=remaining,
                    metrics_path=case_dir / ".qcp-rss-kb", **options,
                )

            while True:
                attempt_started = time.monotonic()
                if queries is None:
                    completed, rss, cpu = run(command)
                else:
                    from .effect_queries import channel

                    with channel(queries) as fd:
                        completed, rss, cpu = run(command, query_fd=fd)
                    if queries.answers:
                        case_result["predicate_queries"] = queries.answers
                duration += time.monotonic() - attempt_started
                stdout_path.write_text(completed.stdout, encoding="utf-8")
                stderr_path.write_text(completed.stderr, encoding="utf-8")
                vc = _write_vc_manifest(
                    vc_dir,
                    generated_source,
                    source_path,
                    config.qcip_root,
                    function,
                    case.case_id,
                    signature_source,
                    executor_output=completed.stdout,
                    include_dirs=config.include_dirs,
                    opaque_imports=(job["field_layout_context"].get("opaque_imports")
                                    if isinstance(job.get("field_layout_context"), dict) else None),
                )
                verdict = _executor_result(completed.stdout, completed.returncode, vc,
                                           expected_strategy=config.execution_strategy,
                                           expected_vcs=(config.call_vc, config.assertion_vc, config.invariant_vc))
                attempts.append((rss, cpu))
                if (entry_attempts is None or not config.call_vc or len(attempts) >= 5
                        or verdict.get("status") != "UNKNOWN"
                        or verdict.get("reason") not in {"symbolic_external_call", "unresolved_call_permission"}):
                    break

                # A symbolic continuation can stop before emitting any VC.
                # Its already checked entry has the same logical imports.
                context = vc if vc["files"].get("goal") else replay_vc
                if not context:
                    break
                query_started = time.monotonic()
                try:
                    inline = config.execution_strategy == "inline"
                    proposals = {}
                    if inline and "TESPEC_WORD " in completed.stderr:
                        from .effect_words import propose
                        proposals = propose(context, completed.stderr, values, deadline)
                    if (not proposals and replay_vc and verdict["reason"] == "unresolved_call_permission"
                            and _supports_effect_columns(config.binary, provenance["binary_sha256"])
                            and not any(k.startswith("I:") for k in values)):
                        from .effect_columns import hints
                        proposals = hints(
                            replay_vc, signature_source, function, case,
                            verdict.get("executor_error") or {}, deadline, inline=inline,
                        )
                        context = replay_vc
                except (JobError, ValueError, OSError, KeyError, RecursionError, subprocess.SubprocessError) as error:
                    case_result["effect_query_error"] = str(error)
                    break
                if not proposals or proposals.keys() & values.keys() or time.monotonic() >= deadline:
                    break
                values.update(proposals)
                encoded = ";".join(f"{term}={v}" for term, v in values.items())
                if len(encoded) > 32768:
                    break
                check_inputs()
                if generated_source.read_bytes() != specialized.encode():
                    raise JobError("changed source during call effect synthesis")
                prefix = case_dir / f"effect-request-{len(attempts)}"
                stdout_path.rename(prefix.with_suffix(".json"))
                stderr_path.rename(prefix.with_suffix(".log"))
                case_result.setdefault("effect_queries", []).append({
                    "manifest": context["manifest"], "proposals": proposals,
                    "request": str(prefix.with_suffix(".log")),
                    "duration_seconds": round(time.monotonic() - query_started, 6),
                })
                vc_dir = case_dir / f"vc-replay-{len(attempts)}"
                command = [*base_command, "--effect-values", encoded]
                command[command.index("--coq-output-dir") + 1] = str(vc_dir)
            peak_rss_kb = max((r for r, _ in attempts if r is not None), default=None)
            cpu_seconds = (sum(t for _, t in attempts)
                           if all(t is not None for _, t in attempts) else None)
            try:
                check_observation(verdict, completed.stdout, generated)
                if memory is not None and verdict.get("status") != "ERROR":
                    actual = verdict.get("instance", {}).get("initial_memory")
                    info["exact_memory_match"] = memory.matches(actual)
                    if memory.global_arrays and verdict.get("precondition_result") == "SAT":
                        info["global_array_match"] = memory.verified_global_arrays(
                            vc, verdict.get("preconditions", []), actual
                        )
                        if not info["global_array_match"]:
                            raise NoInstance("global array readback does not match QCP's entry")
                    if (case.memory is not None and verdict.get("precondition_result") == "SAT"
                            and not info["exact_memory_match"]):
                        if job.get("qcp", {}).get("memory_scope") != "caller":
                            raise JobError("observed entry differs from the fixed memory binding")
                        info["caller_frame"] = memory.check_frame(verdict["instance"])
                    if memory.sources:
                        info["observed_read_addresses"] = memory.readback(
                            actual, (value for value in case.arguments.values() if type(value) is int)
                        )
            except JobError as error:
                if "instance" in verdict:
                    verdict["instance"]["complete"] = False
                    verdict["instance"].pop("entry_confirmed", None)
                verdict.update(
                    status="ERROR", overall="ERROR", satisfied=None,
                    reason="invalid_instance_observation", error=str(error),
                    test_result=None,
                )
            if "field_layout_context" in job:
                from .layout_job import validate_layout_context

                # Layout validation still fails closed when the executor stops
                # before writing a goal. Keep the diagnostic that explains why.
                if verdict.get("status") == "ERROR" and verdict.get("executor_error"):
                    case_result["executor_error"] = verdict["executor_error"]
                guard_check = validate_layout_context(job["field_layout_context"], vc, provenance["runtime_source_sha256"],
                                        incomplete_without_goal=(not guard_args and verdict.get("status") == "UNKNOWN"
                                                                 and verdict.get("execution_completed") is False))
                if guard_check:
                    case_result["auto_guard_recheck"] = guard_check
                if guard_args:
                    prepared_guard_activation(job, provenance["binary_sha256"])
            case_result.update(
                {
                    **verdict,
                    "returncode": completed.returncode,
                    "generated_source_sha256": _sha256(generated_source),
                    "duration_seconds": round(duration, 6),
                    "peak_rss_kb": peak_rss_kb,
                    "cpu_seconds": cpu_seconds,
                    "command": command,
                    "stdout": str(stdout_path),
                    "stderr": str(stderr_path),
                    "vc": vc,
                }
            )
        except NoInstance as error:
            case_result.update(
                status="UNKNOWN", reason="no_concrete_candidate", error=str(error),
                execution_completed=False, satisfied=None,
                phases={"precondition": "UNKNOWN", "execution": "NOT_RUN",
                        "safety": "NOT_RUN", "postcondition": "NOT_RUN",
                        "annotations": "NOT_RUN"},
            )
        except JobError as error:
            case_result.update(
                {
                    "status": "ERROR",
                    "satisfied": None,
                    "reason": ("field_layout_context_mismatch" if isinstance(error, FieldLayoutMismatch)
                               else "invalid_bindings"),
                    "error": str(error),
                }
            )
        except subprocess.TimeoutExpired as error:
            rss_path = case_dir / ".qcp-rss-kb"
            try:
                timeout_peak_rss_kb = int(
                    rss_path.read_text(encoding="utf-8").split()[0]
                )
            except (OSError, ValueError, IndexError):
                timeout_peak_rss_kb = None
            rss_path.unlink(missing_ok=True)
            stdout_path.write_text(_subprocess_text(error.stdout), encoding="utf-8")
            stderr_path.write_text(_subprocess_text(error.stderr), encoding="utf-8")
            case_result.update(
                {
                    "status": "UNKNOWN",
                    "satisfied": None,
                    "reason": "qcp_timeout",
                    "error": f"QCP exceeded {config.timeout_seconds:g} seconds",
                    "stdout": str(stdout_path),
                    "stderr": str(stderr_path),
                    "command": command,
                    "phases": {
                        name: "UNKNOWN"
                        for name in (
                            "precondition",
                            "safety",
                            "postcondition",
                            "annotations",
                        )
                    },
                    "vc": _write_vc_manifest(
                        vc_dir,
                        generated_source,
                        source_path,
                        config.qcip_root,
                        function,
                        case.case_id,
                        signature_source,
                        include_dirs=config.include_dirs,
                    ),
                    "duration_seconds": round(time.monotonic() - run_started, 6),
                    "peak_rss_kb": timeout_peak_rss_kb,
                }
            )
        finally:
            if run_started is not None:
                elapsed = max(time.monotonic() - run_started, case_result.get("duration_seconds", 0))
                total = native_charges.get(case.case_id, 0.0) + elapsed
                case_result["native_elapsed_seconds"] = native_charges[case.case_id] = total
        case_result.setdefault(
            "residual_vcs", case_result.get("vc", {}).get("residual_goals", [])
        )
        case_result.setdefault(
            "phases",
            {
                name: "NOT_CHECKED"
                for name in ("precondition", "safety", "postcondition", "annotations")
            },
        )
        case_result.setdefault("scope", "NOT_REPORTED")
        case_result.setdefault("abstraction_events", [])
        case_result.setdefault("overall", case_result["status"])
        entry = case_result["phases"].get("precondition")
        case_result.setdefault(
            "precondition_result", entry if entry in {"SAT", "UNSAT"} else "UNKNOWN"
        )
        case_result.setdefault(
            "test_result",
            case_result["status"]
            if case_result["status"] in {"PASS", "FAIL", "UNKNOWN"}
            else None,
        )
        case_result.setdefault("mode", vc_label(config.call_vc, config.assertion_vc))
        case_result.setdefault("call_vc", config.call_vc)
        case_result.setdefault("assertion_vc", config.assertion_vc)
        case_result.setdefault("invariant_vc", config.invariant_vc)
        case_result.setdefault("requested_execution_strategy", config.execution_strategy)
        case_result.setdefault(
            "evidence", {"decision_backend": "qcp-smt", "certificate": "NOT_CHECKED"}
        )
        case_result.setdefault(
            "resources",
            {
                "wall_seconds": case_result.get("duration_seconds"),
                "cpu_seconds": case_result.get("cpu_seconds"),
                "measurement": "GNU time; executor and children; maximum process RSS",
                "peak_rss_kib": case_result.get("peak_rss_kb"),
            },
        )
        if entry_attempts is None:
            from .auto_bound_entry import check_logic_inputs

            check_logic_inputs(case_result, int(config.timeout_seconds * 1000))
        if case_result.get("reason") == "modular_boundary_frame_unknown":
            from .native_boundary import finalize_native_boundary

            finalize_native_boundary(case_result, function)
        if (entry_attempts is not None and not probe and witness is None and case.spec
                and entry_cut is None
                and case_result.get("reason") in {"inline_unbound_annotation", "modular_unbound_annotation"}
                and case_result.get("precondition_result") == "SAT" and memory and memory.fixed
                and replay_owned is None):
            from .body_witness import replay

            recover = partial(
                replay, execute=execute_case, folder=case_dir, unit=unit, function=function,
                signatures=signatures, candidate=(case, generated, memory),
                replay_layout=replay_layout, replay_vc=replay_vc,
            )
            if candidate is None:
                # Resolve short import names before compiling the body query.
                entry_attempts[case.case_id] = recover
            else:
                case_result = recover(case_result, timeout=config.timeout_seconds)
        if (entry_attempts is not None and not probe and candidate is None
                and case_result.get("reason") == "concrete_entry_unavailable"):
            entry_attempts[case.case_id] = (
                execute_case, case_dir, (case, generated, memory), alternatives,
            )
        if (owned_attempts is not None and not probe and candidate is None
                and case_result.get("reason") == "residual_vc_requires_proof"
                and case_result.get("instance", {}).get("predicate_view")
                and case_result.get("memory_search", {}).get("fixed")):
            owned_attempts[case.case_id] = (
                execute_case, case_dir, (case, generated, memory), case_result,
                provenance, annotation,
            )
        if candidate is not None:
            check_inputs()
            if signature_source != source_with_local_includes(
                source_path, config.include_dirs, primary_source=source
            ):
                raise JobError("entry source includes changed during execution")
        return case_result

    for case in bind_cases:
        results.append(execute_case(case, output_dir / "artifacts" / case.case_id))

    check_inputs()

    counts = {
        status: sum(result["status"] == status for result in results)
        for status in CASE_STATUSES
    }
    itp_vcs = [
        task for result in results
        if admitted_instance(result)
        if (task := decision_itp_task(result, function)) is not None
    ]
    report = {
        "schema": "qcp-spectest-report/v1",
        "job": str(job_path),
        "source": str(source_path),
        "spec_file": str(spec_file_path) if spec_file_path is not None else None,
        "function": function,
        "qcp_binary": str(config.binary),
        "provenance": provenance,
        "vc_policy": {
            "mode": vc_label(config.call_vc, config.assertion_vc),
            "call_vc": config.call_vc,
            "assertion_vc": config.assertion_vc,
            "invariant_vc": config.invariant_vc,
            "binding": "concrete-entry",
            "execution_strategy": config.execution_strategy,
            "execution_semantics": execution_semantics(config.execution_strategy),
            "loops": "execute_iterations" if config.execution_strategy == "inline" else "symbolic_invariants_or_finite_frontiers",
            "defined_function_calls": "execute_bodies" if config.execution_strategy == "inline" else "retain_symbolic_contract_postconditions",
            "intermediate_boundaries": config.call_vc or config.assertion_vc or config.invariant_vc,
            "declaration_calls": (
                "checked_concrete_models_or_symbolic"
                if any(result.get("declaration_call_policy") == "checked-effects/v2" for result in results)
                else "sample_contract_postconditions"
                if any(result.get("declaration_call_policy") == "contract-sample/v1"
                       for result in results)
                else ("retain_symbolic_contract_postconditions"
                      if any(result.get("declaration_call_policy") == "contract-symbolic/v1" for result in results)
                      else ("sample_or_retain_symbolic_contract_postconditions"
                            if any(result.get("declaration_call_policy") == "contract-sample-or-symbolic/v2" for result in results)
                            else "not_reported_by_executor"))
            ),
            "call_depth_limit": config.call_depth_limit,
            "loop_unroll_limit": config.loop_unroll_limit or 1024,
        },
        "results": results,
        "itp_vcs": itp_vcs,
        "summary": {
            "total": len(results),
            **counts,
            "specification_only": sum(
                result.get("scope") == "specification-only" for result in results
            ),
            "duration_seconds": round(time.monotonic() - started, 6),
            "executor_cpu_seconds": (
                round(sum(result["cpu_seconds"] for result in results), 6)
                if all(
                    isinstance(result.get("cpu_seconds"), (int, float))
                    for result in results
                )
                else None
            ),
            "peak_rss_kb": max(
                (
                    result["peak_rss_kb"]
                    for result in results
                    if isinstance(result.get("peak_rss_kb"), int)
                ),
                default=None,
            ),
        },
    }
    report["resolved_binds"] = _write_resolved_binds(output_dir / "artifacts", results)
    report["summary"]["concrete_executions"] = sum(
        r.get("instance", {}).get("complete") is True for r in results
    )
    report_path = output_dir / "report.json"
    report_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    report["report"] = str(report_path)
    return report


_FORBIDDEN_MANUAL_PROOF = re.compile(
    r"(?mi)^\s*(?:(?:Local|Global|Polymorphic|Monomorphic)\s+)*"
    r"(?:Axiom|Conjecture|Hypotheses?|Parameters?|Variables?|Context)\b"
    r"|\b(?:Admitted|admit|Abort)\b"
)


def _default_coqc_command() -> list[str]:
    coqc = shutil.which("coqc")
    if coqc is not None:
        return [coqc]
    opam = shutil.which("opam")
    if opam is not None:
        return [opam, "exec", "--switch=qcp-8.20", "--", "coqc"]
    raise JobError("neither opam nor coqc is available for proof checking")


@lru_cache(maxsize=16)
def _runtime_load_paths(separation_logic: Path) -> tuple[str, ...]:
    mappings = (
        ("-R", "flocq/src", "Flocq"),
        ("-R", "SeparationLogic", "SimpleC.SL"),
        ("-Q", "Verification", "SimpleC.Verification"),
        ("-R", "unifysl", "Logic"),
        ("-R", "sets", "SetsClass"),
        ("-R", "compcert_lib", "compcert.lib"),
        ("-R", "auxlibs", "AUXLib"),
        ("-R", "examples", "SimpleC.EE"),
        ("-R", "stdlib", "SimpleC.StdLib"),
        ("-R", "StrategyLib", "SimpleC.StrategyLib"),
        ("-R", "Common", "SimpleC.Common"),
        ("-R", "fixedpoints", "FP"),
        ("-R", "MonadLib", "MonadLib"),
        ("-R", "listlib", "ListLib"),
        ("-R", "MaxMinLib", "MaxMinLib"),
        ("-R", "GraphLib", "GraphLib"),
        ("-R", "SumLib", "SumLib"),
        ("-R", "tracelib", "TraceLib"),
        ("-R", "coq-record-update/src", "RecordUpdate"),
        ("-Q", "algorithms", "Algorithms"),
    )
    args = []
    for flag, folder, logical in mappings:
        args.extend((flag, str(separation_logic / folder), logical))
    return tuple(args)


def _coq_load_path_args(
    separation_logic: Path,
    vc_dir: Path,
    dependency_root: Path | None = None,
) -> list[str]:
    args = ["-Q", str(vc_dir), "", *_runtime_load_paths(separation_logic)]
    if dependency_root is not None:
        args.extend(("-Q", str(dependency_root), ""))
    return args


def check_vc_proof(
    manifest_path: Path,
    coqc_command: list[str] | None = None,
    timeout_seconds: float = 120,
) -> dict[str, Any]:
    """Compile a model- or human-filled residual proof without using an LLM."""

    manifest_path = manifest_path.expanduser().resolve()
    # A rejected or unfinished retry must never leave a previous PASS on disk.
    proof_report = manifest_path.parent / "proof_report.json"
    proof_report.unlink(missing_ok=True)
    try:
        manifest_bytes = manifest_path.read_bytes()
        manifest = json.loads(manifest_bytes)
    except (OSError, json.JSONDecodeError) as error:
        raise JobError(f"cannot read VC manifest {manifest_path}: {error}") from error
    manifest = _require_object(manifest, "VC manifest")
    if manifest.get("schema") != "qcp-spectest-vc-manifest/v1":
        raise JobError("unsupported VC manifest schema")
    if timeout_seconds <= 0:
        raise JobError("proof timeout must be positive")

    raw_files = _require_object(manifest.get("files"), "VC manifest files")
    files: dict[str, Path] = {}
    for name in ("goal", "proof_auto", "proof_manual", "goal_check"):
        raw_path = raw_files.get(name)
        if not isinstance(raw_path, str):
            raise JobError(f"VC manifest has no generated {name} file")
        path = Path(raw_path).expanduser().resolve()
        if not path.is_file():
            raise JobError(f"VC file does not exist: {path}")
        files[name] = path
    vc_dir = manifest_path.parent
    if any(path.parent != vc_dir for path in files.values()):
        raise JobError("all VC files must be direct children of the manifest directory")

    immutable = _require_object(manifest.get("immutable_sha256"), "VC immutable_sha256")
    input_hashes = {manifest_path: hashlib.sha256(manifest_bytes).hexdigest()}
    for name in ("goal", "proof_auto", "goal_check"):
        expected = immutable.get(name)
        if not isinstance(expected, str) or _sha256(files[name]) != expected:
            raise JobError(f"generated VC file was modified: {files[name]}")
        input_hashes[files[name]] = expected

    # Import lazily: the complete-certificate checker shares our load-path helper.
    # Coq commands need not start a line; reuse its token-level escape checks.
    from .certificates import (
        ASSUMPTION_IDENTITIES,
        IDENT,
        QUALIFIED,
        TRUSTED_ASSUMPTIONS,
        assumption_audit_from_output,
        check_candidate_commands,
        check_dependency_namespace,
        goal_interface,
    )

    manual_bytes = files["proof_manual"].read_bytes()
    manual = manual_bytes.decode("utf-8", errors="replace")
    manual_sha256 = hashlib.sha256(manual_bytes).hexdigest()
    input_hashes[files["proof_manual"]] = manual_sha256
    check_candidate_commands(manual)
    forbidden = _FORBIDDEN_MANUAL_PROOF.search(manual)
    if forbidden is not None:
        token = forbidden.group(0).strip().split()[0]
        raise JobError(f"manual proof still contains a forbidden proof escape: {token}")
    automatic = files["proof_auto"].read_text(encoding="utf-8", errors="replace")
    check_candidate_commands(automatic)
    if _FORBIDDEN_MANUAL_PROOF.search(automatic):
        raise JobError(
            "automatic proof contains unchecked placeholders; "
            "the VC group has no replayable certificate"
        )
    residual_goals = manifest.get("residual_goals")
    if not isinstance(residual_goals, list) or not all(
        isinstance(item, str) for item in residual_goals
    ):
        raise JobError("VC manifest residual_goals must be an array of names")
    proved = set(
        re.findall(
            r"(?m)^\s*Lemma\s+(proof_of_[A-Za-z_][A-Za-z0-9_]*)\s*:",
            manual,
        )
    )
    missing = sorted(set(residual_goals) - proved)
    if missing:
        raise JobError("manual proof is missing residual lemmas: " + ", ".join(missing))

    raw_root = manifest.get("qcip_root")
    if not isinstance(raw_root, str):
        raise JobError("VC manifest qcip_root must be a path")
    separation_logic = Path(raw_root).expanduser().resolve() / "SeparationLogic"
    if not (separation_logic / "_CoqProject").is_file():
        raise JobError(f"QCP SeparationLogic tree does not exist: {separation_logic}")

    dependency_root = (vc_dir / "dependencies").resolve()
    dependency_files: list[Path] = []
    raw_dependencies = manifest.get("coq_dependencies", [])
    if not isinstance(raw_dependencies, list):
        raise JobError("VC manifest coq_dependencies must be an array")
    for index, raw_dependency in enumerate(raw_dependencies):
        dependency = _require_object(
            raw_dependency, f"VC manifest coq_dependencies[{index}]"
        )
        module = dependency.get("module")
        staged_raw = dependency.get("staged")
        expected = dependency.get("sha256")
        if (
            not isinstance(module, str)
            or re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.]*", module) is None
            or not isinstance(staged_raw, str)
            or not isinstance(expected, str)
        ):
            raise JobError(f"invalid VC manifest coq_dependencies[{index}]")
        check_dependency_namespace(module, separation_logic)
        staged = Path(staged_raw).expanduser().resolve()
        expected_path = (
            dependency_root / Path(*module.split(".")).with_suffix(".v")
        ).resolve()
        if staged != expected_path or not staged.is_file():
            raise JobError(f"invalid or missing staged Coq dependency: {staged}")
        if _sha256(staged) != expected:
            raise JobError(f"staged Coq dependency was modified: {staged}")
        input_hashes[staged] = expected
        dependency_files.append(staged)

    entries = goal_interface(files["goal"].read_text(encoding="utf-8"))

    stdout_log = vc_dir / "proof_check.stdout.txt"
    stderr_log = vc_dir / "proof_check.stderr.txt"
    stdout_parts: list[str] = []
    stderr_parts: list[str] = []
    compiled: list[str] = []

    def save_report(report: dict[str, Any]) -> dict[str, Any]:
        stdout_log.write_text("\n".join(stdout_parts), encoding="utf-8")
        stderr_log.write_text("\n".join(stderr_parts), encoding="utf-8")
        report["report"] = str(proof_report)
        proof_report.write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        return report

    prefix = list(coqc_command or _default_coqc_command())
    try:
        version = subprocess.run(
            [*prefix, "-v"],
            cwd=separation_logic,
            capture_output=True,
            text=True,
            timeout=min(timeout_seconds, 15),
            check=False,
        )
    except subprocess.TimeoutExpired as error:
        stdout_parts.append(_subprocess_text(error.stdout))
        stderr_parts.append(_subprocess_text(error.stderr))
        return save_report({
            "schema": "qcp-spectest-proof-report/v1", "status": "UNKNOWN",
            "satisfied": None, "reason": "coq_version_timeout",
            "case_id": manifest.get("case_id"), "function": manifest.get("function"),
            "compiled": compiled, "stdout": str(stdout_log), "stderr": str(stderr_log),
        })
    version_output = version.stdout + "\n" + version.stderr
    if version.returncode != 0 or not COQ_VERSION_RE.search(version_output):
        raise JobError(
            "proof checking requires Coq 8.20.1; got: "
            + version_output.strip().replace("\n", " ")[:300]
        )

    load_paths = _coq_load_path_args(
        separation_logic,
        vc_dir,
        dependency_root if dependency_files else None,
    )
    started = time.monotonic()

    def compile_unit(compile_path: Path):
        command = [*prefix, *load_paths, str(compile_path)]
        try:
            completed = subprocess.run(
                command, cwd=separation_logic, capture_output=True, text=True,
                timeout=timeout_seconds, check=False,
            )
        except subprocess.TimeoutExpired as error:
            stdout_parts.append(_subprocess_text(error.stdout))
            stderr_parts.append(_subprocess_text(error.stderr))
            return save_report({
                "schema": "qcp-spectest-proof-report/v1", "status": "UNKNOWN",
                "satisfied": None, "reason": "coq_proof_timeout",
                "failed_file": str(compile_path), "compiled": compiled,
                "stdout": str(stdout_log), "stderr": str(stderr_log),
            })
        stdout_parts.append(f"$ {' '.join(command)}\n{completed.stdout}")
        stderr_parts.append(f"$ {' '.join(command)}\n{completed.stderr}")
        if completed.returncode != 0:
            return save_report({
                "schema": "qcp-spectest-proof-report/v1", "status": "UNKNOWN",
                "satisfied": None, "reason": "coq_proof_failed",
                "returncode": completed.returncode, "failed_file": str(compile_path),
                "compiled": compiled, "stdout": str(stdout_log),
                "stderr": str(stderr_log),
            })
        compiled.append(str(compile_path))
        return completed

    compile_units = [
        *dependency_files,
        *(files[name] for name in ("goal", "proof_auto", "proof_manual", "goal_check")),
    ]
    for compile_path in compile_units:
        outcome = compile_unit(compile_path)
        if isinstance(outcome, dict):
            return outcome

    # Compile a controller-owned interface and audit its transitive assumptions.
    # User libraries may contain assumptions even when the edited proof has none.
    modules = [files[name].stem for name in ("goal", "proof_auto", "proof_manual")]
    if any(re.fullmatch(IDENT, module) is None for module in modules):
        raise JobError("unsupported generated Coq module name")
    imports = "Require Import " + " ".join(modules) + ".\n"
    assumptions = []
    identities = []
    audit_reason = None
    with tempfile.TemporaryDirectory(prefix="tespec-proof-audit-") as audit_directory:
        audit_path = Path(audit_directory) / "LegacyAssumptions.v"
        audit_path.write_text(
            imports + f"Module Checked : {modules[0]}.VC_Correct.\n"
            + f"Include {modules[1]}.\nInclude {modules[2]}.\nEnd Checked.\n"
            + "Set Printing Width 1000000.\n"
            + "".join(f"Print Assumptions Checked.{name}.\n" for name, _ in entries),
            encoding="utf-8",
        )
        outcome = compile_unit(audit_path)
        if isinstance(outcome, dict):
            return outcome
        # Print Assumptions writes stdout. Appending separately captured stderr
        # would move earlier warnings into the final axiom block.
        audit = outcome.stdout
        observed, unsupported = assumption_audit_from_output(audit)
        assumptions = sorted(observed)
        blocks = audit.count("Axioms:") + audit.count("Closed under the global context")
        if unsupported:
            audit_reason = "unsupported_assumption_records"
        elif blocks != len(entries) or ("Axioms:" in audit and not observed):
            audit_reason = "assumption_audit_incomplete"
        elif observed - TRUSTED_ASSUMPTIONS:
            audit_reason = "unapproved_transitive_assumptions"
        elif observed:
            # Match the identities, not merely Print Assumptions' abbreviated names.
            identity_path = Path(audit_directory) / "LegacyAssumptionIdentities.v"
            identity_path.write_text(
                imports + "".join(f"Locate {name}.\n" for name in assumptions),
                encoding="utf-8",
            )
            outcome = compile_unit(identity_path)
            if isinstance(outcome, dict):
                return outcome
            identities = re.findall(
                rf"(?m)^Constant ({QUALIFIED})\s*$", outcome.stdout,
            )
            if identities != [ASSUMPTION_IDENTITIES[name] for name in assumptions]:
                audit_reason = "assumption_identity_mismatch"

    # coqc may have consumed an older file while an editor or another task
    # changes its source. Never attach that compiled proof to the changed inputs.
    changed_inputs = []
    for input_path, expected in input_hashes.items():
        try:
            unchanged = _sha256(input_path) == expected
        except OSError:
            unchanged = False
        if not unchanged:
            changed_inputs.append(str(input_path))
    if changed_inputs:
        audit_reason = "proof_inputs_changed_during_check"

    report = {
        "schema": "qcp-spectest-proof-report/v1",
        "status": "UNKNOWN" if audit_reason else "PASS",
        "satisfied": None if audit_reason else True,
        "reason": audit_reason or "residual_vc_proved_by_coq",
        "case_id": manifest.get("case_id"),
        "function": manifest.get("function"),
        "residual_goals": residual_goals,
        "compiled": compiled,
        "manifest_sha256": input_hashes[manifest_path],
        "proof_manual_sha256": manual_sha256,
        "changed_inputs": changed_inputs,
        "coq_version": version_output.strip().splitlines()[0],
        "duration_seconds": round(time.monotonic() - started, 6),
        "stdout": str(stdout_log), "stderr": str(stderr_log),
        "check_scope": "coq-compilation-and-assumption-audit",
        "independent_kernel_replay": "NOT_RUN",
        "assumptions": assumptions,
        "assumptions_audited_goals": blocks,
        "unsupported_assumption_records": unsupported,
        "assumption_identities": identities,
        "unexpected_assumptions": sorted(set(assumptions) - TRUSTED_ASSUMPTIONS),
    }
    return save_report(report)
