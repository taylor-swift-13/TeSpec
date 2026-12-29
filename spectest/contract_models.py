"""Mine *candidate* mathematical observations from transparent Rocq equations.

Retrieval uses only the interface name, signature and a decoded entry.
A spelling match can suggest a model but cannot certify that a client
requires it. Each suggestion carries its source and local dependency set.
The caller audits overlap with the target separately.
"""

import hashlib
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from . import core, qcp_import
from .auto_definitions import require
from .certificates import strip_comments
from .contract_branch import checked_branch
from .contract_folds import _ID, Folds, _header, _match
from .errors import JobError
from .heap_encoding import type_info
from .predicate_imports import _commands

_HEADER = re.compile(
    rf"(?:Definition|Fixpoint) ({_ID})\s*((?:\((?:{_ID} )*{_ID}\s*:\s*(?:list )?Z\)\s*)+)"
    rf"(?::\s*((?:list )?Z)\s*)?:= (.+)"
)
_DECISIONS = {
    "Z_le_gt_dec": "Z.leb",
    "Z_gt_le_dec": "Z.gtb",
    "Z_lt_ge_dec": "Z.ltb",
    "Z_ge_lt_dec": "Z.geb",
    "Z.eq_dec": "Z.eqb",
}


@dataclass(frozen=True)
class _Model:
    source: str
    sha256: str
    line: int
    name: str
    domain: tuple
    result: str
    definitions: tuple
    graph: tuple


def _words(name):
    return re.sub(r"([a-z])([A-Z])", r"\1_\2", name).casefold().split("_")


def _matches(name, function):
    """Match a whole name or a lexical component, allowing type qualifiers."""
    tokens = [t for t in _words(name) if t not in {"list", "z"}]
    return name == function or (
        len(tokens) == 1
        and len(tokens[0]) >= 3
        and any(t.endswith(tokens[0]) for t in _words(function))
    )


def _normalize(cmd, lists):
    if lists:
        cmd = cmd.replace("[]", "nil")
        cmd = re.sub(rf"\[({_ID})\]", r"(cons \1 nil)", cmd)
    # Integer decisions under a conditional select exactly the same arms.
    return re.sub(
        r"\bif (\w+(?:\.\w+)?) ",
        lambda m: "if " + _DECISIONS.get(m[1], m[1]) + " ",
        cmd,
    )


_PRIMITIVES = frozenset(_DECISIONS.values()) | {"nil", "cons"}


def _dependencies(cmd, name):
    """Collect free equation symbols from both arms, before running a model."""
    params, body = _header(name, cmd)

    def symbols(expr, bound):
        require(not bound & _PRIMITIVES, "shadowed_model_primitive")
        names = set(re.findall(rf"{_ID}(?:\.{_ID})*", expr))
        return names - bound - {"if", "then", "else"} - _PRIMITIVES

    if not body.startswith("match "):
        return symbols(body, set(params))
    subject, arms = _match(body)
    result = symbols(subject, set(params))
    for pattern, rhs in arms:
        fields = set()
        if pattern not in {"nil", "_"}:
            m = re.fullmatch(rf"({_ID}) :: ({_ID})", pattern)
            require(m, "unsupported_model_pattern")
            fields.update(m.groups())
        result.update(symbols(rhs, set(params) | fields))
    return result


def _library(source, raw):
    """Read computational declarations only, including inferred local helpers."""
    text = strip_comments(raw.decode())
    explicit, defs, graph = {}, {}, {}
    commands = _commands(raw)
    integer = lists = proof = False
    # Local declarations cannot redefine the primitives below, even by
    # opaque or inferred declarations outside the equation grammar.
    primitives = set(_DECISIONS) | {"nil", "cons", "ListNotations", "list", "Z"}
    offset = 0
    for original in commands:
        start = text.index(original, offset)
        offset = start + len(original)
        c = " ".join(original.split())
        if re.match(
            r"(?:Proof|Lemma|Theorem|Fact|Remark|Proposition|Corollary|Goal)\b", c
        ):
            proof = True
        if proof:
            if c in ("Defined", "Qed", "Admitted", "Abort"):
                proof = False
            continue
        if re.match(
            r"(?:(?:Local|Global) )?(?:Module|Section|Infix|Notation|Reserved Notation) ",
            c,
        ):
            return
        declared = re.match(
            rf"(?:(?:Local|Global) )?(?:Definition|Fixpoint|Parameter|Axiom|Variable|Inductive) ({_ID})",
            c,
        )
        if declared and (declared[1] in primitives or declared[1] in defs):
            return
        if c == "Import ListNotations":
            lists = True
        if c.endswith(" Scope Z_scope"):
            integer = "Open Scope" in c
        if not integer or not (m := _HEADER.fullmatch(c)):
            continue
        name, groups, ty, _ = m.groups()
        if not lists and "[" in c:
            continue
        equation = _normalize(c, lists)
        try:
            symbols = _dependencies(equation, name)
        except (JobError, ValueError):
            continue
        if not symbols <= defs.keys() | {name}:
            continue
        defs[name] = equation
        graph[name] = symbols
        if ty:
            domain = []
            for group in re.findall(r"\(([^()]*)\)", groups):
                names, kind = group.split(":")
                domain.extend([kind.strip()] * len(names.split()))
            explicit[name] = (tuple(domain), ty, text.count("\n", 0, start) + 1)
    digest = hashlib.sha256(raw).hexdigest()
    for name, (domain, ty, line) in explicit.items():
        used = set()
        todo = [name]
        while todo:
            key = todo.pop()
            if key not in used:
                used.add(key)
                todo.extend(graph[key])
        equations = tuple((k, defs[k]) for k in sorted(used))
        edges = tuple((k, tuple(sorted(graph[k]))) for k in sorted(used))
        yield _Model(source, digest, line, name, domain, ty, equations, edges)


@lru_cache(maxsize=4)
def _index(root):
    library = root / "SeparationLogic"
    candidates = []
    for file in sorted(library.rglob("*.v")):
        if re.search(
            r"(?:^|[_/])(?:goal|proofs?|strategy)(?:[_/]|$)",
            file.relative_to(root).with_suffix("").as_posix().lower(),
        ):
            continue
        if not file.resolve().is_relative_to(root):
            continue
        try:
            raw = file.read_bytes()
            if not re.search(rb"\)\s*:\s*(?:list\s+)?Z\s*:=", raw):
                continue
            candidates.extend(tuple(_library(file.relative_to(root).as_posix(), raw)))
        except (OSError, UnicodeError, JobError, ValueError):
            continue
    return tuple(candidates)


class _Equations(Folds):
    """Reuse the finite constructor reducer and tabulate closed applications."""

    def __init__(self, model):
        super().__init__(dict(model.definitions), {})
        self.cache = {}

    def _call(self, name, args, depth):
        if name not in self.commands:
            require(name in _PRIMITIVES, "opaque_model_call")
            return super()._call(name, args, depth)
        key = (name, tuple(tuple(v) if isinstance(v, list) else v for v in args))
        if key not in self.cache:
            self.cache[key] = super()._call(name, args, depth)
        return self.cache[key]

    def evaluate(self, model, args):
        # Evaluate unary structural recurrences bottom-up. The table avoids
        # making the Python recursion bound a limit on vector length.
        if model.domain == ("list Z",):
            for n in range(len(args[0]), 0, -1):
                self._call(model.name, [args[0][n:]], 0)
        return self._call(model.name, args, 0)


def _bytes(base, ty, values):
    result = []
    for v in values:
        require(type(v) is int and ty.lower <= v <= ty.upper, "model_element_range")
        for k in reversed(range(ty.size)):
            result.append([base + len(result), (v >> (8 * k)) & 255])
    return result


def _inputs(contract, entry):
    """Project scalar parameters and owned contiguous integer vectors.

    Drop length arguments only when their equality to the observed size is
    checked. Refuse any other unmatched storage or argument.
    """
    args = contract["args"]
    values = {a["symbol"]: entry["args"][a["name"]] for a in args}
    values.update(
        {g["symbol"]: entry["globals"][g["name"]] for g in contract.get("globals", [])}
    )
    memory = dict(entry["initial_bytes"])
    require(len(memory) == len(entry["initial_bytes"]), "aliased_model_input")
    lengths = set()
    arrays = {}
    branch = checked_branch(contract["require"][entry.get("require_branch", 0)])
    logical = {
        d["symbol"]: entry["values"][d["name"]]
        for d in contract.get("with", [])
        if d["name"] in entry.get("values", {})
    }
    for _, symbol, parts in branch.calls():
        family, _, kind = symbol.partition(".")
        require(
            kind == "full" and family in qcp_import.ARRAYS and len(parts) == 3,
            "unknown_model_layout",
        )
        base, length, seq = parts
        require(base not in arrays and base in values, "ambiguous_model_base")
        ty = type_info(qcp_import.ARRAYS[family], 32)
        seq = logical[seq]
        require(
            type(values[base]) is int
            and 0 <= values[base]
            and values[base] % ty.alignment == 0
            and values[base] + ty.size * len(seq) <= 2**32,
            "model_address_range",
        )
        n = int(length) if length.isdecimal() else values[length]
        require(
            type(seq) is list and type(n) is int and len(seq) == n <= 128, "model_shape"
        )
        for address, v in _bytes(values[base], ty, seq):
            require(memory.pop(address) == v, "inconsistent_model_input")
        arrays[base] = (values[base], ty, seq)
        lengths.add(length)
    require(not memory, "unclassified_model_storage")
    domain = []
    inputs = []
    for a in [*args, *contract.get("globals", [])]:
        name = a["symbol"]
        if name in arrays:
            domain.append("list Z")
            inputs.append(arrays[name][2])
        elif name not in lengths:
            require(
                a in args
                and a["layout"]["kind"] == "basic"
                and a.get("type", "Z") == "Z"
                and type(values[name]) is int,
                "unknown_model_input",
            )
            domain.append("Z")
            inputs.append(values[name])
    return tuple(domain), inputs, arrays


def _project(contract, model, arrays, value):
    if model.result == "Z":
        m = re.fullmatch("(u?)int([0-9]+)", contract["return_type"])
        require(m and type(value) is int, "unsupported_model_result")
        ty = type_info((m[1] or "i") + m[2], 32)
        require(ty.lower <= value <= ty.upper, "model_result_range")
        return {"return": value}
    require(
        contract["return_type"] == "void" and len(arrays) == 1, "ambiguous_model_output"
    )
    ((base, ty, old),) = arrays.values()
    require(
        isinstance(value, list) and value and len(value) == len(old), "model_image_size"
    )
    return {"bytes": _bytes(base, ty, value)}


def models(job, contract, entry):
    """Yield a conditional claim per distinct local equation system."""
    root = Path(
        job.get("qcp", {}).get("qcip_root") or core.bundled_qcip_root()
    ).resolve()
    try:
        domain, args, arrays = _inputs(contract, entry)
    except (KeyError, IndexError, ValueError, TypeError, JobError):
        return
    seen = set()
    for model in _index(root):
        if (
            domain != model.domain
            or not _matches(model.name, job["function"])
            or model.definitions in seen
        ):
            continue
        try:
            if core._sha256(root / model.source) != model.sha256:
                continue
            value = _Equations(model).evaluate(model, args)
            observed = _project(contract, model, arrays, value)
        except (
            KeyError,
            ValueError,
            IndexError,
            TypeError,
            JobError,
            OSError,
            RecursionError,
        ):
            continue
        seen.add(model.definitions)
        yield {
            "source": model.source,
            "line": model.line,
            "name": model.name,
            "sha256": model.sha256,
            "dependencies": [k for k, _ in model.definitions],
            "dependency_graph": {k: list(edges) for k, edges in model.graph},
            "observed": observed,
            "basis": "conditional",
            "reason": "lexical_match_with_typed_input_projection",
        }
