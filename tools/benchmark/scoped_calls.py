"""Compare proof admission before and after completing call-local parameters.

Select every arm with unsubmitted VCs in the earlier run. The new VCG can
emit a different formula or many additional obligations. Compare invocations,
never count a replacement obligation as a proof of an earlier statement.
"""

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tools.benchmark import vc_transitions as vc
from tools.benchmark.effect_study import check, digest, read, sha, unique


def blocked(previous):
    selected = {}
    for r in previous["pending"]:
        raw = Counter(r.get("unfinished", {}).get("kinds", {}))
        submitted = Counter(r["queries"])
        check(submitted <= raw, "more open submissions than pending checks")
        if raw != submitted:
            key = tuple(r[k] for k in ("suite", "task", "input", "arm"))
            check(key not in selected, "duplicate arm")
            selected[key] = dict(raw - submitted)
    return selected


def observation(case):
    ins = case["instance"]
    # A terminal observation can be conditional on pending binding checks.
    # Compare its contents separately from the flag authorizing replay.
    return dict(
        entry=digest(
            [
                case[k]
                for k in (
                    "spec",
                    "arguments",
                    "type_bindings",
                    "bindings",
                    "target_layout",
                )
            ]
            + [case.get("externals"), ins["initial_memory"]]
        ),
        result=digest([ins["return_count"], ins["return_value"], ins["final_memory"]]),
        complete=ins["complete"],
        phases=case["phases"],
        status=case["status"],
    )


def measure(case, decisions):
    rows, unsubmitted = [], Counter()
    for index, v in enumerate(case["vc_results"]):
        decision = decisions.pop(index, None)
        if decision:
            check(v["status"] == decision["status"], "different parent status")
        elif v["status"] == "UNKNOWN":
            unsubmitted[v["kind"]] += 1
        rows.append(
            dict(
                kind=v["kind"],
                status=v["status"],
                guard=bool(v.get("binding_guard")),
                named=bool(v.get("proof_roots")),
                statement=digest(
                    [v.get(k) for k in ("kind", "path", "goal", "proof_roots")]
                ),
                decision=digest(decision) if decision else None,
                kernel=bool(decision and decision["certificate"] == "KERNEL_CHECKED"),
            )
        )
    check(not decisions, "decision outside VC inventory")
    return dict(**observation(case), unsubmitted=dict(unsubmitted), vcs=rows)


def collect(folder, selection):
    queries = {key: {} for key in selection}
    for k, decision in vc.records(folder, wanted=selection):
        key, index = k[:-1], k[-1]
        check(index not in queries[key], "duplicate decision")
        queries[key][index] = decision
    cases = unique(
        ((k, c) for k, _, c in vc.cases(folder) if k in selection), lambda pair: pair[0]
    )
    check(cases.keys() == selection.keys(), "missing arm")
    return {k: measure(cases[k][1], queries[k]) for k in selection}


def whole_arm_times(folder, selection):
    """Count each arm once. A subset of a multi-input job has no separate timer."""
    times = []
    for suite, task, arm in sorted({(s, t, a) for s, t, _, a in selection}):
        job = folder / suite / task
        parent = read(job / "report.json")
        path = Path(parent["branches"][arm]["report"])
        check(
            path.resolve().is_relative_to(job.resolve()) and path.parent.name == arm,
            "arm path",
        )
        report = read(path)
        ids = [r["id"] for r in report["results"]]
        check(len(set(ids)) == len(ids), "duplicate input")
        if any((suite, task, k, arm) not in selection for k in ids):
            continue
        timing = report["summary"]
        elapsed = timing["auto_seconds"] - timing["entry_match_seconds"]
        check(0 <= elapsed <= timing["duration_seconds"], "invalid arm duration")
        times.append(
            dict(
                key=[suite, task, arm],
                inputs=sorted(ids),
                report_sha256=sha(path),
                after_entry_us=round(1e6 * elapsed),
            )
        )
    return times


def time_total(samples, selection):
    seen = set()
    total = 0
    for item in samples:
        s, t, a = key = tuple(item["key"])
        inputs = sorted(k for x, y, k, z in selection if (x, y, z) == key)
        n = item["after_entry_us"]
        check(
            inputs
            and item["inputs"] == inputs
            and key not in seen
            and type(n) is int
            and n >= 0,
            "invalid timed cohort",
        )
        seen.add(key)
        total += n
    return dict(whole_arms=len(seen), after_entry_us=total)


def counts(side):
    result = Counter()
    for v in side["vcs"]:
        result["all"] += 1
        result["valid"] += v["status"] == "VALID"
        result["open"] += v["status"] == "UNKNOWN"
        result["named"] += v["named"]
        result["proposals"] += v["guard"]
        result["proposals_valid"] += v["guard"] and v["status"] == "VALID"
        if v["decision"]:
            result["submitted"] += 1
            result["kernel_valid"] += v["kernel"] and v["status"] == "VALID"
            result["submitted_" + v["kind"]] += 1
            result["valid_" + v["kind"]] += v["status"] == "VALID"
    result["unsubmitted"] = sum(side["unsubmitted"].values())
    return result


def validate_side(side):
    unseen = Counter()
    for v in side["vcs"]:
        check(not v["kernel"] or v["decision"] and v["named"], "missing proof root")
        if v["status"] == "UNKNOWN" and not v["decision"]:
            unseen[v["kind"]] += 1
    check(dict(unseen) == side["unsubmitted"], "unsubmitted totals")
    if side["status"] == "PASS":
        check(
            all(v["status"] == "VALID" for v in side["vcs"]),
            "open obligation in a pass",
        )


def summarize(rows, selection):
    totals = {s: Counter() for s in ("before", "after")}
    stats = []
    check([tuple(r["key"]) for r in rows] == sorted(selection), "arm inventory")
    for row in rows:
        arm, a, b = tuple(row["key"]), row["before"], row["after"]
        validate_side(a)
        validate_side(b)
        check(a["entry"] == b["entry"], "entry changed")
        check(a["unsubmitted"] == selection[arm], "wrong historical frontier")
        if arm[-1] == "inline":
            check(a["result"] == b["result"], "different return or final cells")
        stats.append(
            dict(
                key=arm,
                complete=b["complete"],
                status=b["status"],
                exit=b["phases"]["postcondition"],
                **counts(b),
            )
        )
        for s in totals:
            totals[s].update(counts(row[s]))
    return dict(totals=totals, arms=stats)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("previous", type=Path)
    parser.add_argument("current", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--previous-run", type=Path)
    parser.add_argument("--current-run", type=Path)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    prior, current = read(args.previous), read(args.current)
    check(current["baseline_sha256"] == sha(args.previous), "unrelated studies")
    selected = blocked(prior)
    if args.previous_run or args.current_run or args.write:
        for folder, study in ((args.previous_run, prior), (args.current_run, current)):
            check(
                folder
                and sha(folder / "manifest.json") == study["run"]["manifest_sha256"],
                "missing or different run",
            )
            check(
                read(folder / "run.json")["binary_sha256"]
                == study["versions"][1]["binary_sha256"],
                "wrong binary",
            )
        before, after = (
            collect(p, selected) for p in (args.previous_run, args.current_run)
        )
        rows = [dict(key=k, before=before[k], after=after[k]) for k in sorted(selected)]
        times = dict(
            before=whole_arm_times(args.previous_run, selected),
            after=whole_arm_times(args.current_run, selected),
        )
    else:
        saved = read(args.output)
        rows, times = saved["rows"], saved["arm_times"]
    current_stops = blocked(current)
    for row in rows:
        check(
            row["after"]["unsubmitted"] == current_stops.get(tuple(row["key"]), {}),
            "wrong current frontier",
        )
    check(set(times) == {"before", "after"}, "missing timing series")
    check(
        [x["key"] for x in times["before"]] == [x["key"] for x in times["after"]],
        "changed timed arms",
    )
    report = dict(
        schema="tespec-scoped-calls/v1",
        previous=sha(args.previous),
        current=sha(args.current),
        rows=rows,
        arm_times=times,
        summary=dict(
            **summarize(rows, selected),
            timing={
                side: time_total(records, selected) for side, records in times.items()
            },
        ),
    )
    # JSON normalizes tuples in both live and portable replays.
    if args.write:
        with args.output.open("x") as stream:
            json.dump(report, stream, indent=2)
            stream.write("\n")
    check(digest(report) == digest(read(args.output)), "different scoped evidence")
    print(json.dumps(report["summary"], indent=2))


if __name__ == "__main__":
    main()
