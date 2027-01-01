"""Cross two QCP executors with two versions of the imported-lemma planner.

Select from an earlier, hint-free C-main run before inspecting new outcomes.
Other Python modules, drivers, budgets and logical libraries stay fixed.
"""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PLANNER = "auto_spatial_rules.py"
ORDER = ("prior", "executor", "planner", "both")


def read(path):
    return json.loads(path.read_bytes())


def digest(data):
    return hashlib.sha256(data).hexdigest()


def check(condition, message):
    if not condition:
        raise ValueError(message)


def records(root, task):
    report = read(root / task / "report.json")
    (result,) = report["results"]
    (raw,) = read(Path(report["branches"]["modular"]["report"]))["results"]
    check(result["same_entry"], f"different arm entries for {task}")
    return result, raw


def cohort(prior, manifest):
    """Every inline success with an open modular proof and a local implication."""
    check(read(prior / "run.json")["without_hints"], "expected a hint-free baseline")
    selected = {}
    for item in read(manifest):
        task = "qcp/" + str(item["id"])
        driver = read(prior / task / "drivers.json")
        if "fallback" in driver:
            continue
        result = read(prior / task / "report.json")["results"][0]
        if (
            result["inline"]["auto_status"] != "PASS"
            or result["modular"]["reason"] != "residual_vc_requires_proof"
        ):
            continue
        _, raw = records(prior, task)
        if any(v["kind"] == "which_implies" for v in raw["vc_results"]):
            selected[task] = item
    check(selected, "empty local implication cohort")
    return selected


def signature(root, task):
    (entry,) = read(root / task / "drivers.json")["inputs"]
    result, _ = records(root, task)
    instance = result["instance"]
    check(instance["complete"], f"missing concrete exit for {task}")
    memory = sorted(instance["final_memory"], key=lambda c: (c["address"], c["type"]))
    return {
        **{k: entry[k] for k in ("source_sha256", "main_sha256", "entry_sha256")},
        "exit_sha256": digest(
            json.dumps([instance["return_value"], memory], sort_keys=True).encode()
        ),
    }


def stage(where, planner):
    where.mkdir()
    for name in ("tools", "spectest"):
        shutil.copytree(
            ROOT / name,
            where / name,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
        )
    for name in ("runtime", "bin"):
        (where / name).symlink_to(ROOT / name, target_is_directory=True)
    shutil.copyfile(planner, where / "spectest" / PLANNER)


def study(args):
    prior, out = args.prior, args.out
    tasks = cohort(prior, args.qcp)
    fixed = {k: signature(prior, k) for k in tasks}
    out.mkdir(parents=True, exist_ok=False)
    manifest = out / "cohort.json"
    manifest.write_text(json.dumps(list(tasks.values())))
    current = ROOT / "spectest" / PLANNER
    stage(out / "previous", args.old_planner)
    stage(out / "current", current)
    old_binary = digest(args.old_binary.read_bytes())
    check(
        old_binary == read(prior / "run.json")["binary_sha256"],
        "unexpected baseline executor",
    )
    data = {
        "cohort": fixed,
        "baseline_manifest_sha256": digest((prior / "manifest.json").read_bytes()),
        "executor_sha256": [old_binary, digest(args.binary.read_bytes())],
        "planner_sha256": [digest(p.read_bytes()) for p in (args.old_planner, current)],
        "runs": [],
    }
    for i, name in enumerate(ORDER + ORDER[::-1]):
        new_planner, new_exec = (
            name in ("planner", "both"),
            name in ("executor", "both"),
        )
        binary = args.binary if new_exec else args.old_binary
        source = out / ("current" if new_planner else "previous")
        directory = out / f"{i}-{name}"
        check(
            digest((source / "spectest" / PLANNER).read_bytes())
            == data["planner_sha256"][new_planner],
            "planner changed",
        )
        start = time.monotonic()
        subprocess.run(
            [
                sys.executable,
                "-B",
                str(source / "tools/benchmark/main_study.py"),
                str(directory),
                "--qcp",
                str(manifest),
                "--without-hints",
                "--binary",
                str(binary),
                "--runtime",
                str(args.runtime),
                "--workers",
                "1",
            ],
            cwd=source,
            env=dict(
                os.environ, SAC_SYMEXEC=str(binary), TESPEC_TEST_EXECUTOR=str(binary)
            ),
            check=True,
        )
        elapsed = time.monotonic() - start
        check(
            read(directory / "run.json")["binary_sha256"]
            == data["executor_sha256"][new_exec],
            "executor changed",
        )
        rows = {}
        for task, fingerprint in fixed.items():
            check(
                signature(directory, task) == fingerprint,
                f"input or exit changed for {task}",
            )
            result, raw = records(directory, task)
            rows[task] = {
                "inline": result["inline"]["auto_status"],
                "modular": result["modular"]["auto_status"],
                "paired": result["status"],
                "goals_sha256": raw["vc"]["immutable_sha256"]["goal"],
                "remaining": [
                    v["proof_roots"]
                    for v in raw["vc_results"]
                    if v["status"] == "UNKNOWN"
                ],
            }
        trial = {"version": name, "seconds": round(elapsed, 3), "observations": rows}
        data["runs"].append(trial)
        print(
            i, name, round(elapsed, 2), [r["paired"] for r in rows.values()], flush=True
        )
        (out / "progress.json").write_text(json.dumps(data, indent=2) + "\n")
    summarize(data)
    (out / "progress.json").rename(out / "partition.json")


def summarize(data):
    """Check that changing the planner alone leaves all generated goals fixed."""
    runs = data["runs"]
    check(
        tuple(r["version"] for r in runs) == ORDER + ORDER[::-1], "unexpected run order"
    )
    goals = {}
    for trial in runs:
        name, observations = trial["version"], trial["observations"]
        check(
            trial["seconds"] > 0 and observations.keys() == data["cohort"].keys(),
            "missing trial",
        )
        for task, row in observations.items():
            group = (name in ("executor", "both"), task)
            key = row["goals_sha256"]
            check(
                key and goals.setdefault(group, key) == key,
                f"different original goals for {task}",
            )
            check(
                row["inline"] == "PASS" and row["paired"] == row["modular"],
                "arm mismatch",
            )
            check(
                row["modular"] == ("UNKNOWN" if row["remaining"] else "PASS"),
                "root mismatch",
            )
        print(
            name,
            "joint passes",
            sum(x["paired"] == "PASS" for x in observations.values()),
            "remaining modular obligations",
            sum(len(x["remaining"]) for x in observations.values()),
        )


def audit(data, evidence):
    import csv

    check(
        read(evidence / "discharge.json")["binary_sha256"] == data["executor_sha256"],
        "different executor releases",
    )
    check(
        data["planner_sha256"][1] == digest((ROOT / "spectest" / PLANNER).read_bytes()),
        "different planner",
    )
    for series in ("bridges", "discharge"):
        with (evidence / f"{series}-c-main.csv").open() as stream:
            inputs = {
                "qcp/" + r["task"]: r
                for r in csv.DictReader(stream)
                if r["suite"] == "qcp"
            }
        for task, entry in data["cohort"].items():
            row = inputs[task]
            check(
                all(
                    row[k] == entry[k]
                    for k in ("main_sha256", "source_sha256", "entry_sha256")
                ),
                "different C input",
            )
            if series == "bridges":
                check(
                    row["inline"] == "PASS"
                    and row["modular"] == "UNKNOWN"
                    and row["modular_reason"] == "residual_vc_requires_proof",
                    "ineligible baseline",
                )
    summarize(data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run")
    for key in (
        "prior",
        "qcp",
        "old-binary",
        "binary",
        "runtime",
        "old-planner",
        "out",
    ):
        run.add_argument("--" + key, type=lambda p: Path(p).resolve(), required=True)
    verify = commands.add_parser("audit")
    verify.add_argument("--evidence", type=Path, default=ROOT / "paper/evidence")
    args = parser.parse_args()
    if args.command == "audit":
        audit(read(args.evidence / "discharge-partition.json"), args.evidence)
    else:
        study(args)
