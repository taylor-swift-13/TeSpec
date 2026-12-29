"""Test native CN ghost actuals inferred from input storage and requires.

Keep the original suite and the generated-C retry separate. We solve only
necessary facts. A unique tuple in their overapproximation is a proposal:
the instrumented function still checks its complete precondition.
"""

import argparse
import ast
import json
import operator
import re
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import z3

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.benchmark.formaleval_bind import call_body, parameters, project
from tools.benchmark.formaleval_cn import negative
from tools.benchmark.formaleval_inputs import examples
from tools.benchmark.formaleval_repair import batch, checked
from tools.benchmark.formaleval_sources import DEFAULT_ROOT, build_index
from tools.benchmark.fulminate_replay import _hash, harness, run_one, toolchain

_ID = r"[A-Za-z_]\w*"
_ARRAY = re.compile(
    rf"take (?P<map>{_ID})\s*=\s*each\s*\(integer (?P<i>{_ID});\s*"
    r"0\s*<=\s*(?P=i)\s*&&\s*(?P=i)\s*(?P<op><=?)\s*(?P<end>[^;]+)\)"
    rf"\s*\{{\s*RW<(?P<ty>{_ID})>\(array_shift<(?P=ty)>\((?P<ptr>{_ID}),\s*(?P=i)\)\)\s*\}}"
)
_COMPARE = {
    "<": operator.lt,
    "<=": operator.le,
    "==": operator.eq,
    ">=": operator.ge,
    ">": operator.gt,
}


def _linear(text, env):
    def go(n):
        if isinstance(n, ast.Name) and n.id in env:
            return env[n.id]
        if isinstance(n, ast.Constant) and type(n.value) is int:
            return z3.IntVal(n.value)
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.USub):
            return -go(n.operand)
        if isinstance(n, ast.BinOp) and isinstance(n.op, (ast.Add, ast.Sub)):
            return (operator.add if isinstance(n.op, ast.Add) else operator.sub)(
                go(n.left), go(n.right)
            )
        raise ValueError("nonlinear or unknown term")

    if not re.fullmatch(r"[A-Za-z0-9_ ()+\-]+", text):
        raise ValueError("unsupported tokens")
    return go(ast.parse(text.strip(), mode="eval").body)


def _clauses(text):
    start = depth = 0
    for i, ch in enumerate(text):
        depth += int(ch in "({[") - int(ch in ")}]")
        if ch == ";" and not depth:
            yield " ".join(text[start:i].split())
            start = i + 1
    if depth or text[start:].strip():
        raise ValueError("incomplete precondition")


def infer(spec, signature, plan):
    """Use top-level linear comparisons and reads of known, owned elements."""
    prefix = spec.split("ensures", 1)[0]
    m = re.fullmatch(r"/\*@\s*requires\s+cn_ghost\s+([^;]+);(.*)", prefix, re.DOTALL)
    if not m:
        return {
            "reason": "no_ghost"
            if "cn_ghost" not in prefix
            else "unsupported_declaration"
        }
    decls = [re.fullmatch(rf"integer\s+({_ID})", x.strip()) for x in m[1].split(",")]
    if not all(decls):
        return {"reason": "non_integer_ghost"}
    ghosts = {d[1]: z3.Int(d[1]) for d in decls}
    params = parameters(signature)
    if (
        len(ghosts) != len(decls)
        or ghosts.keys() & params.keys()
        or list(params.values()) != list(plan["parameters"].values())
    ):
        return {"reason": "ambiguous_arguments"}
    storage = {o["address"]: o for o in plan["objects"]}
    env = dict(ghosts)
    pointers = {}
    for (name, (_, depth, _)), addr in zip(
        params.items(), plan["addresses"].values(), strict=True
    ):
        if depth:
            pointers[name] = storage[addr]
        else:
            env[name] = z3.IntVal(addr)
    solver = z3.Solver()
    solver.set(timeout=2000)
    facts = []
    arrays = {}
    reads = []
    for clause in _clauses(m[2]):
        a = _ARRAY.fullmatch(clause)
        if a and a["ptr"] in pointers:
            obj = pointers[a["ptr"]]
            vs = obj["values"]
            if a["map"] in arrays or a["i"] in env:
                return {"reason": "shadowed_binder"}
            if a["ty"] != obj["type"] or not all(
                type(v) is int
                and (0 <= v <= 127 if a["ty"] == "char" else -(2**31) <= v < 2**31)
                for v in vs
            ):
                continue
            try:
                end = _linear(a["end"], env) - int(a["op"] == "<")
            except (SyntaxError, ValueError):
                continue
            # Numbered cells start at zero. A shorter prefix is permitted.
            if vs:
                solver.add(end < len(vs))
                arrays[a["map"]] = (end, vs)
                facts.append(clause)
            continue
        if (
            not re.fullmatch(r"[A-Za-z0-9_ ()+\-<>=\[\]&]+", clause)
            or "==>" in clause
            or "=>" in clause
            or ("&&" in clause and "(" in clause and re.search(r"\([^()]*&&", clause))
        ):
            continue
        for term in clause.split("&&"):
            term = term.strip()
            read = re.fullmatch(rf"({_ID})\[([^]]+)\]\s*==\s*(-?\d+)", term)
            c = re.fullmatch(r"([^=<>]+)(<=|>=|==|<|>)([^=<>]+)", term)
            try:
                if read and read[1] in arrays:
                    reads.append(
                        (term, *arrays[read[1]], _linear(read[2], env), int(read[3]))
                    )
                elif c:
                    solver.add(_COMPARE[c[2]](_linear(c[1], env), _linear(c[3], env)))
                    facts.append(term)
            except (SyntaxError, ValueError):
                continue
    for term, end, vs, index, value in reads:
        # Never assume that a lookup outside the map selects an owned byte.
        if solver.check(z3.Or(index < 0, index > end)) == z3.unsat:
            solver.add(z3.Or([index == i for i, x in enumerate(vs) if x == value]))
            facts.append(term)
    result = {"facts": facts}
    found = solver.check()
    if found != z3.sat:
        return dict(
            result,
            reason="inconsistent_projection" if found == z3.unsat else "solver_unknown",
        )
    model = solver.model()
    candidate = {
        n: model.eval(v, model_completion=True).as_long() for n, v in ghosts.items()
    }
    # Search for any other integer tuple, including negative and oversized ones.
    other = solver.check(z3.Or([v != candidate[n] for n, v in ghosts.items()]))
    if other != z3.unsat:
        return dict(
            result,
            reason="nonunique_projection" if other == z3.sat else "solver_unknown",
        )
    if any(not 0 <= v < 2**31 for v in candidate.values()):
        return dict(result, reason="unsupported_literal")
    return dict(result, reason="unique_projection", ghosts=candidate)


def add_ghosts(main, values):
    if not main.endswith(");") or not values:
        raise ValueError("missing direct call")
    return main[:-2] + " /*@ " + ", ".join(str(v) for v in values.values()) + " @*/);"


def prepare(base, root):
    """Check that the native edit changes only the final call annotation."""
    for row in build_index(root):
        d = row["cn"]
        if not d:
            continue
        src = (root / d["path"]).read_bytes()
        if _hash(root / d["path"]) != d["sha256"]:
            raise ValueError("source drift")
        src = src.decode()
        spec = src[d["spec_start"] : d["spec_end"]]
        for case in examples(root, row):
            plan = project(row, case)
            key = Path(row["task"]) / case["id"]
            result = infer(spec, d["signature"], plan)
            trials = []
            if "ghosts" in result:
                body = call_body(plan, d["function"])
                changed = add_ghosts(body, result["ghosts"])
                for kind, raw in (("original", src), ("negative", negative(src, d))):
                    path = key / kind
                    if (base / path / "case.c").read_bytes() != harness(
                        raw, body
                    ).encode():
                        raise ValueError(f"driver mismatch: {path}")
                    trials.append((path, harness(raw, changed), d["function"]))
            yield {"task": row["task"], "id": case["id"], **result}, trials


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("base", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    p.add_argument("--receipt", type=Path, required=True)
    p.add_argument("--jobs", type=int, choices=(1, 2), default=2)
    p.add_argument("--plan-only", action="store_true")
    p.add_argument("--verify", action="store_true")
    a = p.parse_args()
    base, out = a.base.resolve(), a.out.resolve()
    tools = toolchain(a.receipt)
    plans = list(prepare(base, a.root.resolve()))
    print("projections", Counter(d["reason"] for d, _ in plans), flush=True)
    claims = "".join(json.dumps(d) + "\n" for d, _ in plans)
    if a.plan_only:
        return
    if a.verify:
        if (out / "bindings.jsonl").read_text() != claims:
            raise ValueError("different projection")
    else:
        out.mkdir(parents=True)
        (out / "bindings.jsonl").write_text(claims)
    native = out / "native"

    def run(task):
        path, text, function = task
        if not a.verify:
            return run_one(native / path, text, function, tools)
        report = checked(native / path, tools)
        if (native / path / "case.c").read_text() != text or report[
            "function"
        ] != function:
            raise ValueError("different annotated driver")
        return report

    trials = [x for _, cases in plans for x in cases]
    with ThreadPoolExecutor(a.jobs) as pool:
        print("native", Counter(r["reason"] for r in pool.map(run, trials)), flush=True)
    if {x[0] for x in trials} != {
        f.parent.relative_to(native) for f in native.glob("*/*/*/report.json")
    }:
        raise ValueError("incomplete native reports")
    if trials:
        batch(native, out / "repaired", tools, a.jobs, a.verify)


if __name__ == "__main__":
    main()
