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
    prior_run = index(here / "realizability-baseline.csv")
    joint = index(here / "realizability.csv")
    strategies = json.loads((here / "strategies.json").read_bytes())
    assert baseline.keys() == data.keys() == prior_run.keys() == joint.keys()
    remaining = {(i, s) for i, scopes in strategies.items() for s in scopes}
    entries = json.loads((here / "entries.json").read_bytes())
    pending = {(i, s) for i, scopes in entries.items() for s in scopes}
    conflicts = []
    methods = Counter()
    missing = set()
    for scope, previous, expected in [
        (
            "unbound",
            "unbound",
            {"PP": 186, "PF": 133, "FF": 13, "UP": 5, "UF": 17, "PU": 14, "UU": 30},
        ),
        ("fixed", "vary", {"PP": 239, "PF": 105, "PU": 20, "UP": 3, "UU": 31}),
    ]:
        counts = Counter()
        changes = 0
        progress, decisions = Counter(), Counter()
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
            last = prior_run[i][key]
            assert prior_run[i][start] == now
            if last != total:
                assert last == "UNKNOWN" and now == "SAT" and total in ("PASS", "FAIL")
                progress[total] += 1
            if baseline[i][key] != last:
                assert (baseline[i][key], last) == ("UNKNOWN", "PASS")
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
            if prior != last:
                assert prior == "UNKNOWN" and last == "PASS"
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
                assert r[key + "_method"] in ("empty_fiber", "capacity")
            result = joint[i]
            # Observed on this corpus. Only one implication holds in general.
            assert result[scope] == total
            method = result[scope + "_method"]
            decisions[method] += 1
            assert bool(result[scope + "_reason"]) == (total == "UNKNOWN")
            receipt = strategies.get(i, {}).get(scope)
            if receipt:
                remaining.remove((i, scope))
                assert receipt["export"] == old[i][previous + "_frontend.json_sha256"]
                if method:
                    assert receipt["proof"]["decision"] == method
                else:
                    assert (
                        receipt["conditional_conflict"]
                        == certificate["conditional_conflict"]
                    )
            assert bool(method) == (total != "UNKNOWN")
            if method:
                assert receipt and (method == "pointwise_failure") == (total == "FAIL")
            for query, status in [("unique", unique), ("total", total)]:
                assert bool(r[scope + "_" + query + "_reason"]) == (status == "UNKNOWN")
        assert progress == (
            {"PASS": 20, "FAIL": 9} if scope == "unbound" else {"PASS": 9}
        )
        assert decisions == (
            {
                "fixed_projection": 216,
                "visible_key": 96,
                "injective_view": 5,
                "identity_heap": 12,
                "symbolic_key": 3,
                "shared_route": 1,
                "pointwise_failure": 13,
                "": 52,
            }
            if scope == "unbound"
            else {"fixed_projection": 361, "visible_key": 3, "": 34}
        )
        print("Common outcomes", scope, decisions)
        assert counts == expected
        assert changes == (111 if scope == "unbound" else 32)
        assert gains == (
            {"input": 45, "total": 7, "open": 4, "receipt": 43}
            if scope == "unbound"
            else {"input": 38, "total": 5, "open": 4, "receipt": 41}
        )
        print("Entry comparison", scope, gains)
        print(scope, counts)
    assert not remaining and not pending and conflicts == [("388", "unbound")]
    assert sum(r["unbound_total_method"] == "subheap" for r in data.values()) == 21
    assert sum(len(v) for v in covers.values()) == sum(methods.values()) == 189
    assert {k: n for (scope, k), n in methods.items() if scope == "unbound"} == {
        "range": 58,
        "guard": 6,
        "recursive": 27,
        "permutation": 26,
        "write": 13,
    }
    assert Counter(
        r["unbound_total_entry"]
        for r in data.values()
        if r["unbound_total"] == "UNKNOWN"
    ) == {"SAT": 48, "UNKNOWN": 4}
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
    capacity = json.loads((here / "capacity.json").read_bytes())
    assert len(capacity) == 9
    for finding in capacity:
        i = finding["id"]
        missing.remove((i, finding["scope"]))
        assert (
            finding["scope"] == "unbound"
            and data[i]["unbound_total_method"] == "capacity"
        )
        assert finding["export"] == old[i]["unbound_frontend.json_sha256"]
        c = finding["compressed"]
        assert c["rule"] == "capacity" and c["layout"] and c["definitions"]
        w = c["input"]
        assert w["count"] > 0 and w["growth"] > 0
        assert w["initial_bytes"] <= w["capacity_bytes"] < w["exit_bytes_at_least"]
        assert (
            w["exit_bytes_at_least"] == w["initial_bytes"] + w["stride"] * w["growth"]
        )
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
        assert r["conflict_total"] == r["overlap_total"] == "PASS"
        assert r["conflict"] == "FAIL" and r["conflict_method"] == "disjoint"
        assert r["conflict_exact"] == "1" and json.loads(r["conflict_family"]) == [
            0,
            1,
            2,
        ]
        assert r["overlap"] == "PASS" and r["overlap_method"] == "intersection"
    print("Checked cardinality, common outcomes, empty fibers and paired controls.")


if __name__ == "__main__":
    check()
