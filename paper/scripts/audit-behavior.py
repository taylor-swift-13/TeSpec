"""Cross-check the reported event tests, controls and per-declaration verdicts."""

import argparse
import csv
import hashlib
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import z3

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from spectest.contract_probes import generate
from tools.compare_contract_runs import COLUMNS, IDENTITY, load

CORPUS = ROOT / "regression/qcp-398"
D = CORPUS / "behavior"


def rows(path):
    with path.open() as f:
        data = list(csv.DictReader(f))
    idx = {r["id"]: r for r in data}
    assert len(idx) == len(data)
    return idx


def encoded(x):
    # The observation relation distinguishes the signs of zero.
    return json.dumps(x, sort_keys=True, allow_nan=False)


def check_controls(original):
    unique = {
        k for k, v in rows(CORPUS / "review/scalar.csv").items() if v["pair"] == "unsat"
    }
    tests = rows(D / "controls.csv")
    assert tests.keys() == unique and len(unique) == 26
    assert len({r["law"] for r in tests.values()}) == 9
    for k, r in tests.items():
        assert all(r[key] == original[k][key] for key in ("source", "function"))
        assert r["exact"] == "1" and r["seed"] == r["all_input"] == r["some_input"]
        assert int(r["mutant_return"]) == (int(r["original_return"]) ^ 1)
        assert r["mutant_return"] == r["all_return"]
        assert r["replays"] == "34"
        for version in ("original", "mutant", "control"):
            assert r[version + "_function"] == "PASS"
            for query in ("all", "some"):
                assert r[version + "_" + query] == (
                    "FAIL" if version == "mutant" else "PASS"
                )


def check_probe(test):
    if test["status"] != "FAIL":
        return
    assert test["replay"]["violation"] == "sat"
    w = test["witness"]
    if test["test"] == "arguments":
        a = test["alternative"]
        assert encoded(w["args"]) == encoded(a["args"])
        assert encoded(w["return_value"]) != encoded(a["return_value"])
    else:
        pre, post = dict(w["initial_bytes"]), dict(w["final_bytes"])
        assert pre != post
        if test["test"] == "footprint":
            assert pre.keys() != post.keys()


def check_families(base, cases, reports):
    seen = set()
    specs = json.loads((D / "requirements.json").read_bytes())
    for spec in specs:
        for idx in map(str, spec["declarations"]):
            if "frontier" in spec and not base and idx != "598":
                continue
            data = {}
            if "frontier" in spec:
                path = (
                    base / idx / "contracts/unbound/frontend.json"
                    if base
                    else D / "cutoff/frontend.json"
                )
                raw = path.read_bytes()
                assert hashlib.sha256(raw).hexdigest() == reports[idx]["export"]
                data = json.loads(raw)["contract"]
            for b in generate(spec, data):
                key = (idx, b["id"])
                assert cases[key]["bind"] == b and cases[key]["basis"] == spec["basis"]
                assert key not in seen
                seen.add(key)
    if base:
        assert seen == cases.keys()
    documented = [t for t in cases.values() if t["basis"] == "documented"]
    assert len({t["id"] for t in documented}) == 9
    assert Counter(t["reason"] for t in documented) == {
        "required_input_admitted": 45,
        "required_input_excluded": 1,
        "forbidden_observation": 24,
        "all_observations_allowed": 21,
        "required_observation_covered": 45,
        "unsatisfiable_require": 2,
    }
    for t in documented:
        if t["reason"] == "forbidden_observation":
            assert t["witness"]["return_value"] != int(
                t["bind"]["law"]["all"].split("==")[1]
            )
    entries = {
        sum(t["bind"]["values"]["l"]): t
        for t in documented
        if t["id"] == "598" and t["test"].endswith("_entry")
    }
    for value, name, expect in [(10, "accepted", z3.sat), (11, "excluded", z3.unsat)]:
        t = entries[999999990 + value]
        assert t["bind"]["values"]["l"] == [99999999] * 10 + [value]
        assert t["bind"]["args"] == {"m": 1, "n": 11, "arr": 4096}
        assert t["entry"] == str(expect).upper()
        solver = z3.Solver()
        solver.from_file(str(D / "cutoff" / (name + ".smt2")))
        assert solver.check() == expect
    assert Counter(
        t["id"]
        for t in cases.values()
        if t["basis"] == "conditional" and t["status"] == "FAIL"
    ) == {"578": 4, "591": 4, "580": 1}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--base", type=Path, help="regenerate all families from a declaration batch"
    )
    base = p.parse_args().base
    old = load(CORPUS / "cardinality", CORPUS / "cardinality")
    comparison = rows(D / "comparison.csv")
    archive = rows(CORPUS / "contracts.csv")
    reports = rows(D / "behavior.csv")
    assert (
        len(old) == 398
        and old.keys() == comparison.keys() == reports.keys() == archive.keys()
    )
    for k, r in reports.items():
        assert r["export"] == archive[k]["unbound_frontend.json_sha256"]
        assert all(comparison[k][key] == old[k][key] for key in (*IDENTITY, *COLUMNS))
        assert all(r[key] == old[k][key] for key in IDENTITY)
        assert not comparison[k]["changes"]
    assert {
        k for k, r in reports.items() if r["fixed_membership"] != archive[k]["open"]
    } == {"578", "583"}
    assert sum(r["fixed_membership"] == "ADMITTED" for r in reports.values()) == 327
    check_controls(old)
    counts = defaultdict(Counter)
    failed = set()
    cases = {}
    queries = Counter()
    seen = set()
    for line in (D / "evidence.jsonl").read_text().splitlines():
        t = json.loads(line)
        k, name = t["id"], t["test"]
        assert k in reports and (k, name) not in seen
        seen.add((k, name))
        queries.update(t["replay"].values())
        assert bool(t["replay"]) == (t["status"] != "UNKNOWN")
        if t["basis"] != "hypothesis":
            cases[k, name] = t
            continue
        check_probe(t)
        assert reports[k][name] == t["status"]
        counts[name][t["status"]] += 1
        if t["status"] == "FAIL" and old[k]["unbound_function"] == "PASS":
            failed.add(k)
    assert counts == {
        "footprint": {"PASS": 177, "FAIL": 66, "UNKNOWN": 155},
        "contents": {"PASS": 154, "FAIL": 118, "UNKNOWN": 126},
        "arguments": {"PASS": 70, "FAIL": 118, "UNKNOWN": 103},
    }
    assert len(failed) == 56 and queries == {"sat": 858, "unsat": 495}
    assert len(cases) == 174
    check_families(base, cases, reports)
    print(
        "398 declarations, 1087 hypotheses, 174 external queries, 26 matched controls"
    )


if __name__ == "__main__":
    main()
