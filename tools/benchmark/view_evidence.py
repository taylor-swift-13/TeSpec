"""Cross two executors and two Auto versions on the fixed prior read-permission cohort.

Collect from OLD PROOF MATCH NEW OUTPUT. The two middle runs use the same
input manifest. For an offline audit, pass both released binary and Auto
implementation hashes, ordered from earlier to later, to verify().
"""

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from spectest.certificates import ASSUMPTION_IDENTITIES
from spectest.core import _runtime_source_digest
from spectest.run_certificates import _decision_binding
from tools.benchmark import effect_reuse, effect_study, vc_transitions
from tools.benchmark.effect_study import ROOT, check, digest, read, rows_at, sha, unique
from tools.benchmark.paired_admissions import audit_job, inventory
from tools.benchmark.transfer_evidence import proof

# (executor, proof implementation), with 0 denoting the earlier release.
CELLS = {"before": (0, 0), "proof": (0, 1), "match": (1, 0), "after": (1, 1)}
IDS = (
    "source_sha256",
    "main_sha256",
    "entry_sha256",
    "bind_sha256",
    "runtime_sha256",
    "environment_sha256",
    "limits",
)
RESULT = (
    "inline",
    "modular",
    "paired",
    "inline_reason",
    "modular_reason",
    "outcome_sha256",
)
UNSAT = "counterexample_query_unsat"


def cohort(calls, side):
    return {
        k: r
        for k, r in calls.items()
        if r["entry"] == "C" and r[side + "_modular_reason"] == "unresolved_read_permission"
    }


def implementation(folder):
    # Same input files and encoding as the independently collected request-cost trial.
    return effect_reuse.digest(
        {
            str(p.relative_to(folder)): sha(p)
            for pattern in (
                "spectest/*.py",
                "runtime/tespec/*.v",
                "tools/benchmark/main_study.py",
            )
            for p in folder.glob(pattern)
        }
    )


def build(binary, expected):
    info = read(binary.with_suffix(".build.json"))
    check(
        info["binary_sha256"] == sha(binary) == expected
        and info["build_type"] == "Release"
        and not info["source_dirty"]
        and not info["smt_source_dirty"],
        "executor build",
    )
    return {k: info[k] for k in ("binary_sha256", "sac_revision", "smt_revision")}


def discharged(case, native, index, goal):
    raw = native["vc_results"][index]
    item = {
        "index": index,
        "kind": raw["kind"],
        "roots": raw["proof_roots"],
        "vc_sha256": digest(raw),
    }
    if raw["status"] == "VALID":
        return dict(item, by="native")
    parent = case["vc_results"][index]
    receipt = parent["auto_decision"]
    if receipt["certificate"] == "KERNEL_CHECKED":
        return dict(item, **proof(case, native, index, goal), by="KERNEL_CHECKED")
    artifact = Path(receipt["artifact"])
    body = read(artifact)
    check(
        sha(artifact) == receipt["sha256"]
        and body["input"]["vc"] == raw
        and body["status"] == receipt["status"] == "VALID"
        and body["vc_index"] == receipt["vc_index"] == index
        and receipt["certificate"] == "NOT_CHECKED"
        and receipt["reason"] == UNSAT,
        "SMT decision for a different goal",
    )
    check(
        vc_transitions.parent_status(case, parent, receipt) == "VALID"
        and body["reason"] == UNSAT
        and body["certificate"] == "NOT_CHECKED"
        and body["solver_result"] == "unsat"
        and body["query_sha256"] == sha(Path(body["query"])),
        "unchecked non-kernel result",
    )
    return dict(
        item,
        by=UNSAT,
        query_sha256=body["query_sha256"],
        solver_result="unsat",
        certificate="NOT_CHECKED",
    )


def observe(case, prov, disclose):
    path = Path(case["stdout"])
    native = read(path)["spec_test"]
    raw = native["vc_results"]
    complete = native["completed"]
    check(
        complete == case["execution_completed"]
        and case["precondition_result"] == "SAT"
        and native["execution_strategy"] == case["execution_strategy"]
        and sha(Path(case["generated_source"])) == case["generated_source_sha256"],
        path,
    )
    row = {
        "raw_sha256": sha(path),
        "completed": complete,
        "return_vcs": sum(v["kind"] == "return" for v in raw),
        "vcs_sha256": digest([[v["kind"], v["proof_roots"], digest(v)] for v in raw]),
        "bindings": digest([case.get(k) for k in ("spec", "arguments", "bindings", "type_bindings")]),
        "count": len(raw),
    }
    if complete:
        goal, ctx = vc_transitions.context(prov, case)
        row.update(goal_sha256=goal, context_sha256=ctx)
    if case["execution_strategy"] == "modular" and complete:
        origin = _decision_binding(case)
        route = case["auto_route"]
        check(
            origin
            and origin[1] == route["proof_root_vc_indices"]
            and route["original_goal_sha256"] == goal
            and route["executor_sha256"] == sha(path),
            "unbound modular VC",
        )
        row["open"] = [i for i, v in enumerate(case["vc_results"]) if v["status"] == "UNKNOWN"]
        if disclose:
            check(
                route["parent_coverage"]
                and not route["itp_required"]
                and all(v["status"] == "VALID" for v in case["vc_results"]),
                "incomplete discharge",
            )
            row["roots"] = [discharged(case, native, i, goal) for i in range(len(raw))]
    return row


def trial(folder, expected, label):
    policies = {}
    meta, rows = effect_study.collect(folder, driver_pairing=True, policies=policies)
    effect_study.check_policies(policies, policies)
    check(expected.keys() <= rows.keys(), "missing inputs")
    if label in ("match", "proof"):
        check(rows.keys() == expected.keys(), "crossed cohort")
    binary = meta["binary_sha256"]
    groups = unique(read(folder / "manifest.json"), lambda r: r["task"])
    inputs = inventory(meta)
    selected, paths = {}, set()
    for key, old in expected.items():
        facts, values = rows[key]
        check(values["same_entry"] and all(facts[k] == old[k] for k in IDS), key)
        task = "/".join(key[:2])
        check(inputs[task][key[2]] == (facts["source_sha256"], facts["main_sha256"]), key)
        work = folder / task
        audit_job(work, groups[task], binary, sha)
        paths.add(Path(read(work / "job.json")["qcp"]["binary"]))
        selected[key] = {k: values[k] for k in RESULT}
    (exe,) = paths
    for (*point, mode), prov, case in vc_transitions.cases(folder):
        if (key := tuple(point)) in selected:
            row = selected[key]
            row[mode + "_vc"] = observe(case, prov, label == "after" and row["paired"] == "PASS")
    return build(exe, binary), selected, meta["manifests"]


def collect(before, proof_only, match, after):
    baseline = proof_only.parent
    prior = unique(
        (r for d in effect_study.SUITES.values() for r in rows_at(ROOT / d / "segments.csv")),
        lambda r: (r["suite"], r["task"], r["input"]),
    )
    targets = cohort(prior, "after")
    roots = (baseline / "baseline", ROOT)
    sources = [implementation(root) for root in roots]
    for root in roots:
        check(
            {_runtime_source_digest(root / "runtime/qcip")}
            == {r["runtime_sha256"] for r in targets.values()},
            "different bundled reference sources",
        )
    check(
        sources[0] == read(ROOT / "paper/evidence/segments-cost.json")["implementation_sha256"],
        "different baseline code",
    )
    builds, samples, manifests, runs = {}, {}, {}, {}
    for (name, (exe, strategy)), folder in zip(
        CELLS.items(), (before, proof_only, match, after), strict=True
    ):
        info, samples[name], manifests[name] = trial(folder.resolve(), targets, name)
        check(builds.setdefault(exe, info) == info, "mismatched executor")
        runs[name] = {
            "binary_sha256": info["binary_sha256"],
            "implementation_sha256": sources[strategy],
            "manifest_sha256": sha(folder / "manifest.json"),
        }
    check(manifests["proof"] == manifests["match"], "different crossed inputs")
    (subset,) = manifests["match"].values()
    data = {
        "schema": "tespec-view-factorial/v1",
        "baseline_revision": (baseline / "head").read_text().strip(),
        "builds": list(builds.values()),
        "implementations": sources,
        "manifest_sha256": subset,
        "runs": runs,
        "rows": [
            {
                "key": list(k),
                **{field: targets[k][field] for field in IDS},
                "cells": {name: sample[k] for name, sample in samples.items()},
            }
            for k in sorted(targets)
        ],
    }
    calls = {
        k: {
            **r,
            **{side + "_" + col: samples[side][k][col] for side in ("before", "after") for col in RESULT},
        }
        for k, r in targets.items()
    }
    check(
        all(samples["before"][k][col] == r["after_" + col] for k, r in targets.items() for col in RESULT),
        "different baseline outcomes",
    )
    binaries = [info["binary_sha256"] for info in builds.values()]
    data["summary"] = verify(data, calls, binaries, sources)
    return data


def hash_ok(h):
    return isinstance(h, str) and re.fullmatch(r"[a-f0-9]{64}", h)


def checked_roots(row, match, summary):
    vc = row["modular_vc"]
    roots = vc["roots"]
    names = [name for r in roots for name in r["roots"]]
    check(
        vc["completed"]
        and not vc["open"]
        and len(roots) == vc["count"]
        and vc["vcs_sha256"] == digest([[r["kind"], r["roots"], r["vc_sha256"]] for r in roots])
        and vc["return_vcs"] == sum(r["kind"] == "return" for r in roots)
        and len(names) == len(set(names)),
        "root coverage",
    )
    for i, r in enumerate(roots):
        kind, by = r["kind"], r["by"]
        check(
            i == r["index"]
            and hash_ok(r["vc_sha256"])
            and r["roots"]
            and all(re.fullmatch(r"\w+_wit_\d+(?:_\d+)*", name) for name in r["roots"]),
            i,
        )
        if by == "KERNEL_CHECKED":
            check(
                hash_ok(r["program_sha256"])
                and set(r["assumptions"]) <= set(ASSUMPTION_IDENTITIES.values()),
                i,
            )
        elif by == UNSAT:
            check(
                r["certificate"] == "NOT_CHECKED"
                and hash_ok(r["query_sha256"])
                and r["solver_result"] == "unsat",
                i,
            )
        else:
            check(by == "native" and i not in match["open"], i)
        summary["decisions"][by] += 1
        summary["roots"][by] += len(r["roots"])
        if i in match["open"]:
            summary["closed"][kind] += 1
            summary["closed_by"][by] += len(r["roots"])


def verify(data, calls, binaries, implementations):
    """Reconstruct all counts against the paired before/after ledger."""
    targets = cohort(calls, "before")
    rows = unique(data["rows"], lambda r: tuple(r["key"]))
    builds = data["builds"]
    check(
        not re.search(r"/(?:Users|home|var|private|tmp)/", json.dumps(data)),
        "local path in evidence",
    )
    check(
        data["schema"] == "tespec-view-factorial/v1"
        and rows
        and rows.keys() == targets.keys()
        and data["baseline_revision"] == "fef45a0a19afb15dc2d98f1d5830048d3b7ca9a3"
        and data["implementations"] == implementations
        and len(set(implementations)) == 2
        and all(hash_ok(h) for h in implementations)
        and hash_ok(data["manifest_sha256"])
        and [b["binary_sha256"] for b in builds] == binaries
        and len(set(binaries)) == 2
        and len({b["smt_revision"] for b in builds}) == 1
        and len({b["sac_revision"] for b in builds}) == 2,
        "factorial cohort",
    )
    check(data["runs"].keys() == CELLS.keys(), "crossed design")
    for name, (i, j) in CELLS.items():
        run = data["runs"][name]
        check(
            run["binary_sha256"] == binaries[i]
            and run["implementation_sha256"] == implementations[j]
            and hash_ok(run["manifest_sha256"]),
            name,
        )
    summary = {
        k: Counter()
        for k in (
            "decisions",
            "roots",
            "closed",
            "closed_by",
            "same_native_records",
            "same_context",
        )
    }
    summary["cells"] = {name: {m: Counter() for m in effect_study.MODES} | {"exits": 0} for name in CELLS}
    summary["both_required"] = 0
    for key, r in rows.items():
        ref, cells = targets[key], r["cells"]
        check(
            cells.keys() == CELLS.keys()
            and all(r[k] == ref[k] for k in IDS)
            and len({c[m + "_vc"]["bindings"] for c in cells.values() for m in ("inline", "modular")})
            == 1,
            key,
        )
        for name, c in cells.items():
            if name in ("before", "after"):
                check(all(c[k] == ref[name + "_" + k] for k in RESULT), key)
            check(
                all(c[m] in {"PASS", "UNKNOWN", "FAIL"} for m in effect_study.MODES)
                and (c["paired"] == "PASS") == (c["inline"] == c["modular"] == "PASS")
                and c["outcome_sha256"] == ref["after_outcome_sha256"],
                key,
            )
            for m in effect_study.MODES:
                summary["cells"][name][m][c[m]] += 1
            vc = c["modular_vc"]
            check(
                ("open" in vc) == vc["completed"]
                and 0 <= vc["return_vcs"] <= vc["count"]
                and len(set(vc.get("open", []))) == len(vc.get("open", []))
                and all(0 <= i < vc["count"] for i in vc.get("open", [])),
                key,
            )
            check(("roots" in vc) == (name == "after" and c["paired"] == "PASS"), key)
            summary["cells"][name]["exits"] += int(vc["completed"] and vc["return_vcs"] > 0)
        for a, b in (("before", "proof"), ("match", "after")):
            for mode in ("inline", "modular"):
                x, y = (cells[n][mode + "_vc"] for n in (a, b))
                check(
                    all(
                        hash_ok(row[field])
                        for row in (x, y)
                        for field in ("vcs_sha256", "bindings", "raw_sha256")
                    ),
                    key,
                )
                check(
                    x["vcs_sha256"] == y["vcs_sha256"]
                    and x["count"] == y["count"]
                    and x["completed"] == y["completed"]
                    and x["return_vcs"] == y["return_vcs"],
                    key,
                )
                side = a + "_" + mode
                summary["same_native_records"][side] += 1
                summary["same_context"][side] += int(x["completed"])
                if x["completed"]:
                    check(
                        all(hash_ok(x[k]) and x[k] == y[k] for k in ("goal_sha256", "context_sha256")),
                        key,
                    )
                else:
                    check(
                        all(
                            not row.get(field)
                            for row in (x, y)
                            for field in ("goal_sha256", "context_sha256")
                        ),
                        key,
                    )
        if cells["after"]["paired"] == "PASS":
            checked_roots(cells["after"], cells["match"]["modular_vc"], summary)
            summary["both_required"] += all(cells[k]["paired"] != "PASS" for k in ("match", "proof"))
    check(data.get("summary", summary) == summary, "crossed totals")
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("before", "proof", "match", "after", "output"):
        parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    result = collect(args.before, args.proof, args.match, args.after)
    text = json.dumps(result, indent=2, sort_keys=True) + "\n"
    args.output.write_text(text)
    print(json.dumps(result["summary"], indent=2))
