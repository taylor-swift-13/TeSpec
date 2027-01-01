"""An independent, single retry of jobs stopped exclusively by VC budgets.

Select on the primary C runs alone. Exclude entire completion and depth jobs.
Charge every sibling input. Only a complete paired pass with checked proofs of
every original outstanding VC on the original observation earns credit.

The public audit reconstructs selection and accounting from recorded hashes.
Checking files, original VC indices, proof bytes and job timings requires the
retained runs (--verify). Neither audit invokes the solver or reruns a job.
"""

import argparse
import csv
import json
import math
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.benchmark import completion_study as completion, vc_transitions as vc
from tools.benchmark.depth_study import limited
from tools.benchmark.effect_study import (
    SUITES, check, collect, read, record_policy, sha, unique,
)
from tools.benchmark.main_study import save, tasks, trial

ARMS = ("inline", "modular")
INTERRUPTED = {"timeout", "group_budget_exhausted_before_start"}
FACTS = ("suite", "task", "input", "function", "spec", "source_sha256", "main_sha256",
         "entry_sha256", "bind_sha256", "runtime_sha256", "inline_layout_sha256",
         "modular_layout_sha256", "limits")
OUTCOMES = (*ARMS, "paired", "complete", "same_entry", "outcome_sha256")
GOAL = ("identity", "goal", "roots", "kind")
key = completion.key


def fields(row, names):
    return {k: row[k] for k in names}


def capture(facts, result):
    return {**fields(facts, FACTS), "spec": facts["spec"] or "", **fields(result, OUTCOMES)}


def job(k):
    return "/".join(k[:2])


def is_hash(text):
    return isinstance(text, str) and bool(re.fullmatch("[0-9a-f]{64}", text))


def select(inputs, arms, receipts, completion_keys):
    """Join the *full* unknown inventory and submitted receipts per open arm."""
    excluded = defaultdict(list)
    for k in sorted(completion_keys):
        excluded[k[:2]].append(dict(policy="completion", input=k[2]))
    for k, (facts, result) in sorted(inputs.items()):
        if facts["entry"] == "C" and limited(result):
            excluded[k[:2]].append(dict(policy="depth", input=k[2]))

    by_arm = defaultdict(dict)
    for k, r in receipts.items():
        by_arm[k[:4]][k[4]] = r
    chosen, skipped = [], []
    for k, (facts, result) in sorted(inputs.items()):
        if facts["entry"] != "C" or result["paired"] != "UNKNOWN":
            continue
        pending = [(*k, a) for a in ARMS if result[a] == "UNKNOWN"]
        if not pending or any(result[a] not in {"PASS", "UNKNOWN"} for a in ARMS):
            continue
        goals = []
        for a in pending:
            inventory, submitted = arms[a]
            rows = by_arm[a]
            if (not inventory or submitted < len(rows)
                    or Counter(r["kind"] for r in rows.values()) != inventory
                    or any(r["reason"] not in INTERRUPTED or r["status"] != "UNKNOWN"
                           or r["local"] != "UNKNOWN" for r in rows.values())):
                break
            for index, r in sorted(rows.items()):
                check(r["roots"] and is_hash(r["goal"]) and is_hash(r["identity"]), a)
                goals.append(dict(arm=a[3], index=index, **fields(r, (*GOAL, "reason"))))
        else:
            check(goals, k)
            candidate = dict(**fields(facts, ("suite", "task", "input")), goals=goals)
            if blockers := excluded.get(k[:2]):
                skipped.append(dict(candidate, excluded_by=[
                    dict(b, sibling=b["input"] != k[2]) for b in blockers
                ]))
            else:
                chosen.append(candidate)
    jobs = sorted({job(key(row)) for row in chosen})
    siblings = [capture(*inputs[k]) for k in sorted(inputs) if job(k) in jobs]
    return dict(population=len(inputs), selected=chosen, excluded=skipped, jobs=jobs,
                replayed=len(siblings), primary=siblings)


def plan(source):
    meta, inputs, already = completion.plan(source)
    open_arms = {(*k, a) for k, (f, v) in inputs.items() for a in ARMS
                 if f["entry"] == "C" and v["paired"] == v[a] == "UNKNOWN"}
    arms, pending = {}, set()
    for k, _, case in vc.cases(source):
        if k not in open_arms:
            continue
        check(k not in arms and case["status"] == "UNKNOWN", k)
        raw = {i: v for i, v in enumerate(case.get("vc_results", [])) if v["status"] == "UNKNOWN"}
        pending.update((*k, i) for i in raw)
        arms[k] = Counter(v["kind"] for v in raw.values()), case.get("auto_route", {}).get("attempted", 0)
    check(arms.keys() == open_arms, "missing native arm")
    submitted = vc.inventory((k, v) for k, v in vc.records(source) if k[:4] in arms)
    check(submitted.keys() <= pending, "receipt outside native inventory")
    result = select(inputs, arms, submitted, {key(r) for r in already})
    policies = {}
    for name in result["jobs"]:
        folder = source / name
        report = read(folder / "report.json")
        settings = read(folder / "job.json")["qcp"]
        for mode in ARMS:
            branch = report["branches"][mode]
            record_policy(policies, mode, branch, read(Path(branch["report"])), settings)
    return meta, dict(result, policies=policies, binary_sha256=meta["binary_sha256"])


def table(path):
    with path.open(newline="") as f:
        yield from csv.DictReader(f)


def public_plan(repo, series):
    """Project primary columns only. The reverse ledger's after columns describe
    another release and never enter this calculation.
    """
    folder = repo / "paper/evidence"
    meta = read(folder / f"{series}.json")
    binary = meta["binary_sha256"][-1]
    automation = read(folder / f"{series}-automation.json")
    reverse = folder / f"{series}-reverse.csv"
    check(sha(reverse) == meta["reverse_vcs"]["csv_sha256"], "reverse ledger")
    check(automation["binary_sha256"] == binary, "automation binary")
    inputs = {}
    for directory in SUITES.values():
        for row in table(repo / directory / f"{series}.csv"):
            k = key(row)
            check(k not in inputs, k)
            result = {f: row["after_" + f] for f in (*OUTCOMES, "inline_reason", "modular_reason")}
            result["complete"] = int(result["complete"])
            result["same_entry"] = {"": None, "True": True, "False": False}[result["same_entry"]]
            inputs[k] = fields(row, (*FACTS, "entry")), result
    drivers = unique(table(folder / f"{series}-c-main.csv"), key)
    check(drivers.keys() == inputs.keys(), "call set")
    for k, (facts, result) in inputs.items():
        driver = drivers[k]
        if facts["entry"] == "C":
            check(driver["driver"] == "main"
                  and all(driver[f] == facts[f] for f in ("source_sha256", "main_sha256", "entry_sha256"))
                  and all(driver[f] == str(result[f]) for f in (*ARMS, "paired", "complete")), k)
        else:
            check(driver["driver"] != "main", k)
    receipts = {}
    for r in table(reverse):
        idx = (*key(r), r["arm"], int(r["index"]))
        check(idx not in receipts, idx)
        receipts[idx] = dict(identity=r["before_identity"], status="UNKNOWN", local=r["before_local"],
                             goal=r["original_goal_sha256"], **fields(r, ("roots", "kind", "reason")))
    counts = defaultdict(Counter)
    for k, record in receipts.items():
        counts[k[:4]][record["kind"]] += 1
    arms, timed = {}, set()
    for row in automation["arms"]:
        a = (*key(row), row["arm"])
        check(a not in arms and row["queries"] == counts[a], a)
        arms[a] = row.get("unfinished", {}).get("kinds", {}), row["attempted"]
        if row.get("timeout_after_proof"):
            timed.add(a[:3])
    already, depth, expected = set(), set(), set()
    for k, (facts, values) in inputs.items():
        if facts["entry"] != "C" or values["paired"] != "UNKNOWN":
            continue
        if limited(values):
            depth.add(k)
        active = [(*k, a) for a in ARMS if values[a] == "UNKNOWN"]
        expected.update(active)
        n = sum(sum(arms[a][0].values()) for a in active)
        cause = completion.reason(values, range(n), k in timed)
        if cause == "entry_timeout" or (cause and sum(sum(counts[a].values()) for a in active) == 1):
            already.add(k)
    check(arms.keys() == expected, "open arms")
    for policy, wanted in (("completion", already), ("depth", depth)):
        report = read(folder / f"{series}-{policy}.json")
        identity = key if policy == "completion" else lambda r: (*r["task"].split("/"), r["input"])
        check(report["binary_sha256"] == binary and unique(report["inputs"], identity).keys() == wanted,
              policy)
    result = select(inputs, arms, receipts, already)
    return dict(result, binary_sha256=binary, policies=meta["policies"]["after"] if result["jobs"] else {})


def transition(goal, current):
    if current is None:
        return "ABSENT"
    check(current["status"] in {"UNKNOWN", "INVALID", "VALID"}, "unexpected VC status")
    if current.get("native_only"):
        if current["kind"] != goal["kind"] or current["roots"] != goal["roots"]:
            return "CHANGED"
        return "UNCONFIRMED"
    if fields(current, GOAL) != fields(goal, GOAL):
        return "CHANGED"
    if current["status"] != "VALID":
        return current["status"]
    if (current["local"] != "VALID" or current["certificate"] != "KERNEL_CHECKED"
            or not is_hash(current["proof"])):
        return "UNCONFIRMED"
    return "PROVED"


def summarize(plan, replay, times):
    """Account for every sibling, including incomparable or failed reruns."""
    before = unique(plan["primary"], key)
    after = unique(replay, key)
    goals = {key(row): row["goals"] for row in plan["selected"]}
    check(before.keys() == after.keys() and len(after) == plan["replayed"], "replayed inputs")
    check(set(times) == {job(k) for k in before} == set(plan["jobs"]), "job cost coverage")
    check(all(type(t) in (int, float) and math.isfinite(t) and t > 0
              for t in times.values()), "job seconds")
    inputs, credits, states = [], 0, Counter()
    for k, old in before.items():
        current = after[k]
        observed = current["result"]
        remaining = goals.get(k, [])
        check(len(current["vcs"]) == len(remaining), k)
        vcs = []
        for goal, receipt in zip(remaining, current["vcs"], strict=True):
            if receipt is not None:
                check(fields(goal, ("arm", "index")) == fields(receipt, ("arm", "index")), k)
            state = transition(goal, receipt)
            states[state] += 1
            vcs.append(dict(arm=goal["arm"], index=goal["index"], state=state))
        same = observed is not None and fields(observed, FACTS) == fields(old, FACTS)
        preserved = (bool(observed and observed["complete"] == 1
                          and observed["outcome_sha256"] == old["outcome_sha256"])
                     if old["complete"] else None)
        confirmed = bool(remaining and same and preserved is not False and observed["complete"] == 1
                         and observed["same_entry"] is True and is_hash(observed["outcome_sha256"])
                         and observed["inline"] == observed["modular"] == observed["paired"] == "PASS"
                         and all(row["state"] == "PROVED" for row in vcs))
        credits += confirmed
        inputs.append(dict(**fields(old, ("suite", "task", "input")), target=bool(remaining),
                           paired=observed["paired"] if observed else "ERROR", same_input=same,
                           preserved_exit=preserved, vcs=vcs, credited=confirmed))
    skipped = plan["excluded"]
    return dict(jobs=len(times), seconds=sum(times.values()), replayed=len(inputs), selected=len(goals),
                excluded=len(skipped), excluded_only_by_sibling=sum(
                    all(b["sibling"] for b in row["excluded_by"]) for row in skipped),
                results=dict(Counter(r["paired"] for r in inputs if r["target"])),
                transitions=dict(states), credited=credits, inputs=inputs)


def execute(args, meta, plan):
    check(sha(args.binary) == meta["binary_sha256"], "executor changed")
    check(sorted(map(sha, (args.qcp, args.fe))) == sorted(meta["manifests"].values()),
          "driver manifests changed")
    groups = tasks(args.qcp, args.fe, args.binary.resolve(), args.runtime.resolve(),
                   without_hints=True, callback_fallback=True)
    chosen = [g for g in groups if g[0] in plan["jobs"]]
    check(sorted(k for k, _ in chosen) == plan["jobs"], "missing job")
    for name, (base, points) in chosen:
        original = read(args.source / name / "job.json")
        check(original == dict(base, binds=original["binds"]), "job or bounds changed")
        check(list(points) == [b["id"] for b in original["binds"]], "changed siblings")
        for b in original["binds"]:
            point, hints = points[b["id"]]
            check(hints == {k: v for k, v in b.items() if k not in {"args", "memory"}}, "binding")
            check(point["main_sha256"] == sha(args.source / name / "inputs" / b["id"] / "main.c"),
                  "driver changed")
    args.out.mkdir(parents=True, exist_ok=False)
    save(args.out / "plan.json", plan)
    save(args.out / "run.json", meta)
    times, runs = {}, []
    for group in chosen:
        start = time.monotonic()
        run = trial(group, out=args.out)
        times[group[0]] = time.monotonic() - start
        if complete(run):
            runs.append(run)
    save(args.out / "time.json", times)
    save(args.out / "manifest.json", runs)


def complete(run):
    return all(p["capture"] == "ok" for p in run["inputs"]) and "report" in run.get("paired", {})


def receipts(out, wanted):
    """Retain the native terminal status even if the retry never reached Auto."""
    proofs = vc.inventory(vc.records(out, wanted=wanted))
    for k, _, case in vc.cases(out):
        if k not in wanted:
            continue
        for i, row in enumerate(case.get("vc_results", [])):
            index = (*k, i)
            if index not in proofs and i in wanted[k]:
                proofs[index] = dict(native_only=True, status=row["status"], kind=row["kind"],
                                     roots=" ".join(row.get("proof_roots") or ()))
    return proofs


def inspect(source, out, meta, plan):
    check(read(out / "plan.json") == plan, "different selection")
    times = read(out / "time.json")
    check(set(times) == set(plan["jobs"]), "missing replay")
    runs = [read(out / name / "drivers.json") for name in times]
    check(read(out / "manifest.json") == [r for r in runs if complete(r)], "job inventory")
    policies = {}
    current, after = collect(out, policies=policies)
    check(current == meta and (not after or policies == plan["policies"]), "changed proof budgets")
    wanted = defaultdict(set)
    for row in plan["selected"]:
        for g in row["goals"]:
            wanted[(*key(row), g["arm"])].add(g["index"])
    proofs = receipts(out, wanted)
    goals = {key(row): row["goals"] for row in plan["selected"]}
    replay = []
    for name, run in zip(times, runs, strict=True):
        original = read(source / name / "job.json")
        check(name == run["task"] and [r["id"] for r in run["inputs"]] ==
              [b["id"] for b in original["binds"]], "changed job")
        if complete(run):
            check(read(out / name / "job.json")["qcp"] == original["qcp"], "changed limits")
        for point in run["inputs"]:
            k = (*name.split("/"), point["id"])
            result = capture(*after[k]) if complete(run) else None
            vcs = []
            for goal in goals.get(k, []):
                reference = fields(goal, ("arm", "index"))
                item = proofs.get((*k, goal["arm"], goal["index"]))
                vcs.append(dict(**reference, **item) if item else None)
            replay.append(dict(suite=k[0], task=k[1], input=k[2], result=result, vcs=vcs))
    return dict(schema="tespec-budget-replay/v1", plan=plan, replay=replay, times=times,
                summary=summarize(plan, replay, times))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="primary study, or evidence JSON for --audit")
    parser.add_argument("out", type=Path, nargs="?")
    modes = parser.add_mutually_exclusive_group(required=True)
    for mode in ("plan", "run", "verify", "audit"):
        modes.add_argument("--" + mode, action="store_true")
    parser.add_argument("--repo", type=Path, default=ROOT)
    parser.add_argument("--series", default="trails")
    for field in ("qcp", "fe", "binary", "runtime"):
        parser.add_argument("--" + field, type=Path)
    args = parser.parse_args()
    if args.audit:
        data = read(args.source)
        selected = public_plan(args.repo, args.series)
        check(data["schema"] == "tespec-budget-replay/v1" and data["plan"] == selected, "selection")
        check(data["summary"] == summarize(selected, data["replay"], data["times"]), "accounting")
    else:
        meta, selected = plan(args.source)
        if args.plan:
            print(json.dumps(selected, indent=2))
            return
        if not args.out or (args.run and not all((args.qcp, args.fe, args.binary, args.runtime))):
            parser.error("supply out, and for --run also --qcp --fe --binary --runtime")
        args.out = args.out.resolve()
        if args.run:
            execute(args, meta, selected)
        data = inspect(args.source, args.out, meta, selected)
        evidence = args.out / "budget.json"
        if args.verify:
            check(read(evidence) == data, "replay evidence")
        else:
            save(evidence, data)
    print(json.dumps({k: v for k, v in data["summary"].items() if k != "inputs"}))


if __name__ == "__main__":
    main()
