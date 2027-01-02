"""Compare a fresh fixed-budget study to both earlier runs, with no best-of merge.

The compact release stores only changed observations, not a second copy of
the fixed inputs. --audit recomputes the public comparison and accounts.
Supplying all three study directories additionally authenticates the original
C captures, VC identities, proof receipts, and first-pass funding sources.
"""

import argparse
import csv
import json
import sys
from collections import Counter, defaultdict
from functools import cache
from hashlib import sha256
from operator import itemgetter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from spectest.auto_decide import proof_group
from tools.benchmark import automation, paired_repeat as pair, paired_requests, vc_transitions as vc
from tools.benchmark.effect_study import check, digest, read, sha, unique
from tools.benchmark.paired_admissions import audit_job

EVIDENCE = ROOT / "paper/evidence"
REFERENCE = EVIDENCE / "trails-repeat.json"
COMPARISON = ROOT / "benchmark/comparison/trails/formaleval.csv"
SCHEMA = "tespec-proof-credits/v1"
ORDER = ("entry", "positive", "retry")


def account(ledger, names, limit):
    """Reconstruct authorizations in order without trusting running totals."""
    check(ledger["limit_ms"] == limit and type(limit) is int and limit > 0, "proof limit")
    used, first, balance, last = set(), {}, 0, -1
    totals = Counter(arms=1)
    for e in ledger["events"]:
        phase, name = e["phase"], e["id"]
        n, cost = e["groups"], e["cost_ms"]
        check(phase in ORDER and name in names and (name, phase) not in used
              and ORDER.index(phase) >= last, "invalid charge order")
        check(type(n) is int and n > 0 and type(cost) is int and cost >= 0, "cost")
        used.add((name, phase))
        last = ORDER.index(phase)
        totals[phase + "_ms"] += cost
        if phase == "retry":
            check(n <= first.get(name, 0), "unfunded group")
            parts = e.get("partitions", [1] * n)
            check(isinstance(parts, list) and len(parts) == n
                  and all(type(count) is int and count > 0 for count in parts),
                  "invalid proof subdivision")
            units = sum(parts)
            check(units == n or units * limit <= balance, "unfunded proof subdivision")
            q = min(limit, max(balance, 0) // units)
            q = q if q >= 1000 else 0
            check(e["per_group_ms"] == q and (q or not cost), "reservation")
            totals["launched" if q else "unfunded"] += 1
            totals["retry_overrun_ms"] += max(0, cost - q * units)
            if "partitions" in e:
                totals["retry_packets"] += units
            balance -= cost
        else:
            if phase == "entry":
                check(n == 1, "multiple entry allowances")
            cap = n * limit
            saved = e["saved_ms"]
            check(type(saved) is int and saved in {cap - cost, min(0, cap - cost)}, "wrong refund")
            if phase == "positive" and saved <= 0:
                first[name] = n
            totals["billed_groups"] += n
            totals["authorized_ms"] += cap
            totals["forfeited_ms"] += cap - cost - saved
            totals["first_overrun_ms"] += max(0, cost - cap)
            balance += saved
        check(balance == e["balance_ms"], "balance mismatch")
    check(balance == ledger["balance_ms"]
          and balance + totals["forfeited_ms"] + sum(totals[p + "_ms"] for p in ORDER)
          == totals["authorized_ms"], "nonconserving proof account")
    totals["balance_ms"] = balance
    totals["negative_arms"] = int(balance < 0)
    return totals


def verify_branch(branch):
    """Only a checked entry or a completely proved batch can earn a refund."""
    ledger = branch["proof_credits"]
    cases = unique(branch["results"], itemgetter("id"))
    account(ledger, cases, branch["vc_policy"]["rocq_timeout_ms"])
    for event in ledger["events"]:
        retry = event["phase"] == "retry"
        if (event["per_group_ms"] if retry else event["saved_ms"]) <= 0:
            continue
        case = cases[event["id"]]
        if event["phase"] == "entry":
            m = case["entry_match"]
            check(m["status"] == "MATCHED" and any(
                a.get("proof", {}).get("certificate") == "KERNEL_CHECKED"
                for a in m["attempts"]), "no checked entry")
            continue
        goal, _ = vc.context(branch["provenance"], case)
        manifest = sha(Path(case["vc"]["manifest"]))
        groups, interrupted = set(), False
        replay, open_groups, completed, progress = [], set(), set(), set()
        for item in case["auto_route"]["results"]:
            if not retry and item["reason"] != "original_decide_kernel_checked":
                continue
            path = Path(item["artifact"])
            proof = read(path)
            root = case["vc_results"][item["vc_index"]]
            query = proof["input"]
            check(sha(path) == item["sha256"] and item == root["auto_decision"]
                  and item["vc_index"] == proof["vc_index"]
                  and all(query["vc"][k] == root[k] for k in ("kind", "path", "goal", "proof_roots")),
                  "wrong original VC")
            first = proof.get("first_proof", proof.get("original_decision", {}).get("proof", {}))
            paid = proof.get("recovered_with_credit_ms", first.get("credit_attempt", {}).get("budget_ms"))
            if retry:
                if paid is None:
                    check(item["status"] == "VALID", "unattempted open goal")
                    if "partitions" not in event or item.get("reason") != "original_decide_kernel_checked":
                        continue
                    completed.add(proof_group(query))
                    if proof.get("recovered_with_slack_ms"):
                        progress.add(proof_group(query))
                else:
                    latest = first.get("slack_attempt", first)
                    stopped = latest.get("reason") in {"timeout", "group_budget_exhausted_before_start"}
                    check(paid == event["per_group_ms"] and
                          (stopped or latest.get("reason") == "batch_open_root"), "unjustified retry")
                    if latest is not first:
                        check("partitions" in event and first["reason"] == "batch_open_root"
                              and 0 < latest["budget_ms"] <= ledger["limit_ms"], "invalid slack")
                    if "partitions" in event:
                        check(not any(d.get("abstract_context") or d.get("outside") for d in (first, latest)),
                              "blocked receipt")
                    if not stopped:
                        open_groups.add(proof_group(query))
                    replay.append(query)
                    interrupted |= stopped
            else:
                check(paid is None, "retry used as donor")
            if not retry or paid is not None:
                groups.add(proof_group(query))
            if retry and "credit_attempt" in first:
                check(item["status"] == proof["status"] == "UNKNOWN", "unsuccessful attempt")
                continue
            check(vc.parent_status(case, root, item) == "VALID"
                  and proof["certificate"] == item["certificate"] == "KERNEL_CHECKED"
                  and proof["status"] == item["status"] == "VALID"
                  and proof["proof_roots"] == root["proof_roots"]
                  and proof["goal_sha256"] == goal and proof["manifest_sha256"] == manifest
                  and sha256(proof["proof_program"].encode()).hexdigest() == proof["proof_program_sha256"],
                  "unchecked proof")
        check(None not in groups and len(groups) == event["groups"], "positive group count")
        if retry and "partitions" in event:
            from spectest.resource_relation import retry_groups
            balance = event["balance_ms"] + event["cost_ms"]
            plan = retry_groups(replay, balance, ledger["limit_ms"])
            check([len(parts) for parts in plan] == event["partitions"], "wrong retry partition")
            check(open_groups <= completed and (interrupted or open_groups & progress),
                  "no interruption or productive checkpoint")
        else:
            check(not retry or interrupted, "no interruption")
    return ledger


def accounts(folder, rows, binary):
    jobs = unique({(r["suite"], r["task"], r["driver"]) for r in rows}, lambda x: x[:2])
    result, admissions, receipts = {}, Counter(), []
    file_hash = cache(sha)
    for (suite, task), (_, _, driver) in sorted(jobs.items()):
        base = folder if driver == "main" else pair.callback_folder(folder)
        work = base / suite / task
        admissions.update(audit_job(work, read(work / "drivers.json"), binary, file_hash))
        report = read(work / "report.json")
        job = suite + "/" + task
        result[job] = {}
        for arm in pair.ARMS:
            path = Path(report["branches"][arm]["report"])
            branch = read(path)
            result[job][arm] = verify_branch(branch)
            for case in branch["results"]:
                for kind, item in paired_requests.requests(case, path.parent, file_hash):
                    receipts.append(dict(task=job, id=case["id"], arm=arm, kind=kind, **item))
    points = [dict(task=r["suite"] + "/" + r["task"], id=r["input"],
                   **{k: r["repeat"][k] for k in pair.MODES}) for r in rows]
    reuse = dict(entries=admissions, after_entry=paired_requests.summarize(points, receipts),
                 receipts_sha256=digest(receipts))
    return result, reuse


def extract(folder):
    return pair.extract(folder, pair.callback_folder(folder), folder.parent / "final.log")


def build(primary, previous, current):
    ref = read(REFERENCE)
    first = extract(primary)
    external = {pair.key(r) for r in ref["inputs"] if r["external"]}
    prev = pair.compare(first, extract(previous), external)
    check(prev == {k: v for k, v in ref.items() if k != "summary"}, "wrong baseline archive")
    now = pair.compare(first, extract(current), external)
    return delta(previous, current, ref, now, "primary", SCHEMA, REFERENCE)


def changed_observations(ref, now, anchor):
    """Authenticate the entire left run, then store only the new observations."""
    check(now["fixed"] == ref["fixed"] and now["primary"] == ref[anchor], "conditions")
    old = unique(ref["inputs"], pair.key)
    check(unique(now["inputs"], pair.key).keys() == old.keys(), "changed input cohort")
    entries = []
    for r in now["inputs"]:
        k = pair.key(r)
        expected = dict(old[k], primary=old[k][anchor])
        check(dict(r, repeat=old[k]["repeat"]) == expected, ("changed capture", k))
        if r["repeat"] != old[k]["repeat"]:
            entries.append(dict(suite=k[0], task=k[1], input=k[2], result=r["repeat"]))
    return entries


def delta(previous, current, ref, now, anchor, schema, baseline):
    """Track both directions. A changed or absent goal never counts as a proof."""
    entries = changed_observations(ref, now, anchor)
    before = vc.inventory(vc.records(previous))
    after = vc.inventory(vc.records(current, wanted={k[:4] for k in before}))
    # A net count can conceal new gaps on calls that were open in both runs.
    extra = {k: v for k, v in vc.records(current)
             if v["identity"] != before.get(k, {}).get("identity")}
    former = vc.inventory(vc.records(previous, wanted={k[:4] for k in extra}))
    ledgers, reuse = accounts(current, now["inputs"], now["fixed"]["binary_sha256"])
    calls = {pair.key(r): dict(entry="C" if "c_main" in now["repeat"] else r["entry"],
                              **{"after_" + k: r["repeat"][k] for k in pair.MODES})
             for r in now["inputs"]}
    pending = automation.extract(current, calls)
    callbacks = [dict(task=r["task"], input=r["input"],
                      **{a: {"original_vcs": r[a]["original_vcs"]} for a in pair.ARMS})
                 for r in read(pair.callback_folder(current) / "callbacks.json")["inputs"]]
    return dict(schema=schema, baseline_sha256=sha(baseline), comparison_sha256=sha(COMPARISON),
                run=now["repeat"], changes=entries, accounts=ledgers, reuse=reuse,
                pending=pending, callbacks=callbacks, current_only=list(vc.compare(extra, former)),
                previous_open=list(vc.compare(before, after)))


def comparison(rows, original, peers):
    fixed = pair.breakdown(rows, peers, published=original)
    tests = {(r["task"], r["input"]): r for r in rows if r["suite"] == "fe"}
    joint = defaultdict(Counter)
    for p in peers:
        if p["same_code"] != "True":
            continue
        r = tests[p["task"], p["id"]]
        status = r["repeat"]["paired"]
        for field in ("cn", "diagnostic"):
            joint[field][p[field] + "/" + status] += 1
        if r["external"]:
            joint["external"][p["cn"] + "/" + status] += 1
    return dict(**fixed, matching_c_outcomes=joint)


def summarize(data, *, table=None):
    check(data["schema"] == SCHEMA and data["baseline_sha256"] == sha(REFERENCE)
          and data["comparison_sha256"] == sha(COMPARISON), "published baseline")
    ref = read(REFERENCE)
    pair.audit(ref, ROOT, "trails")
    return summarize_runs(data, ref, table=table)


def apply_changes(inputs, changes):
    """Advance the repeat column without losing the primary used in CN joins."""
    changes = unique(changes, pair.key)
    rows = []
    for old in inputs:
        item = changes.pop(pair.key(old), None)
        new = item["result"] if item else old["repeat"]
        check(set(new) == set(pair.OBSERVED) and (not item or new != old["repeat"]), pair.key(old))
        rows.append(dict(old, repeat=new))
    check(not changes, "unknown call in delta")
    return rows


def summarize_runs(data, ref, *, table=None):
    check(data["run"]["manifest_sha256"] not in
          {ref[k]["manifest_sha256"] for k in pair.RUNS}, "archive reused")
    updated = apply_changes(ref["inputs"], data["changes"])
    rows = [dict(r, primary=old["repeat"]) for r, old in zip(updated, ref["inputs"], strict=True)]
    jobs = defaultdict(set)
    for r in rows:
        jobs[r["suite"] + "/" + r["task"]].add(r["input"])
    check(jobs.keys() == data["accounts"].keys(), "changed population")
    admissions, post = data["reuse"]["entries"], data["reuse"]["after_entry"]
    check(admissions["inputs"] == post["inputs"] == len(rows) and post["tasks"] == len(jobs)
          and admissions["proof_requests"] == admissions["proof_compilations"] + admissions["reused_requests"]
          and all(post[k]["requests"] == post[k]["compilations"] + post[k]["reused"]
                  for k in paired_requests.KINDS), "compilation counts")
    totals, retries = Counter(), Counter()
    by_id = {(r["suite"] + "/" + r["task"], r["input"]): r["repeat"] for r in rows}
    for job, arms in data["accounts"].items():
        check(set(arms) == set(pair.ARMS), job)
        for name, ledger in arms.items():
            totals.update(account(ledger, jobs[job], ref["fixed"]["policies"][name]["rocq_timeout_ms"]))
            for event in ledger["events"]:
                if event["phase"] == "retry" and event["per_group_ms"]:
                    r = by_id[job, event["id"]]
                    retries[r[name] + "/" + r["paired"]] += 1
    record = dict(ref, primary=ref["repeat"], repeat=data["run"], inputs=rows)
    with COMPARISON.open(newline="") as stream:
        fixed = comparison(rows, ref["inputs"], list(csv.DictReader(stream)))
    details = {}
    drivers = [dict(r, **r["repeat"], paired_after_schedule=r["repeat"]["paired"], scheduled_limit="")
               for r in rows]
    check({(*pair.key(r), arm) for r in drivers if r["paired"] == "UNKNOWN"
           and (r["driver"] == "main" or "c_main" in data["run"])
           for arm in pair.ARMS if r[arm] == "UNKNOWN"} == {(*pair.key(r), r["arm"]) for r in data["pending"]},
          "unfinished arm inventory")
    stages = automation.submission_stages(drivers, data["pending"], data["callbacks"], details=details)
    stages["submitted"] = sum(sum(r["queries"].values()) for r in data["pending"])
    stages["before_submission"] = sum(sum(r.get("unfinished", {}).get("kinds", {}).values())
                                      for r in data["pending"]) - stages["submitted"]
    remaining = [r for r in data["previous_open"] if r["result"] == "UNKNOWN"]
    pending = {(*pair.key(r), r["arm"]) for r in data["pending"]}
    check(stages["submitted"] == sum((*pair.key(r), r["arm"]) in pending
                                     for r in remaining + data["current_only"]), "open query coverage")
    if table is not None:
        for r, first in zip(rows, ref["inputs"], strict=True):
            stage, sent, waiting = details.get(pair.key(r), ("", None, None))
            table.append(dict(suite=r["suite"], task=r["task"], input=r["input"], external=r["external"],
                              first=first["primary"]["paired"], previous=r["primary"]["paired"],
                              stage=stage, open_submitted="" if sent is None else sum(sent.values()),
                              open_before_submission="" if waiting is None else sum(waiting.values()),
                              **{f: r["repeat"][f] for f in pair.panel.OUTCOMES}))
    return dict(versus_previous=pair.summarize(record), versus_first=pair.group([
                    dict(r, primary=first["primary"]) for r, first in zip(rows, ref["inputs"], strict=True)
                ])["paired"], accounts=totals, previous_original_vcs=vc.summary(data["previous_open"]),
                current_only_prior_status=vc.summary(data["current_only"]),
                retried_arm_and_pair=retries, current_submission=stages,
                current_open_by_stage=pair.open_stages(rows, "repeat", "primary"),
                **fixed)


def run_cli(description, flags, build, summarize):
    p = argparse.ArgumentParser(description=description)
    p.add_argument("evidence", type=Path)
    p.add_argument("--table", type=Path, help="write or check one CSV row per C call")
    for flag in flags:
        p.add_argument("--" + flag, type=Path)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--verify", action="store_true")
    mode.add_argument("--audit", action="store_true")
    args = p.parse_args()
    table = [] if args.table else None
    if args.audit:
        data = read(args.evidence)
        check(data["summary"] == summarize(data, table=table), "published totals")
    else:
        paths = [getattr(args, k) for k in flags]
        if not all(paths) or len({f.resolve() for f in paths}) != len(paths):
            p.error("supply different directories with " + ", ".join("--" + k for k in flags))
        data = build(*(f.resolve() for f in paths))
        data["summary"] = summarize(data, table=table)
        if args.verify:
            check(data == read(args.evidence), "raw study mismatch")
        else:
            with args.evidence.open("x") as out:
                json.dump(data, out, separators=(",", ":"))
                out.write("\n")
    if args.table:
        if args.table.exists():
            with args.table.open(newline="") as src:
                check(list(csv.DictReader(src)) == [{k: str(v) for k, v in r.items()} for r in table],
                      "changed call table")
        else:
            with args.table.open("x", newline="") as out:
                writer = csv.DictWriter(out, fieldnames=list(table[0]), lineterminator="\n")
                writer.writeheader()
                writer.writerows(table)
    print(json.dumps(data["summary"], indent=2))


def main():
    run_cli(__doc__, ("primary", "previous", "current"), build, summarize)


if __name__ == "__main__":
    main()
