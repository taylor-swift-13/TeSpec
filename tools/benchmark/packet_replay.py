"""Recheck pending original VCs in a fresh process per invocation, arm and treatment.

--source ARCHIVE/final --dry-run authenticates the selection without compiling.
--run compares one deadline per proof group with the same allowance split
across the packets chosen by Auto. --funded adds a separate replay of resume
using the arm balance just before its first retry. Every treatment restores
all obligations then open, including later successes. --audit checks the
public commitments and costs. Add --source to recheck the original receipts.
No result of this proof-only control contributes to a functional verdict.
"""

import argparse
import csv
import json
import multiprocessing
import sys
import time
from collections import Counter
from functools import cache
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from spectest import auto_decide as ad
from spectest.auto_vc import path_record
from spectest.coq_objects import entry_dependency_cache
from spectest.proof_credits import ProofCredits
from spectest.resource_relation import Residuals, retry_groups
from tools.benchmark import credit_study as credit, diagnostic_retry as retry
from tools.benchmark import frontier_links as links, paired_requests as requests
from tools.benchmark.effect_study import check, digest, read, sha, unique

SCHEMA = "tespec-packet-replay/v2"
FILES = [credit.EVIDENCE / ("signatures" + suffix) for suffix in (
    ".json", "-resumed-c-main.csv", "-frontier.csv", "-control.json", "-retry.json", "-guarded.json"
)]


def restore(branch, case, subject):
    """Bind all declarations to their native owners, including already proved neighbours."""
    original = links.original(case, branch)
    raw, deps, _, owners, prelude, _ = requests.context(case, Path(branch["report"]).parent, cache(sha))
    check(raw == original["data"] and owners == original["owners"], "native interface")
    queue = Residuals(case, subject["limit_ms"])
    records, pending, recovered = [], [], []
    for i in sorted(original["items"]):
        header, result = links.identity(original, i)
        query = result["input"]
        if "recovered_with_credit_ms" in result:
            proof = links.kernel(original, i, result)
            first = result["first_proof"]
            recovered.append(dict(index=i, query=query, first=first["reason"],
                                  decision=header["decision_sha256"], program=proof["program_sha256"],
                                  batch=result.get("batch_roots", result["proof_roots"]),
                                  budget_ms=result["recovered_with_credit_ms"]))
            result = dict(status="UNKNOWN", reason=result.get("prior_reason"), vc_index=i,
                          original_decision=dict(proof=first))
        elif result.get("original_decision"):
            result["original_decision"]["proof"].pop("credit_attempt", None)
        if result.get("original_decision") or result["reason"] == "original_decide_kernel_checked":
            result = queue.defer(query, result)
        records.append((i, query, result))
        if header["status"] == "UNKNOWN":
            pending.append(dict(index=i, identity=digest([original["context"], query]),
                                goal=header["goal_sha256"], roots=" ".join(query["vc"]["proof_roots"]),
                                kind=query["vc"]["kind"]))
    check(pending == subject["goals"] and queue.interrupted(records), "unbound pending group")
    # The tactic receives native obligations and the observed state. Discard
    # downstream decisions, including the results of the historical retry.
    queue.case = dict(case, vc_results=original["native"])
    queue.case.pop("auto_route", None)
    first_checked = sum(d.get("certificate") == "KERNEL_CHECKED" and d["status"] == "VALID"
                        for _, _, d in records)
    return queue, dict(manifest=original["manifest"], prelude=prelude, dependencies=deps,
                       scope=digest([q for q, _ in queue.pending]), executor=sha(Path(case["stdout"])),
                       key=subject["key"], recovered=recovered, first_checked=first_checked)


def rewind(subject, context, anchors, ledger):
    """Rebuild the first retry frontier in native order, dropping every later charge."""
    uid = subject["key"][2]
    events = ledger["events"]
    before = [e for e in events if e["phase"] != "retry"]
    subject["prefix"] = before
    subject["balance_ms"] = before[-1]["balance_ms"]
    subject["driver_order"] = [e["id"] for e in before if e["phase"] == "positive"].index(uid)
    prior = next((e for e in events if e["phase"] == "retry" and e["id"] == uid), None)
    known = unique(subject["goals"], lambda g: g["index"])
    check(anchors.keys() == known.keys() and all(
        a["manifest_sha256"] == context["manifest"] and a["goal_sha256"] == known[i]["goal"]
        and [r["name"] for r in a["roots"]] == known[i]["roots"].split()
        for i, a in anchors.items()), "different manifest or roots")
    (ctx,) = {a["context_sha256"] for a in anchors.values()}
    (goal,) = {a["goal_sha256"] for a in anchors.values()}
    for item in context["recovered"]:
        i, query = item["index"], item["query"]
        vc = query["vc"]
        requests.hashes(item["decision"], item["program"])
        check(prior and 0 < item["budget_ms"] == prior["per_group_ms"]
              and type(i) is int and i >= 0 and i not in known and vc["status"] == "UNKNOWN"
              and item["first"] in {"timeout", "group_budget_exhausted_before_start", "batch_open_root"}
              and query == path_record(query["layout"], vc)
              and ad._valid_roots(vc["proof_roots"]) and ad._valid_roots(item["batch"])
              and set(vc["proof_roots"]) <= set(item["batch"]), "invalid historical recovery")
        known[i] = dict(index=i, identity=digest([ctx, query]), goal=goal,
                        roots=" ".join(vc["proof_roots"]), kind=vc["kind"])
    roots = {r for g in known.values() for r in g["roots"].split()}
    check(all(set(item["batch"]) <= roots for item in context["recovered"]), "missing batch member")
    subject["goals"] = [known[i] for i in sorted(known)]
    subject["price"] = [len(partition(subject, "whole", 0)), len(roots)]
    if prior:
        check(subject["price"][0] == prior["groups"], "changed group count")


def selection(source=None, contexts=None):
    """Select calls by the published diagnostic, then rewind all three treatments."""
    baseline, panel, frontier, control, *proofs = FILES
    delta = read(baseline)
    links_data = read(control)
    archive_info = links_data["archive"]
    check(archive_info["old_manifest_sha256"] == delta["run"]["manifest_sha256"]
          and archive_info["old_panel_sha256"] == sha(panel)
          and archive_info["old_frontier_sha256"] == sha(frontier), "missing control provenance")
    anchors = {}
    for link in links_data["links"]:
        before = link["before"]
        anchors.setdefault((*links.KEY(link), link["arm"]), {})[before["index"]] = before
    saved = unique(contexts or [], lambda c: tuple(c["key"]))
    with frontier.open() as stream:
        rows = list(csv.DictReader(stream))
    args = argparse.Namespace(source=source, panel=panel, frontier=frontier)
    strata = list(map(read, proofs))
    retry.combined(args, rows, *strata)
    if source:
        check(sha(source / "manifest.json") == delta["run"]["manifest_sha256"]
              and retry.next_study.release(source) == delta["versions"][1], "archive lineage")
        archive = links.Run(source, panel=links.csv_rows(panel))
    open_vcs = {}
    for field, side in (("current_only", "before"), ("previous_open", "after")):
        for item in delta[field]:
            if side == "before" or item["result"] == "UNKNOWN":
                open_vcs[retry.next_study.vc_key(item)] = item[side + "_identity"]
    changes = unique(delta["changes"], links.KEY)
    subjects, jobs, expected = [], {}, set()
    for guarded, data in zip((False, True), strata, strict=True):
        args.guarded = guarded
        plan = data["plan"]
        if source:
            check(retry.plan(args, rows)[1] == plan, "changed capture, guards or queries")
        for row in sorted(plan["selected"], key=links.KEY):
            key = links.KEY(row)
            if source:
                _, branches = archive.load(key)
            for arm in sorted({g["arm"] for g in row["goals"]}):
                ledger = delta["accounts"][retry.replay.job(key)][arm]
                limit = ledger["limit_ms"]
                credit.account(ledger, {e["id"] for e in ledger["events"]}, limit)
                goals = [{k: g[k] for k in ("index", "identity", "goal", "roots", "kind")}
                         for g in row["goals"] if g["arm"] == arm]
                check(all(open_vcs[(*key, arm, g["index"])] == g["identity"] for g in goals),
                      "different published query")
                subject = dict(key=[*key, arm], guarded=guarded, goals=goals, limit_ms=limit)
                k = (*key, arm)
                subjects.append(subject)
                if source:
                    branch, case = branches[arm]
                    check(credit.verify_branch(branch) == ledger, "changed proof account")
                    queue, context = jobs[k] = restore(branch, case, subject)
                else:
                    check(k in saved, "missing retry context")
                    context = saved.pop(k)
                rewind(subject, context, anchors[k], ledger)
                if key in changes:
                    check(context["first_checked"] + len(context["recovered"])
                          == changes[key]["result"][arm + "_kernel_vcs"], "missing historical success")
                if source:
                    check([d["vc_index"] for _, d in queue.pending if d["status"] == "UNKNOWN"]
                          == [g["index"] for g in subject["goals"]], "different first-pass cohort")
                expected.update((*key[:2], e["id"], arm) for e in ledger["events"] if e["phase"] == "retry")
    subjects.sort(key=lambda s: (s["key"][:2], s["key"][3], s["price"], s["driver_order"]))
    keys = [tuple(s["key"]) for s in subjects]
    check(not saved and expected <= set(keys) and len(keys) == len(set(keys)), "incomplete arm schedule")
    return subjects, [jobs[k] for k in keys] if source else []


def partition(subject, mode, balance):
    """Positions refer to whole VCs. Integer remainders stay within their own group."""
    limit = subject["limit_ms"]
    records = [path_record(None, dict(kind=g["kind"], proof_roots=g["roots"].split()))
               for g in subject["goals"]]
    parts = retry_groups(records, 0 if mode == "whole" else balance, limit)
    share = min(limit, max(0, balance) // sum(map(len, parts)))
    packets = []
    for group in parts:
        base, remainder = divmod(limit, len(group))
        for i, ids in enumerate(group):
            ms = base + int(i < remainder)
            if mode == "funded":
                ms = share if share >= 1000 else 0
            packets.append(dict(positions=ids, ms=ms))
    return packets


def certificate(queue, query, proof, context):
    """Check the generated original slots and environment after the kernel call."""
    queue._check(query, proof, "VALID")
    program, compiler = proof["proof_program"], proof["compiler"]
    names = proof.get("batch_roots", proof["proof_roots"])
    declaration = compiler.get("declarations", {})
    slots = links.slots(program, names, "batch_roots" in proof, declaration.get("module"))
    check(proof["reason"] == "original_decide_kernel_checked"
          and proof["decision_backend"] == "auto-decide" and proof["supported"] is True
          and proof["manifest_sha256"] == context["manifest"]
          and compiler["qcp_prelude_object_sha256"] == context["prelude"]
          and compiler["sha256"] == sha(Path(compiler["path"]))
          and "abstract_context" not in compiler
          and ad._valid_roots(names) and set(proof["proof_roots"]) <= slots.keys()
          and sha256(program.encode()).hexdigest() == proof["proof_program_sha256"],
          "foreign compiler or proof")
    return dict(certificate=proof["certificate"], program=proof["proof_program_sha256"],
                compiler=compiler["sha256"], audit=digest([names, proof["proof_roots"],
                proof["goal_sha256"], proof["assumptions"], declaration]))


def attempt(job, mode, packets, balance):
    """A spawned worker owns a cold dependency cache for exactly one trial."""
    queue, context = job
    gaps = [(r, d) for r, d in queue.pending if d["status"] == "UNKNOWN"]
    scope = [q for q, _ in queue.pending]
    proofs, notes = [None] * len(gaps), [{} for _ in gaps]
    with entry_dependency_cache(), ad.last_attempt():
        start = time.monotonic_ns()
        if mode == "funded":
            credits = ProofCredits(queue.timeout_ms)
            credits.balance_ms = balance
            groups = retry_groups([r for r, _ in gaps], balance, queue.timeout_ms)
            check([ids for parts in groups for ids in parts] == [p["positions"] for p in packets],
                  "changed packet order")
            queue.resume(credits, len(groups))
            event, = credits.events
            check(event["partitions"] == list(map(len, groups))
                  and all(p["ms"] == event["per_group_ms"] for p in packets), "reservation")
            for i, (_, decision) in enumerate(gaps):
                if decision["status"] == "VALID":
                    proofs[i] = decision
                else:
                    notes[i] = decision["original_decision"]["proof"].get("credit_attempt", {})
        else:
            for packet in packets:
                ids = packet["positions"]
                batch = ad.prove_original_batch(queue.case, [gaps[i][0] for i in ids], packet["ms"],
                                                declarations=scope, diagnostics=[notes[i] for i in ids])
                for i, proof in zip(ids, batch, strict=True):
                    proofs[i] = proof
        elapsed = (time.monotonic_ns() - start + 999999) // 1000000
    receipts = [certificate(queue, r, p, context) if p else dict(stop=n.get("reason", "unfunded"))
                for (r, _), p, n in zip(gaps, proofs, notes, strict=True)]
    return dict(elapsed_ms=elapsed, charged_ms=event["cost_ms"] if mode == "funded" else 0,
                receipts=receipts)


def trials(subjects, contexts, options, *, jobs=None, archived=None):
    unique(subjects, lambda s: tuple(s["key"]))
    check(set(options) == {"funded", "once"} and all(type(v) is bool for v in options.values()),
          "unknown trial configuration")
    modes = ["whole", "split"] + (["funded"] if options["funded"] else [])
    stored = iter(archived or [])
    rows, totals, compilers = [], {}, set()
    for order in range(1 if options["once"] else 2):
        accounts = {}
        group = {m: Counter() for m in modes}
        for pos, (subject, context) in enumerate(zip(subjects, contexts, strict=True)):
            check(context["key"] == subject["key"], "foreign invocation")
            requests.hashes(*(context[k] for k in ("executor", "prelude", "manifest", "scope", "dependencies")))
            suite, task, uid, arm = subject["key"]
            account = suite, task, arm
            for mode in modes[::-1] if order else modes:
                balance = subject["balance_ms"]
                if mode == "funded":
                    events = accounts.setdefault(account, list(subject["prefix"]))
                    balance = events[-1]["balance_ms"]
                packets = partition(subject, mode, balance)
                stamp = dict(order=order, arm=pos, mode=mode, packets=packets)
                if jobs is not None:
                    with multiprocessing.get_context("spawn").Pool(1) as pool:
                        value = pool.apply(attempt, (jobs[pos], mode, packets, balance))
                    row = dict(**stamp, **value, binding=digest([subject, context, stamp, value]))
                else:
                    row = next(stored, {})
                    value = {k: row.get(k) for k in ("elapsed_ms", "charged_ms", "receipts")}
                    check(row == dict(**stamp, **value, binding=digest([subject, context, stamp, value])),
                          "trial binding")
                elapsed, charged = row["elapsed_ms"], row["charged_ms"]
                cap = sum(p["ms"] for p in packets)
                check(type(elapsed) is type(charged) is int and 0 <= charged <= elapsed
                      and bool(charged) == (mode == "funded" and cap > 0)
                      and (mode != "funded" or cap <= max(balance, 0)), "invalid charge")
                if mode == "funded":
                    plan = partition(subject, "whole", 0)
                    parts = [sum(p["positions"][0] in g["positions"] for p in packets) for g in plan]
                    events.append(dict(id=uid, phase="retry", cost_ms=charged, balance_ms=balance - charged,
                                       groups=len(parts), partitions=parts, per_group_ms=packets[0]["ms"]))
                    credit.account(dict(events=events, limit_ms=subject["limit_ms"], balance_ms=balance - charged),
                                   {e["id"] for e in events}, subject["limit_ms"])
                previous = {item["index"] for item in context["recovered"]}
                solved, retained = 0, 0
                for receipt, goal in zip(row["receipts"], subject["goals"], strict=True):
                    if "stop" in receipt:
                        check(set(receipt) == {"stop"} and isinstance(receipt["stop"], str)
                              and receipt["stop"], "ambiguous result")
                    else:
                        check(cap and set(receipt) == {"program", "compiler", "audit", "certificate"}
                              and receipt["certificate"] == "KERNEL_CHECKED", "unbound result")
                        requests.hashes(receipt["program"], receipt["compiler"], receipt["audit"])
                        compilers.add(receipt["compiler"])
                        solved += 1
                        retained += int(goal["index"] in previous)
                group[mode].update(checked=solved, total=len(subject["goals"]),
                                   formerly_open_checked=solved - retained,
                                   formerly_checked=len(previous), retained=retained,
                                   complete=int(solved == len(subject["goals"])),
                                   cap_ms=cap, elapsed_ms=elapsed,
                                   charged_ms=charged)
                rows.append(row)
        totals[str(order)] = group
    check(not list(stored) and len(compilers) <= 1, "extra trial or changed compiler")
    return rows, totals


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("evidence", type=Path, nargs="?")
    p.add_argument("--source", type=Path)
    mode = p.add_mutually_exclusive_group(required=True)
    for name in ("run", "dry-run", "audit"):
        mode.add_argument("--" + name, action="store_true")
    p.add_argument("--once", action="store_true")
    p.add_argument("--funded", action="store_true")
    args = p.parse_args()
    if (not args.audit and not args.source) or (not args.dry_run and not args.evidence):
        p.error("use --source to select or run, supply evidence for --run or --audit")
    if args.run and args.evidence.exists():
        p.error("use a fresh output path")
    if args.audit:
        data = read(args.evidence)
    subjects, jobs = selection(args.source.resolve() if args.source else None,
                               data["contexts"] if args.audit and not args.source else None)
    lineage = {p.name: sha(p) for p in FILES}
    frontend = digest({p.name: sha(p) for p in (ROOT / "spectest").iterdir()
                       if retry.next_study.MODULE.fullmatch("spectest/" + p.name)})
    if args.dry_run:
        for subject in subjects:
            print(subject["key"], len(subject["goals"]), subject["balance_ms"],
                  partition(subject, "split", subject["balance_ms"]))
        return
    if args.run:
        options = dict(once=args.once, funded=args.funded)
        contexts = [ctx for _, ctx in jobs]
        results, summary = trials(subjects, contexts, options, jobs=jobs)
        data = dict(schema=SCHEMA, lineage=lineage, frontend=frontend, options=options, subjects=subjects,
                    contexts=contexts, results=results, summary=summary)
        with args.evidence.open("x") as stream:
            json.dump(data, stream, separators=(",", ":"), sort_keys=True)
            stream.write("\n")
    else:
        requests.hashes(data["frontend"])
        check(data["schema"] == SCHEMA and data["lineage"] == lineage
              and data["subjects"] == subjects and (not jobs or data["contexts"] == [ctx for _, ctx in jobs])
              and (not jobs or data["frontend"] == frontend),
              "changed replay lineage")
        _, summary = trials(subjects, data["contexts"], data["options"], archived=data["results"])
        check(data["summary"] == summary, "wrong totals")
    print(json.dumps(summary, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
