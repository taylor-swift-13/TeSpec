"""Unbound return questions. SMT supplies full exits, Rocq may exclude a larger relation."""

import ast
import re
import subprocess
import time

from . import core
from .contract_branch import checked_branch
from .contract_ground_replay import _check, _context, context
from .contract_ground_terms import expression
from .contract_law import Law
from .contract_return_image import return_predicate, same_entry
from .contract_values import rank_of
from .errors import JobError
from .heap_encoding import Unsupported


def applies(r):
    return r.get("check") == "refines" or (
        r.get("check") == "unique_return" and "outcome" not in r
    )


def request(r):
    """Leave all arguments, logical inputs and byte graphs free in this query."""
    base = {k: r[k] for k in ("id", "spec") if k in r}
    if r["check"] == "refines":
        if r.keys() - base.keys() != {"check", "model"}:
            raise JobError("refines expects one model over the entire domain")
        law = {"all": r["model"]}
        test = Law(law)
        if test.pair or any(
            isinstance(n, ast.Name) and n.id not in {"arg", "result"}
            for n in ast.walk(test.goal)
        ):
            raise JobError(
                "refines accepts only result and arg names. Use law.all for heap and paired models"
            )
        return base | {"law": law}
    if r.keys() - base.keys() - {"check", "observe"} or r.get(
        "observe", "integer"
    ) not in ("integer", "truth"):
        raise JobError(
            "unbound unique_return accepts only integer or truth observation"
        )
    return base | {"vary": "return", "expect": "reject"}


def model_term(node, params, result):
    # Law has typechecked every comparison. Lift Boolean equality to iff.
    def rec(n):
        return model_term(n, params, result)

    if isinstance(node, ast.Name) and node.id == "result":
        return result
    if (
        isinstance(node, ast.Attribute)
        and isinstance(node.value, ast.Name)
        and node.value.id == "arg"
    ):
        return params[node.attr]
    if isinstance(node, ast.Constant) and type(node.value) in (bool, int):
        return str(node.value)
    if isinstance(node, ast.BoolOp):
        op = r" /\ " if isinstance(node.op, ast.And) else r" \/ "
        return "(" + op.join(map(rec, node.values)) + ")"
    if isinstance(node, ast.UnaryOp):
        return (
            "("
            + ("- " if isinstance(node.op, ast.USub) else "~ ")
            + rec(node.operand)
            + ")"
        )
    if isinstance(node, ast.BinOp):
        op = {ast.Add: "+", ast.Sub: "-", ast.Mult: "*"}[type(node.op)]
        return f"({rec(node.left)} {op} {rec(node.right)})"
    if isinstance(node, ast.Compare):
        tests = []
        lhs = node.left
        x = rec(lhs)
        for op, e in zip(node.ops, node.comparators, strict=True):
            y = rec(e)
            sym = {
                ast.Eq: "=",
                ast.NotEq: "<>",
                ast.Lt: "<",
                ast.LtE: "<=",
                ast.Gt: ">",
                ast.GtE: ">=",
            }[type(op)]
            if (
                isinstance(lhs, (ast.Compare, ast.BoolOp))
                or isinstance(lhs, ast.UnaryOp)
                and isinstance(lhs.op, ast.Not)
                or isinstance(lhs, ast.Constant)
                and type(lhs.value) is bool
            ):
                negate = "~ " if isinstance(op, ast.NotEq) else ""
                tests.append(f"({negate}({x} <-> {y}))")
            else:
                tests.append(f"({x} {sym} {y})")
            lhs, x = e, y
        return "(" + r" /\ ".join(tests) + ")"
    raise ValueError("unsupported model projection")


def guard(contract, env, defs):
    arms = []
    for a in contract["require"]:
        b = checked_branch(a)
        if env.keys() & set(b.names):
            raise ValueError("shadowed input")
        terms = []
        for f in b.facts:
            if set(re.findall(r"\b\w+\b", f)) & (set(b.names) | {"forall"}):
                continue
            try:
                terms.append(expression(f, env, defs))
            except (SyntaxError, ValueError, Unsupported):
                pass
        if not terms:
            return "True"
        arms.append("(" + r" /\ ".join(terms) + ")")
    return "(" + r" \/ ".join(arms) + ")" if arms else "True"


def obligation(c, raw, defs, *, graph_item=None):
    if c.get("type_parameters") or c.get("globals") or not c["result"]:
        raise ValueError("open source context")
    env = {}
    prefix = ""
    for k, d in enumerate(c["args"] + c["with"]):
        rank = rank_of(d["type"])
        if rank is None or d["symbol"] in env or d["symbol"] in defs:
            raise ValueError("unsupported or shadowed input")
        param = f"tespec_input_{k}"
        if param in defs:
            raise ValueError("reserved variable")
        ty = "list (" * rank + "Z" + ")" * rank
        prefix += f"forall {param} : {ty}, "
        env[d["symbol"]] = param
    if c["result"] in env or c["result"] in defs:
        raise ValueError("shadowed return")
    p = return_predicate(c, env, defs)
    g = guard(c, env, defs)
    if "model" in raw:
        law = Law({"all": raw["model"]})
        law.validate(c)
        args = {d["name"]: env[d["symbol"]] for d in c["args"]}
        if graph_item is not None:
            from .contract_intent import graph, graph_environment

            args = graph_environment(graph_item["formula"],c,env)
            q, depth = graph(graph_item["formula"], args, "tespec_client")
            graph_item["depth"] = depth
        else:
            q = model_term(law.goal, args, "tespec_client")
        return prefix + f"DomainImage.models {g} {p} (fun tespec_client : Z => {q})"
    name = "truth_determined" if raw.get("observe") == "truth" else "determined"
    return prefix + f"DomainImage.{name} {g} {p}"


def lift(source, text, imports, config, c, rows, out, limit):
    if not imports or not limit:
        return
    try:
        visible, sources, defs, _ = context(
            source, text, config, imports, c, rows[0]["spec"]
        )
        items = []
        targets = []
        for r in rows:
            try:
                prop = obligation(
                    c, r["bind"], defs, graph_item=r if "formula" in r else None
                )
            except (ValueError, KeyError, Unsupported, RecursionError) as exc:
                r["domain_attempt"] = str(exc)
                continue
            items.append(dict(prop=prop, image=True, domain=True, depth=r.get("depth")))
            targets.append(r)
        if not items or len(items) > 256:
            return
        folder = (
            out
            / "contracts"
            / targets[0]["id"]
            / ("graph" if "formula" in targets[0] else "domain")
        )
        found, receipt = _check(
            sources, visible, items, config, folder, time.monotonic() + limit / 1000
        )
        if not found:
            return
        if (
            _context(source, config, visible) != sources
            or core.read_source_text(source) != text
        ):
            raise JobError("domain dependencies changed")
        receipt["proof"] = str((folder / "Observe_Ground.v").relative_to(out))
        for i in found:
            targets[i].update(
                status="PASS",
                stage="complete",
                reason="universal_projection",
                relation="REJECTED",
                domain_evidence=receipt
                | dict(theorem=f"observed_{i}", claim=items[i]["prop"]),
            )
    except (
        JobError,
        OSError,
        ValueError,
        Unsupported,
        subprocess.SubprocessError,
    ) as exc:
        for r in rows:
            r["domain_attempt"] = type(exc).__name__
            if isinstance(exc, subprocess.CalledProcessError):
                r["domain_detail"] = exc.stderr[-360:]


def decide(job, source, text, imports, config, cache, results, output, limit):
    groups = {}
    for raw, r in zip(job["binds"], results, strict=True):
        if not applies(raw):
            continue
        r.update(bind=raw, check=raw["check"], domain="all_logical_entries")
        data = cache.get(r["spec"])
        if not data or not re.fullmatch(
            "int(8|16|32|64)", data["contract"]["return_type"]
        ):
            r.update(
                status="UNKNOWN",
                reason="unsupported_integer_return",
                relation="UNKNOWN",
            )
            continue
        if raw["check"] == "unique_return":
            r["observe"] = raw.get("observe", "integer")
            if r["status"] == "FAIL":
                a, b = r["witness"], r["alternative"]
                x, y = a["return_value"], b["return_value"]
                if not same_entry(a, b) or x == y:
                    raise JobError("invalid paired exits")
                if r["observe"] == "truth" and bool(x) == bool(y):
                    raise JobError("identical truth observations")
        if r["status"] == "UNKNOWN":
            groups.setdefault(r["spec"], []).append(r)
    for spec, group in groups.items():
        lift(
            source, text, imports, config, cache[spec]["contract"], group, output, limit
        )

    # A proved finer observation entails every coarsening, at the same
    # logical entry and with exactly the same specification selector.
    determined = {
        r["spec"]: r
        for r in results
        if r.get("domain") == "all_logical_entries"
        and r.get("observe") == "integer"
        and r["status"] == "PASS"
    }
    for r in results:
        if (
            r.get("domain") != "all_logical_entries"
            or r.get("observe") != "truth"
            or r["status"] != "UNKNOWN"
        ):
            continue
        if finer := determined.get(r["spec"]):
            r.update(
                status="PASS",
                stage="complete",
                relation="REJECTED",
                reason="coarsening",
                by=finer["id"],
            )


def proposals(c, raw, budget, limit=12, *, stable_truth=False):
    """Generate small models of a *necessary* constraint. No negative conclusions."""
    import z3
    from .contract_bounds import scalar_guard
    from .contract_law import View
    from .contract_query import _range, _var

    if (
        c.get("globals")
        or c["type_parameters"]
        or any(
            not re.fullmatch(r"int(8|16|32|64)(?: [*]+)?", d["ctype"])
            for d in c["args"]
        )
    ):
        return
    ranks = {d["name"]: rank_of(d["type"]) for d in c["with"]}
    if any(r is None or r > 8 for r in ranks.values()):
        return

    def singleton(rank):
        return [singleton(rank - 1)] if rank else 0

    values = {k: singleton(r) for k, r in ranks.items()}
    args = {d["name"]: _var(d["symbol"]) for d in c["args"]}
    shared = {d["symbol"] for d in c["args"]}
    result = c["result"]
    if not result or result in shared:
        return
    x = _var(result)
    enter = z3.Or([scalar_guard(arm, shared) for arm in c["require"]])
    post = z3.Or([scalar_guard(arm, shared | {result}) for arm in c["ensure"]])
    solver = z3.Optimize()
    solver.add(enter, post, _range(x, c["return_layout"], 32))
    # A seed is a finite typed tree. Every pointer level owns a
    # singleton object, and integer leaves start at zero.
    cells = []
    for d in c["args"]:
        addr = args[d["name"]]
        layout = d["layout"]
        if layout["kind"] != "pointer":
            solver.add(_range(addr, layout, 32))
            continue
        while layout["kind"] == "pointer":
            loc = 4096 * (1 + len(cells))
            solver.add(addr == loc)
            layout = layout["target"]
            more = layout["kind"] == "pointer"
            addr = loc + 4096 if more else 0
            kind = "void*" if more else layout.get("name")
            if kind not in {"void*", "int", "short", "long long", "char"}:
                return
            cells.append(dict(address=loc, type=kind, value=addr))
    if cells or values:
        limit = 2
    outs = [x]
    if "model" in raw:
        law = Law({"all": raw["model"]})
        solver.add(z3.Not(law.holds(View(args, None, x, ()))))
    else:
        y = z3.FreshInt("second")
        outs.append(y)
        solver.add(
            x < y, _range(y, c["return_layout"], 32), z3.substitute(post, (x, y))
        )
        if raw.get("observe") == "truth":
            solver.add((x == 0) != (y == 0))
        elif stable_truth:
            solver.add(x != 0, y != 0, (x > 0) == (y > 0))
    coords = [*args.values(), *outs]
    solver.minimize(z3.Sum([z3.Abs(t) for t in coords]))
    solver.minimize(z3.Sum([z3.If(t < 0, 1, 0) for t in coords]))
    deadline = time.monotonic() + budget / 1000
    # Push the frontier out geometrically instead of spending the entire
    # replay budget on alternate encodings of the same small input.
    radius = z3.Sum([z3.Abs(t) for t in args.values()])
    for k in range(limit if "model" in raw else limit // 2):
        ms = int(1000 * (deadline - time.monotonic()))
        if ms < 1:
            return
        solver.set(timeout=ms)
        if solver.check() != z3.sat:
            return
        m = solver.model()

        def value(t):
            return m.eval(t, model_completion=True).as_long()

        inputs = {k: value(t) for k, t in args.items()}
        answers = [value(t) for t in outs]
        yield inputs, values, cells, answers
        if "model" in raw:
            solver.add(z3.Or([t != value(t) for t in coords]))
        else:
            if raw.get("observe") != "truth" and answers != [1, 2]:
                yield inputs, values, cells, [1, 2]
            if not args:
                return
            solver.add(radius >= max(value(radius) + 1, 1 << k))


def replay_candidates(job, base, output, cache, results, budget, limit):
    """A raw SMT proposal can only become evidence after full positive replay."""
    from .contract_query import run
    from .contract_law import View
    import z3

    trials = []
    groups = []
    stable = {
        r["spec"]
        for r in results
        if r.get("domain") == "all_logical_entries"
        and r.get("observe") == "truth"
        and r["status"] == "PASS"
    }
    for r in results:
        if r.get("domain") != "all_logical_entries" or r["status"] != "UNKNOWN":
            continue
        if r.get("reason") == "unsupported_integer_return":
            continue
        raw = r["bind"]
        seen = {}
        try:
            for args, values, cells, answers in proposals(
                cache[r["spec"]]["contract"],
                raw,
                budget,
                stable_truth=r["spec"] in stable,
            ):
                indices = []
                for value in answers:
                    key = (tuple(args.items()), value)
                    if key not in seen:
                        b = dict(
                            id=f"candidate_{len(trials)}",
                            args=args,
                            values=values,
                            memory=cells,
                            outcome={"return": value},
                        )
                        if "spec" in raw:
                            b["spec"] = raw["spec"]
                        seen[key] = len(trials)
                        trials.append(b)
                    indices.append(seen[key])
                groups.append((r, indices))
        except (Unsupported, z3.Z3Exception):
            r["search_attempt"] = "unsupported projection"
        r["proposals"] = len(seen)
    if not trials:
        return
    # Establish one complete exit first. Reopening a second copy for
    # impossible entries is both expensive and unnecessary.
    verified = {}

    def verify(indices, phase):
        todo = sorted(set(indices) - verified.keys())
        if not todo:
            return
        receipt = run(
            job | {"binds": [trials[i] for i in todo]},
            base,
            output / "candidates" / phase,
            budget,
            limit,
        )
        verified.update(zip(todo, receipt["results"], strict=True))

    verify((ids[0] for _, ids in groups), "first")
    viable = [(r, ids) for r, ids in groups if verified[ids[0]]["status"] == "PASS"]
    verify((i for _, ids in viable for i in ids[1:]), "second")
    for r, ids in viable:
        if r["status"] != "UNKNOWN":
            continue
        rows = [verified[i] for i in ids]
        if any(p["status"] != "PASS" or p["relation"] != "ADMITTED" for p in rows):
            continue
        ws = [p["witness"] for p in rows]
        if any(
            w["return_value"] != trials[i]["outcome"]["return"]
            or w["args"] != trials[i]["args"]
            or w["values"] != trials[i]["values"]
            for w, i in zip(ws, ids, strict=True)
        ):
            continue
        a = ws[0]["return_value"]
        if len(ws) == 2:
            b = ws[1]["return_value"]
            if (
                not same_entry(*ws)
                or a == b
                or (r["observe"] == "truth" and bool(a) == bool(b))
            ):
                continue
            r["alternative"] = ws[1]
        else:
            env = {k: z3.IntVal(t) for k, t in ws[0]["args"].items()}
            law = Law({"all": r["bind"]["model"]})
            if not z3.is_false(
                z3.simplify(law.holds(View(env, None, z3.IntVal(a), ())))
            ):
                continue
        r.update(
            witness=ws[0],
            status="FAIL",
            reason="replayed_domain_counterexample",
            entry="SAT",
            relation="ADMITTED",
            stage="complete",
            replayed=[p["id"] for p in rows],
        )
