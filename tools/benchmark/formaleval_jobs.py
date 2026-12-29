"""Recheck the observation cohort through the public contract job interface."""

import argparse
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.benchmark.comparison import check, read, unique
from tools.benchmark.formaleval_qcp import proposed, qcp_job
from tools.benchmark.formaleval_results import read as load
from tools.benchmark.formaleval_sources import build_index
from tools.contract_regression import check as run_job


def work(arg):
    job, out = arg
    return run_job(job, out)


def bindings(points, cohort, *, alternate=False):
    mapping = {}
    for point in points:
        if "bind" not in point:
            continue
        key = point["id"]
        if not alternate:
            mapping[key] = point["bind"] | {"law": {"entry": True}}
        if (key, "ensure") in cohort:
            name = key + "_answer"
            v = point["expected"]
            if alternate:
                # A different candidate probes exclusion, not necessarily a defect.
                v = int(not v) if isinstance(v, bool) else v + 1
            mapping[name] = point["bind"] | {
                "id": name,
                "outcome": {"return": int(v)},
            }
    return list(mapping.values())


def timed_out(folder):
    return any(
        r.get("ground_attempt") in {"TimeoutExpired", "TimeoutError"}
        for r in load(folder / "report.json")["results"]
    )


def retry(batch):
    for job in sorted((batch / "public").glob("*/job.json")):
        if timed_out(job.parent):
            results = run_job(load(job), batch / "serial" / job.parent.name)
            print(job.parent.name, Counter(r["status"] for r in results), flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("batch", type=Path)
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--binary", type=Path, required=True)
    p.add_argument("--runtime", type=Path, required=True)
    p.add_argument("--jobs", type=int, default=2)
    p.add_argument("--alternate", action="store_true")
    a = p.parse_args()
    folder = a.batch / "alternate" if a.alternate else a.batch
    base = a.batch / "qcp"
    cohort = read(a.batch / "finite/queries.jsonl")
    tasks = []
    for row in build_index(a.root):
        k = row["task"]
        contract = load(base / k / "source/contracts/unbound/frontend.json")["contract"]
        points = proposed(a.root, row, contract)
        queries = unique([r for r in cohort if r["task"] == k], "id", "side")
        if a.alternate:
            queries = {key: r for key, r in queries.items() if key[1] == "ensure"}
        requests = bindings(points, queries, alternate=a.alternate)
        check(len(requests) == len(queries), k)
        if requests:
            job = qcp_job(a.root, row, a.binary, a.runtime)
            job.update(query="contract", binds=requests)
            tasks.append((job, folder / "public" / k))
    counts = Counter()
    with ProcessPoolExecutor(a.jobs) as pool:
        for results in pool.map(work, tasks):
            for r in results:
                counts["require" if "law" in r else "ensure", r["status"]] += 1
    print(counts)
    retry(folder)


if __name__ == "__main__":
    main()
