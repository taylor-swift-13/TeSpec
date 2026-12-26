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
    before = index(rows(QCP / "declaration-comparison.csv"), "id")
    assert before.keys() == body.keys()
    for field in (
        "open",
        "vary",
        "unbound",
        "observed",
        "flip_return",
        "flip_cell",
        "drop_cell",
    ):
        for row in data:
            current = row[field]
            previous = before[row["id"],]["previous_" + field]
            if previous != "UNKNOWN":
                assert current == previous
            if current in {"ADMITTED", "REJECTED"}:
                assert row[field + "_entry"] == "SAT"
                decision = row[field + "_decision"]
                if row[field + "_partial"] == "1":
                    assert decision == (
                        "lower_sat" if current == "ADMITTED" else "upper_unsat"
                    )
                else:
                    assert decision in (
                        {"exact", "lower_sat"} if current == "ADMITTED" else {"exact"}
                    )
    for field, decisions in (
        ("open", 206),
        ("vary", 206),
        ("unbound", 162),
        ("observed", 206),
    ):
        assert (
            sum(
                x["previous_" + field] in {"ADMITTED", "REJECTED"}
                for x in before.values()
            )
            == decisions
        )
    for n, yes in ((2, 115), (3, 116)):
        key = f"unbound_repeat_{n}"
        assert Counter(x[key] for x in before.values()) == Counter(
            ADMITTED=yes, REJECTED=148, UNKNOWN=250 - yes
        )
        for x in data:
            first = x["unbound"]
            repeat = before[x["id"],][key]
            assert first == repeat or "UNKNOWN" in {first, repeat}
    assert Counter((r["observed"], body[r["id"],]["inline"]) for r in data) == {
        ("ADMITTED", "PASS"): 252,
        ("REJECTED", "FAIL"): 6,
        ("UNKNOWN", "PASS"): 136,
        ("", "UNKNOWN"): 4,
    }
    assert Counter((r["open"], r["vary"]) for r in data) == {
        ("ADMITTED", "ADMITTED"): 81,
        ("ADMITTED", "REJECTED"): 178,
        ("UNKNOWN", "REJECTED"): 14,
        ("UNKNOWN", "UNKNOWN"): 125,
    }
    pairs = json.loads((QCP / "variations.json").read_bytes())
    for field, yes, no, zeros, pos, neg in (
        ("vary", 81, 192, 2, 16, 16),
        ("unbound", 117, 148, 38, 47, 43),
    ):
        assert Counter(r[field] for r in data) == {
            "ADMITTED": yes,
            "REJECTED": no,
            "UNKNOWN": 398 - yes - no,
        }
        partial = Counter(
            r[field]
            for r in data
            if r[field + "_partial"] == "1" and r[field] != "UNKNOWN"
        )
        assert partial == Counter(ADMITTED=pos, REJECTED=neg)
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
    for field, yes, no, unknown in (
        ("flip_return", 9, 110, 13),
        ("flip_cell", 14, 77, 10),
        ("drop_cell", 0, 86, 15),
    ):
        sample = [r for r in data if r["observed"] == "ADMITTED" and r[field]]
        assert Counter(r[field] for r in sample) == Counter(
            ADMITTED=yes, REJECTED=no, UNKNOWN=unknown
        )
        changed.update(r["id"] for r in sample if r[field] == "ADMITTED")
    assert len(changed) == 21 and changed <= pairs["vary"].keys()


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
