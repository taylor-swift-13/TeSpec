"""Observe the same impossible postcondition on all aligned CN and QCP targets."""

import argparse
import json
import re
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from spectest import core
from tools.benchmark.formaleval_qcp import save, test
from tools.benchmark.formaleval_sources import DEFAULT_ROOT, build_index
from tools.qcp_regression import sha


def negative(text, q):
    spec = text[q["spec_start"] : q["spec_end"]]
    marker = list(re.finditer(r"\bEnsure\b", spec))
    if len(marker) != 1 or not spec.endswith("*/"):
        raise ValueError("ambiguous Ensure")
    left = q["spec_start"] + marker[0].end()
    right = q["spec_end"] - 2
    return text[:left] + " 0 == 1 && (" + text[left:right] + ") " + text[right:]


def tasks(root, original, out, binary, runtime, resume=False):
    for row in build_index(root):
        if not row["cn"]:
            continue
        k = row["task"]
        rec = json.loads((original / k / "plan.json").read_bytes())
        points = rec["points"]
        q = row["qcp"]
        path = root / q["path"]
        if sha(path) != q["sha256"] or rec["source"] != q["sha256"]:
            raise ValueError(k)
        target = out / k
        target.mkdir(exist_ok=resume)
        # Give both declarations access to precisely the original local imports.
        for f in path.parent.iterdir():
            if f.suffix in {".v", ".h", ".strategies"}:
                link = target / f.name
                if resume and link.is_symlink():
                    if link.resolve() != f.resolve():
                        raise ValueError("changed import")
                else:
                    link.symlink_to(f)
        source = target / path.name
        text = negative(path.read_bytes().decode(), q)
        if resume and source.exists():
            if source.read_bytes() != text.encode():
                raise ValueError("changed control")
        else:
            source.write_text(text)
        copy = row | {"qcp": q | {"path": str(source), "sha256": sha(source)}}
        record = rec | {"points": points, "source": sha(source)}
        plan = target / "plan.json"
        if resume and plan.exists():
            if json.loads(plan.read_bytes()) != record:
                raise ValueError("changed binding")
        else:
            save(plan, record)
        for mode in ("inline", "modular"):
            if resume and (target / mode / "actual.json").exists():
                continue
            yield root, out, copy, binary, runtime, record, mode


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for d in ("original", "out"):
        p.add_argument(d, type=Path)
    p.add_argument("--binary", type=Path, default=core.bundled_qcp_binary())
    p.add_argument("--runtime", type=Path, default=core.bundled_qcip_root())
    p.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    p.add_argument("--jobs", type=int, default=2)
    p.add_argument(
        "--modes",
        nargs="+",
        choices=("inline", "modular"),
        default=["inline", "modular"],
    )
    p.add_argument("--resume", action="store_true")
    a = p.parse_args()
    a.out.mkdir(parents=True, exist_ok=a.resume)
    jobs = [
        t
        for t in tasks(
            a.root.resolve(),
            a.original,
            a.out.resolve(),
            a.binary.resolve(),
            a.runtime.resolve(),
            a.resume,
        )
        if t[-1] in a.modes
    ]
    print(len(jobs), "jobs", flush=True)
    counts = Counter()
    with ProcessPoolExecutor(a.jobs) as pool:
        todo = {pool.submit(test, t): t[-1] for t in jobs}
        for i, f in enumerate(as_completed(todo), 1):
            for item in f.result().values():
                counts[
                    todo[f], item["status"], item.get("phases", {}).get("postcondition")
                ] += 1
            if i % 10 == 0:
                print(i, counts, flush=True)
    print(counts)


if __name__ == "__main__":
    main()
