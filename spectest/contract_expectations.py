"""Transfer requirements between observations, keeping evidence and intent apart.

The source of a candidate only sees an input. A peer is a second declaration
with a checked, unique normal outcome. Neither a matching signature nor two
copies of the same assertion can certify the intended client relation.
"""

import itertools
import json
import re
from collections import defaultdict
from dataclasses import dataclass

import z3

from .contract_bounds import scalar_guard


def encode(value):
    """Preserve the sign of a zero, Boolean sorts and the special FP labels."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def signature(contract):
    return {
        k: v
        for k, v in contract.items()
        if k
        in (
            "function",
            "args",
            "with",
            "globals",
            "require",
            "return_type",
            "return_layout",
        )
    }


def variants(seed, contract):
    """One factor at a time. Each proposal still needs its own entry check."""
    yield seed
    args = seed.get("args", {})
    values = seed.get("values", {})
    # A sequence of products and a flat sequence can describe the same
    # bytes. Label the leaves of each view by position, without inspecting
    # constructor names. The precondition must validate every such guess.
    sequences = {k: xs for k, xs in values.items() if type(xs) is list and xs}
    if sequences:
        fresh = {k: v for k, v in seed.items() if k != "memory"}

        def number(x, points):
            if type(x) is int:
                return next(points)
            if type(x) is list:
                return [number(t, points) for t in x]
            if isinstance(x, dict) and type(x.get("args")) is list:
                return x | {"args": number(x["args"], points)}
            return x

        for seq in (
            {k: xs[::-1] for k, xs in sequences.items()},
            *(
                {k: number(xs, points()) for k, xs in sequences.items()}
                for points in (
                    lambda: itertools.count(1),
                    lambda: itertools.cycle((0, 1)),
                    lambda: itertools.repeat(1),
                    lambda: itertools.repeat(0),
                    lambda: itertools.repeat(-1),
                )
            ),
        ):
            if seq != sequences:
                yield fresh | {"values": values | seq}
    lengths = set()
    for branch in contract["require"]:
        lengths.update(
            re.findall(r"Zlength(?:\{[^}]*\})?\(\w+\)\s*==\s*(\w+)", branch["text"])
        )
    # Changing a scalar must never silently change a pointer base.
    for group, assigned in (("values", values), ("args", args)):
        for d in contract["with" if group == "values" else "args"]:
            name = d["name"]
            if (
                d["symbol"] in lengths
                or d["type"] != "Z"
                or d.get("layout", {}).get("kind") == "pointer"
                or type(assigned.get(name)) is not int
            ):
                continue
            for point in (0, 1, 2):
                if point != assigned[name]:
                    yield seed | {group: assigned | {name: point}}


def feasible_scalar_input(contract, bind):
    # A failed branch only discards that alternative. Keep every proposal
    # for which the necessary arithmetic facts cannot be decided directly.
    assigned = {
        d["symbol"]: value
        for ds, part in (("args", "args"), ("with", "values"))
        for d in contract[ds]
        if d["type"] == "Z" and type(value := bind.get(part, {}).get(d["name"])) is int
    }
    if not assigned or not contract["require"]:
        return True
    substitutions = [(z3.Int("var::" + k), z3.IntVal(v)) for k, v in assigned.items()]
    for branch in contract["require"]:
        cond = scalar_guard(branch, set(assigned))
        if not z3.is_false(z3.simplify(z3.substitute(cond, *substitutions))):
            return True
    return False


def proposals(seed, contract, limit):
    seen = set()
    for b in variants(seed, contract):
        key = encode(b)
        if key not in seen and (b is seed or feasible_scalar_input(contract, b)):
            seen.add(key)
            yield b
            if len(seen) >= limit:
                return


def independence(target, dependencies, graph):
    """Check the given symbol graph, including indirect and cyclic links.

    The check is relative to the supplied graph. It cannot justify an
    interpretation of an ambiguous name or certify a natural-language parse.
    """
    todo = list(dependencies)
    seen = set()
    while todo:
        x = todo.pop()
        if x in target:
            return "shared_definition"
        if x not in seen:
            if x not in graph:
                return "missing_dependency"
            seen.add(x)
            todo.extend(graph[x])
    return "disjoint"


def observation_law(observed):
    """A finite projection. Never assume unmentioned bytes are preserved."""
    if not observed or observed.keys() - {"return", "bytes"}:
        raise ValueError("empty or unsupported observation")
    parts = []
    if "return" in observed:
        if type(observed["return"]) is not int:
            raise ValueError("expected an integer result")
        parts.append(f"result == {observed['return']}")
    addresses = set()
    for addr, value in observed.get("bytes", ()):
        if type(addr) is not int or not 0 <= addr < 2**32 or addr in addresses:
            raise ValueError("invalid projected address")
        if type(value) is not int or not -2 <= value <= 255:
            raise ValueError("invalid projected byte")
        parts.append(f"after({addr}) == {value}")
        addresses.add(addr)
    if not parts:
        raise ValueError("empty projection")
    return " and ".join(parts)


def classify(answers, single):
    """Only active checks can witness a disagreement at a legal entry."""
    entry = answers["entry"]["status"]
    if entry == "FAIL":
        return "input_excluded"
    if entry != "PASS":
        return "unresolved"
    if "all" not in answers:
        return "input_admitted"
    upper, lower = (answers[k]["status"] for k in ("all", "some"))
    if upper == "FAIL" and single:
        # Each legal logical row has a unique answer. Common-outcome
        # existence then forces that answer on the corresponding call.
        return "unique_conflict"
    if upper == "FAIL":
        return "forbidden"
    if lower == "FAIL":
        return "missing"
    if upper == lower == "PASS":
        return "agrees"
    return "unresolved"


def single(row):
    return row["unbound_function"] == row["unbound_uniform"] == "PASS"


def _tokens(name):
    # Remove version suffixes, keeping digits internal to identifiers.
    stem = re.sub(r"_?[0-9]+$", "", name)
    return tuple(
        t for t in re.sub(r"([a-z])([A-Z])", r"\1_\2", stem).lower().split("_") if t
    )


def _graph(raw):
    if len(raw) != len(dict(raw)):
        raise ValueError("invalid byte graph")
    return sorted(raw)


def _schema(c, side):
    # Alpha names by their position, never by their value on a sample.
    params = {
        a["symbol"]: f"p{i}"
        for i, a in enumerate(c["args"] + c["with"] + c.get("globals", []))
    }
    if c.get("result"):
        params[c["result"]] = "ret"

    def branch(b):
        names = params | {a["symbol"]: f"e{i}" for i, a in enumerate(b["exists"])}
        return re.sub(
            r"\b[A-Za-z_]\w*\b",
            lambda m: names.get(m[0], m[0]),
            " ".join(b["text"].split()),
        )

    return tuple(branch(b) for b in c[side])


@dataclass(frozen=True)
class Fact:
    code: str
    index: int
    contract: dict
    witness: dict

    def direct(self):
        """Keep every visible coordinate, including global locations."""
        c, w = self.contract, self.witness
        return encode(
            [
                c["return_type"],
                [(a["ctype"], w["args"][a["name"]]) for a in c["args"]],
                [
                    (d["name"], d["size"], w["globals"][d["name"]])
                    for d in c.get("globals", [])
                ],
                _graph(w["initial_bytes"]),
            ]
        )

    def numeric(self):
        """A conditional adapter between scalar arguments and blocks of words.

        Preserve address order within the blocks and argument order for
        scalar parameters. Forget the representation only on this route.
        """
        c, w = self.contract, self.witness
        if c["return_type"] not in ("void", "int32"):
            return None
        raw = _graph(w["initial_bytes"])
        final = _graph(w["final_bytes"])
        if [a for a, _ in raw] != [a for a, _ in final] or len(raw) % 4:
            return None
        if any(v is None for _, v in raw + final):
            return None
        scalars = [w["args"][a["name"]] for a in c["args"] if a["ctype"] == "int32"]
        if any(
            a["ctype"] != "int32" and a["layout"]["kind"] != "pointer"
            for a in c["args"]
        ):
            return None
        if any(
            a % 4 != i % 4 or a != raw[i - i % 4][0] + i % 4
            for i, (a, _) in enumerate(raw)
        ):
            return None

        def words(graph):
            b = bytes(v for _, v in graph)
            return [
                int.from_bytes(b[j : j + 4], "big", signed=True)
                for j in range(0, len(b), 4)
            ]

        inputs = words(raw) + scalars
        outputs = words(final) if c["return_type"] == "void" else [w["return_value"]]
        if not inputs or not outputs:
            return None
        return encode([inputs, len(outputs)]), outputs


def compare_interfaces(facts):
    """Join checked calls before comparing their outputs, once per alignment.

    An exact precondition can suggest a correspondence without name clues.
    For representation changes require a shared lexical clue. Clones are
    recorded separately and never supply independent votes.
    """
    by_input = defaultdict(list)
    for f in facts:
        if not (
            f.contract["args"]
            or f.witness["initial_bytes"]
            or f.contract.get("globals")
        ):
            # Unrelated constants match on the empty tuple by construction.
            continue
        by_input["visible", f.direct()].append((f, None))
        if (row := f.numeric()) is not None:
            by_input["words", row[0]].append((f, row[1]))
    compared = set()
    for (route, _), members in sorted(
        by_input.items(), key=lambda item: item[0][0] != "visible"
    ):
        for (a, x), (b, y) in itertools.combinations(members, 2):
            key = (a.code, a.index, b.code, b.index)
            if a.code == b.code or key in compared:
                continue
            c, d = a.contract, b.contract
            same_pre = _schema(c, "require") == _schema(d, "require")
            left, right = (_tokens(t["function"]) for t in (c, d))
            family = list(
                itertools.takewhile(lambda pair: pair[0] == pair[1], zip(left, right))
            )
            # A common suffix often just names the data being processed.
            # Require a common prefix or a matching spatial precondition.
            if not (
                family
                or (same_pre and route == "visible" and a.witness["initial_bytes"])
            ):
                continue
            if route == "words" and not (
                a.witness["initial_bytes"] or b.witness["initial_bytes"]
            ):
                continue
            compared.add(key)
            clone = same_pre and _schema(c, "ensure") == _schema(d, "ensure")
            if route == "visible":
                diff = []
                if encode(a.witness["return_value"]) != encode(
                    b.witness["return_value"]
                ):
                    diff.append("return")
                if _graph(a.witness["final_bytes"]) != _graph(b.witness["final_bytes"]):
                    diff.append("storage")
            else:
                diff = [] if x == y else ["projected"]
            yield {
                "left": [a.code, a.index],
                "right": [b.code, b.index],
                "route": route,
                "prefix": [x for x, _ in family],
                "same_pre": same_pre,
                "same_text": clone,
                "differences": diff,
            }
