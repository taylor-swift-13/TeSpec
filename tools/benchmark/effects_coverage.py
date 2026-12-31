"""Audit an unconditional replay of every source-reviewed CN–QCP pair."""

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from spectest.concrete_memory import Memory
from tools.benchmark import effects_comparison as study
from tools.benchmark import effects_safety as safety


def profile(rows, field):
    """Keep instrumenter failures and observed safety faults out of PASS/FAIL."""
    outcomes = Counter(r[field] for r in rows)
    joint = [
        r
        for r in rows
        if r[field] in study.DECIDED and r["latest_paired"] in study.DECIDED
    ]
    return {
        "outcomes": outcomes,
        "verdicts": sum(outcomes[k] for k in study.DECIDED),
        "both_decided": len(joint),
        "disagreements": sum(r[field] != r["latest_paired"] for r in joint),
        "cross": Counter(f"{r[field]}/{r['latest_paired']}" for r in rows),
    }


def describe(rows):
    return {
        "rows": len(rows),
        "qcp_keys": len({r["qcp_input_id"] for r in rows}),
        "capture": Counter(r["capture"] for r in rows),
        "entry_diagnostics": Counter(
            r["entry_diagnostic"] for r in rows if r["entry_diagnostic"]
        ),
        "complete": sum(r["latest_complete"] is True for r in rows),
        "paired": Counter(r["latest_paired"] for r in rows),
        "paired_reasons": {
            status: Counter(
                r["latest_paired_reason"] for r in rows if r["latest_paired"] == status
            )
            for status in sorted({r["latest_paired"] for r in rows})
        },
        "native": profile(rows, "cn"),
        "adapted": profile(rows, "adapted"),
        "open_reasons": {
            f"{mode}_{status}": Counter(
                r[f"latest_{mode}_reason"]
                for r in rows
                if r[f"latest_{mode}"] == status
            )
            for mode in ("inline", "modular")
            for status in ("UNKNOWN", "ERROR", "CRASH", "INVALID")
        },
    }


def attach_captures(rows, manifest):
    points = study.unique(
        (item for trial in manifest["trials"] for item in trial["inputs"]),
        lambda item: item["id"],
    )
    study.check(
        set(points) == {"entry_" + r["qcp_input_id"] for r in rows},
        "coverage incomplete",
    )
    for row in rows:
        point = points["entry_" + row["qcp_input_id"]]
        study.check(
            (point["main_sha256"], point.get("entry_sha256", ""))
            == (row["main_sha256"], row["entry_sha256"]),
            row["qcp_input_id"],
        )
        row["capture"] = point["capture"]
        row["capture_reason"] = re.sub(r"/(?:[^/\s]+/)+", "", point.get("reason", ""))
        study.check(
            (point["capture"] == "ok") == bool(row["entry_sha256"]), row["qcp_input_id"]
        )
    return Counter(p["capture"] for p in points.values())


def paired_reason(row):
    if row["latest_paired"] in {"job_error", "capture_failed"}:
        return row["latest_paired"]

    def arm(mode):
        return {
            "status": row[f"latest_{mode}"],
            "reason": row[f"latest_{mode}_reason"],
        }

    status, reason = study._verdict(
        arm("inline"),
        arm("modular"),
        row["latest_same_entry"],
        {"complete": row["latest_complete"]},
        "CAPTURE",
    )
    study.check(status == row["latest_paired"], row["qcp_input_id"])
    return reason


def relocated(folder, record):
    """Diagnose address changes only. Keep the fixed-entry verdict unchanged."""
    if record.get("error") != "observed entry differs from the fixed memory binding":
        return False
    actual = (record.get("instance") or {}).get("initial_memory")
    if not actual:
        return False
    initial = study.read(folder / "entry.json")
    text = (folder / "main.c").read_text()
    # marked_setup gives each object one base and emits a marker for each
    # scalar field. Unmarked inputs have no independent object partition.
    bases = Counter(int(b) for b in re.findall(r"TESPEC_CELL\((\d+) \+", text))
    graph = Memory(record["architecture_bits"])
    for cell in initial["memory"]:
        graph.put(cell["address"], cell["type"], cell["value"])
    if not bases or not bases.keys() <= graph.cells.keys() or graph.matches(actual):
        return False
    for address in graph.cells:
        parents = [base for base in bases if base <= address]
        if not parents:
            return False
        graph.blocks[address] = max(parents)
    if Counter(graph.blocks.values()) != bases:
        return False
    return graph.readback(actual, initial["args"].values()) is not None


def entry_diagnostics(run, manifest, rows):
    errors = {
        "entry_" + r["qcp_input_id"] for r in rows if r["latest_paired"] == "ERROR"
    }
    observed = {}
    bindings = {}
    for trial in manifest["trials"]:
        if not trial.get("paired") or "error" in trial["paired"]:
            continue
        folder = run / "runs" / trial["task"]
        report = study.read(folder / "report.json")
        arms = [
            study.unique(
                study.read(Path(report["branches"][mode]["report"]))["results"],
                lambda item: item["id"],
            )
            for mode in ("inline", "modular")
        ]
        for key, record in arms[0].items():
            plan = (record.get("memory_search") or {}).get("plan") or {}
            bindings[key] = {
                "inline_precondition": record.get("precondition_result", ""),
                "planned_cells": len(plan.get("cells", [])) if plan else "",
                "bound_sources": len(plan.get("read_addresses", {})) if plan else "",
            }
        for key in errors.intersection(arms[0]):
            point = folder / "inputs" / key
            n = len(study.read(point / "entry.json")["memory"])
            records = [arm.get(key, {}) for arm in arms]
            if all(relocated(point, record) for record in records):
                observed[key] = "both_relocated"
            elif all(
                record.get("reason") == "invalid_instance_observation"
                and isinstance(
                    cells := (record.get("instance") or {}).get("initial_memory"), list
                )
                and len(cells) != n
                for record in records
            ):
                observed[key] = "both_changed_size"
            else:
                observed[key] = "other_error"
    study.check(errors == observed.keys(), "missing entry diagnostic")
    for row in rows:
        key = "entry_" + row["qcp_input_id"]
        row["entry_diagnostic"] = observed.get(key, "")
        row.update(bindings.get(key, {}))


def recheck_safety(rows, root, work):
    """Replay uninstrumented harnesses, retaining their pair multiplicity."""
    tools = study.read(root / "toolchain.json")
    study.check(study.sha(Path(tools["clang"])) == tools["clang_sha256"], "Clang")
    source = root / "results.jsonl"
    inputs = study.unique(
        map(json.loads, source.read_text().splitlines()),
        lambda row: (row["pair_id"], row["case_id"]),
    )
    seen = {}
    checked = []
    for row in rows:
        if row["latest_paired"] != "CRASH":
            continue
        item = inputs[row["pair_id"], row["case_id"]]
        key = item["harness_sha256"], tuple(item["include_dirs"])
        if key not in seen:
            path = root / f"{item['index']:04d}" / "case.c"
            seen[key] = safety.recheck(work / f"{len(seen):04d}", item, tools, path)
        checked.append({**{k: row[k] for k in safety.FIELDS}, **seen[key]})
    return {"distinct_harnesses": len(seen), "rows": checked}


def export(primary, run, out, safety_work=None):
    manifest = study.read(run / "summary.json")
    study.check(
        manifest["native_inputs_sha256"] is None,
        "CN stage must not select the QCP inputs",
    )
    study.check(manifest["memory_scope"] == "caller", "expected complete caller memory")
    settings = (
        "architecture_bits",
        "loop_unroll_limit",
        "call_depth_limit",
        "timeout_seconds",
    )
    budgets = set()
    for trial in manifest["trials"]:
        receipt = run / "runs" / trial["task"] / "drivers.json"
        study.check(
            {k: v for k, v in trial.items() if k != "seconds"} == study.read(receipt),
            receipt,
        )
        if trial.get("paired"):
            job = study.read(receipt.parent / "job.json")
            budgets.add(tuple(job["qcp"][k] for k in settings))
    all_rows, meta = study.legacy(primary, {"latest": run})
    study.check(len(budgets) <= 1, "mixed QCP budgets")
    meta["qcp_settings"] = (
        dict(zip(settings, budgets.pop(), strict=True)) if budgets else {}
    )
    rows = [r for r in all_rows if r["scope"] == "source_reviewed"]
    capture = attach_captures(rows, manifest)
    for row in rows:
        row["latest_paired_reason"] = paired_reason(row)
    entry_diagnostics(run, manifest, rows)
    unique = list({r["qcp_input_id"]: r for r in rows}.values())
    # The default replay totals include the rows outside source review.
    # Sum the same audited stages over exactly the selected input identities.
    for arm, field in (("original", "cn"), ("compat", "adapted")):
        source = primary / arm / "results.jsonl"
        measured = [
            r
            for r in map(json.loads, source.read_text().splitlines())
            if r["scope"] == "source_reviewed"
        ]
        for r, m in zip(rows, measured, strict=True):
            study.check(
                (r["pair_id"], r["case_id"], r[field])
                == (m["pair_id"], m["case_id"], study.cn_outcome(m)),
                source,
            )
        meta["costs"][field + "_stage_seconds"] = study.stages(measured)
    meta["costs"]["latest"].update(
        workers=manifest["workers"], elapsed_seconds=round(manifest["seconds"], 6)
    )
    meta["catalog"] = {
        "rows": len(all_rows),
        "excluded": Counter(
            r["scope"] for r in all_rows if r["scope"] != "source_reviewed"
        ),
    }
    meta["trials"] = {
        "batches": len(manifest["trials"]),
        "captures": capture,
        "job_errors": sum(
            "error" in task.get("paired", {}) for task in manifest["trials"]
        ),
        "outcomes": Counter(r["latest_paired"] for r in unique),
        "complete": sum(r["latest_complete"] is True for r in unique),
    }
    subsets = {
        "all_reviewed": rows,
        "same_code": [r for r in rows if r["same_code"]],
        "original": [r for r in rows if r["origin"] == "original_cn"],
        "constructed": [r for r in rows if r["origin"] == "constructed_paired"],
        "without_native_verdict": [r for r in rows if r["cn"] not in study.DECIDED],
    }
    meta["coverage"] = {k: describe(xs) for k, xs in subsets.items()}
    if safety_work:
        meta["adapted_safety"] = recheck_safety(
            (r for r in rows if r["adapted"] == "PASS"),
            primary / "compat", safety_work / "adapted",
        )
        meta["original_safety"] = recheck_safety(
            rows, primary / "original", safety_work / "original",
        )
    study.save(out, "legacy", rows, meta, ["latest"])
    print(len(rows), "paired rows", len(unique), "distinct QCP inputs", capture)
    print("paired outcomes", meta["coverage"]["all_reviewed"]["paired"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("primary", type=Path, help="CN original and compat replay root")
    parser.add_argument(
        "run", type=Path, help="effects_main output without --native-inputs"
    )
    parser.add_argument("out", type=Path)
    parser.add_argument("--safety", type=Path, help="fresh directory for Clang checks")
    args = parser.parse_args()
    export(args.primary.resolve(), args.run.resolve(), args.out.resolve(), args.safety)


if __name__ == "__main__":
    main()
