"""Audit the preselected modular residuals, witnessed transfers and fixed runs."""

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from spectest.resource_relation import valid_accounting
from tools.benchmark import finite_regression
from tools.benchmark import guided_study as guided
from tools.benchmark.comparison import FE, check, export, read, unique

ARCHIVE = FE / "composition"
REG = finite_regression.ACTIVE / "composition"
REASONS = {
    "concrete_entry_unavailable": "entry",
    "unresolved_call_permission": "call",
    "residual_vc_requires_proof": "proof",
    "loop_unroll_limit": "loop",
}


def inspect(case, key):
    if case["status"] == "INVALID":
        proof = case["rejection"]
        check(
            case["entry"] == proof["status"] == "UNSAT"
            and case["reason"] == "bindings_violate_require"
            and case["entry_match"] == "REJECTED"
            and proof["certificate"] == "KERNEL_CHECKED"
            and len(proof["targets"]) == 1
            and all(
                len(proof[k]) == 64 for k in ("goal_sha256", "proof_program_sha256")
            ),
            key,
        )
    if case["status"] == "PASS":
        check(
            not case["open"] and valid_accounting(case["events"], case["transfers"]),
            key,
        )
    check(
        sum(case.get("open", {}).values()) == sum(case.get("diagnostics", {}).values()),
        key,
    )
    seen = set()
    for receipt in case.get("proved", []):
        check(
            receipt["vc"] not in seen
            and len(receipt["program"]) == len(receipt["goal"]) == 64
            and 0 < len(receipt["roots"]) <= receipt["batch"],
            key,
        )
        seen.add(receipt["vc"])


def audit():
    rows = guided.audit(ARCHIVE, composition=True)
    baseline = unique(read(guided.ARCHIVE / "comparison.csv"), "task", "id")
    evidence = {
        m: unique(read(ARCHIVE / (m + ".jsonl")), "task", "id") for m in guided.MODES
    }
    check(unique(rows, "task", "id").keys() == baseline.keys(), "baseline")
    for row in rows:
        key = row["task"], row["id"]
        old = baseline[key]
        row["previous_entry"] = old["entry"]
        row["previous_reason"] = old["modular_reason"]
        row["focus"] = (
            REASONS[old["modular_reason"]] if old["modular"] == "UNKNOWN" else ""
        )
        for m in guided.MODES:
            row["previous_" + m] = old[m]
            row[m + "_old"] = old[m + "_detect"] == "True"
            data = evidence[m][key]
            for side in ("original", "negative"):
                if side in data:
                    inspect(data[side], (key, m, side))
            case = data["original"]
            row[m + "_open"] = "|".join(
                f"{k}={n}" for k, n in sorted(case.get("open", {}).items())
            )
            row[m + "_diagnostics"] = "|".join(
                f"{k}={n}" for k, n in sorted(case.get("diagnostics", {}).items())
            )
            row[m + "_proved"] = len(case.get("proved", []))
            row[m + "_programs"] = len({p["program"] for p in case.get("proved", [])})
            calls = case.get("transfers", [])
            row[m + "_calls"] = len(calls)
            row[m + "_splits"] = sum(c["surviving"] > 1 for c in calls)
            row[m + "_states"] = sum(c["surviving"] for c in calls)
            row[m + "_views"] = sum(c["cell_view"] for c in calls)
    check(
        Counter(r["focus"] for r in rows if r["focus"])
        == {"entry": 47, "call": 42, "proof": 42, "loop": 8},
        "frozen modular cohort",
    )
    return rows


def counts(rows):
    out = guided.counts(rows, strata=tuple(REASONS.values()))
    out["review_of_lost_passes"] = audit_review(rows)
    out["remaining"] = Counter(
        r["modular_reason"] for r in rows if r["modular"] == "UNKNOWN"
    )
    remaining = Counter()
    for row in rows:
        if row["modular"] != "UNKNOWN":
            continue
        why = row["modular_reason"]
        if why == "concrete_entry_unavailable":
            why = (
                "replay_timeout"
                if "qcp_timeout" in row["modular_attempts"]
                else "entry_open"
            )
        elif why == "residual_vc_requires_proof":
            kinds = [k.split("=")[0] for k in row["modular_open"].split("|") if k]
            why = "proof_" + ("+".join(kinds) or "coverage")
        remaining[why] += 1
    out["remaining_by_stage"] = remaining
    matched = [r for r in rows if r["paired"] and r["same"]]
    for arm in ("native", "diagnostic"):
        subset = [r for r in matched if r[arm + "_built"]]
        out[arm + "_executable"] = {
            "inputs": len(subset),
            "tasks": len({r["task"] for r in subset}),
            "outcomes": Counter(r[arm + "_outcome"] for r in subset),
            "modular": sum(r["modular_detect"] for r in subset),
            "inline": sum(r["inline_detect"] for r in subset),
            "overlap": sum(r["modular_detect"] and r[arm] for r in subset),
            "modular_without_binaries": Counter(
                r[arm + "_outcome"]
                for r in matched
                if not r[arm + "_built"] and r["modular_detect"]
            ),
        }
    for name, group in [
        ("all", rows),
        ("matched", [r for r in rows if r["paired"] and r["same"]]),
    ]:
        for m in guided.MODES:
            for item in ("calls", "splits", "views", "states"):
                subset = [r for r in group if r[m] == "PASS" and r[m + "_" + item]]
                out[name][m + "_passed_" + item] = {
                    "inputs": len(subset),
                    "instances": sum(r[m + "_" + item] for r in subset),
                }
    return out


def review(batch, *, execute=False):
    """Replay every lost original PASS individually, without changing primary counts."""
    from spectest.core import run_job
    from tools.benchmark.finite_study import load, sha

    baseline = unique(read(guided.ARCHIVE / "comparison.csv"), "task", "id")
    records = []
    for mode in guided.MODES:
        for path in sorted((batch / "qcp").glob("*/" + mode + "/out/report.json")):
            report = load(path)
            task = path.parents[2].name
            job = load(path.parents[1] / "job.json")
            for bind, row in zip(job["binds"], report["results"], strict=True):
                key = task, bind["id"]
                check(row["id"] == key[1], key)
                if baseline[key][mode] != "PASS" or row["status"] == "PASS":
                    continue
                folder = batch / "review" / mode / task / key[1]
                spec = folder / "job.json"
                expected = job | {"binds": [bind]}
                if execute:
                    folder.mkdir(parents=True, exist_ok=False)
                    spec.write_text(json.dumps(expected, indent=2) + "\n")
                    run_job(spec, folder / "out")
                file = folder / "out/report.json"
                result = load(file)
                (proof,) = result["results"]
                check(
                    load(spec) == expected
                    and result["provenance"]["job_sha256"] == sha(spec)
                    and result["vc_policy"] == report["vc_policy"]
                    and all(
                        result["provenance"][k] == report["provenance"][k]
                        for k in (
                            "source_sha256",
                            "binary_sha256",
                            "runtime_source_sha256",
                        )
                    )
                    and proof["id"] == key[1],
                    key,
                )
                records.append(
                    {
                        "task": task,
                        "id": key[1],
                        "mode": mode,
                        "first": row["status"],
                        "first_reason": row["reason"],
                        "review": proof["status"],
                        "review_reason": proof["reason"],
                        "report_sha256": sha(file),
                        "source_report_sha256": sha(path),
                    }
                )
    return records


def audit_review(rows):
    data = read(ARCHIVE / "review.csv")
    lost = {
        (r["task"], r["id"], m): r
        for r in rows
        for m in guided.MODES
        if r["previous_" + m] == "PASS" and r[m] != "PASS"
    }
    check(unique(data, "task", "id", "mode").keys() == lost.keys(), "review coverage")
    for r in data:
        mode = r["mode"]
        old = lost[r["task"], r["id"], mode]
        check(old[mode] == r["first"] and old[mode + "_reason"] == r["first_reason"], r)
    return Counter(r["mode"] + "_" + r["review"] for r in data)


def review_fixed(rows, root, engine, binary=None, runtime=None):
    """Repeat lost fixed-input decisions at their reviewed limit."""
    import subprocess

    before = unique(read(guided.REG / "runs.csv"), "mode", "id")
    groups = {}

    def effective(row):
        return row.get("archive_status") or row.get("retry_status") or row["status"]

    for row in rows:
        mode, key = row["mode"], row["id"]
        if effective(before[mode, key]) == "PASS" and effective(row) != "PASS":
            limit = int(row.get("archive_native_limit") or row["native_limit"])
            groups.setdefault((mode, limit), []).append(key)
    manifest, targets, refs = finite_regression.active_suite()
    result = []
    for (mode, limit), ids in groups.items():
        dest = root / "review-reg" / f"{mode}-{limit}"
        if binary:
            command = [
                sys.executable,
                str(ROOT / "tools/qcp_regression.py"),
                "--fixed",
                "--execution",
                mode,
                "--binary",
                str(binary),
                "--runtime",
                str(runtime),
                "--jobs",
                "1",
                "--min-timeout-seconds",
                str(limit),
                "--output",
                str(dest),
            ]
            for key in ids:
                command.extend(["--id", key])
            subprocess.run(command, check=True)
        selected = [x for x in targets if x["id"] in ids]
        result.extend(
            finite_regression.measure(
                dest, mode, selected, engine, refs, manifest, limit
            )
        )
    return result


def check_fixed(rows):
    comparison, summary = guided.fixed(rows, guided.REG)
    table = unique(read(REG / "review.csv"), "mode", "id")
    first = unique(rows, "mode", "id")
    import csv

    pairs = csv.DictReader(comparison.splitlines())
    lost = {
        (r["mode"], r["id"])
        for r in pairs
        if r["before"] == "PASS" and r["after"] != "PASS"
    }
    check(lost == table.keys(), "fixed diagnostic coverage")
    for k, r in table.items():
        ref = first[k]
        check(
            all(ref[name] == r[name] for name in ("source", "function", "spec"))
            and (ref.get("archive_native_limit") or ref["native_limit"])
            == r["native_limit"],
            k,
        )
    return comparison, summary


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--review",
        type=Path,
        help="serially recheck original regressions in <batch>/fe",
    )
    p.add_argument(
        "--review-fixed",
        action="store_true",
        help="repeat fixed regressions before import",
    )
    p.add_argument("--runtime", type=Path)
    p.add_argument("--batch", type=Path)
    p.add_argument("--binary", type=Path)
    p.add_argument("--root", type=Path)
    a = p.parse_args()
    if a.review:
        print(Counter((r["mode"], r["review"]) for r in review(a.review, execute=True)))
        return
    if a.batch:
        if not a.binary or not a.root:
            p.error("--batch requires --binary and --root")
        engine = guided.collect(
            a.batch / "fe",
            a.binary,
            a.root,
            a.batch / "cn-run-data/runtime.jsonl",
            ARCHIVE,
        )
        (ARCHIVE / "review.csv").write_text(export(review(a.batch / "fe")))
        REG.mkdir(exist_ok=True)
        (REG / "runs.csv").write_text(
            finite_regression.collect(a.batch / "reg", engine)
        )
        if a.review_fixed and not a.runtime:
            p.error("--review-fixed requires --runtime")
        repeats = review_fixed(
            read(REG / "runs.csv"),
            a.batch,
            engine,
            a.binary if a.review_fixed else None,
            a.runtime,
        )
        (REG / "review.csv").write_text(export(repeats))
    rows = audit()
    comparison, summary = check_fixed(read(REG / "runs.csv"))
    for path, expected in {
        ARCHIVE / "comparison.csv": export(rows),
        ARCHIVE / "summary.json": json.dumps(counts(rows), indent=2, sort_keys=True)
        + "\n",
        REG / "comparison.csv": comparison,
        REG / "summary.json": summary,
    }.items():
        if a.batch:
            path.write_text(expected)
        check(path.read_text() == expected, path)
    print(
        "Checked 139 prior modular unknowns, 367 FormalEval inputs and 796 fixed runs"
    )


if __name__ == "__main__":
    main()
