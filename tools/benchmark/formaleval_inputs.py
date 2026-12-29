"""Extract literal calls and input blocks, then check a C argument projection.

Only the problem prefix and declaration signature participate. 'expected' is
the stated answer in the problem's vocabulary, never a C outcome or a source
of inputs. The caller still needs to check the contract's precondition.
"""

import ast
import hashlib
import json
import math
import re
from pathlib import Path

from tools.benchmark.formaleval_sources import read_problem

SUPPLEMENT = Path(__file__).resolve().parents[2] / "benchmark/formaleval/inputs.json"
LITERAL = re.compile(
    r""""(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*'|[][{}]|\b(?:True|False)\b"""
)
CALL = re.compile(
    r"""(?:[-*]\s+)?(?:(>>>)\s*|(?:For|for|assert)\s+)?(\w+)\(((?:"(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*'|[^"'()])+)\)(.*)$""",
    re.DOTALL,
)
ASSIGN = re.compile(r"(?:^|,|\n)\s*(\w+)\s*[:=]\s*")


def _value(raw):
    # Translate only delimiters outside quoted strings. Never convert C
    # initializer braces into sets, which would lose order and multiplicity.
    stack = []

    def token(m):
        s = m[0]
        if s[0] in "'\"":
            return json.dumps(ast.literal_eval(s))
        if s in ("True", "False"):
            return s.lower()
        if s in "{[":
            stack.append("}" if s == "{" else "]")
            return "["
        if not stack or stack.pop() != s:
            raise ValueError("mismatched list delimiters")
        return "]"

    try:
        return json.loads(LITERAL.sub(token, raw))
    except SyntaxError as exc:
        raise ValueError("invalid literal") from exc


def _answer(raw):
    raw = re.sub(
        r"^(?:=+>?|->|➞|//\s*returns?|(?:should )?returns?)\s*", "", raw.strip()
    )
    try:
        return _value(raw.removesuffix("."))
    except ValueError:
        return None


def _blocks(text):
    for m in re.finditer(
        r"(?ims)^[ \t]*Input:\s*(.{1,800}?)^[ \t]*Output:\s*([^\n]+)", text
    ):
        yield m.start(), m[1], m[2]
    for m in re.finditer(
        r"(?im)^[ \t]*For\s+(.+?)\s+the (?:output|result) should be\s+(.+)", text
    ):
        yield m.start(), m[1], m[2]


def _read_examples(text, names):
    lines = text.splitlines()
    # Numeric calls can be part of a mathematical definition. A dedicated
    # example section or doctest prompt takes precedence over earlier prose.
    first = next(
        (i + 1 for i, l in enumerate(lines) if l.strip().lower() == "examples:"), 0
    )
    prompted = any(l.lstrip().startswith(">>>") for l in lines[first:])
    for i, s in enumerate(lines):
        s = s.strip()
        if i < first or "(" not in s or (prompted and not s.startswith(">>>")):
            continue
        if ")" not in s:
            s = "\n".join(lines[i : i + 8]).split(")", 1)
            if len(s) != 2:
                continue
            s = (s[0] + ")" + s[1].split("\n", 1)[0]).strip()
        m = CALL.fullmatch(s)
        if not m or m[2] not in names:
            continue
        try:
            vals = _value("[" + m[3] + "]")
        except ValueError:
            continue
        tail = m[4].strip()
        if not tail and m[1] and i + 1 < len(lines):
            tail = lines[i + 1]
        yield i + 1, vals, _answer(tail)
    for offset, raw, output in _blocks(text):
        s = raw.strip().rstrip(",")
        marks = list(ASSIGN.finditer(s))
        try:
            if not marks:
                values = [_value(s)]
            else:
                values = {
                    m[1]: _value(
                        s[
                            m.end() : marks[j + 1].start()
                            if j + 1 < len(marks)
                            else len(s)
                        ]
                    )
                    for j, m in enumerate(marks)
                }
                if len(values) != len(marks):
                    continue
        except ValueError:
            continue
        yield text.count("\n", 0, offset) + 1, values, _answer(output)


def _parameters(signature):
    result = {}
    for param in signature.split("(", 1)[1].split(")", 1)[0].split(","):
        ty, key = param.strip().rsplit(" ", 1)
        if key in result:
            raise ValueError("duplicate parameter")
        result[key] = ty.removeprefix("const ").replace(" *", "*")
    return result


def _check(ty, value):
    if ty == "char*":
        if type(value) is str and value.isascii() and "\0" not in value:
            return
    elif ty.endswith("*"):
        if isinstance(value, list) and value:
            for x in value:
                _check(ty[:-1], x)
            return
    elif ty == "double":
        if type(value) in (int, float) and math.isfinite(value):
            return
    elif ty in ("int", "long long"):
        bound = 1 << (31 if ty == "int" else 63)
        if type(value) is int and -bound <= value < bound:
            return
    raise ValueError(f"value does not fit {ty}")


def _shape(params):
    arrays = [k for k, t in params.items() if t.endswith("*") and k != "out"]
    dims = {}
    for k, t in params.items():
        if t == "int":
            for a in arrays:
                if k in (a + "_size", a + "_rows", a + "_cols"):
                    dims[k] = a
            if (k in ("rows", "n") or k.endswith("_size")) and len(arrays) == 1:
                dims[k] = arrays[0]
            if (
                k == "n"
                and len(arrays) > 1
                and all(params[a] == "int*" for a in arrays)
            ):
                dims[k] = arrays[0]
        if k == "row_sizes" and t == "int*":
            [a] = [a for a in arrays if params[a] == "int**"]
            dims[k] = a
        if k == "out_size" and "out" in params:
            dims[k] = "out"
    if "row_sizes" in dims and "rows" in params:
        dims["rows"] = dims["row_sizes"]
    return dims


def _project(params, values, extent=None):
    dims = _shape(params)
    names = [k for k in params if k not in dims and k != "out"]
    notes = []
    if isinstance(values, dict):
        args = {}
        used = set()
        for k in names:
            [field] = [f for f in values if f == k or f.endswith("_" + k)]
            used.add(field)
            args[k] = values[field]
            if field != k:
                notes.append(f"{field} maps to {k}")
        if used != values.keys() or len(used) != len(names):
            raise ValueError("unused field")
    else:
        if (
            len(values) == 1
            and len(names) > 1
            and isinstance(values[0], list)
            and all(params[k] == "char*" for k in names)
        ):
            notes.append(
                "Unpack the ordered string tuple into scalar string parameters"
            )
            values = values[0]
        args = dict(zip(names, values, strict=True))
    for k, x in args.items():
        _check(params[k], x)
    if "out" in params:
        if (
            not extent
            or extent["of"] not in args
            or not isinstance(args[extent["of"]], (str, list))
        ):
            raise ValueError("missing input extent for output allocation")
        capacity = len(args[extent["of"]]) * extent.get("scale", 1) + extent.get(
            "extra", 0
        )
        _check("int", capacity)
        if capacity <= 0 or params["out"] not in ("int*", "double*", "long long*"):
            raise ValueError("non-positive output capacity")
        args["out"] = {"capacity": capacity}
        notes.append(f"Allocate {capacity} uninitialized output elements")
    for k, a in dims.items():
        x = args[a]
        if k == "row_sizes":
            size = list(map(len, x))
        elif k.endswith("_cols"):
            [size] = set(map(len, x))
        elif a == "out":
            size = capacity
        else:
            size = len(x)
            if k == "n" and any(
                isinstance(v, list) and len(v) != size for v in args.values()
            ):
                raise ValueError("inconsistent shared length")
            if k == "n" and params[a] == "int**" and any(len(row) != size for row in x):
                raise ValueError("non-square grid")
        _check(params[k], size)
        args[k] = size
        notes.append(f"{k}={size} from {a}")
    return {k: args[k] for k in params}, notes


def _translate(encoding, values):
    def tagged(v):
        return [1, v] if type(v) is int else [0, 0]

    if encoding == "tag_columns":
        [xs] = values
        return [[p[i] for p in map(tagged, xs)] for i in (0, 1)]
    if encoding == "tag_pairs":
        return [item for v in values for item in tagged(v)]
    if encoding == "keys":
        [pairs] = values
        if not all(
            isinstance(pair, list) and len(pair) == 2 and type(pair[0]) is str
            for pair in pairs
        ):
            raise ValueError("expected string keys")
        keys = [k for k, _ in pairs]
        if len(keys) != len(set(keys)):
            raise ValueError("duplicate key")
        return [keys]
    if encoding:
        raise ValueError("unknown representation")
    return values


def examples(root: Path, row: dict) -> list[dict]:
    """Return up to four samples with one-based statement line numbers.

    Statement samples use only the literal grammar and C argument layout.
    Reviewed samples additionally use a documented name, representation,
    capacity rule, or transcription. Manual samples cite the relevant prose
    and have no expected answer.
    """
    doc = row["problem"]
    text = read_problem(root / doc["path"])
    if hashlib.sha256(text.encode()).hexdigest() != doc["sha256"]:
        raise ValueError("statement digest mismatch")
    task = row["task"]
    meta = json.loads(SUPPLEMENT.read_text()).get(task, {})
    if meta and (
        meta["sha256"] != doc["sha256"] or meta["signature"] != row["qcp"]["signature"]
    ):
        raise ValueError(f"reviewed input source changed for {task}")
    params = _parameters(row["qcp"]["signature"])
    names = {
        task,
        task.split("_", 1)[1],
        row["qcp"]["function"],
        *meta.get("aliases", []),
    }
    result = []
    seen = set()
    records = [
        {"line": line, "values": values, "expected": answer}
        for line, values, answer in _read_examples(text, names)
    ]
    explicit = meta.get("samples", [])
    for s in records + explicit:
        line = s["line"]
        if type(line) is not int or not 1 <= line <= len(text.splitlines()):
            raise ValueError(f"bad line in {task}")
        basis = s.get("basis", "reviewed" if meta else "statement")
        answer = s.get("expected")
        if basis == "manual" and answer is not None:
            raise ValueError("manual inputs must not introduce an oracle")
        try:
            values = _translate(meta.get("encoding"), s["values"])
            args, notes = _project(params, values, meta.get("extent"))
        except ValueError:
            if s in explicit:
                raise
            continue
        if json.dumps(args) in seen:
            continue
        seen.add(json.dumps(args))
        record = {
            "id": f"L{line}",
            "line": line,
            "basis": basis,
            "args": args,
            "assumptions": notes,
        }
        if meta:
            notes.append(s.get("note", meta["note"]))
        if answer is not None:
            record["expected"] = answer
        result.append(record)
    if len({r["id"] for r in result}) != len(result):
        raise ValueError(f"duplicate sample line for {task}")
    return result[:4]
