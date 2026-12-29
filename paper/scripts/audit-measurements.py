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
            assert current == previous
            core, why = row[field + "_core"], row[field + "_core_reason"]
            if not current:
                assert not core and not why
                continue
            assert core in {"0", "1"} and bool(why) == (core == "0")
            if core == "1":
                assert current in {"ADMITTED", "REJECTED"}
                assert row[field + "_partial"] == row[field + "_entry_partial"] == "0"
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
    for field, found, excluded in (
        ("open", 195, 0),
        ("vary", 68, 127),
        ("unbound", 20, 71),
        ("observed", 189, 6),
        ("flip_return", 15, 107),
        ("flip_cell", 9, 123),
        ("drop_cell", 0, 132),
    ):
        assert Counter(r[field] for r in data if r[field + "_core"] == "1") == +Counter(
            ADMITTED=found, REJECTED=excluded
        )
    assert Counter(
        r["unbound_core_reason"]
        for r in data
        if r["unbound_partial"] == "0" and r["unbound"] != "UNKNOWN"
    ) == {"": 91, "floating_point": 86, "nonlinear_product": 9}
    for key in ("unbound_repeat_2", "unbound_repeat_3", "without_relations"):
        assert all(r["unbound"] == before[r["id"],][key] for r in data)
    for comparison, found, excluded in (
        ("without_summaries", 8, 22),
        ("without_spatial", 0, 4),
        ("without_inductive", 0, 4),
        ("without_ground", 9, 2),
        ("without_order", 0, 5),
    ):
        assert Counter(
            (before[r["id"],][comparison], r["unbound"]) for r in data
        ) == +Counter(
            {
                ("ADMITTED", "ADMITTED"): 163 - found,
                ("REJECTED", "REJECTED"): 191 - excluded,
                ("UNKNOWN", "REJECTED"): excluded,
                ("UNKNOWN", "ADMITTED"): found,
                ("UNKNOWN", "UNKNOWN"): 44,
            }
        )
    assert Counter(
        r["unbound_obstacle"].split(":")[0]
        for r in data
        if r["unbound_reason"].startswith("unsupported_binding_type:")
    ) == {
        "higher_order_binding": 9,
        "function_valued_alias": 6,
        "nonfirstorder_product_witness": 3,
        "unresolved_product_operator": 5,
        "unsupported_product_resource": 1,
        "unsupported_binding_type": 1,
    }
    for row in data:
        assert bool(row["unbound_obstacle"]) == (row["unbound"] == "UNKNOWN")
        for test, measure in (
            ("without_order", "unbound_order_keys"),
            ("without_ground", "unbound_ground_checks"),
        ):
            if row["unbound"] != before[row["id"],][test]:
                assert int(row[measure]) > 0
        if row["unbound"] != before[row["id"],]["without_inductive"]:
            assert (
                int(row["unbound_product_arrays"]) > 0
                and row["unbound_relations"] == "0"
            )
    reasons = Counter(
        r["unbound_reason"].split(":", 1)[0] for r in data if r["unbound"] == "UNKNOWN"
    )
    assert reasons == {
        "unsupported_binding_type": 25,
        "incomplete_constructor_cover": 1,
        "polymorphic_contract": 5,
        "unsupported_finite_function": 2,
        "unsupported_assertion_format": 3,
        "unsupported_signature": 2,
        "unsupported_proof_declaration": 2,
        "nonfinite_list": 2,
        "finite_term_syntax": 1,
        "definition_context": 1,
    }
    for method, count in (
        ("spatial", 8),
        ("inductive", 6),
        ("relations", 0),
        ("ground", 5),
        ("order", 0),
    ):
        key = "without_" + method + "_drop_cell"
        differences = [
            (before[r["id"],][key], r["drop_cell"])
            for r in data
            if r["drop_cell"] != before[r["id"],][key]
        ]
        assert differences == [("UNKNOWN", "REJECTED")] * count
    assert Counter((r["observed"], body[r["id"],]["inline"]) for r in data) == {
        ("ADMITTED", "PASS"): 317,
        ("REJECTED", "FAIL"): 6,
        ("UNKNOWN", "PASS"): 71,
        ("", "UNKNOWN"): 4,
    }
    assert Counter((r["open"], r["vary"]) for r in data) == {
        ("ADMITTED", "ADMITTED"): 105,
        ("ADMITTED", "UNKNOWN"): 8,
        ("ADMITTED", "REJECTED"): 212,
        ("UNKNOWN", "REJECTED"): 30,
        ("UNKNOWN", "UNKNOWN"): 43,
    }
    pairs = json.loads((QCP / "variations.json").read_bytes())
    for field, yes, no, zeros, pos, neg in (
        ("vary", 105, 242, 2, 23, 43),
        ("unbound", 163, 191, 41, 90, 78),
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
            assert a.get("globals") == b.get("globals")
            if a["final_bytes"] == b["final_bytes"]:
                x, y = a["return_value"], b["return_value"]
                assert json.dumps(x) != json.dumps(y)
                zero_pairs += x == y == 0
        assert zero_pairs == zeros
    changed = set()
    for field, yes, no, unknown in (
        ("flip_return", 15, 125, 26),
        ("flip_cell", 14, 119, 33),
        ("drop_cell", 0, 153, 13),
    ):
        sample = [r for r in data if r["observed"] == "ADMITTED" and r[field]]
        assert Counter(r[field] for r in sample) == Counter(
            ADMITTED=yes, REJECTED=no, UNKNOWN=unknown
        )
        changed.update(r["id"] for r in sample if r[field] == "ADMITTED")
    assert len(changed) == 27 and changed <= pairs["vary"].keys()


def projection(body):
    reference = json.loads((QCP / "references.json").read_bytes())
    assert {(k,) for k in reference} == body.keys()
    supplied = {k for k, x in reference.items() if "memory" in x["bind"]}
    assert len(supplied) == 88
    assert sum(reference[k]["bind"]["memory"] == [] for k in supplied) == 14
    large = {
        r["id"]
        for r in body.values()
        if r["inline_complete"] == "1" and int(r["initial_cells"]) >= 4
    }
    assert (len(large & supplied), len(large - supplied)) == (47, 45)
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
