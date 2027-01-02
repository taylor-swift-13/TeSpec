"""One cost-guided retry at the same captured C entries, in both modes."""

import json
import math
import tempfile
import time
from collections import Counter
from hashlib import sha256
from pathlib import Path

from .errors import JobError
from .modes import EXECUTION_STRATEGIES
from .verdict import CASE_STATUSES

INITIAL_LIMIT = 64
FACTOR = 32
FACTORS = (FACTOR, 16, 8, 4, 2)


def fits(arms, factor, timeout):
    """Check the projected retry against the unspent native budget.

    Historical studies recorded only process durations and gave a fresh
    timeout to each attempt. Keep their original policy reproducible.
    """
    if not (
        type(factor) is int
        and factor > 1
        and type(timeout) in (int, float)
        and math.isfinite(timeout)
        and timeout > 0
        and set(arms) == set(EXECUTION_STRATEGIES)
    ):
        raise ValueError("retry policy")
    accounting = {"native_elapsed_seconds" in arm for arm in arms.values()}
    if len(accounting) != 1:
        raise ValueError("incomplete native charge")
    charged = accounting.pop()
    limited = False
    spent = estimate = 0.0
    for arm in arms.values():
        elapsed = arm["duration_seconds"]
        if (
            type(elapsed) not in (int, float)
            or not math.isfinite(elapsed)
            or elapsed < 0
        ):
            raise ValueError("invalid measured duration")
        if charged:
            cost = arm["native_elapsed_seconds"]
            if type(cost) not in (int, float) or not math.isfinite(cost) or cost < elapsed:
                raise ValueError("invalid native charge")
            reserve = arm.get("batch_elapsed_seconds", cost)
            if type(reserve) not in (int, float) or not math.isfinite(reserve) or reserve < cost:
                raise ValueError("invalid batch charge")
            spent = max(spent, reserve)
        if arm["status"] == "PASS":
            if charged:
                estimate = max(estimate, elapsed)
            continue
        if arm["status"] != "UNKNOWN" or arm["reason"] != "loop_unroll_limit":
            return False
        estimate = max(estimate, elapsed * factor)
        limited = True
    return limited and spent < timeout and estimate <= timeout - spent


def spent(rows):
    return max(a["native_elapsed_seconds"] for arms in rows.values() for a in arms.values())


def adaptive_plan(first, timeout):
    """Choose one ceiling per input, then share jobs without lowering it.

    The input with the largest native debit needs at least that much reserve.
    Include every same-tier input that still fits this reserve. Moving any of
    these to this job cannot increase the reserve needed by another job.
    """
    tiers = {factor: {} for factor in FACTORS}
    for name, arms in first.items():
        if any("native_elapsed_seconds" not in a or "batch_elapsed_seconds" in a
               for a in arms.values()):
            raise ValueError("missing or altered native charge")
        for factor in FACTORS:
            if fits(arms, factor, timeout):
                tiers[factor][name] = arms
                break
    plan = []
    for factor in FACTORS:
        waiting = tiers[factor]
        while waiting:
            reserve = spent(waiting)
            chosen = sorted(k for k, arms in waiting.items() if fits(
                {m: dict(a, batch_elapsed_seconds=reserve) for m, a in arms.items()}, factor, timeout))
            if not chosen:
                raise ValueError("unaffordable reserve")
            plan.append((factor, chosen))
            for name in chosen:
                del waiting[name]
    return plan


def _environment(report):
    return {k: v for k, v in report["provenance"].items() if k != "job_sha256"}


def _inventory(report, names, *, paired=False):
    rows = report.get("results", ())
    if len(rows) != len(names) or {r.get("id") for r in rows} != set(names):
        raise JobError("missing, duplicate or unexpected C main results")
    if paired:
        for mode in EXECUTION_STRATEGIES:
            if not report.get("branches", {}).get(mode, {}).get("report") or any(
                r.get(mode, {}).get("status") not in CASE_STATUSES for r in rows
            ):
                raise JobError(f"missing {mode} result during loop scheduling")


def _arms(pair, names):
    from .routes import read

    cases = {name: {} for name in names}
    for mode in EXECUTION_STRATEGIES:
        branch = read(pair["branches"][mode]["report"])
        _inventory(branch, [c["id"] for c in pair["results"]])
        if _environment(branch) != _environment(pair):
            raise JobError(f"changed {mode} context during loop scheduling")
        for case in branch["results"]:
            if case["id"] in cases:
                cases[case["id"]][mode] = case
    return cases


def _measurements(pair):
    # Use only Auto results. An ITP answer in one arm cannot authorize a retry.
    limited = [
        case["id"]
        for case in pair["results"]
        if case["status"] == "UNKNOWN"
        and case["same_entry"] is True
        and any(case[m]["reason"] == "loop_unroll_limit" for m in EXECUTION_STRATEGIES)
    ]
    if not limited:
        return {}, {}
    cases = _arms(pair, limited)
    plan = {}
    for name, branches in cases.items():
        measurements = {
            mode: {
                "status": arm["status"], "reason": arm["reason"],
                "duration_seconds": arm["duration_seconds"],
                "native_elapsed_seconds": arm.get("native_elapsed_seconds", arm["duration_seconds"]),
            }
            for mode, arm in branches.items()
        }
        plan[name] = measurements
    return cases, plan


def _plan(pair, timeout):
    """Reproduce the single fixed-factor policy for historical runs."""
    cases, costs = _measurements(pair)
    plan = {name: {"arms": arms, "selected": fits(arms, FACTOR, timeout)}
            for name, arms in costs.items()}
    # All eligible inputs will share a single retry timeout. Reserve the
    # largest first charge before accepting any projection for the batch.
    eligible = [row for row in plan.values() if row["selected"]]
    if len(eligible) > 1:
        reserve = max(a["native_elapsed_seconds"] for r in eligible for a in r["arms"].values())
        for row in eligible:
            for arm in row["arms"].values():
                arm["batch_elapsed_seconds"] = reserve
            row["selected"] = fits(row["arms"], FACTOR, timeout)
    return cases, plan


def _retry_job(job, path, selected, cases, *, factor=FACTOR):
    # Retain the full caller heap, including the frame outside Require.
    # Freeze the logical choices of the first confirmed entry.
    binds = []
    for row in job["binds"]:
        if row["id"] in selected:
            left = cases[row["id"]]["inline"]
            binds.append(
                dict(
                    row,
                    values=left["bindings"],
                    types=left["type_bindings"],
                    spec=left["spec"],
                )
            )
    qcp = dict(job["qcp"], loop_unroll_limit=job["qcp"]["loop_unroll_limit"] * factor)
    if "timeout_seconds" in qcp:
        # One job supplies a single deadline length to every input and arm.
        # Deduct the largest actual first charge, including a passing arm.
        spent = max(
            arm.get("native_elapsed_seconds", arm["duration_seconds"])
            for name in selected for arm in cases[name].values()
        )
        remaining = qcp["timeout_seconds"] - spent
        if not 0 < remaining <= qcp["timeout_seconds"]:
            raise JobError("no native budget left for loop retry")
        qcp["timeout_seconds"] = remaining
    return dict(
        job,
        output_dir=str(path.parent),
        binds=binds,
        drivers=[d for d in job["drivers"] if d["id"] in selected],
        qcp=qcp,
    )


def _dependencies(case):
    # Imported definitions can live beside the program, outside the runtime.
    # Preserve module order and bytes, ignoring run-specific staging paths.
    vc = case.get("vc") or {}
    return tuple(
        [(d["module"], d["sha256"], d.get("compiled_sha256")) for d in vc.get(k, ())]
        for k in (
            "coq_dependencies",
            "generated_coq_dependencies",
            "runtime_dependencies",
        )
    ), vc.get("opaque_imports")


def _validate(first, second, selected, before):
    from .execution_pair import _same_entry

    if _environment(first) != _environment(second):
        raise JobError("changed input or executor during loop retry")
    after = _arms(second, selected)
    for case in second["results"]:
        name = case["id"]
        for mode in EXECUTION_STRATEGIES:
            old, new = before[name][mode], after[name][mode]
            same = _same_entry(old, new)
            if same and (
                _dependencies(old) != _dependencies(new)
                or old.get("generated_source_sha256")
                != new.get("generated_source_sha256")
            ):
                raise JobError(f"changed loop retry definitions for {name} ({mode})")
            if same and old["instance"].get("entry_branch") != new["instance"].get(
                "entry_branch"
            ):
                same = False
            if same is False or (same is None and case["status"] in {"PASS", "FAIL"}):
                raise JobError(
                    f"unconfirmed entry during loop retry of {name} ({mode})"
                )


def _combine(first, retries, schedule, folder, started):
    """Select one entire paired report per input, including any new failures."""
    from .routes import read, write

    chosen = {}
    for index, pair in enumerate([first, *retries]):
        evidence = {k: pair[k] for k in ("report", "summary", "branches")}
        if not index:
            schedule["first"] = evidence
        elif len(retries) == 1:
            schedule["retry"] = evidence
        else:
            schedule["jobs"][index - 1]["retry"] = evidence
        rows = read(pair["executions"]) if pair["executions"] else []
        records = {r["id"]: r for r in rows}
        for c in pair["results"]:
            name = c["id"]
            entry = dict(c, stage="retry" if index else "first")
            if index and len(retries) > 1:
                entry["retry_job"] = index
            chosen[name] = entry, records.get(name)
    results, executions = [], []
    for c in first["results"]:
        result, record = chosen[c["id"]]
        results.append(result)
        if record is not None:
            executions.append(record)
    if executions:
        write(folder / "executions.json", executions)
    counts = Counter(c["status"] for c in results)
    summary = {
        "total": len(results),
        **{s: counts[s] for s in CASE_STATUSES},
        "concrete_executions": len(executions),
        "replays": dict(Counter(c["replay"] for c in results)),
        "paired_outcomes": dict(
            Counter(
                c["inline"]["status"] + "/" + c["modular"]["status"] for c in results
            )
        ),
        "duration_seconds": round(time.monotonic() - started, 6),
    }
    # The constituent Auto reports belong to different jobs. Keep their
    # provenance and ITP statistics separate.
    return {
        "schema": ("qcp-spectest-scheduled-pair/v1" if len(retries) == 1
                   else "qcp-spectest-scheduled-pair/v2"),
        **{k: first[k] for k in ("job", "function", "provenance", "resolved_binds")},
        "executions": str(folder / "executions.json") if executions else None,
        "loop_schedule": schedule,
        "results": results,
        "summary": summary,
    }


def run_mains(path, output, **options):
    """Schedule one fresh check. Explicit bounds and saved jobs bypass this API."""
    from .core import run_job
    from .paired_entry import loop_retry
    from .routes import fingerprint, write

    started = time.monotonic()
    raw = path.read_bytes()
    job = json.loads(raw)
    folder = Path(tempfile.mkdtemp(dir=output, prefix="loops-"))
    first = run_job(path, folder / "first", **options)
    _inventory(first, [b["id"] for b in job["binds"]], paired=True)
    if sha256(raw).hexdigest() != first["provenance"]["job_sha256"]:
        raise JobError("job changed before first loop check")
    qcp = job["qcp"]
    cases, costs = _measurements(first)
    report = dict(first)
    if costs:
        plan = {name: {"arms": arms, "selected": False} for name, arms in costs.items()}
        schedule = {
            "initial_limit": qcp["loop_unroll_limit"],
            "timeout_seconds": qcp["timeout_seconds"],
            "plan": plan,
        }
        report["loop_schedule"] = schedule
        jobs = adaptive_plan(costs, qcp["timeout_seconds"])
        pending = []
        for i, (factor, names) in enumerate(jobs, 1):
            selected = set(names)
            retry = folder / ("retry" if len(jobs) == 1 else f"retry-{i}") / "job.json"
            retry_job = _retry_job(job, retry, selected, cases, factor=factor)
            pending.append((selected, retry, retry_job))
            reserve = spent({k: costs[k] for k in names})
            for name in names:
                plan[name].update(selected=True, factor=factor)
                if len(names) > 1:
                    for arm in plan[name]["arms"].values():
                        arm["batch_elapsed_seconds"] = reserve
            info = dict(factor=factor, retry_timeout_seconds=retry_job["qcp"]["timeout_seconds"])
            if len(jobs) == 1:
                schedule.update(info)
            else:
                schedule.setdefault("jobs", []).append(dict(info, inputs=names))
        write(folder / "plan.json", schedule)
        retries = []
        for selected, retry, retry_job in pending:
            retry.parent.mkdir()
            write(retry, retry_job)
            expected = fingerprint(retry)
            with loop_retry():
                second = run_job(retry, retry.parent, **options)
            checked = second["provenance"]["job_sha256"]
            if expected != checked or expected != fingerprint(retry):
                raise JobError("changed retry job")
            _inventory(second, selected, paired=True)
            _validate(first, second, selected, cases)
            retries.append(second)
        if retries:
            report = _combine(first, retries, schedule, folder, started)
    if fingerprint(path) != first["provenance"]["job_sha256"]:
        raise JobError("job changed during execution")
    report["report"] = str(output / "report.json")
    write(output / "report.json", report)
    return report
