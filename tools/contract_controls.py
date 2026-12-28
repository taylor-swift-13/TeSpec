"""Delete one witnessed input's outcomes and compare a tautological source edit."""

import argparse
import csv
import io
import json
import sys
from collections import Counter
from importlib import import_module
from pathlib import Path

import z3

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.contract_cardinality import replay
from tools.contract_regression import check
from tools.contract_review import ARCHIVE, annotation, encoded

review = import_module("paper.scripts.review-source")


def guard(args, equal):
    op, join, empty = ("==", " && ", "0 == 0") if equal else ("!=", " || ", "0 != 0")
    return join.join(f"({k} {op} ({v}))" for k, v in sorted(args.items())) or empty


def edit(job, condition):
    line, _, body = annotation(job)
    text = Path(job["source"]).read_text()
    # Equal annotations can occur on several functions in a translation unit.
    offset = sum(map(len, text.splitlines(keepends=True)[: line - 1]))
    start = text.index("/*@" + body + "*/", offset) + len("/*@")
    head, post = body.split("Ensure")
    updated = f"{head}Ensure ({post}) && ({condition}) "
    return text[:start] + updated + text[start + len(body) :]


def exported(folder, name):
    path = folder / "contracts" / name / "frontend.json"
    return json.loads(path.read_bytes())["contract"]


def verify(before, after, args, deletion):
    """Check the entire exported relation, including all disjuncts, independently."""
    if before != {**after, "ensure": before["ensure"]}:
        raise ValueError("mutation changed more than Ensure")
    names = [*args, "__return"]
    _, old = review.exported(before["ensure"], names)
    _, new = review.exported(after["ensure"], names)
    pinned = z3.And([z3.Int(k) == v for k, v in args.items()])
    expected = z3.And(old, z3.Not(pinned)) if deletion else old
    if review.solve(z3.Xor(new, expected)) != "unsat":
        raise ValueError("exported mutation disagrees with the intended relation")


def validate_seed(contract, w):
    args = w["args"]
    if w["values"] or w["initial_bytes"] or w["final_bytes"]:
        raise ValueError("non-scalar seed")
    types = {a["name"]: a["ctype"] for a in contract["args"]}
    if types.keys() != args.keys():
        raise ValueError("incomplete seed")
    types["__return"] = contract["return_type"]
    pins = dict(args, __return=w["return_value"])
    for k, v in pins.items():
        lo, hi = (0, 2**32 - 1) if types[k] == "uint32" else (review.MIN, review.MAX)
        if type(v) is not int or not lo <= v <= hi:
            raise ValueError(f"invalid scalar value for {k}")
    _, pre = review.exported(contract["require"], list(args))
    _, post = review.exported(contract["ensure"], list(pins))
    fixed = [z3.Int(k) == v for k, v in pins.items()]
    if review.solve(z3.And(pre, post, *fixed)) != "sat":
        raise ValueError("invalid seed")


def intersection_controls(job, folder, contract, args):
    """Keep all outcomes away from one legal tuple. At that tuple each
    binding excludes just itself. A fourth candidate restores the common exit.
    """
    line, _, body = annotation(job)
    text = Path(job["source"]).read_text()
    offset = sum(map(len, text.splitlines(keepends=True)[: line - 1]))
    start = text.index("/*@" + body + "*/", offset) + 3
    prefix, rest = body.split("Require")
    pre, post = rest.split("Ensure")
    g = "hiddenChoice"
    if g in text or contract["with"]:
        raise ValueError("unexpected binder")
    x, ret = z3.Ints(g + " __return")
    names = [*args, "__return"]
    _, domain = review.exported(contract["require"], list(args))
    _, relation = review.exported(contract["ensure"], names)
    pins = z3.And([z3.Int(k) == v for k, v in args.items()])
    results = {}
    for name, n in (("conflict", 2), ("overlap", 3)):
        revised = (
            f"{prefix}With {g} Require ({pre}) && 0 <= {g} && {g} <= 2 "
            f"Ensure (({post}) && ({guard(args, False)})) || "
            f"(({guard(args, True)}) && 0 <= __return && __return <= {n} && __return != {g}) "
        )
        path = folder / (name + ".c")
        path.write_text(text[:start] + revised + text[start + len(body) :])
        target = folder / name
        [r] = check(
            dict(
                job, source=str(path), binds=[{"id": "uniform", "check": "realizable"}]
            ),
            target,
        )
        after = exported(target, "uniform")
        if (
            after["args"] != contract["args"]
            or after["return_type"] != contract["return_type"]
            or [(d["symbol"], d["type"]) for d in after["with"]] != [(g, "Z")]
        ):
            raise ValueError(f"unexpected interface at {target}")
        _, d = review.exported(after["require"], [*args, g])
        _, e = review.exported(after["ensure"], [*names, g])
        bad_pre = z3.Xor(d, z3.And(domain, x >= 0, x <= 2))
        bad_post = z3.Xor(
            e, z3.If(pins, z3.And(ret >= 0, ret <= n, ret != x), relation)
        )
        if review.solve(z3.Or(bad_pre, bad_post)) != "unsat":
            raise ValueError(f"incorrect mutation at {target}")
        results[name + "_total"] = r["pointwise"]["status"]
        results[name] = r["status"]
        proof = r.get("realizability", {})
        results[name + "_method"] = proof.get("decision", "")
        root = target / "contracts/uniform"
        if proof.get("decision") == "disjoint":
            replay(root, "candidate", z3.sat)
            replay(root, "extensions", z3.unsat)
        elif proof.get("decision") == "intersection":
            replay(root, "relation", z3.unsat)
        if name == "conflict":
            family = proof.get("family", [])
            results["conflict_family"] = encoded(sorted(w["values"][g] for w in family))
            results["conflict_exact"] = int(
                bool(family)
                and all(w["args"] == args and w["initial_bytes"] == [] for w in family)
            )
    return results


def study(base, folder, row, record):
    # Reject stale programs, changed exports and non-total baselines.
    audit = review.examine(base, record, io.StringIO())
    if list(map(str, audit)) != list(row.values()) or row["empty_exit"] != "unsat":
        raise ValueError(f"invalid scalar baseline for {base}")
    job = json.loads((base / "job.json").read_bytes())
    total = {"id": "domain", "check": "total"}
    original = folder / "original"
    seed, baseline = check(dict(job, binds=[{"id": "seed"}, total]), original)
    if seed["relation"] != "ADMITTED":
        raise ValueError(f"no feasible seed for {base}")
    contract = exported(original, "seed")
    if contract != exported(base, "unbound"):
        raise ValueError(f"changed declaration for {base}")
    w = seed["witness"]
    validate_seed(contract, w)
    args = w["args"]
    result = {k: row[k] for k in ("id", "source", "line", "function")}
    result.update(
        seed=encoded(args),
        original_return=w["return_value"],
        original=baseline["status"],
    )
    different, same = guard(args, False), guard(args, True)
    for name, condition in (
        ("delete", different),
        ("control", f"({different}) || ({same})"),
    ):
        source = folder / f"{name}.c"
        source.write_text(edit(job, condition))
        target = folder / name
        [answer] = check(dict(job, source=str(source), binds=[total]), target)
        verify(contract, exported(target, "domain"), args, name == "delete")
        result[name] = answer["status"]
        result[name + "_entry"] = answer["entry"]
        result[name + "_reason"] = answer["reason"]
        if name == "delete":
            found = (answer.get("witness") or {}).get("args")
            result.update(
                detected=encoded(found), exact=int(encoded(found) == encoded(args))
            )
    result.update(intersection_controls(job, folder, contract, args))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "base", type=Path, help="output directory of tools/contract_regression.py"
    )
    parser.add_argument(
        "out", type=Path, help="fresh directory for edited sources and reports"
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
        ]
    with (out / "controls.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    for k in (
        "original",
        "delete",
        "control",
        "exact",
        "conflict",
        "overlap",
        "conflict_exact",
    ):
        print(k, Counter(r[k] for r in rows))


if __name__ == "__main__":
    main()
