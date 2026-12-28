"""Recompute the paper's joint counts and recheck the archived empty fibers."""

import csv
import hashlib
import json
from collections import Counter
from pathlib import Path

import z3

base = Path(__file__).resolve().parents[2] / "regression/qcp-398"
here = base / "cardinality"


def index(path):
    with path.open() as f:
        rows = list(csv.DictReader(f))
    records = {r["id"]: r for r in rows}
    assert len(records) == len(rows)
    return records


def check():
    old = index(base / "contracts.csv")
    data = index(here / "results.csv")
    assert old.keys() == data.keys() and len(data) == 398
    missing = set()
    for scope, previous, expected in [
        (
            "unbound",
            "unbound",
            {"PP": 115, "PF": 87, "FF": 4, "UP": 76, "UF": 72, "UU": 44},
        ),
        ("fixed", "vary", {"PP": 212, "PF": 103, "PU": 8, "UP": 30, "UF": 2, "UU": 43}),
    ]:
        counts = Counter()
        for i, r in data.items():
            assert all(r[k] == old[i][k] for k in ("function", "spec", "source"))
            total, unique, combined = [
                r[scope + "_" + q] for q in ("total", "unique", "function")
            ]
            assert (
                unique
                == {"ADMITTED": "FAIL", "REJECTED": "PASS", "UNKNOWN": "UNKNOWN"}[
                    old[i][previous]
                ]
            )
            assert combined == next(
                s for s in ("FAIL", "UNKNOWN", "PASS") if s in (total, unique)
            )
            assert total in {"PASS", "FAIL", "UNKNOWN"}
            counts[total[0] + unique[0]] += 1
            assert r[scope + "_pair_replay"] == ("2" if unique == "FAIL" else "")
            if total == "FAIL":
                missing.add((i, scope))
                assert r[scope + "_total_method"] == "empty_fiber"
            for query, status in [("unique", unique), ("total", total)]:
                assert bool(r[scope + "_" + query + "_reason"]) == (status == "UNKNOWN")
        assert counts == expected
        print(scope, counts)
    assert sum(r["unbound_total_method"] == "subheap" for r in data.values()) == 20
    for finding in json.loads((here / "empty.json").read_bytes()):
        i, scope = finding["id"], finding["scope"]
        missing.remove((i, scope))
        assert finding["pinned"] == "REJECTED"
        for name, expected in [
            ("candidate.smt2", z3.sat),
            ("extensions.smt2", z3.unsat),
        ]:
            raw = (here / "evidence" / i / scope / name).read_bytes()
            assert hashlib.sha256(raw).hexdigest() == finding["sha256"][name]
            solver = z3.Solver(ctx=z3.Context())
            solver.from_string(raw.decode())
            assert solver.check() == expected
    assert not missing
    source = index(base / "review/scalar.csv")
    controls = index(here / "controls.csv")
    assert controls.keys() == source.keys() and len(controls) == 39
    for i, r in controls.items():
        assert all(r[k] == source[i][k] for k in ("source", "line", "function"))
        assert r["original"] == r["control"] == "PASS"
        assert r["control_entry"] == r["delete_entry"] == "SAT"
        assert r["delete"] == "FAIL" and r["delete_reason"] == "empty_fiber"
        assert r["exact"] == "1" and json.loads(r["detected"]) == json.loads(r["seed"])
    print("Checked both cardinality queries, all empty fibers and paired controls.")


if __name__ == "__main__":
    check()
