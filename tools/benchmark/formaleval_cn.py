"""Test CN ports with shared inputs and a target-specific negative control."""

import argparse
import hashlib
import re
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.benchmark.formaleval_bind import call_body, project
from tools.benchmark.formaleval_inputs import examples
from tools.benchmark.formaleval_sources import DEFAULT_ROOT, build_index
from tools.benchmark.fulminate_replay import harness, run_one, toolchain


def negative(src, desc):
    """Require a contradiction after all existing target obligations."""
    spec = src[desc["spec_start"] : desc["spec_end"]]
    if (
        hashlib.sha256(spec.encode()).hexdigest() != desc["spec_sha256"]
        or not spec.endswith("@*/")
        or len(re.findall(r"\bensures\b", spec)) != 1
    ):
        raise ValueError("ambiguous postcondition")
    pos = desc["spec_end"] - 3
    return src[:pos] + " false; " + src[pos:]


def run_case(work, row, point, root, tools):
    d = row["cn"]
    path = root / d["path"]
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != d["sha256"]:
        raise ValueError("source mismatch")
    src = raw.decode()
    main = call_body(project(row, point), d["function"])
    folder = work / row["task"] / point["id"]
    pair = {}
    for k, unit in (("original", src), ("negative", negative(src, d))):
        pair[k] = run_one(folder / k, harness(unit, main), d["function"], tools)
    return pair


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    p.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    p.add_argument("--receipt", type=Path, required=True)
    p.add_argument("--jobs", type=int, default=3)
    a = p.parse_args()
    root = a.root.resolve()
    tools = toolchain(a.receipt)
    out = a.out.resolve()
    out.mkdir(parents=True)
    tasks = [
        (out, r, e, root, tools)
        for r in build_index(root)
        if r["cn"]
        for e in examples(root, r)
    ]
    print(len(tasks), "inputs", flush=True)
    counts = Counter()
    start = time.monotonic()
    with ThreadPoolExecutor(a.jobs) as pool:
        todo = [pool.submit(run_case, *t) for t in tasks]
        for i, item in enumerate(as_completed(todo), 1):
            report = item.result()
            counts[(report["original"]["reason"], report["negative"]["reason"])] += 1
            if i % 25 == 0:
                print(i, round(time.monotonic() - start, 2), flush=True)
    print(counts)


if __name__ == "__main__":
    main()
