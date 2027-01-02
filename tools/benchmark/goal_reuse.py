"""Synthetic schedule over submitted VC groups. This is not end-to-end time.

Load definitions once per submitting arm and input. For each Auto decision,
scan goal and source dependency paths, then look up its reported roots and
validate each proof name against the complete VC_Correct interface.
Only the goal syntax and path caches vary. Definition loading includes its
own integrity checks. Staging, report validation and result hashing are
outside the clocks. No VC solver, proof search or proof compilation is scheduled.
"""

import argparse
import json
from math import isclose, isfinite
import sys
from collections import Counter
from contextlib import ExitStack
from functools import lru_cache
from pathlib import Path
from statistics import median
from time import monotonic, process_time
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from spectest.heap_encoding import Unsupported
from tools.benchmark.definition_reuse import check, read, sha, signature
from tools.benchmark.vc_transitions import cases

from spectest import auto_definitions as defs
from spectest import auto_original_arm as arm
from spectest import certificates
from spectest import goal_module as goal
from spectest import opaque_imports as imports


def workload(folder):
    for key, _, case in cases(folder):
        route = case.get("auto_route", {})
        if not route.get("results"):
            continue
        groups = {}
        for item in route["results"]:
            index = item["vc_index"]
            roots = case["vc_results"][index]["proof_roots"]
            path = Path(item["artifact"])
            check(sha(path) == item["sha256"], path)
            record = read(path)
            check(index not in groups and index == record["vc_index"], key)
            check(roots and record["input"]["vc"]["proof_roots"] == roots, key)
            groups[index] = roots
        owners = {"proof_of_" + r: i for i, names in groups.items() for r in names}
        check(
            owners == route["proof_root_vc_indices"]
            and len(groups) == route["attempted"],
            key,
        )
        vc = case["vc"]
        local = vc["coq_dependencies"] + vc["generated_coq_dependencies"]
        deps = local + [d for d in vc["runtime_dependencies"] if d["compiled"] is None]
        digest = vc["immutable_sha256"]["goal"]
        check(digest == route["original_goal_sha256"], key)
        sources = [defs.frozen_bytes(vc["files"]["goal"], digest)]
        sources.extend(
            defs.frozen_bytes(d.get("staged") or d["source"], d["sha256"]) for d in deps
        )
        yield key, vc, sources, groups


def measure(work, enabled, *, interfaces=False):
    wall, cpu, counts = Counter(), Counter(), Counter()
    queries = []

    def timed(name, fn, *args):
        start, before = monotonic(), process_time()
        try:
            return fn(*args)
        finally:
            cpu[name] += process_time() - before
            wall[name] += monotonic() - start

    with ExitStack() as stack:
        caches = {}
        for module, name in (
            (goal, "_recent"),
            (arm, "_library_paths"),
            (arm, "_goal_paths"),
            (defs, "_module_syntax"),
            (imports, "_compiled_original"),
            (certificates, "_recent_interfaces"),
        ):
            if name == "_recent_interfaces" and not interfaces:
                continue
            old = getattr(module, name)
            size = (
                old.cache_parameters()["maxsize"]
                if enabled or module in (defs, imports)
                else 0
            )
            fresh = lru_cache(maxsize=size)(old.__wrapped__)
            stack.enter_context(patch.object(module, name, fresh))
            caches[name] = fresh
        for key, vc, sources, groups in work:
            try:
                env = timed("definitions", defs.definitions_for, {"vc": vc})
                counts["resolved"] += 1
            except Unsupported as exc:
                env = str(exc)
                counts["refused"] += 1
            queries.append((key, signature(env), signature(sources)))
            for index, roots in groups.items():
                paths = timed(
                    "paths",
                    lambda xs: [arm._fixed_load_paths(x.decode()) for x in xs],
                    sources,
                )
                bodies = timed("roots", goal.root_bodies, sources[0], roots)
                queries.append((index, roots, paths, signature(list(bodies.items()))))
                if interfaces:
                    entries = timed("interface", certificates.goal_interface, sources[0].decode())
                    claims = dict(entries)
                    check(all(claims.get("proof_of_" + root) == root for root in roots),
                          "unbound obligation")
                    queries.append(signature(entries))
                counts.update(
                    groups=1, roots=len(roots), found=len(bodies), paths=len(paths)
                )
        info = {k: v.cache_info()._asdict() for k, v in caches.items()}
    for values in (wall, cpu):
        values["total"] = sum(values.values())
    return {
        "enabled": enabled,
        "queries_sha256": signature(queries),
        "counts": counts,
        "caches": info,
        "wall_seconds": wall,
        "cpu_seconds": cpu,
    }


def summarize(samples):
    check([s["enabled"] for s in samples] == [False, True, True, False], "schedule")
    check(len({s["queries_sha256"] for s in samples}) == 1, "changed query results")
    phases = {"definitions", "paths", "roots", "total"}
    if "_recent_interfaces" in samples[0]["caches"]:
        phases.add("interface")
    for sample in samples:
        check(sample["counts"] == samples[0]["counts"], "changed query counts")
        check(set(sample["caches"]) == set(samples[0]["caches"]), "different cache inventory")
        for clock in ("wall_seconds", "cpu_seconds"):
            times = sample[clock]
            check(
                set(times) == phases
                and all(isfinite(v) and v >= 0 for v in times.values())
                and isclose(
                    times["total"], sum(v for k, v in times.items() if k != "total")
                ),
                "inconsistent timing",
            )
    result = {}
    for mode, a, b in (
        ("disabled", samples[0], samples[3]),
        ("enabled", *samples[1:3]),
    ):
        check(a["caches"] == b["caches"], "unstable cache counts")
        result[mode] = {
            clock: {k: round(median([v, b[clock][k]]), 6) for k, v in a[clock].items()}
            for clock in ("wall_seconds", "cpu_seconds")
        }
    return result


def audit(study, result):
    """Check portable metadata against the measured release and input archive."""
    version = study["versions"][1]
    modules = version["frontend_sha256"]
    names = ["goal_module.py", "auto_original_arm.py", "auto_definitions.py"]
    if result["schema"] == "tespec-goal-reuse/v2":
        names.append("certificates.py")
    for sample in result["samples"]:
        info = sample["caches"].get("_recent_interfaces")
        check((info is not None) == ("certificates.py" in names), "incorrect interface study")
        if info is not None:
            check(0 <= info["hits"] <= info["hits"] + info["misses"] <= sample["counts"]["groups"]
                  and (sample["enabled"] or (info["hits"] == info["maxsize"] == 0)),
                  "inconsistent interface counts")
    check(
        result["schema"] in {"tespec-goal-reuse/v1", "tespec-goal-reuse/v2"}
        and result["binary_sha256"] == version["binary_sha256"]
        and result["manifest_sha256"] == study["run"]["manifest_sha256"]
        and result["sources"]
        == {name: modules["spectest/" + name] for name in names},
        "different source or release",
    )
    samples = result["samples"]
    check(summarize(samples) == result["summary"], "different timing summary")
    counts = samples[0]["counts"]
    check(
        counts.get("resolved", 0) + counts.get("refused", 0) == result["arm_inputs"]
        and 0 < counts["groups"] <= counts["roots"]
        and 0 <= counts.get("found", 0) <= counts["roots"],
        "inconsistent workload",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--audit",
        action="store_true",
        help="check the saved measurement against a published study JSON",
    )
    args = parser.parse_args()
    if args.audit:
        audit(read(args.study), read(args.output))
        return
    sources = {Path(m.__file__).name: sha(Path(m.__file__)) for m in (goal, arm, defs, certificates)}
    work = list(workload(args.study))
    check(work, "no submitted groups")
    samples = []
    for flag in (False, True, True, False):
        samples.append(measure(work, flag, interfaces=True))
        print(
            flag, samples[-1]["wall_seconds"], samples[-1]["queries_sha256"], flush=True
        )
    result = {
        "schema": "tespec-goal-reuse/v2",
        "scope": __doc__.strip(),
        "manifest_sha256": sha(args.study / "manifest.json"),
        "binary_sha256": read(args.study / "run.json")["binary_sha256"],
        "sources": sources,
        "arm_inputs": len(work),
        "samples": samples,
        "summary": summarize(samples),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x") as output:
        json.dump(result, output, indent=2)
        output.write("\n")


if __name__ == "__main__":
    main()
