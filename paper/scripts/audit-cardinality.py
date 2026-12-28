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
    baseline = index(here / "entry-baseline.csv")
    assert baseline.keys() == data.keys()
    entries = json.loads((here / "entries.json").read_bytes())
    pending = {(i, s) for i, scopes in entries.items() for s in scopes}
    conflicts = []
    methods = Counter()
    missing = set()
    for scope, previous, expected in [
        (
            "unbound",
            "unbound",
            {"PP": 180, "PF": 126, "FF": 4, "UP": 11, "UF": 33, "PU": 7, "UU": 37},
        ),
        ("fixed", "vary", {"PP": 237, "PF": 105, "PU": 13, "UP": 5, "UU": 38}),
    ]:
        counts = Counter()
        changes = 0
        gains = Counter()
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
            key = scope + "_total"
            start = key + "_entry"
            was, now = baseline[i][start], r[start]
            assert was == now or (was, now) == ("UNKNOWN", "SAT")
            if was != now:
                gains["input"] += 1
            if baseline[i][key] != total:
                assert (baseline[i][key], total) == ("UNKNOWN", "PASS")
                assert was != now
                gains["total"] += 1
            if now != "SAT":
                assert total == "UNKNOWN"
                gains["open"] += 1
            certificate = entries.get(i, {}).get(scope)
            if certificate:
                pending.remove((i, scope))
                assert now == "SAT" and (was == "UNKNOWN" or unique == "UNKNOWN")
                assert (
                    certificate["export"] == old[i][previous + "_frontend.json_sha256"]
                )
                payload = certificate["proof"]
                assert payload["steps"] and payload["witness"]["require_branch"] >= 0
                assert all(type(n) is int for n in payload["coordinates"].values())
                gains["receipt"] += 1
                if conflict := certificate.get("conditional_conflict"):
                    w = payload["witness"]
                    assert w["values"][conflict["ghost"]] == conflict["first"]
                    assert conflict["first"] != conflict["second"]
                    assert conflict["address"] in w["args"].values()
                    assert conflict["premise"]
                    conflicts.append((i, scope))
            prior = previous_totals[i][scope + "_total"]
            proof = covers.get(i, {}).get(scope)
            if prior != total:
                assert prior == "UNKNOWN" and total == "PASS"
                assert proof or r[key + "_method"] == "subheap"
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
        assert changes == (111 if scope == "unbound" else 32)
        assert gains == (
            {"input": 45, "total": 7, "open": 4, "receipt": 43}
            if scope == "unbound"
            else {"input": 38, "total": 5, "open": 4, "receipt": 41}
        )
        print("Entry comparison", scope, gains)
        print(scope, counts)
    assert not pending and conflicts == [("388", "unbound")]
    assert sum(r["unbound_total_method"] == "subheap" for r in data.values()) == 21
    assert sum(len(v) for v in covers.values()) == sum(methods.values()) == 156
    assert {k: n for (scope, k), n in methods.items() if scope == "unbound"} == {
        "range": 49,
        "guard": 6,
        "recursive": 24,
        "permutation": 18,
        "write": 13,
    }
    assert Counter(
        r["unbound_total_entry"]
        for r in data.values()
        if r["unbound_total"] == "UNKNOWN"
    ) == {"SAT": 77, "UNKNOWN": 4}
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
