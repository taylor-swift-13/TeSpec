"""Check documented examples on original declarations with fully fixed heaps."""

import argparse
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.contract_regression import check

# The contiguous layout explicitly refers to the pointer version of the task.
GRIDS = [
    ([[0, 0, 1, 0], [0, 1, 0, 0], [1, 1, 1, 1]], 1, 6),
    ([[0, 0, 1, 1], [0, 0, 0, 0], [1, 1, 1, 1], [0, 1, 1, 1]], 2, 5),
    ([[0, 0, 0], [0, 0, 0]], 5, 0),
]
KEYS = [
    ([], 0),
    (["a", "b"], 1),
    (["a", "A", "B"], 0),
    (["a", "8", "a"], 0),
    (["Name", "Age", "City"], 0),
    (["STATE", "ZIP"], 1),
]


def examples(kind):
    if kind == "keys":
        for ks, v in KEYS:
            yield (
                {"keys": 4096, "dict_size": len(ks)},
                [[*k.encode("ascii"), 0] for k in ks],
                v,
            )
    else:
        for rows, k, v in GRIDS:
            yield (
                {
                    "grid": 4096,
                    "grid_rows": len(rows),
                    "grid_cols": len(rows[0]),
                    "capacity": k,
                },
                rows,
                v,
            )


def propose(kind):
    char = kind == "keys"
    size = 1 if char else 4
    for j, (args, rows, good) in enumerate(examples(kind)):
        mem = []
        for i, row in enumerate(rows):
            addr = 4096 + i * len(row) * size
            if kind != "flat":
                addr = 8192 + 256 * i
                mem.append({"address": 4096 + 4 * i, "type": "void*", "value": addr})
            mem.extend(
                {
                    "address": addr + size * k,
                    "type": "char" if char else "int",
                    "value": v,
                }
                for k, v in enumerate(row)
            )
        for label, val in (("expected", good), ("contradiction", good ^ 1)):
            yield {
                "id": f"case{j}_{label}",
                "args": args,
                "values": {"rows": rows},
                "memory": mem,
                "outcome": {"return": val, "memory": mem},
            }

        different = mem[1:] if mem else [{"address": 4096, "type": "int", "value": 0}]
        yield {
            "id": f"case{j}_footprint",
            "args": args,
            "values": {"rows": rows},
            "memory": mem,
            "outcome": {"return": good, "memory": different},
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    records = []
    for kind, ids in [
        ("keys", ("0", "664")),
        ("flat", ("1", "665")),
        ("pointers", ("2", "666")),
    ]:
        for i in ids:
            job = json.loads((args.base / i / "job.json").read_bytes())
            binds = list(propose(kind))
            results = check(dict(job, binds=binds), args.out / i)
            for b, r in zip(binds, results, strict=True):
                records.append(
                    [
                        i,
                        kind,
                        b["id"],
                        b["outcome"]["return"],
                        r["entry"],
                        r["relation"],
                    ]
                )
                expected = "REJECTED" if b["id"].endswith("_footprint") else "ADMITTED"
                if (
                    r["id"] != b["id"]
                    or r["entry"] != "SAT"
                    or r["relation"] != expected
                ):
                    raise ValueError((records[-1], r["reason"]))
    with (args.out / "examples.csv").open("w") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["id", "layout", "proposal", "return", "entry", "relation"])
        w.writerows(records)
    print(
        len(records), "proposals", sum(r[-1] == "ADMITTED" for r in records), "admitted"
    )


if __name__ == "__main__":
    main()
