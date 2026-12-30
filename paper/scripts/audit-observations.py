"""Reconstruct the driver-level comparison using only released evidence."""

import argparse
import csv
import json
import sys
from collections import Counter
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.benchmark import definition_reuse, effect_reuse, vc_transitions
from tools.benchmark import effect_study as study
from tools.benchmark import effects_comparison as comparison
from tools.benchmark import effects_coverage as coverage
from tools.benchmark.effect_study import check, read, rows_at, sha, unique


def table(path, *keys):
    with path.open() as f:
        return unique(csv.DictReader(f), lambda row: tuple(row[k] for k in keys))


def main_results(data, series):
    stage = series == "instantiation"
    baseline = "observations" if stage else "effect-study"
    earlier = "observations" if stage else "effects"
    totals = read(data / "paper/evidence" / (series + ".json"))
    check(
        totals["binary_sha256"][0]
        == read(ROOT / "paper/evidence" / (baseline + ".json"))["binary_sha256"][1],
        "baseline binary",
    )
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


def decode(rows):
    for row in rows:
        yield {
            k: (v == "True" if v in {"True", "False"} else v) for k, v in row.items()
        }


def verify_fe(base, folder, main, binaries):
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
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=ROOT)
    parser.add_argument(
        "--series", choices=("observations", "instantiation"), default="observations"
    )
    args = parser.parse_args()
    data, series = args.data, args.series
    totals, calls = main_results(data, series)
    stage = series == "instantiation"
    base = ROOT / "benchmark/comparison" / ("observations" if stage else "effects")
    folder = data / "benchmark/comparison" / series
    binary = totals["binary_sha256"][1]
    ablations = verify_reuse(data, calls, binary, series)
    links = verify_fe(base, folder, calls, totals["binary_sha256"])
    results = verify_pairs(base, folder, binary, fixed_capture=stage)
    if stage:
        loader = read(data / "paper/evidence/instantiation-definitions.json")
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
        evidence = data / "paper/evidence/instantiation-vcs.csv"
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
        repeat = evidence.with_name("instantiation-repeat.csv")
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
