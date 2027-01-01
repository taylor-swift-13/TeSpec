"""Continue a fixed C-main study once, using its own two Auto arms.

--first names next_study evidence. --current points at the corresponding final
archive (with callbacks and final.log siblings). Only retry jobs run, in a
fresh --retries directory. --verify re-reads both archives without execution.
--audit needs just --first and the portable continuation. Timers cover retry
run_job calls only, excluding capture, first attempts and evidence processing.
--adaptive chooses the largest affordable power of two per input before any
retry. Pass it for creation, verification and audit of the new series.
"""
import argparse
import csv
import io
import json
import math
import os
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from spectest import loop_schedule as loops
from spectest.core import run_job
from spectest.execution_pair import _verdict
from spectest.paired_entry import loop_retry
from spectest.routes import write
from tools.benchmark import cli_depth as cli, credit_study as credit, next_study, paired_repeat as pair
from tools.benchmark.effect_study import check, digest, read, sha

SCHEMA = "tespec-paired-continuation/v1"
ADAPTIVE_SCHEMA = "tespec-paired-continuation/v2"
FACTORS = (loops.FACTOR, 16, 8, 4, 2)


def baseline(path):
    """Keep the CN anchor in primary, the measured first attempt in repeat."""
    delta = read(path)
    if delta["schema"] == "tespec-snapshot-delta/v1":
        from tools.benchmark import snapshot_study

        return snapshot_study.panel_after(delta)
    check(delta["summary"] == next_study.summarize(delta), "first study")
    panel, _, _ = next_study.published(delta["baseline_sha256"])
    return dict(panel, repeat=delta["run"], inputs=credit.apply_changes(panel["inputs"], delta["changes"]))


def task(r):
    return r["suite"] + "/" + r["task"]


def groups(rows, *, limited=False):
    by_task = defaultdict(dict)
    for r in rows:
        a = r["repeat"]
        if limited and not (a["paired"] == "UNKNOWN" and a["same_entry"] is True and
                            any(a[m + "_reason"] == "loop_unroll_limit" for m in pair.ARMS)):
            continue
        by_task[task(r)][r["input"]] = r
    return by_task


def archived_job(work, refs):
    job = read(work / "job.json")
    records = read(work / "drivers.json")
    inputs = cli.by_id(records["inputs"])
    check(records["task"] == task(next(iter(refs.values())))
          and inputs.keys() == refs.keys() == cli.by_id(job["binds"]).keys(), work)
    # main_study keeps the captures separately. Restore only the driver
    # metadata expected by _retry_job, leaving the original binds untouched.
    drivers = []
    for bind in job["binds"]:
        name = bind["id"]
        r, point = refs[name], inputs[name]
        main = work / "inputs" / name / "main.c"
        check(point["capture"] == "ok" and main == Path(point["driver"])
              and sha(main) == point["main_sha256"] == r["main_sha256"]
              and sha(main.with_name("entry.json")) == r["entry_sha256"]
              and read(main.with_name("entry.json")) == {k: bind[k] for k in ("args", "memory")}
              and digest(bind) == r["bind_sha256"], (work, name))
        drivers.append(dict(id=name, path=str(main), sha256=r["main_sha256"]))
    check(job.get("drivers", drivers) == drivers, "changed drivers")
    return dict(job, drivers=drivers)


def attempt(path, job):
    path.parent.mkdir(parents=True)
    write(path, job)
    start, before = time.monotonic(), os.times()
    with loop_retry():
        run_job(path, path.parent)
    wall, after = time.monotonic() - start, os.times()
    write(path.parent / "timer.json", dict(wall_s=round(wall, 6),
          cpu_s=round(sum(after[:4]) - sum(before[:4]), 6)))


def receipts(work, report, settings, fixed, *, adaptive=False, retry=False):
    check(report["provenance"]["job_sha256"] == sha(work / "job.json")
          and Path(report["job"]) == work / "job.json"
          and Path(report["report"]) == work / "report.json", work)
    for m in pair.ARMS:
        branch = report["branches"][m]
        path = Path(branch["report"])
        raw = read(path)
        check(path.resolve().is_relative_to(work) and not branch["itp"].get("model_calls")
              and read(Path(raw["job"]))["binds"] == read(work / "job.json")["binds"], path)
        pair.study.record_policy(dict(fixed["policies"]), m, branch, raw, settings)
    return cli._receipts(report, settings, allow_empty_replay=adaptive,
                         allow_expired_retry=adaptive and retry)


def auto_only(arm):
    # With no stored candidate the replay-only route records UNKNOWN.
    # It must neither supply an answer nor change the Auto disposition.
    return (arm["status"] == arm["auto_status"] and
            (arm["itp_status"] == "NOT_RUN" or arm["itp_status"] == arm["auto_status"] == "UNKNOWN"))


def spent(rows):
    return max(a["native_elapsed_seconds"] for arms in rows.values() for a in arms.values())


def adaptive_plan(first, timeout):
    """Choose one ceiling per input, then share jobs without lowering it.

    The input with the largest native debit needs at least that much reserve.
    Include every same-tier input that still fits this reserve. Moving any of
    these to this job cannot increase the reserve needed by another job.
    """
    tiers = defaultdict(dict)
    for name, arms in first.items():
        check(all("native_elapsed_seconds" in a and "batch_elapsed_seconds" not in a
                  for a in arms.values()), "missing or altered native charge")
        for factor in FACTORS:
            if loops.fits(arms, factor, timeout):
                tiers[factor][name] = arms
                break
    plan = []
    for factor in FACTORS:
        waiting = tiers[factor]
        while waiting:
            reserve = spent(waiting)
            chosen = sorted(k for k, arms in waiting.items() if loops.fits(
                {m: dict(a, batch_elapsed_seconds=reserve) for m, a in arms.items()}, factor, timeout))
            check(chosen, "unaffordable reserve")
            plan.append((factor, chosen))
            for name in chosen:
                del waiting[name]
    return plan


def batch(work, dest, refs, fixed, verify, *, adaptive=False):
    first = read(work / "report.json")
    loops._inventory(first, refs, paired=True)
    for c in first["results"]:
        r = refs[c["id"]]["repeat"]
        check(c["status"] == r["paired"] and c["same_entry"] is r["same_entry"]
              and c["replay"] == "CAPTURE" and all(
                  c[m]["status"] == r[m] and c[m]["reason"] == r[m + "_reason"]
                  and auto_only(c[m]) for m in pair.ARMS), work)
    job = read(work / "job.json")
    q = job["qcp"]
    before, plan = loops._plan(first, q["timeout_seconds"])
    if not plan:
        return None
    check(q["execution"] == "both" and q["memory_scope"] == "caller"
          and sha(Path(q["binary"])) == fixed["binary_sha256"], work)
    limits = q["loop_unroll_limit"], q["call_depth_limit"], q["timeout_seconds"]
    check(all(tuple(map(float, refs[k]["limits"].split("/"))) == limits for k in plan),
          "changed first limits")
    costs = receipts(work, first, q, fixed, adaptive=adaptive)
    record = dict(first={k: costs[k] for k in plan}, retry={}, results={},
                  first_sha256=sha(work / "report.json"))
    if adaptive:
        record["jobs"] = []
        jobs = adaptive_plan(record["first"], q["timeout_seconds"])
    else:
        selected = sorted(name for name, row in plan.items() if row["selected"])
        jobs = [(loops.FACTOR, selected)] if selected else []
    if jobs:
        original = archived_job(work, refs)
    for i, (factor, names) in enumerate(jobs, 1):
        folder = dest / f"retry-{i}" if adaptive else dest
        path = folder / "job.json"
        chosen = set(names)
        retry = loops._retry_job(original, path, chosen, before)
        retry["qcp"]["loop_unroll_limit"] = q["loop_unroll_limit"] * factor
        remaining = q["timeout_seconds"] - spent({k: costs[k] for k in chosen})
        check(retry["qcp"]["timeout_seconds"] == remaining > 0, "wrong debit")
        if not verify:
            attempt(path, retry)
        check(read(path) == retry, "changed retry binds, drivers or budget")
        second = read(folder / "report.json")
        loops._inventory(second, chosen, paired=True)
        loops._validate(first, second, chosen, before)
        after = loops._arms(second, chosen)
        record["retry"].update(receipts(folder, second, retry["qcp"], fixed,
                                        adaptive=adaptive, retry=True))
        stamp = dict(timer=read(folder / "timer.json"), retry_sha256=sha(folder / "report.json"))
        if adaptive:
            record["jobs"].append(dict(factor=factor, inputs=names, **stamp))
        else:
            record.update(stamp)
        for c in second["results"]:
            obs = pair.study.measurements(c, *(after[c["id"]][m] for m in pair.ARMS))
            check(c["status"] == obs["paired"] and c["reason"] == obs["reason"]
                  and c["replay"] == "CAPTURE" and all(auto_only(c[m]) for m in pair.ARMS), dest)
            record["results"][c["id"]] = {k: obs[k] for k in pair.OBSERVED}
    return record


def check_archive(current, panel):
    # Re-extract all 765 main entries, replacing the four fallback jobs with
    # their own captured callback runs, exactly as in the fixed-budget table.
    raw = credit.extract(current)
    now = pair.compare(raw, raw, {pair.key(r) for r in panel["inputs"] if r["external"]})
    check(not credit.changed_observations(panel, now, "repeat"), "first observations")


def build(current, retries, panel, *, verify=False, adaptive=False):
    check_archive(current, panel)
    if not verify:
        retries.mkdir(parents=True)
    batches = {}
    for name, refs in groups(panel["inputs"]).items():
        (driver,) = {r["driver"] for r in refs.values()}
        work = current if driver == "main" else current.parent / "callbacks"
        item = batch(work / name, retries / name, refs, panel["fixed"], verify, adaptive=adaptive)
        if item:
            batches[name] = item
    expected = {k for k, b in batches.items() if b["retry"]}
    if adaptive:
        expected = {f"{k}/retry-{i}" for k, b in batches.items() for i in range(1, len(b["jobs"]) + 1)}
    paths = [*retries.glob("*/*/job.json"), *retries.glob("*/*/retry-*/job.json")]
    check(retries.is_dir() and {p.parent.relative_to(retries).as_posix() for p in paths} == expected,
          "retry directory inventory")
    return batches


def valid_hash(x):
    return isinstance(x, str) and re.fullmatch("[a-f0-9]{64}", x)


def audit_batch(record, refs, *, adaptive=False):
    """Recompute the common reserve and debit independently of the stored selection."""
    (limits,) = {r["limits"] for r in refs.values()}
    depth, calls, timeout = map(float, limits.split("/"))
    first, retry = record["first"], record["retry"]
    check(first.keys() == refs.keys() and valid_hash(record["first_sha256"]), "candidate coverage")
    if adaptive:
        check(set(record) == {"first", "first_sha256", "jobs", "retry", "results"}, "retry fields")
        jobs = record["jobs"]
        check(all(set(j) == {"factor", "inputs", "timer", "retry_sha256"} for j in jobs)
              and [(j["factor"], j["inputs"]) for j in jobs] == adaptive_plan(first, timeout),
              "wrong retry plan")
    else:
        check("jobs" not in record, "unexpected adaptive jobs")
        eligible = {k: v for k, v in first.items() if loops.fits(v, loops.FACTOR, timeout)}
        if len(eligible) > 1:
            reserve = spent(eligible)
            eligible = {k: v for k, v in eligible.items() if loops.fits(
                {m: dict(a, batch_elapsed_seconds=reserve) for m, a in v.items()}, loops.FACTOR, timeout)}
        jobs = [dict(record, factor=loops.FACTOR, inputs=list(eligible))] if eligible else []
        if not jobs:
            check("timer" not in record and "retry_sha256" not in record, "unselected work")
    totals, shared, settings = Counter(), {}, {}
    seen = {record["first_sha256"]}
    for i, job in enumerate(jobs, 1):
        check(valid_hash(job["retry_sha256"]) and job["retry_sha256"] not in seen
              and set(job["timer"]) == {"wall_s", "cpu_s"} and job["timer"]["wall_s"] > 0
              and all(math.isfinite(t) and t >= 0 for t in job["timer"].values()), "retry timer")
        seen.add(job["retry_sha256"])
        totals.update(job["timer"])
        remaining = timeout - spent({k: first[k] for k in job["inputs"]})
        check(remaining > 0, "no remaining native budget")
        for k in job["inputs"]:
            settings[k] = (i, depth * job["factor"], remaining)
    check(settings.keys() == retry.keys() == record["results"].keys(), "wrong retry batch")
    for stage, cases in (("first", first), ("retry", retry)):
        for k, arms in cases.items():
            index, limit, budget = (0, depth, timeout) if stage == "first" else settings[k]
            obs = refs[k]["repeat"] if stage == "first" else record["results"][k]
            missing = {m for m, a in arms.items() if a["entry"] is None}
            if missing:
                check(adaptive and stage == "retry" and obs["paired"] == "UNKNOWN"
                      and ("inline" not in missing or not obs["complete"]), "unconfirmed retry")
            check(set(arms) == set(pair.ARMS) and set(obs) == set(pair.OBSERVED)
                  and obs["same_entry"] is (None if missing else True) and obs["complete"] in (0, 1)
                  and (valid_hash(obs["outcome_sha256"]) if obs["complete"] else obs["outcome_sha256"] == "")
                  and _verdict(arms["inline"], arms["modular"], obs["same_entry"], obs, "CAPTURE")
                  == (obs["paired"], obs["reason"]), k)
            for m, a in arms.items():
                stamps = a["report_sha256"], a["job_sha256"]
                cost = a["native_elapsed_seconds"]
                if m in missing:
                    check(a["status"] == "UNKNOWN" and a["context"] is None
                          and a["reason"] in {"qcp_timeout", "execution_timeout_after_entry_proof"},
                          "unconfirmed retry")
                    totals["unconfirmed_timeout_arms"] += 1
                else:
                    check(valid_hash(a["entry"]) and valid_hash(a["context"])
                          and a["entry"] == first[k]["inline"]["entry"]
                          and a["context"] == first[k][m]["context"], "changed entry or context")
                check(set(a) == {*cli.MEASURED, "report_sha256", "job_sha256", "timeout_seconds",
                      "call_depth_limit", "loop_unroll_limit", "entry", "context"}
                      and a["status"] == obs[m] and a["status"] in loops.CASE_STATUSES
                      and a["reason"] == obs[m + "_reason"] and 0 <= a["duration_seconds"] <= cost < math.inf
                      and shared.setdefault((index, m), stamps) == stamps
                      and all(map(valid_hash, stamps))
                      and a["timeout_seconds"] == budget and a["call_depth_limit"] == calls
                      and a["loop_unroll_limit"] == limit, (stage, k, m))
                if stage == "retry":
                    if m in missing and a["reason"] == "execution_timeout_after_entry_proof":
                        # The returned case describes the pre-readback attempt. The
                        # paired wall and CPU timers still cover the entire job.
                        totals["incomplete_native_arms"] += 1
                        totals[m + "_partial_native_s"] += cost
                    else:
                        totals[m + "_native_s"] += cost
                        totals["overrun_arms"] += int(cost > budget)
    return totals


def summarize(data, panel, table):
    batches, candidates = data["batches"], groups(panel["inputs"], limited=True)
    adaptive = data["schema"] == ADAPTIVE_SCHEMA
    if adaptive:
        check(data.get("factors") == list(FACTORS) and "factor" not in data, "wrong adaptive policy")
    else:
        check(data["schema"] == SCHEMA and data.get("factor") == loops.FACTOR and "factors" not in data,
              "wrong fixed policy")
    check(batches.keys() == candidates.keys(), "missing or extra candidate groups")
    check(not re.search(r'"/|[a-zA-Z]:\\\\|/Users/|/home/|/private/|/tmp/', json.dumps(data)), "nonportable")
    costs, factors = Counter(), {}
    jobs = 0
    for name, refs in candidates.items():
        b = batches[name]
        costs.update(audit_batch(b, refs, adaptive=adaptive))
        jobs += len(b["jobs"]) if adaptive else int(bool(b["retry"]))
        for job in b.get("jobs", ()):
            for k in job["inputs"]:
                factors[name, k] = job["factor"]
    with credit.COMPARISON.open(newline="") as stream:
        peers = list(csv.DictReader(stream))
    same = {(r["task"], r["id"]) for r in peers if r["same_code"] == "True"}
    rows, retried = [], Counter()
    for r in panel["inputs"]:
        name, k = task(r), r["input"]
        first = r["repeat"]
        retry = batches.get(name, {}).get("results", {}).get(k)
        if retry:
            retried[retry["paired"]] += 1
        joint = retry or first
        rows.append(dict(r, primary=first, repeat=joint))
        item = {f: r[f] for f in (*pair.panel.KEY, "driver", "external", *cli.HASHES)}
        item.update(same_c=r["suite"] == "fe" and (r["task"], k) in same,
                    limits=r["limits"], candidate=k in candidates.get(name, {}), selected=bool(retry))
        if adaptive:
            item["retry_factor"] = factors.get((name, k), "")
        for label, result in (("first", first), ("retry", retry), ("joint", joint)):
            item.update({label + "_" + f: result[f] if result else "" for f in pair.panel.OUTCOMES})
        table.append(item)
    check(Counter(r["suite"] for r in rows) == {"qcp": 398, "fe": 367}
          and sum(r["external"] for r in rows) == 169, "fixed population")
    cohorts = dict(all=pair.group(rows), external=pair.group([r for r in rows if r["external"]]),
                   **{s: pair.group([r for r in rows if r["suite"] == s]) for s in pair.SUITES})
    fe = [r for r in rows if r["suite"] == "fe"]
    tasks = {task(r) for r in fe}
    full = {stage: len(tasks - {task(r) for r in fe if r[label]["paired"] != "PASS"})
            for stage, label in (("first", "primary"), ("joint", "repeat"))}
    return dict(candidates=sum(map(len, candidates.values())), retry_jobs=jobs,
                retried=sum(retried.values()), retry_outcomes=retried, retry_cost={k: round(v, 6) for k, v in costs.items()},
                fe_all_pass=full, first_vs_joint=cohorts, **credit.comparison(rows, panel["inputs"], peers))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("evidence", type=Path)
    p.add_argument("--first", required=True, type=Path)
    p.add_argument("--adaptive", action="store_true", help="use one affordable retry per input (v2)")
    for name in ("current", "retries", "table"):
        p.add_argument("--" + name, type=Path)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--verify", action="store_true")
    mode.add_argument("--audit", action="store_true")
    args = p.parse_args()
    panel, table = baseline(args.first), []
    if args.audit:
        batches = read(args.evidence)["batches"]
    else:
        if not args.current or not args.retries:
            p.error("supply --current and --retries")
        if not args.verify and args.evidence.exists():
            p.error("evidence already exists")
        batches = build(args.current.resolve(), args.retries.resolve(), panel,
                        verify=args.verify, adaptive=args.adaptive)
    policy = (dict(schema=ADAPTIVE_SCHEMA, factors=list(FACTORS)) if args.adaptive
              else dict(schema=SCHEMA, factor=loops.FACTOR))
    data = dict(**policy, first_sha256=sha(args.first), batches=batches)
    data["summary"] = summarize(data, panel, table)
    if args.audit or args.verify:
        check(data == read(args.evidence), "continuation mismatch")
    else:
        with args.evidence.open("x") as out:
            json.dump(data, out, separators=(",", ":"))
            out.write("\n")
    if args.table:
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=list(table[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(table)
        if args.table.exists():
            check(args.table.read_text() == buf.getvalue(), "changed call table")
        else:
            with args.table.open("x") as out:
                out.write(buf.getvalue())
    print(json.dumps(data["summary"], indent=2))


if __name__ == "__main__":
    main()
