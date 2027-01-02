"""Isolate reuse of a proved continuation across original QCP roots.

Use the earlier folding selection, irrespective of its proof results. Generate
the production packages, then check each original proposition only through
proj1 of its package. Both conditions build the packages and permit seeding.
The control replaces only the import of previous proj2 proofs by idtac.
Each arm runs control/reuse and reuse/control in fresh processes. Only --run
invokes Rocq. --verify rebuilds the cohort and scripts from the archive.
--audit checks portable receipts. No result changes an invocation verdict.
"""
import argparse
import json
import math
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from spectest import auto_decide as ad, auto_segments
from spectest.auto_bound_entry import bound_post_program
from spectest.auto_imported_facts import imported_tactics
from spectest.auto_post_views import checked_sizes
from spectest.auto_root_witnesses import root_bodies
from tools.benchmark import declaration_footprint, folding_replay as folding, word_replay as replay
from tools.benchmark.effect_study import check, digest, read

SCHEMA = "tespec-package-replay/v1"
FOLDING = ROOT / "paper/evidence/folding-replay.json"
TREATMENTS = {"before": "control", "after": "reuse"}
IMPORT = "pose proof (proj2 k)"


def isolate(program, packages, uses, sizes):
    """Keep all package proofs. Neither script can try a second proof of a root."""
    prefix, marker, searches = program.partition("Lemma checked_0 :")
    check(marker and packages and prefix.count(packages) == 1 and len(uses) >= 2
          and "transition_seed" in packages and all(step in searches and
              step == f"let k := constr:(tespec_package_{i}) in exact (proj1 k)"
              for i, step in enumerate(uses.values()))
          and prefix.count(IMPORT) == packages.count(IMPORT) > 0, "missing or ambiguous package")
    lemmas = [f"Lemma checked_{i} : {name}.\nProof. {step}. Qed.\n"
              for i, (name, step) in enumerate(uses.items())]
    script = ad._audited_program(prefix, lemmas, len(uses), extra_names=sizes)
    reuse = ad._batch_program(script, list(uses))
    return dict(control=reuse.replace(IMPORT, "idtac"), reuse=reuse)


def scripts(group, case, raw, names):
    sizes = checked_sizes(case)
    facts = "".join(f"pose proof {identity}. " for identity, _, _ in sizes.values())
    bodies = root_bodies(raw, names)
    segments = {n for n in names if auto_segments.eligible(bodies[n])}
    packages, uses = auto_segments.packages(names, bodies, segments, "", facts)
    # The experiment isolates packages. A later endpoint may consume
    # projections to justify its postcondition without publishing a new one.
    active = auto_segments.package_roots(names, bodies, segments)
    uses = {key: uses[key] for key in active if key in uses}
    if not uses:
        return None
    # word_replay authenticated these path and goal strings against the
    # submitted query records. Preserve their order and include each VC once.
    rows = [case["vc_results"][i] for i in dict.fromkeys(r["index"] for r in group["roots"])]
    kinds = {r["kind"] for r in rows}
    check(len(kinds) == 1, "mixed VC kinds")
    kind = rows[0]["kind"]
    vc = {k: "\n".join(r[k] for r in rows) for k in ("path", "goal")}
    imported = imported_tactics(case["vc"], raw, dict(rows[0], **vc, proof_roots=names))
    instance = case.get("instance") or {}
    use_exit = ad._exit_hints(instance)
    program = bound_post_program(
        names, instance.get("final_memory" if use_exit else "initial_memory") or [],
        case.get("bindings", {}), sizes, imported=imported, raw=raw, entry=case.get("entry_match"),
        returned=instance.get("return_value") if use_exit else None, check_return=kind == "return",
        guided=kind in ("return", "partial_solve"), batch_seconds=replay.LIMIT // 1000 - 1,
    )
    return list(uses), isolate(program, packages, uses, sizes)


def cohort(plan):
    # Folding produces a different comparison script on a new prover. Those
    # scripts are never run here. Pin every selection field and original goal,
    # then hash both newly generated package scripts independently.
    return dict(plan, groups=[{k: v for k, v in group.items() if k != "program_sha256"}
                              for group in plan["groups"]])


def select(folder):
    reconstructed, jobs = folding.select(folder)
    prior = read(FOLDING)["plan"]
    check(cohort(reconstructed) == cohort(prior), "different spatial cohort")
    plan = dict(reference=digest(prior), eligible=[], groups=[])
    work = []
    for group, (case, raw, names) in zip(prior["groups"], jobs, strict=True):
        result = scripts(group, case, raw, names)
        plan["eligible"].append(result[0] if result else [])
        if result is None:
            continue
        names, programs = result
        selected = dict(key=group["key"], roots=[r for r in group["roots"] if r["name"] in names],
                        goal=group["goal_sha256"], imports=programs["reuse"].count(IMPORT),
                        programs={k: replay.checksum(v) for k, v in programs.items()})
        check([r["name"] for r in selected["roots"]] == names, "package order")
        plan["groups"].append(selected)
        work.append((case, (raw, names, programs)))
    audit_plan(plan)
    return plan, work


def audit_plan(plan):
    prior = read(FOLDING)["plan"]
    folding.audit_plan(prior)
    check(plan["reference"] == digest(prior) and plan["groups"], "earlier spatial cohort")
    keep = [(old, names) for old, names in zip(prior["groups"], plan["eligible"], strict=True) if names]
    for (old, names), g in zip(keep, plan["groups"], strict=True):
        check(g["key"] == old["key"] and len(names) >= 2 and names == [r["name"] for r in g["roots"]]
              and g["roots"] == [r for r in old["roots"] if r["name"] in names]
              and g["goal"] == old["goal_sha256"] and g["imports"] > 0
              and g["programs"].keys() == set(TREATMENTS.values())
              and len(set(g["programs"].values())) == 2
              and all(folding.HASH.fullmatch(h) for h in g["programs"].values()), "package selection")


def attempt(case, job, treatment):
    raw, names, programs = job
    script, compiler = programs[treatment], {}
    sizes = checked_sizes(case)
    goal = folding.sha256(raw).hexdigest()
    check(goal == case["vc"]["immutable_sha256"]["goal"], "different original module")
    start = time.monotonic()
    log = ad._compile_original(case["vc"], case.get("auto_guard_recheck"), raw, script,
                               start + 60 + 5 * len(names), compiler_evidence=compiler)
    checked = set(ad._batch_roots(log, names))
    audits = declaration_footprint.inspect(log, names, sizes)
    answers = []
    for n in names:
        a = audits[n]
        status = "checked" if n in checked else "open"
        answers.append(dict(name=n, status=status if a["status"] == "allowed" else a["status"],
                            assumptions=a.get("identities", [])))
    return dict(treatment=treatment, seconds=time.monotonic() - start, compiler=compiler["sha256"],
                program=replay.checksum(script), goal=goal, answers=answers)


def summary(data):
    check(data["schema"] == SCHEMA, "protocol")
    plan = data["plan"]
    audit_plan(plan)
    totals = [dict(treatment=TREATMENTS[k], seconds=0, outcomes=Counter()) for k in replay.ORDER]
    patterns, compilers = Counter(), set()
    for g, trials in zip(plan["groups"], data["trials"], strict=True):
        for total, run in zip(totals, trials, strict=True):
            compilers.add(run["compiler"])
            check(len(compilers) == 1 and folding.HASH.fullmatch(run["compiler"])
                  and run["treatment"] == total["treatment"] and run["goal"] == g["goal"]
                  and run["program"] == g["programs"][run["treatment"]]
                  and math.isfinite(run["seconds"]) and run["seconds"] > 0, "changed trial")
            total["seconds"] += run["seconds"]
            for r, a in zip(g["roots"], run["answers"], strict=True):
                check(r["name"] == a["name"] and a["status"] in ("checked", "open", "outside_policy", "audit_rejected")
                      and a["assumptions"] == sorted(set(a["assumptions"])), "original proof receipt")
                total["outcomes"][a["status"]] += 1
        for row in zip(*(run["answers"] for run in trials), strict=True):
            patterns["".join("1" if r["status"] == "checked" else "0" for r in row)] += 1
    return dict(arms=len(plan["groups"]), roots=sum(patterns.values()), runs=totals,
                checked_in_run_order=patterns)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("evidence", type=Path)
    p.add_argument("--source", type=Path, help="earlier resources study final directory")
    modes = p.add_mutually_exclusive_group(required=True)
    for mode in ("plan", "run", "verify", "audit"):
        modes.add_argument("--" + mode, action="store_true")
    args = p.parse_args()
    if not args.audit:
        if not args.source:
            p.error("supply --source")
        plan, work = select(args.source.resolve())
        if args.plan:
            print(json.dumps(plan, indent=2))
            return
    if args.run:
        check(not args.evidence.exists(), "use fresh output")
        data = replay.replay(plan, work, schema=SCHEMA, worker=attempt, tactics=TREATMENTS, summarize=summary)
        with args.evidence.open("x") as f:
            json.dump(data, f, separators=(",", ":"))
            f.write("\n")
    else:
        data = read(args.evidence)
        if args.verify:
            check(data["plan"] == plan, "changed selection or scripts")
    check(data["summary"] == summary(data), "changed package totals")
    print(json.dumps(data["summary"], indent=2))


if __name__ == "__main__":
    main()
