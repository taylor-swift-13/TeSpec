"""Replay every multi-query timeout on the same frozen QCP verification conditions.

Both schedules use the same current tactics. The control disables root budgets and
checkpoints. The old generator only shared time in batches with a local fold.
Require that exception to be absent, so the control reproduces its schedule.
Keep compiled object reuse disabled throughout. Each side receives a single
20 second budget for the entire group, including all attempted checkpoints.
"""

import argparse
import csv
import hashlib
import json
import sys
from collections import Counter, defaultdict
from contextlib import ExitStack
from pathlib import Path
from time import monotonic
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from spectest import auto_decide, coq_objects
from spectest.auto_root_witnesses import root_bodies
from spectest.auto_route import DEFAULT_ROCQ_TIMEOUT_MS
from spectest.auto_spatial_search import can_bind_fold
from spectest.auto_vc import path_record
from tools.benchmark.effect_study import check, read, sha
from tools.benchmark.guard_study import ORDER
from tools.benchmark.vc_transitions import cases, inventory, records


def eligible(folder):
    ledger = inventory(records(folder))
    for key, _, case in cases(folder):
        groups = defaultdict(list)
        for decision in case.get("auto_route", {}).get("results", []):
            index = decision["vc_index"]
            item = ledger.get((*key, index))
            if item is None or item["reason"] != "timeout":
                continue
            path = Path(decision["artifact"])
            check(sha(path) == decision["sha256"], path)
            query = read(path)["input"]
            check(query == path_record(case["target_layout"], query["vc"]), path)
            groups[query["check_mode"], item["kind"]].append((index, item, query))
        for (mode, kind), group in groups.items():
            if len(group) < 2:
                continue
            indices, items, queries = zip(*group, strict=True)
            roots = [q["vc"]["proof_roots"] for q in queries]
            goal = case["vc"]["immutable_sha256"]["goal"]
            names = list(dict.fromkeys(r for rs in roots for r in rs))
            check(
                len(names) <= auto_decide._ROOT_LIMIT, "multiple old compilation units"
            )
            raw = Path(case["vc"]["files"]["goal"]).read_bytes()
            check(hashlib.sha256(raw).hexdigest() == goal, "changed goal")
            bodies = root_bodies(raw, names)
            check(set(bodies) == set(names), "missing proof root")
            local = [
                body
                for body in bodies.values()
                if "EX " in body and "|->" in body and "|--" in body
            ]
            if kind not in ("return", "partial_solve") and len(local) > 1:
                check(
                    not any(map(can_bind_fold, local)), "legacy fold budget would apply"
                )
            yield (
                case,
                queries,
                {
                    "arm": list(key),
                    "mode": mode,
                    "kind": kind,
                    "indices": list(indices),
                    "roots": roots,
                    "identities": [item["identity"] for item in items],
                    "goal_sha256": goal,
                    "manifest_sha256": sha(Path(case["vc"]["manifest"])),
                    "root_sha256": {
                        r: hashlib.sha256(bodies[r].encode()).hexdigest() for r in names
                    },
                },
            )


def run(case, queries, row, enabled):
    notes = [{} for _ in queries]
    with ExitStack() as stack:
        stack.callback(coq_objects.enabled.reset, coq_objects.enabled.set(False))
        if not enabled:
            stack.enter_context(
                patch.object(auto_decide, "fair_search", lambda s, *_: s)
            )
            stack.enter_context(
                patch.object(auto_decide, "checkpoint_width", lambda _: None)
            )
        start = monotonic()
        results = auto_decide.prove_original_batch(
            case, queries, DEFAULT_ROCQ_TIMEOUT_MS, diagnostics=notes
        )
        elapsed = monotonic() - start
    checked, reasons = [], []
    for i, (answer, note) in enumerate(zip(results, notes, strict=True)):
        if answer is None:
            reasons.append(note["reason"])
            continue
        proof = hashlib.sha256(answer["proof_program"].encode()).hexdigest()
        check(
            answer["status"] == "VALID"
            and answer["certificate"] == "KERNEL_CHECKED"
            and answer["goal_sha256"] == row["goal_sha256"]
            and answer["manifest_sha256"] == row["manifest_sha256"]
            and answer["proof_roots"] == row["roots"][i]
            and proof == answer["proof_program_sha256"],
            "unbound proof",
        )
        reasons.append(None)
        checked.append(
            {
                "index": row["indices"][i],
                "identity": row["identities"][i],
                "roots": answer["proof_roots"],
                "certificate": answer["certificate"],
                "program_sha256": proof,
            }
        )
    return {
        "enabled": enabled,
        "seconds": round(elapsed, 6),
        "checked": checked,
        "reasons": reasons,
    }


def measure(folder):
    rows = []
    for case, queries, row in eligible(folder):
        row["runs"] = []
        for enabled in ORDER:
            sample = run(case, queries, row, enabled)
            print(
                *row["arm"],
                enabled,
                sample["seconds"],
                len(sample["checked"]),
                "/",
                len(queries),
                flush=True,
            )
            row["runs"].append(sample)
        rows.append(row)
    return rows


def _sha256(value):
    return (
        isinstance(value, str)
        and len(value) == 64
        and all(c in "0123456789abcdef" for c in value)
    )


def _results(run, row):
    reasons = run["reasons"]
    check(len(reasons) == len(row["indices"]), "missing decisions")
    check(0 < run["seconds"] < float("inf"), "invalid elapsed time")
    expected = []
    for i, reason in enumerate(reasons):
        if reason is None:
            expected.append(i)
        else:
            check(isinstance(reason, str) and reason, "missing reason")
    for i, proof in zip(expected, run["checked"], strict=True):
        check(
            proof["index"] == row["indices"][i]
            and proof["identity"] == row["identities"][i]
            and proof["roots"] == row["roots"][i]
            and proof["certificate"] == "KERNEL_CHECKED"
            and _sha256(proof["program_sha256"]),
            "wrong proof binding",
        )
    return set(expected)


def summarize(rows):
    """Count paired changes conservatively across both replay orders."""
    totals = Counter()
    seen = set()
    for row in rows:
        n = len(row["indices"])
        check(n == len(row["roots"]) == len(row["identities"]) > 1, "missing queries")
        check(row["indices"] == sorted(row["indices"]), "changed query order")
        check(all(row["roots"]), "empty query")
        roots = {r for rs in row["roots"] for r in rs}
        check(roots == row["root_sha256"].keys(), "wrong root set")
        check(
            all(
                map(
                    _sha256,
                    [
                        row["goal_sha256"],
                        row["manifest_sha256"],
                        *row["identities"],
                        *row["root_sha256"].values(),
                    ],
                )
            ),
            "invalid digest",
        )
        for index in row["indices"]:
            key = (*row["arm"], index)
            check(key not in seen, "duplicate query")
            seen.add(key)
        runs = row["runs"]
        check(
            len(runs) == len(ORDER)
            and all(
                r["enabled"] is value for r, value in zip(runs, ORDER, strict=True)
            ),
            "missing or reordered trial",
        )
        control_1, on_1, on_2, control_2 = [_results(run, row) for run in runs]
        totals.update(batches=1, queries=n, roots=len(roots))
        for mode, i, j, first, second in (
            ("off", 0, 3, control_1, control_2),
            ("on", 1, 2, on_1, on_2),
        ):
            totals[mode + "_both"] += len(first & second)
            totals[mode + "_either"] += len(first | second)
            totals[mode + "_complete_both"] += int(len(first & second) == n)
            totals[mode + "_seconds"] += (runs[i]["seconds"] + runs[j]["seconds"]) / 2
            totals[mode + "_timed_out_runs"] += sum(
                "timeout" in trial["reasons"] for trial in (runs[i], runs[j])
            )
            totals[mode + "_interrupted_with_proofs"] += sum(
                bool(trial["checked"]) and "timeout" in trial["reasons"]
                for trial in (runs[i], runs[j])
            )
        # A VC must close in both runs of one configuration and neither
        # run of the other. Distinguish all timing-sensitive outcomes.
        gains = (on_1 & on_2) - (control_1 | control_2)
        losses = (control_1 & control_2) - (on_1 | on_2)
        totals.update(
            gains=len(gains),
            losses=len(losses),
            batches_with_gains=int(bool(gains)),
            batches_with_losses=int(bool(losses)),
            unstable=len((on_1 ^ on_2) | (control_1 ^ control_2)),
        )
    for mode in ("off", "on"):
        key = mode + "_seconds"
        totals[key] = round(totals[key], 6)
    return dict(totals)


def _cohort(ledger):
    """Derive expected multi-VC timeouts from the prior released reverse ledger."""
    groups = defaultdict(dict)
    with ledger.open(newline="") as f:
        for item in csv.DictReader(f):
            if item["reason"] != "timeout":
                continue
            key = tuple(item[k] for k in ("suite", "task", "input", "arm", "kind"))
            idx = int(item["index"])
            check(idx not in groups[key], "duplicate source query")
            groups[key][idx] = (
                item["original_goal_sha256"],
                item["before_identity"],
                item["roots"].split(),
            )
    return {k: v for k, v in groups.items() if len(v) > 1}


def audit(data, ledger, baseline_binary):
    check(
        data["baseline_binary_sha256"] == baseline_binary
        and data["ledger_sha256"] == sha(ledger),
        "source experiment",
    )
    check(
        data["budget_ms"] == DEFAULT_ROCQ_TIMEOUT_MS
        and data["checkpoint_width"]
        == auto_decide.checkpoint_width(DEFAULT_ROCQ_TIMEOUT_MS)
        and data["compiled_object_cache"] == "disabled",
        "trial policy",
    )
    totals = summarize(data["batches"])
    check(data["summary"] == totals, "replay totals")
    expected = _cohort(ledger)
    for row in data["batches"]:
        check(
            row["mode"] == path_record({}, {"kind": row["kind"]})["check_mode"],
            "query mode",
        )
        key = (*row["arm"], row["kind"])
        by_index = {
            index: (row["goal_sha256"], identity, roots)
            for index, identity, roots in zip(
                row["indices"], row["identities"], row["roots"], strict=True
            )
        }
        check(key in expected and expected.pop(key) == by_index, "foreign cohort")
    check(not expected, "incomplete timeout cohort")
    return totals


def report(folder, ledger, rows):
    baseline = read(folder / "run.json")["binary_sha256"]
    data = {
        "baseline_binary_sha256": baseline,
        "ledger_sha256": sha(ledger),
        "budget_ms": DEFAULT_ROCQ_TIMEOUT_MS,
        "checkpoint_width": auto_decide.checkpoint_width(DEFAULT_ROCQ_TIMEOUT_MS),
        "compiled_object_cache": "disabled",
        "batches": rows,
        "summary": summarize(rows),
    }
    audit(data, ledger, baseline)
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="previous C main study")
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--ledger", required=True, type=Path, help="previous reverse CSV"
    )
    args = parser.parse_args()
    data = report(args.folder, args.ledger, measure(args.folder))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(data, indent=2) + "\n")
    print(json.dumps(data["summary"]))


if __name__ == "__main__":
    main()
