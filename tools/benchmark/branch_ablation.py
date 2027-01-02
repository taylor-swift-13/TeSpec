"""Replay complete unresolved proof groups with a shared disjunct.

A enables both shared proofs and their checkpoint schedule. B enables
projected guards and spatial witnesses. All cells reuse identical whole
goals. Only --run invokes Rocq. Times cover the first positive pass,
without credit retries. A unit's wall time is shared by all its VCs.
"""
import argparse
import json
import math
import re
import sys
from collections import OrderedDict, defaultdict
from hashlib import sha256
from pathlib import Path
from time import monotonic
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from spectest import auto_branches as branches
from spectest import auto_decide as ad
from spectest import auto_domain_steps as steps
from spectest import coq_objects, paired_entry
from spectest.auto_original_arm import _GROUND_MODULES
from spectest.auto_root_witnesses import root_bodies
from tools.benchmark import vc_transitions as vc
from tools.benchmark.effect_study import check, digest, read, sha, unique

SCHEMA = "tespec-branch-ablation/v1"
CELLS = ("00", "01", "10", "11")
ORDERS = {"forward": CELLS, "reverse": CELLS[::-1], "both": CELLS + CELLS[::-1]}


def groups(case):
    """Retain earlier successes in their original request order."""
    grouped = defaultdict(list)
    for row in case["auto_route"]["results"]:
        path, i = Path(row["artifact"]), row["vc_index"]
        check(sha(path) == row["sha256"], "record hash")
        receipt, source = read(path), case["vc_results"][i]
        status = vc.parent_status(case, source, row)
        query = receipt["input"]
        key = ad.proof_group(query)
        check(key and i == receipt["vc_index"] and receipt["status"] == row["status"]
              and all(query["vc"][k] == source[k] for k in ("kind", "path", "goal", "proof_roots")),
              "original request")
        entry = {"index": i, "before": status, "roots": source["proof_roots"],
                 "record_sha256": digest(query)}
        grouped[key].append((entry, query))
    for key, entries in grouped.items():
        rows, queries = zip(*entries)
        if any(row["before"] == "UNKNOWN" for row in rows):
            yield list(key), list(rows), list(queries)


def select(folder):
    counts = {"arms": 0, "residual_arms": 0, "pending_groups": 0, "shared_groups": 0}
    plans, work = [], []
    for key, prov, case in vc.cases(folder):
        counts["arms"] += 1
        if case["status"] != "UNKNOWN" or case.get("reason") != "residual_vc_requires_proof":
            continue
        counts["residual_arms"] += 1
        check(case["phases"]["execution"] == "PASS" and case["phases"]["precondition"] == "SAT",
              "proof-only residual")
        goal, context = vc.context(prov, case)
        raw = Path(case["vc"]["files"]["goal"]).read_bytes()
        for kind, rows, queries in groups(case):
            counts["pending_groups"] += 1
            roots = {root for row in rows for root in row["roots"]}
            bodies = root_bodies(raw, roots)
            check(bodies.keys() == roots, "missing original body")
            shared = branches.shared(bodies)
            if not shared:
                continue
            counts["shared_groups"] += 1
            suite, task, name, arm = key
            parent = read(folder / suite / task / "report.json")
            driver = unique(parent["results"], lambda x: x["id"])[name]["driver"]
            report = read(Path(parent["branches"][arm]["report"]))
            limit = report["proof_credits"]["limit_ms"]
            check(limit == report["vc_policy"]["rocq_timeout_ms"] and limit > 0
                  and sha(Path(driver["path"])) == driver["sha256"], "deadline or driver")
            plans.append({
                "target": list(key), "group": kind, "limit_ms": limit, "rows": rows,
                "main_sha256": driver["sha256"], "context_sha256": context, "goal_sha256": goal,
                "case_sha256": digest(case), "manifest_sha256": sha(Path(case["vc"]["manifest"])),
                "shared": [[name for name, *_ in cluster] for cluster in shared],
            })
            work.append((case, queries))
    return {"source_sha256": sha(folder / "manifest.json"), "counts": counts, "groups": plans}, work


def trial(cell, plan, case, records, warm, compiler):
    """Trace production units, including failed, timed-out and unstarted ones."""
    units, notes = [], [{} for _ in records]
    schedule, compile_one, decide = ad._proof_units, ad._compile_original, ad.check_original_decision

    def watch(*args, **kw):
        for indices, roots, deadline in schedule(*args, **kw):
            unit = {"positions": indices, "roots": roots, "attempts": [], "checked": []}
            units.append(unit)
            start = monotonic()
            yield indices, roots, deadline
            unit["wall"] = round(monotonic() - start, 6)

    def emit(*args, **kw):
        units[-1]["attempts"].append(args[3])
        return compile_one(*args, **kw)

    def certify(*args, **kw):
        proof = decide(*args, **kw)
        units[-1]["receipt"] = proof
        return proof

    with (patch.object(branches, "shared", branches.shared if cell[0] == "1" else lambda _: []),
          patch.object(steps, "registrations", steps.registrations if cell[1] == "1" else lambda _: ""),
          patch.object(coq_objects, "_checked_objects", warm.copy()),
          paired_entry.Admissions().arm(plan["target"][-1]),
          patch.object(ad, "_proof_units", watch), patch.object(ad, "_compile_original", emit),
          patch.object(ad, "check_original_decision", certify)):
        start = monotonic()
        result = ad.prove_original_batch(case, records, plan["limit_ms"], diagnostics=notes)
        wall = round(monotonic() - start, 6)
    check(digest(case) == plan["case_sha256"]
          and [digest(r) for r in records] == [r["record_sha256"] for r in plan["rows"]],
          "mutated input")
    for unit in units:
        attempts = unit.pop("attempts")
        unit["programs"] = [sha256(p.encode()).hexdigest() for p in attempts]
        unit["injections"] = sum(p.count("inject_simple tespec_branch_") for p in attempts)
        unit["witnesses"] = sum(p.count("unshelve (verify_arm ") for p in attempts)
        if proof := unit.pop("receipt", None):
            env = proof["compiler"]
            check(proof["certificate"] == "KERNEL_CHECKED" and env["sha256"] == compiler
                  and env["dependency_cache_hit"] and proof["goal_sha256"] == plan["goal_sha256"]
                  and proof["manifest_sha256"] == plan["manifest_sha256"]
                  and proof.get("batch_roots", proof["proof_roots"]) == unit["roots"]
                  and proof["proof_program_sha256"] == unit["programs"][-1], "proof audit")
            unit.update(checked=proof["proof_roots"], assumptions=proof["assumptions"],
                        dependency_cache_hit=env["dependency_cache_hit"],
                        declarations=env.get("declarations", {}).get("reused"))
    outcomes = []
    for row, receipt, note in zip(plan["rows"], result, notes, strict=True):
        if receipt:
            check(receipt["status"] == "VALID" and receipt["proof_roots"] == row["roots"],
                  "incomplete VC")
        outcomes.append("VALID" if receipt else note["reason"])
    print(plan["target"], cell, outcomes.count("VALID"), "/", len(outcomes), wall, flush=True)
    return {"cell": cell, "wall": wall, "units": units, "outcomes": outcomes}


def run(plan, work, order):
    case, records = work
    manifest = case["vc"]
    raw = ad.frozen_bytes(manifest["files"]["goal"], plan["goal_sha256"])
    # Prime checked dependencies only. No branch, declaration projection
    # or goal proof is present in the starting object store.
    warm, env = OrderedDict(), {}
    program = "\nRequire " + " ".join(_GROUND_MODULES) + ".\n"
    with coq_objects.entry_dependency_cache(), patch.object(coq_objects, "_checked_objects", warm):
        start = monotonic()
        ad._compile_original(manifest, case.get("auto_guard_recheck"), raw, program,
                             start + plan["limit_ms"] / 1000, compiler_evidence=env)
        elapsed = round(monotonic() - start, 6)
        trials = [trial(cell, plan, case, records, warm, env["sha256"]) for cell in ORDERS[order]]
    backend = {f.name: sha(f) for f in Path(ad.__file__).parent.iterdir() if f.suffix in (".py", ".v")}
    return {"warmup": elapsed, "compiler_sha256": env["sha256"], "backend_sha256": digest(backend),
            "dependencies": env["proof_dependencies"], "trials": trials}


def summary(data):
    plan, runs, order = data["plan"], data["runs"], data["order"]
    check(data["schema"] == SCHEMA and digest([plan, order, runs]) == data["sha256"], "evidence")
    check(len(runs) == plan["counts"]["shared_groups"] > 0, "missing group")
    totals = []
    for group, run_data in zip(plan["groups"], runs, strict=True):
        rows = group["rows"]
        check(len({r["index"] for r in rows}) == len(rows) and group["shared"]
              and any(r["before"] == "UNKNOWN" for r in rows), "candidate")
        for cell, trial_data in zip(ORDERS[order], run_data["trials"], strict=True):
            seen, outcomes = [], trial_data["outcomes"]
            wall = trial_data["wall"]
            check(cell == trial_data["cell"] and math.isfinite(wall) and wall > 0
                  and len(outcomes) == len(rows)
                  and all(re.fullmatch(r"\w+", o) for o in outcomes), "trial")
            for unit in trial_data["units"]:
                ids, done = unit["positions"], unit["checked"]
                seen.extend(ids)
                roots = list(dict.fromkeys(r for i in ids for r in rows[i]["roots"]))
                check(roots == unit["roots"] and done == [r for r in roots if r in done]
                      and 0 <= unit["wall"] <= wall
                      and all(re.fullmatch("[0-9a-f]{64}", h) for h in unit["programs"])
                      and (not done or (unit["programs"] and "assumptions" in unit
                                        and unit["dependency_cache_hit"]))
                      and (cell[0] == "1" or not unit["injections"])
                      and (cell[1] == "1" or not unit["witnesses"]), "root set or switches")
                for i in ids:
                    check((outcomes[i] == "VALID") == (set(rows[i]["roots"]) <= set(done)), "VC")
            check(sorted(seen) == list(range(len(rows))), "coverage")
            totals.append({"target": group["target"], "group": group["group"], "cell": cell,
                           "valid": outcomes.count("VALID"), "vcs": len(rows), "wall": wall})
    return totals


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path)
    parser.add_argument("--order", choices=ORDERS, default="forward")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--select", action="store_true")
    for action in ("run", "verify", "audit"):
        mode.add_argument("--" + action, type=Path)
    a = parser.parse_args()
    if not a.audit:
        if not a.source:
            parser.error("supply --source ARCHIVE_FINAL")
        plan, work = select(a.source.resolve())
    if a.select:
        print(json.dumps(plan, indent=2))
        return
    if a.run:
        check(work and not a.run.exists(), "need eligible groups and fresh output")
        runs = [run(g, w, a.order) for g, w in zip(plan["groups"], work, strict=True)]
        data = {"schema": SCHEMA, "plan": plan, "runs": runs, "order": a.order,
                "sha256": digest([plan, a.order, runs])}
        data["summary"] = summary(data)
        with a.run.open("x") as out:
            json.dump(data, out, indent=2)
            out.write("\n")
    else:
        data = read(a.audit or a.verify)
        check(a.audit or data["plan"] == plan, "changed selection")
        check(summary(data) == data["summary"], "totals")
    print(json.dumps(data["summary"], indent=2))


if __name__ == "__main__":
    main()
