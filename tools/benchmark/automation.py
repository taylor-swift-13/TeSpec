"""Count unfinished tests by the arms still needed for a joint decision.

The raw entry receipts distinguish matching failures from timeouts after a
checked match. Count Auto queries by the enclosing VC's status, so a local
countermodel cannot silently remove an unfinished obligation.
"""

import argparse
import csv
import json
import sys
from collections import Counter
from hashlib import sha256
from itertools import combinations
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tools.benchmark.effect_study import (
    MODES,
    PREVIOUS,
    REVERSE_SERIES,
    SUITES,
    check,
    digest,
    read,
    rows_at,
    series_from,
    sha,
    unique,
)
from tools.benchmark.vc_transitions import cases, records

ARMS = MODES[:2]


def checked_timeout(case):
    for attempt in (case.get("entry_match") or {}).get("attempts", []):
        proof = attempt.get("proof") or {}
        if (
            attempt.get("reason") != "qcp_timeout"
            or proof.get("certificate") != "KERNEL_CHECKED"
        ):
            continue
        manifest = Path(attempt["original_manifest"])
        check(proof["manifest_sha256"] == sha(manifest), manifest)
        goal = read(manifest)["files"]["goal"]
        check(proof["goal_sha256"] == sha(Path(goal)), goal)
        check(
            proof["proof_program_sha256"]
            == sha256(proof["proof_program"].encode()).hexdigest(),
            goal,
        )
        check(proof["proof_roots"] and attempt.get("execution_error"), goal)
        return {
            k: proof[k] for k in ("proof_roots", "goal_sha256", "proof_program_sha256")
        }
    return None


def pending(calls):
    for key, call in calls.items():
        if call["entry"] == "C" and call["after_paired"] == "UNKNOWN":
            for mode in ARMS:
                if call["after_" + mode] == "UNKNOWN":
                    yield (*key, mode)


def reverse_index(path):
    with path.open() as f:
        return unique(
            csv.DictReader(f),
            lambda r: (r["suite"], r["task"], r["input"], r["arm"], int(r["index"])),
        )


def extract(folder, calls, *, reverse=None):
    rows = {}
    missing = set(pending(calls))
    for key, _, case in cases(folder):
        if key not in missing:
            continue
        missing.remove(key)
        suite, task, uid, arm = key
        rows[key] = {
            "suite": suite,
            "task": task,
            "input": uid,
            "arm": arm,
            "cause": case["reason"],
            "queries": Counter(),
            "attempted": case.get("auto_route", {}).get("attempted", 0),
        }
        # Execution can stop before the printer assigns a proof root.
        # Distinguish this from an unsuccessful attempt on an emitted VC.
        observed = case.get("vc_results", [])
        unproved = [v for v in observed if v["status"] == "UNKNOWN"]
        if unproved:
            last = unproved[-1]
            rows[key]["unfinished"] = {
                "kinds": Counter(v["kind"] for v in unproved),
                "last": last["kind"],
                "at_stop": last is observed[-1],
                "roots": last.get("proof_roots", []),
                "line": last.get("line"),
                "stop_line": (case.get("executor_error") or {}).get("line"),
                "sha256": digest(last),
            }
        if proof := checked_timeout(case):
            rows[key]["timeout_after_proof"] = proof
    check(not missing, "missing Auto reports")
    ledger = reverse_index(reverse) if reverse else {}
    for key, vc in records(folder):
        if reverse:
            item = ledger.pop(key, None)
            check(
                item
                and item["before_identity"] == vc["identity"]
                and item["original_goal_sha256"] == vc["goal"]
                and item["before_local"] == vc["local"]
                and all(item[f] == vc[f] for f in ("kind", "roots", "reason")),
                (key, "reverse VC receipt"),
            )
        if key[:-1] in rows:
            rows[key[:-1]]["queries"][vc["kind"]] += 1
    check(not ledger, "missing reverse VC receipts")
    return [rows[k] for k in sorted(rows)]


def summarize(calls, rows):
    expected = set(pending(calls))
    counts = {}
    for row in rows:
        key = tuple(row[k] for k in ("suite", "task", "input", "arm"))
        check(key in expected, key)
        expected.remove(key)
        call = calls[key[:3]]
        arm = key[3]
        check(call["after_" + arm + "_reason"] == row["cause"], key)
        reason = row["cause"]
        if proof := row.get("timeout_after_proof"):
            check(
                "entry/qcp_timeout" in call["after_" + arm + "_detail"].split("|"), key
            )
            check(
                proof["proof_roots"] and len(proof["proof_program_sha256"]) == 64, key
            )
            reason = "timeout_after_proof"
        queries = row["queries"]
        check(all(isinstance(v, int) and v > 0 for v in queries.values()), key)
        single = call["after_" + ARMS[1 - ARMS.index(arm)]] == "PASS"
        for group in [key[0]] + (["external"] if call["external_cohort"] else []):
            entry = counts.setdefault(group, {}).setdefault(
                arm,
                {
                    "all": Counter(),
                    "other_passed": Counter(),
                    "open_queries": Counter(),
                    "queries_if_other_passed": Counter(),
                },
            )
            entry["all"][reason] += 1
            entry["open_queries"].update(queries)
            if single:
                entry["other_passed"][reason] += 1
                entry["queries_if_other_passed"].update(queries)
    check(not expected, "incomplete diagnostic coverage")
    return counts


def proof_frontier(requirements):
    """Which VC kinds would clear the most complete inputs if proved?

    A row joins both arms. Hold every other VC fixed. This counts potential
    successes only, since one refutation can suffice for a failing verdict.
    """
    groups = Counter(frozenset(kinds) for kinds in requirements if kinds and "unmapped" not in kinds)
    kinds = sorted(set().union(*groups))
    frontier = []
    for width in range(1, min(3, len(kinds)) + 1):
        scores = {
            choice: sum(n for needs, n in groups.items() if needs.issubset(choice))
            for choice in combinations(kinds, width)
        }
        best = max(scores.values())
        if best > (frontier[-1]["inputs"] if frontier else 0):
            frontier.append({
                "inputs": best,
                "choices": [list(choice) for choice, n in scores.items() if n == best],
            })
    return frontier


def submission_stages(drivers, rows, callbacks, *, details=None):
    """Group unresolved inputs by work left on the *unresolved* arms.

    Only count a scheduled recovery when its paired result is available.
    Do not substitute work from the independent, uniform depth experiment.
    When requested, retain the same classification and both VC inventories
    per input. Missing inventories differ from observed empty ones.
    """
    evidence = unique(rows, lambda r: (r["suite"], r["task"], r["input"], r["arm"]))
    restored = unique(callbacks, lambda r: (*r["task"].split("/"), r["input"]))
    groups, raw, stops = Counter(), Counter(), Counter()
    with_raw = 0
    for driver in drivers:
        if driver["paired_after_schedule"] != "UNKNOWN":
            continue
        key = tuple(driver[k] for k in ("suite", "task", "input"))
        if details is not None:
            check(key not in details, (key, "duplicate open input"))
        if driver["scheduled_limit"]:
            # The first attempt cannot explain the outcome of a retry.
            groups["unclassified_retry"] += 1
            if details is not None:
                details[key] = ("unclassified_retry", None, None)
            continue
        stages, kinds, submitted = set(), Counter(), Counter()
        supplemental = False
        for arm in ARMS:
            if driver[arm] == "PASS":
                continue
            check(driver[arm] == "UNKNOWN", (key, arm))
            if driver["driver"] == "callback_main" and (*key, arm) not in evidence:
                # Older supplemental captures have a VC inventory but no
                # request ledger. In-pool C callbacks have both.
                supplemental = True
                count = restored[key][arm]["original_vcs"]
                stages.add("not_started" if count == 0 else "unclassified")
                continue
            item = evidence[(*key, arm)]
            n = item["attempted"]
            check(type(n) is int and n >= 0 and (n or not item["queries"]), (key, arm))
            check(item["cause"] == driver[arm + "_reason"], (key, arm))
            submitted.update(item["queries"])
            # A native residual can belong to a conditional execution
            # that never qualified for Auto. Count submissions from the
            # ledger, independently of how the executor named the stop.
            if not n and item.get("unfinished"):
                stages.add("not_started")
            elif item["cause"] == "residual_vc_requires_proof":
                stages.add("proof_only" if item["queries"] else "unclassified")
            else:
                stages.add("mixed" if n else "not_started")
            if not n and (last := item.get("unfinished")):
                check(last["kinds"].get(last["last"], 0) > 0, (key, arm, "last VC"))
                kinds.update(last["kinds"])
                if last["at_stop"] and not last["roots"]:
                    stops[(arm, driver[arm + "_reason"], last["last"])] += 1
        check(stages, key)
        group = next(iter(stages)) if len(stages) == 1 else "mixed"
        if "unclassified" in stages:
            group = "unclassified"
        groups[group] += 1
        if details is not None:
            if supplemental:
                details[key] = (group, None, None)
            else:
                details[key] = (group, submitted, kinds)
        if stages == {"not_started"} and kinds:
            raw.update(kinds)
            with_raw += 1
    return {
        "inputs": groups,
        "not_started_with_vcs": with_raw,
        "unsubmitted_vcs": raw,
        "last_without_roots": {"/".join(k): v for k, v in stops.items()},
    }


def joint_blockers(calls, rows, callbacks, *, ledger=None):
    """Count each open C input once, even if it stops twice or has many VCs.

    The union across the inputs to a task describes everything *currently*
    blocking full coverage. Clearing one stop may still expose another.
    """
    evidence = unique(rows, lambda r: (r["suite"], r["task"], r["input"], r["arm"]))
    restored = unique(callbacks, lambda r: (*r["task"].split("/"), r["input"]))
    inputs, tasks = {}, {}
    proof_kinds, proof_counts, open_arms = {}, {}, {}
    for key, call in calls.items():
        recovered = restored.pop(key) if call["entry"] == "callback" else None
        if (recovered["paired"] if recovered else call["after_paired"]) != "UNKNOWN":
            continue
        causes, kinds, arms = set(), Counter(), []
        for arm in ARMS:
            if recovered:
                status, why = (recovered[arm][f] for f in ("status", "reason"))
            else:
                status, why = call["after_" + arm], call["after_" + arm + "_reason"]
            if status == "PASS":
                continue
            check(status == "UNKNOWN" and why, (key, arm, status, why))
            arms.append(arm)
            record = evidence.get((*key, arm), {}) if not recovered else {}
            if record.get("timeout_after_proof"):
                why = "timeout_after_proof"
            elif why == "concrete_entry_unavailable" and not recovered:
                why = call["after_" + arm + "_detail"] or why
            causes.add(why.removeprefix(arm + "_"))
            if why == "residual_vc_requires_proof":
                # An arm without a recorded original VC cannot be credited
                # to a mechanism identified in the other arm.
                kinds.update(record.get("queries") or {"unmapped": 1})
        check(causes, ("unexplained joint result", key))
        open_arms[key] = " + ".join(arms)
        if causes == {"residual_vc_requires_proof"}:
            proof_kinds[key] = set(kinds)
            if "unmapped" not in kinds:
                proof_counts[key] = sum(kinds.values())
        inputs[key] = causes
        tasks.setdefault(key[:2], set()).update(causes)
    check(not restored, "unused callback")

    def partition(groups):
        return Counter(" + ".join(sorted(xs)) for xs in groups)

    # A task can have several examples. A return proof on one example
    # cannot finish a task still blocked at entry on another example.
    task_kinds = {}
    for key, kinds in proof_kinds.items():
        if tasks[key[:2]] == {"residual_vc_requires_proof"}:
            task_kinds.setdefault(key[:2], set()).update(kinds)
    reasons = {}
    if ledger is not None:
        # A costly timeout can account for many VCs but just one input.
        # An arm with another unresolved obligation needs both interventions.
        per_input = {k: Counter() for k in proof_counts}
        for (*point, arm, _), vc in ledger.items():
            key = tuple(point)
            if key in per_input:
                check(calls[key]["after_" + arm] == "UNKNOWN", (key, arm))
                per_input[key][vc["reason"]] += 1
        for key, counts in per_input.items():
            check(sum(counts.values()) == proof_counts[key], (key, "proof census"))
        reasons = {
            "inputs_by_reasons": partition(per_input.values()),
            "vcs_by_reason": sum(per_input.values(), Counter()),
            "only_interrupted": sum(
                bool(xs) and xs.keys() <= {"group_budget_exhausted_before_start", "timeout"}
                for xs in per_input.values()
            ),
        }
    return {
        "open_arms": Counter(open_arms.values()),
        "proof_only": {
            **reasons,
            "frontier": proof_frontier(proof_kinds.values()),
            "inputs_by_vc_kinds": partition(proof_kinds.values()),
            "tasks_by_vc_kinds": partition(task_kinds.values()),
            "inputs_with_one_vc": sum(n == 1 for n in proof_counts.values()),
            "inputs_by_open_vc_count": Counter(proof_counts.values()),
            "vcs_on_fully_mapped_inputs": sum(proof_counts.values()),
            "external_by_vc_kinds": partition(
                v for k, v in proof_kinds.items() if calls[k]["external_cohort"]
            ),
        },
        "inputs": partition(inputs.values()),
        "external": partition(v for k, v in inputs.items() if calls[k]["external_cohort"]),
        "tasks": {suite: partition(v for (s, _), v in tasks.items() if s == suite)
                  for suite in sorted({k[0] for k in calls})},
    }


def check_repeat(item, original):
    """A replay can stop before the original VC even exists."""
    if item["result"] == "ABSENT":
        evidence = item["entry_timeout"]
        check(item["identity"] is None and item["proof_sha256"] is None
              and item["target"] == original["before_identity"]
              and item["verdicts"][item["arm"]] == "UNKNOWN"
              and evidence["proof_roots"]
              and all(len(evidence[k]) == 64 and all(c in "0123456789abcdef" for c in evidence[k])
                      for k in ("goal_sha256", "proof_program_sha256")), item)
        return
    check("entry_timeout" not in item and item["identity"] == original["before_identity"], item)
    check(item["result"] in {"VALID", "UNKNOWN"}, item)
    if item["result"] == "VALID":
        check(len(item["proof_sha256"]) == 64, item)


def repeated_proofs(directory, calls, binary, reverse):
    """Replay jobs where a previously proved query reopens."""
    from tools.benchmark.vc_transitions import inventory

    check(read(directory / "run.json")["binary_sha256"] == binary, directory)
    targets = reopened_targets(reverse)
    wanted = {k[:4] for k in targets}
    subjects = {k[:2] for k in targets}
    groups = read(directory / "manifest.json")
    check({tuple(g["task"].split("/")) for g in groups} == subjects, "repeat tasks")
    verdicts = {}
    for group in groups:
        task = tuple(group["task"].split("/"))
        paired = read(directory / group["task"] / "report.json")
        for c in paired["results"]:
            verdicts[(*task, c["id"])] = {
                **{arm: c[arm]["status"] for arm in ARMS},
                "paired": c["status"],
            }
        for point in group["inputs"]:
            key = (*group["task"].split("/"), point["id"])
            check(
                all(
                    calls[key][k] == point[k]
                    for k in ("main_sha256", "entry_sha256", "source_sha256")
                ),
                key,
            )
    decisions = inventory(records(directory, wanted=wanted))
    missing = {k[:4] for k in targets if k not in decisions}
    timeouts = {}
    if missing:
        for k, _, case in cases(directory):
            if k in missing:
                check(case["reason"] == "execution_timeout_after_entry_proof"
                      and case["status"] == "UNKNOWN" and not case.get("vc_results")
                      and not case.get("auto_route", {}).get("results"), k)
                timeouts[k] = checked_timeout(case)
                check(timeouts[k], k)
    out = []
    for key in sorted(targets):
        record = decisions.get(key)
        suite, task, uid, arm, index = key
        item = dict(suite=suite, task=task, input=uid, arm=arm, index=index,
                    verdicts=verdicts[key[:3]])
        if record is None:
            item.update(identity=None, proof_sha256=None, result="ABSENT",
                        target=targets[key]["before_identity"], entry_timeout=timeouts[key[:4]])
        else:
            item.update(identity=record["identity"], result=record["status"],
                        proof_sha256=record["proof"])
        check_repeat(item, targets[key])
        out.append(item)
    return out


def audit_entry_repeats(arms, calls, repeats):
    """Replay whole jobs for executions that timed out after proving Require."""
    targets = {(a["suite"], a["task"], a["input"]) for a in arms
               if a.get("timeout_after_proof")}
    jobs = {k[:2] for k in targets}
    expected = {k for k in calls if k[:2] in jobs}
    counts = Counter()
    for item in repeats:
        facts, result = item["capture"], item["repeat"]
        key = tuple(facts[k] for k in ("suite", "task", "input"))
        check(key in expected, key)
        expected.remove(key)
        original = calls[key]
        for label in ("source_sha256", "main_sha256", "entry_sha256", "bind_sha256",
                      "function", "spec", "limits", "runtime_sha256"):
            # Unnamed specifications are None in jobs and empty fields in CSV.
            check((facts[label] or "") == original[label], (key, label))
        if original["after_complete"] and result["complete"]:
            check(original["after_outcome_sha256"] == result["outcome_sha256"], key)
        if key in targets:
            counts[result["paired"]] += 1
    check(not expected, "missing entry repeat")
    return counts


def entry_repeats(directory, arms, calls, binary):
    from tools.benchmark.effect_study import collect

    meta, rows = collect(directory)
    check(meta["binary_sha256"] == binary, "changed repeat executor")
    data = [{"capture": facts, "repeat": result} for facts, result in rows.values()]
    return {"targets": audit_entry_repeats(arms, calls, data), "inputs": data}


def recovered_proofs(folder):
    """Only count completed original proofs, never a changed tactic verdict."""
    fields = ("suite", "task", "input", "arm", "index")
    return [
        dict(zip(fields, key, strict=True)) | record
        for key, record in records(folder, recovered=True)
    ]


def audit_recovered(rows, calls):
    from spectest.auto_route import DEFAULT_ROCQ_TIMEOUT_MS

    keys = ("suite", "task", "input", "arm", "index")
    receipts = unique(rows, lambda row: tuple(row[k] for k in keys))
    budgets = {}
    for key, r in receipts.items():
        check(
            r["certificate"] == "KERNEL_CHECKED" and r["status"] == r["local"] == "VALID"
            and r["roots"] and all(len(r[k]) == 64 for k in ("proof", "goal", "identity"))
            and 1000 <= r["budget_ms"] <= DEFAULT_ROCQ_TIMEOUT_MS
            and budgets.setdefault(key[:4], r["budget_ms"]) == r["budget_ms"],
            ("resumed proof", key),
        )
    arms = Counter(k[:4] for k in receipts)
    for k, count in arms.items():
        check(count <= calls[k[:3]]["after_" + k[3] + "_kernel_vcs"], k)
    inputs = {k[:3] for k in arms}
    return {
        "queries": len(receipts),
        "arms": len(arms),
        "inputs": len(inputs),
        "paired": Counter(calls[k]["after_paired"] for k in sorted(inputs)),
    }


def reopened_targets(reverse):
    """All identical goals whose kernel proof failed to recur, including open checkpoints."""
    return {
        k: r
        for k, r in reverse_index(reverse).items()
        if r["result"] == "VALID" and r["proof_sha256"]
    }


def timeout_targets(reverse):
    """Historical protocol for comparisons before checkpointing."""
    return {k: r for k, r in reopened_targets(reverse).items() if r["reason"] == "timeout"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="raw run with both arms")
    parser.add_argument(
        "data", type=Path, help="directory containing the exported tables"
    )
    parser.add_argument("--series", choices=tuple(PREVIOUS), default="footprints")
    parser.add_argument(
        "--repeat", type=Path, help="serial repeat of jobs with reopened proofs"
    )
    parser.add_argument(
        "--entry-repeat", type=Path, help="repeat jobs with execution timeouts after entry proof"
    )
    args = parser.parse_args()
    calls = {
        (r["suite"], r["task"], r["input"]): r
        for directory in SUITES.values()
        for r in rows_at(args.data / directory / (args.series + ".csv"))
    }
    evidence = args.data / "paper/evidence"
    binary = read(args.folder / "run.json")["binary_sha256"]
    meta = read(evidence / (args.series + ".json"))
    check(binary == meta["binary_sha256"][1], "diagnostic executor")
    reverse = evidence / (args.series + "-reverse.csv")
    if args.series in REVERSE_SERIES:
        check(sha(reverse) == meta["reverse_vcs"]["csv_sha256"], reverse)
    rows = extract(
        args.folder, calls, reverse=reverse if args.series in REVERSE_SERIES else None
    )
    result = {
        "binary_sha256": binary,
        "summary": summarize(calls, rows),
        "arms": rows,
    }
    if args.series in series_from("closure"):
        result["recovered"] = recovered_proofs(args.folder)
        audit_recovered(result["recovered"], calls)
    if args.repeat:
        result["repeated"] = repeated_proofs(
            args.repeat,
            calls,
            result["binary_sha256"],
            reverse,
        )
    if args.entry_repeat:
        result["entry_repeats"] = entry_repeats(args.entry_repeat, rows, calls, binary)
    (evidence / (args.series + "-automation.json")).write_text(
        json.dumps(result, indent=2) + "\n"
    )


if __name__ == "__main__":
    main()
