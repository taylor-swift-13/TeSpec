"""Independent task text, parsed with a small, closed grammar.

Only separate problem statements and leading prose comments participate.
The QCP signature identifies columns. A Require literal can guide search,
but neither assertion provides an expected answer. A recognized fragment
never licenses a claim about the unparsed remainder of the document.
"""

import ast
import hashlib
import json
import re
from pathlib import Path

from .contract_probes import frontier

_NAME = r"[a-zA-Z_]\w*"
_FIELD = rf"{_NAME}(?:\.length|\[{_NAME}\])?"
_CHAIN = re.compile(
    rf"(?:[-*]\s+)?(-?\d{{1,12}})\s*(<=?)\s*({_FIELD})\s*(<=?)\s*(-?\d{{1,12}}|{_FIELD})"
)
_PAIR = re.compile(rf"({_NAME})\s*[:=]\s*(.+)")
_CALL = re.compile(rf"({_NAME})\((.*)\)\s+should return\s+(.+?)\.?", re.IGNORECASE)


def _literal(s):
    # JSON with C-style initializer braces. Preserve braces in strings.
    delimiters = []

    def bracket(token):
        ch = token[0]
        if ch in ("{", "["):
            delimiters.append("}" if ch == "{" else "]")
            return "["
        if ch in ("}", "]"):
            if not delimiters or ch != delimiters.pop():
                raise ValueError("mismatched literal delimiters")
            return "]"
        return ch

    s = re.sub(r'"(?:[^"\\]|\\.)*"|[][{}]', bracket, s)
    value = json.loads(s)

    def valid(v):
        return (
            type(v) in (str, bool)
            or type(v) is int
            and -(2**31) <= v < 2**31
            or isinstance(v, list)
            and all(map(valid, v))
        )

    if not valid(value):
        raise ValueError("unsupported literal")
    return value


def _examples(lines):
    inputs = None
    for i, raw in enumerate(lines, 1):
        s = raw.strip()
        if not s:
            continue
        try:
            if m := _CALL.fullmatch(s):
                yield {
                    "line": i,
                    "call": m[1],
                    "args": _literal("[" + m[2] + "]"),
                    "output": _literal(m[3]),
                }
                inputs = None
                continue
            if m := re.fullmatch(r"Input:\s*(.*)", s, re.IGNORECASE):
                inputs = {}
                first = i
                s = m[1]
                if not s:
                    continue
            if inputs is None:
                continue
            if m := re.fullmatch(r"Output:\s*(.+)", s, re.IGNORECASE):
                result = {"line": first, "inputs": inputs, "output": _literal(m[1])}
                if i < len(lines) and (
                    a := re.fullmatch(
                        r"Explanation:\s*(.+?) is also a valid answer\.",
                        lines[i].strip(),
                        re.IGNORECASE,
                    )
                ):
                    result["alternatives"] = [_literal(a[1])]
                if inputs:
                    yield result
                inputs = None
                continue
            m = _PAIR.fullmatch(s)
            if not m or m[1] in inputs:
                inputs = None
            else:
                inputs[m[1]] = _literal(m[2])
        except (ValueError, RecursionError):
            inputs = None


def _arithmetic(text):
    """Admit only polynomial expressions with free source identifiers."""
    if len(text) > 256:
        return None
    if m := re.fullmatch(
        rf"(?:the )?(sum|product|difference) of ({_NAME}) and ({_NAME})",
        text,
        re.IGNORECASE,
    ):
        op = {"sum": "+", "product": "*", "difference": "-"}[m[1].lower()]
        text = f"{m[2]} {op} {m[3]}"
    if not text.isascii() or not re.fullmatch(r"[\w +*()\t-]+", text):
        return None
    try:
        tree = ast.parse(text, mode="eval")
    except (ValueError, SyntaxError, RecursionError):
        return None
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            names.add(node.id)
        elif isinstance(node, ast.Constant):
            if type(node.value) is not int or node.value.bit_length() > 63:
                return None
        elif not isinstance(
            node,
            (
                ast.Expression,
                ast.Load,
                ast.BinOp,
                ast.UnaryOp,
                ast.Sub,
                ast.Add,
                ast.Mult,
                ast.USub,
            ),
        ):
            return None
    if not names:
        return None
    return {"op": "arithmetic", "names": sorted(names), "text": text}


def extract(text):
    """Read source examples and integer ranges with inclusive lower bounds."""
    lines = text.splitlines()
    doc = {
        "examples": list(_examples(lines)),
        "references": [],
        "bounds": [],
        "commands": [],
    }
    for i, s in enumerate(lines, 1):
        if m := _CHAIN.fullmatch(s.strip()):
            number = m[5].lstrip("-").isdigit()
            doc["bounds"].append(
                {
                    "line": i,
                    "name": m[3],
                    "low": int(m[1]) + int(m[2] == "<"),
                    "high": int(m[5]) - int(m[4] == "<") if number else m[5],
                    "strict": not number and m[4] == "<",
                }
            )
        if m := re.fullmatch(
            rf"[\w -]*\bversion of ({_NAME})\.", s.strip(), re.IGNORECASE
        ):
            doc["references"].append({"line": i, "target": m[1]})
        if (m := re.fullmatch(r"Return\s+(.+?)\.", s.strip(), re.IGNORECASE)) and (
            cmd := _arithmetic(m[1])
        ):
            doc["commands"].append({"line": i, **cmd})
    return doc


def inspect(source: Path):
    """Keep only the task document and the leading non-annotation comment."""
    docs = []

    def collect(path, kind, raw, offset=0):
        data = extract(raw.decode())
        for group in data.values():
            for fact in group:
                fact["line"] += offset
        docs.append(
            {
                "source": path.name,
                "kind": kind,
                "sha256": hashlib.sha256(raw).hexdigest(),
                **data,
            }
        )

    statement = source.with_name("problem.txt")
    if statement.is_file():
        collect(statement, "task", statement.read_bytes())
    with source.open("rb") as f:
        prefix = f.read(65536)
    if m := re.match(rb"\s*/\*(?!@)(.*?)\*/", prefix, re.DOTALL):
        collect(source, "comment", m[1], prefix[: m.start(1)].count(b"\n"))
    return docs


def resolve_references(sources, targets):
    """Follow explicit version links one step and discard ambiguous imports."""
    result = {key: list(value) for key, value in sources.items()}
    for key, docs in sources.items():
        for d in docs:
            for ref in d["references"]:
                candidates = {
                    doc["sha256"]: doc
                    for target, name in targets.items()
                    if name == ref["target"] and target != key
                    for doc in sources[target]
                    if doc["examples"] and not doc["references"]
                }
                if len(candidates) == 1:
                    origin = next(iter(candidates.values()))
                    result[key].append(
                        {
                            **origin,
                            "via": {
                                **ref,
                                "source": d["source"],
                                "sha256": d["sha256"],
                            },
                        }
                    )
    return result


def _matches(name, parameters):
    if name in parameters:
        return name
    candidates = [k for k in parameters if name.endswith("_" + k)]
    if len(candidates) == 1:
        return candidates[0]


def _sequence(value, ctype):
    if not isinstance(value, list) or not value:
        return
    if ctype in {"int32 *", "int32 **"}:
        if ctype == "int32 *" and all(type(x) is int for x in value):
            return value, [len(value)], False
        if (
            all(
                isinstance(row, list) and row and all(type(x) is int for x in row)
                for row in value
            )
            and len({len(row) for row in value}) == 1
        ):
            return value, [len(value), len(value[0])], False
    if ctype == "int8 **":
        # A rectangular relation can be sampled through its first
        # coordinate. No role for that column is inferred from its values.
        if (
            all(isinstance(row, list) and row for row in value)
            and len({len(row) for row in value}) == 1
        ):
            value = [row[0] for row in value]
        if all(isinstance(x, str) and x.isascii() and "\x00" not in x for x in value):
            return [[*x.encode("ascii"), 0] for x in value], [len(value)], True


def _align(ex, contract):
    params = {a["name"]: a["ctype"] for a in contract["args"]}
    if len(params) != len(contract["args"]):
        return
    indirect = "args" in ex
    if indirect:
        if len(ex["args"]) == len(params):
            given = dict(zip(params, ex["args"], strict=True))
        elif len(ex["args"]) == 1 and sum("*" in t for t in params.values()) == 1:
            given = {next(n for n, t in params.items() if "*" in t): ex["args"][0]}
        else:
            return
    else:
        given = ex["inputs"]
    args, values = {}, {}
    dims = []
    for name, v in given.items():
        arg = _matches(name, params)
        if not arg or arg in args:
            return
        if type(v) in (int, bool) and params[arg] == "int32":
            args[arg] = int(v)
        elif not dims and (seq := _sequence(v, params[arg])):
            data, dims, guess = seq
            indirect |= guess
            need = "list(list(Z))" if isinstance(data[0], list) else "list(Z)"
            slots = [
                x["name"]
                for x in contract["with"]
                if re.sub(r"\s", "", x["type"]) == need
            ]
            if len(slots) != 1:
                return
            values[slots[0]] = data
            args[arg] = 4096
        else:
            return
    sizes = [k for k in params if k not in args]
    if len(sizes) != len(dims) or any(params[k] != "int32" for k in sizes):
        return
    if len(dims) == 2 and not (sizes[0].endswith("rows") and sizes[1].endswith("cols")):
        indirect = True
    args.update(zip(sizes, dims, strict=True))
    return {"args": args, "values": values}, indirect


def _shape(doc, contract):
    """Align a family with one vector and optionally one bounded scalar."""
    ranges = {r["name"]: r for r in doc["bounds"]}
    if len(ranges) != len(doc["bounds"]) or len(ranges) not in (2, 3):
        return
    lengths = [k for k in ranges if k.endswith(".length")]
    if len(lengths) != 1:
        return
    size = lengths[0]
    stem = size.split(".")[0]
    length = ranges.pop(size)
    elements = [k for k in ranges if k.startswith(stem + "[")]
    if len(elements) != 1:
        return
    item = ranges.pop(elements[0])
    if (
        not all(
            type(x["high"]) is int and -(2**31) <= x["low"] <= x["high"] < 2**31
            for x in [length, item]
        )
        or length["low"] < 0
    ):
        return
    args = contract["args"]
    if (
        len(args) != 2 + len(ranges)
        or args[0]["ctype"] != "int32 *"
        or any(a["ctype"] != "int32" for a in args[1:])
    ):
        return
    slots = [
        x["name"] for x in contract["with"] if re.sub(r"\s", "", x["type"]) == "list(Z)"
    ]
    if len(slots) != 1:
        return
    ptr, n = args[0]["name"], args[1]["name"]
    fixed = {ptr: 4096}
    if ranges:
        scalar = next(iter(ranges.values()))
        high = scalar["high"]
        if high == size:
            high = length["low"] - int(scalar["strict"])
        if type(high) is not int or not -(2**31) <= scalar["low"] <= high < 2**31:
            return
        fixed[args[2]["name"]] = scalar["low"]
    return {
        "args": fixed,
        "length": {"name": n, "range": [length["low"], length["high"]]},
        "vectors": {slots[0]: {"base": ptr, "range": [item["low"], item["high"]]}},
        "score": {"sums": {slots[0]: 1}, "range": [-(2**31), 2**31 - 1]},
        "snapshot": True,
    }


def bind_examples(doc, contract):
    """Lower uniquely alignable evidence to the contract observation API."""
    if contract["return_type"] == "int32":
        for ex in doc["examples"]:
            if type(ex["output"]) not in (int, bool) or "alternatives" in ex:
                continue
            aligned = _align(ex, contract)
            if aligned is None:
                continue
            bind, guess = aligned
            guess |= "via" in doc
            yield {
                "bind": bind,
                "predicate": f"result == {int(ex['output'])}",
                "line": ex["line"],
                "basis": "conditional" if guess else "documented",
                "reason": "inferred representation or linked interface"
                if guess
                else "named input and output example",
            }
        for cmd in doc["commands"]:
            names = {a["name"] for a in contract["args"] if a["ctype"] == "int32"}
            if set(cmd["names"]) != names or len(names) != len(contract["args"]):
                continue
            text = re.sub(
                r"\b\w+\b",
                lambda m, names=names: "arg." + m[0] if m[0] in names else m[0],
                cmd["text"],
            )
            yield {
                "bind": {},
                "predicate": "result == (" + text + ")",
                "line": cmd["line"],
                "basis": "conditional",
                "reason": "arithmetic sentence aligned by argument names",
            }
    if family := _shape(doc, contract):
        # Search for examples at different aggregate sizes. The sum used for
        # sampling does not supply any obligation on the return value.
        for ex in frontier(family, contract):
            yield {
                **ex,
                "predicate": None,
                "line": doc["bounds"][0]["line"],
                "basis": "conditional",
                "reason": "integer ranges aligned by signature, input domain only",
            }
