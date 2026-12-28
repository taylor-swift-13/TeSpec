"""Run both cardinality checks on the jobs from contract_regression.py."""

import argparse
import csv
import json
import shutil
import sys
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import z3

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from spectest.contract_domain import transfer
from tools.contract_regression import check
from tools.contract_review import binding, difference
from tools.qcp_regression import sha


def run(task):
    base, dest, _row = task
    job = json.loads((base / "job.json").read_bytes())
    fixed = next(b for b in job["binds"] if b["id"] == "open")
    free = {"id": "unbound", "check": "function"}
    check(dict(job, binds=[free, dict(fixed, id="fixed", check="function")]), dest)


def replay(folder, name, expected):
    path = folder / (name + ".smt2")
    solver = z3.Solver(ctx=z3.Context())
    solver.set(timeout=30000)
    solver.from_file(str(path))
    if solver.check() != expected:
        raise ValueError(f"failed to replay {path}, expected {expected}")


def audit(task):
    base, dest, row = task
    job = json.loads((base / "job.json").read_bytes())
    old, new = (json.loads((d / "report.json").read_bytes()) for d in (base, dest))
    if any(new[k] != old[k] for k in ("source_sha256", "executor_sha256", "function")):
        raise ValueError(f"source or engine changed for {base}")
    out = {k: row[k] for k in ("id", "source", "function", "spec")}
    counts = Counter()
    empty = []
    for r in new["results"]:
        scope = r["id"]
        folder = dest / "contracts" / scope
        ref = "unbound" if scope == "unbound" else "vary"
        if (
            row[ref + "_frontend.json_sha256"]
            and sha(folder / "frontend.json") != row[ref + "_frontend.json_sha256"]
        ):
            raise ValueError(f"export changed for {folder}")
        out[scope + "_function"] = r["status"]
        out[scope + "_pair_replay"] = ""

        def pinned(*models, folder=folder, scope=scope):
            source = json.loads((folder / "frontend.json").read_bytes())["contract"]
            binds = [binding(w, source, representation=False) for w in models]
            return check(
                dict(job, binds=binds),
                dest / ("pinned-" + scope + "-" + str(len(binds))),
            )

        for name in ("unique", "total"):
            item = r.get("checks", {}).get(name, r)
            if name == "unique" and row[ref] != item["relation"]:
                raise ValueError(f"changed uniqueness answer for {folder}")
            key = scope + "_" + name
            out[key] = item["status"]
            out[key + "_reason"] = (
                item["reason"].splitlines()[0] if item["status"] == "UNKNOWN" else ""
            )
            block = item.get("bounds", {}).get("relation", {})
            method = block.get("decision", "")
            if name == "total":
                out[key + "_method"] = method
                out[key + "_residual"] = (
                    next(iter(block.get("unresolved", [])), "").split("\n")[0]
                    if item["status"] == "UNKNOWN"
                    else ""
                )
            d = folder / name
            if item["entry"] in {"SAT", "UNSAT"}:
                replay(d, "entry", z3.sat if item["entry"] == "SAT" else z3.unsat)
                counts["entry"] += 1
            if item["status"] not in ("PASS", "FAIL"):
                continue
            if item["entry"] != "SAT":
                raise ValueError(f"missing legal entry at {d}")
            if method == "subheap":
                source = json.loads((folder / "frontend.json").read_bytes())["contract"]
                if not block["transport"] or transfer(source) != block["transport"]:
                    raise ValueError(f"invalid resource match at {d}")
                counts["subheap"] += 1
                continue
            if method == "fixed_extension":
                replay(d, "extension", z3.sat)
                counts["extension"] += 1
                continue
            replay(d, "relation", z3.sat if item["status"] == "FAIL" else z3.unsat)
            counts["relation"] += 1
            if name != "total":
                if item["status"] == "FAIL":
                    pair = item["witness"], item["alternative"]
                    difference(*pair)
                    answers = pinned(*pair)
                    if len(answers) != 2 or any(
                        x["relation"] != "ADMITTED" for x in answers
                    ):
                        raise ValueError(f"pair replay failed for {d}")
                    out[scope + "_pair_replay"] = "2"
                    counts["outputs"] += 2
                continue
            if item["status"] == "PASS":
                if (d / "coverage.smt2").exists():
                    replay(d, "coverage", z3.unsat)
                    counts["coverage"] += 1
                continue
            evidence = dest.parent / "evidence" / row["id"] / scope
            evidence.mkdir(parents=True)
            hashes = {}
            for proof, expected in (("candidate", z3.sat), ("extensions", z3.unsat)):
                replay(d, proof, expected)
                counts[proof] += 1
                file = proof + ".smt2"
                shutil.copyfile(d / file, evidence / file)
                hashes[file] = sha(d / file)
            w = item["witness"]
            finding = {"id": row["id"], "scope": scope, "input": w, "sha256": hashes}
            (answer,) = pinned(w)
            if (answer["entry"], answer["relation"]) != ("SAT", "REJECTED"):
                raise ValueError(f"pinned declaration admitted an output for {d}")
            finding["pinned"] = answer["relation"]
            empty.append(finding)
    return out, counts, empty


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("batch", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--jobs", type=int, default=3)
    args = p.parse_args()
    base, dest = args.batch.resolve(), args.output.resolve()
    dest.mkdir(parents=True)
    with (base / "contracts.csv").open() as f:
        tasks = [(base / r["id"], dest / r["id"], r) for r in csv.DictReader(f)]
    t = time.monotonic()
    with ProcessPoolExecutor(args.jobs) as pool:
        for _ in pool.map(run, tasks):
            pass
    print(f"{len(tasks)} declarations in {time.monotonic() - t:.2f}s", flush=True)
    counts = Counter()
    rows, holes = [], []
    with ProcessPoolExecutor(args.jobs) as pool:
        for row, count, empty in pool.map(audit, tasks):
            rows.append(row)
            counts.update(count)
            holes.extend(empty)
    print("Replay", counts)
    with (dest / "results.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    (dest / "empty.json").write_text(json.dumps(holes, indent=2) + "\n")
    for key in ("unbound", "fixed"):
        print(key, Counter((x[key + "_total"], x[key + "_unique"]) for x in rows))
        print("total", Counter(x[key + "_total_method"] for x in rows))


if __name__ == "__main__":
    main()
