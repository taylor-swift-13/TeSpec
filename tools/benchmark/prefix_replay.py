"""Replay checked admissions from related dependency closures, in four fresh processes.

Only proper-prefix keys are disabled in the controls. Compilation of the full
closure, proof libraries and every original goal follows the same path.
"""

import argparse
import json
import math
import multiprocessing
import re
import resource
import subprocess
import sys
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from pathlib import Path
from statistics import median
from time import monotonic, process_time
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from spectest import auto_original_arm as arm
from spectest import coq_objects
from spectest.auto_decide import _verified_assumptions
from tools.benchmark import paired_admissions
from tools.benchmark.effect_study import check, digest, read, sha, unique

ORDER = (False, True, True, False)
SCHEMA = "tespec-prefix-replay/v1"
FIELDS = ("entry", "main", "receipt", "runtime", "compiler", "goal", "proof")


def _ordered(vc):
    pending = {d["module"]: d for d in vc["coq_dependencies"]}
    imports = {
        m: set(
            arm._coq_required_modules(
                arm.frozen_bytes(d["staged"], d["sha256"]).decode()
            )
        )
        for m, d in pending.items()
    }
    while pending:
        name = next((m for m in pending if not imports[m] & pending.keys()), None)
        check(name is not None, "cyclic local imports")
        yield [name, pending.pop(name)["sha256"]]


def _first(folder, job, binary):
    work = folder / job["task"]
    report = read(work / "report.json")
    branch = Path(report["branches"]["inline"]["report"])
    data = read(branch)
    check(data["provenance"]["binary_sha256"] == binary, "different executable")
    points = unique(job["inputs"], lambda r: r["id"])
    for case in data["results"]:
        match = case.get("entry_match") or {}
        if match.get("status") != "MATCHED":
            continue
        attempt = match["attempts"][-1]
        proof = attempt.get("proof")
        if not proof or len(proof["proof_roots"]) != 1:
            continue
        vc = json.loads(
            arm.frozen_bytes(attempt["original_manifest"], proof["manifest_sha256"])
        )
        runtime = vc["runtime_dependencies"]
        if (
            len(vc["coq_dependencies"]) < 2
            or vc["generated_coq_dependencies"]
            or any(not d["compiled_sha256"] for d in runtime)
        ):
            continue
        receipt = paired_admissions.identity(
            attempt, case, branch.parent, report["function"], sha
        )
        raw = arm.frozen_bytes(vc["files"]["goal"], proof["goal_sha256"])
        compiler = proof["compiler"]
        point = points[case["id"]]
        program = proof["proof_program"]
        unit = raw + (program + f"\nRequire {arm._RUNTIME_PRELUDE}.\n").encode()
        record = {
            "task": job["task"],
            "input": case["id"],
            "entry_sha256": point["entry_sha256"],
            "main_sha256": point["main_sha256"],
            "receipt_sha256": receipt,
            "runtime_sha256": digest(
                sorted(
                    (d["module"], d["sha256"], d["compiled_sha256"]) for d in runtime
                )
            ),
            "dependencies": list(_ordered(vc)),
            "support": [
                [k, sha256(v).hexdigest()]
                for k, v in arm._ground_support(program).items()
            ],
            "compiler_sha256": compiler["sha256"],
            "goal_sha256": proof["goal_sha256"],
            "proof_sha256": proof["proof_program_sha256"],
            "goal": [Path(vc["files"]["goal"]).stem, sha256(unit).hexdigest()],
        }
        return record, (vc, raw, proof)
    return None


def select(candidates):
    """One job per distinct closure, then four jobs per largest two groups."""
    groups = defaultdict(list)
    seen = set()
    names = unique(candidates, lambda r: r["task"])
    for task in sorted(names, key=lambda t: sha256(t.encode()).digest()):
        row = names[task]
        deps = row["dependencies"]
        check(
            len(deps) >= 2 and len({d[0] for d in deps}) == len(deps),
            "serial dependency list",
        )
        runtime = row["runtime_sha256"]
        closure = (runtime, digest(sorted(deps)))
        if closure not in seen:
            groups[(runtime, *deps[0])].append(row)
            seen.add(closure)
    keys = sorted(groups, key=lambda k: (-len(groups[k]), k))[:2]
    check(len(keys) == 2 and len(groups[keys[1]]) >= 4, "insufficient common prefixes")
    return [row for k in keys for row in groups[k][:4]]


def _cpu():
    c = resource.getrusage(resource.RUSAGE_CHILDREN)
    return process_time() + c.ru_utime + c.ru_stime


def _trial(folder, selected, binary, enabled):
    workload = []
    for row in selected:
        job = read(folder / row["task"] / "drivers.json")
        refreshed = _first(folder, job, binary)
        check(refreshed and refreshed[0] == row, "changed original input")
        workload.append(refreshed[1])

    builds, run = coq_objects.checked_build, subprocess.run
    commands, checks = [], []

    def switch(key, *args):
        if not enabled and key and key[0] == "dependency_prefix":
            key = None
        return builds(key, *args)

    def trace(cmd, **kw):
        unit = Path(cmd[-1])
        if unit.suffix != ".v":
            return run(cmd, **kw)
        name = ".".join(unit.relative_to(kw["cwd"]).with_suffix("").parts)
        source = sha(unit)
        result = run(cmd, **kw)
        commands.append([name, source, sha256(result.stdout).hexdigest()])
        return result

    with (
        coq_objects.entry_dependency_cache(),
        patch.object(coq_objects, "checked_build", switch),
        patch.object(subprocess, "run", trace),
    ):
        wall, cpu = monotonic(), _cpu()
        for row, (vc, raw, proof) in zip(selected, workload):
            tool = {}
            log = arm._compile_original(
                vc,
                None,
                raw,
                proof["proof_program"],
                monotonic() + 30,
                compiler_evidence=tool,
            )
            check(
                sorted(_verified_assumptions(log, 1)) == sorted(proof["assumptions"]),
                "changed assumptions",
            )
            expected = {
                k: v for k, v in proof["compiler"].items() if k != "paired_entry"
            }
            tool.pop("dependency_cache_hit")
            expected.pop("dependency_cache_hit")
            check(tool == expected, "changed compiler or resolution")
            checks.append(
                [
                    row["receipt_sha256"],
                    tool["sha256"],
                    sha256(log.encode()).hexdigest(),
                ]
            )
        seconds, elapsed = _cpu() - cpu, monotonic() - wall
    return {
        "enabled": enabled,
        "wall_seconds": elapsed,
        "cpu_seconds": seconds,
        "commands": commands,
        "checks": checks,
    }


def _expected(rows, enabled):
    """Replay a cold build order. The last dependency and the goal always compile."""
    seen = set()
    for row in rows:
        for label, scope in (
            ("dependencies", row["runtime_sha256"]),
            ("support", None),
        ):
            units = row[label]
            for i, unit in enumerate(units):
                prefix = (label, scope, digest(units[: i + 1]))
                if label == "dependencies" and (not enabled or i + 1 == len(units)):
                    yield unit
                elif prefix not in seen:
                    yield unit
                    seen.add(prefix)
        yield row["goal"]


def _summary(samples):
    return {
        name: {
            "compilations": len(pair[0]["commands"]),
            **{k: median(s[k] for s in pair) for k in ("wall_seconds", "cpu_seconds")},
        }
        for name, pair in (("disabled", samples[::3]), ("enabled", samples[1:3]))
    }


def _inputs(record):
    return digest(
        [
            record[k]
            for k in ("binary_sha256", "manifest_sha256", "datasets", "candidates")
        ]
    )


def audit(record, binary):
    """Reselect jobs, reconcile every compiler invocation and recompute statistics."""
    try:
        return _audit(record, binary)
    except (KeyError, TypeError, AttributeError, IndexError, OverflowError) as exc:
        raise ValueError("malformed prefix replay") from exc


def _audit(record, binary):
    check(
        record["schema"] == SCHEMA and record["binary_sha256"] == binary,
        "prefix replay binary",
    )
    candidates, samples = record["candidates"], record["samples"]
    datasets = record["datasets"]
    check(
        len(datasets) == 2
        and datasets == sorted(set(datasets))
        and record["inputs_sha256"] == _inputs(record),
        "candidate inventory",
    )
    rows = select(candidates)
    check(
        record["tasks"] == [r["task"] for r in rows] and len(samples) == 4, "selection"
    )
    check(len({r["compiler_sha256"] for r in rows}) == 1, "multiple compilers")
    check(all(r["task"] and r["input"] for r in candidates), "missing input identity")
    for value in [
        binary,
        record["manifest_sha256"],
        *datasets,
        *(r[k + "_sha256"] for r in candidates for k in FIELDS),
        *(
            v
            for r in candidates
            for _, v in r["dependencies"] + r["support"] + [r["goal"]]
        ),
    ]:
        check(re.fullmatch("[0-9a-f]{64}", value), "invalid digest")
    logs = {}
    for enabled, s in zip(ORDER, samples):
        check(
            s["enabled"] is enabled
            and all(
                type(s[k]) in (int, float) and math.isfinite(s[k]) and s[k] > 0
                for k in ("wall_seconds", "cpu_seconds")
            ),
            "trial order or cost",
        )
        check(
            [c[:2] for c in s["commands"]] == list(_expected(rows, enabled)),
            "compiler inputs",
        )
        for name, source, log in s["commands"]:
            check(
                re.fullmatch("[0-9a-f]{64}", log)
                and logs.setdefault((name, source), log) == log,
                "different compiler output",
            )
        check(
            s["checks"]
            == [
                [r["receipt_sha256"], r["compiler_sha256"], logs[tuple(r["goal"])]]
                for r in rows
            ],
            "goal audit",
        )
    summary = _summary(samples)
    check(record["summary"] == summary, "trial summary")
    return summary


def experiment(folder):
    folder = folder.resolve()
    run = read(folder / "run.json")
    binary = run["binary_sha256"]
    admissions = paired_admissions.audit(folder)
    check(admissions["binary_sha256"] == binary, "admission executable")
    candidates = []
    for job in read(folder / "manifest.json"):
        if "paired" in job and (entry := _first(folder, job, binary)):
            candidates.append(entry[0])
    rows = select(candidates)
    samples = []
    for enabled in ORDER:
        with ProcessPoolExecutor(
            max_workers=1, mp_context=multiprocessing.get_context("spawn")
        ) as pool:
            samples.append(pool.submit(_trial, folder, rows, binary, enabled).result())
    result = {
        "schema": SCHEMA,
        "binary_sha256": binary,
        "datasets": sorted(run["manifests"].values()),
        "manifest_sha256": admissions["manifest_sha256"],
        "candidates": candidates,
        "tasks": [r["task"] for r in rows],
        "samples": samples,
    }
    result["inputs_sha256"] = _inputs(result)
    result["summary"] = _summary(samples)
    audit(result, binary)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = experiment(args.study)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x") as stream:
        stream.write(json.dumps(result, sort_keys=True, indent=2) + "\n")
    print(json.dumps(result["summary"]))
