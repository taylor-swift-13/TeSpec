"""Extract candidate laws from a task statement and its public parameters.

No declaration, program, predicate definitions, or benchmark keys enter this
module. Source interpretation remains a hypothesis. Examples can veto one,
never justify extrapolation. Arithmetic uses the same typed Law as Auto.
"""

import ast
import re
from dataclasses import dataclass

from .errors import JobError


@dataclass(frozen=True)
class Model:
    rule: str
    model: str
    kind: str
    evidence: str
    formula: tuple = ()


def consistent(model, args, result):
    """Return None for unobservable examples. Never read pointer addresses."""
    import z3
    from .contract_law import Law, View

    if type(result) is not int:
        return None
    env = {k: z3.IntVal(v) for k, v in args.items() if type(v) is int}
    try:
        term = Law({"all": model}).holds(View(env, None, z3.IntVal(result), ()))
    except JobError:
        return None
    val = z3.simplify(term)
    return True if z3.is_true(val) else False if z3.is_false(val) else None


def recurrence(text):
    """Infer a positive linear recurrence only with a complete initial segment."""
    eqs = re.findall(
        r"(?m)^\s*(\w+)\((\w+)\)\s*(?:->|==|=)\s*([^\n.]+)(?:\.(?!\d)|$)", text
    )
    if sum(not index.isdecimal() for _, index, _ in eqs) > 1:
        return
    for name, index, body in eqs:
        if index.isdecimal():
            continue
        pattern = rf"{re.escape(name)}\(\s*{re.escape(index)}\s*-\s*([0-9]{{1,3}})\s*\)"
        parts = [re.fullmatch(pattern, p.strip()) for p in body.split("+")]
        if not all(parts):
            continue
        lags = tuple(int(m[1]) for m in parts)
        if len(lags) > 64 or min(lags) < 1 or max(lags) > 64:
            continue
        seeds = {}
        for f, k, v in eqs:
            if (
                f != name
                or not k.isdecimal()
                or not re.fullmatch(r"\d{1,10}", v.strip())
            ):
                continue
            if len(k) > 3 or seeds.setdefault(int(k), int(v)) != int(v):
                return
        if set(seeds) == set(range(max(lags))):
            return (index, tuple(seeds[i] for i in range(max(lags))), lags)


def indexed_powers(phrase, extent):
    """Ordered pointwise operations with an explicit identity fallback.
    A later branch must exclude all earlier tests or say 'otherwise'."""
    transform = r"\b(square|cube)\s+(?:(?:the|each|integer)\s+)*(?:entry|element|item|value)\s+if\s+"
    matches = list(
        re.finditer(
            transform + r"(?:its |the )?index is (?:a )?multiple of (\d{1,6})\b", phrase
        )
    )
    identity = r"(?:(?:not|!) change|unchanged|leave [^.]* unchanged)\b"
    if (
        not matches
        or len(matches) > 8
        or len(matches) != len(re.findall(transform, phrase))
        or not re.search(identity, phrase)
    ):
        return ()
    powers = []
    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(phrase)
        tail = phrase[m.end() : end].split(".", 1)[0]
        excluded = {
            int(n)
            for n in re.findall(r"(?:not|!) (?:a )?multiple of (\d{1,6})\b", tail)
        }
        if excluded != {d for d, _ in powers} and not (
            i and phrase[: m.start()].endswith("otherwise ")
        ):
            return ()
        d = int(m[2])
        if d == 0 or any(d == other for other, _ in powers):
            return ()
        powers.append((d, 2 if m[1] == "square" else 3))
    return ("indexed sum", extent[:-5], extent, tuple(powers))


def candidates(text, scalars, extents=()):
    """Partial grammar of result phrases. Only named scalar arguments may escape."""
    # The caller supplies a statement. Defensively discard reference sections
    # and code fences as well as examples and headings before inference.
    prefix = re.split(
        r"(?im)^\s*(?:#+\s*reference\b|```|>>>|(?:for )?examples?\b)", text
    )[0]
    prefix = re.sub(r"(?m)^\s*#.*", "", prefix)
    words = " ".join(prefix.split())
    phrase = words.lower()
    names = {s.lower(): s for s in scalars if re.fullmatch(r"[a-zA-Z_]\w*", s)}
    if len(names) != len(scalars):
        return

    def ref(s):
        return "arg." + names[s]

    def emit(rule, expr, m, kind="necessary", formula=()):
        # Store normalized source words so the interpretation is reviewable.
        return Model(rule, expr, kind, words[m.start() : m.end()], formula)

    nonnegative = "result >= 0"
    returns = r"\b(?:return(?:s|ed)?|outputs?|find(?: out)?|compute|determine)\s+(?:the |a |an )?"
    if re.search(r"\b(?:returns?|outputs?)\s+(?:true|false|yes|no)\b", phrase):
        return
    # An equation in the statement outranks a range inferred from its nouns.
    if len(re.findall(r"\b(?:result|output|answer)\s*=", phrase)) > 1:
        return
    for m in re.finditer(
        r"\b(?:result|output|answer)\s*=\s*([\w +*()\-]+)(?=\.(?!\d)|$)", phrase
    ):
        try:
            tree = ast.parse(m[1].strip(), mode="eval")
        except (SyntaxError, ValueError, RecursionError):
            continue
        nodes = list(ast.walk(tree))
        if len(nodes) > 64 or any(
            not isinstance(
                n,
                (
                    ast.Expression,
                    ast.Load,
                    ast.Name,
                    ast.UnaryOp,
                    ast.USub,
                    ast.BinOp,
                    ast.Add,
                    ast.Mult,
                    ast.Sub,
                    ast.Constant,
                ),
            )
            or isinstance(n, ast.Constant)
            and (type(n.value) != int or n.value.bit_length() > 63)
            or isinstance(n, ast.Name)
            and n.id not in names
            for n in nodes
        ):
            continue
        rhs = re.sub(r"\b[a-z_]\w*\b", lambda t: ref(t[0]), ast.unparse(tree))
        yield emit("equation", "result == " + rhs, m, "exact")
        return
    if m := re.search(
        r"\b(add|multiply) (?:two )?(?:integers|numbers) (\w+) (?:and|&&|by) (\w+)\b",
        phrase,
    ):
        if {m[2], m[3]} <= names.keys():
            op = "+" if m[1] == "add" else "*"
            yield emit(
                "arithmetic", f"result == {ref(m[2])} {op} {ref(m[3])}", m, "exact"
            )
        return
    if m := re.search(
        r"\b(?:sum|sums|add) (?:the )?(?:integers|numbers) from 1 to (\w+)\b", phrase
    ):
        if m[1] in names:
            n = ref(m[1])
            yield emit("series", f"{n} < 0 or 2 * result == {n} * ({n} + 1)", m)
        return
    if m := re.search(r"\b(?:modulo|mod)\s+(\w+)\b", phrase):
        if m[1] in names:
            p = ref(m[1])
            power = re.search(
                r"(\d{1,6})\s*(?:\^|\*\*)\s*(\w+)\s+mod(?:ulo)?\s+"
                + re.escape(m[1])
                + r"\b",
                phrase,
            )
            formula = ()
            if power and power[2] in names:
                formula = ("residue", int(power[1]), names[power[2]], names[m[1]])
            yield emit(
                "residue", f"{p} <= 0 or 0 <= result < {p}", power or m, formula=formula
            )
        return
    fallback = re.search(r"\breturn(?:s)?\s+(-\d{1,9})\b", phrase)
    if m := re.search(r"\b(?:range|interval)\s*\[\s*(\w+)\s*,\s*(\w+)\s*\]", phrase):
        if (
            fallback
            and {m[1], m[2]} <= names.keys()
            and re.search(
                returns
                + r"(?:largest|biggest|smallest|greatest|least|minimum|maximum)\b",
                phrase,
            )
        ):
            lo, hi = ref(m[1]), ref(m[2])
            choice = re.search(
                r"\b(largest|greatest|biggest|least|smallest) (even|odd) integer\b",
                phrase,
            )
            formula = (
                ()
                if not choice
                else (
                    "extremum",
                    names[m[1]],
                    names[m[2]],
                    int(fallback[1]),
                    choice[1] in ("least", "smallest"),
                    int(choice[2] == "odd"),
                )
            )
            yield Model(
                "interval",
                f"result == {int(fallback[1])} or {lo} <= result <= {hi}",
                "necessary",
                words,
                formula,
            )
        return
    if fallback:
        m = re.search(
            returns
            + r"(?:largest|smallest|greatest|least) (?:index|integer that is greater than zero)\b",
            phrase,
        )
        if m:
            yield Model(
                "selection",
                f"result == {int(fallback[1])} or result >= 0",
                "necessary",
                words,
            )
        return
    choices = re.findall(returns + r"value of (\w+)", phrase)
    if len(choices) > 1 and set(choices) <= names.keys() and "otherwise" in phrase:
        yield Model(
            "choice",
            " or ".join("result == " + ref(x) for x in choices),
            "necessary",
            words,
        )
        return
    if rec := recurrence(prefix):
        index, seeds, lags = rec
        if index.lower() in names:
            yield Model(
                "positive recurrence",
                nonnegative,
                "necessary",
                words,
                ("recurrence", names[index.lower()], seeds, lags),
            )
        return
    if m := re.search(
        returns
        + r"(?:largest|greatest|smallest|least) (?:prime )?(?:factor|divisor|number that divides)\b",
        phrase,
    ):
        restriction = re.match(r" of (\w+)\b", phrase[m.end() :])
        formula = ()
        if restriction and restriction[1] in names and "prime" in m[0]:
            formula = (
                "prime extremum",
                names[restriction[1]],
                bool(re.search(r"smallest|least", m[0])),
            )
        yield emit("positive divisor", "result > 0", m, formula=formula)
        return
    if m := re.search(
        returns
        + r"(?:greatest common divisor|(?:n-th )?(?:fibonacci number|number that is (?:a )?(?:prime|fibonacci number)))\b",
        phrase,
    ):
        yield emit("nonnegative integer", nonnegative, m)
        return
    if m := re.search(
        r"\b(\w+)!\s*(?:\*\s*\(\1\s*-\s*\d{1,6}\)!\s*)+\*\s*\.\.\.\s*\*\s*1!", phrase
    ):
        offsets = list(map(int, re.findall(r"-\s*(\d+)\)", m[0])))
        formula = ()
        if m[1] in names and offsets == list(range(1, len(offsets) + 1)):
            formula = ("factorial product", names[m[1]])
        yield emit("factorial product", nonnegative, m, formula=formula)
        return
    if m := re.search(
        returns
        + r"product of (?:the |their )?(?:odd |even |unit |decimal )*(?:\w+_)?digits\b",
        phrase,
    ):
        law = "0 <= result <= 81" if "unit" in m[0] and len(names) == 2 else nonnegative
        yield emit("digit product", law, m)
        return
    if m := re.search(returns + r"sum of\b", phrase):
        obj = phrase[m.end() :].split(".", 1)[0]
        if (
            not re.search(r"\b(?:minus|subtract|difference)\b", obj)
            and re.search(
                r"^(?: the)? (?:squares\b|[^.]*\bascii codes?\b|magnitudes\b|digits\b)",
                obj,
            )
            and "multiplied" not in obj
        ):
            yield Model("nonnegative sum", nonnegative, "necessary", words)
        elif len(extents) == 1 and re.search(
            r"\bsum of all (?:entries|elements|items)\b", phrase
        ):
            yield Model(
                "empty sum",
                f"arg.{extents[0]} != 0 or result == 0",
                "necessary",
                words,
                indexed_powers(phrase, extents[0]),
            )
        return
    m = re.search(
        returns
        + r"(?:(?:minimum |maximum )?number of|count of|length of|how many)\b|\bcounts? (?:the )?number of\b",
        phrase,
    )
    if m:
        yield emit("cardinality", nonnegative, m)


def extract(text, scalars, extents=(), examples=()):
    """Record rejected candidates separately. No score or best-fit selection."""
    proposals = list(candidates(text, scalars, extents))
    if len(proposals) != 1:
        return None, []
    law = proposals[0]
    conflicts = []
    for e in examples:
        args, expected = e["args"], e.get("expected")
        wrong = consistent(law.model, args, expected) is False
        if law.formula and type(expected) is int:
            try:
                answer = evaluate(law.formula, args)
            except (KeyError, TypeError):
                answer = None
            wrong |= answer is not None and answer != expected
        if wrong:
            conflicts.append(e["id"])
    return law, conflicts


def evaluate(formula, args):
    """Evaluate an independent formula at a small point. None means out of scope."""
    if not formula:
        return None
    kind, *fields = formula
    if kind == "indexed sum":
        x, extent, ops = fields
        xs = args.get(x)
        if (
            isinstance(xs, list)
            and len(xs) == args.get(extent)
            and all(type(v) is int for v in xs)
        ):
            return sum(
                v ** next((p for d, p in ops if i % d == 0), 1)
                for i, v in enumerate(xs)
            )
    if kind == "prime extremum":
        from math import isqrt

        x, ascending = fields
        n = args[x]
        if 2 <= n <= 2**31:
            for d in range(2, isqrt(n) + 1):
                if n % d:
                    continue
                if ascending:
                    return d
                while n % d == 0:
                    n //= d
                if n == 1:
                    return d
            return n
    if kind == "recurrence":
        x, init, lags = fields
        n = args[x]
        if not 0 <= n <= 128:
            return None
        values = list(init)
        while len(values) <= n:
            values.append(sum(values[-j] for j in lags))
        return values[n]
    if kind == "factorial product":
        import math

        n = args[fields[0]]
        if 1 <= n <= 32:
            return math.prod(math.factorial(k) for k in range(1, n + 1))
    if kind == "residue":
        a, x, y = fields
        if 0 <= args[x] <= 2**63 and 0 < args[y] <= 2**63:
            return pow(a, args[x], args[y])
    if kind == "extremum":
        x, y, missing, ascending, parity = fields
        lo, hi = args[x], args[y]
        if min(lo, hi) > 0:
            r = lo + (lo - parity) % 2 if ascending else hi - (hi - parity) % 2
            return r if lo <= r <= hi else missing
    return None


def from_statement(raw, arguments):
    """Compile one optional public query. Do not expose Require or Ensure."""
    from dataclasses import asdict

    if raw.get("check") != "refines" or raw.keys() - {
        "id",
        "spec",
        "check",
        "statement",
        "examples",
    }:
        raise JobError("a statement replaces model in an unbound refines query")
    text = raw["statement"]
    controls = raw.get("examples", [])
    if not isinstance(text, str) or len(text) > 65536:
        raise JobError("expected a task statement of at most 65536 characters")
    if not isinstance(controls, list) or not all(
        isinstance(e, dict)
        and e.keys() == {"args", "result"}
        and isinstance(e["args"], dict)
        and type(e["result"]) is int
        for e in controls
    ):
        raise JobError("examples need args and an integer result")
    interface = {d["name"]: d["ctype"] for d in arguments}
    params = [s for s, t in interface.items() if re.fullmatch("int(8|16|32|64)", t)]
    sizes = [
        s
        for s in params
        if s.endswith("_size") and interface.get(s[:-5], "").endswith("*")
    ]
    if any(
        e["args"].keys() - interface.keys()
        or any(k in params and type(v) is not int for k, v in e["args"].items())
        for e in controls
    ):
        raise JobError("examples must match the public argument names and scalar types")
    law, bad = extract(
        text,
        params,
        sizes,
        [
            dict(id=i, args=e["args"], expected=e["result"])
            for i, e in enumerate(controls)
        ],
    )
    if not law:
        raise JobError("no independent return model recognized in statement")
    if bad:
        raise JobError(f"candidate model contradicts supplied examples {bad}")
    for e in controls:
        if law.formula and law.formula[0] == "indexed sum":
            if evaluate(law.formula, e["args"]) is None:
                raise JobError(
                    "array example needs elements matching the stated extent"
                )
        if consistent(law.model, e["args"], e["result"]) is None:
            raise JobError("cannot check supplied example against model")
    return {k: v for k, v in raw.items() if k not in ("statement", "examples")} | dict(
        model=law.model
    ), asdict(law)


def graph_environment(formula, contract, env):
    from .contract_branch import checked_branch
    from .qcp_import import ARRAYS
    from .contract_values import rank_of

    params = {d["name"]: d["symbol"] for d in contract["args"]}
    args = {name: env[sym] for name, sym in params.items()}
    if formula[0] == "indexed sum":
        _, base, extent, _ = formula
        sequences = {d["symbol"] for d in contract["with"] if rank_of(d["type"]) == 1}
        common = set()
        for a in contract["require"]:
            branch = checked_branch(a)
            fields = [
                xs[2]
                for _, op, xs in branch.calls()
                if op.endswith(".full")
                and op[:-5] in ARRAYS
                and len(xs) == 3
                and xs[:2] == (params[base], params[extent])
                and xs[2] in sequences
            ]
            if len(fields) != 1 or set(branch.names) & env.keys():
                raise ValueError("missing or shadowed array contents")
            common.update(fields)
        if len(common) != 1:
            raise ValueError("no shared input sequence")
        args[base] = env[common.pop()]
    return args


def graph(formula, args, result):
    """Render an independently specified relation, using only generated binders
    and parsed integers. Return the depth of its constructor pattern."""
    kind, *fields = formula
    if kind == "indexed sum":
        x, extent, ops = fields
        v = "tespec_value"
        term = v
        for d, k in reversed(ops):
            power = " * ".join([v] * k)
            term = f"(if Z.eqb (Z.rem tespec_index {d}) 0 then {power} else {term})"
        return (
            f"({result} = (fix tespec_sum (tespec_items : list Z) (tespec_index : Z) : Z := "
            f"match tespec_items with nil => 0 | {v} :: tespec_tail => "
            f"{term} + tespec_sum tespec_tail (tespec_index + 1) end) {args[x]} 0)"
        ), 0
    if kind == "prime extremum":
        x, ascending = fields
        z = "tespec_point"
        order = f"{result} <= {z}" if ascending else f"{z} <= {result}"

        def member(v):
            return f"Znumtheory.prime {v} /\\ Z.divide {v} {args[x]}"

        return f"({member(result)} /\\ (forall {z} : Z, ({member(z)}) -> {order}))", 0
    if kind == "residue":
        a, x, y = fields
        n, p = args[x], args[y]
        return f"({n} >= 0 /\\ {p} > 0 -> {result} = ({a} ^ {n}) mod {p})", 0
    if kind == "extremum":
        x, y, missing, ascending, parity = fields
        lo, hi = args[x], args[y]
        pred = "Z.odd" if parity else "Z.even"
        op = "<=" if ascending else ">="

        def valid(v):
            return f"({lo} <= {v} /\\ {v} <= {hi} /\\ {pred} {v} = true)"

        z = "tespec_point"
        return (
            f"(({valid(result)} /\\ (forall {z} : Z, {valid(z)} -> {result} {op} {z})) \\/ "
            f"({result} = ({missing}) /\\ ~ exists {z} : Z, {valid(z)}))"
        ), 0
    if kind == "recurrence":
        x, init, lags = fields
        body = " + ".join(f"tespec_series tespec_n{j}" for j in lags)
        for i in reversed(range(len(init))):
            body = f"(match tespec_n{i} with O => {init[i]} | S tespec_n{i+1} => {body} end)"
        function = f"(fix tespec_series (tespec_n0 : nat) : Z := {body})"
        return f"({args[x]} >= 0 -> {result} = {function} (Z.to_nat {args[x]}))", len(
            init
        )
    if kind == "factorial product":
        n = args[fields[0]]
        return (
            f"({n} > 0 -> {result} = DomainImage.prefix_product "
            f"(DomainImage.prefix_product Z.of_nat) (Z.to_nat {n}))"
        ), 1
    raise ValueError("no independent graph")


def points(formula, names, seen=(), limit=8, *, seeds=True):
    """Small scalar inputs, ordered by distance from the origin."""
    from itertools import product

    if not formula or len(names) > 2:
        return
    grid = product(range(13), repeat=len(names))
    for xs in sorted(grid, key=lambda v: (sum(v), v)):
        args = dict(zip(names, xs, strict=True))
        if args in seen:
            continue
        if (
            not seeds
            and formula[0] == "recurrence"
            and args[formula[1]] < len(formula[2])
        ):
            continue
        value = evaluate(formula, args)
        if value is not None and -(2**31) <= value < 2**31:
            yield args, value
            limit -= 1
            if not limit:
                break


def probe_disagreement(formula, contract, raw, job, base, folder, budget, timeout):
    """Every point implies a necessary clause of the graph. A successful
    finite check can never close the unbounded question."""
    from .contract_query import run

    if any(not re.fullmatch("int(?:8|16|32|64)", d["ctype"]) for d in contract["args"]):
        return
    names = [d["name"] for d in contract["args"]]
    if any(not re.fullmatch(r"[a-zA-Z_]\w*", n) for n in names):
        return
    clauses = []
    for args, y in points(formula, names):
        guards = [f"arg.{x} != {v}" for x, v in args.items()]
        clauses.append("(" + " or ".join([*guards, f"result == {y}"]) + ")")
    model = " and ".join(clauses)
    if not model or len(model) > 4096:
        return
    query = {k: raw[k] for k in ("id", "spec", "check") if k in raw}
    report = run(
        job | dict(binds=[query | dict(model=model)]), base, folder, budget, timeout
    )
    (r,) = report["results"]
    if r["status"] == "FAIL" and r["entry"] == "SAT" and r["relation"] == "ADMITTED":
        w = r["witness"]
        value = evaluate(formula, w["args"])
        if value is not None and value != w["return_value"]:
            return dict(
                status="FAIL", reason="graph_disagreement", witness=w, expected=value
            )


def check_graph(
    row,
    formula,
    raw,
    c,
    job,
    base,
    source,
    text,
    imports,
    config,
    output,
    budget,
    proof_limit,
):
    """The full graph and its arithmetic consequence are separate obligations."""
    from . import contract_refinement as domain

    target = dict(
        id=row["id"],
        spec=row["spec"],
        bind=raw,
        formula=formula,
        status="UNKNOWN",
        reason="no_graph_proof",
    )

    if re.fullmatch("int(8|16|32|64)", c["return_type"]):
        domain.lift(source, text, imports, config, c, [target], output, proof_limit)
        if target["status"] == "UNKNOWN" and row["status"] in ("PASS", "UNKNOWN"):
            hit = probe_disagreement(
                formula,
                c,
                raw,
                job,
                base,
                output / "contracts" / row["id"] / "disagreement",
                budget,
                proof_limit,
            )
            if hit:
                target.update(hit)
    row["necessary"] = {
        k: row.pop(k) for k in ("domain_evidence", "domain_attempt") if k in row
    }
    row["necessary"].update(status=row["status"], reason=row["reason"])
    if target["status"] == "FAIL":
        row.update(
            status="FAIL",
            stage="complete",
            relation="ADMITTED",
            entry="SAT",
            witness=target["witness"],
            reason=target["reason"],
        )
    elif row["status"] == "PASS":
        if target["status"] == "UNKNOWN":
            row.update(
                status="UNKNOWN",
                relation="UNKNOWN",
                stage="graph",
                reason=target["reason"],
            )
        else:
            row.update(reason="graph_and_law_proved")
    row["graph"] = {
        k: target[k]
        for k in ("status", "reason", "domain_evidence", "domain_attempt", "expected")
        if k in target
    }
