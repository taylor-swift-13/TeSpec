"""Propose concrete array payloads for unresolved calls in the frozen VC context.

A diagnostic is only a search hint. The executor emits the actual expression
and its proposed value as a fresh equality VC, even on an input resource.
"""

import re
import time

from .auto_definitions import frozen_bytes
from .auto_original_arm import _compile_original
from .ground_reduction import argument, integer_literal, literal, read_value
from .heap_encoding import Unsupported
from .qcp_import import call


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
