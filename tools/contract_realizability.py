"""Run common-outcome checks, reconcile totality and replay visible keys."""

import argparse
import csv
import json
import sys
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import z3

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from spectest import core
from spectest.contract_extended_cover import observable
from spectest.contract_image import derive
from spectest.contract_observable import determine
from spectest.contract_parametric_rethread import rethread
from tools.contract_cardinality import context, replay
from tools.contract_regression import check
from tools.qcp_regression import sha


def run(task):
    src, _, dest, _ = task
    job = json.loads((src / "job.json").read_bytes())
    fixed = next(b for b in job["binds"] if b["id"] == "open")
    binds = [
        {"id": "unbound", "check": "realizable"},
        dict(fixed, id="fixed", check="realizable"),
    ]
    check(dict(job, binds=binds), dest)


def audit(task):
    src, reference, dest, old = task
    job = json.loads((dest / "job.json").read_bytes())
    report = json.loads((dest / "report.json").read_bytes())
    previous = json.loads((reference / "report.json").read_bytes())
    if any(
        report[k] != previous[k]
        for k in ("source_sha256", "executor_sha256", "function")
    ):
        raise ValueError(f"changed inputs at {dest}")
    row = {"id": old["id"]}
    receipts = {}
    cases = core._job_bind_cases(
        dict(
            job,
            binds=[{k: v for k, v in b.items() if k != "check"} for b in job["binds"]],
        )
    )
    for case, r in zip(cases, report["results"], strict=True):
        name = r["id"]
        folder = dest / "contracts" / name
        export = sha(folder / "frontend.json")
        if export != sha(reference / "contracts" / name / "frontend.json"):
            raise ValueError(f"changed export at {folder}")
        total = r["pointwise"]
        if (
            total["status"] != old[name + "_total"]
            or total["entry"] != old[name + "_total_entry"]
        ):
            raise ValueError(f"changed pointwise result at {folder}")
        proof = r.get("realizability")
        decision = proof["decision"] if proof else ""
        status = r["status"]
        row[name] = status
        row[name + "_method"] = decision
        row[name + "_reason"] = (
            r["reason"].splitlines()[0] if status == "UNKNOWN" else ""
        )
        if not proof:
            if status != "UNKNOWN" or total["status"] == "FAIL":
                raise ValueError(f"unreported result at {folder}")
            if "conditional_conflict" in r:
                receipts[name] = {
                    "export": export,
                    "conditional_conflict": r["conditional_conflict"],
                }
            continue
        fail = decision in ("pointwise_failure", "disjoint")
        if status != ("FAIL" if fail else "PASS") or total["entry"] != "SAT":
            raise ValueError(f"inconsistent status at {folder}")
        if decision == "pointwise_failure":
            if total["status"] != "FAIL":
                raise ValueError(f"missing failure at {folder}")
        elif decision in ("intersection", "disjoint"):
            replay(folder, "relation", z3.sat if fail else z3.unsat)
            if fail:
                replay(folder, "candidate", z3.sat)
                replay(folder, "extensions", z3.unsat)
            elif (folder / "coverage.smt2").exists():
                replay(folder, "coverage", z3.unsat)
        elif total["status"] != "PASS":
            raise ValueError(f"unproved pointwise premise at {folder}")
        elif decision == "symbolic_key":
            replay(folder, "key", z3.unsat)
        else:
            with context(src, job, folder) as (c, rules):
                if decision == "uniform_image":
                    fresh = {"decision": decision, "image": derive(c, rules)}
                elif decision == "shared_route":
                    fresh = {"decision": decision, "cover": rethread(c, rules)}
                else:
                    fresh = determine(c, case, rules) or observable(c, rules)
                if json.loads(json.dumps(fresh)) != proof:
                    raise ValueError(f"stale dependency at {folder}")
        receipts[name] = {"export": export, "proof": proof}
    return row, receipts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("batch", "cardinality", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--jobs", type=int, default=3)
    args = parser.parse_args()
    src, ref, dest = (p.resolve() for p in (args.batch, args.cardinality, args.output))
    dest.mkdir(parents=True)
    with (ref / "results.csv").open() as f:
        tasks = [
            (src / r["id"], ref / r["id"], dest / r["id"], r) for r in csv.DictReader(f)
        ]
    start = time.monotonic()
    with ProcessPoolExecutor(args.jobs) as pool:
        list(pool.map(run, tasks))
    print(f"{len(tasks)} declarations in {time.monotonic() - start:.2f}s", flush=True)
    rows, archive = [], {}
    with ProcessPoolExecutor(args.jobs) as pool:
        for row, receipts in pool.map(audit, tasks):
            rows.append(row)
            if receipts:
                archive[row["id"]] = receipts
    with (dest / "realizability.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    (dest / "strategies.json").write_text(
        json.dumps(archive, sort_keys=True, indent=2) + "\n"
    )
    for scope in ("unbound", "fixed"):
        print(
            scope,
            Counter(r[scope] for r in rows),
            Counter(r[scope + "_method"] for r in rows),
        )


if __name__ == "__main__":
    main()
