"""Join two runs by declaration id and compare their per-scope verdicts."""

import argparse
import csv
from collections import Counter
from pathlib import Path

IDENTITY = ("source", "function", "spec")
SCOPES = ("unbound", "fixed")
COLUMNS = tuple(
    f"{scope}_{check}"
    for scope in SCOPES
    for check in ("total", "unique", "uniform", "function")
)


def read(path, fields):
    records = {}
    with path.open(newline="", encoding="utf-8-sig") as f:
        rows = csv.DictReader(f, strict=True)
        names = rows.fieldnames or []
        missing = {"id", *fields} - set(names)
        if missing or len(names) != len(set(names)):
            raise ValueError(f"{path} has duplicate columns or lacks {sorted(missing)}")
        for row in rows:
            key = row["id"]
            if None in row or None in row.values() or not key.strip():
                raise ValueError(f"{path} has malformed row at line {rows.line_num}")
            if key in records:
                raise ValueError(f"{path} has duplicate id {key}")
            if any(not row[k].strip() for k in fields if k != "spec"):
                raise ValueError(f"{path} has an empty required value for id {key}")
            records[key] = row
    if not records:
        raise ValueError(f"{path} has no declarations")
    return records


def align(reference, records, path):
    if reference.keys() != records.keys():
        missing = sorted(reference.keys() - records.keys())
        extra = sorted(records.keys() - reference.keys())
        raise ValueError(f"{path} has missing ids {missing} and extra ids {extra}")
    # Realizability tables normally carry only the id. Also check any
    # declaration metadata present in a richer export.
    for key, row in records.items():
        for field in IDENTITY:
            if field in row and row[field] != reference[key][field]:
                raise ValueError(f"{path} has a different {field} for id {key}")


def load(cardinality, realizability):
    fields = [k for k in COLUMNS if not k.endswith("_uniform")]
    rows = read(cardinality / "results.csv", [*IDENTITY, *fields])
    table = realizability / "realizability.csv"
    uniform = read(table, SCOPES)
    align(rows, uniform, table)
    for key, row in rows.items():
        for scope in SCOPES:
            row[f"{scope}_uniform"] = uniform[key][scope]
    return rows


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("old", type=Path, help="previous cardinality archive")
    p.add_argument("cardinality", type=Path, help="directory with new results.csv")
    p.add_argument(
        "realizability", type=Path, help="directory with new realizability.csv"
    )
    p.add_argument("output", type=Path, help="comparison CSV")
    p.add_argument(
        "--old-realizability",
        type=Path,
        help="separate previous realizability directory",
    )
    p.add_argument("--expected-count", type=int, help="required number of declarations")
    args = p.parse_args()
    old = load(args.old, args.old_realizability or args.old)
    new = load(args.cardinality, args.realizability)
    align(old, new, args.cardinality / "results.csv")
    if args.expected_count is not None and len(new) != args.expected_count:
        raise ValueError(
            f"expected {args.expected_count} declarations, found {len(new)}"
        )

    fields = ("id", *IDENTITY, *COLUMNS)
    changed = Counter()
    affected = 0
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=(*fields, "changes"), lineterminator="\n")
        writer.writeheader()
        for key, before in old.items():
            row = {k: new[key][k] for k in fields}
            diff = [k for k in COLUMNS if row[k] != before[k]]
            changed.update(diff)
            affected += bool(diff)
            row["changes"] = "|".join(f"{k}={before[k]}->{row[k]}" for k in diff)
            writer.writerow(row)
    print(
        f"{len(new)} declarations, {affected} changed, {sum(changed.values())} verdict changes"
    )
    for k in COLUMNS:
        print(k, changed[k], "changed", dict(Counter(row[k] for row in new.values())))


if __name__ == "__main__":
    main()
