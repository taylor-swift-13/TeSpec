"""Paired one-second searches on archived proof-only roots, independent of later runs.

Run with --source ARCHIVE --run EVIDENCE. --verify also reconstructs the
programs and gates from ARCHIVE. --audit checks the public population,
receipts and counts offline. No replay changes an input verdict.
"""
import argparse
import csv
import json
import re
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from itertools import groupby
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from spectest import auto_decide as ad, auto_original_arm
from spectest.auto_fibers import eligible
from spectest.auto_imported_facts import imported_tactics
from spectest.auto_root_witnesses import root_bodies
from spectest.coq_objects import entry_dependency_cache
from tools.benchmark import declaration_footprint, interval_replay, next_study, word_replay
from tools.benchmark.effect_study import check, digest, read, sha, unique

DEMAND = ROOT / "paper/evidence/indices-demand.csv"
ORDER = ("old", "new", "new", "old")
RULES = {
    "pure": {"old": "unshelve pure_tail", "new": "compact_entail"},
    "aligned": {"old": "unshelve close_aligned", "new": "unshelve aligned_guards fiber_fact"},
}


def reference():
    fingerprint = sha(next_study.INDICES)
    panel, prior, _ = next_study.published(fingerprint)
    index = declaration_footprint.cohort(prior)
    calls = interval_replay.proof_only(panel, prior, index)
    with DEMAND.open(newline="") as f:
        demand = unique(csv.DictReader(f), next_study.pair.key)
    check(calls.keys() == demand.keys(), "proof-only calls")
    for key, keys in calls.items():
        row = demand[key]
        check(set(row["arms"].split()) == {k[3] for k in keys} and len(keys) == int(row["queries"])
              and sum(len(index[k]["roots"].split()) for k in keys) == int(row["roots"]), "demand")
    inventory = sorted((k, r["kind"], r["roots"].split(), r["original_goal_sha256"],
                        r["before_identity"]) for k, r in index.items())
    header = dict(schema="tespec-fiber-replay/v1", reference_sha256=fingerprint,
                  demand_sha256=sha(DEMAND), inventory_sha256=digest(inventory),
                  seconds_per_root=1, workers=1, order=list(ORDER), rules=RULES, calls=len(calls))
    return panel, header, {k: index[k] for k in set().union(*calls.values())}


def gates(body, imported):
    return (["pure"] if eligible(body) else []) + (
        ["aligned"] if "Ltac aligned_guards " in imported and "EX " in body and "Znth " in body else [])


def selected(group):
    return [r for q in group["queries"] for r in q["roots"] if r["gates"] and q["context"]]


def program(roots, contexts, condition):
    # Isolate VC-specific lemma suggestions in sibling modules. A transparent
    # alias lets the single final Print Assumptions pass audit the same terms.
    parts, start = [], 0
    for scope, batch in groupby(roots, lambda root: root["imports_sha256"]):
        parts.extend((f"Module Scope{start}.\n", contexts[scope], "\n"))
        aliases = []
        for i, root in enumerate(batch, start):
            name = root["name"]
            choices = " | ".join(f"solve [{RULES[gate][condition]}]" for gate in root["gates"])
            parts.append(f"Lemma checked_{i} : {name}.\nProof. unfold {name}. "
                         f"timeout 1 (first [{choices}]). Qed.\n")
            aliases.append(f"Definition checked_{i} := Scope{start}.checked_{i}.\n")
        parts.extend((f"End Scope{start}.\n", *aliases))
        start += len(aliases)
    return ad._audited_program(ad._TACTICS, parts, len(roots))


def select(folder):
    panel, header, pending = reference()
    plan, jobs = word_replay.select(folder, panel=panel,
                                   trigger=lambda c, raw, record: record["vc"]["proof_roots"])
    check(plan["inventory"] == header["inventory_sha256"], "archive inventory")
    groups, work = {}, {}
    for batch, (case, records) in zip(plan["groups"], jobs, strict=True):
        key = tuple(batch["key"])
        raw = Path(case["vc"]["files"]["goal"]).read_bytes()
        check(sha256(raw).hexdigest() == batch["goal"], "archived goal")
        for row, record in zip(batch["rows"], records, strict=True):
            k = (*key, row["index"])
            if k not in pending:
                continue
            original = pending.pop(k)
            check(row["open"] and original["before_identity"] == row["identity"], "query")
            group = groups.setdefault(key, dict(key=list(key), goal_sha256=batch["goal"],
                                               manifest_sha256=batch["manifest"], queries=[]))
            other, _, contexts = work.setdefault(key, (case, record, {}))
            check(other == case, "different proof contexts")
            imported = imported_tactics(case["vc"], raw, record["vc"])
            names = row["roots"]
            bodies = root_bodies(raw, names)
            check(bodies.keys() == set(names), "root extraction")
            scope = word_replay.checksum(imported)
            contexts[scope] = imported
            roots = [dict(name=n, gates=gates(bodies[n], imported), imports_sha256=scope) for n in names]
            group["queries"].append(dict(index=k[-1], identity=row["identity"],
                                         context="Ltac compact_entail " in imported, roots=roots))
    check(not pending, "missing proof-only queries")
    for key, group in groups.items():
        group["queries"].sort(key=lambda q: q["index"])
        roots = selected(group)
        names = [r["name"] for r in roots]
        if roots:
            group["programs"] = {c: word_replay.checksum(ad._batch_program(
                program(roots, work[key][2], c), names)) for c in set(ORDER)}
    return dict(header, groups=[groups[k] for k in sorted(groups)]), work


def attempt(group, work, i):
    case, record, contexts = work
    roots = selected(group)
    names = [r["name"] for r in roots]
    condition = ORDER[i]
    merged = dict(record, vc=dict(record["vc"], proof_roots=names))
    start = time.monotonic()
    proof = ad.check_original_decision(case, merged, start + 60 + 2 * len(names),
                                       lambda _: program(roots, contexts, condition), batch=True)
    check(proof["certificate"] == "KERNEL_CHECKED" and proof["batch_roots"] == names
          and proof["manifest_sha256"] == group["manifest_sha256"]
          and proof["goal_sha256"] == group["goal_sha256"]
          and proof["proof_program_sha256"] == group["programs"][condition], "kernel receipt")
    receipt = dict(condition=condition, checked=proof["proof_roots"], assumptions=proof["assumptions"],
                   compiler_sha256=proof["compiler"]["sha256"], program_sha256=proof["proof_program_sha256"],
                   seconds=round(time.monotonic() - start, 4))
    return dict(receipt, binding=digest([group, i, receipt]))


def run(plan, work):
    receipts = []
    # Limit even the source-only runtime import builds to one Coq process.
    def one_worker(max_workers):
        return ThreadPoolExecutor(max_workers=1)

    with entry_dependency_cache(), patch.object(auto_original_arm, "ThreadPoolExecutor", one_worker):
        for group in plan["groups"]:
            if not selected(group):
                continue
            trials = []
            receipts.append(dict(key=group["key"], trials=trials))
            for i, condition in enumerate(ORDER):
                result = attempt(group, work[tuple(group["key"])], i)
                trials.append(result)
                print(group["key"], condition, len(result["checked"]), result["seconds"], flush=True)
    return dict(plan=plan, receipts=receipts)


def audit_plan(plan):
    _, header, pending = reference()
    check(plan == dict(header, groups=plan["groups"]), "population or policy")
    arms = sorted({k[:4] for k in pending})
    for key, group in zip(arms, plan["groups"], strict=True):
        check(list(key) == group["key"] and re.fullmatch("[0-9a-f]{64}", group["manifest_sha256"]),
              "archive arm")
        queries = sorted(k for k in pending if k[:4] == key)
        for k, query in zip(queries, group["queries"], strict=True):
            original = pending[k]
            roots = query["roots"]
            check(query["index"] == k[-1] and query["identity"] == original["before_identity"]
                  and group["goal_sha256"] == original["original_goal_sha256"]
                  and [r["name"] for r in roots] == original["roots"].split(), "archived VC")
            check(isinstance(query["context"], bool) and len({r["imports_sha256"] for r in roots}) == 1
                  and re.fullmatch("[0-9a-f]{64}", roots[0]["imports_sha256"])
                  and all(r["gates"] in ([], ["pure"], ["aligned"], ["pure", "aligned"]) for r in roots),
                  "root gates")
        names = [r["name"] for q in group["queries"] for r in q["roots"]]
        check(ad._valid_roots(names), "ambiguous original roots")
        programs = group.get("programs", {})
        if selected(group):
            check(programs.keys() == set(ORDER)
                  and programs["old"] != programs["new"]
                  and all(re.fullmatch("[0-9a-f]{64}", h) for h in programs.values()), "programs")
        else:
            check(not programs, "unexpected trial")


def contrast(outcomes):
    """Each row is a root or a whole VC in old/new, new/old trial order."""
    a, b, c, d = [{i for i, row in enumerate(outcomes) if row[j]} for j in range(4)]

    def counts(old, new):
        return dict(old=len(old), new=len(new), both=len(old & new),
                    old_only=len(old - new), new_only=len(new - old))

    return dict(forward=counts(a, b), reverse=counts(d, c), intersection=counts(a & d, b & c),
                changed=dict(old=len(a ^ d), new=len(b ^ c)),
                strict_gain=len((b & c) - (a | d)), strict_loss=len((a & d) - (b | c)))


def summary(data):
    groups = data["plan"]["groups"]
    trials = unique(data["receipts"], lambda r: tuple(r["key"]))
    compilers, shapes, gains = set(), Counter(), Counter()
    seconds = [0.] * len(ORDER)
    roots, vcs, missing = [], [], []
    total_vcs = incomplete = 0
    for group in groups:
        names = [r["name"] for r in selected(group)]
        proofs = [set() for _ in ORDER]
        if names:
            check(tuple(group["key"]) in trials, "missing trial arm")
            runs = trials.pop(tuple(group["key"]))["trials"]
            for i, (condition, run) in enumerate(zip(ORDER, runs, strict=True)):
                payload = {k: v for k, v in run.items() if k != "binding"}
                check(run["binding"] == digest([group, i, payload]) and run["condition"] == condition
                      and run["program_sha256"] == group["programs"][condition], "trial binding")
                compilers.add(run["compiler_sha256"])
                proofs[i].update(run["checked"])
                check(run["checked"] == [n for n in names if n in proofs[i]]
                      and run["assumptions"] == sorted(set(run["assumptions"]) & set(ad._ASSUMPTIONS.values()))
                      and 0 < run["seconds"] < float("inf"), "checked roots or assumptions")
                seconds[i] += run["seconds"]
        for query in group["queries"]:
            total_vcs += 1
            needed = {r["name"] for r in query["roots"]}
            for root in query["roots"]:
                gate = "+".join(root["gates"]) or "outside"
                shapes[gate] += 1
                if root["gates"]:
                    if not query["context"]:
                        missing.append([*group["key"], query["index"], root["name"]])
                    row = [root["name"] in p for p in proofs]
                    roots.append(row)
                    if row == [False, True, True, False]:
                        gains[gate] += 1
            if any(r["gates"] for r in query["roots"]):
                incomplete += not needed.issubset(names)
                # A root outside the gate, or lacking its context, cannot be
                # supplied by another trial or by a sibling of this VC.
                vcs.append([needed <= p for p in proofs])
    check(not trials and len(compilers) == 1 and re.fullmatch("[0-9a-f]{64}", compilers.pop()),
          "trial arms or compiler")
    return dict(queries=total_vcs, roots=sum(shapes.values()), gates=shapes, strict_gains_by_gate=gains,
                selected_roots=len(roots), no_context=len(missing), missing_context=missing,
                attempted_roots=len(roots) - len(missing),
                selected_queries=len(vcs), incompletely_offered_queries=incomplete,
                per_root=contrast(roots), whole_vc=contrast(vcs),
                batch_seconds_in_order=[round(t, 4) for t in seconds])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence", type=Path)
    parser.add_argument("--source", type=Path)
    modes = parser.add_mutually_exclusive_group(required=True)
    for name in ("run", "verify", "audit"):
        modes.add_argument("--" + name, action="store_true")
    args = parser.parse_args()
    if not args.audit:
        if not args.source:
            parser.error("supply --source")
        plan, work = select(args.source.resolve())
    if args.run:
        check(not args.evidence.exists(), "use fresh output")
        data = run(plan, work)
        data["plan_sha256"] = digest(plan)
        data["summary"] = summary(data)
    else:
        data = read(args.evidence)
        if args.verify:
            check(data["plan"] == plan, "changed programs, selection or source")
    audit_plan(data["plan"])
    check(data["plan_sha256"] == digest(data["plan"]) and data["summary"] == summary(data),
          "changed plan or summary")
    if args.run:
        args.evidence.write_text(json.dumps(data, sort_keys=True, separators=(",", ":")) + "\n")
    print(json.dumps(data["summary"], indent=2))


if __name__ == "__main__":
    main()
