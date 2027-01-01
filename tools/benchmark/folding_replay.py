"""Replay spatial projections of prior proof-only roots, without changing a VC or call verdict.

Select every root with both shape changes on every arm of the fixed resources
panel. --plan and --verify reconstruct the selection from the earlier archive.
--audit checks counts, membership and receipt consistency from published files.
Only --run invokes the compiler. --run --resume continues a prefix of complete
arms from EVIDENCE.partial. A CHECKED receipt concerns only the projection.
"""
import argparse
import csv
import json
import re
import sys
import time
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from spectest.auto_post_views import checked_sizes
from spectest.certificates import goal_interface
from tools.benchmark import declaration_footprint, interval_replay, next_study, proof_demand, word_replay
from tools.benchmark.effect_study import check, digest, read, sha, unique

SCHEMA = "tespec-folding-replay/v1"
SHAPES = ROOT / "paper/evidence/resources-shapes.csv"
SHAPE_FIELDS = ("roots", "comparable", "fewer_cells", "more_arrays", "both")
HASH = re.compile("[0-9a-f]{64}")


def reference():
    """Recover the full submitted inventory and the open proof-only arms."""
    fingerprint = sha(next_study.RESOURCES)
    panel, prior, _ = next_study.published(fingerprint)
    index = declaration_footprint.cohort(prior)
    calls = interval_replay.proof_only(panel, prior, index)
    inventory = sorted((k, r["kind"], r["roots"].split(), r["original_goal_sha256"],
                        r["before_identity"]) for k, r in index.items())
    arms = defaultdict(list)
    for key in sorted(set().union(*calls.values())):
        for name in index[key]["roots"].split():
            arms[key[:4]].append(dict(index=key[-1], name=name))
    with SHAPES.open(newline="") as f:
        shapes = unique(csv.DictReader(f), lambda r: (*next_study.pair.key(r), r["arm"]))
    check(arms.keys() == shapes.keys(), "shape cohort")
    groups = {}
    for key, roots in arms.items():
        counts = {k: int(shapes[key][k]) for k in SHAPE_FIELDS}
        goals = {index[(*key, r["index"])]["original_goal_sha256"] for r in roots}
        check(len(goals) == 1 and counts["roots"] == len(roots) == len({r["name"] for r in roots}),
              "ambiguous original roots")
        groups[key] = dict(key=list(key), goal_sha256=goals.pop(), counts=counts, roots=roots)
    header = dict(reference_sha256=fingerprint, shapes_sha256=sha(SHAPES), inventory_sha256=digest(inventory),
                  runner_sha256=sha(Path(__file__)), proof_only=len(calls), arms=len(groups),
                  roots=sum(len(g["roots"]) for g in groups.values()))
    return panel, header, groups


def targets(raw, group):
    """Recompute all shape columns, including arms with no positive match."""
    check(sha256(raw).hexdigest() == group["goal_sha256"], "original module")
    names = [r["name"] for r in group["roots"]]
    bodies = proof_demand.root_bodies(raw, names)
    interface = dict(goal_interface(raw.decode()))
    check(set(names) == bodies.keys() and all(interface.get("proof_of_" + n) == n for n in names),
          "original declarations")
    counts, selected = Counter(), []
    for row in group["roots"]:
        shape = proof_demand.root_shape(bodies[row["name"]])
        fewer, more = shape or (False, False)
        counts.update(roots=1, comparable=int(shape is not None), fewer_cells=int(fewer),
                      more_arrays=int(more), both=int(fewer and more))
        if fewer and more:
            selected.append(row)
    check(dict(counts) == group["counts"], "shape census")
    return selected


def select(folder):
    panel, header, groups = reference()
    # Authenticate every submitted query before coalescing proof batches by arm.
    plan, jobs = word_replay.select(folder, panel=panel,
                                    trigger=lambda case, raw, record: record["vc"]["proof_roots"])
    check(plan["inventory"] == header["inventory_sha256"], "submitted queries")
    cases = {}
    for batch, (case, _) in zip(plan["groups"], jobs, strict=True):
        key = tuple(batch["key"])
        if key in groups:
            check(cases.setdefault(key, case) == case, "different proof contexts")
    check(cases.keys() == groups.keys(), "missing proof-only arm")
    selected, work = [], []
    for key, group in groups.items():
        case = cases[key]
        vc = case["vc"]
        manifest = Path(vc["manifest"])
        frozen = read(manifest)
        check(all(frozen.get(k) == vc.get(k) for k in (
            "files", "immutable_sha256", "target_layout", "qcip_root", "coq_dependencies",
            "generated_coq_dependencies", "runtime_dependencies", "opaque_imports")), "frozen manifest")
        raw = Path(vc["files"]["goal"]).read_bytes()
        rows = targets(raw, group)
        if rows:
            names = [r["name"] for r in rows]
            script, _ = program(names, checked_sizes(case))
            selected.append(dict(group, roots=rows, manifest_sha256=sha(manifest),
                                 program_sha256=sha256(script.encode()).hexdigest()))
            work.append((case, raw, names))
    return dict(header, groups=selected), work


# Compute the target type inside Rocq. A field keeps an erased guard available
# for witness search but is convertible to its spatial argument. In particular
# it does not add the guard to the context. No rewrite descends into a resource.
PROJECTION = r"""
Definition tespec_fields (hint tail : Assertion) := tail.
Polymorphic Definition tespec_all (A : Type) (body : A -> Prop) := forall x, body x.
Ltac only_fields q :=
 lazymatch q with
 | naive_C_Rules.coq_prop _ => idtac
 | naive_C_Rules.andp ?l ?r => only_fields l; only_fields r
 end.
Ltac project_post q :=
 lazymatch q with
 | @naive_C_Rules.exp ?T ?body =>
   refine (@naive_C_Rules.exp T _);
   let x := fresh in intro x; let next := eval cbv beta in (body x) in project_post next
 | naive_C_Rules.andp ?l ?r =>
   tryif only_fields l then (refine (tespec_fields l _); project_post r)
   else tryif only_fields r then (refine (tespec_fields r _); project_post l)
   else (refine (naive_C_Rules.andp _ _); [project_post l | project_post r])
 | naive_C_Rules.orp ?l ?r =>
   refine (naive_C_Rules.orp _ _); [project_post l | project_post r]
 | _ => exact q
 end.
Ltac project_root t :=
 lazymatch t with
 | ?l \/ ?r => refine (or _ _); [project_root l | project_root r]
 | forall x : ?A, @?body x =>
   refine (@tespec_all A _);
   let y := fresh in intro y; let next := eval cbv beta in (body y) in project_root next
 | naive_C_Rules.derivable1 ?src ?dst =>
   refine (naive_C_Rules.derivable1 src _); project_post dst
 end.
"""
PROVE_SPATIAL = r"""
Ltac prove_spatial :=
 lazymatch goal with
 | |- _ \/ _ => first [solve [right; prove_spatial] | left; prove_spatial]
 | |- forall _, _ => intro; prove_spatial
 | |- _ |-- _ =>
   normalize_context; open_witnesses; repeat read_shape;
   lazymatch goal with |- ?src |-- ?post =>
     let target := eval cbv delta [tespec_fields] beta in post in
     let H := fresh in assert (H : src |-- target) by pack_segments;
     repeat assignment_bind; exact H
   end
 end.
"""


def prelude(sizes):
    from spectest import auto_bound_entry as entry, auto_decide as ad, auto_imported_facts as facts
    from spectest.auto_assignment import ASSIGNMENT
    from spectest.auto_cell_permutation import CELL_PERMUTATION
    from spectest.auto_exit import SUPPORT
    from spectest.auto_observed import observed_tactics
    from spectest.auto_post_views import size_checks
    from spectest.auto_segments import tactics

    def tactic(program, name):
        start = program.index("Ltac " + name + " :=")
        return program[start:program.index("\nLtac ", start + 1)] + "\n"

    stores = entry._store_symbols()
    return (SUPPORT + ad._TACTICS + size_checks(sizes) + entry._matcher()
            + entry._RESOURCES.replace("STORES", stores) + CELL_PERMUTATION
            + tactic(observed_tactics([], {}, None, stores), "forget_contents")
            + tactic(facts._TACTICS, "open_witnesses") + tactics()
            + PROJECTION
            + tactic(ASSIGNMENT, "assignment_bind").replace("lazymatch q with",
                "lazymatch q with | tespec_fields ?a ?b => first [infer b | infer a]")
            + PROVE_SPATIAL)


def program(names, sizes):
    from spectest import auto_decide as ad

    check(ad._valid_roots(names), "invalid projection roots")
    roots = [f"projected_{i}" for i in range(len(names))]
    facts = "".join(f"pose proof {identity}. " for identity, _, _ in sizes.values())
    definitions, proofs = [], []
    for i, (root, name) in enumerate(zip(roots, names, strict=True)):
        definitions.append(f"Definition {root} : Prop := ltac:(let p := eval unfold {name} in {name} "
                           "in project_root p).\n")
        proofs.append(f"Lemma checked_{i} : {root}.\nProof. unfold {root}. "
                      f"cbv delta [tespec_all] beta. {facts}solve [timeout 4 (unshelve prove_spatial)]. Qed.\n")
    script = ad._audited_program(prelude(sizes) + "".join(definitions), proofs, len(roots), extra_names=sizes)
    return ad._batch_program(script, roots), roots


def prove_group(case, raw: bytes, names: list[str]) -> list[dict]:
    """Return one CHECKED or OPEN projection receipt per root, in input order."""
    from spectest import auto_decide as ad
    from spectest.auto_original_arm import _compile_original
    from spectest.coq_objects import entry_dependency_cache

    sizes = checked_sizes(case)
    script, roots = program(names, sizes)
    compiler = {}
    goal = sha256(raw).hexdigest()
    check(goal == case["vc"]["immutable_sha256"]["goal"], "different goal module")
    with entry_dependency_cache():
        log = _compile_original(case["vc"], case.get("auto_guard_recheck"), raw, script,
                                time.monotonic() + 60 + 5 * len(roots), compiler_evidence=compiler)
    checked = ad._batch_roots(log, roots)
    # Each checked_i is a proof of projected_i or tt : unit. Check its own
    # Print Assumptions block and resolved identities under the Auto policy.
    audits = declaration_footprint.inspect(log, roots, sizes)
    program_hash = sha256(script.encode()).hexdigest()
    answers = []
    for r in roots:
        audit = audits[r]
        answer = dict(status="OPEN", program_sha256=program_hash, goal_sha256=goal,
                      compiler_sha256=compiler["sha256"], assumptions=audit.get("identities", []))
        if audit["status"] != "allowed":
            answer["reason"] = audit["status"]
        elif r in checked:
            answer["status"] = "CHECKED"
        else:
            answer["reason"] = "search_open"
        answers.append(answer)
    return answers


def audit_plan(plan):
    _, header, groups = reference()
    check(plan == dict(header, groups=plan["groups"]), "prior study or replay protocol")
    expected = [g for g in groups.values() if g["counts"]["both"]]
    check(expected and len(plan["groups"]) == len(expected), "selected arms")
    for group, old in zip(plan["groups"], expected, strict=True):
        rows = group["roots"]
        manifest = group["manifest_sha256"]
        script = group["program_sha256"]
        check(HASH.fullmatch(manifest) and HASH.fullmatch(script)
              and group == dict(old, roots=rows, manifest_sha256=manifest, program_sha256=script)
              and len(rows) == old["counts"]["both"] and rows == [r for r in old["roots"] if r in rows],
              "foreign, missing or duplicate root")


def receipt(group, row, answer):
    required = {"status", "program_sha256", "goal_sha256", "compiler_sha256", "assumptions"}
    check(required <= answer.keys() <= required | {"reason"} and answer["status"] in ("CHECKED", "OPEN")
          and answer["goal_sha256"] == group["goal_sha256"]
          and answer["program_sha256"] == group["program_sha256"]
          and all(HASH.fullmatch(v) for k, v in answer.items() if k.endswith("_sha256")), "projection receipt")
    names = answer["assumptions"]
    check(isinstance(names, list) and names == sorted(set(names))
          and all(re.fullmatch(r"[\w'.]+", n) for n in names)
          and (("reason" not in answer) if answer["status"] == "CHECKED" else
               answer.get("reason") in {"search_open", "outside_policy", "audit_rejected"}), "nonportable receipt")
    return dict(**row, answer=answer, binding_sha256=digest([group, row, answer]))


def summary(data, *, partial=False):
    """Verify an ordered sequence of complete arms, never lift it to VC validity."""
    groups, reports = data["plan"]["groups"], data["reports"]
    check(data["schema"] == SCHEMA and data.keys() == {"schema", "plan", "reports", "summary"}
          and len(reports) <= len(groups) and (partial or len(reports) == len(groups)), "incomplete replay")
    compilers = set()
    totals, by_arm, by_suite = Counter(), defaultdict(Counter), defaultdict(Counter)
    for group, report in zip(groups[:len(reports)], reports, strict=True):
        programs = set()
        for row, rec in zip(group["roots"], report, strict=True):
            answer = rec["answer"]
            check(rec == receipt(group, row, answer), "misbound projection")
            compilers.add(answer["compiler_sha256"])
            programs.add(answer["program_sha256"])
            for counts in (totals, by_arm[group["key"][3]], by_suite[group["key"][0]]):
                counts[answer["status"]] += 1
        check(len(programs) == 1 and len(compilers) == 1, "mixed scripts or compilers")
    return dict(calls=len({tuple(g["key"][:3]) for g in groups}), arms=len(groups),
                roots=sum(len(g["roots"]) for g in groups), completed_arms=len(reports),
                projections=totals, by_arm=by_arm, by_suite=by_suite)


def run(path, plan, work, *, resume=False):
    checkpoint = path.with_name(path.name + ".partial")
    check(not path.exists() and resume == checkpoint.exists(), "use fresh output or --resume")
    check(len(work) == len(plan["groups"]), "missing arm jobs")
    data = dict(schema=SCHEMA, plan=plan, reports=[], summary={})
    if resume:
        data = read(checkpoint)
        check(data["plan"] == plan and data["summary"] == summary(data, partial=True), "stale checkpoint")
    for i in range(len(data["reports"]), len(work)):
        group = plan["groups"][i]
        case, raw, names = work[i]
        check(names == [r["name"] for r in group["roots"]] and sha256(raw).hexdigest() == group["goal_sha256"]
              and sha(Path(case["vc"]["manifest"])) == group["manifest_sha256"],
              "different arm")
        answers = prove_group(case, raw, names)
        data["reports"].append([receipt(group, r, a) for r, a in zip(group["roots"], answers, strict=True)])
        data["summary"] = summary(data, partial=True)
        temp = checkpoint.with_name(checkpoint.name + ".tmp")
        temp.write_text(json.dumps(data, separators=(",", ":")) + "\n")
        temp.replace(checkpoint)
    check(data["summary"] == summary(data), "incomplete checkpoint")
    checkpoint.replace(path)
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence", type=Path)
    parser.add_argument("--source", type=Path, help="fixed resources study final directory")
    modes = parser.add_mutually_exclusive_group(required=True)
    for name in ("plan", "run", "verify", "audit"):
        modes.add_argument("--" + name, action="store_true")
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    if args.resume and not args.run:
        parser.error("--resume requires --run")
    if not args.audit:
        if not args.source:
            parser.error("supply --source")
        plan, work = select(args.source.resolve())
        if args.plan:
            print(json.dumps(plan, indent=2))
            return
    if args.run:
        data = run(args.evidence, plan, work, resume=args.resume)
    else:
        data = read(args.evidence)
        if args.verify:
            check(data["plan"] == plan, "changed selection or inputs")
        audit_plan(data["plan"])
    check(data["summary"] == summary(data), "changed projection totals")
    print(json.dumps(data["summary"], indent=2))


if __name__ == "__main__":
    main()
