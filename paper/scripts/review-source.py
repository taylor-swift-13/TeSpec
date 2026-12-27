"""Cross-check pure scalar annotations with the exporter and specialize the Rocq theorem."""

import argparse
import ast
import csv
import hashlib
import json
import re
import sys
from pathlib import Path

import z3

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.contract_review import annotation

MIN, MAX = -(2**31), 2**31 - 1


class Outside(Exception):
    pass


def parse(text, names):
    """One restricted grammar for integer terms and propositional guards."""

    def visit(t):
        if isinstance(t, ast.Name):
            if t.id == "emp":
                return "(Pure true)", z3.BoolVal(True)
            if t.id in names:
                return f'(Name "{t.id}")', z3.Int(t.id)
            if t.id in ("INT_MIN", "INT_MAX"):
                return visit(ast.Constant(MIN if t.id == "INT_MIN" else MAX))
        if isinstance(t, ast.Constant) and type(t.value) is int:
            return f"(Num ({t.value}))", z3.IntVal(t.value)
        if isinstance(t, ast.UnaryOp) and isinstance(t.op, ast.USub):
            a, x = visit(t.operand)
            return f"(Multiple (-1) {a})", -x
        if isinstance(t, ast.BinOp):
            a, x = visit(t.left)
            b, y = visit(t.right)
            if isinstance(t.op, ast.Add):
                return f"(Sum {a} {b})", x + y
            if isinstance(t.op, ast.Sub):
                return f"(Sum {a} (Multiple (-1) {b}))", x - y
            if isinstance(t.op, ast.Mult) and z3.is_int_value(x):
                return f"(Multiple ({x.as_long()}) {b})", x * y
        if isinstance(t, ast.BoolOp):
            name, fn = (
                ("Conj", z3.And) if isinstance(t.op, ast.And) else ("Disj", z3.Or)
            )
            a, x = visit(t.values[0])
            for term in t.values[1:]:
                b, y = visit(term)
                a, x = f"({name} {a} {b})", fn(x, y)
            return a, x
        if isinstance(t, ast.Compare) and len(t.ops) == 1:
            a, x = visit(t.left)
            b, y = visit(t.comparators[0])
            if not z3.is_int(x) or not z3.is_int(y):
                raise Outside
            cases = {
                ast.Eq: (f"(EqZ {a} {b})", x == y),
                ast.NotEq: (f"(Neg (EqZ {a} {b}))", x != y),
                ast.LtE: (f"(Le {a} {b})", x <= y),
                ast.GtE: (f"(Le {b} {a})", x >= y),
                ast.Lt: (f"(Neg (Le {b} {a}))", x < y),
                ast.Gt: (f"(Neg (Le {a} {b}))", x > y),
            }
            if type(t.ops[0]) in cases:
                return cases[type(t.ops[0])]
        raise Outside

    try:
        if not re.fullmatch(r"[a-zA-Z_0-9\s()=+!*<>&|\-]+", text):
            raise Outside
        tree = ast.parse(
            " ".join(text.replace("&&", " and ").replace("||", " or ").split()),
            mode="eval",
        )
        out = visit(tree.body)
        if z3.is_bool(out[1]):
            return out
    except (SyntaxError, z3.Z3Exception):
        pass
    raise Outside


def exported(branches, names):
    forms = []
    for branch in branches:
        match = re.fullmatch(
            r"PROP\[(.*?)\]\s*LOCAL\[\]\s*SEP\[\]\s*", branch["text"], re.DOTALL
        )
        if not match or branch["exists"]:
            raise Outside
        atoms = [
            re.sub(r"\bretval\b", "__return", s)
            for s in match[1].split(";")
            if s.strip()
        ]
        forms.append(" && ".join(f"({s})" for s in atoms) or "emp")
    return parse(" || ".join(f"({s})" for s in forms), names)


def solve(form):
    solver = z3.Solver()
    solver.set(timeout=2000)
    solver.add(form)
    return str(solver.check())


def examine(folder, record, out):
    data = (folder / "contracts/unbound/frontend.json").read_bytes()
    if hashlib.sha256(data).hexdigest() != record["unbound_frontend.json_sha256"]:
        raise ValueError("stale export")
    c = json.loads(data).get("contract")
    if (
        not c
        or c["with"]
        or c["return_type"] != "int32"
        or c["result"] != "retval"
        or any(
            a["ctype"] not in ("int32", "uint32") or a["symbol"] != a["name"]
            for a in c["args"]
        )
    ):
        raise Outside
    job = json.loads((folder / "job.json").read_bytes())
    if (
        c["function"] != job["function"]
        or hashlib.sha256(Path(job["source"]).read_bytes()).hexdigest()
        != json.loads((folder / "report.json").read_bytes())["source_sha256"]
    ):
        raise ValueError("stale declaration")
    source = annotation(job)
    if not source:
        raise Outside
    line, params, body = source
    args = [a["name"] for a in c["args"]]
    if not all(re.fullmatch(r"[a-zA-Z_]\w*", n, re.ASCII) for n in args):
        raise Outside
    signature = ",".join(
        ("unsignedint" if a["ctype"] == "uint32" else "int") + a["name"]
        for a in c["args"]
    )
    if re.sub(r"\s", "", params) != signature:
        raise Outside
    before, after = body.split("Require", 1)[1].split("Ensure", 1)
    guards = []
    for text, decls, targets, local in (
        (before, c["require"], c["args"], []),
        (after, c["ensure"], [{"name": "__return", "ctype": "int32"}], ["__return"]),
    ):
        names = args + local
        guard, raw = parse(text, names)
        original = guard
        translated, expr = exported(decls, names)
        if solve(z3.Xor(raw, expr)) != "unsat":
            raise ValueError(f"source/export disagreement in {folder}")
        for a in targets:
            lo, hi = (MIN, MAX) if a["ctype"] == "int32" else (0, 2**32 - 1)
            n = a["name"]
            g, side = parse(f"{lo} <= {n} && {n} <= {hi}", names)
            guard, raw = f"(Conj {guard} {g})", z3.And(raw, side)
        guards.append((guard, raw, original, translated))
    (p, pre, ip, ep), (q, post, iq, eq) = guards
    r = z3.Int("__return")
    other = z3.FreshInt()
    pair = solve(z3.And(pre, post, z3.substitute(post, (r, other)), r != other))
    entry = solve(pre)
    dead = solve(z3.And(pre, z3.Not(z3.Exists(r, post))))
    if (
        entry != "sat"
        or {"sat": "ADMITTED", "unsat": "REJECTED"}.get(pair) != record["unbound"]
    ):
        raise ValueError(f"independent decision disagrees in {folder}")
    names = "[" + ";".join(json.dumps(n) for n in args) + "]"
    spec = f"{names} [] {p} {q}"
    for phase, src, dst, local in (
        ("require", ip, ep, "[]"),
        ("ensure", iq, eq, '["__return"]'),
    ):
        term = f"holds {names} [] {local} 0 0 s l"
        print(
            f"""Example {phase}_{folder.name} : forall s l,
  {term} {src} <-> {term} {dst}.
Proof. intros. cbn [holds]. intuition. Qed.""",
            file=out,
        )
    print(
        f"""Example source_{folder.name} :
  exists c, elaborate {spec} = Some c /\\
    forall bs, (QCPInstantiation.check bs c (two true false) = Found <->
       named_pair {spec} bs).
Proof. eexists. split. reflexivity. intro bs. apply named_pair_correct. reflexivity. Qed.""",
        file=out,
    )
    return [record["id"], record["source"], line, c["function"], entry, pair, dead]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    args.out.mkdir(exist_ok=True, parents=True)
    rows = []
    with (args.out / "SourceExamples.v").open("w") as out:
        print(
            """From Coq Require Import String List ZArith.
Require Import DecisionCore QCPInstantiation QCPNames.
Import ListNotations. Open Scope string_scope. Open Scope Z_scope.""",
            file=out,
        )
        for r in csv.DictReader((args.base / "contracts.csv").read_text().splitlines()):
            try:
                rows.append(examine(args.base / r["id"], r, out))
            except Outside:
                continue
    with (args.out / "scalar.csv").open("w") as f:
        report = csv.writer(f, lineterminator="\n")
        report.writerow(
            ["id", "source", "line", "function", "entry", "pair", "empty_exit"]
        )
        report.writerows(rows)
    print(
        len(rows),
        "contracts",
        sum(r[-2] == "sat" for r in rows),
        "pairs",
        sum(r[-1] == "unsat" for r in rows),
        "total",
    )


if __name__ == "__main__":
    main()
