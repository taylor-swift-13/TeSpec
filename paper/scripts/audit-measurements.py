"""Recompute declaration, paired, and fixed-input counts from individual records."""

import csv
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
QCP = ROOT / "regression/qcp-398"
CN = ROOT / "benchmark/cn-qcp"
MODES = ("inline", "modular")


def rows(path):
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def index(data, *keys):
    table = {tuple(r[k] for k in keys): r for r in data}
    assert len(table) == len(data)
    return table


def declarations(body):
    data = rows(QCP / "contracts.csv")
    assert index(data, "id").keys() == body.keys()
    observations = json.loads((QCP / "observations.json").read_bytes())
    assert set(observations) == {r["id"] for r in data if r["observed"]}
    assert Counter((r["observed"], body[r["id"],]["inline"]) for r in data) == {
        ("ADMITTED", "PASS"): 200,
        ("REJECTED", "FAIL"): 6,
        ("UNKNOWN", "PASS"): 188,
        ("", "UNKNOWN"): 4,
    }
    assert Counter(r["open"] for r in data) == {"ADMITTED": 206, "UNKNOWN": 192}
    pairs = json.loads((QCP / "variations.json").read_bytes())
    for field, yes, no, zeros in (("vary", 44, 162, 2), ("unbound", 66, 96, 35)):
        assert Counter(r[field] for r in data) == {
            "ADMITTED": yes,
            "REJECTED": no,
            "UNKNOWN": 398 - yes - no,
        }
        assert set(pairs[field]) == {r["id"] for r in data if r[field] == "ADMITTED"}
        zero_pairs = 0
        for a, b in pairs[field].values():
            for k in ("args", "values", "initial_bytes", "require_branch"):
                assert json.dumps(a[k]) == json.dumps(b[k])
            if a["final_bytes"] == b["final_bytes"]:
                x, y = a["return_value"], b["return_value"]
                assert json.dumps(x) != json.dumps(y)
                zero_pairs += x == y == 0
        assert zero_pairs == zeros
    changed = set()
    for field, yes, no in (
        ("flip_return", 9, 82),
        ("flip_cell", 9, 51),
        ("drop_cell", 0, 60),
    ):
        sample = [r for r in data if r["observed"] == "ADMITTED" and r[field]]
        assert Counter(r[field] for r in sample) == Counter(ADMITTED=yes, REJECTED=no)
        changed.update(r["id"] for r in sample if r[field] == "ADMITTED")
    assert len(changed) == 16 and changed <= pairs["vary"].keys()


def projection(body):
    data = index(rows(QCP / "projection.csv"), "id", "mode")
    assert len(data) == 796
    for m, decisions, expected in (
        ("inline", (388, 6, 4), (248, 249, 259, 19)),
        ("modular", (330, 5, 63), (158, 193, 203, 18)),
    ):
        statuses = Counter(r[m] for r in body.values())
        assert tuple(statuses[k] for k in ("PASS", "FAIL", "UNKNOWN")) == decisions
        sample = []
        for r in body.values():
            item = data[r["id"], m]
            assert (item["status"], item["previous_support"]) == (
                r[m],
                r[m + "_support"],
            )
            if item["previous_support"] == "SUPPORTED":
                assert item["support"] == "SUPPORTED"
            sample.append(item)
        counts = [
            sum(x[k] == "SUPPORTED" for x in sample)
            for k in ("previous_support", "first_support", "support")
        ]
        assert (*counts, sum(int(x["serial_replay"]) for x in sample)) == expected
    buckets = Counter()
    for r in body.values():
        if r["inline_complete"] == "1":
            n = int(r["initial_cells"])
            k = 0 if not n else 1 if n < 4 else 2
            buckets[k, "size"] += 1
            for mode in MODES:
                buckets[k, mode] += r[mode + "_support"] == "SUPPORTED"
    assert [tuple(buckets[k, m] for m in ("size", *MODES)) for k in range(3)] == [
        (186, 160, 132),
        (116, 66, 26),
        (92, 22, 0),
    ]


def paired():
    data = rows(CN / "auto-20261227.csv")
    current = index(data, "qcp_input_id", "strategy")
    assert len(current) == 3056 and len({r["group"] for r in data}) == 45
    for r in data:
        if r["effective_status"] == "UNKNOWN":
            assert (
                r["previous_status"] == "UNKNOWN"
                and r["previous_reason"] == r["reason"]
            )
        else:
            assert r["expected_match"] == "True"
            if r["effective_status"] == "CRASH":
                assert r["fault_checked"] == "True"
    assert sum(r["effective_status"] == "UNKNOWN" for r in data) == 527
    tests = [r for r in rows(CN / "cases.csv") if r["scope"] == "source_reviewed"]
    assert len(tests) == 1505 and len({r["qcp_input_id"] for r in tests}) == 1493
    assert len({r["pair_id"] for r in tests}) == 259
    failures = []
    for mode, table in (
        ("inline", [(770, 0, 0), (2, 349, 31), (7, 15, 7), (316, 8, 0)]),
        ("modular", [(901, 0, 0), (2, 357, 31), (7, 15, 7), (185, 0, 0)]),
    ):
        tally = Counter()
        diffs = set()
        for r in tests:
            status = current[r["qcp_input_id"], mode]["effective_status"]
            observed = r["actual_fulminate"]
            tally[status, observed] += 1
            if status != "UNKNOWN" and (status == "PASS") != (observed == "PASS"):
                diffs.add((r["pair_id"], r["case_id"]))
        assert [
            tuple(tally[s, o] for o in ("PASS", "FAIL", "RUNTIME_FAILURE"))
            for s in ("PASS", "FAIL", "CRASH", "UNKNOWN")
        ] == table
        failures.append(diffs)
    assert len(failures[0]) == 9 and failures[0] == failures[1]


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run with Python assertions enabled")
    body = index(rows(QCP / "results.csv"), "id")
    assert len(body) == 398
    declarations(body)
    projection(body)
    paired()
    print("Checked 398 declarations, 796 projections and 3,056 paired results")
