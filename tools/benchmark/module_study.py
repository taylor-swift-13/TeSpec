"""Replay all open queries of each arm eligible for shared declarations.

Both settings use the same dependency cache and proof generator, starting
each replay with an empty store. No refutations, retries or driver verdicts
enter the totals.
"""

import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path
from time import monotonic
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from spectest import coq_objects, goal_module
from spectest.auto_decide import prove_original_batch
from spectest.auto_route import DEFAULT_ROCQ_TIMEOUT_MS
from spectest.auto_vc import path_record
from tools.benchmark.effect_study import check, read, sha
from tools.benchmark.guard_study import ORDER
from tools.benchmark.vc_transitions import cases, inventory, records


def cohort(folder):
    ledger = inventory(records(folder))
    for key, _, case in cases(folder):
        items = []
        groups = set()
        for d in case.get("auto_route", {}).get("results", []):
            i = d["vc_index"]
            old = ledger.get((*key, i))
            if not old:
                continue
            path = Path(d["artifact"])
            check(sha(path) == d["sha256"], path)
            query = read(path)["input"]
            check(query == path_record(case["target_layout"], query["vc"]), path)
            groups.add((query["check_mode"], old["kind"]))
            items.append((i, old["identity"], query))
        if len(groups) < 2:
            continue
        goal = Path(case["vc"]["files"]["goal"])
        if goal_module.worth_sharing(goal.stat().st_size, len(groups)):
            yield case, [x[2] for x in items], {
                "arm": list(key), "groups": len(groups), "bytes": goal.stat().st_size,
                "goal": sha(goal), "indices": [x[0] for x in items],
                "identities": [x[1] for x in items],
            }


def replay(case, queries, enabled):
    notes = [{} for _ in queries]
    share = goal_module.worth_sharing if enabled else lambda *_: False
    with (
        patch.object(coq_objects, "_checked_objects", type(coq_objects._checked_objects)()),
        coq_objects.entry_dependency_cache(),
        patch.object(goal_module, "worth_sharing", share),
    ):
        start = monotonic()
        results = prove_original_batch(case, queries, DEFAULT_ROCQ_TIMEOUT_MS, diagnostics=notes)
        elapsed = monotonic() - start
    receipts = {}
    checked = []
    for i, (q, r) in enumerate(zip(queries, results, strict=True)):
        if r is None:
            continue
        check(r["certificate"] == "KERNEL_CHECKED" and r["status"] == "VALID"
              and r["proof_roots"] == q["vc"]["proof_roots"]
              and r["goal_sha256"] == case["vc"]["immutable_sha256"]["goal"], i)
        obj = r["compiler"].get("declarations", {})
        check(bool(obj) == enabled, "module eligibility changed")
        receipts[r["proof_program_sha256"]] = obj
        checked.append(i)
    return {
        "shared": enabled, "seconds": round(elapsed, 6), "checked": checked,
        "receipts": receipts,
        "open": dict(Counter(d["reason"] for d in notes if d)),
    }


def summarize(rows, forward=None):
    seen = set()
    stats = defaultdict(Counter)
    for row in rows:
        key = tuple(row["arm"])
        ids = row["indices"]
        check(key not in seen and len(ids) == len(set(ids)) == len(row["identities"]), key)
        seen.add(key)
        check(1 < row["groups"] <= len(ids)
              and goal_module.worth_sharing(row["bytes"], row["groups"]), key)
        if forward is not None:
            expected = {int(k[4]): r for k, r in forward.items() if k[:4] == key}
            check(expected.keys() == set(ids), key)
            for i, h in zip(ids, row["identities"], strict=True):
                check(expected[i]["before_identity"] == h
                      and expected[i]["original_goal_sha256"] == row["goal"], key)
        check(tuple(r["shared"] for r in row["runs"]) == ORDER, key)
        for flag in (False, True):
            totals = stats["shared" if flag else "separate"]
            totals["arms"] += 1
            totals["queries"] += len(ids)
            durable = set(range(len(ids)))
            for r in row["runs"]:
                if r["shared"] != flag:
                    continue
                checked = r["checked"]
                check(checked == sorted(set(checked)) and set(checked) <= set(range(len(ids))), key)
                check(len(checked) + sum(r["open"].values()) == len(ids)
                      and r["seconds"] > 0 and bool(checked) == bool(r["receipts"]), key)
                for h, obj in r["receipts"].items():
                    check(len(h) == 64 and bool(obj) == flag, key)
                    if flag:
                        check(len(obj["object_sha256"]) == len(obj["wrapper_sha256"]) == 64, key)
                        totals["reused_proof_units"] += int(obj["reused"])
                durable.intersection_update(checked)
                totals["mean_seconds"] += r["seconds"] / 2
                totals["checked_across_runs"] += len(checked)
            totals["checked_twice"] += len(durable)
            totals["complete_twice"] += int(len(durable) == len(ids))
    check(seen, "empty module study")
    for totals in stats.values():
        totals["mean_seconds"] = round(totals["mean_seconds"], 6)
    return dict(stats)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    rows = []
    for case, queries, row in cohort(args.before):
        print(row["arm"], len(queries), flush=True)
        row["runs"] = []
        for enabled in ORDER:
            r = replay(case, queries, enabled)
            row["runs"].append(r)
            print(enabled, r["seconds"], len(r["checked"]), r["open"], flush=True)
        rows.append(row)
    result = {
        "binary_sha256": read(args.before / "run.json")["binary_sha256"],
        "group_ms": DEFAULT_ROCQ_TIMEOUT_MS, "arms": rows, "summary": summarize(rows),
    }
    print(result["summary"])
    args.output.parent.mkdir(exist_ok=True, parents=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
