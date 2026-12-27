"""Join the review ledger to witnesses and independent experiment records."""

import argparse
import csv
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.contract_review import ARCHIVE, annotation, difference, encoded

HERE = ARCHIVE / "review"


def read(p):
    with p.open() as f:
        return list(csv.DictReader(f))


def index(rows):
    entries = {r["id"]: r for r in rows}
    assert len(entries) == len(rows)
    return entries


def audit(base=None, left=None, right=None):
    contracts = index(read(ARCHIVE / "contracts.csv"))
    rows = index(read(HERE / "pairs.csv"))
    assert len(contracts) == 398 and len(rows) == 163
    assert rows.keys() == {
        k for k, r in contracts.items() if r["unbound"] == "ADMITTED"
    }
    if base:
        batch = index(read(base / "contracts.csv"))
        assert batch.keys() == contracts.keys()
        queries = (
            "open",
            "vary",
            "unbound",
            "observed",
            "flip_cell",
            "drop_cell",
            "flip_return",
        )
        for i, r in contracts.items():
            for key in queries:
                assert (
                    batch[i][key] == r[key]
                    and batch[i][key + "_frontend.json_sha256"]
                    == r[key + "_frontend.json_sha256"]
                ), (i, key)
        assert sum(bool(r[q]) for r in contracts.values() for q in queries) == 2225
    assert Counter(r["category"] for r in rows.values()) == {
        "contradiction": 6,
        "permitted": 60,
        "representation": 39,
        "limited": 46,
        "undetermined": 12,
    }
    assert Counter(r["finding"] for r in rows.values() if r["finding"]) == {
        "nan-domain": 4,
        "keys": 2,
        "wells": 4,
    }
    assert sum(r["rerun_pair_sha256"] != r["pair_sha256"] for r in rows.values()) == 100
    for tag, file, run, unknown in [
        ("", ARCHIVE / "variations.json", left, 3),
        ("rerun_", HERE / "rerun.json", right, 4),
    ]:
        pairs = json.loads(file.read_bytes())["unbound"]
        assert pairs.keys() == rows.keys()
        replay = index(read(run / "replay.csv")) if run else None
        if replay:
            assert replay.keys() == rows.keys()
        counts = Counter()
        for i, r in rows.items():
            for k in ("source", "function", "spec"):
                assert r[k] == contracts[i][k]
            pair = pairs[i]
            assert difference(*pair) == r[tag + "difference"]
            assert (
                hashlib.sha256(encoded(pair).encode()).hexdigest()
                == r[tag + "pair_sha256"]
            )
            if replay:
                for key, val in replay[i].items():
                    assert (
                        r[
                            tag + key
                            if key in ("left", "right", "difference", "pair_sha256")
                            else key
                        ]
                        == val
                    ), (i, key, val)
            for label, w in zip(("left", "right"), pair, strict=True):
                answer = r[tag + label]
                counts[answer] += 1
                if answer == "UNKNOWN/nan_payload_binding":
                    assert r["basis"] == "literal" and w["return_value"] == "NaN"
                    assert not w["initial_bytes"] and not w["final_bytes"]
                    if base:
                        job = json.loads((base / i / "job.json").read_bytes())
                        _, params, body = annotation(job)
                        assert (
                            not params.strip()
                            and " ".join(body.split()) == "Require emp Ensure emp"
                        )
                if r["basis"] == "signed-zero":
                    assert w["return_value"] == 0 and r[tag + "difference"] == "return"
        assert counts == {
            "ADMITTED": 326 - unknown,
            "UNKNOWN/nan_payload_binding": unknown,
        }
    assert Counter(r["difference"] for r in rows.values()) == {
        "return": 79,
        "domain+value": 30,
        "value": 21,
        "return+domain": 17,
        "return+domain+value": 13,
        "return+value": 3,
    }
    assert Counter(r["basis"] for r in rows.values())["signed-zero"] == 41
    probes = read(HERE / "domain.csv")
    assert len({r["id"] for r in probes}) == 55
    assert len({(r["id"], r["argument"], r["value"]) for r in probes}) == 455
    assert Counter((r["entry"], r["exit"]) for r in probes) == {
        ("unsat", ""): 285,
        ("sat", "sat"): 166,
        ("sat", "unsat"): 4,
    }
    assert {
        r["id"] for r in probes if r["exit"] == "unsat" and r["value"] == "nan"
    } == {i for i, r in rows.items() if r["finding"] == "nan-domain"}
    examples = read(HERE / "examples.csv")
    assert len(examples) == 72
    assert {r["id"] for r in examples} == {
        i for i, r in rows.items() if r["category"] == "contradiction"
    }
    cases = {}
    for r in examples:
        key, kind = r["proposal"].split("_")
        assert r["entry"] == "SAT" and r["relation"] == (
            "REJECTED" if kind == "footprint" else "ADMITTED"
        )
        cases.setdefault((r["id"], key), {})[kind] = int(r["return"])
    assert len(cases) == 24
    for a in cases.values():
        assert a["expected"] == a["footprint"] == a["contradiction"] ^ 1
    scalar = index(read(HERE / "scalar.csv"))
    assert len(scalar) == 39 and len(rows.keys() & scalar.keys()) == 13
    for i, r in scalar.items():
        assert r["entry"] == "sat" and r["empty_exit"] == "unsat"
        assert {"sat": "ADMITTED", "unsat": "REJECTED"}[r["pair"]] == contracts[i][
            "unbound"
        ]
    algos = json.loads((HERE / "algorithms.json").read_bytes())
    assert len(algos) == 16 and all(
        v["original"][k] == "ADMITTED" for v in algos.values() for k in "AB"
    )
    strengthened = [v["in_place"] for v in algos.values() if "in_place" in v]
    assert (
        len(strengthened) == 4
        and sum(v[k] == "REJECTED" for v in strengthened for k in "AB") == 7
    )
    print(
        "Checked 163 reviews, 652 membership queries, 455 numeric probes and 24 example triples."
    )


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Python assertions required")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--compare", type=Path, nargs=3, metavar=("BATCH", "ARCHIVED", "RERUN")
    )
    args = parser.parse_args()
    audit(*(args.compare or []))
