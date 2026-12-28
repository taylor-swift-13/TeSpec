"""Replace one output of a total scalar function and test its original law.

The edited declaration and its matched control use the same input guard.
All three versions receive a single source-derived law, without input pins.
No program body is executed.
"""

import argparse
import ast
import csv
import io
import json
import sys
from collections import Counter
from pathlib import Path

import z3

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from spectest.contract_footprint import Footprint
from spectest.contract_law import Law, View
from tools.contract_cardinality import replay
from tools.contract_controls import exported, guard, review, validate_seed
from tools.contract_regression import check
from tools.contract_review import ARCHIVE, annotation, encoded


def observation(body, contract):
    """Validate the scalar grammar, then rename only free source names."""
    args = {a["name"]: z3.Int(a["name"]) for a in contract["args"]}
    post = body.split("Ensure")[1]
    _, expected = review.parse(post, [*args, "__return"])
    text = " ".join(post.replace("&&", " and ").replace("||", " or ").split())
    names = {
        "emp": ast.Constant(True),
        "INT_MIN": ast.Constant(review.MIN),
        "INT_MAX": ast.Constant(review.MAX),
        "__return": ast.Name("result", ast.Load()),
    }
    for key in args:
        if key in names:
            raise ValueError(f"ambiguous source name {key}")
        names[key] = ast.Attribute(ast.Name("arg", ast.Load()), key, ast.Load())

    class Names(ast.NodeTransformer):
        def visit_Name(self, node):
            return names[node.id]

    expression = ast.unparse(Names().visit(ast.parse(text, mode="eval")))
    empty = Footprint([], [], [])
    view = View(args, empty, z3.Int("__return"), empty)
    compiled = Law({"all": expression}).holds(view)
    if review.solve(z3.Xor(expected, compiled)) != "unsat":
        raise ValueError("law differs from original source")
    return expression


def seed(job, folder, contract):
    """Choose one canonical legal point independently of the law jobs."""
    names = [a["name"] for a in contract["args"]]
    _, pre = review.exported(contract["require"], names)
    opt = z3.Optimize()
    opt.set(priority="lex", timeout=5000)
    opt.add(pre)
    for d in contract["args"]:
        x = z3.Int(d["name"])
        lo, hi = (review.MIN, review.MAX) if d["ctype"] == "int32" else (0, 2**32 - 1)
        opt.add(lo <= x, x <= hi)
        opt.minimize(z3.Abs(x))
        opt.minimize(x)
    if opt.check() != z3.sat:
        raise ValueError(f"cannot select input for {folder}")
    model = opt.model()
    args = {k: model.eval(z3.Int(k)).as_long() for k in names}
    [hit] = check(dict(job, binds=[{"id": "seed", "args": args}]), folder)
    if (
        hit["status"] != "PASS"
        or hit["entry"] != "SAT"
        or hit["relation"] != "ADMITTED"
        or exported(folder, "seed") != contract
    ):
        raise ValueError(f"invalid seed for {folder}")
    w = hit["witness"]
    validate_seed(contract, w)
    if encoded(w["args"]) != encoded(args):
        raise ValueError(f"seed changed for {folder}")
    for probe in ("entry", "relation"):
        replay(folder / "contracts/seed", probe, z3.sat)
    return args, w["return_value"]


def edit(job, args, value):
    line, _, body = annotation(job)
    source = Path(job["source"]).read_text()
    offset = sum(map(len, source.splitlines(keepends=True)[: line - 1]))
    start = source.index("/*@" + body + "*/", offset) + 3
    head, post = body.split("Ensure")
    edited = (
        f"{head}Ensure (({post}) && ({guard(args, False)})) || "
        f"(({guard(args, True)}) && __return == ({value})) "
    )
    return source[:start] + edited + source[start + len(body) :]


def verify(before, after, args, value):
    """Check the complete exported graph, including all branches off the point."""
    if before != {**after, "ensure": before["ensure"]}:
        raise ValueError("changed declaration outside Ensure")
    names = [*args, "__return"]
    _, old = review.exported(before["ensure"], names)
    _, new = review.exported(after["ensure"], names)
    point = z3.And([z3.Int(k) == v for k, v in args.items()])
    expected = z3.If(point, z3.Int("__return") == value, old)
    if review.solve(z3.Xor(expected, new)) != "unsat":
        raise ValueError("exported relation differs from replacement")


def audit(folder, records, active, law, mutation):
    """Replay both sides of the experiment, including passing controls."""
    path = folder / "contracts"
    proof = {}

    def expect(case, status, reason, **queries):
        r = records[case]
        if r["entry"] != "SAT" or r["status"] != status or r["reason"] != reason:
            raise ValueError(f"unexpected {folder}/{case}: {r}")
        if queries:
            proof[case] = {"entry": z3.sat, **queries}

    expect("function", "PASS", "function")
    for key in ("unique", "total"):
        part = records["function"]["checks"][key]
        if part["status"] != "PASS" or part["reason"] != key:
            raise ValueError(f"failed {key} for {folder}")
        proof[f"function/{key}"] = {"entry": z3.sat, "relation": z3.unsat}
    for key in ("all", "some"):
        r = records[key]
        if (
            r["bind"] != {"id": key, "law": {key: law}}
            or r["law_scope"] != "logical_entry"
            or exported(folder, key) != active
        ):
            raise ValueError(f"changed law or observation domain for {folder}/{key}")
    if mutation:
        expect(
            "all", "FAIL", "forbidden_observation", relation=z3.sat, violation=z3.sat
        )
        expect(
            "some",
            "FAIL",
            "required_observation_missing",
            active=z3.sat,
            relation=z3.sat,
            candidate=z3.sat,
            extensions=z3.unsat,
        )
    else:
        expect(
            "all", "PASS", "all_observations_allowed", active=z3.sat, relation=z3.unsat
        )
        expect(
            "some",
            "PASS",
            "required_observation_covered",
            active=z3.sat,
            relation=z3.unsat,
        )
    for key, files in proof.items():
        for name, expected in files.items():
            replay(path / key, name, expected)
    return sum(map(len, proof.values()))


def study(base, folder, row, record):
    scalar = review.examine(base, record, io.StringIO())
    if (
        list(map(str, scalar)) != list(row.values())
        or row["pair"] != "unsat"
        or row["empty_exit"] != "unsat"
    ):
        raise ValueError(f"invalid baseline for {base}")
    job = json.loads((base / "job.json").read_bytes())
    contract = exported(base, "unbound")
    law = observation(annotation(job)[2], contract)
    binds = [{"id": "function", "check": "function"}] + [
        {"id": k, "law": {k: law}} for k in ("all", "some")
    ]
    result = {k: row[k] for k in ("id", "source", "line", "function")}
    args, old = seed(job, folder / "seed", contract)
    # Toggling the low bit stays representable even at either endpoint.
    new = old ^ 1
    result.update(
        law=law, seed=encoded(args), original_return=old, mutant_return=new, replays=2
    )

    def run(version, trial):
        target = folder / version
        records = {r["id"]: r for r in check(trial, target)}
        active = exported(target, "function")
        result["replays"] += audit(target, records, active, law, version == "mutant")
        for key in ("function", "all", "some"):
            result[f"{version}_{key}"] = records[key]["status"]
        return active, records

    active, _ = run("original", dict(job, binds=binds))
    if active != contract:
        raise ValueError(f"changed original export for {base}")
    for version, value in (("mutant", new), ("control", old)):
        source = folder / f"{version}.c"
        source.write_text(edit(job, args, value))
        active, records = run(version, dict(job, source=str(source), binds=binds))
        verify(contract, active, args, value)
        if version == "mutant":
            bad = records["all"]["witness"]
            missing = records["some"]["witness"]
            validate_seed(active, bad)
            if (
                encoded(bad["args"]) != encoded(args)
                or encoded(missing["args"]) != encoded(args)
                or missing["initial_bytes"]
                or missing["values"]
                or bad["return_value"] != new
            ):
                raise ValueError(f"incorrect witness for {base}")
            result.update(
                all_input=encoded(bad["args"]),
                all_return=bad["return_value"],
                some_input=encoded(missing["args"]),
                exact=1,
            )
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path, help="declaration regression run")
    parser.add_argument(
        "out", type=Path, help="fresh directory for reports and edited sources"
    )
    parser.add_argument("--scalar", type=Path, default=ARCHIVE / "review/scalar.csv")
    args = parser.parse_args()
    base, out = args.base.resolve(), args.out.resolve()
    out.mkdir(parents=True)
    with (base / "contracts.csv").open() as f:
        records = {r["id"]: r for r in csv.DictReader(f)}
    with args.scalar.open() as f:
        rows = [
            study(base / r["id"], out / r["id"], r, records[r["id"]])
            for r in csv.DictReader(f)
            if r["pair"] == "unsat"
        ]
    with (out / "controls.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    for k in rows[0]:
        if k.endswith(("_function", "_all", "_some")) or k == "exact":
            print(k, Counter(r[k] for r in rows))
    print(sum(r["replays"] for r in rows), "SMT replays")


if __name__ == "__main__":
    main()
