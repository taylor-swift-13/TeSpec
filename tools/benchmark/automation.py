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
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tools.benchmark.effect_study import (
    MODES,
    PREVIOUS,
    REVERSE_SERIES,
    SUITES,
    check,
    read,
    rows_at,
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


def joint_blockers(calls, rows, callbacks):
    """Count each open C input once, even if it stops twice or has many VCs.

    The union across the inputs to a task describes everything *currently*
    blocking full coverage. Clearing one stop may still expose another.
    """
    checked = {(r["suite"], r["task"], r["input"], r["arm"])
               for r in rows if r.get("timeout_after_proof")}
    restored = unique(callbacks, lambda r: (*r["task"].split("/"), r["input"]))
    inputs, tasks = {}, {}
    for key, call in calls.items():
        recovered = restored.pop(key) if call["entry"] == "callback" else None
        if (recovered["paired"] if recovered else call["after_paired"]) != "UNKNOWN":
            continue
        causes = set()
        for arm in ARMS:
            if recovered:
                status, why = (recovered[arm][f] for f in ("status", "reason"))
            else:
                status, why = call["after_" + arm], call["after_" + arm + "_reason"]
            if status == "PASS":
                continue
            check(status == "UNKNOWN" and why, (key, arm, status, why))
            if (*key, arm) in checked:
                why = "timeout_after_proof"
            elif why == "concrete_entry_unavailable" and not recovered:
                why = call["after_" + arm + "_detail"] or why
            causes.add(why.removeprefix(arm + "_"))
        check(causes, ("unexplained joint result", key))
        inputs[key] = causes
        tasks.setdefault(key[:2], set()).update(causes)
    check(not restored, "unused callback")

    def partition(groups):
        return Counter(" + ".join(sorted(xs)) for xs in groups)

    return {
        "inputs": partition(inputs.values()),
        "external": partition(v for k, v in inputs.items() if calls[k]["external_cohort"]),
        "tasks": {suite: partition(v for (s, _), v in tasks.items() if s == suite)
                  for suite in sorted({k[0] for k in calls})},
    }


def repeated_proofs(directory, calls, binary, reverse):
    """Replay jobs where a previously proved query now times out."""
    from tools.benchmark.vc_transitions import inventory

    check(read(directory / "run.json")["binary_sha256"] == binary, directory)
    targets = timeout_targets(reverse)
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
    out = []
    for key in sorted(targets):
        record = decisions[key]
        check(record["identity"] == targets[key]["before_identity"], key)
        suite, task, uid, arm, index = key
        out.append(
            {
                "suite": suite,
                "task": task,
                "input": uid,
                "arm": arm,
                "index": index,
                "verdicts": verdicts[key[:3]],
                "identity": record["identity"],
                "result": record["status"],
                "proof_sha256": record["proof"],
            }
        )
    return out


def timeout_targets(reverse):
    return {
        k: r
        for k, r in reverse_index(reverse).items()
        if r["result"] == "VALID" and r["proof_sha256"] and r["reason"] == "timeout"
    }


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
    if args.repeat:
        result["repeated"] = repeated_proofs(
            args.repeat,
            calls,
            result["binary_sha256"],
            reverse,
        )
    (evidence / (args.series + "-automation.json")).write_text(
        json.dumps(result, indent=2) + "\n"
    )


if __name__ == "__main__":
    main()
