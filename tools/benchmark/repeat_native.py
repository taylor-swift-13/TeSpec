"""Compare two unmodified FormalEval CN runs and verify the export without CN.

Run as a module with OLD REPEAT OUTPUT --receipt RECEIPT, or call verify(path).
Durations sum the measured stages for each run. The evidence
digest excludes binary and report hashes, which vary with build paths and time.
"""

import argparse
import csv
import json
import re
from hashlib import sha256
from pathlib import Path

TABLE = Path(__file__).resolve().parents[2] / "benchmark/comparison/covers/formaleval.csv"
STAGES = ("instrument", "compile", "link", "execute")
ROLES = {"original": "", "negative": "negative_"}
FIELDS = ("status", "stage", "reason", "failed_line", "leak_check", "harness_sha256", "unit_sha256")


def check(ok, detail):
    if not ok:
        raise ValueError(detail)


def digest(data):
    return sha256(json.dumps(data, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def cohort(table):
    runtime = table.parents[2] / "formaleval/runtime/runtime.jsonl"
    with runtime.open() as f:
        native = [r for r in map(json.loads, f) if r["variant"] == "cn"]
    index = {(r["task"], r["id"]): r for r in native}
    check(len(index) == len(native), "duplicate native input")
    with table.open() as f:
        for row in csv.DictReader(f):
            if row["cn"] != "no_cn":
                key = row["task"], row["id"]
                ref = index.pop(key)
                check(row["input_sha256"] == ref["input_sha256"], key)
                check(row["same_code"] in ("True", "False"), key)
                check(row["cn_control_detected"] == str(ref["negative_false"]), key)
                for label, prefix in (("cn", ""), ("cn_control", "negative_")):
                    verdict = ref[prefix + "status"]
                    outcome = verdict if verdict in ("PASS", "FAIL") else ref[prefix + "reason"]
                    check(row[label] == outcome, key)
                yield key, row, ref
    check(not index, "unmatched native input")


def fingerprint(row, negative, prefix=""):
    fields = FIELDS + (("target", "false") if negative else ())
    return digest({k: row[prefix + k] for k in fields})


def measure(folder, tools, ref, negative):
    from tools.benchmark.formaleval_repair import checked
    from tools.benchmark.formaleval_runtime import evidence

    raw = checked(folder, tools)
    stages = raw["stages"]
    check("repair" not in raw and not any(s.get("reused") for s in stages), folder)
    side = evidence(folder, raw, (folder / "case.c").read_text(), ref["function"], negative)
    return {
        "report_sha256": side["report_sha256"],
        "evidence_sha256": fingerprint(side, negative),
        "returncode": stages[-1]["returncode"],
        "stage_us": {s["stage"]: round(s["seconds"] * 1_000_000) for s in stages},
    }


def export(first, repeat, output, receipt, table=TABLE):
    from tools.benchmark.fulminate_replay import toolchain

    tools = toolchain(receipt)
    records = []
    for (task, point), row, ref in cohort(table):
        check(tools["receipt_sha256"] == ref["receipt_sha256"], "toolchain changed")
        for role, prefix in ROLES.items():
            part = Path("cn") / task / point / role
            a, b = (measure(path / part, tools, ref, bool(prefix)) for path in (first, repeat))
            records.append({
                "task": task, "id": point, "role": role, "same_code": row["same_code"] == "True",
                "first": a, "repeat": b, "agree": agrees(a, b),
            })
    data = {"receipt_sha256": tools["receipt_sha256"], "records_sha256": digest(records), "records": records}
    output.write_text(json.dumps(data, indent=2) + "\n")
    return verify(output, table)


def agrees(first, repeat):
    return all(first[k] == repeat[k] for k in ("evidence_sha256", "returncode"))


def verify(path, table=TABLE):
    """Reconcile both runs against the released CN results and stage totals."""
    table = Path(table).resolve()
    data = json.loads(Path(path).read_bytes())
    records = data["records"]
    check(digest(records) == data["records_sha256"], "repeat digest")
    seen = set()
    pending = iter(records)
    for (task, point), row, ref in cohort(table):
        check(data["receipt_sha256"] == ref["receipt_sha256"], "receipt")
        for role, prefix in ROLES.items():
            key = task, point, role
            r = next(pending, None)
            check(r and (r["task"], r["id"], r["role"]) == key, key)
            check(r["same_code"] is (row["same_code"] == "True"), key)
            check(r["agree"] is True and agrees(r["first"], r["repeat"]), key)
            check(r["first"]["evidence_sha256"] == fingerprint(ref, bool(prefix), prefix), key)
            if not prefix:
                check(r["first"]["report_sha256"] == row["cn_report_sha256"], key)
            stages = STAGES[:STAGES.index(ref[prefix + "stage"]) + 1]
            for trial in (r["first"], r["repeat"]):
                report, us = trial["report_sha256"], trial["stage_us"]
                check(re.fullmatch("[0-9a-f]{64}", report) and report not in seen, key)
                seen.add(report)
                check(set(us) == set(stages) and all(type(t) is int and t > 0 for t in us.values()), key)
                check(type(trial["returncode"]) is int and
                      (trial["returncode"] == 0) == (ref[prefix + "status"] == "PASS"), key)
    check(next(pending, None) is None, "unexpected repeat")
    costs = json.loads(table.with_suffix(".json").read_bytes())["costs"]
    summary = {}
    for group, cost in (("all", "cn_stage_seconds"), ("same_code", "cn_same_code_stage_seconds")):
        cohort_rows = [r for r in records if group == "all" or r["same_code"]]
        summary[group] = {"pairs": len(cohort_rows) // 2, "matching_trials": len(cohort_rows)}
        section = summary[group]
        for role in ROLES:
            rows = [r for r in cohort_rows if r["role"] == role]
            section[role] = {run: {
                s: sum(r[run]["stage_us"].get(s, 0) for r in rows) / 1_000_000 for s in STAGES
            } for run in ("first", "repeat")}
        check(section["original"]["first"] == costs[cost], cost)
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("first", "repeat", "output"):
        parser.add_argument(arg, type=Path)
    parser.add_argument("--receipt", required=True, type=Path)
    parser.add_argument("--table", default=TABLE, type=Path)
    print(json.dumps(export(**vars(parser.parse_args())), indent=2))
