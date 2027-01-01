"""Contradict one clause at a time on every passing QCP body replay."""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from spectest import core
from spectest.c_driver import capture
from tools.benchmark.body_entries import ARMS
from tools.benchmark.body_entries import verify as verify_entries
from tools.benchmark.effect_study import check, digest, read, sha

CLAUSES = {"outer": "selected_ensure", "inner": "body_ensure", "entry": "body_require"}


def contradict(source, function, selected, clause):
    target = core._find_function_spec(source, function, selected)
    check(target.derived_by and clause in CLAUSES, "missing body edge or clause")
    if clause != "outer":
        target = core._find_function_spec(source, function, target.derived_by)
    start, stop = core._require_span(target.body)
    left, right = (start, stop) if clause == "entry" else (stop + len("Ensure"), len(target.body))
    check(target.body[left:right].strip() and target.end - target.start == len(target.body) + 5,
          "expected one block contract")
    pos = target.start + 3 + left
    # Refuse to change the precedence of the surrounding formula.
    check("||" not in target.body[left:right] and "=>" not in target.body[left:right],
          "expected conjunctive clause")
    return source[:pos] + " (0 == 1) &&" + source[pos:]


def observed(directory):
    pair = read(directory / "report.json")
    [joint] = pair["results"]
    check(joint["same_entry"] is True, "arms saw different entries")
    results = {}
    for arm in ARMS:
        [row] = read(Path(pair["branches"][arm]["report"]))["results"]
        check(row["precondition_result"] == "SAT" and row["status"] != "ERROR", "entry changed")
        proof = row["body_entry"]
        results[arm] = {
            "status": row["status"], "reason": row["reason"], "entry": proof["status"],
            "input": digest([row[k] for k in ("spec", "arguments", "bindings", "type_bindings")]
                            + [row["instance"]["initial_memory"]]),
            "witness": digest(proof["bindings"]) if proof.get("bindings") else None,
            "execution": digest(row["instance"]),
            "invalid": [v["kind"] for v in row["vc_results"] if v["status"] == "INVALID"],
            "goal": row["vc"]["immutable_sha256"]["goal"],
        }
    return {"joint": joint["status"], **results}


def verify_row(record):
    base = record["baseline"]
    check(base["joint"] == "PASS" and base["inline"]["witness"]
          and base["inline"]["witness"] == base["modular"]["witness"], "nonpassing baseline")
    for key, expected in zip(CLAUSES.values(), ("FAIL", "PASS", "UNKNOWN"), strict=True):
        test = record[key]
        check(test["joint"] == expected, (key, test["joint"]))
        for arm in ARMS:
            a, b = base[arm], test[arm]
            check(a["input"] == b["input"] and a["entry"] == "MATCHED" and a["status"] == "PASS",
                  "changed selected input")
            if key == "body_require":
                check(b["entry"] == b["status"] == "UNKNOWN" and b["witness"] is None, "used false premise")
            else:
                check(a["witness"] == b["witness"] and b["entry"] == "MATCHED", "changed body witness")
                if arm == "inline":
                    check(a["execution"] == b["execution"], "changed concrete trace")
        if key == "body_ensure":
            check(all(test[a]["status"] == "PASS" for a in ARMS), "changed public result")
        if key == "selected_ensure":
            check(test["inline"]["status"] == "FAIL" and "return" in test["inline"]["invalid"]
                  and base["inline"]["goal"] != test["inline"]["goal"], "no false return")


def verify(data, entries, calls):
    check(data["schema"] == "tespec-body-controls/v1" and all(
        data[k] == entries[k] for k in ("binary_sha256", "manifest_sha256")
    ), "different body control archive")
    expected = {
        tuple(r["key"]) for r in entries["rows"] if r["key"][0] == "qcp"
        and all(a["status"] == "MATCHED" for a in r["arms"].values())
        and calls[tuple(r["key"])]["after_paired"] == "PASS"
    }
    check(expected and len(data["rows"]) == len(expected)
          and {tuple(r["key"]) for r in data["rows"]} == expected, "control population")
    for r in data["rows"]:
        call = calls[tuple(r["key"])]
        check(all(r[k] == call[k] for k in ("main_sha256", "source_sha256")), "control driver")
        digests = {r["source_sha256"], *(r[k]["source_sha256"] for k in CLAUSES.values())}
        check(len(digests) == 4, "identical interventions")
        verify_row(r)
    return {"passing_inputs": len(expected), "interventions": len(expected) * len(CLAUSES)}


def collect(folder, outputs, entries, run):
    verify_entries(entries)
    check(sha(folder / "manifest.json") == entries["manifest_sha256"], "changed archive")
    rows = []
    for receipt in entries["rows"]:
        suite, task, uid = receipt["key"]
        if suite != "qcp" or any(a["status"] != "MATCHED" for a in receipt["arms"].values()):
            continue
        work = folder / suite / task
        current = observed(work)
        if current["joint"] != "PASS":
            continue
        job = read(work / "job.json")
        [case] = job["binds"]
        source = Path(job["source"])
        main = work / "inputs" / uid / "main.c"
        check(case["id"] == uid and sha(Path(job["qcp"]["binary"])) == entries["binary_sha256"],
              "changed release")
        row = {"key": receipt["key"], "main_sha256": sha(main), "source_sha256": sha(source),
               "baseline": current}
        for variant, key in CLAUSES.items():
            root = outputs / task / variant
            unit = root / source.parent.name / source.name
            text = contradict(source.read_text(), job["function"], job["spec"], variant)
            spec = dict(job, source=str(unit))
            if run:
                unit.parent.mkdir(parents=True, exist_ok=False)
                unit.write_text(text)
                (root / "job.json").write_text(json.dumps(spec))
                core.run_job(root / "job.json", root)
            check(unit.read_text() == text and read(root / "job.json") == spec, "different intervention")
            entry = capture(unit, job["function"], main, spec=job["spec"],
                            include_dirs=job["qcp"]["include_dirs"])
            check(all(entry[k] == case[k] for k in ("args", "memory")), "changed C main entry")
            row[key] = dict(observed(root), source_sha256=sha(unit))
        verify_row(row)
        rows.append(row)
    check(rows, "empty control set")
    return {"schema": "tespec-body-controls/v1", "binary_sha256": entries["binary_sha256"],
            "manifest_sha256": entries["manifest_sha256"], "rows": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("folder", "outputs", "entries", "out"):
        parser.add_argument(arg, type=Path)
    parser.add_argument("--run", action="store_true", help="create new runs in an empty directory")
    args = parser.parse_args()
    data = collect(args.folder.resolve(), args.outputs.resolve(), read(args.entries), args.run)
    args.out.write_text(json.dumps(data, sort_keys=True, indent=2) + "\n")
    print(len(data["rows"]), "passing inputs,", len(CLAUSES) * len(data["rows"]), "controls verified")
