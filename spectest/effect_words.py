"""Propose closed call observations in the frozen VC context.

A diagnostic or a source match is only a search hint. The executor emits
the actual equality or the precise contradiction needed to exclude a path.
"""

import re
import time

from .auto_definitions import frozen_bytes
from .auto_original_arm import _compile_original
from .ground_reduction import argument, integer_literal, literal, read_value
from .heap_encoding import Unsupported
from .qcp_import import call


def _scalar_terms(source, function, signatures, case, memory):
    """Seed closed calls only at observed values, never guess an interval.

    A source match requests computation. Only the executor can recognize an
    actual equality in the instantiated postcondition of a particular branch.
    """
    from .core import _consume_balanced, _function_definitions, _function_specs

    unary = {name: (kind, domain[0]) for kind in ("Z", "bool")
             for name, domain in signatures.producers.get(kind, ())
             if domain in (("Z",), ("list Z",)) and re.fullmatch(r"[a-zA-Z_][a-zA-Z_0-9]{0,127}", name)}
    if not unary:
        return {}
    definition = next(_function_definitions(source, function), None)
    if definition is None:
        return {}
    code, _ = _consume_balanced(definition.string, definition.start("body"), "{", "}")
    names = dict.fromkeys(re.findall(r"\b([a-zA-Z_]\w*)\s*\(", code))
    cells = memory.cells if memory else {}
    observed = [v for v in case.arguments.values() if type(v) is int and v not in cells]
    observed.extend(v for ty, v in cells.values() if "*" not in ty and type(v) is int)
    words = [tuple(v) for v in case.values.values()
             if isinstance(v, list) and len(v) <= 128 and all(type(x) is int for x in v)]
    operands = {"Z": dict.fromkeys(observed), "list Z": dict.fromkeys(words)}
    terms = {}
    size = 0
    for name in names:
        for spec in _function_specs(source, name):
            post = spec.body.partition("Ensure")[2]
            for match in re.finditer(
                r"\b(?:__return|true|false|\d+)\s*[=!]=\s*(\w+)\s*\(\s*\w+\s*\)"
                r"|\b(\w+)\s*\(\s*\w+\s*\)\s*[=!]=\s*(?:__return|true|false|\d+)\b", post
            ):
                op = match[1] or match[2]
                if op not in unary:
                    continue
                kind, domain = unary[op]
                for value in operands[domain]:
                    arg = str(value) if domain == "Z" else "[" + ",".join(map(str, value)) + "]"
                    key = f"{'B' if kind == 'bool' else 'Z'}:{op}({arg})"
                    if key in terms or len(key) > 4095:
                        continue
                    size += len(key) + 24
                    if len(terms) >= 128 or size > 32768:
                        return terms
                    expression = f"({op} {literal(value)})"
                    terms[key] = f"(if {expression} then 1 else 0)" if kind == "bool" else expression
    return terms


def scalar_proposals(vc, source, function, signatures, case, memory, deadline):
    terms = _scalar_terms(source, function, signatures, case, memory)
    if not terms or not vc.get("files", {}).get("goal") or time.monotonic() >= deadline:
        return {}
    raw = frozen_bytes(vc["files"]["goal"], vc["immutable_sha256"]["goal"])
    script = "\nImport ListNotations.\nLocal Open Scope Z_scope.\nSet Printing Width 100000.\n"
    script += "Eval vm_compute in ([" + ";".join(terms.values()) + "] : list Z).\n"
    log = _compile_original(vc, None, raw, script, deadline)
    rows = re.findall(r"(?m)^\s*=\s*(\[[^\]]*\])\s*:\s*list Z\s*$", log)
    if len(rows) != 1:
        return {}
    values = read_value(rows[0], "list Z")
    if len(values) != len(terms):
        return {}
    return {key: str(n) for key, n in zip(terms, values) if abs(n) < 1 << 64}


def _term(text, depth=0):
    """Rebuild closed first-order applications. Never splice diagnostic syntax."""
    text = text.strip()
    if depth > 16:
        raise Unsupported("effect_term_depth")
    if re.fullmatch(r"-?[0-9]{1,20}|\(-\s*[0-9]{1,20}\)", text):
        return literal(integer_literal(text))
    if text.startswith(("cons{", "nil{")):
        return literal(argument(text, "list Z"))
    if re.fullmatch(r"[a-zA-Z_][a-zA-Z_0-9]{0,127}", text):
        return text
    name, args = call(re.sub(r"^([a-zA-Z_]\w*)\{Z(?:_1)?\}\(", r"\1(", text))
    if not re.fullmatch(r"[a-zA-Z_][a-zA-Z_0-9]{0,127}", name) or not 1 <= len(args) <= 8:
        raise Unsupported("effect_term_application")
    return "(" + " ".join([name, *(_term(x, depth + 1) for x in args)]) + ")"


def _requests(stderr, known):
    terms = {}
    for line in stderr.splitlines():
        match = re.fullmatch(r"TESPEC_WORD ([0-9]{1,3}) ([a-zA-Z_0-9{},() -]{1,4096})", line)
        if not match:
            continue
        count, key = int(match[1]), match[2]
        if count > 128 or key in terms or key in known:
            continue
        try:
            terms[key] = count, _term(key)
        except Unsupported:
            continue
        if len(terms) >= 32:
            break
    return terms


def propose(vc, stderr, known, deadline):
    terms = _requests(stderr, known)
    if not terms or not vc.get("files", {}).get("goal") or time.monotonic() >= deadline:
        return {}
    raw = frozen_bytes(vc["files"]["goal"], vc["immutable_sha256"]["goal"])
    script = "\nImport ListNotations.\nLocal Open Scope Z_scope.\nSet Printing Width 100000.\n"
    script += "".join(f"Eval vm_compute in ({term} : list Z).\n" for _, term in terms.values())
    log = _compile_original(vc, None, raw, script, deadline)
    rows = re.findall(r"(?m)^\s*=\s*(\[[^\]]*\])\s*:\s*list Z\s*$", log)
    if len(rows) != len(terms):
        return {}
    new = {}
    for (key, (count, _)), row in zip(terms.items(), rows):
        numbers = read_value(row, "list Z")
        if len(numbers) == count and all(abs(n) < 1 << 64 for n in numbers):
            new[key] = ",".join(map(str, numbers))
    return new
