"""Reconstruct the driver-level comparison using only released evidence."""

import argparse
import csv
import io
import json
import re
import sys
from collections import Counter
from hashlib import sha256
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.benchmark import definition_reuse, effect_reuse, vc_transitions
from tools.benchmark import effect_study as study
from tools.benchmark import effects_comparison as comparison
from tools.benchmark import effects_coverage as coverage
from tools.benchmark.effect_study import (
    PREVIOUS,
    REVERSE_SERIES,
    check,
    read,
    rows_at,
    series_from,
    sha,
    unique,
)


def table(path, *keys):
    with path.open() as f:
        return unique(csv.DictReader(f), lambda row: tuple(row[k] for k in keys))


def verify_order_archive(folder, panel):
    """The search-order pilot is a historical control, never a replacement verdict."""
    pilot = folder / "bridges-pilot.csv"
    order = read(folder / "bridges-order.json")
    key_fields = ("suite", "task", "input")
    before, after = (table(p, *key_fields) for p in (pilot, panel))
    check(before.keys() == after.keys() and sha(pilot) == order["pilot_sha256"], "order population")
    for key, row in before.items():
        check(all(row[k] == after[key][k] for k in
                  ("source_sha256", "main_sha256", "entry_sha256", "function", "spec")), key)
    receipt = order["replay"]
    point = tuple(order["point"])
    root = receipt["unresolved"]
    cohort = before[point]
    check(cohort[receipt["mode"]] == cohort["paired"] == "UNKNOWN"
          and cohort["input"] == receipt["input"] and root["reason"] == "batch_open_root",
          "order control subject")
    check(receipt["schema"] == "tespec-alternative-replay/v1" and receipt["budget_seconds"] == 20
          and receipt["order"] == "".join(r["arm"] for r in receipt["runs"]) == "ABBA"
          and len(set(receipt["scripts_sha256"].values())) == 2, "order control design")
    roots = {v["root"] for v in [root, *receipt["siblings"]]}
    check(1 < len(roots) == 1 + len(receipt["siblings"]), "duplicate proof root")
    for row in receipt["runs"]:
        entries = row["checked"] + row["open"]
        check(not row["assumptions"] and len(entries) == len(roots) and set(entries) == roots
              and min(row["wall_seconds"], row["cpu_seconds"]) > 0, "incomplete batch")
    return {
        "pilot": Counter(r["paired"] for r in before.values()),
        "changes": Counter(row["paired"] + " to " + after[k]["paired"]
                           for k, row in before.items() if row["paired"] != after[k]["paired"]),
        "closed": Counter(r["arm"] for r in receipt["runs"] if not r["open"]),
        "target_checked": Counter(r["arm"] for r in receipt["runs"] if root["root"] in r["checked"]),
    }


def main_results(data, series, *, repeat=False):
    earlier = PREVIOUS[series]
    if repeat:
        series += "-repeat"
    stage = earlier != "effects"
    baseline = earlier if stage else "effect-study"
    totals = read(data / "paper/evidence" / (series + ".json"))
    check(
        totals["binary_sha256"][0]
        == read(ROOT / "paper/evidence" / (baseline + ".json"))["binary_sha256"][1],
        "baseline binary",
    )
    if earlier in REVERSE_SERIES:
        study.check_policies(**totals["policies"])
    prior = study.historical()
    main = {}
    for suite, folder in study.SUITES.items():
        path = data / folder / (series + ".csv")
        previous = unique(
            rows_at(ROOT / folder / (earlier + ".csv")),
            lambda r: (r["suite"], r["task"], r["input"]),
        )
        rows = list(rows_at(path))
        totals_for_suite = study.summary(rows)
        for changed, label in enumerate(("unchanged_capture", "changed_capture")):
            totals_for_suite[label] = study.summary(
                [r for r in rows if int(r["recaptured"]) == changed], whole_jobs=False
            )
        check(totals[suite] == dict(totals_for_suite, csv_sha256=sha(path)), path)
        for row in rows:
            k = row["suite"], row["task"], row["input"]
            old = previous.pop(k)
            check(
                bool(row["external_cohort"])
                == (prior[k]["unassisted_reason"] == "inline_symbolic_external_call"),
                k,
            )
            if stage:
                check(not int(row["recaptured"]), (k, "changed driver capture"))
            for key, value in old.items():
                if key.startswith("before_") or key in ("same_outcome", "recaptured"):
                    continue
                if key.startswith("after_"):
                    check(value == row["before_" + key[6:]], (k, key))
                elif key.endswith("_layout_sha256"):
                    check(value == row["before_" + key], (k, key))
                    if value != row[key]:
                        check(
                            not value
                            and row[key]
                            and row["before_" + key.split("_")[0]] == "UNKNOWN",
                            (k, key),
                        )
                elif key in {"entry_sha256", "bind_sha256"}:
                    check(value == row["before_" + key], (k, key))
                    check((value != row[key]) == bool(int(row["recaptured"])), (k, key))
                else:
                    check(value == row[key], (k, key))
            check(k not in main, k)
            main[k] = row
        check(not previous, suite)
    check(main.keys() == prior.keys(), "all tasks")
    layouts = unique(
        totals.get("native_layouts", []),
        lambda r: (r["suite"], r["task"], r["input"], r["mode"]),
    )
    for (*key, mode), receipt in layouts.items():
        row = main[tuple(key)]
        field = mode + "_layout_sha256"
        check(
            mode in ("inline", "modular")
            and row["after_" + mode] == "PASS"
            and row["after_" + mode + "_reason"] == "qcp_full_auto_passed"
            and re.fullmatch("[a-f0-9]{64}", row[field])
            and row["before_" + field] == row[field]
            == receipt["before_target_layout_sha256"] == receipt["after_target_layout_sha256"],
            (key, mode, "native target layout"),
        )
    for kind in ("C", "callback"):
        subset = [
            r for r in main.values() if r["suite"] == "qcp" and r["entry"] == kind
        ]
        check(totals[kind] == study.summary(subset), kind)
    subset = [r for r in main.values() if r["external_cohort"]]
    check(
        totals["external_cohort"] == study.summary(subset, whole_jobs=False), "cohort"
    )
    return totals, main


def verify_repeat(data, series, main, first):
    other, runs = main_results(data, series, repeat=True)
    check(other["binary_sha256"] == first["binary_sha256"]
          and other["policies"] == first["policies"]
          and other["timing"][0] == first["timing"][0], "repeat policy")
    for label, suffix in (("open_vcs", "vcs"), ("reverse_vcs", "reverse")):
        path = data / "paper/evidence" / f"{series}-repeat-{suffix}.csv"
        with path.open() as fp:
            rows = list(csv.DictReader(fp))
        check(other[label] == {"counts": vc_transitions.summary(rows),
                               "csv_sha256": sha(path)}, path)
    counts, both = Counter(), 0
    for key, row in main.items():
        trial = runs[key]
        for k in ("source_sha256", "main_sha256", "entry_sha256", "bind_sha256", "limits"):
            check(row[k] == trial[k], (key, k))
        if row["after_complete"] and trial["after_complete"]:
            check(row["after_outcome_sha256"] == trial["after_outcome_sha256"], key)
            both += 1
        counts[row["after_paired"] + "/" + trial["after_paired"]] += 1
    return {"joint": counts, "matching_exits": both, "timing": other["timing"][1]}


def scalar_control(evidence, calls, binaries, series="streams"):
    from tools.benchmark import scalar_ablation as scalar

    baseline = PREVIOUS[series]
    source = scalar.EVIDENCE.with_name(f"{baseline}-automation.json")
    trial = read(evidence / ("streams-scalars.json" if series == "streams" else "observers-ablation.json"))
    expected = scalar.selected(read(source), calls)
    check(trial.get("baseline", "modules") == baseline and trial["cohort_sha256"] == sha(source)
          and [trial["prior_binary_sha256"], trial["binary_sha256"]] == binaries
          and trial["tables_sha256"] == [
              sha(ROOT / folder / f"{baseline}.csv") for folder in study.SUITES.values()
          ], "scalar cohort")
    check(trial["processes"] == 2 * len(expected) == 2 * len(trial["inputs"]), "processes")
    for i, (key, row) in enumerate(zip(expected, trial["inputs"])):
        check(key == tuple(row[f] for f in ("suite", "task", "input"))
              and row["prior"] == expected[key]
              and row["order"] == list(scalar.sequence(i)), key)
        for k in ("source_sha256", "main_sha256", "entry_sha256", "bind_sha256", "runtime_sha256"):
            check(row[k] == calls[key][k], (key, k))
        check("/".join(str(row["limits"][k]) for k in (
            "loop_unroll_limit", "call_depth_limit", "timeout_seconds"
        )) == calls[key]["limits"], key)
        check(not row["off"]["guard_vcs"] and not row["off"]["recorded_proposals"], key)
        for arm in scalar.ARMS:
            obs = row[arm]
            if series == "observers":
                check(obs["disabled_queries"] == obs["disabled_preparations"] == int(arm == "off"), key)
                if arm == "off":
                    check(not (obs["relation_proposals"] or obs["predicate_queries"]
                               or obs["predicate_answers"]), key)
            check(0 <= obs["checked_guard_vcs"] <= obs["guard_vcs"]
                  == sum(obs["guards_by_kind"].values()), key)
            if obs["status"] == "PASS":
                check(obs["vc_ready"] and not obs["remaining_unknown"]
                      and obs["guard_vcs"] == obs["checked_guard_vcs"], key)
    check(trial["summary"] == scalar.summarize(trial["inputs"]), "scalar timings")
    return trial["summary"]


def decode(rows):
    for row in rows:
        yield {
            k: (v == "True" if v in {"True", "False"} else v) for k, v in row.items()
        }


def verify_launched(rows, runs, costs):
    # Keep abnormal terminations in the cost comparison. Count the joint
    # duration once even when one function has several different inputs.
    stopped = {"no_cn", "instrument_failed", "compile_failed", "link_failed"}
    excluded = {
        t for (t, _), r in rows.items()
        if r["same_code"] != "True" or r["cn"] in stopped
    }
    expected = {k for k in rows if k[0] not in excluded}
    totals = Counter()
    for item in costs["matching_c_launches"]:
        k = item["task"], item["id"]
        check(k in expected, k)
        expected.remove(k)
        seconds = item["stage_seconds"]
        check(
            set(seconds) == {"instrument", "compile", "link", "execute"}
            and all(0 <= v < float("inf") for v in seconds.values()), k
        )
        totals.update(seconds)
    check(not expected, "missing matching launches")
    same = costs["cn_same_code_stage_seconds"]
    check(all(v <= same[k] + 1e-4 for k, v in totals.items()), "CN stage totals")
    for tag, arm in (("control", "before"), ("latest", "after")):
        seconds = sum(
            r[arm + "_job_seconds"] for (t, _), r in runs.items() if t not in excluded
        )
        check(round(seconds, 6) == costs[tag]["launched_job_seconds"], tag)


def verify_fe(base, folder, main, binaries, *, launches=False):
    keys = ("task", "id")
    rows = table(folder / "formaleval.csv", *keys)
    before = table(base / "formaleval.csv", *keys)
    runs = {(t, i): r for (s, t, i), r in main.items() if s == "fe"}
    check(rows.keys() == runs.keys() == before.keys(), "FormalEval population")
    for k, r in rows.items():
        for field in r:
            if not field.startswith(("control_", "latest_")):
                check(before[k][field] == r[field], (k, field))
        for field in ("main_sha256", "entry_sha256"):
            check(r[field] == runs[k][field], (k, field))
        for x, y in (("control", "before"), ("latest", "after")):
            for mode in study.MODES:
                check(r[x + "_" + mode] == runs[k][y + "_" + mode], (k, x, mode))
            check((r[x + "_complete"] == "True") == bool(runs[k][y + "_complete"]), k)
    links = table(folder / "links.csv", *keys)
    old_links = table(base / "links.csv", *keys)
    check(links.keys() == old_links.keys(), "link coverage")
    for k, r in links.items():
        for f in r.keys() & rows[k].keys():
            check(r[f] == rows[k][f], (k, f))
        for f in ("log_sha256", "unresolved_symbols"):
            check(r[f] == old_links[k][f], (k, f))
        overlap = set(r["unresolved_symbols"].split()) & set(
            r["external_calls"].split()
        )
        check(overlap == set(r["intersection"].split()), k)
    result = read(folder / "formaleval.json")
    if launches:
        verify_launched(rows, runs, result["costs"])
    arms = ("control", "latest")
    check(
        result["strata"] == comparison.summary(list(decode(rows.values())), arms),
        "FormalEval totals",
    )
    check(
        [result["costs"][m]["binary_sha256"] for m in arms] == binaries,
        "FormalEval executors",
    )
    return len(links)


def verify_pairs(base, folder, binary, *, fixed_capture):
    keys = ("pair_id", "case_id")
    old = table(
        base / ("legacy.csv" if fixed_capture else "coverage/legacy.csv"), *keys
    )
    new = table(folder / "legacy.csv", *keys)
    check(new.keys() == old.keys(), "paired CN inputs")
    changed = 0
    transitions = Counter()
    seen = {}
    for k, r in new.items():
        for f in (
            "group",
            "cn",
            "adapted",
            "same_code",
            "body_sha256",
            "main_sha256",
            "qcp_input_id",
            "origin",
        ):
            check(r[f] == old[k][f], (k, f))
        changed += int(r["entry_sha256"] != old[k]["entry_sha256"])
        transitions[old[k]["latest_paired"] + "/" + r["latest_paired"]] += 1
        record = {
            f: v
            for f, v in r.items()
            if f.startswith("latest_") or f in ("main_sha256", "entry_sha256")
        }
        check(seen.setdefault(r["qcp_input_id"], record) == record, k)
        if r["latest_paired"] == "PASS":
            check(
                r["latest_inline"] == r["latest_modular"] == "PASS"
                and r["latest_same_entry"] == r["latest_complete"] == "True"
                and r["latest_pending_effect_vcs"] == "False",
                k,
            )
    if fixed_capture:
        check(not changed, "changed paired captures")
    meta = read(folder / "legacy.json")
    check(meta["costs"]["latest"]["binary_sha256"] == binary, "CN comparison executor")
    rows = list(decode(new.values()))
    groups = {
        "all_reviewed": rows,
        "same_code": [r for r in rows if r["same_code"]],
        "original": [r for r in rows if r["origin"] == "original_cn"],
        "constructed": [r for r in rows if r["origin"] == "constructed_paired"],
        "without_native_verdict": [
            r for r in rows if r["cn"] not in comparison.DECIDED
        ],
    }
    check(
        meta["coverage"]
        == {name: coverage.describe(xs) for name, xs in groups.items()},
        "CN coverage",
    )
    check(
        meta["trials"]["outcomes"]
        == Counter(r["latest_paired"] for r in seen.values()),
        "distinct QCP calls",
    )
    return {
        "pairs": len(rows),
        "unique": len(seen),
        "recaptured": changed,
        "transitions": transitions,
    }


def verify_reuse(data, main, binary, series):
    counts = {}
    for label in ("sample", "reuse"):
        r = read(data / "paper/evidence" / (series + "-" + label + ".json"))
        if series in ("relations", "modules", "streams"):
            check(r["rocq_timeout_ms"] == 60000, "fixed budget for reuse measurements")
        if label == "sample":
            sample = r["sampling"]
            tasks, expected = effect_reuse.proof_sample(sample["jobs_per_suite"])
            check(
                tasks == r["tasks"] and expected == sample["populations"],
                "proof sample",
            )
        check(set(r["results"]) == set(r["tasks"]), "measured jobs")
        cases = 0
        for key, row in r["results"].items():
            check(row["provenance"]["binary_sha256"] == binary, key)
            for point in row["cases"]:
                entry = main[(*key.split("/"), point["id"])]
                for field in ("main_sha256", "entry_sha256"):
                    check(entry[field] == point[field], (key, field))
                cases += 1
        counts[label] = cases
        if series == "streams" and label == "sample":
            check(r["schema"] == "tespec-reuse-workload/v1", "time series")
            check(r["summary"] == effect_reuse.timed_series(r["samples"]), "all reuse trials")
            continue
        check(
            [x["enabled"] for x in r["samples"]] == [False, True, True, False],
            "reversed order",
        )
        for enabled, mode in enumerate(("disabled", "enabled")):
            samples = [x for x in r["samples"] if x["enabled"] == bool(enabled)]
            stats = r["summary"][mode]
            check(
                all(x["coqc"] == stats["coqc"] for x in samples), "same compiler counts"
            )
            for measurement in ("wall_seconds", "cpu_seconds"):
                check(
                    stats["median_" + measurement]
                    == median(x[measurement] for x in samples),
                    measurement,
                )
            check(
                stats["auxiliary_compiles"]
                == sum(
                    stats["coqc"].get(k, 0)
                    for k in ("definition", "proof_library", "namespace_probe")
                ),
                "auxiliary compiles",
            )
        check(len({x["coqc"]["goal"] for x in r["samples"]}) == 1, "goal count")
        initial = data / "paper/evidence" / f"{series}-{label}-initial.json"
        if initial.exists():
            rejected = read(initial)
            check(rejected["rocq_timeout_ms"] == r["rocq_timeout_ms"], "repeat budget")
            attempts = rejected["samples"]
            check(len({x["scripts_sha256"] for x in attempts}) == 1, "different scripts")
            check(len({x["scripts_and_outcomes_sha256"] for x in attempts}) > 1,
                  "missing discrepancy")
            for first, repeated in zip(attempts, r["samples"], strict=True):
                check(first["enabled"] == repeated["enabled"]
                      and first["results_sha256"] == effect_reuse.digest(r["results"])
                      and sum(first["outcomes"].values()) == repeated["coqc"]["goal"],
                      "incomparable repeat")
    return counts


def verify_projection(evidence, forward, baseline_binary):
    """Bind each timed query to its baseline goal, roots and context."""
    from tools.benchmark.guard_study import (
        DEFAULT_ROCQ_TIMEOUT_MS,
        split_summary,
        summarize,
    )

    data = read(evidence / "relations-projection.json")
    check(data["baseline_binary_sha256"] == baseline_binary, "projection executor")
    check(data["timeout_ms"] == DEFAULT_ROCQ_TIMEOUT_MS, "projection budget")
    rows = data["batches"]
    check(rows and data["summary"] == summarize(rows), "projection results")
    check(
        data["cohort_sha256"]
        == study.digest([{k: v for k, v in r.items() if k != "runs"} for r in rows]),
        "projection workload",
    )
    for batch in rows:
        for idx, identity, roots in zip(
            batch["indices"], batch["identities"], batch["roots"], strict=True
        ):
            key = (*batch["arm"], str(idx))
            parent = forward[key]
            check(
                parent["before_identity"] == identity
                and parent["kind"] == batch["kind"]
                and parent["original_goal_sha256"] == batch["goal_sha256"]
                and parent["roots"].split() == roots,
                key,
            )
    split = read(evidence / "relations-split.json")
    check(all(split[k] == data[k] for k in (
        "cohort_sha256", "baseline_binary_sha256", "timeout_ms"
    )), "split batch workload")
    check(study.digest([
        {k: v for k, v in r.items() if k != "runs"} for r in split["batches"]
    ]) == data["cohort_sha256"], "split query order")
    check(split_summary(split["batches"], split["width"]) == split["summary"], "split totals")
    load = read(evidence / "relations-load.json")
    goals = load["goals"]
    check(set(goals) == {b["goal_sha256"] for b in rows}, "load only population")
    check(load["limit_seconds"] == 120 and load["repeats"] > 0, "load limits")
    for h, item in goals.items():
        check(item["bytes"] > 0 and item["vcs"] > 0, h)
        check(len(item["seconds"]) == load["repeats"]
              and all(0 < t <= load["limit_seconds"] for t in item["seconds"]), h)
    return {
        **data["summary"], "split": split["summary"],
        "load_medians": {k: median(x["seconds"]) for k, x in goals.items()},
    }



def verify_guards(evidence, calls, binary, series="streams"):
    """Check the joint ledger and reselect both mutation controls."""
    from tools.benchmark import projection_controls as guards

    data = read(evidence / f"{series}-projections.json")
    check(data["binary_sha256"] == binary, "projection binary")
    rows = data["inputs"]
    keys = {(*key, arm) for key in calls for arm in guards.MODES}
    for r in rows:
        key = (*r["task"].split("/"), r["input"])
        m = r["mode"]
        keys.remove((*key, m))
        case = calls[key]
        check(r["entry"] == case["entry"] and r["bind_sha256"] == case["bind_sha256"], key)
        check(r["status"] == case["after_" + m], key)
        if "guards" not in r:
            continue
        for k in ("main_sha256", "entry_sha256"):
            check(r[k] == case[k], (key, k))
        vcs = unique(r["guards"], lambda g: g["guard_vc"])
        checked = 0
        for i, g in vcs.items():
            check(0 <= i < r["original_vcs"], (key, i))
            if not g["roots"]:
                # An interrupted execution can log a proposal before the
                # generator emits its proof root. This is never a proof.
                check(r["status"] == g["status"] == "UNKNOWN"
                      and case["after_" + m + "_reason"] == "incomplete_symbolic_execution"
                      and "goal_sha256" not in r and "context_sha256" not in r
                      and not {"certificate", "receipt_sha256", "proof_sha256"} & g.keys(),
                      (key, "unissued guard"))
                continue
            if g.get("certificate") == "KERNEL_CHECKED":
                for name in ("receipt", "proof", "compiler"):
                    check(len(g[name + "_sha256"]) == 64, (key, name))
                check(g["status"] == "VALID", (key, i))
                checked += 1
            else:
                check(r["status"] == g["status"] == "UNKNOWN"
                      and "certificate" not in g, (key, i))
        check(checked <= case["after_" + m + "_kernel_vcs"], key)
    check(not keys, "missing projection inputs")
    for mode in guards.MODES:
        subset = [r for r in rows if r["mode"] == mode]
        check(data["summary"][mode] == guards.summary(subset), mode)
        check(data["c_main"][mode] == guards.summary([r for r in subset if r["entry"] == "C"]), mode)
    domains = {"B", "Z"} if series == "streams" else {"B", "Z", "P", "R"}
    check(set(data["controls"]) == domains, "proposal domains")
    for kind, control in data["controls"].items():
        r, g = guards.select(rows, kind)
        for k in ("task", "input", "mode", "main_sha256", "entry_sha256", "bind_sha256"):
            check(control[k] == r[k], (kind, k))
        check(control["term"] == g["term"] and control["original"] == g["value"]
              and control["replacement"] != g["value"], "mutation")
        if kind in ("P", "R"):
            guards.verify_added_control(r, g, control, script_sha256=data["script_sha256"])
        changed = {x["guard_vc"] for x in control["mutant"]["guards"]
                   if x["term"] == g["term"] and x["value"] == control["replacement"]}
        check(changed and changed == set(control["mutated_guard_vcs"])
              and changed <= set(control["pending"]), "mutated guard")
        check(control["test_result"] == control["status"] == "UNKNOWN"
              and not control["complete"], "provisional verdict")
    return data["summary"]


def verify_c_drivers(evidence, folder, calls, binary, depth, series="streams"):
    """Replace the numeric fallbacks only in the all-C panel."""
    from hashlib import sha256

    from tools.benchmark.callback_study import ARCHIVE, adapt
    from tools.benchmark.depth_study import limited

    recovered = read(evidence / f"{series}-callbacks.json")
    check(recovered["binary_sha256"] == binary and recovered["without_hints"], "callback policy")
    check(recovered["archive_sha256"] == sha(ARCHIVE), "callback provenance")
    archive = read(ARCHIVE)
    check(recovered["commit"] == archive["commit"], "archive revision")
    old = unique(archive["inputs"], lambda r: r["id"])
    statuses = Counter()
    primary = {key: {m: row["after_" + m] for m in study.MODES}
               for key, row in calls.items() if row["entry"] == "C"}
    for r in recovered["inputs"]:
        k = (*r["task"].split("/"), r["input"])
        source = old.pop(r["id"])
        check(k == ("qcp", str(r["id"]), r["input"]) and calls[k]["entry"] == "callback", k)
        check(all(r[n] == v for n, v in source.items()), k)
        check(r["source_sha256"] == calls[k]["source_sha256"], k)
        code = adapt(ARCHIVE.parent, source)
        check(sha256(code.encode()).hexdigest() == r["main_sha256"], "callback driver")
        raw = json.dumps({f: r[f] for f in ("args", "memory")}, indent=2, ensure_ascii=False)
        check(sha256((raw + "\n").encode()).hexdigest() == r["entry_sha256"], "callback capture")
        check(r["args"][r["parameter"]] > 0, "code pointer")
        statuses[r["paired"]] += 1
        primary[k] = {"paired": r["paired"]}
        for m in study.MODES[:2]:
            check(r[m]["status"] in ("PASS", "FAIL", "UNKNOWN", "CRASH"), (k, m))
            if r[m]["error"]:
                check(r[m]["status"] == "UNKNOWN" and r[m]["reason"] == "no_concrete_candidate"
                      and r[m]["error"].startswith("unresolved logical inputs:"), (k, m))
            primary[k][m] = r[m]["status"]
    check(not old and primary.keys() == calls.keys() and statuses == recovered["paired"], "all C drivers")
    # Check that retrying all current depth failures selects exactly the
    # preregistered inputs, independent of which ones improved.
    bounded = {k for k, r in calls.items() if r["entry"] == "C" and limited(r, "after_")}
    extra = primary.copy()
    for r in depth["inputs"]:
        k = (*r["task"].split("/"), r["input"])
        bounded.remove(k)
        extra[k] = {m: r[m] for m in study.MODES}
    check(not bounded, "incomplete depth retry")
    fe = table(folder / "formaleval.csv", "task", "id")
    result = {}
    panels = {"C": primary, "C_then_retry": extra}
    if series in series_from("branches"):
        planned = panels["C_then_schedule"] = primary.copy()
        for r in read(evidence / f"{series}-scheduled.json")["inputs"]:
            k = (*r["task"].split("/"), r["input"])
            check(primary[k]["paired"] == "UNKNOWN", k)
            planned[k] = {m: r[m] for m in study.MODES}
    for label, panel in panels.items():
        stats = {m: Counter(item[m] for item in panel.values()) for m in study.MODES}
        tasks = {key[1] for key in panel if key[0] == "fe"}
        open_tasks = {key[1] for key, row in panel.items()
                      if key[0] == "fe" and row["paired"] not in ("PASS", "FAIL")}
        stats["fe_tasks"] = {"all_decided": len(tasks - open_tasks), "total": len(tasks)}
        if series in series_from("joint"):
            unclassified = {k[1] for k, row in panel.items()
                            if k[0] == "fe" and row["paired"] not in ("PASS", "FAIL", "INVALID")}
            stats["fe_tasks"]["all_classified"] = len(tasks - unclassified)
        for match in (True, False):
            subset = [(r, panel["fe", task, uid]["paired"]) for (task, uid), r in fe.items()
                      if (r["same_code"] == "True" if match else r["cn"] != "no_cn")]
            stats["matching" if match else "paired_fe"] = {
                "joint": Counter(x for _, x in subset),
                "with_native_verdict": Counter(x for r, x in subset if r["cn"] in ("PASS", "FAIL")),
                "with_diagnostic_verdict": Counter(x for r, x in subset if r["diagnostic"] in ("PASS", "FAIL")),
            }
        result[label] = stats
    return result


def verify_admissions(evidence, calls, binary, series="observers"):
    data = read(evidence / f"{series}-admissions.json")
    check(data["complete"] and data["binary_sha256"] == binary, "entry proof cohort")
    check(data["excluded_callbacks"] == sum(c["entry"] == "callback" for c in calls.values()),
          "callback count")
    counts = Counter()
    for suite, items in data["suites"].items():
        n = Counter(items)
        check(n["inputs"] == sum(k[0] == suite and r["entry"] == "C" for k, r in calls.items()), suite)
        check(n["proof_requests"] == n["proof_compilations"] + n["reused_requests"]
              and n["proof_compilations"] == n["owners_inline"] + n["owners_modular"]
              and n["reused_requests"] == n["consumers_inline"] + n["consumers_modular"]
              == n["same_input_reuses"] + n["other_input_reuses"] + n["ambiguous_input_reuses"]
              and n["both_admitted"] <= n["same_input_reuses"], suite)
        counts.update(n)
    check(counts == data["total"] and set(data["suites"]) == set(study.SUITES), "entry totals")
    if series in series_from("witnesses"):
        ledger = read(evidence / f"{series}-bindings.json")
        check(data["manifest_sha256"] == ledger["manifest_sha256"], "witness cohort")
        return {"receipts": counts}
    guards = read(evidence / "observers-projections.json")
    check(data["manifest_sha256"] == guards["manifest_sha256"], "guard cohort")
    trial = read(evidence / "observers-entry-cost.json")
    previous = read(ROOT / "paper/evidence/streams-reuse.json")
    check(trial["tasks"] == previous["tasks"] and trial["without_hints"]
          and trial["dependency_reuse"] and trial["workers"] == 1
          and trial["fresh_process_per_arm"] and trial["rocq_timeout_ms"] == 60000,
          "entry sharing design")
    attempts = {}
    for task in trial["tasks"]:
        result = trial["results"][task]
        provenance = result["provenance"]
        check(provenance["binary_sha256"] == binary, task)
        for case in result["cases"]:
            k = (*task.split("/"), case["id"])
            c = calls[k]
            check(c["source_sha256"] == provenance["source_sha256"]
                  and c["entry_sha256"] == case["entry_sha256"]
                  and c["main_sha256"] == case["main_sha256"], k)
            for arm in study.MODES[:2]:
                if script := case[arm].get("entry_script_sha256"):
                    attempts[task, case["id"], arm] = script
    for run in trial["samples"]:
        check({(r["task"], r["input"], r["arm"]): r["script"] for r in run["entries"]}
              == attempts, "entry proof identities")
    check(trial["summary"] == effect_reuse.entry_cost(trial["samples"]), "entry timing")
    return {"receipts": counts, "cost": trial["summary"]}


def verify_replays(data, base, folder, calls, binary, series):
    """Cross-check the controls against the released input ledgers."""
    from tools.benchmark.automation import reopened_targets, summarize
    from tools.benchmark.depth_study import cohort
    from tools.benchmark.word_controls import summary

    evidence = data / "paper/evidence"
    diagnostics = read(evidence / f"{series}-automation.json")
    check(diagnostics["binary_sha256"] == binary, "diagnostic executor")
    check(summarize(calls, diagnostics["arms"]) == diagnostics["summary"], "open arms")
    keys = ("suite", "task", "input", "arm", "index")
    rev = evidence / f"{series}-reverse.csv"
    reverse = table(rev, *keys)
    counts = vc_transitions.summary(list(reverse.values()))
    meta = read(evidence / f"{series}.json")
    check(meta["reverse_vcs"] == {"csv_sha256": sha(rev), "counts": counts}, rev)
    check(
        Counter(
            (*key[:4], row["kind"])
            for key, row in reverse.items()
            if calls[key[:3]]["after_paired"] == "UNKNOWN"
        )
        == Counter({
            (*(r[k] for k in keys[:4]), kind): count
            for r in diagnostics["arms"]
            for kind, count in r["queries"].items()
        }),
        "open queries by input, arm and kind",
    )
    forward = table(evidence / f"{series}-vcs.csv", *keys)
    check(
        {key: r["before_identity"] for key, r in reverse.items() if r["result"] == "UNKNOWN"}
        == {key: r["after_identity"] for key, r in forward.items() if r["result"] == "UNKNOWN"},
        "unchanged open queries",
    )
    baseline = PREVIOUS[series]
    previous = ROOT / "paper/evidence"
    if baseline in REVERSE_SERIES:
        # Last round's unresolved ledger must be precisely the cohort
        # studied in the forward direction, including absent/changed VCs.
        prior = table(previous / f"{baseline}-reverse.csv", *keys)
        check(prior.keys() == forward.keys(), "baseline open query population")
        for key, row in prior.items():
            for field in ("before_identity", "original_goal_sha256", "before_local",
                          "kind", "roots", "reason"):
                check(row[field] == forward[key][field], (key, field))
    retry_path = previous / f"{baseline}-repeat.csv"
    earlier_repeat = (
        table(retry_path, *keys)
        if baseline not in REVERSE_SERIES or retry_path.exists() else {}
    )
    recovered = 0
    proofs = Counter()
    for key, row in reverse.items():
        check(calls[key[:3]]["after_" + key[3]] == "UNKNOWN", key)
        if row["proof_sha256"]:
            proofs[key[:4]] += 1
        if row["result"] == "ABSENT" and key in earlier_repeat:
            old = earlier_repeat[key]
            check(old["after_identity"] == row["before_identity"], key)
            check(old["result"] == "UNKNOWN", key)
            recovered += 1
    for key, n in proofs.items():
        check(n <= calls[key[:3]]["before_" + key[3] + "_kernel_vcs"], key)
    repeated = diagnostics.get("repeated", [])
    if (series == "observers" or series in series_from("bridges")) and any(
        a.get("timeout_after_proof") for a in diagnostics["arms"]
    ):
        check(diagnostics.get("entry_repeats"), "missing repeat after checked entry")
    if repeats := diagnostics.get("entry_repeats"):
        from tools.benchmark.automation import audit_entry_repeats

        check(audit_entry_repeats(diagnostics["arms"], calls, repeats["inputs"])
              == repeats["targets"], "entry repeat cohort")
    if series in series_from("witnesses") and reopened_targets(rev):
        check("repeated" in diagnostics, "missing replays of previously proved goals")
    if "repeated" in diagnostics:
        targets = reopened_targets(rev)
        for item in repeated:
            key = tuple(item[k] for k in keys)
            old = targets.pop(key)
            check(item["identity"] == old["before_identity"], key)
            check(item["result"] in {"VALID", "UNKNOWN"}, key)
            if item["result"] == "VALID":
                check(len(item["proof_sha256"]) == 64, key)
        check(not targets, "all reopened proofs")
    if series in series_from("observers"):
        from tools.benchmark.depth_study import limited

        selected = {(f"{suite}/{task}", uid): row for (suite, task, uid), row in calls.items()
                    if row["entry"] == "C" and limited(row, "after_")}
    else:
        selected = cohort()
    depth = read(evidence / f"{series}-depth.json")
    check(depth["binary_sha256"] == binary and depth["factor"] > 1, "depth trial")
    check(depth["paired"] == Counter(r["paired"] for r in depth["inputs"]), "depth counts")
    timed = set()
    for row in depth["inputs"]:
        task, uid = row["task"], row["input"]
        old = selected.pop((task, uid))
        current = calls[(*task.split("/"), uid)]
        for field in ("main_sha256", "source_sha256", "entry_sha256"):
            check(row[field] == current[field] == old[field], (task, uid, field))
        limits = (row["original_limit"], row["call_depth_limit"], row["timeout_seconds"])
        check("/".join(map(str, limits)) == old["limits"] == current["limits"], task)
        check(row["trial_limit"] == row["original_limit"] * depth["factor"], task)
        check(row["entry_errors"].keys() <= set(study.MODES[:2]), task)
        if series in series_from("streams"):
            check(set(row["checks"]) == set(study.MODES[:2]), task)
            for audit in row["checks"].values():
                check(len(audit["report_sha256"]) == 64 and all(
                    isinstance(n, int) and n > 0 for n in audit["vcs"].values()
                ), task)
                if row["paired"] == "PASS":
                    check(audit["vcs"] and all(
                        k.endswith("/VALID") for k in audit["vcs"]
                    ), task)
        if row["job_seconds"] is not None:
            check(row["job_seconds"] > 0 and task not in timed, task)
            timed.add(task)
        if row["paired"] == "PASS":
            check(row["complete"] and row["inline"] == row["modular"] == "PASS", task)
    check(not selected and timed == {r["task"] for r in depth["inputs"]}, "depth inputs")
    if series in series_from("witnesses"):
        from tools.benchmark import binding_evidence
        from tools.benchmark.automation import joint_blockers

        ledger = read(evidence / f"{series}-bindings.json")
        check(ledger["binary_sha256"] == binary, "binding executor")
        checked = binding_evidence.summarize(ledger["inputs"], calls)
        check(checked == ledger["summary"], "binding summary")
        return {
            "bindings": checked,
            "budget": verify_schedule(evidence, binary, calls, depth, series),
            "binding_refutations": verify_rejections(evidence, binary, calls, series),
            "reopened_repeat": Counter(item["result"] for item in repeated),
            "admissions": verify_admissions(evidence, calls, binary, series),
            "drivers": verify_c_drivers(evidence, folder, calls, binary, depth, series),
            "joint_blockers": joint_blockers(
                calls, diagnostics["arms"], read(evidence / f"{series}-callbacks.json")["inputs"],
                ledger=reverse if series in series_from("branches") else None,
            ),
            "currently_open_vcs": counts,
            "open_driver_arms": len(diagnostics["arms"]),
            "depth_trial": depth["paired"],
            **verify_entry_queries(evidence, series, calls, meta),
        }
    words = read(evidence / f"{series}-words.json")
    check(summary(words["inputs"]) == words["summary"], "proposal counts")
    checked = set()
    for row in words["inputs"]:
        k = (*row["task"].split("/"), row["input"])
        original = calls[k]
        check(k not in checked and row["binary_sha256"] == binary, k)
        checked.add(k)
        for field in ("main_sha256", "entry_sha256"):
            check(original[field] == row[field], (k, field))
        check(row["inline"] == original["after_inline"], k)
        if "control" in row:
            guards = row["guards"]
            check(
                row["inline"] == "PASS"
                and original["after_complete"] == 1
                and 0 < row["control"]["round"] <= row["requests"] <= 4
                and 0 < len(guards) <= original["after_inline_kernel_vcs"]
                and len({g["index"] for g in guards}) == len(guards)
                and all(g["roots"] and len(g["proof"]) == 64 for g in guards),
                (k, "proposal proof coverage"),
            )
    pairs = []
    for directory in (base, folder):
        pairs.append({
            "entry_" + r["qcp_input_id"]: r
            for r in table(directory / "legacy.csv", "pair_id", "case_id").values()
        })
    owned = read(evidence / f"{series}-owned.json")
    prior_replays = {}
    if baseline in REVERSE_SERIES:
        prior_replays = unique(
            read(previous / f"{baseline}-owned.json")["evidence"],
            lambda r: (r["id"], r["arm"]),
        )
    ids = set()
    for row in owned["evidence"]:
        uid, arm = row["id"], row["arm"]
        check((uid, arm) not in ids, "duplicate entry replay")
        ids.add((uid, arm))
        if prior_view := prior_replays.get((uid, arm)):
            for field in ("entry_proof_sha256", "replay_goal_sha256"):
                check(row["before_" + field] == prior_view[field], (uid, field))
            for field in ("source_sha256", "driver_sha256", "original_goal_sha256",
                          "owned_cells", "frame_cells", "checks", "annotation_policy"):
                check(row[field] == prior_view[field], (uid, field))
        else:
            check("before_replay_goal_sha256" not in row, (uid, "unlinked prior replay"))
        for tag, group in zip(("before", "after"), pairs):
            original = group[uid]
            for field in ("main_sha256", "entry_sha256"):
                check(row[field] == original[field], (uid, field))
            check(row[tag] == original["latest_" + arm], (uid, arm))
            check(row["paired_" + tag] == original["latest_paired"], uid)
        check(
            row["original_goal_sha256"] != row["replay_goal_sha256"]
            and len(row["entry_proof_sha256"]) == 64
            and row["original_open_roots"] and row["replay_vcs"]
            and "call_vc" in row["checks"],
            uid,
        )
    check(owned["verified"] == len(ids), "owned replay count")
    projection = {}
    if series in ("relations", "modules", "streams", "observers"):
        if series == "relations":
            projection["projection"] = verify_projection(
                evidence, forward, meta["binary_sha256"][0]
            )
        if series == "streams":
            from tools.benchmark import projection_origins, projection_study

            sliced = read(evidence / "streams-slicing.json")
            check(sliced["binary_sha256"] == meta["binary_sha256"][0], "slicing binary")
            projection["slicing"] = projection_study.audit_compact(sliced)
            projection["scalar_ablation"] = scalar_control(evidence, calls, meta["binary_sha256"])
            origins = read(evidence / "streams-origins.json")
            projection["origins"] = projection_origins.audit(origins)
            check([origins[m]["binary_sha256"] for m in ("study", "final")]
                  == meta["binary_sha256"], "declaration audit executor")
            plans = {tuple(r["arm"]): r for r in sliced["arms"]}
            for r in origins["study"]["rows"]:
                plan = plans.pop(tuple(r["arm"]))
                check((r["goal_sha256"], r["manifest_sha256"], r["projected_sha256"])
                      == (plan["goal"], plan["manifest"], plan["projection"]["source_sha256"]),
                      "declaration audit identity")
            check(not plans, "incomplete declaration audit")
            for r in origins["final"]["rows"]:
                *key, arm = r["arm"]
                check(arm in study.MODES[:2] and calls[tuple(key)]["after_" + arm + "_kernel_vcs"],
                      r["arm"])
        if series == "observers":
            projection["admissions"] = verify_admissions(evidence, calls, binary)
            projection["adaptive_ablation"] = scalar_control(evidence, calls, meta["binary_sha256"], series)
            projection["entry_repeats"] = diagnostics.get("entry_repeats", {}).get("targets", {})
        if series in ("streams", "observers"):
            from tools.benchmark.automation import joint_blockers

            projection["projected_calls"] = verify_guards(evidence, calls, binary, series)
            projection["drivers"] = verify_c_drivers(evidence, folder, calls, binary, depth, series)
            projection["joint_blockers"] = joint_blockers(
                calls, diagnostics["arms"], read(evidence / f"{series}-callbacks.json")["inputs"]
            )
        if series == "modules":
            from tools.benchmark import module_study

            shared = read(evidence / "modules-sharing.json")
            check(shared["binary_sha256"] == meta["binary_sha256"][0]
                  and shared["group_ms"] == 20000, "module study setup")
            stats = module_study.summarize(shared["arms"], forward)
            check(stats == shared["summary"], "declaration reuse")
            projection["declarations"] = stats
        projection.update(verify_entry_queries(evidence, series, calls, meta))
    return {
        **projection,
        "recovered_from_prior_repeat": recovered,
        "currently_open_vcs": counts,
        "reopened_repeat": Counter(item["result"] for item in repeated),
        "open_driver_arms": len(diagnostics["arms"]),
        "depth_trial": depth["paired"],
        "proposal_controls": words["summary"],
        "entry_replays": len(ids),
    }


def verify_branches(data, folder, calls, totals):
    from tools.benchmark import guard_study, zero_study

    evidence = data / "paper/evidence"
    old, new = totals["binary_sha256"]
    finite = read(evidence / "branches-finite.json")
    groups = finite["batches"]
    check(finite["baseline_binary_sha256"] == old
          and finite["timeout_ms"] == guard_study.DEFAULT_ROCQ_TIMEOUT_MS
          and finite["summary"] == guard_study.summarize(groups, finite=True)
          and finite["cohort_sha256"] == study.digest([
              {k: v for k, v in g.items() if k != "runs"} for g in groups
          ]), "finite control")
    forward = table(evidence / "branches-vcs.csv", "suite", "task", "input", "arm", "index")
    for g in groups:
        for i, index in enumerate(g["indices"]):
            r = forward[(*g["arm"], str(index))]
            check(g["identities"][i] == r["before_identity"]
                  and " ".join(g["roots"][i]) == r["roots"]
                  and g["kind"] == r["kind"]
                  and g["goal_sha256"] == r["original_goal_sha256"], "foreign query")

    zero = read(evidence / "branches-zero.json")
    check(zero["binary_sha256"] == new
          and zero["manifest_sha256"] == read(evidence / "branches-admissions.json")["manifest_sha256"]
          and zero["summary"] == zero_study.summarize(zero["inputs"]), "result-bit replay")
    queries = table(evidence / "branches-queries.csv", "suite", "task", "input", "arm")
    for row in zero["inputs"]:
        key = tuple(row["arm"])
        query, case = queries[key], calls[key[:3]]
        check(case["after_" + key[3]] == row["status"]
              and int(case["limits"].split("/")[-1]) == row["timeout_seconds"]
              and query["after_goal"] == row["goal_sha256"], key)
        for run in row["runs"]:
            if run["enabled"] and not run["timeout"]:
                check(run["vcs"] == int(query["after_vcs"])
                      and run["paths"] == int(query["after_return_paths"]), key)

    return {"finite": finite["summary"], "zero": zero["summary"]}


def verify_requests(data, calls, binary, series):
    from tools.benchmark import paired_requests

    evidence = data / "paper/evidence"
    ledger = read(evidence / f"{series}-requests.json")
    entries = read(evidence / f"{series}-admissions.json")
    summary = paired_requests.audit(ledger)
    ordinary = {k for k, row in calls.items() if row["entry"] == "C"}
    check(ledger["binary_sha256"] == entries["binary_sha256"] == binary
          and ledger["manifest_sha256"] == entries["manifest_sha256"]
          and ledger["excluded_callbacks"] == len(calls) - len(ordinary), "request origin")
    for item in ledger["inputs"]:
        key = (*item["task"].split("/"), item["id"])
        check(key in ordinary and all(item[m] == calls[key]["after_" + m] for m in study.MODES),
              "shared request outcomes")
        ordinary.remove(key)
    check(not ordinary, "request panel")
    return summary


def verify_cli(file, cohort, binary):
    from tools.benchmark import cli_depth
    cli = read(file)
    check(cli["cohort_sha256"] == sha(cohort) and cli["binary_sha256"] == binary
          and set(cli["job_seconds"]) == {r["task"] for r in cli["inputs"]}
          and all(t > 0 for t in cli["job_seconds"].values()), "CLI replay provenance")
    replay = cli_depth.audit(cli["inputs"], read(cohort))
    check(cli["summary"] == replay, "CLI outcomes")
    return replay


def verify_request_cost(file, calls, binary):
    experiment = read(file)
    check(experiment["schema"] == "tespec-paired-request-cost/v1"
          and experiment["workers"] == 1 and experiment["fresh_process_per_arm"]
          and experiment["without_hints"] and experiment["repeats"] == 2
          and experiment["rocq_timeout_ms"] == 20000, "request cost protocol")
    selected = []
    for suite in ("fe", "qcp"):
        eligible, excluded = set(), set()
        for (s, task, _), row in calls.items():
            if s != suite:
                continue
            ok = row["entry"] == "C" and row["before_paired"] == "PASS" and (
                row["before_inline_kernel_vcs"] == row["before_modular_kernel_vcs"] == 1)
            (eligible if ok else excluded).add(s + "/" + task)
        selected += sorted(eligible - excluded, key=lambda t: sha256(t.encode()).digest())[:3]
    check(experiment["tasks"] == selected and set(experiment["results"]) == set(selected),
          "control selected from prior kernel decisions")
    for task, job in experiment["results"].items():
        check(job["provenance"]["binary_sha256"] == binary, "control executor")
        todo = {k for k in calls if "/".join(k[:2]) == task}
        for c in job["cases"]:
            key = (*task.split("/"), c["id"])
            check(key in todo and c["same_entry"] and
                  all(c[f] == calls[key][f] for f in ("main_sha256", "entry_sha256")), key)
            todo.remove(key)
        check(not todo, "omitted control input")
    cost = effect_reuse.request_cost(experiment["samples"])
    check(cost == experiment["summary"], "request cost accounting")
    return cost["times"]


def verify_sharing(data, calls, binary):
    from tools.benchmark import literal_audit, receipt_replay

    evidence = data / "paper/evidence"
    summary = verify_requests(data, calls, binary, "sharing")
    times = verify_request_cost(evidence / "sharing-cost.json", calls, binary)
    prior = ROOT / "paper/evidence"
    replay = verify_cli(evidence / "sharing-cli.json", prior / "closure-depth.json", binary)
    literals = literal_audit.verify(
        read(prior / "literal-audit.json"), read(evidence / "sharing-rejections.json"),
        read(prior / "closure.json")["binary_sha256"][0],
    )
    return {
        "requests": summary, "request_cost": times, "cli": replay,
        "archived_proofs_rechecked": receipt_replay.audit(
            read(evidence / "sharing-replay.json"), evidence / "sharing-reverse.csv"
        ),
        "conditional_entry_refutations": literals,
    }


def verify_interpretations(evidence, calls, binary, series):
    """Rebuild the two model queries for each recorded original root."""
    from tools.benchmark.extern_sensitivity import program

    path = evidence / f"{series}-reverse.csv"
    data = read(evidence / f"{series}-extern-sensitivity.json")
    groups = {}
    with path.open() as f:
        for row in csv.DictReader(f):
            key = tuple(row[k] for k in ("suite", "task", "input", "arm"))
            groups.setdefault(key, []).append(row)
    check(data["schema"] == "tespec-extern-sensitivity/v1"
          and data["ledger_sha256"] == sha(path) and data["binary_sha256"] == binary
          and data["open_queries"] == sum(map(len, groups.values())), "model ledger")
    counts = Counter(probed_queries=0, probed_roots=0, sensitive_roots=0)
    for b in data["batches"]:
        key = (*b["task"].split("/"), b["input"], b["arm"])
        case = calls[key[:3]]
        rows = sorted(groups.pop(key), key=lambda r: int(r["index"]))
        queries = [{"index": int(r["index"]), "kind": r["kind"],
                    "identity": r["before_identity"], "roots": r["roots"].split()}
                   for r in rows]
        roots = list(dict.fromkeys(root for q in queries for root in q["roots"]))
        script, _ = program(roots)
        check(b["queries"] == queries and b["assumptions"] == []
              and all(b[k] == case[k] for k in ("main_sha256", "entry_sha256"))
              and all(r["original_goal_sha256"] == b["goal_sha256"] for r in rows)
              and b["proof_program_sha256"] == sha256(script.encode()).hexdigest()
              and all(root in roots and {v["holds"], v["refuted"]} == {0, 1}
                      for root, v in b["witnesses"].items()), (key, "model query"))
        counts.update(probed_queries=len(rows), probed_roots=len(roots),
                      sensitive_roots=len(b["witnesses"]))
    check(len(groups) == sum(data["excluded_input_arms"].values())
          and all(data[k] == n for k, n in counts.items()), "model counts")
    return counts


def verify_joint(data, calls, binary, series):
    """Compare full concrete observations, independently of the VC verdicts."""
    exits = Counter()
    for key, row in calls.items():
        for side in ("before", "after"):
            completed = row[side + "_complete"]
            outcome = row[side + "_outcome_sha256"]
            check((completed == 0 and not outcome)
                  or (completed == 1 and re.fullmatch(r"[a-f0-9]{64}", outcome)),
                  (key, side, "return and final heap"))
        if row["before_complete"] and row["after_complete"]:
            check(row["before_outcome_sha256"] == row["after_outcome_sha256"]
                  and row["same_outcome"] == "True", (key, "changed observation"))
            exits["unchanged"] += 1
        elif row["after_complete"]:
            exits["new"] += 1
        elif row["before_complete"]:
            exits["lost"] += 1
    evidence = data / "paper/evidence"
    return {
        "requests": verify_requests(data, calls, binary, series),
        "exits": exits,
        "request_cost": verify_request_cost(evidence / f"{series}-cost.json", calls, binary),
        "cli": verify_cli(evidence / f"{series}-cli.json", evidence / f"{series}-depth.json", binary),
    }


def verify_closure(data, totals):
    from tools.benchmark import checkpoint_study, literal_audit, receipt_replay

    old = totals["binary_sha256"][0]
    previous = ROOT / "paper/evidence"
    evidence = data / "paper/evidence"
    checkpoints = checkpoint_study.audit(
        read(evidence / "closure-checkpoints.json"), previous / "branches-reverse.csv", old
    )
    literals = literal_audit.verify(
        read(evidence / "literal-audit.json"), read(evidence / "closure-rejections.json"), old
    )
    replayed = receipt_replay.audit(
        read(evidence / "closure-replay.json"), evidence / "closure-reverse.csv"
    )
    return {
        "checkpoints": checkpoints,
        "conditional_entry_refutations": literals,
        "archived_proofs_rechecked": replayed,
    }


def verify_safety(folder):
    legacy = table(folder / "legacy.csv", "pair_id", "case_id")
    original = table(ROOT / "benchmark/cn-qcp/replay/comparison.csv", "pair_id", "case_id")
    audit = read(folder / "legacy.json")["original_safety"]
    targets = {k for k, row in legacy.items() if row["latest_paired"] == "CRASH"}
    hashes = set()
    categories = Counter()
    for r in audit["rows"]:
        k = r["pair_id"], r["case_id"]
        check(k in targets and all(str(r[f]) == legacy[k][f] for f in coverage.safety.FIELDS)
              and r["harness_sha256"] == original[k]["original_harness_sha256"]
              and r["clang_sha256"] == original[k]["clang_sha256"], k)
        targets.remove(k)
        hashes.add(r["harness_sha256"])
        if r["runtime_errors"]:
            check(r["ubsan_exit"], k)
            categories["runtime"] += 1
        elif r["warnings"]:
            categories["static"] += 1
        else:
            categories["neither"] += 1
    check(not targets and len(hashes) == audit["distinct_harnesses"], "safety controls")
    return categories


def verify_schedule(evidence, binary, calls, depth, series):
    from tools.benchmark.depth_study import fits

    run = read(evidence / f"{series}-scheduled.json")
    check(run["binary_sha256"] == binary and run["factor"] == depth["factor"],
          "different retry configuration")

    def keyed(rows):
        return unique(rows, lambda r: (*r["task"].split("/"), r["input"]))

    uniform, plan, subset = (keyed(rows) for rows in (depth["inputs"], run["plan"], run["inputs"]))
    check(uniform.keys() == plan.keys(), "missing retry estimates")
    for key, estimate in plan.items():
        case, original = calls[key], uniform[key]
        check(estimate["entry_sha256"] == case["entry_sha256"]
              and estimate["timeout_seconds"] == original["timeout_seconds"], key)
        for mode, arm in estimate["arms"].items():
            check(arm["status"] == case["after_" + mode]
                  and arm["reason"] == case["after_" + mode + "_reason"], key)
        check(fits(estimate["arms"], run["factor"], estimate["timeout_seconds"])
              == estimate["selected"] == (key in subset), key)
    check(subset.keys() <= plan.keys(), "unplanned retry")
    jobs = set()
    for key, run_row in subset.items():
        for k in ("main_sha256", "source_sha256", "entry_sha256", "original_limit",
                  "trial_limit", "call_depth_limit", "timeout_seconds"):
            check(run_row[k] == uniform[key][k], (key, k))
        check(set(run_row["checks"]) == set(study.MODES[:2]), key)
        if run_row["paired"] == "PASS":
            check(run_row["complete"] and run_row["inline"] == run_row["modular"] == "PASS", key)
            for item in run_row["checks"].values():
                check(len(item["report_sha256"]) == 64 and item["vcs"]
                      and all(k.endswith("/VALID") and n > 0 for k, n in item["vcs"].items()), key)
        if run_row["job_seconds"] is not None:
            check(key[:2] not in jobs and run_row["job_seconds"] > 0, key)
            jobs.add(key[:2])
    check(jobs == {k[:2] for k in subset}
          and run["paired"] == Counter(r["paired"] for r in subset.values()), "scheduled retry totals")
    return {
        "attempted": len(subset), "paired": run["paired"],
        "scheduled_seconds": sum(r["job_seconds"] or 0 for r in subset.values()),
        "uniform_seconds": sum(r["job_seconds"] or 0 for r in uniform.values()),
        "same_decisions": all(r["paired"] == subset.get(k, {}).get("paired", "UNKNOWN")
                              for k, r in uniform.items()),
    }


def verify_input_exclusion(case, row, old, bind, *, retained, series):
    """Rebuild the observed-word proof request from the public example.

    The previous receipt rejects one instantiation. The new proof must
    additionally reject the weaker entry with the binding equalities removed.
    A repeat of the original script cannot justify excluding the whole input.
    """
    from spectest.auto_entry_domain import _ARRAY, _TACTICS, build_input_program
    from spectest.auto_original_arm import _ground_support
    from spectest.certificates import ASSUMPTION_IDENTITIES
    from spectest.concrete_memory import _WIDTH
    from tools.benchmark.projection_controls import archived_tactics

    key = row["task"], row["input"]
    earlier = "INVALID" if retained else "UNKNOWN"
    earlier_reason = "input_violates_require" if retained else "concrete_entry_unavailable"
    check(case["entry"] == "C" and case["before_paired"] == earlier
          and not case["before_complete"] and case["after_paired"] == "INVALID"
          and case["after_reason"] == "inline_input_violates_require"
          and not any(case["after_" + f] for f in (
              "complete", "same_entry", "effects", "pending", "candidate_return",
              "guarded_return_conflicts", "frame", "validation", "outcome_sha256"))
          and set(row["admission_reasons"]) == set(study.MODES[:2])
          and all(case["before_" + m] == earlier
                  and case[f"before_{m}_reason"] == earlier_reason
                  and case["after_" + m] == "INVALID"
                  and case[f"after_{m}_reason"] == "input_violates_require"
                  and not case[f"after_{m}_detail"]
                  and not case[f"after_{m}_kernel_vcs"]
                  and row["admission_reasons"][m] in {"compiler_rejected", "timeout"}
                  for m in study.MODES[:2]), (key, "input exclusion verdict"))
    if retained:
        stable = ("decision", "observation", "support_sha256")
        check(all(old[k] == row[k] for k in stable), (key, "different exclusion"))
    check(old["decision"] == ("INPUT_UNSAT" if retained else "BINDING_UNSAT")
          and old["root"] == row["root"]
          and re.fullmatch(r"[A-Za-z_]\w*", row["root"])
          and old["certificate"] == row["certificate"] == "KERNEL_CHECKED"
          and all(row[k + "_sha256"] == old[k + "_sha256"] for k in (
              "main", "entry", "goal", "generated_source", "binding", "context", "compiler"))
          and row["assumptions"] == sorted(set(row["assumptions"]))
          and set(row["assumptions"]) <= set(old["assumptions"])
          <= set(ASSUMPTION_IDENTITIES.values()), (key, "different entry or assumptions"))
    capture = {k: bind[k] for k in ("args", "memory")}
    encoded = json.dumps(capture, indent=2, ensure_ascii=False) + "\n"
    args, slots = bind["args"], bind["values"]
    check(bind["id"] == row["input"] and slots and not bind.get("types")
          and not args.keys() & slots.keys()
          and sha256(encoded.encode()).hexdigest() == row["entry_sha256"]
          and study.digest({k: v for k, v in bind.items() if k not in ("values", "types")})
          == case["bind_sha256"]
          and study.digest([args, slots, {}, bind.get("spec")]) == row["binding_sha256"],
          (key, "published entry and inferred binding"))

    cells = sorted(bind["memory"], key=lambda c: c["address"])
    check(1 <= len(cells) <= 128, (key, "observation length"))
    base, tag = cells[0]["address"], cells[0]["type"]
    typ = tag.removeprefix("unsigned ")
    width = _WIDTH[typ]
    array = ("U" if tag != typ else "") + _ARRAY[typ] + "Array"
    observation = {"array": array, "base": base, "count": len(cells)}
    check(study.digest(observation) == study.digest(row["observation"])
          and base in args.values()
          and all(c["type"] == tag and type(c["address"]) is type(c["value"]) is int
                  and c["address"] == base + i * width for i, c in enumerate(cells)),
          (key, "typed observation"))
    generated = build_input_program(
        array, base, [c["value"] for c in cells], width, len(args), len(slots), [row["root"]]
    )

    # Rebuild both requests from the same captured word and root, choosing
    # each prelude by release, never by the hash we are trying to verify.
    def for_release(name):
        if name in series_from("covers"):
            return generated
        check(generated.count(_TACTICS) == 1, (key, "entry tactic block"))
        return generated.replace(_TACTICS, archived_tactics())

    if retained:
        prior = for_release(PREVIOUS[series])
        check(sha256(prior.encode()).hexdigest() == old["proof_program_sha256"],
              (key, "prior quantified input proof"))
    program = for_release(series)
    support = {name: sha256(code).hexdigest() for name, code in _ground_support(program).items()}
    check("ObservedWords" in support and study.digest(support) == row["support_sha256"]
          and (retained or old["proof_program_sha256"] != row["proof_program_sha256"])
          and row["proof_program_sha256"]
          == sha256(program.encode()).hexdigest(), (key, "quantified input proof"))


def verify_rejections(evidence, binary, calls, series):
    data = read(evidence / f"{series}-rejections.json")
    population = {k: row for k, row in calls.items() if k[0] == "fe"}
    check(data["drivers"] == len(population) and data["binary_sha256"] == binary,
          "rejection cohort")
    stops = {k for k, row in population.items() if any(
        row[f"after_{arm}_reason"] == "concrete_entry_unavailable" for arm in study.MODES[:2]
    )}
    exclusions = set()
    if series in series_from("joint"):
        exclusions = {k for k, row in calls.items() if (
            any(row["after_" + m] == "INVALID" for m in study.MODES)
            or row["after_reason"].endswith("input_violates_require")
            or any(row[f"after_{m}_reason"] == "input_violates_require" for m in study.MODES[:2])
        )}
        if exclusions:
            check(data["schema"] == "tespec-ground-rejections/v2"
                  and data["scope"] == "FormalEval failed admissions and observed input exclusions"
                  and exclusions <= population.keys(), "input exclusion coverage")
            base = ROOT / "paper/evidence"
            baseline = PREVIOUS[series]
            previous = read(base / f"{baseline}-rejections.json")
            prior = unique(previous["inputs"], lambda r: ("fe", r["task"], r["input"]))
            retained = baseline in series_from("joint")
            version = "v2" if retained else "v1"
            reasons = {"concrete_entry_unavailable"}
            if retained:
                reasons.add("input_violates_require")
            check(previous["schema"] == f"tespec-ground-rejections/{version}"
                  and previous["binary_sha256"] == read(base / f"{baseline}.json")["binary_sha256"][1]
                  and previous["drivers"] == data["drivers"]
                  and previous["counts"] == Counter(r["decision"] for r in prior.values())
                  and prior.keys() == {k for k, row in population.items() if any(
                      row[f"before_{m}_reason"] in reasons
                      for m in study.MODES[:2]
                  )}, "prior binding refutations")
            with (ROOT / study.SUITES["fe"] / "results.jsonl").open() as source:
                points = unique(map(json.loads, source), lambda r: ("fe", r["task"], r["point"]["id"]))
            stops.update(exclusions)
    for r in data["inputs"]:
        k = "fe", r["task"], r["input"]
        check(k in stops, k)
        stops.remove(k)
        case = calls[k]
        check(not case["after_complete"]
              and all(r[field] == case[field] for field in ("main_sha256", "entry_sha256")), k)
        check(r["root"] and all(len(r[p + "_sha256"]) == 64
              for p in ("binding", "context", "generated_source", "goal")), k)
        if k in exclusions:
            check(r["decision"] == "INPUT_UNSAT" and k in prior and k in points, k)
            verify_input_exclusion(case, r, prior[k], points[k]["point"]["bind"],
                                   retained=retained, series=series)
            continue
        check(case["after_paired"] == "UNKNOWN" and "observation" not in r, k)
        if r["decision"] == "BINDING_UNSAT":
            check(r["certificate"] == "KERNEL_CHECKED"
                  and all(len(r[p + "_sha256"]) == 64
                          for p in ("proof_program", "compiler", "support")), k)
        else:
            check(r["decision"] == "UNKNOWN" and "certificate" not in r, k)
    check(not stops and data["counts"] == Counter(r["decision"] for r in data["inputs"]),
          "missing failed entries")
    return data["counts"]


def verify_entry_queries(evidence, series, calls, meta):
    projection = {}
    from tools.benchmark import branch_queries, entry_recovery

    new = read(evidence / f"{series}-entries.json")
    check(new["summary"] == entry_recovery.summarize(calls, new["inputs"]), "new entries")
    projection["new_entries"] = new["summary"]

    path = evidence / f"{series}-queries.csv"
    report = read(path.with_suffix(".json"))
    with path.open() as f:
        summary_counts = branch_queries.summarize(csv.DictReader(f), calls)
    check(
        report["binary_sha256"] == meta["binary_sha256"]
        and report["csv_sha256"] == sha(path)
        and report["summary"] == summary_counts,
        "native branch counts",
    )
    projection["branch_queries"] = summary_counts["all"]
    return projection


def open_inventory(drivers, details):
    """One row per unresolved call. Never use a first attempt to explain a retry."""
    by_key = unique(drivers, lambda r: (r["suite"], r["task"], r["input"]))
    check(set(details) == {k for k, r in by_key.items() if r["paired_after_schedule"] == "UNKNOWN"},
          "open driver population")
    output = io.StringIO()
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(["suite", "task", "input", "function", "stage", "inline", "modular",
                     "open_submitted", "submitted_by_kind", "open_before_submission",
                     "before_submission_by_kind"])

    def counts(kinds):
        if kinds is None:
            return "", ""
        return sum(kinds.values()), " ".join(f"{k}={n}" for k, n in sorted(kinds.items()))

    for key, (stage, submitted, waiting) in sorted(details.items()):
        driver = by_key[key]
        reasons = [
            "" if driver["scheduled_limit"] else
            driver[arm + "_reason"] if driver[arm] == "UNKNOWN" else driver[arm]
            for arm in study.MODES[:2]
        ]
        writer.writerow([*key, driver["function"], stage, *reasons, *counts(submitted), *counts(waiting)])
    return output.getvalue().encode()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=ROOT)
    parser.add_argument("--open-inputs", type=Path,
                        help="write or verify the per-input inventory after the scheduled retries")
    parser.add_argument(
        "--series", choices=tuple(PREVIOUS), default="observations"
    )
    args = parser.parse_args()
    data, series = args.data, args.series
    if args.open_inputs and series not in series_from("segments"):
        parser.error("this series lacks per-arm submission records")
    totals, calls = main_results(data, series)
    stage = PREVIOUS[series] != "effects"
    base = ROOT / "benchmark/comparison" / PREVIOUS[series]
    folder = data / "benchmark/comparison" / series
    binary = totals["binary_sha256"][1]
    ablations = {} if series in series_from("observers") else verify_reuse(data, calls, binary, series)
    links = verify_fe(base, folder, calls, totals["binary_sha256"], launches=series in series_from("relations"))
    results = verify_pairs(base, folder, binary, fixed_capture=stage)
    if series == "branches":
        results.update(verify_branches(data, folder, calls, totals))
    if series in series_from("closure"):
        from tools.benchmark.automation import audit_recovered

        diagnostics = read(data / f"paper/evidence/{series}-automation.json")
        results["slack"] = audit_recovered(diagnostics["recovered"], calls)
    if series == "closure":
        results.update(verify_closure(data, totals))
    if series == "sharing":
        results.update(verify_sharing(data, calls, binary))
    if series in series_from("joint"):
        results.update(verify_joint(data, calls, binary, series))
    if series in series_from("branches"):
        results["original_safety"] = verify_safety(folder)
    if series in series_from("cuts"):
        from tools.benchmark.access_audit import verify_panel
        from tools.benchmark.closed_projection import verify_projection

        results["first_access"] = verify_panel(folder)
        if series in series_from("contexts"):
            from tools.benchmark.safety_witnesses import verify_diagnostics

            results["safety_diagnostics"] = verify_diagnostics(
                folder, data / f"paper/evidence/{series}-safety.json")
        results["interpretations"] = verify_interpretations(
            data / "paper/evidence", calls, binary, series)
        results["projected_calls"] = verify_projection(
            read(data / f"paper/evidence/{series}-projection.json"), calls, binary)
    if series in series_from("segments"):
        from tools.benchmark.automation import submission_stages
        from tools.benchmark.repeat_native import verify as native_repeat
        from tools.benchmark.transfer_evidence import verify, verify_controls

        evidence = data / "paper/evidence"
        details = {}
        with (evidence / f"{series}-c-main.csv").open(newline="") as stream:
            drivers = list(csv.DictReader(stream))
        results["after_schedule"] = submission_stages(
            drivers, read(evidence / f"{series}-automation.json")["arms"],
            read(evidence / f"{series}-callbacks.json")["inputs"], details=details,
        )
        # Keep the native repeat and the original projection cohort fixed.
        # Recheck both the guarded calls and the shortened columns on this binary.
        first = series == "segments"
        results["native_repeat"] = native_repeat(
            (data if first else ROOT) / "paper/evidence/segments-native.json")
        pairs = read(evidence / f"{series}-transfers.json")
        archive = read(ROOT / "paper/evidence/covers-projection.json")
        first_run = None if first else main_results(ROOT, "segments")[1]
        results["mixed_calls"] = verify(pairs, archive, calls, binary, first_run=first_run)
        results["refuted_columns"] = verify_controls(
            pairs, read(evidence / f"{series}-controls.json"))
    if series in series_from("views"):
        from tools.benchmark import view_evidence

        # The crossed experiment compares segments and views. Its four cells
        # stay attached to those releases even when the main comparison moves on.
        original = series == "views"
        source = data if original else ROOT
        trial, population = (totals, calls) if original else main_results(ROOT, "views")
        implementations = [
            read(folder / "paper/evidence" / f"{name}-cost.json")["implementation_sha256"]
            for folder, name in ((ROOT, PREVIOUS["views"]), (source, "views"))
        ]
        results["local_transfer" if original else "views_local_transfer"] = view_evidence.verify(
            read(source / "paper/evidence/views-factorial.json"), population,
            trial["binary_sha256"], implementations,
        )
    if series in series_from("joins"):
        from tools.benchmark.prefix_replay import audit

        prefix = read(data / f"paper/evidence/{series}-prefix.json")
        receipts = read(data / f"paper/evidence/{series}-admissions.json")
        check(prefix["manifest_sha256"] == receipts["manifest_sha256"], "prefix cohort")
        if series in series_from("bridges"):
            from tools.benchmark import body_controls, body_entries

            entries = read(data / f"paper/evidence/{series}-body-entries.json")
            controls = read(data / f"paper/evidence/{series}-body-controls.json")
            results["body_entries"] = body_entries.verify(entries, calls, binary, receipts["manifest_sha256"])
            results["body_controls"] = body_controls.verify(controls, entries, calls)
        results["dependency_prefixes"] = audit(prefix, binary)
        for row in prefix["candidates"]:
            key = (*row["task"].split("/"), row["input"])
            check(key in calls and calls[key]["entry"] == "C" and all(
                row[k] == calls[key][k] for k in ("entry_sha256", "main_sha256")
            ), ("prefix input", key))
    if series in REVERSE_SERIES:
        results.update(verify_replays(data, base, folder, calls, binary, series))
    if series in series_from("streams"):
        from tools.benchmark import driver_panel

        if series == "streams":
            results["repeat"] = verify_repeat(data, series, calls, totals)
        panel = data / driver_panel.EVIDENCE / f"{series}-c-main.csv"
        check(panel.read_bytes() == driver_panel.render(data, series), "driver outcome table")
        results["driver_panel_sha256"] = sha(panel)
        if series == "bridges":
            results["search_order"] = verify_order_archive(ROOT / "paper/evidence", panel)
    if stage:
        loader = read(data / "paper/evidence" / f"{series}-definitions.json")
        check(loader["binary_sha256"] == binary, "definition replay executor")
        check(
            loader["requests"] == sum(loader["samples"][0]["loads"].values()),
            "definition replay count",
        )
        check(
            loader["summary"] == definition_reuse.summarize(loader["samples"]),
            "definition replay equivalence",
        )
        ablations["definition_loads"] = loader["requests"]
        evidence = data / "paper/evidence" / f"{series}-vcs.csv"
        with evidence.open() as f:
            rows = list(csv.DictReader(f))
        counts = vc_transitions.summary(rows)
        check(
            totals["open_vcs"] == {"csv_sha256": sha(evidence), "counts": counts},
            evidence,
        )
        by_arm = Counter()
        for r in rows:
            key = r["suite"], r["task"], r["input"]
            check(calls[key]["before_" + r["arm"]] == "UNKNOWN", key)
            if r["proof_sha256"]:
                by_arm[(key, r["arm"])] += 1
        for (key, arm), count in by_arm.items():
            check(count <= calls[key]["after_" + arm + "_kernel_vcs"], key)
        results["previously_open_vcs"] = counts
        # A serial repeat of a timed-out job supplies a separate cohort.
        # It cannot change the results credited to the full batch.
        repeat = evidence.with_name(f"{series}-repeat.csv")
        if repeat.exists():
            keys = ("suite", "task", "input", "arm", "index")
            retry = table(repeat, *keys)
            subjects = {k[:2] for k in retry}
            subset = {
                k: row for k, row in table(evidence, *keys).items() if k[:2] in subjects
            }
            check(retry and retry.keys() == subset.keys(), "repeat subjects")
            for k, row in retry.items():
                for field in (
                    "before_identity",
                    "original_goal_sha256",
                    "roots",
                    "kind",
                    "reason",
                    "before_local",
                ):
                    check(row[field] == subset[k][field], (k, field))
            vc_transitions.summary(list(retry.values()))
            results["separate_repeat"] = Counter(
                subset[k]["result"] + "/" + row["result"] for k, row in retry.items()
            )
    if args.open_inputs:
        inventory = open_inventory(drivers, details)
        if args.open_inputs.exists():
            check(inventory == args.open_inputs.read_bytes(), "open input inventory")
        else:
            with args.open_inputs.open("xb") as stream:
                stream.write(inventory)
    print(
        json.dumps(
            {
                "calls": len(calls),
                "external": totals["external_cohort"]["inputs"],
                "links": links,
                "ablations": ablations,
                **results,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
