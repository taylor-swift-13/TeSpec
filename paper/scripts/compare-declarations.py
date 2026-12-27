"""Join complete declaration runs by provenance, retaining per-query baselines."""

import argparse
import csv
import sys
from pathlib import Path

QUERIES = (
    "open",
    "vary",
    "unbound",
    "observed",
    "flip_return",
    "flip_cell",
    "drop_cell",
)
ABLATIONS = ("summaries", "spatial", "inductive", "relations", "ground", "order")


def rows(path):
    with path.open(newline="", encoding="utf-8") as f:
        data = list(csv.DictReader(f))
    keys = [(r["id"], r["source"], r["function"], r["spec"]) for r in data]
    if not keys or len({k[0] for k in keys}) != len(keys):
        raise ValueError(f"Empty or duplicate declarations in {path}")
    return dict(zip(keys, data, strict=True))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("previous", type=Path, help="previous contracts.csv")
    p.add_argument("runs", type=Path, nargs=3, help="three full experiment directories")
    for name in ABLATIONS:
        p.add_argument("--without-" + name, required=True, type=Path)
    args = p.parse_args()
    before = rows(args.previous)
    batches = [rows(root / "contracts.csv") for root in args.runs]
    disabled = {
        "without_" + k: rows(getattr(args, "without_" + k) / "contracts.csv")
        for k in ABLATIONS
    }
    if any(run.keys() != before.keys() for run in [*batches, *disabled.values()]):
        raise ValueError("Sources or contract selections changed")
    output = []
    for key, first in batches[0].items():
        for run in batches[1:]:
            if any(first[q + "_core"] != run[key][q + "_core"] for q in QUERIES):
                raise ValueError(f"Core eligibility changed between runs for {key}")
            if any(first[q] != run[key][q] for q in QUERIES if q != "unbound"):
                raise ValueError(f"Fixed-input verdicts differ for {key}")
        output.append(
            {
                "id": key[0],
                **{"previous_" + q: before[key][q] for q in QUERIES},
                **{
                    f"unbound_repeat_{i}": run[key]["unbound"]
                    for i, run in enumerate(batches[1:], 2)
                },
                **{name: run[key]["unbound"] for name, run in disabled.items()},
                **{
                    name + "_drop_cell": run[key]["drop_cell"]
                    for name, run in disabled.items()
                    if name != "without_summaries"
                },
                "previous_unbound_reason": before[key]["unbound_reason"],
            }
        )
    writer = csv.DictWriter(sys.stdout, fieldnames=list(output[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(output)


if __name__ == "__main__":
    main()
