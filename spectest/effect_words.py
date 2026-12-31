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


def _loop_values(code, arguments):
    """Seed small counted ranges. Actual call operands select hints."""
    def endpoint(name):
        return int(name) if re.fullmatch(r"-?\d{1,20}", name) else arguments.get(name)

    for match in re.finditer(
        r"\bfor\s*\(\s*(?:int\s+)?(\w+)\s*=\s*(-?\d+|\w+)\s*;\s*"
        r"\1\s*(<=|<|>=|>)\s*(-?\d+|\w+)\s*;\s*"
        r"(?:(\+\+|--)\s*\1|\1\s*(\+\+|--))\s*\)", code
    ):
        start, stop = endpoint(match[2]), endpoint(match[4])
        step = 1 if (match[5] or match[6]) == "++" else -1
        if (type(start) is type(stop) is int and (match[3][0] == "<") == (step > 0)
                and 0 <= step * (stop - start) < 128):
            yield from range(start, stop + (step if "=" in match[3] else 0), step)


def _render(value):
    if value is None:
        return "?"
    return str(value) if type(value) is int else "[" + ",".join(map(str, value)) + "]"


def _graph_terms(vc, posts, signatures, operands):
    """Propose values of functional relations, preserving every other guard."""
    from itertools import islice, product

    from .auto_definitions import split_operator, unparen
    from .contract_folds import _header, _split
    from .effect_queries import definitions

    declarations = None
    for op, domain in signatures.producers.get("Prop", ()):
        if (not 2 <= len(domain) <= 8 or not set(domain) <= operands.keys()
                or not re.fullmatch(r"[A-Za-z_]\w{0,127}", op)):
            continue
        for m in re.finditer(rf"\b{op}\s*\(([\w,\s]+)\)", posts):
            args = [x.strip() for x in m[1].split(",")]
            if args.count("__return") != 1 or len(args) != len(domain):
                continue
            pos = args.index("__return")
            if domain[pos] != "Z":
                continue
            if declarations is None:
                declarations = definitions(vc)
            try:
                names, body = _header(op, declarations.get(op, ""))
            except Unsupported:
                continue
            if len(names) != len(domain) or len(set(names)) != len(names):
                continue
            for atom in _split(body, " /\\ "):
                sides = split_operator(unparen(atom), " = ")
                if not sides or names[pos] not in sides:
                    continue
                rhs = unparen(sides[1 - sides.index(names[pos])])
                # Emit only an operator applied to closed observations.
                app = re.fullmatch(r"([A-Za-z_]\w*(?:\.\w+)*)\s+([\w ]+)", rhs)
                if not app or not set(app[2].split()) <= set(names) - {names[pos]}:
                    continue
                domains = [([None] if i == pos else operands[t]) for i, t in enumerate(domain)]
                for row in islice(product(*domains), 128):
                    key = f"R:{op}(" + ",".join(map(_render, row)) + ")"
                    values = dict(zip(names, row, strict=True))
                    yield key, "(" + app[1] + " " + " ".join(
                        literal(values[k]) for k in app[2].split()
                    ) + ")"


def _observed_words(values):
    """Prefer entire arguments, then subobjects and their proper prefixes.

    A caller may own a longer interval than the callee reads. Only an
    instantiated call can select one of these terms. Bound traversal even
    for nested values with many repeated subobjects or unusable leaves.
    """
    queue = [(v, False) for v in values if isinstance(v, list)][:128]
    words = {}
    inner = []
    for row, nested in queue:
        if len(row) > 128:
            continue
        if all(type(x) is int for x in row):
            word = tuple(row)
            words[word] = None
            if nested:
                inner.append(word)
        else:
            for child in row:
                if len(queue) == 128:
                    break
                if isinstance(child, list):
                    queue.append((child, True))
    for removed in range(1, max(map(len, inner), default=0) + 1):
        for word in inner:
            if len(words) >= 128:
                return words
            if removed <= len(word):
                words[word[:-removed]] = None
    return words


def _scalar_terms(source, function, signatures, case, memory, *, vc=None):
    """Seed closed calls at observed values and small counted loop domains.

    A source match requests computation. Only the executor can recognize an
    actual equality in the instantiated postcondition of a particular branch.
    """
    from .effect_queries import callees

    unary = {name: (kind, domain[0]) for kind in ("Z", "bool")
             for name, domain in signatures.producers.get(kind, ())
             if domain in (("Z",), ("list Z",)) and re.fullmatch(r"[a-zA-Z_][a-zA-Z_0-9]{0,127}", name)}
    if not unary and not (vc and signatures.producers.get("Prop")):
        return {}
    code, posts = callees(source, function)
    if not posts:
        return {}
    cells = memory.cells if memory else {}
    observed = [v for v in case.arguments.values() if type(v) is int and v not in cells]
    observed.extend(v for ty, v in cells.values() if "*" not in ty and type(v) is int)
    observed.extend(_loop_values(code, case.arguments))
    operands = {"Z": dict.fromkeys(observed), "list Z": _observed_words(case.values.values())}
    def candidates():
        for post in posts:
            for match in re.finditer(
                r"\b(?:__return|true|false|\d+)\s*[=!]=\s*(\w+)\s*\(\s*\w+\s*\)"
                r"|\b(\w+)\s*\(\s*\w+\s*\)\s*[=!]=\s*(?:__return|true|false|\d+)\b", post
            ):
                op = match[1] or match[2]
                if op not in unary:
                    continue
                kind, domain = unary[op]
                for value in operands[domain]:
                    key = f"{'B' if kind == 'bool' else 'Z'}:{op}({_render(value)})"
                    expression = f"({op} {literal(value)})"
                    yield key, f"(if {expression} then 1 else 0)" if kind == "bool" else expression
        if vc:
            yield from _graph_terms(vc, "\n".join(posts), signatures, operands)

    terms = {}
    size = 0
    for key, term in candidates():
        if key in terms or len(key) > 4095:
            continue
        size += len(key) + 24
        if len(terms) >= 128 or size > 32768:
            break
        terms[key] = term
    return terms


def scalar_proposals(vc, source, function, signatures, case, memory, deadline):
    terms = _scalar_terms(source, function, signatures, case, memory, vc=vc)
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
