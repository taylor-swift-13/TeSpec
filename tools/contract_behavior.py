"""Test external requirements and infer observable guarantees on declarations.

The three uniform probes are hypotheses. Only the independent requirements
file supplies expectations against which a mismatch can be attributed.
"""

import argparse
import csv
import json
import sys
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import z3

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.contract_regression import check
from tools.qcp_regression import sha


def probes(contract):
    yield {"id": "footprint", "law": {"all": "same_domain"}}
    yield {"id": "contents", "law": {"all": "unchanged"}}
    if contract["return_type"] != "void":
        equal = " and ".join(
            f"arg.{a['name']} == other.arg.{a['name']}" for a in contract["args"]
        )
        yield {
            "id": "arguments",
            "law": {"when": equal or "True", "all": "result == other.result"},
        }


def replay(folder, row):
    reason = row["reason"]
    if row["status"] == "UNKNOWN":
        return {}
    # A replayed transition or active input entails a nonempty Require.
    required = {}
    if row["entry"] == "UNSAT":
        required["entry"] = False
    elif reason in {
        "required_input_excluded",
        "empty_law_domain",
        "no_active_transition",
    }:
        required["active"] = False
    if reason in ("forbidden_observation", "all_observations_allowed"):
        bad = row["status"] == "FAIL"
        # SAT is witnessed by the pinned violating path. Re-searching
        # the unrestricted disjunction would discard those coordinates.
        if not bad:
            required["relation"] = False
        required["violation" if bad else "active"] = True
    if reason in (
        "required_observation_missing",
        "required_observation_covered",
        "required_input_admitted",
    ):
        required["active"] = True
    if reason == "required_observation_missing":
        required.update(candidate=True, extensions=False)
    if reason == "required_observation_covered":
        required["coverage" if (folder / "coverage.smt2").exists() else "relation"] = (
            False
        )
    if (folder / "pending.smt2").exists():
        required["pending"] = False
    result = {}
    for name, sat in required.items():
        path = folder / (name + ".smt2")
        solver = z3.Solver()
        solver.set(timeout=10000)
        solver.from_file(str(path))
        if solver.check() != (z3.sat if sat else z3.unsat):
            raise ValueError(f"law replay failed at {path}")
        result[name] = "sat" if sat else "unsat"
    return result


def one(task):
    base, dest, record, specs = task
    code = record["id"]
    source = base / code
    job = json.loads((source / "job.json").read_bytes())
    old = json.loads((source / "report.json").read_bytes())
    imported = source / "contracts/unbound/frontend.json"
    data = json.loads(imported.read_bytes())
    if sha(imported) != record["unbound_frontend.json_sha256"]:
        raise ValueError(f"stale frontend {code}")
    tests = list(probes(data["contract"]))
    categories = {b["id"]: "hypothesis" for b in tests}
    if specs:
        from spectest.contract_probes import generate

        for spec in specs:
            for b in generate(spec, data["contract"]):
                categories[b["id"]] = spec["basis"]
                tests.append(b)
    if len(categories) != len(tests):
        raise ValueError(f"duplicate observation id for {code}")
    folder = dest / code
    answers = check(dict(job, binds=tests), folder)
    report = json.loads((folder / "report.json").read_bytes())
    if any(
        report[k] != old[k] for k in ("source_sha256", "executor_sha256", "function")
    ):
        raise ValueError(f"inputs changed at {folder}")
    summary = {k: record[k] for k in ("id", "source", "function", "spec")}
    evidence = {}
    for b, answer in zip(tests, answers, strict=True):
        name = b["id"]
        sub = folder / "contracts" / name
        if answer["id"] != name or sha(sub / "frontend.json") != sha(imported):
            raise ValueError(f"unmatched query {sub}")
        item = {
            k: answer[k]
            for k in ("entry", "status", "reason", "witness", "alternative")
            if k in answer
        }
        item["replay"] = replay(sub, answer)
        item["basis"] = categories[name]
        if categories[name] == "hypothesis":
            summary[name] = answer["status"]
            summary[name + "_reason"] = (
                answer["reason"].splitlines()[0]
                if answer["status"] not in {"PASS", "FAIL"}
                else ""
            )
        else:
            item["bind"] = b
        evidence[name] = item
    summary["export"] = sha(imported)
    summary["fixed_membership"] = record["open"]
    return summary, evidence


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "base",
        type=Path,
        help="fresh contract_regression.py --declarations-only directory",
    )
    p.add_argument("out", type=Path)
    p.add_argument("--jobs", type=int, default=3)
    p.add_argument("--requirements", type=Path)
    a = p.parse_args()
    dest = a.out.resolve()
    dest.mkdir(parents=True)
    base = a.base.resolve()
    specs = {}
    if a.requirements:
        for group in json.loads(a.requirements.read_bytes()):
            if (
                group["basis"] not in ("documented", "conditional")
                or not group["source"]
            ):
                raise ValueError("each external law needs its basis and source")
            for key in group["declarations"]:
                specs.setdefault(str(key), []).append(group)
    with (base / "contracts.csv").open() as f:
        inputs = list(csv.DictReader(f))
    tasks = [(base, dest, row, specs.get(row["id"], [])) for row in inputs]
    if specs.keys() - {r["id"] for r in inputs}:
        raise ValueError("unknown declaration in requirements")
    results = []
    evidence = {}
    start = time.monotonic()
    with ProcessPoolExecutor(a.jobs) as pool:
        for row, trials in pool.map(one, tasks):
            results.append(row)
            evidence[row["id"]] = trials
    print(
        len(results), "declarations in", round(time.monotonic() - start, 2), "seconds"
    )
    with (dest / "behavior.csv").open("w", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=list(dict.fromkeys(k for r in results for k in r)),
            lineterminator="\n",
        )
        writer.writeheader()
        writer.writerows(results)
    with (dest / "evidence.jsonl").open("w", encoding="utf-8") as f:
        for code, trials in evidence.items():
            for name, item in trials.items():
                record = {"id": code, "test": name, **item}
                f.write(json.dumps(record, ensure_ascii=False, allow_nan=False) + "\n")
    for k in ("contents", "footprint", "arguments"):
        print(k, Counter(r[k] for r in results if k in r))
    print(
        "External",
        Counter(
            (t["basis"], t["reason"])
            for d in evidence.values()
            for t in d.values()
            if t["basis"] != "hypothesis"
        ),
    )
    print(
        "Replay",
        Counter(
            x
            for d in evidence.values()
            for t in d.values()
            for x in t["replay"].values()
        ),
    )


if __name__ == "__main__":
    main()
