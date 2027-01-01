"""Continue a fixed C-main study once, using its own two Auto arms.

--first names next_study evidence. --current points at the corresponding final
archive (with callbacks and final.log siblings). Only retry jobs run, in a
fresh --retries directory. --verify re-reads both archives without execution.
--audit needs just --first and the portable continuation. Timers cover retry
run_job calls only, excluding capture, first attempts and evidence processing.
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


def receipts(work, report, settings, fixed):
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
    return cli._receipts(report, settings)


def auto_only(arm):
    # With no stored candidate the replay-only route records UNKNOWN.
    # It must neither supply an answer nor change the Auto disposition.
    return (arm["status"] == arm["auto_status"] and
            (arm["itp_status"] == "NOT_RUN" or arm["itp_status"] == arm["auto_status"] == "UNKNOWN"))


def batch(work, dest, refs, fixed, verify):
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
    costs = receipts(work, first, q, fixed)
    record = dict(first={k: costs[k] for k in plan}, retry={}, results={},
                  first_sha256=sha(work / "report.json"))
    chosen = {name for name, row in plan.items() if row["selected"]}
    if chosen:
        path = dest / "job.json"
        retry = loops._retry_job(archived_job(work, refs), path, chosen, before)
        if not verify:
            attempt(path, retry)
        check(read(path) == retry, "changed retry binds, drivers or budget")
        second = read(dest / "report.json")
        loops._inventory(second, chosen, paired=True)
        loops._validate(first, second, chosen, before)
        after = loops._arms(second, chosen)
        record.update(retry=receipts(dest, second, retry["qcp"], fixed),
                      timer=read(dest / "timer.json"), retry_sha256=sha(dest / "report.json"))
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


def build(current, retries, panel, *, verify=False):
    check_archive(current, panel)
    if not verify:
        retries.mkdir(parents=True)
    batches = {}
    for name, refs in groups(panel["inputs"]).items():
        (driver,) = {r["driver"] for r in refs.values()}
        work = current if driver == "main" else current.parent / "callbacks"
        item = batch(work / name, retries / name, refs, panel["fixed"], verify)
        if item:
            batches[name] = item
    check(retries.is_dir() and {p.parent.relative_to(retries).as_posix()
          for p in retries.glob("*/*/job.json")} == {k for k, b in batches.items() if b["retry"]},
          "retry directory inventory")
    return batches


def valid_hash(x):
    return isinstance(x, str) and re.fullmatch("[a-f0-9]{64}", x)


def audit_batch(record, refs):
    """Recompute the common reserve and debit independently of the stored selection."""
    (limits,) = {r["limits"] for r in refs.values()}
    depth, calls, timeout = map(float, limits.split("/"))
    first, retry = record["first"], record["retry"]
    check(first.keys() == refs.keys() and valid_hash(record["first_sha256"]), "candidate coverage")
    eligible = {k: v for k, v in first.items() if loops.fits(v, loops.FACTOR, timeout)}

    def spent(rows):
        return max(a["native_elapsed_seconds"] for arms in rows.values() for a in arms.values())

    if len(eligible) > 1:
        reserve = spent(eligible)
        eligible = {k: v for k, v in eligible.items() if loops.fits(
            {m: dict(a, batch_elapsed_seconds=reserve) for m, a in v.items()}, loops.FACTOR, timeout)}
    check(eligible.keys() == retry.keys() == record["results"].keys(), "wrong retry batch")
    if retry:
        check(valid_hash(record["retry_sha256"]) and record["retry_sha256"] != record["first_sha256"]
              and set(record["timer"]) == {"wall_s", "cpu_s"} and record["timer"]["wall_s"] > 0
              and all(math.isfinite(t) and t >= 0 for t in record["timer"].values()), "retry timer")
    else:
        check("timer" not in record and "retry_sha256" not in record, "unselected work")
    totals, shared = Counter(), {}
    remaining = timeout - spent(eligible) if eligible else None
    for stage, cases, limit, budget in (("first", first, depth, timeout),
                                         ("retry", retry, depth * loops.FACTOR, remaining)):
        for k, arms in cases.items():
            obs = refs[k]["repeat"] if stage == "first" else record["results"][k]
            check(set(arms) == set(pair.ARMS) and set(obs) == set(pair.OBSERVED)
                  and obs["same_entry"] is True and obs["complete"] in (0, 1)
                  and (valid_hash(obs["outcome_sha256"]) if obs["complete"] else obs["outcome_sha256"] == "")
                  and _verdict(arms["inline"], arms["modular"], True, obs, "CAPTURE")
                  == (obs["paired"], obs["reason"]), k)
            for m, a in arms.items():
                stamps = a["report_sha256"], a["job_sha256"]
                cost = a["native_elapsed_seconds"]
                check(set(a) == {*cli.MEASURED, "report_sha256", "job_sha256", "timeout_seconds",
                      "call_depth_limit", "loop_unroll_limit", "entry", "context"}
                      and a["status"] == obs[m] and a["status"] in loops.CASE_STATUSES
                      and a["reason"] == obs[m + "_reason"] and 0 <= a["duration_seconds"] <= cost < math.inf
                      and shared.setdefault((stage, m), stamps) == stamps
                      and all(map(valid_hash, (*stamps, a["entry"], a["context"])))
                      and a["entry"] == first[k]["inline"]["entry"] and a["context"] == first[k][m]["context"]
                      and a["timeout_seconds"] == budget and a["call_depth_limit"] == calls
                      and a["loop_unroll_limit"] == limit, (stage, k, m))
                if stage == "retry":
                    totals[m + "_native_s"] += cost
                    totals["overrun_arms"] += int(cost > budget)
    totals.update(record.get("timer", {}))
    return totals


def summarize(data, panel, table):
    batches, candidates = data["batches"], groups(panel["inputs"], limited=True)
    check(data["schema"] == SCHEMA and data["factor"] == loops.FACTOR
          and batches.keys() == candidates.keys(), "missing or extra candidate groups")
    check(not re.search(r'"/|[a-zA-Z]:\\\\|/Users/|/home/|/private/|/tmp/', json.dumps(data)), "nonportable")
    costs = Counter()
    for name, refs in candidates.items():
        costs.update(audit_batch(batches[name], refs))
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
    return dict(candidates=sum(map(len, candidates.values())), retry_jobs=sum(bool(b["retry"]) for b in batches.values()),
                retried=sum(retried.values()), retry_outcomes=retried, retry_cost={k: round(v, 6) for k, v in costs.items()},
                fe_all_pass=full, first_vs_joint=cohorts, **credit.comparison(rows, panel["inputs"], peers))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("evidence", type=Path)
    p.add_argument("--first", required=True, type=Path)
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
        batches = build(args.current.resolve(), args.retries.resolve(), panel, verify=args.verify)
    data = dict(schema=SCHEMA, factor=loops.FACTOR, first_sha256=sha(args.first), batches=batches)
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
