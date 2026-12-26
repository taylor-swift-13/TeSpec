"""Read each decided SMT query back in a fresh solver and check its file hash."""

import argparse
import csv
import hashlib
import json
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import z3


def check(task):
    path, digest, expected, timeout = task
    data = path.read_bytes()
    if digest is not None and hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"incorrect digest for {path}")
    solver = z3.Solver(ctx=z3.Context())
    solver.set(timeout=timeout)
    solver.from_string(data.decode())
    result = str(solver.check())
    if result != expected:
        raise ValueError(f"{path} returned {result}, expected {expected}")
    return result


def jobs(root, timeout):
    answers = {"SAT": "sat", "UNSAT": "unsat", "ADMITTED": "sat", "REJECTED": "unsat"}
    # The prototype controls have separate reports outside the corpus table.
    for report in sorted(root.glob("*/report.json")):
        if report.parent.name.isdigit():
            continue
        for row in json.loads(report.read_bytes())["results"]:
            for name in ("entry", "relation"):
                path = report.parent / "contracts" / row["id"] / (name + ".smt2")
                yield path, None, answers[row[name]], timeout
    with (root / "contracts.csv").open(newline="") as f:
        for row in csv.DictReader(f):
            for key in row:
                if not key.endswith("_entry"):
                    continue
                query = key.removesuffix("_entry")
                for name, field in (("entry", key), ("relation", query)):
                    if row[field] not in answers:
                        continue
                    path = root / row["id"] / "contracts" / query / (name + ".smt2")
                    digest = row[query + "_" + path.name + "_sha256"]
                    yield path, digest, answers[row[field]], timeout


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--timeout-ms", type=int, default=30000)
    args = parser.parse_args()
    with ProcessPoolExecutor(args.jobs) as pool:
        counts = Counter(
            pool.map(check, jobs(args.directory, args.timeout_ms), chunksize=8)
        )
    if not counts:
        raise SystemExit("No decided queries")
    print(
        f"Replayed {sum(counts.values())} queries. SAT {counts['sat']}, UNSAT {counts['unsat']}."
    )
