"""Audit paired verdict availability on a released comparison or a staged table tree.

Only a first-run PASS or FAIL is a verdict. A task or group receives a
verdict throughout if every included call does. The four exploratory tests
compare that binary endpoint on matching C, using one pair per task or group.
"""

import argparse
import csv
import io
import json
import math
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DECIDED = {"PASS", "FAIL"}
LAUNCHED = DECIDED | {"signal", "abnormal_exit"}
BUILD = {"instrument_failed", "compile_failed", "link_failed"}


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
        check(
            a in DECIDED | {"CRASH", "UNKNOWN", "INVALID", "ERROR", "NOT_RUN"} and b in LAUNCHED | BUILD,
            (a, b),
        )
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


def compare(repo, data, series):
    traces = {}

    def load(path):
        text = path.read_bytes()
        traces[path.name] = sha256(text).hexdigest()
        if path.suffix == ".csv":
            return list(csv.DictReader(io.StringIO(text.decode(), newline="")))
        if path.suffix == ".jsonl":
            return list(map(json.loads, text.splitlines()))
        return json.loads(text)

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

    ids = ("pair_id", "case_id")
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

    contrasts = {}
    for corpus, group, rows, extra in (
        ("formaleval", "task", [r for r in fe.values() if r["cn"] != "no_cn"], "diagnostic"),
        ("legacy", "group", list(legacy.values()), "adapted"),
    ):
        matching = [r for r in rows if r["same_code"] == "True"]
        for arm in ("cn", extra):
            cuts = {
                "all": rows,
                "matching_c": matching,
                "matching_c_launched": [r for r in matching if r[arm] in LAUNCHED],
            }
            if corpus == "formaleval":
                cuts["matching_c_base_external"] = [r for r in matching if r["base_external"]]
                cuts["matching_c_remainder"] = [r for r in matching if not r["base_external"]]
            else:
                cuts["original_cn"] = [r for r in rows if r["origin"] == "original_cn"]
                cuts["constructed_paired"] = [r for r in rows if r["origin"] == "constructed_paired"]
            contrasts[corpus + "_" + arm] = {label: profile(xs, arm, group) for label, xs in cuts.items()}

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
            arm: {name: profile(subset, arm, "task") for name, subset in (
                ("all", after),
                ("matching_c", [r for r in after if r["same_code"] == "True"]),
                ("matching_c_launched", [r for r in after
                                         if r["same_code"] == "True" and r[arm] in LAUNCHED]),
            )} for arm in ("cn", "diagnostic")
        }

    unpaired = [r for r in fe.values() if r["cn"] == "no_cn"]
    return {
        **secondary,
        "schema": "tespec-paired-availability/v1",
        "series": series,
        "binary_sha256": binary,
        "source_sha256": traces,
        "contrasts": contrasts,
        "formaleval_no_cn": {
            "calls": len(unpaired),
            "tasks": len({r["task"] for r in unpaired}),
            "tespec": Counter(r["latest_paired"] for r in unpaired),
        },
        "distinct_qcp_invocations": len({r["qcp_input_id"] for r in legacy.values()}),
        "matching_c_whole_cluster_exact_mcnemar": tests(contrasts),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=ROOT)
    parser.add_argument(
        "--data", type=Path, help="staged evidence and comparison tables (default: repository)"
    )
    parser.add_argument("--series", choices=("bridges", "discharge", "contexts", "conditions", "trails"), default="trails")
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


if __name__ == "__main__":
    main()
