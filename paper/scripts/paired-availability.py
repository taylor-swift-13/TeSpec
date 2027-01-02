"""Audit paired verdict availability on a released comparison or a staged table tree.

Only a first-run PASS or FAIL enters the primary contrast. A task or group
receives a verdict throughout if every included call does. The four exploratory
tests compare that binary endpoint on matching C, using one pair per task or
group. Report loop continuations separately, retaining both arms together.

For unified, --repo supplies the published controls and --data the two new
studies, the resumed C-main table and the unconditional CN replay.
For later series, --data supplies both fixed and resumed studies and
C-main tables and a fresh CN-suite QCP run under benchmark/comparison/SERIES.
The preceding fixed-budget runs in --repo supply the previous measurements.
"""

import argparse
import csv
import io
import json
import math
import sys
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DECIDED = {"PASS", "FAIL"}
OUTCOMES = DECIDED | {"CRASH", "UNKNOWN", "INVALID", "ERROR", "NOT_RUN"}
LAUNCHED = DECIDED | {"signal", "abnormal_exit"}
BUILD = {"instrument_failed", "compile_failed", "link_failed"}
LEGACY_ID = ("pair_id", "case_id")
FIXED_RUNS = ("snapshot", "unified", "resources", "folds", "indices", "fibers", "recovery", "refold", "interfaces", "guarded", "boundaries", "premises", "realizations", "scopes", "links", "scheduling", "events", "signatures", "resumption")
DELTA_PARENTS = dict(zip(FIXED_RUNS[1:], FIXED_RUNS[:-1]))


def check(test, context):
    if not test:
        raise ValueError(f"paired availability mismatch at {context}")


def index(rows, *fields):
    result = {}
    for r in rows:
        key = tuple(r[k] for k in fields)
        check(key not in result, ("duplicate", key))
        result[key] = r
    return result


def cells(pairs):
    n = Counter(pairs)
    return {"both": n[1, 1], "tespec_only": n[1, 0], "fulminate_only": n[0, 1], "neither": n[0, 0]}


def profile(rows, arm, group):
    groups = defaultdict(list)
    n = len(rows)
    check(n, (arm, group, "empty cohort"))
    for r in rows:
        a, b = r["latest_paired"], r[arm]
        check(a in OUTCOMES and b in LAUNCHED | BUILD, (a, b))
        groups[r[group]].append((a in DECIDED, b in DECIDED))
    calls = cells(pair for g in groups.values() for pair in g)
    full = cells((all(a for a, _ in g), all(b for _, b in g)) for g in groups.values())
    missing = {
        k: calls["neither"] + calls[other]
        for k, other in (("tespec", "fulminate_only"), ("fulminate", "tespec_only"))
    }
    return {
        "n": n,
        "calls_decided": calls,
        "no_verdict": missing,
        "no_verdict_pct": {k: round(100 * x / n, 4) for k, x in missing.items()},
        "gap_pp_f_minus_t": round(100 * (missing["fulminate"] - missing["tespec"]) / n, 4),
        "tespec": Counter(r["latest_paired"] for r in rows),
        "fulminate": Counter(r[arm] for r in rows),
        "agree": sum(r["latest_paired"] == r[arm] in DECIDED for r in rows),
        "clusters": len(groups),
        "whole_clusters_decided": full,
    }


def profiles(rows, arm, group, *, extra=True):
    matching = [r for r in rows if r["same_code"] == "True"]
    cuts = {
        "all": rows,
        "matching_c": matching,
        "matching_c_launched": [r for r in matching if r[arm] in LAUNCHED],
    }
    if extra and group == "task":
        cuts["matching_c_base_external"] = [r for r in matching if r["base_external"]]
        cuts["matching_c_remainder"] = [r for r in matching if not r["base_external"]]
    elif extra:
        cuts["original_cn"] = [r for r in rows if r["origin"] == "original_cn"]
        cuts["constructed_paired"] = [r for r in rows if r["origin"] == "constructed_paired"]
    return {label: profile(xs, arm, group) for label, xs in cuts.items()}


def unpaired_counts(rows):
    unpaired = [r for r in rows if r["cn"] == "no_cn"]
    return {
        "calls": len(unpaired),
        "tasks": len({r["task"] for r in unpaired}),
        "tespec": Counter(r["latest_paired"] for r in unpaired),
    }


def tests(cohorts):
    """Two-sided exact McNemar on discordant clusters. Holm step-down across four contrasts."""
    p = {}
    for name, result in cohorts.items():
        pairs = result["matching_c"]["whole_clusters_decided"]
        a, b = pairs["tespec_only"], pairs["fulminate_only"]
        n = a + b
        p[name] = min(1, 2 * sum(math.comb(n, i) for i in range(min(a, b) + 1)) / (1 << n))
    out = {}
    previous = 0
    for rank, (name, raw) in enumerate(sorted(p.items(), key=lambda pair: pair[1])):
        previous = max(previous, min(1, raw * (len(p) - rank)))
        out[name] = {"p": raw, "holm_p": previous}
    return out


def stability(pilot, primary):
    """Compare every call. Never replace a verdict with a more favorable run."""
    keys = ("suite", "task", "input")
    first, final = (index(items, *keys) for items in (pilot, primary))
    check(first.keys() == final.keys(), "pilot population")
    fields = ("function", "spec", "driver", "source_sha256", "main_sha256", "entry_sha256")
    changes = {}
    for k, row in final.items():
        previous = first[k]
        check(all(row[f] == previous[f] for f in fields), ("pilot capture", k))
        for field in ("inline", "modular", "paired", "complete", "paired_after_schedule"):
            cells = changes.setdefault(field, Counter())
            cells[previous[field] + "/" + row[field]] += 1
    return {"inputs": len(final), "transitions": changes}


def loader(traces):
    def load(path):
        text = path.read_bytes()
        traces[path.name] = sha256(text).hexdigest()
        if path.suffix == ".csv":
            return list(csv.DictReader(io.StringIO(text.decode(), newline="")))
        if path.suffix == ".jsonl":
            return list(map(json.loads, text.splitlines()))
        return json.loads(text)

    return load


def historical(repo, data, series, traces):
    load = loader(traces)
    archive = data / "paper/evidence"
    panel = data / "benchmark/comparison" / series
    release = load(archive / f"{series}.json")
    binary = release["binary_sha256"][1]
    all_drivers = load(archive / f"{series}-c-main.csv")
    drivers = index((r for r in all_drivers if r["suite"] == "fe"), "task", "input")
    primary = index(load(data / f"benchmark/formaleval/{series}.csv"), "task", "input")
    base = index(load(repo / "benchmark/formaleval/main-study.csv"), "task", "input")
    sources = index(load(repo / "benchmark/formaleval/sources.jsonl"), "task")
    fe = index(load(panel / "formaleval.csv"), "task", "id")
    costs = load(panel / "formaleval.json")
    check(
        fe.keys() == drivers.keys() == primary.keys() == base.keys()
        and {k[:1] for k in fe} == sources.keys()
        and release["fe"]["csv_sha256"] == traces[f"{series}.csv"]
        and costs["source_inventory_sha256"] == traces["sources.jsonl"]
        and costs["costs"]["latest"]["binary_sha256"] == binary,
        "FormalEval population",
    )
    for k, r in fe.items():
        x, y, z = drivers[k], primary[k], base[k]
        source = sources[k[:1]]
        external = z["unassisted_reason"] == "inline_symbolic_external_call"
        check(
            z["suite"] == y["suite"] == "fe"
            and z["entry"] == y["entry"] == "C"
            and x["driver"] == "main"
            and source["qcp"]["sha256"] == x["source_sha256"] == y["source_sha256"]
            and z["main_sha256"] == x["main_sha256"] == y["main_sha256"] == r["main_sha256"]
            and x["entry_sha256"] == y["entry_sha256"] == r["entry_sha256"]
            and y["external_cohort"] == str(int(external))
            and y["after_same_entry"] == r["latest_same_entry"]
            and r["latest_complete"] in ("True", "False")
            and x["complete"] == y["after_complete"] == str(int(r["latest_complete"] == "True"))
            and all(
                x[f] == y["after_" + f] == r["latest_" + f]
                for f in ("paired", "inline", "modular", "inline_reason", "modular_reason")
            ),
            k,
        )
        cn = source["cn"]
        check(bool(cn) == (r["cn"] != "no_cn"), k)
        if cn:
            check(
                cn["same_signature"]
                and cn["same_function"]
                and r["same_code"] == str(cn["same_body"] and cn["same_helpers"])
                and all(
                    r[a] not in DECIDED or r[a + "_control_detected"] == "True" for a in ("cn", "diagnostic")
                ),
                k,
            )
        else:
            check(not r["same_code"] and not r["diagnostic"], k)
        r["base_external"] = external
    external = [r for r in fe.values() if r["base_external"]]
    check(
        len(external) == release["external_cohort"]["inputs"]
        and len({r["task"] for r in external}) == release["external_cohort"]["tasks"],
        "Base cohort",
    )

    ids = LEGACY_ID
    reviewed = index(
        (r for r in load(repo / "benchmark/cn-qcp/cases.csv") if r["scope"] == "source_reviewed"), *ids
    )
    legacy = index(load(panel / "legacy.csv"), *ids)
    meta = load(panel / "legacy.json")
    check(
        legacy.keys() == reviewed.keys()
        and meta["costs"]["latest"]["binary_sha256"] == binary
        and len({r["qcp_input_id"] for r in legacy.values()}) == meta["qcp_keys"],
        "CN population",
    )
    for key, r in legacy.items():
        check(
            all(r[k] == reviewed[key][k] for k in ("scope", "group", "qcp_input_id"))
            and r["same_code"] in ("True", "False")
            and r["origin"] in ("original_cn", "constructed_paired"),
            key,
        )

    if series != "bridges":
        # Native outcomes are frozen. Include the intervention choice as well.
        prior = repo / "benchmark/comparison/bridges"
        for name, current, keys, extra in (
            (
                "formaleval",
                fe,
                ("task", "id"),
                ("input_sha256", "cn_report_sha256", "diagnostic", "diagnostic_variant"),
            ),
            ("legacy", legacy, ids, ("origin", "body_sha256", "adapted", "adapted_reason", "cn_reason")),
        ):
            with (prior / f"{name}.csv").open(newline="") as stream:
                old = index(csv.DictReader(stream), *keys)
            stable = ("entry_sha256", "main_sha256", "same_code", "cn", *extra)
            check(
                old.keys() == current.keys()
                and all(current[k][f] == old[k][f] for k in current for f in stable),
                (name, "frozen comparator"),
            )

    secondary = {}
    if series == "contexts":
        secondary["pilot"] = stability(load(archive / f"{series}-pilot.csv"), all_drivers)
    if series in ("contexts", "conditions", "trails"):
        # Keep the primary endpoint and its four tests unchanged. The retry
        # plan is oblivious to CN availability and outcomes.
        scheduled = load(archive / f"{series}-scheduled.json")
        check(scheduled["binary_sha256"] == binary, "scheduled executor")
        retry = index((dict(row, task=row["task"][3:]) for row in scheduled["inputs"]
                       if row["task"].startswith("fe/")), "task", "input")
        check(retry.keys() <= drivers.keys(), "retry population")
        after = []
        for key, d in drivers.items():
            new = retry.get(key)
            if new:
                check(d["paired"] == "UNKNOWN"
                      and all(d[field] == new[field] for field in
                              ("source_sha256", "main_sha256", "entry_sha256"))
                      and d["scheduled_limit"] == str(new["trial_limit"]), key)
            check(d["paired_after_schedule"] == (new or d)["paired"], key)
            if fe[key]["cn"] != "no_cn":
                after.append(dict(fe[key], latest_paired=d["paired_after_schedule"]))
        secondary["formaleval_after_schedule"] = {
            arm: profiles(after, arm, "task", extra=False) for arm in ("cn", "diagnostic")
        }
    return binary, fe, legacy, meta, secondary


def check_table(path, rows, traces, label):
    """Reconstruct every column, including unselected calls and callback drivers."""
    rendered = io.StringIO()
    writer = csv.DictWriter(rendered, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    traces[path.name] = sha256(path.read_bytes()).hexdigest()
    check(traces[path.name] == sha256(rendered.getvalue().encode()).hexdigest(), label)


def delta_drivers(archive, series, frozen, traces, previous_binary):
    """Verify the complete chain before selecting the paired FormalEval calls."""
    from tools.benchmark import continuation_study as resume, next_study

    load = loader(traces)
    path = archive / f"{series}.json"
    parent = DELTA_PARENTS[series] + ".json"
    delta = load(path)
    check(delta["schema"] == next_study.SCHEMA
          and delta["baseline_sha256"] == traces[parent] == resume.sha(ROOT / "paper/evidence" / parent)
          and delta["comparison_sha256"] == traces["trails/formaleval.csv"],
          f"{series} fixed run")
    fixed = []
    if series != "unified":  # The unified comparison recorded only the resumed CSV digest.
        check(delta["summary"] == next_study.summarize(delta, table=fixed), "fixed totals")
        check_table(archive / f"{series}-c-main.csv", fixed, traces, "fixed call table")
    panel = resume.baseline(path)
    check(panel["fixed"]["binary_sha256"] == next_study.executor_after(delta, previous_binary),
          "fixed executor")
    resumed = load(archive / f"{series}-resumed.json")
    check(resumed["first_sha256"] == traces[path.name], "continuation predecessor")
    table = []
    check(resumed["summary"] == resume.summarize(resumed, panel, table), "continuation totals")
    check_table(archive / f"{series}-resumed-c-main.csv", table, traces, "continuation table")

    for r in panel["inputs"]:
        obs = r["repeat"]
        arms = [dict(status=obs[m], reason=obs[m + "_reason"]) for m in resume.pair.ARMS]
        check(all(a["status"] in OUTCOMES for a in arms)
              and resume._verdict(*arms, obs["same_entry"], obs, "CAPTURE")
              == (obs["paired"], obs["reason"]), ("fixed pair", resume.pair.key(r)))
    current = index((r for r in table if r["suite"] == "fe"), "task", "input")
    check(current.keys() == frozen.keys(), f"{series} FormalEval population")
    first, after = {}, {}
    for k, old in frozen.items():
        r = current[k]
        check(r["driver"] == "main" and r["external"] is old["base_external"]
              and r["same_c"] is (old["same_code"] == "True")
              and all(r[f] == old[f] for f in ("main_sha256", "entry_sha256")),
              (f"{series} FormalEval capture", k))
        anchor = {f: value for f, value in old.items() if not f.startswith("latest_")}
        first[k] = dict(anchor, latest_paired=r["first_paired"])
        after[k] = dict(anchor, latest_paired=r["joint_paired"])
    return panel["fixed"]["binary_sha256"], first, after, fixed


def audit_legacy(old, control, legacy, meta, binary):
    """Keep one observation per QCP invocation and one pair per CN annotation."""
    from tools.benchmark import effects_coverage as coverage

    check(old.keys() == legacy.keys(), "CN population")
    # Require independent review before accepting a change to a safety
    # observation. Preserve direction and identity even for equal totals.
    fields = ("latest_inline", "latest_inline_reason", "latest_modular", "latest_modular_reason")

    def faults(rows):
        return {k: tuple(r[f] for f in fields) for k, r in rows.items() if r["latest_paired"] == "CRASH"}

    before, after = faults(old), faults(legacy)
    changed = {k: (before.get(k), after.get(k)) for k in sorted(before.keys() | after.keys())
               if before.get(k) != after.get(k)}
    check(not changed, ("safety changes require independent review", changed))

    stable = ("group", "scope", "cn_function", "qcp_function", "qcp_input_id", "origin",
              "body_sha256", "same_code", "cn", "cn_reason", "adapted", "adapted_reason",
              "main_sha256", "entry_sha256", "capture", "capture_reason")
    calls, rows = {}, []
    for k, row in legacy.items():
        check(all(row[f] == old[k][f] for f in stable), ("CN capture or comparator", k))
        r = {f: v == "True" if v in ("True", "False") else v for f, v in row.items()}
        check(r["latest_inline"] in OUTCOMES and r["latest_modular"] in OUTCOMES
              and r["latest_same_entry"] is True and type(r["latest_complete"]) is bool
              and type(r["latest_pending_effect_vcs"]) is bool
              and r["latest_effects"].isdecimal()
              and coverage.paired_reason(r) == r["latest_paired_reason"]
              and (r["latest_paired"] != "PASS" or not r["latest_pending_effect_vcs"]),
              ("CN paired result", k))
        rows.append(r)
        obs = {f: v for f, v in r.items() if f.startswith("latest_")
               or f in ("main_sha256", "entry_sha256", "capture")}
        check(calls.setdefault(r["qcp_input_id"], obs) == obs, ("duplicate CN observation", k))

    latest = meta["costs"]["latest"]
    check(latest["binary_sha256"] == binary and latest["memory_scope"] == "caller"
          and latest["inputs"] == meta["qcp_keys"] == len(calls)
          and all(meta[k] == control[k] for k in ("catalog", "qcp_settings", "toolchain"))
          and meta["native_inputs_sha256"] is None
          and all(meta["costs"][k] == control["costs"][k]
                  for k in ("cn_stage_seconds", "adapted_stage_seconds")), "CN replay settings")
    unique = calls.values()
    check(meta["trials"] == dict(batches=control["trials"]["batches"], job_errors=0,
                                 captures=Counter(r["capture"] for r in unique),
                                 complete=sum(r["latest_complete"] for r in unique),
                                 outcomes=Counter(r["latest_paired"] for r in unique)), "CN trials")
    effects = latest["external_effects"]
    touched = [r for r in unique if int(r["latest_effects"])]
    check(effects["calls"] == sum(int(r["latest_effects"]) for r in touched)
          == sum(effects["by_validation"].values())
          and effects["inputs"] == len(touched)
          and effects["complete_inputs"] == sum(r["latest_complete"] for r in touched), "CN effects")
    groups = dict(all_reviewed=rows, same_code=[r for r in rows if r["same_code"]],
                  original=[r for r in rows if r["origin"] == "original_cn"],
                  constructed=[r for r in rows if r["origin"] == "constructed_paired"],
                  without_native_verdict=[r for r in rows if r["cn"] not in DECIDED])
    check(meta["coverage"] == {g: coverage.describe(xs) for g, xs in groups.items()}
          and meta["strata"] == coverage.study.summary(rows, ["latest"], legacy=True),
          "CN companion totals")
    for field in ("original_safety", "adapted_safety"):
        if field in meta:
            check(meta[field] == control[field], ("changed safety controls", field))


def legacy_panel(directory, traces):
    load = loader(traces)
    return index(load(directory / "legacy.csv"), *LEGACY_ID), load(directory / "legacy.json")


def previous_legacy(repo, name, traces, old, control, binary):
    """Authenticate the previous unconditional replay before comparing the next."""
    sources = {}
    prior, meta = legacy_panel(repo / "benchmark/comparison" / name, sources)
    expected = {**traces, **sources}
    released = loader(traces)(repo / f"paper/evidence/{name}-paired-availability.json")
    check(released["series"] == name and released["binary_sha256"] == binary
          and all(released["source_sha256"].get(k) == v for k, v in expected.items()),
          f"archived {name} replay")
    traces.update({name + "/" + k: v for k, v in sources.items()})
    audit_legacy(old, control, prior, meta, binary)
    return prior, meta


def paired_delta(repo, data, series, traces):
    # Older series have no runtime imports. Only the new delta and
    # continuation need the Auto verifier and its dependency checks.
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from tools.benchmark import next_study
    sources = {}
    _, base, old, control, _ = historical(repo, repo, "trails", sources)
    load = loader(traces)
    anchor = load(repo / "paper/evidence/trails-paired-availability.json")
    check(anchor["source_sha256"] == sources, "archived comparator inputs")
    traces.update({"trails/" + k: v for k, v in sources.items()})
    archive = repo / "paper/evidence"
    checkpoint = load(archive / "snapshot.json")["releases"][1]["binary_sha256"]

    def timers(run):
        return {k: run["costs"]["latest"][k] for k in ("elapsed_seconds", "paired_job_seconds")}

    previous = FIXED_RUNS[1:FIXED_RUNS.index(series)]
    earlier = {}
    for name in previous:
        path = archive / f"{name}.json"
        checkpoint = next_study.executor_after(load(path), checkpoint)
        old, control = previous_legacy(repo, name, traces, old, control, checkpoint)
        earlier[name] = timers(control)
    binary, first, after, fixed = delta_drivers(data / "paper/evidence", series, base, traces, checkpoint)
    legacy, meta = legacy_panel(data / "benchmark/comparison" / series, traces)
    audit_legacy(old, control, legacy, meta, binary)

    def transitions(a, b):
        return Counter(a[k]["latest_paired"] + "/" + b[k]["latest_paired"] for k in a)

    paired = [r for r in after.values() if r["cn"] != "no_cn"]
    secondary = {
        "formaleval_after_schedule": {arm: profiles(paired, arm, "task") for arm in ("cn", "diagnostic")},
        "formaleval_no_cn_after_schedule": unpaired_counts(after.values()),
        "transitions": {"formaleval_first_to_resumed": transitions(first, after)},
    }
    parent = previous[-1] if previous else "trails"
    secondary["transitions"][f"legacy_{parent}_to_first"] = transitions(old, legacy)
    if previous:
        # Identical CSVs are possible when every call reproduces. Reject a
        # copied run record even if its filename or serialization changed.
        latest = timers(meta)
        check(latest not in earlier.values()
              and all(type(t) in (int, float) and math.isfinite(t) and t > 0
                      for t in latest.values()), "expected a fresh CN replay")
        secondary["legacy_replay_seconds"] = {parent: earlier[parent], series: latest}
        secondary["transitions"][f"formaleval_{parent}_to_first"] = Counter(
            r["previous"] + "/" + r["paired"] for r in fixed if r["suite"] == "fe")
    return binary, first, legacy, secondary


def compare(repo, data, series):
    traces = {}
    if series in DELTA_PARENTS:
        binary, fe, legacy, secondary = paired_delta(repo, data, series, traces)
    else:
        binary, fe, legacy, _, secondary = historical(repo, data, series, traces)

    contrasts = {}
    for corpus, group, rows, extra in (
        ("formaleval", "task", [r for r in fe.values() if r["cn"] != "no_cn"], "diagnostic"),
        ("legacy", "group", list(legacy.values()), "adapted"),
    ):
        for arm in ("cn", extra):
            contrasts[corpus + "_" + arm] = profiles(rows, arm, group)

    return {
        **secondary,
        "schema": "tespec-paired-availability/v1",
        "series": series,
        "binary_sha256": binary,
        "source_sha256": traces,
        "contrasts": contrasts,
        "formaleval_no_cn": unpaired_counts(fe.values()),
        "distinct_qcp_invocations": len({r["qcp_input_id"] for r in legacy.values()}),
        "matching_c_whole_cluster_exact_mcnemar": tests(contrasts),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=ROOT)
    parser.add_argument(
        "--data", type=Path, help="staged evidence and comparison tables (default: repository)"
    )
    parser.add_argument("--series", choices=("bridges", "discharge", "contexts", "conditions",
                                             "trails", *DELTA_PARENTS), default="trails")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="recompute and verify the evidence (default)")
    mode.add_argument("--write", action="store_true", help="save recomputed evidence")
    args = parser.parse_args()
    data = args.data or args.repo
    result = compare(args.repo, data, args.series)
    dest = data / f"paper/evidence/{args.series}-paired-availability.json"
    text = json.dumps(result, sort_keys=True, indent=2) + "\n"
    if args.write:
        dest.write_text(text)
    else:
        check(dest.read_text() == text, dest.name)
    for name, arms in result["contrasts"].items():
        cohort = arms["matching_c"]
        print(
            name,
            cohort["n"],
            cohort["no_verdict"],
            cohort["whole_clusters_decided"],
            result["matching_c_whole_cluster_exact_mcnemar"][name],
        )
    if args.series in DELTA_PARENTS:
        for name, arms in result["formaleval_after_schedule"].items():
            cohort = arms["matching_c"]
            print("formaleval_" + name + "_resumed", cohort["n"], cohort["no_verdict"],
                  cohort["whole_clusters_decided"])


if __name__ == "__main__":
    main()
