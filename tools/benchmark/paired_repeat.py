"""Compare two full paired studies without combining their decisions.

Give each --primary and --repeat a main_study directory. In a single C run
all jobs are timed together. Older timers include numeric fallback jobs and
exclude the captured mains in the sibling callbacks directory.
Use --audit with published tables to check the primary and recompute counts.
Re-extraction from both archives checks the supplementary files and settings.
"""
import argparse
import csv
import json
import math
import re
import sys
from collections import Counter
from operator import itemgetter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.benchmark import callback_study as cb, driver_panel as panel, effect_study as study
from tools.benchmark.effect_study import MODES, SUITES, check, digest, read, sha, unique
from tools.benchmark.effects_comparison import DECIDED

SCHEMA = "tespec-paired-repeat/v1"
RUNS = ("primary", "repeat")
ARMS = MODES[:2]
key = itemgetter(*panel.KEY)
OBSERVED = (*panel.OUTCOMES, "same_entry", "outcome_sha256", "inline_kernel_vcs", "modular_kernel_vcs")


def callback_folder(folder):
    """Look up the capture by the declared protocol, never directory existence."""
    path = folder / "run.json"
    meta = read(path) if path.is_file() else {}
    if meta.get("callback_mains"):
        study.captured_callbacks(meta)
        return folder
    return folder.parent / "callbacks"


def driver(group):
    """Retain the origin label even when all C captures share one archive."""
    if "paired" not in group:
        return "callback_main"
    categories = {p.get("callback_main", False) for p in group["inputs"]}
    check(len(categories) == 1, "mixed driver origins")
    return "callback_main" if categories.pop() else "main"


def callback_mains(folder, calls, binary, policies, layouts, *, integrated=False):
    """Recover old supplementary calls or verify in-place C callback receipts."""
    archive = read(cb.ARCHIVE)
    rows = unique(archive["inputs"], itemgetter("id"))
    evidence = read(folder / "callbacks.json")
    check(evidence["archive_sha256"] == sha(cb.ARCHIVE) and evidence["binary_sha256"] == binary
          and evidence["without_hints"] and evidence["commit"] == archive["commit"], "callback archive")
    needed = {k for k, (f, _) in calls.items() if f["entry"] == "callback"}
    if integrated:
        needed = {(*r["task"].split("/"), r["input"]) for r in evidence["inputs"]}
        check(needed <= calls.keys()
              and evidence["paired"] == Counter(r["paired"] for r in evidence["inputs"]),
              "orphaned callback receipt")
    jobs = []
    for row in evidence["inputs"]:
        name, uid = row["task"], row["input"]
        k = (*name.split("/"), uid)
        check(k in needed and name == f'qcp/{row["id"]}', k)
        needed.remove(k)
        raw = rows.pop(row["id"])
        path = folder / name
        run = read(path / "drivers.json")
        main = path / "inputs" / uid / "main.c"
        check(cb.adapt(cb.ARCHIVE.parent, raw) == main.read_text() and row["main_sha256"] == sha(main)
              and row["entry_sha256"] == sha(main.with_name("entry.json"))
              and row == cb.describe(run, raw, binary, folder), k)
        report = read(path / "report.json")
        job = read(path / "job.json")
        jobs.append(job)
        facts, before = calls[k]
        if integrated:
            point, = run["inputs"]
            check(point.get("callback_main") is True and Path(point["main"]) == main
                  and facts["entry"] == "C" and facts["main_sha256"] == row["main_sha256"]
                  and facts["entry_sha256"] == row["entry_sha256"]
                  and facts["bind_sha256"] == digest(job["binds"][0]), "changed callback capture")
        prov = report["provenance"]
        check(prov["runtime_source_sha256"] == facts["runtime_sha256"]
              and facts["source_sha256"] == row["source_sha256"]
              and prov["job_sha256"] == sha(path / "job.json"), k)
        arms = []
        for arm in ARMS:
            branch = report["branches"][arm]
            data = read(Path(branch["report"]))
            check(not branch["itp"].get("model_calls"), k)
            study.record_policy(policies, arm, branch, data, job["qcp"])
            arms.append(data["results"][0])
            layout = data.get("layout") or {}
            facts[arm + "_layout_sha256"] = layout.get("layout_sha256", "")
            layouts.pop((k, arm), None)
            if target := (arms[-1].get("vc") or {}).get("target_layout"):
                layouts[k, arm] = digest(target), layout.get("status")
        value = study.measurements(report["results"][0], *arms)
        check(value["paired"] == row["paired"], k)
        if integrated:
            check(all(before[f] == value[f] for f in OBSERVED), "different callback verdict")
            # The paired panel uses this field to track the original driver
            # family. Keep its identity unchanged when timing the same calls.
            facts["entry"] = "callback"
            continue
        facts.update(main_sha256=sha(main), entry_sha256=sha(main.with_name("entry.json")),
                     bind_sha256=digest(job["binds"][0]))
        calls[k] = facts, value
    check(not needed and not rows, "missing callback runs")
    return jobs, digest(evidence)


def job_digest(job):
    """Compare binary and runtime by content, not the local staging paths."""
    config = dict(job["qcp"])
    for field in ("binary", "qcip_root"):
        del config[field]
    return digest(dict(job, qcp=config))


def c_main_metadata(inputs, job_hash):
    calls = unique(inputs, key)
    jobs = {k[:2] for k in calls}
    callbacks = {k[:2] for k, row in calls.items() if row["entry"] == "callback"}
    check(all(k[0] in SUITES and row["entry"] in ("C", "callback") for k, row in calls.items())
          and callbacks == {("qcp", str(r["id"])) for r in read(cb.ARCHIVE)["inputs"]},
          "callback inventory")
    fields = (*panel.IDENTITY, "entry", *panel.HASHES, "bind_sha256", "limits")
    return dict(inputs=len(calls), jobs=len(jobs), callbacks=len(callbacks),
                jobs_sha256=job_hash, callback_archive_sha256=sha(cb.ARCHIVE),
                inputs_sha256=digest([[row[f] for f in fields] for _, row in sorted(calls.items())]))


def transition_fixed(fixed, transition, run, inputs):
    """Check the two job commitments on either side of a protocol change.

    The old commitment includes every C job plus the numeric substitutes.
    The new one commits only to the same C jobs. No invocation is removed.
    """
    if "c_main" not in run:
        check(transition is None and "c_main" not in fixed, "unexpected driver transition")
        return fixed
    rows = list(inputs)
    if transition is not None:
        check("c_main" not in fixed and set(transition) == {"captured", "removed"},
              "unexpected driver transition")
        captured, removed = transition["captured"], transition["removed"]
        check(set(captured) == {r["suite"] + "/" + r["task"] for r in rows}
              and set(removed) == {r["suite"] + "/" + r["task"] for r in rows if r["entry"] == "callback"}
              and all(re.fullmatch("[a-f0-9]{64}", h) for h in (*captured.values(), *removed.values()))
              and digest(sorted((*captured.values(), *removed.values()))) == fixed["jobs_sha256"],
              "different C jobs or numeric substitutes")
        fixed = dict(fixed, c_main=True, jobs_sha256=digest(sorted(captured.values())))
    check(fixed.get("c_main") is True
          and run["c_main"] == c_main_metadata(rows, fixed["jobs_sha256"]), "different C panel")
    return fixed


def extract(folder, callbacks, log):
    policies, layouts = {}, {}
    meta, calls = study.collect(folder, policies=policies, layouts_by_input=layouts)
    integrated = study.captured_callbacks(meta)
    groups = unique(read(folder / "manifest.json"), itemgetter("task"))
    if integrated:
        check(callbacks.resolve() == folder.resolve(), "foreign callback archive")
        check(groups.keys() == {str(p.parent.relative_to(folder)) for p in folder.glob("*/*/drivers.json")},
              "unreported C jobs")
    _, callback_hash = callback_mains(callbacks, calls, meta["binary_sha256"], policies, layouts,
                                      integrated=integrated)
    captured, numeric = {}, {}
    for name, group in groups.items():
        if "paired" not in group:
            numeric[name] = job_digest(read(folder / "fallback" / name / "job.json"))
        work = folder if "paired" in group else callbacks
        captured[name] = job_digest(read(work / name / "job.json"))
        callback = driver(group) == "callback_main"
        for point in group["inputs"]:
            facts, _ = calls[(*name.split("/"), point["id"])]
            check((facts["entry"] == "callback") == callback, "unexpected driver origin")
    settings = [*captured.values(), *numeric.values()]
    runtime, = {facts["runtime_sha256"] for facts, _ in calls.values()}
    fixed = dict(binary_sha256=meta["binary_sha256"], runtime_sha256=runtime, policies=policies,
                 manifests=sorted(meta["manifests"].values()), jobs_sha256=digest(sorted(settings)))
    # Compare task-indexed jobs before discarding the private inventory. Only
    # a transition between protocols publishes both sets of job digests.
    details = dict(manifest_sha256=sha(folder / "manifest.json"), callbacks_sha256=callback_hash,
                   main_time=study.timing(log), _jobs=dict(captured=captured, removed=numeric))
    if integrated:
        fixed["c_main"] = True
        details["c_main"] = c_main_metadata((f for f, _ in calls.values()), fixed["jobs_sha256"])
    return fixed, details, calls, layouts


def compare(left, right, external, *, executor_pair=None):
    a, first, old, old_layout = left
    b, second, new, new_layout = right
    first, second = dict(first), dict(second)
    prior_jobs, current_jobs = first.pop("_jobs", None), second.pop("_jobs", None)
    transition = None
    if prior_jobs is not None or current_jobs is not None:
        check(prior_jobs and current_jobs and prior_jobs["captured"] == current_jobs["captured"],
              "different C jobs")
        if prior_jobs["removed"] != current_jobs["removed"]:
            check(prior_jobs["removed"] and not current_jobs["removed"], "unexpected numeric jobs")
            transition = prior_jobs
    a = transition_fixed(a, transition, second, (f for f, _ in old.values()))
    study.check_policies(a["policies"], b["policies"])
    if executor_pair is None:
        check(a == b, "changed run or coverage")
    else:
        check(executor_pair == (a["binary_sha256"], b["binary_sha256"])
              and a == dict(b, binary_sha256=executor_pair[0]), "changed executor or control")
    check(old.keys() == new.keys() and external <= old.keys(), "changed run or coverage")
    # Only a checked identical native target layout can fill an omitted ABI.
    study.native_layout_receipts(old, new, old_layout, new_layout)
    study.native_layout_receipts(new, old, new_layout, old_layout)
    records = []
    for k in sorted(old):
        facts, x = old[k]
        other, y = new[k]
        check(facts == other, ("changed input", k))
        driver = "main" if facts["entry"] == "C" else "callback_main"
        records.append(dict(**facts, driver=driver, external=k in external,
                            **{name: {f: result[f] for f in OBSERVED}
                               for name, result in zip(RUNS, (x, y), strict=True)}))
    result = dict(schema=SCHEMA, fixed=b, primary=first, repeat=second, inputs=records)
    if transition:
        result["c_main_transition"] = transition
    return result


def group(rows):
    def comparison(r, mode):
        x, y = (r[label][mode] for label in RUNS)
        if x in DECIDED and y in DECIDED:
            return "same" if x == y else "conflict"
        return "primary_only" if x in DECIDED else "repeat_only" if y in DECIDED else "neither"

    jobs = {key(r)[:2] for r in rows}

    def complete(test):
        return len(jobs - {key(r)[:2] for r in rows if not test(r)})

    result = dict(calls=len(rows), tasks=len(jobs),
                  stable_tasks=complete(lambda r: comparison(r, "paired") == "same"))
    for mode in MODES:
        result[mode] = dict(
            **{label: dict(Counter(r[label][mode] for r in rows)) for label in RUNS},
            agreement=dict(Counter(comparison(r, mode) for r in rows)),
            transitions=dict(Counter(r["primary"][mode] + "/" + r["repeat"][mode] for r in rows)),
        )
    for label in RUNS:
        decided = sum(r[label]["paired"] in DECIDED for r in rows)
        result[label] = dict(
            decided=decided, decided_pct=round(100 * decided / len(rows), 2),
            fully_decided_tasks=complete(lambda r: r[label]["paired"] in DECIDED),
            complete=sum(r[label]["complete"] for r in rows),
            kernel_vcs=sum(r[label][a + "_kernel_vcs"] for r in rows for a in ARMS),
        )
    result["common_exits"] = dict(Counter(
        "same" if r["primary"]["outcome_sha256"] == r["repeat"]["outcome_sha256"] else "different"
        for r in rows if all(r[label]["complete"] for label in RUNS)
    ))
    return result


def summarize(data):
    rows = data["inputs"]
    check(data["schema"] == SCHEMA and len(unique(rows, key)) == 765, "full call set")
    check(sum(r["driver"] == "callback_main" for r in rows) == 4, "callback drivers")
    totals = {"all": group(rows), "external": group([r for r in rows if r["external"]])}
    check(totals["external"]["calls"] == 169, "fixed external calls")
    for suite, n in (("qcp", 398), ("fe", 147)):
        totals[suite] = group([r for r in rows if r["suite"] == suite])
        check(totals[suite]["tasks"] == n, suite)
    for label in RUNS:
        for row in rows:
            r = row[label]
            check(r["complete"] in (0, 1) and len(r["outcome_sha256"]) == 64 * r["complete"], key(row))
            if r["paired"] == "PASS":
                check(r["complete"] and r["same_entry"] is True
                      and r["inline"] == r["modular"] == "PASS", key(row))
        t = data[label]["main_time"]
        check(all(math.isfinite(v) and v >= 0 for v in t.values()), "timer")
        totals["all"][label].update(main_cpu_s=round(t["user"] + t["sys"], 6), main_wall_s=t["real"])
    return totals


def check_primary(data, repo, series):
    evidence = repo / panel.EVIDENCE
    with (evidence / f"{series}-c-main.csv").open(newline="") as f:
        main = unique(csv.DictReader(f), key)
    rows = unique(panel._runs(repo, f"{series}.csv"), key)
    published = read(evidence / f"{series}.json")
    callbacks = read(evidence / f"{series}-callbacks.json")
    check(data["fixed"]["binary_sha256"] == published["binary_sha256"][-1]
          and data["fixed"]["policies"] == published["policies"]["after"]
          and data["primary"]["main_time"] == published["timing"][-1]
          and data["primary"]["callbacks_sha256"] == digest(callbacks), "primary metadata")
    recovered = unique(callbacks["inputs"], lambda r: (*r["task"].split("/"), r["input"]))
    check(unique(data["inputs"], key).keys() == main.keys() == rows.keys(), "primary call set")
    for r in data["inputs"]:
        k, result = key(r), r["primary"]
        check(all((r[f] or "") == main[k][f] for f in (*panel.IDENTITY, "driver", *panel.HASHES))
              and all(str(result[f]) == main[k][f] for f in panel.OUTCOMES), k)
        row = rows[k]
        check(r["external"] == bool(int(row["external_cohort"]))
              and r["runtime_sha256"] == data["fixed"]["runtime_sha256"]
              and all(r[f] == row[f] for f in ("entry", "limits", "runtime_sha256")), k)
        if r["driver"] == "main":
            check(r["bind_sha256"] == row["bind_sha256"]
                  and all(str(result[f] if result[f] is not None else "") == row["after_" + f]
                          for f in OBSERVED), k)
        else:
            item = recovered.pop(k)
            bind = dict(id=k[2], args=item["args"], memory=item["memory"])
            check(r["bind_sha256"] == digest(bind) and result["same_entry"] == item["same_entry"], k)
    check(not recovered, "omitted callback")


def audit(data, repo, series):
    check(data["primary"]["manifest_sha256"] != data["repeat"]["manifest_sha256"], "same archive")
    check_primary(data, repo, series)
    check(data["summary"] == summarize(data), "summary")


def open_stages(rows, reference, observation):
    """Group unresolved calls by their failing arms at one point in time."""
    stops = {}
    for r in rows:
        first = r[reference]
        if first["paired"] == "UNKNOWN":
            reasons = sorted({first[a + "_reason"] for a in ARMS if first[a] == "UNKNOWN"})
            stop = " + ".join(reasons) if reasons else first["reason"]
            stops.setdefault(stop, Counter())[r[observation]["paired"]] += 1
    return stops


def breakdown(rows, comparison, *, published=None):
    """Check CN membership against the published run, even for two later runs."""
    tasks = {(r["task"], r["input"]): r for r in rows if r["suite"] == "fe"}
    originals = unique(rows if published is None else published, key)
    peer = unique(comparison, itemgetter("task", "id"))
    check(peer.keys() == tasks.keys(), "FormalEval coverage")
    matching, launched = [], []
    for k, r in tasks.items():
        ref = peer[k]
        original = originals[key(r)]
        check(all(original[f] == r[f] == ref[f] for f in ("main_sha256", "entry_sha256"))
              and original["primary"]["paired"] == ref["latest_paired"], k)
        if ref["same_code"] == "True":
            matching.append(r)
            if ref["cn"] in DECIDED | {"signal", "abnormal_exit"}:
                launched.append(r)
    return dict(first_open_by_stage=open_stages(rows, "primary", "repeat"), matching_c=group(matching),
                matching_c_native_launched=group(launched))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("evidence", type=Path)
    for label in RUNS:
        for flag in ("", "-callbacks", "-time"):
            p.add_argument("--" + label + flag, type=Path)
    p.add_argument("--repo", type=Path, default=ROOT)
    p.add_argument("--series", default="trails")
    p.add_argument("--audit", action="store_true")
    p.add_argument("--breakdown", action="store_true", help="audit first stops and matched CN cohorts")
    args = p.parse_args()
    if args.audit or args.breakdown:
        data = read(args.evidence)
        audit(data, args.repo, args.series)
        if args.breakdown:
            comparison = args.repo / "benchmark/comparison" / args.series / "formaleval.csv"
            with comparison.open(newline="") as stream:
                print(json.dumps(breakdown(data["inputs"], csv.DictReader(stream)), indent=2))
            return
    else:
        if not (args.primary and args.repeat):
            p.error("generation requires --primary and --repeat")
        paths = []
        for label in RUNS:
            folder = getattr(args, label).resolve()
            callbacks = getattr(args, label + "_callbacks") or callback_folder(folder)
            log = getattr(args, label + "_time") or folder.parent / "final.log"
            paths.append((folder, callbacks.resolve(), log.resolve()))
        check(all(not a.samefile(b) for a, b in zip(*paths, strict=True)), "need independent archives")
        external = {k for k, r in study.historical().items()
                    if r["unassisted_reason"] == "inline_symbolic_external_call"}
        data = compare(*(extract(*paths_for_run) for paths_for_run in paths), external)
        data["summary"] = summarize(data)
        with args.evidence.open("x") as out:
            json.dump(data, out, separators=(",", ":"))
            out.write("\n")
    print(json.dumps(data["summary"], indent=2))


if __name__ == "__main__":
    main()
