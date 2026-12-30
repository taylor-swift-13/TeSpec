"""Replay the frozen QCP-only corpus, independently of the paired experiment."""

import argparse
import csv
import hashlib
import json
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SUITE = ROOT / "regression/qcp-401"
ACTIVE = ROOT / "regression/qcp-398"
EXAMPLES = ROOT.parent / "sac_c_parser/examples"
sys.path.insert(0, str(ROOT))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_suite(folder=SUITE):
    manifest = json.loads((folder / "manifest.json").read_bytes())
    cases = folder / "cases.csv"
    if (
        manifest["schema"] != "tespec-qcp-regression/v1"
        or sha(cases) != manifest["cases_sha256"]
    ):
        raise ValueError("Invalid QCP regression manifest or modified roster")
    with cases.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    if (
        len({int(x["id"]) for x in rows}) != 401
        or len(rows) != 401
        or len({(x["source"], x["function"], x["spec"]) for x in rows}) != 401
        or {x["source"] for x in rows} != manifest["include_dirs"].keys()
        or any(
            x["complete"] not in ("0", "1")
            or len(x["trace_sha256"]) != 64 * int(x["complete"])
            for x in rows
        )
    ):
        raise ValueError("Expected 401 distinct QCP targets with baseline traces")
    return manifest, rows


def active_suite():
    """Use the reference index as the current roster. Keep the archived IDs."""
    manifest, rows = load_suite()
    refs = json.loads((ACTIVE / "references.json").read_bytes())
    selected = [r for r in rows if r["id"] in refs]
    if len(selected) != 398 or len(selected) != len(refs):
        raise ValueError("Invalid active QCP reference roster")
    return dict(manifest, suite=ACTIVE.name), selected, refs


def fixed_job(job, reference):
    """Pin the complete bind and the same resource bounds in both modes."""
    if (
        not isinstance(reference, dict)
        or "bind" not in reference
        or reference.keys() - {"bind", "loop_unroll_limit", "timeout_seconds"}
    ):
        raise ValueError("Expected exactly one QCP binding")
    bind = reference["bind"]
    if (
        not isinstance(bind, dict)
        or bind.get("id") != "reference"
        or set(bind) - {"id", "args", "values", "types", "memory", "externals"}
    ):
        raise ValueError("A fixed reference cannot change the target")
    for key in ("loop_unroll_limit", "timeout_seconds"):
        if key in reference:
            value = reference[key]
            if type(value) is not int or value <= 0:
                raise ValueError(f"Expected a positive {key}")
            job["qcp"][key] = value
    job["binds"] = [bind]
    from spectest import core
    from spectest.concrete_memory import Memory

    (case,) = core._job_bind_cases(job)
    if any(
        core._is_symbolic_binding(x)
        for group in (case.arguments, case.values)
        for x in group.values()
    ):
        raise ValueError("A fixed input cannot be symbolic")
    if case.memory is not None:
        Memory.from_binding(32, case.memory)


def resolve(roots, key):
    prefix, _, rel = key.partition("/")
    root = roots[prefix].resolve()
    path = (root / rel).resolve()
    if not path.is_relative_to(root):
        raise ValueError(f"Outside example directory: {key}")
    return path


def prepare(manifest, rows, examples, binary, runtime):
    roots = {"sac": examples, "qcp": ROOT / "runtime/qcip/QCP_examples"}
    needed = {row["source"].split("/")[0] for row in rows}
    for key, digest in manifest["files"].items():
        if key.split("/")[0] in needed:
            path = resolve(roots, key)
            if not path.is_file() or sha(path) != digest:
                raise ValueError(f"Missing or changed regression input: {path}")
    tasks = []
    for row in rows:
        key = row["source"]
        if key not in manifest["files"]:
            raise ValueError(f"Missing source fingerprint: {key}")
        includes = [resolve(roots, k) for k in manifest["include_dirs"][key]]
        if not all(p.is_dir() for p in includes):
            raise ValueError(f"Missing include directories for {key}")
        job = {
            "source": str(resolve(roots, key)),
            "function": row["function"],
            "spec": row["spec"] or None,
            "binds": [{"id": "auto"}],
            "qcp": dict(
                {k: v for k, v in manifest["qcp"].items() if k != "vc_scope"},
                binary=str(binary.resolve()),
                qcip_root=str(runtime.resolve()),
                include_dirs=list(map(str, includes)),
            ),
        }
        tasks.append((row, job))
    return tasks


def trace_digest(result):
    instance = dict(result.get("instance") or {})
    for key in ("initial_memory", "final_memory"):
        if instance.get(key):
            instance[key] = sorted(instance[key], key=lambda x: x["address"])
    trace = [
        result.get(key) for key in ("arguments", "bindings", "type_bindings", "spec")
    ]
    if result.get("externals"):
        trace.append(result["externals"])
    data = json.dumps([*trace, instance], sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(data.encode()).hexdigest()


def entry_digest(result):
    instance = result.get("instance") or {}
    if (
        result.get("precondition_result") != "SAT"
        or not instance.get("entry_branch")
        or instance.get("initial_memory") is None
    ):
        return ""
    data = [
        result.get(key)
        for key in ("arguments", "bindings", "type_bindings", "spec", "target_layout")
    ]
    if result.get("externals"):
        data.append(result["externals"])
    data.extend(
        [
            instance["entry_branch"],
            sorted(instance["initial_memory"], key=lambda x: x["address"]),
        ]
    )
    return hashlib.sha256(
        json.dumps(data, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def compare(row, result, execution="inline"):
    inline = execution == "inline"
    entry = entry_digest(result)
    complete = (result.get("instance") or {}).get("complete") is True
    status = result["status"]
    trace = trace_digest(result) if complete else ""
    changed = inline and bool(row["trace_sha256"]) and trace != row["trace_sha256"]
    baseline = row["status"] if inline else None
    regression = (
        changed
        or status not in {"PASS", "FAIL", "UNKNOWN"}
        or (inline and baseline != "UNKNOWN" and baseline != status)
        or (inline and status == "PASS" and not complete)
        or (not inline and (complete or (status == "PASS" and not entry)))
    )
    return {
        "id": int(row["id"]),
        "baseline": baseline,
        "status": status,
        "complete": complete,
        "entry_sha256": entry,
        "modeled": bool((result.get("instance") or {}).get("external_calls")),
        "reason": result.get("reason"),
        "trace_sha256": trace,
        "changed_trace": changed,
        "regression": regression,
    }


def pair_runs(inline, modular, rows):
    """Join two fresh runs using the frozen IDs and observed entry fingerprints."""
    tables = []
    identity = None
    for folder, execution in ((inline, "inline"), (modular, "modular")):
        summary = json.loads((folder / "summary.json").read_bytes())
        records = json.loads((folder / "comparison.json").read_bytes())
        current = (
            summary["binary_sha256"],
            summary.get("references_sha256"),
            summary.get("min_timeout_seconds"),
        )
        if (
            summary["execution"] != execution
            or (identity is not None and identity != current)
            or any(
                summary.get(k) is not (execution == "modular")
                for k in ("call_vc", "assertion_vc")
                if k in summary
            )
            or summary["manifest_sha256"] != sha(SUITE / "manifest.json")
            or len(rows) != len(records)
            or len(rows) != summary["selected"]
            or [int(r["id"]) for r in rows] != [r["id"] for r in records]
        ):
            raise ValueError(
                "Mismatched executor, strategy, inputs, budget or QCP targets"
            )
        identity = current
        tables.append(records)
    for target, a, b in zip(rows, *tables, strict=True):
        left, right = a["entry_sha256"], b["entry_sha256"]
        if left and right:
            pairing = "same" if left == right else "different"
        else:
            pairing = "inline_only" if left else "modular_only" if right else "neither"
        yield {
            **{k: target[k] for k in ("id", "source", "function", "spec")},
            "baseline": target["status"],
            "baseline_complete": target["complete"],
            "inline": a["status"],
            "inline_complete": int(a["complete"]),
            "inline_modeled": int(a["modeled"]),
            "inline_reason": a["reason"],
            "changed_trace": int(a["changed_trace"]),
            "modular": b["status"],
            "modular_reason": b["reason"],
            "entry": pairing,
            "inline_entry_sha256": left,
            "modular_entry_sha256": right,
            "inline_trace_sha256": a["trace_sha256"],
        }


def write(path, data):
    path.write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def run_one(task):
    from spectest.core import run_job

    row, job, output = task
    folder = output / "runs" / row["id"]
    folder.mkdir(parents=True)
    path = folder / "job.json"
    write(path, job)
    try:
        report = run_job(path, folder, backend="auto")
        (result,) = report["results"]
        if job.get("binds") and job["binds"][0].get("id") != "auto":
            (bind,) = job["binds"]
            if result.get("spec") != job.get("spec"):
                raise ValueError("fixed replay selected a different specification")
            if (
                result.get("generated_inputs") != []
                or any(
                    result.get(k) != bind.get(v, {})
                    for k, v in (
                        ("arguments", "args"),
                        ("bindings", "values"),
                        ("type_bindings", "types"),
                    )
                )
                or result.get("externals") != bind.get("externals")
            ):
                raise ValueError("fixed binding changed or was automatically completed")
        return compare(row, result, job["qcp"]["execution"])
    except Exception as error:  # noqa: BLE001 - report all independent jobs, including failures.
        return compare(
            row, {"status": "ERROR", "reason": str(error)}, job["qcp"]["execution"]
        )


def differences(records, mode):
    """Verify both successes and reproducible counterexamples or unknowns."""
    with (ACTIVE / "results.csv").open(encoding="utf-8", newline="") as stream:
        published = {int(row["id"]): row for row in csv.DictReader(stream)}
    changed = []
    for record in records:
        row = published[record["id"]]
        if (
            record["status"] != row[mode]
            or record["entry_sha256"] != row[mode + "_entry_sha256"]
            or (
                mode == "inline"
                and record["trace_sha256"] != row["inline_trace_sha256"]
            )
        ):
            changed.append(record["id"])
    return changed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument(
        "--check", action="store_true", help="Verify sources without running QCP"
    )
    action.add_argument("--output", type=Path, help="Run in a new, empty destination")
    action.add_argument(
        "--pair",
        type=Path,
        nargs=2,
        metavar=("INLINE", "MODULAR"),
        help="Compare two result directories as CSV on stdout",
    )
    parser.add_argument(
        "--examples",
        type=Path,
        default=EXAMPLES,
        help="External sac examples directory",
    )
    parser.add_argument("--binary", type=Path, default=ROOT / "bin/tespec-symexec")
    parser.add_argument("--runtime", type=Path, default=ROOT / "runtime/qcip")
    parser.add_argument(
        "--id",
        type=int,
        action="append",
        help="Restrict to original job ID (repeatable)",
    )
    parser.add_argument("--execution", choices=("inline", "modular"), default="inline")
    parser.add_argument("--jobs", type=int, default=1)
    parser.add_argument(
        "--schedule-from", type=Path, help="Start longer tasks first using a prior output directory"
    )
    parser.add_argument(
        "--min-timeout-seconds",
        type=int,
        help="Raise the native time limit for a replay without modifying its inputs",
    )
    parser.add_argument(
        "--verify",
        action="store_true",
        help="Compare fixed verdicts and observations with the published runs",
    )
    parser.add_argument(
        "--fixed",
        action="store_true",
        help="Use the single frozen QCP binding for each target",
    )
    args = parser.parse_args()
    if args.verify and not (args.fixed and args.output):
        parser.error("--verify requires --fixed and --output")
    if args.min_timeout_seconds is not None and (
        args.min_timeout_seconds < 1 or not args.output
    ):
        parser.error("--min-timeout-seconds requires a positive value and --output")
    index = ACTIVE / "references.json"
    reference_digest = sha(index) if args.fixed else None
    manifest, rows, refs = active_suite()
    if args.id is not None:
        selected = set(args.id)
        rows = [r for r in rows if int(r["id"]) in selected]
        if len(rows) != len(selected):
            parser.error("Unknown QCP job ID")
    if args.pair:
        try:
            records = list(pair_runs(*args.pair, rows))
        except (KeyError, OSError, ValueError) as error:
            parser.error(str(error))
        writer = csv.DictWriter(sys.stdout, fieldnames=records[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(records)
        return int(any(r["entry"] == "different" for r in records))
    if args.jobs < 1:
        parser.error("--jobs must be positive")
    try:
        tasks = prepare(manifest, rows, args.examples, args.binary, args.runtime)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    try:
        for row, job in tasks:
            if args.fixed:
                fixed_job(job, refs[row["id"]])
            if args.min_timeout_seconds is not None:
                job["qcp"]["timeout_seconds"] = max(
                    job["qcp"]["timeout_seconds"], args.min_timeout_seconds
                )
            job["qcp"]["execution"] = args.execution
        if args.verify:
            summary = json.loads((ACTIVE / "results.json").read_bytes())
            if summary["references_sha256"] != reference_digest or summary[
                "results_sha256"
            ] != sha(ACTIVE / "results.csv"):
                parser.error("Modified fixed inputs or expected results")
    except (OSError, ValueError, KeyError) as error:
        parser.error(str(error))
    if args.check:
        print(f"Verified {len(tasks)} QCP regression jobs")
        return 0
    output = args.output.resolve()
    if output.exists() or not args.binary.is_file() or not args.runtime.is_dir():
        parser.error("Use a new output directory and an installed binary and runtime")
    output.mkdir(parents=True)
    # Start long-budget jobs early while preserving manifest order in the report.
    scheduled = sorted(
        tasks, key=lambda pair: pair[1]["qcp"].get("timeout_seconds", 0), reverse=True
    )
    if args.schedule_from:
        seconds = {
            f.parent.name: json.loads(f.read_bytes())["summary"]["duration_seconds"]
            for f in args.schedule_from.glob("runs/*/report.json")
        }
        scheduled.sort(key=lambda pair: -seconds.get(str(pair[0]["id"]), 0))
    with ProcessPoolExecutor(args.jobs) as pool:
        by_id = {
            r["id"]: r
            for r in pool.map(run_one, [(row, job, output) for row, job in scheduled])
        }
    results = [by_id[int(row["id"])] for row, _ in tasks]
    if args.fixed and sha(index) != reference_digest:
        parser.error("Fixed inputs changed during replay")
    summary = {
        "suite": manifest["suite"],
        "selected": len(results),
        "references_sha256": reference_digest,
        "min_timeout_seconds": args.min_timeout_seconds,
        "execution": args.execution,
        "call_vc": args.execution == "modular",
        "assertion_vc": args.execution == "modular",
        "entry": sum(bool(r["entry_sha256"]) for r in results),
        "modeled_complete": sum(r["complete"] and r["modeled"] for r in results),
        "binary_sha256": sha(args.binary),
        "manifest_sha256": sha(SUITE / "manifest.json"),
        "statuses": dict(Counter(r["status"] for r in results)),
        "complete": sum(r["complete"] for r in results),
        "changes": [r["id"] for r in results if r["status"] != r["baseline"]]
        if args.execution == "inline"
        else None,
        "changed_traces": [r["id"] for r in results if r["changed_trace"]],
        "regressions": [r["id"] for r in results if r["regression"]],
    }
    if args.verify:
        summary["differences"] = differences(results, args.execution)
    write(output / "summary.json", summary)
    write(output / "comparison.json", results)
    print(json.dumps(summary))
    if args.fixed:
        return int(
            bool(summary.get("differences"))
            or any(r["status"] not in {"PASS", "FAIL", "UNKNOWN"} for r in results)
        )
    return int(bool(summary["regressions"]))


if __name__ == "__main__":
    sys.exit(main())
