"""Isolate dependency, entry or residual compilation reuse on fresh C mains.

Each arm starts one fresh process. Its ordinary inline and modular tasks share
the same dependency setting. Repetitions reverse arm order to balance warm-up.
The portable JSON includes only digests, counts and verdicts. Detailed evidence
is retained beside it in a fresh directory with the same stem.
"""

import argparse
import csv
import json
import multiprocessing
import os
import platform
import subprocess
import sys
from collections import Counter
from contextlib import nullcontext
from functools import partial
from hashlib import sha256
from pathlib import Path
from statistics import median
from threading import Lock
from time import monotonic
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from spectest import coq_objects, goal_module
from spectest import paired_entry as paired
from spectest.auto_original_arm import (
    _GROUND_MODULES,
    _RUNTIME_PRELUDE,
    _decision_compiler,
)
from spectest.auto_route import DEFAULT_ROCQ_TIMEOUT_MS
from tools.benchmark import main_study as study

PROBES = {"Visibility", "TeSpecLayoutCheck", "TeSpecInspectOpaqueImports"}


def digest(value):
    return sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


class Switch:
    """Constrain the context variable at the point each worker enters Auto."""

    def __init__(self, enabled):
        self.original = coq_objects.enabled
        self.enabled = enabled

    def set(self, value):
        return self.original.set(value and self.enabled)

    def reset(self, token):
        self.original.reset(token)

    def get(self):
        return self.original.get() and self.enabled


def category(command):
    if not isinstance(command, (list, tuple)) or not command:
        return None
    if not any(Path(str(s)).name in ("coqc", "coqc.exe") for s in command[:5]):
        return None
    unit = Path(command[-1])
    if unit.suffix != ".v":
        return "compiler_query"
    if unit.stem in ("input_goal", goal_module.WRAPPER):
        return "goal"
    if unit.stem in PROBES:
        return "namespace_probe"
    if unit.stem in _GROUND_MODULES:
        return "proof_library"
    return "definition"


class Meter:
    def __init__(self):
        self.calls = Counter()
        self.goals = Counter()
        self.run = subprocess.run
        self.lock = Lock()

    def __call__(self, command, *args, **kwargs):
        kind = category(command)
        if not kind:
            return self.run(command, *args, **kwargs)
        goal = None
        if kind == "goal":
            # Hash the exact compiler input, including the attempted proof.
            path = Path(kwargs.get("cwd") or ".") / command[-1]
            if path.stem == "input_goal" and path.read_bytes().rstrip().endswith(b"End VC_Correct."):
                kind = "declaration"
            else:
                goal = study.sha(path)
        outcome = "exception"
        try:
            result = self.run(command, *args, **kwargs)
            outcome = result.returncode
            return result
        except subprocess.CalledProcessError as error:
            outcome = error.returncode
            raise
        finally:
            with self.lock:
                self.calls[kind] += 1
                if goal:
                    self.goals[f"{goal}/{outcome}"] += 1


def source_identity(pair):
    """Validate relocated source bytes before removing the unique staging path."""
    from spectest import core
    from tools.benchmark.effects_comparison import check_prepared_source, read

    job = read(Path(pair["job"]))
    prov = pair["provenance"]
    source = Path(job["source"])
    if study.sha(source) == prov["source_sha256"]:
        return prov
    check_prepared_source(job, pair)
    directory = Path(pair["branches"]["inline"]["report"]).parents[1] / "layout"
    staged = read(directory / "job.json")
    if staged.get("spec_file"):
        raise ValueError("cannot compare relocated sidecar specs")
    active = Path(staged["source"])
    src = core.read_source_text(active)
    cfg = core._parse_qcp_config(staged, directory, active.parent)
    includes = core.source_with_local_includes(
        active, cfg.include_dirs, primary_source=src
    )
    if sha256(includes.encode()).hexdigest() != prov["included_source_sha256"]:
        raise ValueError("changed expanded source")

    def fingerprint(text):
        return sha256(
            text.replace(str(directory / "frontend"), "@checked-frontend@").encode()
        ).hexdigest()

    return dict(
        prov,
        source_sha256=study.sha(source),
        relocated_source_sha256=fingerprint(src),
        included_source_sha256=fingerprint(includes),
    )


def entry_script(attempt):
    """Reconstruct the exact Coq compiler input from a checked entry receipt."""
    proof = attempt["proof"]
    manifest = Path(attempt["original_manifest"])
    vc = json.loads(manifest.read_bytes())
    raw = Path(vc["files"]["goal"]).read_bytes()
    suffix = proof["proof_program"].encode()
    if (
        proof["certificate"] != "KERNEL_CHECKED"
        or not proof["proof_roots"]
        or proof["manifest_sha256"] != study.sha(manifest)
        or not sha256(raw).hexdigest() == proof["goal_sha256"] == vc["immutable_sha256"]["goal"]
        or proof["proof_program_sha256"] != sha256(suffix).hexdigest()
    ):
        raise ValueError("unbound entry proof")
    return sha256(raw + suffix + f"\nRequire {_RUNTIME_PRELUDE}.\n".encode()).hexdigest()


def observations(trial, proof_ms=DEFAULT_ROCQ_TIMEOUT_MS, *, receipts=None):
    key = trial["task"]
    if any(p.get("capture") != "ok" for p in trial["inputs"]):
        raise ValueError(f"incomplete C main capture for {key}")
    if "report" not in trial.get("paired", {}):
        raise ValueError(f"missing paired report for {key}: {trial.get('paired')}")
    pair = json.loads(Path(trial["paired"]["report"]).read_bytes())
    arms = {
        name: json.loads(Path(pair["branches"][name]["report"]).read_bytes())
        for name in ("inline", "modular")
    }
    if any(a["vc_policy"]["rocq_timeout_ms"] != proof_ms for a in arms.values()):
        raise ValueError("changed proof budget")
    rows = []
    for i, (point, case) in enumerate(
        zip(trial["inputs"], pair["results"], strict=True)
    ):
        if (
            case["id"] != point["id"]
            or not case["same_entry"]
            or case["status"] not in ("PASS", "FAIL", "UNKNOWN")
        ):
            raise ValueError(f"incomparable execution {key}/{point['id']}")
        record = {
            k: case[k] for k in ("id", "status", "inline", "modular", "same_entry")
        }
        record["main_sha256"] = point["main_sha256"]
        record["entry_sha256"] = point["entry_sha256"]
        record["instance_sha256"] = digest(case["instance"])
        if receipts is not None:
            driver = Path(point["driver"])
            if (study.sha(driver) != point["main_sha256"]
                    or study.sha(driver.with_name("entry.json")) != point["entry_sha256"]):
                raise ValueError("changed main or captured input")
        for name, arm in arms.items():
            result = arm["results"][i]
            if result["id"] != point["id"]:
                raise ValueError("arm input order changed")
            if receipts is not None:
                native = json.loads(Path(result["stdout"]).read_bytes())["spec_test"]
                record[name]["native_vcs_sha256"] = digest(native["vc_results"])
                record[name]["execution_sha256"] = digest(
                    [result[k] for k in ("arguments", "bindings", "type_bindings", "spec", "instance")]
                )
                entry = result.get("entry_match", {})
                if entry.get("status") == "MATCHED" and (a := entry["attempts"][-1]).get("proof"):
                    script = entry_script(a)
                    record[name]["entry_script_sha256"] = script
                    receipts.append({
                        "task": key, "input": point["id"], "arm": name, "script": script,
                        "sharing": a["proof"]["compiler"].get("paired_entry"),
                    })
            if vc := result.get("vc"):
                frozen = vc["immutable_sha256"]["goal"]
                if study.sha(Path(vc["files"]["goal"])) != frozen:
                    raise ValueError("changed frozen VC declarations")
                record[name]["goal_sha256"] = frozen
            route = result.get("auto_route", {})
            record[name]["vcs"] = [
                [v.get(k) for k in ("vc_index", "status", "certificate")]
                for v in route.get("results", [])
            ]
        rows.append(record)
    source = source_identity(pair)
    return {
        "provenance": {
            k: source[k]
            for k in (
                "source_sha256",
                "included_source_sha256",
                "relocated_source_sha256",
                "spec_sha256",
                "runtime_source_sha256",
                "binary_sha256",
            )
            if k in source
        },
        "cases": rows,
    }


def cpu():
    t = os.times()
    return t.user + t.system + t.children_user + t.children_system


def arm(enabled, groups, folder, proof_ms=DEFAULT_ROCQ_TIMEOUT_MS, paired_entry=False,
        paired_requests=False):
    folder.mkdir()
    meter = Meter()
    current = paired.current
    prove = paired.Admissions.prove
    refusals = []

    def observe(group, mode, key, deadline, compile_checked):
        value, owner = prove(group, mode, key, deadline, compile_checked)
        if isinstance(value, paired.Refusal):
            label, request, _, _, _, _, program, _, _ = key
            if label != "paired_projection" or not isinstance(request, paired.Projection):
                raise ValueError("only a read-only quotation can share a refusal")
            # A refusal has no proof artifact. Identify the exact failed
            # compiler invocation at both consumers of this job's request.
            refusals.append({
                "task": task, "kind": "refusal", "arm": mode,
                "marker": {
                    "owner": owner, "shared": owner != mode,
                    "request_sha256": sha256(repr(key).encode()).hexdigest(),
                    "program_sha256": program.hex(),
                    "diagnostic_sha256": digest([value.index, value.detail]),
                },
            })
        return value, owner

    def select(request=None):
        if request is None:
            return current() if paired_requests or (paired_entry and enabled) else None
        return current(request) if paired_requests and enabled else None

    started, before = monotonic(), cpu()
    with (
        # Vary one feature only. Dependency reuse stays at its production
        # setting when measuring the two arms' shared Require.
        patch.object(paired, "current", select),
        patch.object(paired.Admissions, "prove", observe) if paired_requests else nullcontext(),
        nullcontext() if paired_entry or paired_requests else patch.object(coq_objects, "enabled", Switch(enabled)),
        patch.object(study, "run_job", partial(study.run_job, rocq_timeout_ms=proof_ms)),
        patch.object(subprocess, "run", meter),
    ):
        trials = []
        for group in groups:
            task = group[0]
            trials.append(study.trial(group, out=folder))
    metrics = {
        "enabled": enabled,
        "wall_seconds": round(monotonic() - started, 6),
        "cpu_seconds": round(cpu() - before, 6),
        "coqc": dict(sorted(meter.calls.items())),
    }
    receipts = [] if paired_entry or paired_requests else None
    evidence = {
        "results": {t["task"]: observations(t, proof_ms, receipts=receipts) for t in trials},
        "goal_compile_multiset": dict(sorted(meter.goals.items())),
    }
    if paired_entry:
        metrics.update(pid=os.getpid(), entries=receipts)
    if paired_requests:
        metrics.update(pid=os.getpid(), requests=requests(trials) + refusals)
    study.save(folder / "metrics.json", dict(metrics, **evidence))
    return metrics, evidence


def requests(trials):
    """Collect residual requests at their respective consumer sites."""
    items = []
    for trial in trials:
        pair = json.loads(Path(trial["paired"]["report"]).read_bytes())
        for mode, info in pair["branches"].items():
            for case in json.loads(Path(info["report"]).read_bytes())["results"]:
                markers = [("projection", case["support"].get("paired_projection"))]
                for row in case["auto_route"]["results"]:
                    path = Path(row["artifact"])
                    if study.sha(path) != row["sha256"]:
                        raise ValueError("changed decision receipt")
                    record = json.loads(path.read_bytes())
                    markers.append(("original", record.get("compiler", {}).get("paired_original")))
                for kind, marker in markers:
                    if marker:
                        items.append({"task": trial["task"], "arm": mode, "input": case["id"],
                                          "kind": kind, "marker": marker})
    return items


def request_cost(samples):
    """Reconcile each saved invocation by source bytes and compiler exit code."""
    if len(samples) != 4 or len({m["pid"] for m in samples}) != 4:
        raise ValueError("need four fresh workers")
    summary = timed_series(samples)
    baseline = Counter(samples[0]["goal_compile_multiset"])
    for m in samples:
        if bool(m["requests"]) != m["enabled"]:
            raise ValueError("wrong request sharing policy")
        used, owners = Counter(), Counter()
        identities = set()
        for row in m["requests"]:
            marker = row["marker"]
            if marker["shared"] != (row["arm"] != marker["owner"]):
                raise ValueError("wrong request owner")
            refused = row["kind"] == "refusal"
            if refused != ("diagnostic_sha256" in marker):
                raise ValueError("wrong compiler outcome")
            script = marker["program_sha256"] + ("/1" if refused else "/0")
            if marker["shared"]:
                used[script] += 1
            else:
                owners[script] += 1
                identities.add((row["task"], row["kind"], digest(marker)))
        for row in m["requests"]:
            owner = dict(row["marker"], shared=False)
            if (row["task"], row["kind"], digest(owner)) not in identities:
                raise ValueError("missing matching compiler transcript")
        actual = Counter(m["goal_compile_multiset"])
        if owners - actual or actual + used != baseline:
            raise ValueError("unexplained change in compilation")
        times = summary["times"]["enabled" if m["enabled"] else "disabled"]
        times.setdefault("shared_requests", []).append(used.total())
    return summary


def compare(samples):
    _, baseline = samples[0]
    if not baseline["goal_compile_multiset"]:
        raise ValueError("no original goals compiled")
    if any(evidence != baseline for _, evidence in samples):
        raise ValueError("C inputs, results or original goal compilations changed")
    summary = {}
    for enabled in (False, True):
        rows = [s for s, _ in samples if s["enabled"] == enabled]
        if not rows or any(r["coqc"] != rows[0]["coqc"] for r in rows):
            raise ValueError("inconsistent compiler counts across repetitions")
        counts = rows[0]["coqc"]
        summary["enabled" if enabled else "disabled"] = {
            "median_wall_seconds": median(r["wall_seconds"] for r in rows),
            "median_cpu_seconds": median(r["cpu_seconds"] for r in rows),
            "auxiliary_compiles": sum(
                counts.get(k, 0)
                for k in ("definition", "proof_library", "namespace_probe", "declaration")
            ),
            "coqc": counts,
        }
    return {
        "samples": [s for s, _ in samples],
        "summary": summary,
        "goal_compile_multiset_sha256": digest(baseline["goal_compile_multiset"]),
        "results": baseline["results"],
    }


def proof_sample(k):
    """Use the previous run to sample proof-bearing jobs without timing filters."""
    from tools.benchmark.effect_study import SUITES

    selected = []
    populations = {}
    for suite, folder in SUITES.items():
        path = ROOT / folder / "effects.csv"
        with path.open() as table:
            eligible = {
                suite + "/" + r["task"]
                for r in csv.DictReader(table)
                if r["entry"] == "C"
                and any(
                    int(r["after_" + m + "_kernel_vcs"]) for m in ("inline", "modular")
                )
            }
        if not 1 <= k <= len(eligible):
            raise ValueError(f"sample must be in 1..{len(eligible)} for {suite}")
        populations[suite] = {
            "eligible_jobs": len(eligible),
            "previous_sha256": study.sha(path),
        }
        selected.extend(
            sorted(eligible, key=lambda key: sha256(key.encode()).digest())[:k]
        )
    return selected, populations



def timed_series(measurements):
    """Retain every observation, including divergent compilation traces.

    Unlike compare(), this measures wall time per input workload. Claim
    the stronger fixed-attempt control only when the multisets agree.
    """
    order = [False, True, True, False]
    if not measurements or [m["enabled"] for m in measurements] != order * (len(measurements) // 4):
        raise ValueError("expected complete counterbalanced repetitions")
    scripts, outcomes, summary = set(), set(), {}
    for m in measurements:
        record = Counter()
        for identity, count in m["goal_compile_multiset"].items():
            key, status = identity.split("/")
            if len(key) != 64 or count < 1 or not status:
                raise ValueError("invalid compiler identity")
            record[key] += count
        if not record or sum(record.values()) != m["coqc"]["goal"]:
            raise ValueError("missing individual compiler outcomes")
        scripts.add(digest(record))
        outcomes.add(digest(m["goal_compile_multiset"]))
    for switch, mode in enumerate(("disabled", "enabled")):
        trials = [m for m in measurements if m["enabled"] == bool(switch)]
        auxiliary = [
            sum(t["coqc"].get(k, 0) for k in ("definition", "proof_library", "namespace_probe", "declaration"))
            for t in trials
        ]
        summary[mode] = {
            "median_wall_seconds": median(t["wall_seconds"] for t in trials),
            "median_cpu_seconds": median(t["cpu_seconds"] for t in trials),
            "auxiliary_compiles": auxiliary,
            "goal_compiles": [t["coqc"]["goal"] for t in trials],
            "exceptions": sum(n for t in trials for k, n in t["goal_compile_multiset"].items()
                              if k.endswith("/exception")),
        }
    return {
        "identical_scripts": len(scripts) == 1,
        "identical_compiler_outcomes": len(outcomes) == 1,
        "times": summary,
    }


def workload_record(folders, sample_per_suite, proof_ms):
    """Summarize raw metrics without silently dropping a timed-out series."""
    tasks, populations = proof_sample(sample_per_suite)
    runs = []
    results = None
    for folder in folders:
        for i in range(4):
            m = json.loads((folder / str(i) / "metrics.json").read_bytes())
            current = m.pop("results")
            for task in tasks:
                trial = json.loads((folder / str(i) / task / "drivers.json").read_bytes())
                if current[task] != observations(trial, proof_ms):
                    raise ValueError("changed trial observations")
            if results is None:
                results = current
            if current != results or set(current) != set(tasks):
                raise ValueError("input, task, VC status or execution changed")
            runs.append(m)
    return {
        "schema": "tespec-reuse-workload/v1", "rocq_timeout_ms": proof_ms,
        "tasks": tasks, "sampling": {"jobs_per_suite": sample_per_suite, "populations": populations},
        "results": results, "samples": runs, "summary": timed_series(runs),
    }


def entry_cost(samples):
    """Attribute missing successful compiles only to matching owner receipts."""
    summary = timed_series(samples)
    if len({m["pid"] for m in samples}) != len(samples):
        raise ValueError("worker process reused")
    reference = Counter(samples[0]["goal_compile_multiset"])
    for m in samples:
        entries = {(r["task"], r["input"], r["arm"]): r for r in m["entries"]}
        if not entries or len(entries) != len(m["entries"]):
            raise ValueError("empty or duplicate entry receipts")
        compiled, shared = Counter(), Counter()
        for (task, uid, arm), r in entries.items():
            match = r["sharing"]
            if (match is not None) != m["enabled"]:
                raise ValueError("wrong entry sharing policy")
            if match and match["shared"]:
                owner = entries.get((task, uid, match["owner"]))
                if (not owner or owner["script"] != r["script"]
                        or owner["sharing"] != dict(match, shared=False)):
                    raise ValueError("missing matching entry owner")
                shared[r["script"] + "/0"] += 1
            else:
                if match and match["owner"] != arm:
                    raise ValueError("wrong entry owner")
                compiled[r["script"] + "/0"] += 1
        actual = Counter(m["goal_compile_multiset"])
        if compiled - actual or actual + shared != reference:
            raise ValueError("unexplained change in compiler attempts")
        times = summary["times"]["enabled" if m["enabled"] else "disabled"]
        times.setdefault("entry_compiles", []).append(compiled.total())
        times.setdefault("shared_entries", []).append(shared.total())
    return summary


def paired_record(folder, tasks, proof_ms):
    """Recompute paired observations and ownership from the raw reports."""
    samples = []
    results = None
    for i in range(4):
        run = folder / str(i)
        m = json.loads((run / "metrics.json").read_bytes())
        receipts = []
        current = {
            task: observations(json.loads((run / task / "drivers.json").read_bytes()),
                               proof_ms, receipts=receipts)
            for task in tasks
        }
        if current != m.pop("results") or receipts != m["entries"]:
            raise ValueError("changed entry study artifacts")
        if results is None:
            results = current
        if current != results:
            raise ValueError("changed inputs, execution or VC evidence")
        samples.append(m)
    return {
        "schema": "tespec-paired-entry-cost/v1", "dependency_reuse": True,
        "results": results, "samples": samples, "summary": entry_cost(samples),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--fe", type=Path)
    parser.add_argument("--qcp", type=Path)
    parser.add_argument("--binary", type=Path, required=True)
    parser.add_argument("--runtime", type=Path, required=True)
    choice = parser.add_mutually_exclusive_group(required=True)
    choice.add_argument("--tasks", nargs="+", help="suite/task IDs")
    choice.add_argument(
        "--sample-per-suite",
        type=int,
        help="Select jobs in SHA-256 order among those with prior kernel decisions",
    )
    parser.add_argument("--repeats", type=int, default=2)
    paired_mode = parser.add_mutually_exclusive_group()
    paired_mode.add_argument("--paired-entry", action="store_true",
                        help="vary only cross-arm entry sharing with normal dependency reuse")
    paired_mode.add_argument("--paired-requests", action="store_true",
                             help="vary residual proof and quotation sharing only")
    parser.add_argument(
        "--workload", action="store_true",
        help="Record a counterbalanced sample, flagging any change of proof attempts",
    )
    parser.add_argument("--proof-ms", type=int, default=DEFAULT_ROCQ_TIMEOUT_MS,
                        help="same Rocq budget in both dependency configurations")
    args = parser.parse_args()
    if (args.paired_entry or args.paired_requests) and (args.workload or args.repeats != 2):
        parser.error("paired controls require two repetitions without --workload")
    if args.workload and (args.sample_per_suite is None or args.repeats != 2):
        parser.error("--workload requires --sample-per-suite and two repetitions")
    if not 1 <= args.proof_ms <= 60000:
        parser.error("Rocq limit must be between 1 and 60000 milliseconds")
    populations = None
    if args.sample_per_suite is not None:
        try:
            args.tasks, populations = proof_sample(args.sample_per_suite)
        except ValueError as error:
            parser.error(str(error))
    if args.repeats < 1 or len(set(args.tasks)) != len(args.tasks):
        parser.error("use positive repeats and distinct task IDs")
    tasks = dict(
        study.tasks(
            args.qcp,
            args.fe,
            args.binary.resolve(strict=True),
            args.runtime.resolve(strict=True),
            without_hints=True,
        )
    )
    if unknown := set(args.tasks) - tasks.keys():
        parser.error(f"unknown task IDs: {sorted(unknown)}")
    groups = [(key, tasks[key]) for key in args.tasks]
    out = args.output.resolve()
    if out.suffix != ".json" or out.exists():
        parser.error("supply a new .json output path")
    folder = out.with_suffix("")
    folder.mkdir(parents=True)
    compiler = _decision_compiler(monotonic() + 20, folder, os.environ.copy())
    compiler.pop("path")
    metadata = {
        "schema": "tespec-effect-reuse/v1",
        "tasks": args.tasks,
        "workers": 1,
        "fresh_process_per_arm": True,
        "without_hints": True,
        "repeats": args.repeats,
        "rocq_timeout_ms": args.proof_ms,
        "compiler": compiler,
        "cpu_scope": "worker and waited children, user plus system, os.times",
        "timing_scope": "C main capture through paired report, excluding worker startup",
        "machine": [platform.system(), platform.machine(), platform.python_version()],
        "manifest_sha256": {
            n: study.sha(path)
            for n, path in (("fe", args.fe), ("qcp", args.qcp))
            if path
        },
        "implementation_sha256": digest(
            {
                str(p.relative_to(ROOT)): study.sha(p)
                for loc in (
                    "spectest/*.py",
                    "runtime/tespec/*.v",
                    "tools/benchmark/main_study.py",
                )
                for p in ROOT.glob(loc)
            }
        ),
    }
    if populations is not None:
        metadata["sampling"] = {
            "jobs_per_suite": args.sample_per_suite,
            "populations": populations,
        }
    samples = []
    with multiprocessing.get_context("spawn").Pool(1, maxtasksperchild=1) as pool:
        for i in range(args.repeats):
            for enabled in (False, True)[:: 1 if i % 2 == 0 else -1]:
                sample = pool.apply(
                    arm, (enabled, groups, folder / str(len(samples)), args.proof_ms,
                          args.paired_entry, args.paired_requests)
                )
                samples.append(sample)
                print({k: v for k, v in sample[0].items() if k not in ("entries", "requests")}, flush=True)
    if args.paired_entry:
        study.save(out, metadata | paired_record(folder, args.tasks, args.proof_ms))
    elif args.paired_requests:
        results = samples[0][1]["results"]
        if any(body["results"] != results for _, body in samples):
            raise ValueError("changed execution or VC evidence")
        runs = [dict(metrics, goal_compile_multiset=body["goal_compile_multiset"])
                for metrics, body in samples]
        study.save(out, dict(metadata, schema="tespec-paired-request-cost/v1",
                             results=results, samples=runs, summary=request_cost(runs)))
    elif args.workload:
        study.save(out, workload_record([folder], args.sample_per_suite, args.proof_ms))
    else:
        study.save(out, dict(metadata, **compare(samples)))


if __name__ == "__main__":
    main()
