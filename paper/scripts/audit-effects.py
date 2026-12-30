"""Recount the released C main results and cross-check the independent CN join."""

import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.benchmark.effect_limits import selected
from tools.benchmark.effect_study import (
    MODES,
    SUITES,
    check,
    historical,
    read,
    sha,
    summary,
    unique,
)


def rows_at(path):
    with path.open() as table:
        for row in csv.DictReader(table):
            row["external_cohort"] = int(row["external_cohort"])
            for prefix in ("before_", "after_"):
                for suffix in (
                    "complete",
                    "effects",
                    "pending",
                    "frame",
                    "candidate_return",
                    "guarded_return_conflicts",
                    "inline_kernel_vcs",
                    "modular_kernel_vcs",
                ):
                    row[prefix + suffix] = int(row[prefix + suffix])
                row[prefix + "job_seconds"] = float(row[prefix + "job_seconds"] or 0)
                if row[prefix + "pending"]:
                    check(
                        not row[prefix + "complete"]
                        and row[prefix + "inline"] == "UNKNOWN",
                        row["task"],
                    )
                if row[prefix + "paired"] == "PASS":
                    check(
                        row[prefix + "inline"] == row[prefix + "modular"] == "PASS"
                        and row[prefix + "same_entry"] == "True"
                        and row[prefix + "complete"],
                        row["task"],
                    )
            same = ""
            if row["before_complete"] and row["after_complete"]:
                same = str(row["before_outcome_sha256"] == row["after_outcome_sha256"])
            check(same == row["same_outcome"], "outcome hash")
            yield row


def check_comparisons(folder, pairs):
    def load_rows(name, keys):
        with (folder / name).open() as f:
            return unique(csv.DictReader(f), lambda r: tuple(r[k] for k in keys))

    links = load_rows("links.csv", ("task", "id"))
    fail = unique(read(folder / "lifetimes.json"), lambda r: (r["task"], r["id"]))
    for why, records in (("link_failed", links), ("FAIL", fail)):
        check(
            records.keys() == {k for k, r in pairs.items() if r["diagnostic"] == why},
            why,
        )
        for k, r in records.items():
            check(all(r[f] == pairs[k][f] for f in r.keys() & pairs[k].keys()), k)
    for k, r in links.items():
        overlap = set(r["unresolved_symbols"].split()) & set(
            r["external_calls"].split()
        )
        check(sorted(overlap) == r["intersection"].split(), k)
    for k, r in fail.items():
        check(
            r["original"]["leak"]
            and r["original"]["before"] == "check_post"
            and r["original"]["after"] == "completed"
            and r["negative"]["false_post_detected"],
            k,
        )
    keys = ("pair_id", "case_id")
    legacy = load_rows("legacy.csv", keys)
    all_rows = load_rows("coverage/legacy.csv", keys)
    check(
        all_rows.keys()
        == {k for k, r in legacy.items() if r["scope"] == "source_reviewed"},
        "paired rows",
    )
    for k, row in all_rows.items():
        first = legacy[k]
        for field in row.keys() & first.keys():
            if first[field] or field in ("cn", "adapted"):
                check(first[field] == row[field], (k, field))
        if row["latest_paired"] in ("PASS", "FAIL"):
            check(row["latest_paired"] == row["adapted"], k)
    return {
        "link_diagnostics": len(links),
        "lifetime_controls": len(fail),
        "legacy_pairs": len(all_rows),
    }


def main():
    evidence = ROOT / "paper/evidence"
    totals = read(evidence / "effect-study.json")
    prior = historical()
    runs = []
    for suite, folder in SUITES.items():
        path = ROOT / folder / "effects.csv"
        data = list(rows_at(path))
        check(totals[suite] == {**summary(data), "csv_sha256": sha(path)}, path)
        runs.extend(data)
        if suite == "qcp":
            for kind in ("C", "callback"):
                check(
                    totals[kind] == summary([r for r in data if r["entry"] == kind]),
                    kind,
                )
    check(
        unique(runs, lambda r: (r["suite"], r["task"], r["input"])).keys()
        == prior.keys(),
        "coverage",
    )
    for row in runs:
        h = prior[row["suite"], row["task"], row["input"]]
        check(h["main_sha256"] == row["main_sha256"], "driver")
        check(
            (h["unassisted_reason"] == "inline_symbolic_external_call")
            == bool(row["external_cohort"]),
            "cohort",
        )
    cohort = [r for r in runs if r["external_cohort"]]
    check(
        totals["external_cohort"] == summary(cohort, whole_jobs=False),
        "external inputs",
    )
    changed = unique(
        (
            r
            for r in runs
            if r["suite"] == "qcp"
            and any(r["before_" + m] != r["after_" + m] for m in MODES)
        ),
        lambda r: r["task"],
    )
    reviews = unique(read(evidence / "effect-review.json"), lambda r: r["task"])
    check(reviews.keys() == changed.keys(), "changed verifier examples")
    for key, row in changed.items():
        review = reviews[key]
        check(all(row[d] == review[d] for d in ("main_sha256", "entry_sha256")), key)
        for tag, column in (("control", "before_"), ("final", "after_")):
            for f in ("inline", "modular", "outcome_sha256"):
                check(row[column + f] == review[tag][f], (key, f))
        for f in ("inline", "modular", "outcome_sha256"):
            check(review["review-old"][f] == review["review-clean"][f], (key, f))
    extra = read(evidence / "effect-limits.json")
    check(extra["binary"] == totals["binary_sha256"][1], "build")
    limits = unique(extra["inputs"], lambda r: (r["task"], r["input"]))
    check(selected(runs).keys() == limits.keys(), "unfolding limits")
    for key, row in selected(runs).items():
        check(
            row["main_sha256"] == limits[key]["main_sha256"]
            and row["after_paired"] == limits[key]["primary"],
            key,
        )
    paired = ROOT / "benchmark/comparison/effects/formaleval.csv"
    with paired.open() as f:
        pairs = unique(csv.DictReader(f), lambda row: (row["task"], row["id"]))
    calls = unique(
        (r for r in runs if r["suite"] == "fe"), lambda r: (r["task"], r["input"])
    )
    check(calls.keys() == pairs.keys(), "paired population")
    for key, row in calls.items():
        match = pairs[key]
        for digest in ("main_sha256", "entry_sha256"):
            check(row[digest] == match[digest], key)
        for a, b in (("before", "control"), ("after", "latest")):
            for m in MODES:
                check(row[a + "_" + m] == match[b + "_" + m], key)
    print(
        json.dumps(
            {
                "matched": len(runs),
                "external": len(cohort),
                "calls": len(calls),
                "cutoffs": len(limits),
                "rechecked": len(reviews),
                **check_comparisons(paired.parent, pairs),
            }
        )
    )


if __name__ == "__main__":
    main()
