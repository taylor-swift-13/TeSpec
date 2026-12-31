"""Replay every sharing post-entry timeout at the native bound-execution boundary."""

import argparse
import csv
import hashlib
import json
import resource
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from spectest.core import (
    _parse_qcp_config,
    _qcp_command,
    _runtime_source_digest,
    source_with_local_includes,
)
from tools.benchmark.effect_study import check, digest, read, sha, unique
from tools.benchmark.paired_admissions import audit_job

PANEL = ROOT / "paper/evidence/sharing-c-main.csv"
REASON = "execution_timeout_after_entry_proof"
ARMS = ("inline", "modular")
ORDER = ("old", "new", "new", "old")


def select(study, rows):
    """Cross-check both published arms against the original driver inventory."""
    panel = unique(rows, lambda r: (r["suite"] + "/" + r["task"], r["input"]))
    groups = unique(read(study / "manifest.json"), lambda g: g["task"])
    selected = []
    for task, group in groups.items():
        work = study / task
        check(group == read(work / "drivers.json"), "driver manifest")
        points = unique(group["inputs"], lambda p: p["id"])
        paired = "paired" in group
        if paired:
            cases = unique(read(work / "report.json")["results"], lambda r: r["id"])
            check(cases.keys() == points.keys(), "paired inputs")
        for name, point in points.items():
            row = panel.pop((task, name), None)
            check(row and point["source_sha256"] == row["source_sha256"], "panel input")
            if not paired:
                check(
                    "fallback" in group
                    and row["driver"] == "callback_main"
                    and all(row[m + "_reason"] != REASON for m in ARMS),
                    "callback",
                )
                continue
            check(
                row["driver"] == "main"
                and point["capture"] == "ok"
                and all(point[k] == row[k] for k in ("entry_sha256", "main_sha256")),
                "captured main",
            )
            for arm in ARMS:
                case = cases[name][arm]
                check(
                    (case["auto_status"], case["reason"])
                    == (row[arm], row[arm + "_reason"]),
                    "published verdict",
                )
                if case["reason"] == REASON:
                    check(case["auto_status"] == "UNKNOWN", "timeout verdict")
                    selected.append((group, name, arm))
    check(not panel and selected, "missing or empty timeout population")
    return selected


def build(binary):
    meta = read(binary.with_suffix(".build.json"))
    check(
        meta["binary_sha256"] == sha(binary)
        and meta["build_type"] == "Release"
        and not meta["source_dirty"]
        and not meta["smt_source_dirty"],
        "release",
    )
    return {
        k: meta[k]
        for k in ("binary_sha256", "sac_revision", "smt_revision", "build_type")
    }


def invocation(report, case, arm, source, spec):
    """Rebuild the archived argv from a verified job, refusing unaccounted flags."""
    job_path = Path(report["job"])
    job = read(job_path)
    config = _parse_qcp_config(job, job_path.parent, Path(report["source"]).parent)
    command = _qcp_command(config, source, job["function"], spec, source.parent / "vc")
    mode = "--concrete-instance" if arm == "inline" else "--concrete-entry"
    check(
        config.execution_strategy == arm
        and command + [mode] == case["command"]
        and not case.get("predicate_queries"),
        "original invocation",
    )
    return config, mode


def prepare(study, old_sha, group, name, arm):
    work = study / group["task"]
    audit_job(work, group, old_sha, sha)
    branches = read(work / "report.json")["branches"]
    data = {key: read(Path(branch["report"])) for key, branch in branches.items()}
    cases = {key: unique(data[key]["results"], lambda r: r["id"])[name] for key in ARMS}
    (other,) = (key for key in ARMS if key != arm)
    case, peer = cases[arm], cases[other]
    attempt = case["entry_match"]["attempts"][-1]
    proof = attempt["proof"]
    original, bound = (
        Path(attempt[k]) for k in ("original_source", "execution_source")
    )
    check(
        case["reason"] == REASON
        and attempt["reason"] == "qcp_timeout"
        and proof["certificate"] == "KERNEL_CHECKED"
        and sha(original) == attempt["original_source_sha256"]
        and bound == original.parent / "bound/input.c",
        "entry proof",
    )
    # A timed-out branch has no native receipt for the bound C unit. Verify its
    # bytes independently against the successful binding on the other branch.
    check(
        peer["entry_match"]["status"] == "MATCHED"
        and peer["entry_match"]["attempts"][-1]["proof"]["goal_sha256"]
        == proof["goal_sha256"]
        and all(
            case[k] == peer[k]
            for k in ("target_layout", "arguments", "bindings", "type_bindings")
        )
        and sha(bound)
        == peer["generated_source_sha256"]
        == sha(Path(peer["generated_source"])),
        "uncorroborated bound input",
    )
    invocation(
        data[other], peer, other, Path(peer["generated_source"]), "__tespec_bound"
    )
    config, mode = invocation(data[arm], case, arm, original, "__tespec_entry")
    source = Path(data[arm]["source"])
    prov = data[arm]["provenance"]
    included = source_with_local_includes(source, config.include_dirs)
    check(
        hashlib.sha256(included.encode()).hexdigest() == prov["included_source_sha256"]
        and _runtime_source_digest(config.qcip_root) == prov["runtime_source_sha256"],
        "included source or runtime",
    )
    check(
        attempt["execution_error"]
        == f"QCP exceeded {config.timeout_seconds:g} seconds",
        "original budget",
    )
    command = _qcp_command(
        config, Path("input.c"), data[arm]["function"], "__tespec_bound", Path("vc")
    )
    command.append(mode)
    includes = {
        f"-I{path}": f"-I<include-{i}>" for i, path in enumerate(config.include_dirs)
    }
    point = next(p for p in group["inputs"] if p["id"] == name)
    record = {
        "task": group["task"],
        "input": name,
        "arm": arm,
        "original_budget_seconds": config.timeout_seconds,
        "argv_template": ["symexec"] + [includes.get(s, s) for s in command[1:]],
        **{k: point[k] for k in ("source_sha256", "main_sha256", "entry_sha256")},
        **{k: prov[k] for k in ("included_source_sha256", "runtime_source_sha256")},
        "entry_goal_sha256": proof["goal_sha256"],
        "bound_source_sha256": sha(bound),
    }
    return record, bound.read_bytes(), command


def observation(stdout, root, arm):
    raw = json.loads(stdout)
    spec = raw["spec_test"]
    goal = root / "vc/input_goal.v"
    check(
        raw["fileName"] == str(root / "input.c")
        and spec["execution_strategy"] == arm
        and spec["completed"]
        and spec["precondition_result"] == "SAT",
        "native completion",
    )
    check(
        str(root) not in json.dumps(spec) and bytes(root) not in goal.read_bytes(),
        "path leak",
    )
    instance = spec["instance"]
    return {
        "goal_sha256": sha(goal),
        "spec_test_sha256": digest(spec),
        "instance_sha256": digest(instance),
        "native_overall": spec["overall"],
        "return_value": instance["return_value"],
        "final_cells": len(instance["final_memory"]),
        "vc_count": len(spec["vc_results"]),
    }


def trial(label, binary, budget, arm, content, command):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        (root / "input.c").write_bytes(content)
        (root / "vc").mkdir()
        args = command.copy()
        args[0] = str(binary)
        args[args.index("--input-file=input.c")] = f"--input-file={root}/input.c"
        args[args.index("--coq-output-dir") + 1] = str(root / "vc")
        result = {"version": label, "budget_seconds": budget}
        usage = resource.getrusage(resource.RUSAGE_CHILDREN)
        start = time.monotonic()
        try:
            proc = subprocess.run(
                args,
                cwd=binary.parent.parent,
                timeout=budget,
                capture_output=True,
                check=True,
            )
        except subprocess.TimeoutExpired:
            result["status"] = "TIMEOUT"
        else:
            result["status"] = "COMPLETED"
        result["wall_seconds"] = round(time.monotonic() - start, 6)
        end = resource.getrusage(resource.RUSAGE_CHILDREN)
        result["cpu_seconds"] = round(
            end.ru_utime + end.ru_stime - usage.ru_utime - usage.ru_stime, 6
        )
        if result["status"] == "COMPLETED":
            result.update(observation(proc.stdout, root, arm))
        print(label, result["status"], result["wall_seconds"], flush=True)
        return result


def compare(record, content, command, binaries, diagnostic):
    budget = record["original_budget_seconds"]
    check(diagnostic > budget, "longer diagnostic budget")

    def run(label, seconds):
        return trial(label, binaries[label], seconds, record["arm"], content, command)

    trials = [run(label, budget) for label in ORDER]
    reference = run("old", diagnostic)
    completed = [t for t in trials if t["status"] == "COMPLETED"]
    matches = None
    if reference["status"] == "COMPLETED" and any(
        t["version"] == "new" for t in completed
    ):
        matches = {
            key: all(t[key] == reference[key] for t in completed)
            for key in ("goal_sha256", "spec_test_sha256", "instance_sha256")
        }
    return {
        **record,
        "trials": trials,
        "diagnostic": reference,
        "all_completions_match_diagnostic": matches,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study", type=Path)
    parser.add_argument("--old", type=Path, required=True)
    parser.add_argument("--new", type=Path, required=True)
    parser.add_argument("--diagnostic-seconds", type=float, default=120)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    study = args.study.resolve()
    binaries = {"old": args.old.resolve(), "new": args.new.resolve()}
    builds = {k: build(b) for k, b in binaries.items()}
    baseline = read(study / "run.json")["binary_sha256"]
    check(
        baseline == builds["old"]["binary_sha256"] != builds["new"]["binary_sha256"]
        and builds["old"]["smt_revision"] == builds["new"]["smt_revision"],
        "versions",
    )
    with PANEL.open() as stream:
        rows = list(csv.DictReader(stream))
    selected = select(study, rows)
    records = [
        compare(*prepare(study, baseline, *case), binaries, args.diagnostic_seconds)
        for case in selected
    ]
    check(builds == {k: build(b) for k, b in binaries.items()}, "binary changed")
    report = {
        "schema": "tespec-sharing-permission-cost/v1",
        "panel": str(PANEL.relative_to(ROOT)),
        "panel_sha256": sha(PANEL),
        "panel_inputs": len(rows),
        "selection": REASON,
        "native_scope": "bound invocation only, fresh directories, serial ABBA",
        "builds": builds,
        "cases": records,
    }
    args.output.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
