"""Controlled proof interruption. No result from this experiment enters coverage.

Select whole jobs before running either treatment. The first positive batch
in each arm gets a real 1 ms deadline. All other first-pass groups keep 20 s.
In the control only the reservation returns zero. The compiler, solver,
admission, native execution and paired verdict construction are unchanged.

--audit checks the portable ledger against the frozen selection. --verify
re-extracts the entry, goal, compiler and proof receipts from both archives.
"""
import argparse
import json
import math
import multiprocessing
import resource
import sys
import time
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from contextlib import contextmanager, nullcontext
from functools import cache
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.benchmark import main_study, vc_transitions as vc
from tools.benchmark.credit_study import account
from tools.benchmark.effect_study import check, digest, measurements, read, record_policy, sha, unique

PANEL = ROOT / "paper/evidence/trails-repeat.json"
SCHEMA = "tespec-credit-interruption/v1"
ARMS = ("inline", "modular")
ORDERS = (("off", "on"), ("on", "off"))
LIMIT, CUT = 20000, 1
TIMEOUT = {"timeout", "group_budget_exhausted_before_start"}
INPUT = ("main_sha256", "entry_sha256", "source_sha256", "bind_sha256", "outcome_sha256")
GOAL = ("index", "kind", "roots", "goal", "identity", "query")


def eligible(rows):
    jobs = defaultdict(dict)
    for row in rows:
        if row["suite"] == "fe":
            job = jobs[row["task"]]
            check(row["input"] not in job, "duplicate input")
            job[row["input"]] = row
    return {name: jobs[name] for name in sorted(jobs, key=lambda t: sha256(t.encode()).digest())
            if len(jobs[name]) > 1 and all(
                r["external"] and r["driver"] == "main" and r[k]["paired"] == "PASS"
                and r[k]["inline_kernel_vcs"] == r[k]["modular_kernel_vcs"] == 1
                for r in jobs[name].values() for k in ("primary", "repeat"))}


def selection(panel):
    jobs = eligible(panel["inputs"])
    check(len(jobs) == 29, "frozen population")
    return {name: jobs[name] for name in list(jobs)[:3]}


def schedule(jobs):
    for order, modes in enumerate(ORDERS):
        for task in jobs:
            for mode in modes:
                yield dict(task=task, order=order, mode=mode)


@contextmanager
def disabled(self, name, groups, *, partitions=()):
    yield 0


@contextmanager
def intervene(mode):
    """Shorten a deadline, never manufacture an answer or rewrite a report."""
    from spectest import auto_decide
    from spectest.proof_credits import ProofCredits

    original = auto_decide.prove_original_batch
    trace = {arm: [] for arm in ARMS}

    def bounded(case, records, timeout_ms, *, diagnostics=None):
        calls = trace[case["execution_strategy"]]
        limit = timeout_ms if calls else CUT
        (record,) = records
        calls.append(dict(id=case["id"], requested=timeout_ms, limit=limit, query=digest(record)))
        return original(case, records, limit, diagnostics=diagnostics)

    control = patch.object(ProofCredits, "reserve", disabled) if mode == "off" else nullcontext()
    with patch.object(auto_decide, "prove_original_batch", bounded), control:
        yield trace


def cpu():
    times = [resource.getrusage(who) for who in (resource.RUSAGE_SELF, resource.RUSAGE_CHILDREN)]
    return sum(t.ru_utime + t.ru_stime for t in times)


def run_one(group, folder, mode):
    with intervene(mode) as trace:
        start, used = time.monotonic(), cpu()
        run = main_study.trial(group, out=folder)
        costs = dict(cpu=cpu() - used, wall=time.monotonic() - start)
    check("report" in run.get("paired", {}), group[0])
    main_study.save(folder / "trial.json", dict(trace=trace, costs=costs))


def receipt(case, provenance):
    from tools.benchmark.receipt_replay import replay_inputs

    (item,) = case["auto_route"]["results"]
    path = Path(item["artifact"])
    check(sha(path) == item["sha256"], "VC bytes")
    body = read(path)
    index = item["vc_index"]
    source = case["vc_results"][index]
    status = vc.parent_status(case, source, item)
    query = body["input"]
    goal, context = vc.context(provenance, case)
    manifest = sha(Path(case["vc"]["manifest"]))
    check(index == body["vc_index"] and body["status"] == item["status"] == status
          and item["certificate"] == body["certificate"]
          and all(source[f] == query["vc"][f] for f in ("kind", "proof_roots", "path", "goal")),
          "VC binding")
    proof = None
    if status == "VALID":
        roots, _ = replay_inputs(body, case)
        proof = sha256(body["proof_program"].encode()).hexdigest()
        check(roots == source["proof_roots"] and body["goal_sha256"] == goal
              and body["manifest_sha256"] == manifest and proof == body["proof_program_sha256"],
              "unchecked certificate")
    else:
        check(status == "UNKNOWN" and "proof_program" not in body, "unexpected decision")
    first = body.get("first_proof", body.get("original_decision", {}).get("proof", {}))
    return dict(index=index, kind=source["kind"], roots=source["proof_roots"], goal=goal,
                identity=digest([context, query]), query=digest(query), manifest=manifest,
                certificate=item["certificate"], proof=proof, status=case["status"],
                stop=first.get("reason"), retry=body.get("recovered_with_credit_ms",
                    first.get("credit_attempt", {}).get("budget_ms", 0)))


def extract(work, fixed, *, baseline=False):
    """Recheck the exact inputs, entry proof, frozen dependencies and VC in each arm."""
    from spectest.execution_pair import _same_entry
    from tools.benchmark.paired_admissions import audit_job

    group, job, report = (read(work / name) for name in ("drivers.json", "job.json", "report.json"))
    audit_job(work, group, fixed["binary_sha256"], cache(sha))
    check(report["provenance"]["runtime_source_sha256"] == fixed["runtime_sha256"]
          and all(p["capture"] == "ok" for p in group["inputs"]), "capture or runtime")
    branches, policies, accounts = {}, {}, {}
    for arm in ARMS:
        branch = report["branches"][arm]
        data = read(Path(branch["report"]))
        record_policy(policies, arm, branch, data, job["qcp"])
        check(not branch["itp"].get("model_calls"), "ITP")
        branches[arm] = data
        if not baseline:
            accounts[arm] = data["proof_credits"]
    check(policies == fixed["policies"], "changed policy")
    points = []
    for point, bind, row, left, right in zip(group["inputs"], job["binds"], report["results"],
            *(branches[a]["results"] for a in ARMS), strict=True):
        check(point["id"] == bind["id"] == row["id"] == left["id"] == right["id"]
              and row["replay"] == "CAPTURE" and row["same_entry"] is True
              and _same_entry(left, right) is True, "changed input sequence or entry")
        result = measurements(row, left, right)
        check(result["paired"] == row["status"], "paired verdict")
        arms = {a: receipt(case, branches[a]["provenance"])
                for a, case in zip(ARMS, (left, right), strict=True)}
        points.append(dict(id=row["id"], main_sha256=point["main_sha256"],
                           entry_sha256=point["entry_sha256"], bind_sha256=digest(bind),
                           source_sha256=sha(Path(job["source"])), outcome_sha256=result["outcome_sha256"],
                           paired=result["paired"], arms=arms))
    return dict(points=points, accounts=accounts)


def hashes(*items):
    return all(isinstance(s, str) and len(s) == 64 and all(c in "0123456789abcdef" for c in s)
               for s in items)


def audit_point(row, original, ref):
    check(row["id"] == original["id"] and all(row[f] == original[f] == ref[f] for f in INPUT),
          "changed main, entry or exit")
    for arm in ARMS:
        r, old = row["arms"][arm], original["arms"][arm]
        check(all(r[f] == old[f] for f in GOAL) and r["roots"]
              and hashes(r["goal"], r["query"], r["identity"], r["manifest"]), "changed goal")
        if r["status"] == "PASS":
            check(r["certificate"] == "KERNEL_CHECKED" and hashes(r["proof"]), "missing proof")
        else:
            check(r["status"] == "UNKNOWN" and r["proof"] is None
                  and r["certificate"] == "NOT_CHECKED", "unconfirmed verdict")
    verdict = "PASS" if all(row["arms"][a]["status"] == "PASS" for a in ARMS) else "UNKNOWN"
    check(row["paired"] == verdict, "inconsistent verdict")


def audit_account(points, arm, mode, ledger, trace):
    """All first-pass proof calls precede any retry. Recompute every debit."""
    by_id = unique(points, lambda p: p["id"])
    account(ledger, by_id, LIMIT)
    expected = []
    retried = set()
    for e in ledger["events"]:
        phase, name, cost = e["phase"], e["id"], e["cost_ms"]
        proof = by_id[name]["arms"][arm]
        check(e["groups"] == 1, "single group control")
        if phase == "retry":
            retried.add(name)
            share = e["per_group_ms"]
            check(mode == "on" and proof["stop"] in TIMEOUT and
                  share == proof["retry"], "wrong grant")
            if share:
                expected.append(dict(id=name, requested=share, limit=share, query=proof["query"]))
        else:
            saved = LIMIT - cost
            if phase == "positive":
                expected.append(dict(id=name, requested=LIMIT, limit=LIMIT if expected else CUT,
                                     query=proof["query"]))
                if proof["stop"]:
                    saved = min(0, saved)
            check(e["saved_ms"] == saved, "unearned credit")
    check(expected == trace
          and [e["id"] for e in ledger["events"] if e["phase"] == "positive"] == list(by_id),
          "batch coverage")
    for i, row in enumerate(points):
        proof = row["arms"][arm]
        if not i:
            check(proof["stop"] in TIMEOUT, "first batch did not time out")
        check((not proof["retry"] or row["id"] in retried)
              and (not proof["stop"] or proof["retry"] or proof["status"] == "UNKNOWN"),
              "unpaid recovery")


def summarize(data, panel):
    jobs = selection(panel)
    label = data["source"]
    check(label in {"primary", "repeat"} and data["schema"] == SCHEMA
          and data["reference"] == digest(panel) and set(data["before"]) == jobs.keys(), "panel")
    for task, cases in jobs.items():
        points = data["before"][task]
        check(unique(points, lambda r: r["id"]).keys() == cases.keys(), "missing original sibling")
        for p in points:
            expected = cases[p["id"]]
            audit_point(p, p, dict(expected, **expected[label]))
            check(p["paired"] == "PASS" and all(not a["stop"] and not a["retry"]
                  for a in p["arms"].values()), "original call")
    totals = {m: Counter() for m in ORDERS[0]}
    for plan, run in zip(schedule(jobs), data["runs"], strict=True):
        check(all(run[k] == v for k, v in plan.items()), "counterbalance")
        mode, task = run["mode"], run["task"]
        points = run["points"]
        for amount in run["costs"].values():
            check(type(amount) in (int, float) and math.isfinite(amount) and amount > 0, "bad timer")
        check(run["costs"].keys() == {"cpu", "wall"}, "missing timer")
        for p, old in zip(points, data["before"][task], strict=True):
            ref = jobs[task][p["id"]]
            audit_point(p, old, dict(ref, **ref[label]))
        for arm in ARMS:
            audit_account(points, arm, mode, run["accounts"][arm], run["trace"][arm])
        totals[mode].update(run["costs"])
        totals[mode].update(jobs=1, calls=len(points), target_pass=int(points[0]["paired"] == "PASS"),
                            siblings_pass=sum(p["paired"] == "PASS" for p in points[1:]),
                            retries=sum(bool(p["arms"][a]["retry"]) for a in ARMS for p in points))
    return totals


def experiment(args):
    label = "primary" if args.primary else "repeat"
    source = (args.primary or args.repeat).resolve()
    out = args.path.resolve()
    panel = read(PANEL)
    fixed, jobs = panel["fixed"], selection(panel)
    check(sha(source / "manifest.json") == panel[label]["manifest_sha256"], "archive")
    before = {}
    inventory = unique(read(source / "manifest.json"), lambda r: r["task"])
    for task in jobs:
        work = source / "fe" / task
        check(read(work / "drivers.json") == inventory["fe/" + task], "driver inventory")
        before[task] = extract(work, fixed, baseline=True)["points"]
    data = dict(schema=SCHEMA, source=label, reference=digest(panel), before=before, runs=[])
    if not args.verify:
        check(sha(args.binary) == fixed["binary_sha256"]
              and sorted(map(sha, (args.fe, args.qcp))) == fixed["manifests"], "binary or manifests")
        groups = dict(main_study.tasks(args.qcp, args.fe, args.binary.resolve(), args.runtime.resolve(),
                                       without_hints=True, callback_fallback=True))
        out.mkdir(parents=True, exist_ok=False)
    for i, plan in enumerate(schedule(jobs)):
        folder, name = out / str(i), "fe/" + plan["task"]
        original = read(source / name / "job.json")
        if not args.verify:
            base, points = groups[name]
            check(base == {k: v for k, v in original.items() if k != "binds"}
                  and list(points) == [b["id"] for b in original["binds"]], "changed job")
            with ProcessPoolExecutor(1, mp_context=multiprocessing.get_context("spawn")) as pool:
                pool.submit(run_one, (name, groups[name]), folder, plan["mode"]).result()
        check(read(folder / name / "job.json") == original, "changed job or bindings")
        sample = extract(folder / name, fixed)
        data["runs"].append(dict(**plan, **sample, **read(folder / "trial.json")))
    data["summary"] = summarize(data, panel)
    path = out / "interruption.json"
    if args.verify:
        check(read(path) == data, "raw evidence")
    else:
        with path.open("x") as stream:
            json.dump(data, stream, separators=(",", ":"))
            stream.write("\n")
    return data


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("path", type=Path, help="fresh work directory, or interruption.json for --audit")
    source = p.add_mutually_exclusive_group(required=True)
    source.add_argument("--primary", type=Path)
    source.add_argument("--repeat", type=Path)
    source.add_argument("--audit", action="store_true")
    p.add_argument("--verify", action="store_true")
    for flag in ("binary", "runtime", "qcp", "fe"):
        p.add_argument("--" + flag, type=Path)
    args = p.parse_args()
    if args.audit:
        data = read(args.path)
        check(not args.verify and data["summary"] == summarize(data, read(PANEL)), "summary")
    else:
        if not args.verify and not all((args.binary, args.runtime, args.qcp, args.fe)):
            p.error("run requires --binary --runtime --qcp --fe")
        data = experiment(args)
    print(json.dumps(data["summary"], indent=2))


if __name__ == "__main__":
    main()
