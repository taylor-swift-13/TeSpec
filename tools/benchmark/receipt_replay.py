"""Recheck previously certified batches on identical reopened VCs.

Run only on trusted local study archives. This diagnostic compiles the earlier
Rocq programs again with a separate limit. It never updates an Auto verdict.
"""

import argparse
import sys
from collections import defaultdict
from hashlib import sha256
from pathlib import Path
from time import monotonic

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from spectest import goal_module
from spectest.auto_decide import _batch_roots, _compile_original, _verified_assumptions
from tools.benchmark.automation import reopened_targets
from tools.benchmark.effect_study import check, read, sha
from tools.benchmark.main_study import save
from tools.benchmark.vc_transitions import cases, inventory, records


def plans(ledger):
    grouped = defaultdict(list)
    for key, row in reopened_targets(ledger).items():
        grouped[(*key[:4], row["proof_sha256"])].append((key, row))
    for k, targets in sorted(grouped.items()):
        roots = {r["original_goal_sha256"] for _, r in targets}
        check(len(roots) == 1, "batch spans different sources")
        yield {
            "arm": list(k[:4]), "program": k[4], "goal": roots.pop(),
            "queries": [
                {"index": key[4], "roots": r["roots"].split(), "identity": r["before_identity"]}
                for key, r in sorted(targets)
            ],
        }


def replay(previous, current, ledger):
    batches = list(plans(ledger))
    wanted = {tuple(plan["arm"]) for plan in batches}
    old, new = [inventory(records(base, wanted=wanted)) for base in (previous, current)]
    prior, live = [
        {k: case for k, _, case in cases(base) if k in wanted} for base in (previous, current)
    ]
    for plan in batches:
        key = tuple(plan["arm"])
        for row in plan["queries"]:
            q = (*key, row["index"])
            check(
                old[q]["identity"] == new[q]["identity"] == row["identity"]
                and old[q]["proof"] == plan["program"]
                and old[q]["status"] == "VALID" and new[q]["status"] == "UNKNOWN",
                "changed input or previous certificate",
            )
        receipt = prior[key]["vc_results"][plan["queries"][0]["index"]]["auto_decision"]
        check(sha(Path(receipt["artifact"])) == receipt["sha256"], "altered receipt")
        proof = read(Path(receipt["artifact"]))
        script, roots = proof["proof_program"], proof["batch_roots"]
        check(sha256(script.encode()).hexdigest() == plan["program"], "different program")
        check(all(set(q["roots"]) <= set(roots) for q in plan["queries"]), "missing roots")
        check(not proof.get("checked_layout_sizes"), "needs a layout-specific audit")
        case = live[key]
        manifest = case["vc"]
        path = Path(manifest["files"]["goal"])
        raw = path.read_bytes()
        check(sha256(raw).hexdigest() == plan["goal"], "changed source")
        module = goal_module.eligible(raw, path.stem, roots) if path.stem + "." in script else None
        start = monotonic()
        log = _compile_original(
            manifest, case.get("auto_guard_recheck"), raw, script, start + 60,
            goal_module=module,
        )
        assumptions = _verified_assumptions(log, len(roots), sizes={})
        check(set(assumptions) <= set(proof["assumptions"]), "new proof assumption")
        verified = _batch_roots(log, roots)
        plan.update(checked=verified, batch=roots, seconds=round(monotonic() - start, 6),
                    assumptions=assumptions, manifest=sha(Path(manifest["manifest"])))
    return {"ledger": sha(ledger), "seconds_per_batch": 60, "batches": batches}


def audit(data, ledger):
    check(data["ledger"] == sha(ledger) and data["seconds_per_batch"] == 60, "protocol")
    count = 0
    for plan, result in zip(plans(ledger), data["batches"], strict=True):
        check(plan.items() <= result.items() and len(result["manifest"]) == 64, "replay identity")
        check(set(result["checked"]) <= set(result["batch"]), "foreign replay root")
        count += sum(set(row["roots"]) <= set(result["checked"]) for row in plan["queries"])
    return count


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("previous", "current", "ledger", "out"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    data = replay(args.previous, args.current, args.ledger)
    print("Rechecked", audit(data, args.ledger))
    save(args.out, data)
