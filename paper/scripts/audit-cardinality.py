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
    previous_totals = index(here / "baseline.csv")
    assert previous_totals.keys() == data.keys()
    covers = json.loads((here / "covers.json").read_bytes())
    methods = Counter()
    missing = set()
    for scope, previous, expected in [
        (
            "unbound",
            "unbound",
            {"PP": 180, "PF": 126, "FF": 4, "UP": 11, "UF": 33, "UU": 44},
        ),
        ("fixed", "vary", {"PP": 237, "PF": 105, "PU": 8, "UP": 5, "UU": 43}),
    ]:
        counts = Counter()
        changes = 0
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
            prior = previous_totals[i][scope + "_total"]
            proof = covers.get(i, {}).get(scope)
            if prior != total:
                assert prior == "UNKNOWN" and total == "PASS" and proof
                changes += 1
            assert bool(proof) == (r[scope + "_total_method"] == "synthesis")
            if proof:
                assert r[scope + "_total_entry"] == "SAT" and total == "PASS"
                assert proof["export"] == old[i][previous + "_frontend.json_sha256"]
                seen = set()
                for j, item in enumerate(proof["cover"]):
                    assert item["require_branch"] == j and item["alternatives"]
                    choices = item["alternatives"]
                    for choice in choices:
                        assert choice["ensure_branch"] >= 0
                        if "recursive" in choice:
                            seen.add("recursive")
                        elif "permutation" in choice:
                            seen.add("permutation")
                        elif "guards" in choice:
                            seen.add("guard")
                        elif "range" in choice:
                            seen.add("range")
                        else:
                            assert choice["steps"]
                            seen.add("write")
                assert len(seen) == 1
                methods[scope, seen.pop()] += 1
            if total == "FAIL":
                missing.add((i, scope))
                assert r[scope + "_total_method"] == "empty_fiber"
            for query, status in [("unique", unique), ("total", total)]:
                assert bool(r[scope + "_" + query + "_reason"]) == (status == "UNKNOWN")
        assert counts == expected
        assert changes == (104 if scope == "unbound" else 27)
        print(scope, counts)
    assert sum(r["unbound_total_method"] == "subheap" for r in data.values()) == 20
    assert sum(len(v) for v in covers.values()) == sum(methods.values()) == 146
    assert {k: n for (scope, k), n in methods.items() if scope == "unbound"} == {
        "range": 43,
        "guard": 6,
        "recursive": 24,
        "permutation": 18,
        "write": 13,
    }
    assert Counter(
        r["unbound_total_entry"]
        for r in data.values()
        if r["unbound_total"] == "UNKNOWN"
    ) == {"SAT": 39, "UNKNOWN": 49}
    print("Reconciled changes and exit covers", methods)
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
