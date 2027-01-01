"""Recompute probe counts and timing sums from the published discovery replay.

This offline audit needs only Python 3.10+ and the two prior evidence tables.
It checks the workload, source fingerprints, round order and all counters.
Fresh observations require compiler_lookup.py and the original archive.
"""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
import math
from pathlib import Path


REQUESTS = "576ba3cecfc8b47f1c67904da0abb821053f8fe65b15eadc07d2d46479fbbcb7"
COST = "06128bb4cb35241b85e5eeeed760442b6b5df61968a7cb4c46e80fb1f15797e0"
BASELINE = "7bf9a49436c89014279c35ce339c1db9d7c3c722"
SOURCES = {
    "A": {
        "paired_entry.py": "0790a7e60d2bc9e7ffcc51dcf8c91b4a2d7d31a7d8a7351d77b548e3ff1ff6f6",
        "auto_original_arm.py": "ba95cad190488d32ba263df25c2a9523542f4507890294663939a96d86cf12c6",
    },
    "B": {
        "paired_entry.py": "1939c7a9faee64691e942154cc6cc0ef9a452aec9156e53094049aeba5a6256a",
        "auto_original_arm.py": "3651b4d9ea63fe653f1ef40cd75a68c1f8a6a8d66a398f6ced85546c4d4eb9fa",
    },
}
FIELDS = ("requests", "opam", "version", "hashes", "wall", "cpu")


def check(valid, context):
    if not valid:
        raise ValueError(context)


def read(path, pin):
    data = path.read_bytes()
    check(sha256(data).hexdigest() == pin, path.name)
    return json.loads(data)


def audit(data, evidence):
    check(data["schema"] == "tespec-compiler-lookup/v1", "schema")
    check(data["source"] == SOURCES and data["baseline"] == BASELINE, "source")
    archive = read(evidence / "conditions-requests.json", REQUESTS)
    control = read(evidence / "conditions-cost.json", COST)
    rs = archive["receipts"]
    jobs = Counter(r["task"] for r in rs)
    both = set.intersection(*(
        {r["task"] for r in rs if r["arm"] == arm} for arm in ("inline", "modular")
    ))
    subsets = {"all": set(jobs), "both": both, "cost": set(control["tasks"])}
    check({r["compiler"] for r in rs} == {control["compiler"]["sha256"]}, "compiler")
    check(data["cohort"] == dict(
        jobs=len(jobs), requests=len(rs), kinds=dict(Counter(r["kind"] for r in rs)),
        inputs=len({(r["id"], r["task"]) for r in rs}), archive=archive["manifest_sha256"],
        compiler=control["compiler"], requests_sha256=REQUESTS, cost_sha256=COST,
    ), "cohort")
    tasks = sorted(jobs, key=lambda task: sha256(task.encode()).digest())
    rounds = (("inline", tasks, "AB"), ("modular", tasks[::-1], "BA"))
    expected = ((name, task, v) for name, order, versions in rounds for task in order for v in versions)
    totals = defaultdict(Counter)
    for row, (arm, task, v) in zip(data["trials"], expected, strict=True):
        check((row["first"], row["task"], row["version_id"]) == (arm, task, v), "trial order")
        n = jobs[task]
        check(all(type(row[field]) is int for field in FIELDS[:4]), "invalid counts")
        check(row["requests"] == row["hashes"] == n, "request fidelity")
        check(row["opam"] == row["version"] == (n if v == "A" else 1), "probe count")
        check(all(type(row[f]) in (int, float) and math.isfinite(row[f]) and row[f] > 0
                  for f in ("wall", "cpu")), "timing")
        for region, subset in subsets.items():
            if task in subset:
                cell = totals[f"{region}-{arm}-{v}"]
                cell["jobs"] += 1
                cell.update({f: row[f] for f in FIELDS})
    for cell in totals.values():
        for field in ("wall", "cpu"):
            cell[field] = round(cell[field], 6)
    check(data["summary"] == dict(totals), "trial sums")
    return totals


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[2])
    args = parser.parse_args()
    totals = audit(json.loads(args.file.read_bytes()), args.repo / "paper/evidence")
    print("cohort order jobs requests hashes opam version wall_s cpu_s")
    for key, cell in sorted(totals.items()):
        print(key.replace("-", " ", 1), *(cell[k] for k in
              ("jobs", "requests", "hashes", "opam", "version", "wall", "cpu")))


if __name__ == "__main__":
    main()
