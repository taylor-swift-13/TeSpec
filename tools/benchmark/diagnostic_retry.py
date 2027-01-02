"""Retry calls with observed returns with outstanding proofs and no observed semantic blocker.

Selection reads only the current open frontier. A separate stratum contains
returns awaiting effect guards. It also checks the proposed return and heap. Run each selected job once,
sequentially, including all siblings with their original limits. Reuse the
budget replay's full capture, exit, VC identity and proof checks. The first
and depth-only results are immutable. Charge every job to this extra stage.
"""

import argparse
import csv
import json
import sys
from collections import Counter
from copy import copy
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from spectest.instance import check_observation
from tools.benchmark import budget_replay as replay, next_study, open_frontier, vc_transitions as vc
from tools.benchmark.effect_study import Memory, check, collect, digest, read, record_policy, sha, unique


def candidates(rows, *, guarded=False):
    chosen = {}
    for row in rows:
        if row["driver"] != "main" or row["selected"] != "False" or row["joint_complete"] != str(int(not guarded)):
            continue
        pending = {}
        for arm in replay.ARMS:
            if row[arm] == "PASS":
                continue
            if row[arm] != "UNKNOWN":
                break
            prefix = arm + "_"
            n = int(row[prefix + "pending_vcs"])
            if (n == 0 or n != int(row[prefix + "queries"])
                    or any(row[prefix + k] for k in ("signatures", "outside", "resource_law"))):
                break
            roots = json.loads(row[prefix + "vc_roots"])
            if len(roots) != n or not all(roots.values()):
                break
            for i, names in roots.items():
                pending[arm, int(i)] = names
        else:
            key = replay.key(row)
            check(pending and key not in chosen, "invalid open call")
            chosen[key] = pending
    return chosen


def proposed_exit(folder, key, goals):
    """Read a conditional outcome without claiming that its effect guards hold."""
    _, _, uid = key
    report = read(folder / "report.json")
    left = read(Path(report["branches"]["inline"]["report"]))
    case = unique(left["results"], lambda c: c["id"])[uid]
    inst = case["instance"]
    pending = inst["pending_effect_vcs"]
    output = Path(case["stdout"]).read_bytes()
    native = dict(case, vc_results=json.loads(output)["spec_test"]["vc_results"])
    check_observation(native, output, False)
    check(case["execution_completed"] and not inst["complete"] and inst["return_count"] == 1
          and pending and inst == native["instance"]
          and sha(Path(case["stdout"])) == case["auto_route"]["executor_sha256"]
          and any(a == "inline" and i in pending for a, i in goals), "missing conditional return")
    frame = case.get("memory_search", {}).get("caller_frame", [])
    cells = Memory.observed_cells(inst["final_memory"] + frame)
    return dict(guards=pending, proposal_sha256=digest([inst["return_value"], cells]))


def plan(args, rows):
    raw = open_frontier.extract(args.source, args.panel)
    check([{k: str(v) for k, v in row.items()} for row in raw] == rows, "changed frontier")
    selected = candidates(rows, guarded=args.guarded)
    meta, inputs = collect(args.source)
    jobs = sorted({replay.job(key) for key in selected})
    records = vc.inventory(vc.records(args.source))
    eligible = []
    for key, wanted in sorted(selected.items()):
        goals = []
        for (arm, i), names in sorted(wanted.items()):
            item = records[(*key, arm, i)]
            check(item["roots"].split() == names and item["status"] == "UNKNOWN", "unbound VC")
            goals.append(dict(arm=arm, index=i, **replay.fields(item, (*replay.GOAL, "reason"))))
        row = dict(suite=key[0], task=key[1], input=key[2], goals=goals)
        if args.guarded:
            row.update(proposed_exit(args.source / replay.job(key), key, wanted))
        eligible.append(row)
    policies = {}
    for name in jobs:
        folder = args.source / name
        report = read(folder / "report.json")
        settings = read(folder / "job.json")["qcp"]
        for arm, branch in report["branches"].items():
            record_policy(policies, arm, branch, read(Path(branch["report"])), settings)
    siblings = [replay.capture(*inputs[k]) for k in sorted(inputs) if replay.job(k) in jobs]
    return meta, dict(population=len(inputs), selected=eligible, excluded=[], jobs=jobs,
                      replayed=len(siblings), primary=siblings, policies=policies,
                      binary_sha256=meta["binary_sha256"])


def audit(args, data, rows):
    check(data["schema"] == "tespec-diagnostic-retry/v1"
          and data["frontier_sha256"] == sha(args.frontier)
          and data["panel_sha256"] == sha(args.panel), "retry lineage")
    with args.panel.open() as source:
        panel = unique(csv.DictReader(source), replay.key)
    check({k for k, r in panel.items() if r["joint_paired"] == "UNKNOWN"}
          == unique(rows, replay.key).keys(), "incomplete frontier")
    for r in rows:
        obs = panel[replay.key(r)]
        check(all(r[k] == obs[k] for k in ("selected", "driver", "joint_complete"))
              and all(r[a] == obs["joint_" + a] for a in replay.ARMS), "different call")
    expected = candidates(rows, guarded=args.guarded)
    before = data["plan"]
    actual = unique(before["selected"], replay.key)
    jobs = sorted({replay.job(k) for k in expected})
    check(expected.keys() == actual.keys() and before["jobs"] == jobs
          and before["population"] == len(panel) and before["excluded"] == [], "wrong jobs")
    for k, item in actual.items():
        observed = unique(item["goals"], lambda g: (g["arm"], g["index"]))
        check({i: g["roots"].split() for i, g in observed.items()} == expected[k]
              and all(replay.is_hash(g[f]) for g in observed.values()
                      for f in ("identity", "goal")), "different pending roots")
    siblings = unique(before["primary"], replay.key)
    check(siblings.keys() == {k for k in panel if replay.job(k) in jobs}, "omitted sibling")
    for k, row in siblings.items():
        check(all(row[f] == panel[k][f] for f in ("main_sha256", "source_sha256", "entry_sha256"))
              and all(str(row[f]) == panel[k]["first_" + f] for f in (*replay.ARMS, "paired", "complete")),
              "different reference")
    result = replay.summarize(before, data["replay"], data["times"])
    if args.guarded:
        after = unique(data["replay"], replay.key)
        for row in result["inputs"]:
            k = replay.key(row)
            if k not in expected:
                continue
            old = actual[k]
            check(replay.is_hash(old["proposal_sha256"]) and old["guards"]
                  and any(a == "inline" and i in old["guards"] for a, i in expected[k]),
                  "missing pending effect")
            if row["credited"]:
                check(after[k]["result"]["outcome_sha256"] == old["proposal_sha256"],
                      "changed conditional return")
    check(result == data["summary"], "wrong proof credit")
    return {k: v for k, v in result.items() if k != "inputs"}


def combined(args, rows, confirmed, conditional):
    """Overlay only whole confirmed calls. Never splice arms or pool proof sets."""
    trial = copy(args)
    credit, jobs, seconds = {}, set(), 0
    inputs = set()
    for guarded, data in [(False, confirmed), (True, conditional)]:
        trial.guarded = guarded
        result = audit(trial, data, rows)
        check(not jobs.intersection(data["plan"]["jobs"]), "overlapping retry jobs")
        jobs.update(data["plan"]["jobs"])
        seconds += result["seconds"]
        for point in data["summary"]["inputs"]:
            k = replay.key(point)
            inputs.add(k)
            if point["credited"]:
                credit[k] = "conditional" if guarded else "confirmed"
    with args.panel.open() as stream:
        panel = unique(csv.DictReader(stream), replay.key)
    counts, tasks = {}, {}
    cohorts = {"all": panel, "external": [k for k in panel if panel[k]["external"] == "True"],
               "same_c": [k for k in panel if panel[k]["same_c"] == "True"]}
    cohorts.update({s: [k for k in panel if k[0] == s] for s in ("qcp", "fe")})
    for label, keys in cohorts.items():
        verdicts = {k: "PASS" if k in credit else panel[k]["joint_paired"] for k in keys}
        counts[label] = dict(Counter(verdicts.values()))
        blocked = {k[:2] for k, state in verdicts.items() if state not in ("PASS", "FAIL")}
        tasks[label] = len({k[:2] for k in keys} - blocked)
    return dict(counts=counts, fully_decided_tasks=tasks, extra_job_seconds=round(seconds, 6),
                replayed=len(inputs), credited=[[*k, credit[k]] for k in sorted(credit)])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("panel", "frontier", "evidence"):
        parser.add_argument(name, type=Path)
    for name in ("source", "out", "binary", "runtime", "qcp", "fe"):
        parser.add_argument("--" + name, type=Path)
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--guarded", action="store_true",
                        help="only returns awaiting open effect guards")
    parser.add_argument("--combine", type=Path, metavar="GUARDED_EVIDENCE",
                        help="audit both strata and compute the separate combined outcome")
    args = parser.parse_args()
    with args.frontier.open() as f:
        rows = list(csv.DictReader(f))
    if args.combine:
        if args.guarded or args.source or args.run:
            parser.error("--combine reads two existing evidence files")
        result = combined(args, rows, read(args.evidence), read(args.combine))
        print(json.dumps(result, sort_keys=True, indent=2))
        return
    if args.run and not all((args.source, args.out, args.binary, args.runtime, args.qcp, args.fe)):
        parser.error("--run needs both archives, manifests, runtime and binary")
    if args.source:
        check(args.out, "missing retry directory")
        meta, selection = plan(args, rows)
        if args.run:
            next_study.release(args.source, live=True)
            replay.execute(args, meta, selection)
        result = replay.inspect(args.source, args.out, meta, selection)
        result.update(schema="tespec-diagnostic-retry/v1", frontier_sha256=sha(args.frontier),
                      panel_sha256=sha(args.panel))
        if args.run:
            audit(args, result, rows)
            args.evidence.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
        else:
            check(result == read(args.evidence), "changed retry evidence")
    print(audit(args, read(args.evidence), rows))


if __name__ == "__main__":
    main()
