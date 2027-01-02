"""Compare the two guard search entry points on the preceding proof-only calls.

Generate the production searches for every unresolved group, then retain
exactly the roots receiving segment_assignment with guard_closed or a new
propose alternative. The control omits these two calls, retaining compact_entail
on roots where the treatment substitutes guarded_initial. Both variants keep
all declarations, witness extraction, shared rewrites, ordinary alternatives
and one second of Ltac search per root. Package-only routes cannot call the
segment guard. Never combine partial answers across trials or change a verdict.

Only --run starts Rocq. --plan inventories the source, --verify regenerates
programs and eligibility, --audit checks public membership and receipts.
The reference names the earlier population in all four modes. Choosing
recovery keeps the same on/off comparison as the original fibers study.

--ranges instead ablates the calls to assign_indexed and rel_slice. Keep
their declarations, the other transition rules, lemma ranking and the same
fallbacks. Include every root of a VC if one receives assign_indexed or
receives transition_search on a proposition containing sublist. Eligibility
depends on the emitted search, never on whether the tactic succeeds.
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
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from spectest import auto_decide as ad, auto_guard_views as guards, auto_original_arm, auto_segment_guards
from spectest.auto_bound_entry import bound_post_program
from spectest.auto_imported_facts import imported_tactics
from spectest.auto_post_views import checked_sizes
from spectest.auto_root_witnesses import root_bodies
from spectest.coq_objects import entry_dependency_cache
from tools.benchmark import declaration_footprint, fiber_replay as fiber, interval_replay, next_study, word_replay
from tools.benchmark.effect_study import check, digest, read, sha, unique

REFERENCES = {"fibers": next_study.FIBERS, "recovery": next_study.RECOVERY,
              "interfaces": next_study.INTERFACES}
ORDER = fiber.ORDER
HASH = re.compile(r"[0-9a-f]{64}")
RULES = {"old": "omit guard_closed and propose", "new": "production"}
CLOSED = "solve [guard_closed] | "
RANGES = {"old": "replace calls to assign_indexed and rel_slice with fail", "new": "production"}
INDEX_CALL = "unshelve assign_indexed"
SLICE_CALL = "solve [rel_slice]"


def reference(series="fibers"):
    source = REFERENCES[series]
    ledger = source.with_name(f"{series}-demand.csv")
    fingerprint = sha(source)
    panel, prior, _ = next_study.published(fingerprint)
    index = declaration_footprint.cohort(prior)
    calls = interval_replay.proof_only(panel, prior, index)
    with ledger.open(newline="") as f:
        demand = unique(csv.DictReader(f), next_study.pair.key)
    check(calls.keys() == demand.keys(), "proof-only calls")
    for key, keys in calls.items():
        row = demand[key]
        check(len(keys) == int(row["queries"]) and set(row["arms"].split()) == {k[3] for k in keys}
              and sum(len(index[k]["roots"].split()) for k in keys) == int(row["roots"]), "demand")
    inventory = sorted((k, r["kind"], r["roots"].split(), r["original_goal_sha256"],
                        r["before_identity"]) for k, r in index.items())
    header = dict(schema="tespec-guard-replay/v1", reference_sha256=fingerprint,
                  demand_sha256=sha(ledger), inventory_sha256=digest(inventory),
                  seconds_per_root=1, workers=1, order=list(ORDER), rules=RULES, calls=len(calls))
    return panel, header, {k: index[k] for k in set().union(*calls.values())}


def build(condition, builder):
    """The same time cap includes all fallbacks, even in a one-root group."""
    with patch.object(ad, "_root_seconds", return_value=1):
        if condition == "new":
            return builder()
        check(condition == "old", "condition")
        original = auto_segment_guards.segment_guards
        with patch.object(guards, "propose", lambda search, body, imported: search), patch.object(
            auto_segment_guards, "segment_guards", lambda states, *, closed: original(states, closed=False)
        ):
            return builder()


def parts(program, names):
    prelude, marker, _ = program.partition("Lemma checked_0 :")
    matches = re.findall(r"(?m)^Lemma checked_(\d+) : (\S+)\.\nProof\. (.+)\. Qed\.\n", program)
    check(marker and [(i, n) for i, n, _ in matches] == list(zip(map(str, range(len(names))), names))
          and all("timeout 1 (" in text for _, _, text in matches), "root order or deadline")
    return prelude, {n: text for _, n, text in matches}


def gates(body, imported, old, new):
    """Record offers, including candidates that lack the declaration context."""
    offers, missing = [], []
    if "unshelve segment_assignment" in new:
        (offers if "Ltac guard_closed " in imported else missing).append("closed")
    if old != new:
        check(guards.propose("fallback", body, imported) != "fallback", "unexpected root change")
        offers.append("proposal")
    elif guards.propose("fallback", body, "Ltac guarded_safety Ltac guarded_exit ") != "fallback":
        check("Ltac guarded_safety " not in imported or "Ltac guarded_exit " not in imported,
              "missing production proposal")
        missing.append("proposal")
    return dict(gates=offers, missing=missing, packaged="constr:(tespec_package_" in new)


def range_arms(program, names):
    """Edit just the two invocations in a single production script."""
    shared, proofs = parts(program, names)
    control = shared.replace(SLICE_CALL, "solve [fail]")
    old = {n: p.replace(INDEX_CALL, "fail") for n, p in proofs.items()}
    check(control.count("rel_slice") == shared.count("Ltac rel_slice :=") == shared.count(SLICE_CALL)
          and shared.count("assign_indexed") == shared.count("Ltac assign_indexed :=")
          and all("assign_indexed" not in p and "rel_slice" not in p for p in old.values()),
          "unexpected range call")
    return {"old": (control, old), "new": (shared, proofs)}


def range_roots(names, bodies, shared, proofs):
    result = []
    for n in names:
        text, offers = proofs[n], []
        if INDEX_CALL in text:
            check("Ltac assign_indexed :=" in shared, "missing index tactic")
            offers.append("indexed")
        if "unshelve transition_search" in text and re.search(r"\bsublist\b", bodies[n]):
            check(SLICE_CALL in shared, "missing suffix tactic")
            offers.append("suffix")
        result.append(dict(name=n, gates=offers, missing=[], packaged="constr:(tespec_package_" in text))
    if any(r["gates"] for r in result):
        for r in result:
            if not r["gates"]:
                r["gates"] = ["companion"]
    return result


def scripts(group, case, rows, *, ranges=False):
    """Generate once per treatment, sharing the complete unresolved import scope."""
    raw = Path(case["vc"]["files"]["goal"]).read_bytes()
    check(sha256(raw).hexdigest() == group["goal_sha256"], "original goal")
    names = [n for _, r in rows for n in r["vc"]["proof_roots"]]
    check(ad._valid_roots(names), "original roots")
    bodies = root_bodies(raw, names)
    check(bodies.keys() == set(names), "root extraction")
    vc = dict(rows[0][1]["vc"], proof_roots=names)
    for field in ("path", "goal"):
        vc[field] = "\n".join(r["vc"].get(field, "") for _, r in rows)
    imported = imported_tactics(case["vc"], raw, vc)
    guided = vc["kind"] in ("return", "partial_solve")
    post = ad._use_post_views(case, raw, is_return=guided)
    sizes = checked_sizes(case) if post else {}
    group.update(imports_sha256=word_replay.checksum(imported), layout=sorted(v[0] for v in sizes.values()))

    def builder():
        if not post:
            return ad._proof_program(names, structural=b"Import naive_C_Rules." in raw,
                                     raw=raw, imported=imported, batch_seconds=len(names) + 1)
        instance = case.get("instance") or {}
        exit_seen = ad._exit_hints(instance)
        return bound_post_program(
            names, instance.get("final_memory" if exit_seen else "initial_memory") or [],
            case.get("bindings", {}), sizes, imported=imported, raw=raw, entry=case.get("entry_match"),
            returned=instance.get("return_value") if exit_seen else None, check_return=vc["kind"] == "return",
            guided=guided, batch_seconds=len(names) + 1,
        )

    if ranges:
        staged = range_arms(build("new", builder), names)
    else:
        staged = {c: parts(build(c, builder), names) for c in RULES}
    (before, old), (after, new) = staged.values()
    if not ranges:
        check(before == after.replace(CLOSED, "") and CLOSED not in before, "uncontrolled context change")
    for row, _ in rows:
        if ranges:
            roots = range_roots(row["roots"], bodies, after, new)
        else:
            roots = [dict(name=n, **gates(bodies[n], imported, old[n], new[n])) for n in row["roots"]]
        group["queries"].append(dict(index=row["index"], identity=row["identity"], context=True, roots=roots))
    keep = [r["name"] for r in fiber.selected(group)]
    programs = {}
    if keep:
        for c, (prefix, proofs) in staged.items():
            lemmas = [f"Lemma checked_{i} : {n}.\nProof. {proofs[n]}. Qed.\n" for i, n in enumerate(keep)]
            script = ad._audited_program(prefix, lemmas, len(keep), extra_names=sizes)
            programs[c] = ad._batch_program(script, keep)
        if ranges:
            check(programs["old"] == programs["new"].replace(SLICE_CALL, "solve [fail]").replace(
                INDEX_CALL, "fail"), "uncontrolled range replay difference")
        group["programs"] = {c: word_replay.checksum(p) for c, p in programs.items()}
    return case, raw, sizes, programs


def select(folder, series="fibers", *, ranges=False):
    panel, header, pending = reference(series)
    if ranges:
        header.update(rules=RANGES)
    plan, jobs = word_replay.select(folder, panel=panel,
                                   trigger=lambda case, raw, record: record["vc"]["proof_roots"])
    check(plan["inventory"] == header["inventory_sha256"], "archive inventory")
    groups, work = [], {}
    for batch, (case, records) in zip(plan["groups"], jobs, strict=True):
        key = tuple(batch["key"])
        rows = []
        for row, record in zip(batch["rows"], records, strict=True):
            original = pending.pop((*key, row["index"]), None)
            if original:
                check(row["open"] and row["identity"] == original["before_identity"], "query")
                rows.append((row, record))
        if rows:
            group = dict(key=[*key, *batch["group"]], goal_sha256=batch["goal"],
                         manifest_sha256=batch["manifest"], queries=[])
            groups.append(group)
            work[tuple(group["key"])] = scripts(group, case, rows, ranges=ranges)
    check(not pending, "missing proof-only queries")
    plan = dict(header, groups=sorted(groups, key=lambda g: g["key"]))
    audit_plan(plan, series, ranges=ranges)
    return plan, work


def audit_plan(plan, series="fibers", *, ranges=False):
    _, header, pending = reference(series)
    if ranges:
        header.update(rules=RANGES)
    groups = plan["groups"]
    check(plan == dict(header, groups=groups) and groups == sorted(groups, key=lambda g: g["key"]),
          "population or policy")
    unique(groups, lambda g: tuple(g["key"]))
    for g in groups:
        *arm, mode, kind = g["key"]
        check(mode in ("exact", "frame") and g["queries"] and HASH.fullmatch(g["manifest_sha256"])
              and HASH.fullmatch(g["imports_sha256"]), "group")
        check(g["queries"] == sorted(g["queries"], key=lambda q: q["index"]), "query order")
        check(g["layout"] == sorted(set(g["layout"])) and all(
            re.fullmatch(r"TeSpecLayout_[0-9a-f]{24}\.[a-zA-Z_]\w*", x) for x in g["layout"]), "layout")
        for q in g["queries"]:
            row = pending.pop((*arm, q["index"]), None)
            check(row and row["kind"] == kind and q["context"] is True
                  and q["identity"] == row["before_identity"] and g["goal_sha256"] == row["original_goal_sha256"]
                  and [r["name"] for r in q["roots"]] == row["roots"].split(), "archived query")
            if ranges:
                offers = [r["gates"] for r in q["roots"]]
                direct = (["indexed"], ["suffix"], ["indexed", "suffix"])
                check(all(r["missing"] == [] and isinstance(r["packaged"], bool) for r in q["roots"])
                      and (all(o == [] for o in offers) or any(o in direct for o in offers)
                           and all(o in direct or o == ["companion"] for o in offers)),
                      "range gates or incomplete VC")
                continue
            for r in q["roots"]:
                check(isinstance(r["packaged"], bool)
                      and all(r[k] in ([], ["closed"], ["proposal"], ["closed", "proposal"])
                              for k in ("gates", "missing"))
                      and not set(r["missing"]).intersection(r["gates"])
                      and not (r["packaged"] and "closed" in r["gates"]), "root gates")
        programs = g.get("programs", {})
        check(ad._valid_roots([r["name"] for q in g["queries"] for r in q["roots"]]), "ambiguous roots")
        if fiber.selected(g):
            check(programs.keys() == RULES.keys() and len(set(programs.values())) == 2
                  and all(HASH.fullmatch(p) for p in programs.values()), "programs")
        else:
            check(not programs, "extra trial")
    check(not pending, "missing proof-only query")


def attempt(group, work, i):
    case, raw, sizes, programs = work
    names = [r["name"] for r in fiber.selected(group)]
    condition, compiler = ORDER[i], {}
    script = programs[condition]
    check(sha(Path(case["vc"]["manifest"])) == group["manifest_sha256"]
          and word_replay.checksum(script) == group["programs"][condition], "changed module or script")
    start = time.monotonic()
    log = ad._compile_original(case["vc"], case.get("auto_guard_recheck"), raw, script,
                               start + 60 + 2 * len(names), compiler_evidence=compiler)
    checked = ad._batch_roots(log, names)
    assumptions = set(ad._verified_assumptions(log, len(names), sizes=sizes))
    layout = assumptions.intersection(group["layout"])
    receipt = dict(condition=condition, checked=checked, assumptions=sorted(assumptions - layout),
                   used_layout=sorted(layout), compiler_sha256=compiler["sha256"],
                   program_sha256=group["programs"][condition], seconds=round(time.monotonic() - start, 4))
    return dict(receipt, binding=digest([group, i, receipt]))


def run(plan, work):
    results = []
    with entry_dependency_cache(), patch.object(
        auto_original_arm, "ThreadPoolExecutor", lambda max_workers: ThreadPoolExecutor(max_workers=1)
    ):
        for group in plan["groups"]:
            if not fiber.selected(group):
                continue
            trials = []
            for i, condition in enumerate(ORDER):
                receipt = attempt(group, work[tuple(group["key"])], i)
                trials.append(receipt)
                print(group["key"], condition, len(receipt["checked"]), receipt["seconds"], flush=True)
            results.append(dict(key=group["key"], trials=trials))
    return dict(plan=plan, receipts=results)


def population(plan):
    groups = plan["groups"]
    all_roots = [r for g in groups for q in g["queries"] for r in q["roots"]]
    return dict(batches=sum(bool(fiber.selected(g)) for g in groups),
                arms=len({tuple(g["key"][:4]) for g in groups if fiber.selected(g)}),
                inventory_roots=len(all_roots),
                inventory_queries=sum(len(g["queries"]) for g in groups),
                offered=Counter(x for r in all_roots for x in r["gates"]),
                missing_declarations=Counter(x for r in all_roots for x in r["missing"]),
                packaged=sum(r["packaged"] for r in all_roots))


def summary(data):
    result = fiber.summary(data)
    groups = {tuple(g["key"]): g for g in data["plan"]["groups"]}
    missing = [[*g["key"], q["index"], r["name"], r["missing"]] for g in groups.values()
               for q in g["queries"] for r in q["roots"] if r["missing"]]
    result.update(missing_context=missing, no_context=len(missing))
    for r in data["receipts"]:
        for t in r["trials"]:
            layout = set(groups[tuple(r["key"])]["layout"])
            check(t["used_layout"] == sorted(set(t["used_layout"]) & layout), "layout assumptions")
    return dict(result, **population(data["plan"]))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("evidence", nargs="?", type=Path)
    p.add_argument("--source", type=Path)
    p.add_argument("--reference", choices=REFERENCES, default="fibers",
                   help="published run and matching demand ledger (default: fibers)")
    p.add_argument("--ranges", action="store_true", help="ablate indexed resources and suffix transitions")
    mode = p.add_mutually_exclusive_group(required=True)
    for name in ("plan", "run", "audit", "verify"):
        mode.add_argument("--" + name, action="store_true")
    args = p.parse_args()
    if not args.audit:
        if not args.source:
            p.error("supply --source")
        plan, work = select(args.source.resolve(), args.reference, ranges=args.ranges)
        if args.plan:
            stats = population(plan)
            if args.ranges:
                stats.update(selected_queries=sum(any(r["gates"] for r in q["roots"])
                                                  for g in plan["groups"] for q in g["queries"]),
                             selected_roots=sum(len(fiber.selected(g)) for g in plan["groups"]))
            print(json.dumps(stats, indent=2))
            return
    if not args.evidence:
        p.error("supply evidence path")
    if args.run:
        check(not args.evidence.exists(), "use fresh output")
        data = run(plan, work)
        data.update(plan_sha256=digest(plan), summary=summary(data))
        args.evidence.write_text(json.dumps(data, sort_keys=True, separators=(",", ":")) + "\n")
    else:
        data = read(args.evidence)
        if args.verify:
            check(data["plan"] == plan, "changed selection or scripts")
        audit_plan(data["plan"], args.reference, ranges=args.ranges)
        check(data["plan_sha256"] == digest(data["plan"]) and data["summary"] == summary(data), "changed evidence")
    print(json.dumps(data["summary"], indent=2))


if __name__ == "__main__":
    main()
