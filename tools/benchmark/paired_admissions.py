"""Audit cross-view Require proofs from a captured C-main run.

Count only proof requests with retained kernel receipts. A nonshared receipt
records one successful compilation. Compiler failures and internal retries do
not have complete receipts, so the total number of coqc processes is unknown.

The runtime key includes an ephemeral environment fingerprint and temporary
objects. Check its full recorded digest AND independently compare the durable
inputs and proof evidence. Never join keys across different paired jobs.
"""

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from functools import cache
from hashlib import sha256
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from spectest.auto_original_arm import (
    _RUNTIME_PRELUDE,
    _check_runtime_prelude,
    _ground_support,
)
from spectest.certificates import ASSUMPTION_IDENTITIES, goal_interface
from spectest.concrete_memory import Memory
from tools.benchmark.effect_study import captured_callbacks, check, digest, read, sha, unique

ARMS = ("inline", "modular")


@dataclass(frozen=True)
class Receipt:
    name: str
    arm: str
    owner: str
    shared: bool
    request: str
    evidence: str
    admitted: bool


def identity(attempt, case, directory, function, file_hash):
    """Rebuild the durable proof context from the pre-replay VC, not the exit."""
    proof = attempt["proof"]
    check(
        proof["certificate"] == "KERNEL_CHECKED"
        and proof["supported"] is True
        and proof["decision_backend"] == "auto-decide",
        "unchecked entry proof",
    )
    path = Path(attempt["original_manifest"])
    check(
        path.resolve().is_relative_to(directory.resolve())
        and file_hash(path) == proof["manifest_sha256"],
        "original manifest",
    )
    vc = read(path)
    check(
        vc["case_id"] == case["id"]
        and vc["function"] == function
        and vc["source"] == attempt["original_source"]
        and file_hash(Path(vc["source"])) == attempt["original_source_sha256"],
        "entry source",
    )
    layout = digest(vc["target_layout"])
    check(
        vc["target_layout"] == case["target_layout"]
        and layout == attempt["target_layout_sha256"],
        "entry layout",
    )
    goal = Path(vc["files"]["goal"])
    raw = goal.read_bytes()
    check(
        sha256(raw).hexdigest()
        == vc["immutable_sha256"]["goal"]
        == proof["goal_sha256"],
        "original goal",
    )
    (root,) = proof["proof_roots"]
    program = proof["proof_program"]
    check(
        dict(goal_interface(raw.decode())).get("proof_of_" + root) == root
        and "proof_of_" + root in vc["residual_goals"]
        and [p["goal"] for p in case["preconditions"]] == [root]
        and "Print Assumptions checked_0." in program
        and re.search(r"\beval unfold " + re.escape(root) + r"\b", program)
        and sha256(program.encode()).hexdigest() == proof["proof_program_sha256"],
        "proof program or Require root",
    )
    check(
        set(proof["assumptions"]) <= set(ASSUMPTION_IDENTITIES.values()),
        "unsupported assumption",
    )

    compiler = proof["compiler"]
    check(
        compiler["version"] and file_hash(Path(compiler["path"])) == compiler["sha256"],
        "compiler identity",
    )
    check(
        _check_runtime_prelude(Path(vc["qcip_root"]))
        == compiler["qcp_prelude_object_sha256"],
        "runtime prelude",
    )
    support = {
        name: sha256(data).hexdigest()
        for name, data in _ground_support(program).items()
    }
    check(compiler.get("proof_dependencies", {}) == support, "proof libraries")
    modules, sources = {}, {}
    for field in (
        "coq_dependencies",
        "generated_coq_dependencies",
        "runtime_dependencies",
    ):
        for dep in vc[field]:
            name = dep["module"]
            source = Path(dep.get("staged") or dep["source"])
            check(
                name not in modules and file_hash(source) == dep["sha256"],
                "dependency source",
            )
            if dep.get("compiled"):
                check(
                    file_hash(Path(dep["compiled"])) == dep["compiled_sha256"],
                    "dependency object",
                )
            elif field == "runtime_dependencies":
                sources[name] = dep["sha256"]
            modules[name] = [field, dep["sha256"], dep.get("compiled_sha256")]
    check(compiler.get("compiled_runtime_sources", {}) == sources, "runtime sources")

    full = raw + (program + f"\nRequire {_RUNTIME_PRELUDE}.\n").encode()
    # A cache hit on the dependency build itself is unrelated to proof sharing.
    tool = {
        k: v
        for k, v in compiler.items()
        if k not in {"paired_entry", "dependency_cache_hit"}
    }
    return digest(
        [
            goal.name,
            len(raw),
            sha256(full).hexdigest(),
            layout,
            modules,
            vc["qcip_root"],
            vc.get("opaque_imports"),
            tool,
            root,
            proof["assumptions"],
            proof.get("entry_scope"),
            attempt["layout_premises"],
        ]
    )


def receipts(case, arm, directory, function, file_hash, counts):
    match = case.get("entry_match", {})
    attempts = match.get("attempts", [])
    if match.get("status") == "MATCHED":
        check(
            attempts
            and attempts[-1]["reason"]
            in {"exact_bound_heap", "native_exact_bound_heap"},
            "missing successful attempt",
        )
    for attempt in attempts:
        reason = attempt["reason"]
        if attempt.get("full_heap", {}).get("reason") == "compiler_rejected":
            counts["compiler_rejections"] += 1
        if "proof" not in attempt:
            check(reason != "exact_bound_heap", "missing entry certificate")
            if reason != "native_exact_bound_heap":
                counts["attempts_without_proof"] += 1
                if reason == "compiler_rejected":
                    counts["compiler_rejections"] += 1
            continue
        evidence = identity(attempt, case, directory, function, file_hash)
        marker = attempt["proof"]["compiler"].get("paired_entry")
        check(
            marker
            and marker["owner"] in ARMS
            and marker["shared"] is (arm != marker["owner"])
            and re.fullmatch("[0-9a-f]{64}", marker["request_sha256"]),
            "paired entry marker",
        )
        ok = match["status"] == "MATCHED" and reason == "exact_bound_heap"
        if ok:
            check(
                attempt is attempts[-1]
                and not attempt.get("execution_error")
                and case["precondition_result"] == "SAT"
                and case["instance"].get("initial_memory") is not None
                and attempt["execution_source"] == case["generated_source"]
                and file_hash(Path(case["generated_source"]))
                == case["generated_source_sha256"],
                "unconfirmed replay",
            )
        else:
            counts["unconfirmed_proofs"] += 1
        yield Receipt(
            case["id"],
            arm,
            marker["owner"],
            marker["shared"],
            marker["request_sha256"],
            evidence,
            ok,
        )


def reconcile(items, confirmed):
    """Count each nonshared receipt, including retries with the same key."""
    counts = Counter()
    groups = defaultdict(list)
    points = unique(items, lambda p: (p.name, p.arm))
    for item in points.values():
        groups[item.request].append(item)
    for group in groups.values():
        owners = [x for x in group if not x.shared]
        check(
            owners
            and len({x.owner for x in group}) == 1
            and all((x.arm != x.owner) == x.shared for x in group),
            "missing or inconsistent proof owner",
        )
        check(
            len({x.evidence for x in group}) == 1,
            "different evidence for shared request",
        )
        counts["request_keys"] += 1
        counts["proof_requests"] += len(group)
        counts["proof_compilations"] += len(owners)
        for x in group:
            counts[("consumers_" if x.shared else "owners_") + x.arm] += 1
            if x.shared:
                counts["reused_requests"] += 1
                counterpart = points.get((x.name, x.owner))
                # Repeated same-arm requests compile again but do not replace
                # the original future. Do not guess which input created it.
                if len(owners) > 1:
                    counts["ambiguous_input_reuses"] += 1
                elif counterpart and counterpart.request == x.request:
                    counts["same_input_reuses"] += 1
                    if x.admitted and counterpart.admitted and x.name in confirmed:
                        counts["both_admitted"] += 1
                else:
                    counts["other_input_reuses"] += 1
    return counts


def audit_job(work, group, binary, file_hash):
    counts = Counter()
    job = read(work / "job.json")
    report = read(work / "report.json")
    prov = report["provenance"]
    check(
        job["qcp"]["execution"] == "both"
        and report["function"] == job["function"]
        and Path(group["paired"]["report"]) == work / "report.json"
        and Path(report["job"]) == work / "job.json"
        and prov["binary_sha256"] == binary
        and file_hash(work / "job.json")
        == prov["job_sha256"]
        == group["paired"]["job_sha256"],
        "paired job",
    )

    def by_id(rows):
        return unique(rows, lambda x: x["id"])

    bindings = by_id(job["binds"])
    cases = by_id(report["results"])
    ids = cases.keys()
    check(
        ids and ids == bindings.keys() == by_id(group["inputs"]).keys(),
        "paired input IDs",
    )
    for point in group["inputs"]:
        name = point["id"]
        source = work / "inputs" / name
        check(
            file_hash(source / "main.c") == point["main_sha256"]
            and file_hash(source / "entry.json") == point["entry_sha256"]
            and read(source / "entry.json")
            == {k: bindings[name][k] for k in ("args", "memory")}
            and set(bindings[name]) <= {"args", "memory", "id", "spec", "externals"},
            "different captured input",
        )
    counts["inputs"] = len(ids)
    arms, items = {}, []
    for arm in ARMS:
        branch = report["branches"][arm]
        path = Path(branch["report"])
        data = read(path)
        check(
            path.resolve().is_relative_to(work.resolve())
            and path.parent.name == arm
            and data["function"] == job["function"]
            and data["vc_policy"] == branch["vc_policy"]
            and data["vc_policy"]["execution_strategy"] == arm
            and Path(data["job"]) == path.parent / "job.json"
            and file_hash(Path(data["job"])) == data["provenance"]["job_sha256"]
            and file_hash(Path(data["source"])) == data["provenance"]["source_sha256"]
            and all(
                data["provenance"][k] == prov[k]
                for k in ("binary_sha256", "source_sha256", "runtime_source_sha256")
            )
            and not branch["itp"].get("model_calls"),
            "wrong branch",
        )
        arms[arm] = by_id(data["results"])
        check(arms[arm].keys() == ids, "missing branch input")
        for name, case in arms[arm].items():
            check(
                case["status"] == cases[name][arm]["auto_status"],
                "changed branch verdict",
            )
            items.extend(
                receipts(case, arm, path.parent, job["function"], file_hash, counts)
            )

    confirmed = set()
    for name in ids:
        if cases[name].get("same_entry") is not True:
            continue
        a, b = (arms[arm][name] for arm in ARMS)
        check(
            all(
                a.get(k) == b.get(k)
                for k in (
                    "arguments",
                    "bindings",
                    "type_bindings",
                    "spec",
                    "externals",
                    "target_layout",
                )
            )
            and Memory.observed_cells(a["instance"]["initial_memory"])
            == Memory.observed_cells(b["instance"]["initial_memory"]),
            "different entry snapshots",
        )
        confirmed.add(name)
    counts.update(reconcile(items, confirmed))
    return counts


def inventory(run):
    """Ensure a dropped task or input cannot disappear from the denominator."""
    from tools.benchmark import callback_study as cb

    expected = defaultdict(dict)
    for path, checksum in run["manifests"].items():
        check(sha(Path(path)) == checksum, "changed input manifest")
        rows = read(Path(path))
        recovered = {}
        if run.get("callback_mains") and rows and "task" not in rows[0]:
            recovered = {old["id"]: sha256(cb.adapt(cb.ARCHIVE.parent, archived).encode()).hexdigest()
                         for old, archived in cb.match(rows, cb.ARCHIVE, selected_only=True)}
        for row in rows:
            if "task" in row:
                task, name = "fe/" + row["task"], row["id"]
            else:
                task = "qcp/" + str(row["id"])
                job = Path(row["job"])
                check(sha(job) == row["job_sha256"], "original job")
                (binding,) = read(job)["binds"]
                name = binding["id"]
            check(name not in expected[task], "duplicate manifest point")
            driver = recovered.get(row["id"], row.get("main_sha256"))
            expected[task][name] = (row["source_sha256"], driver)
    return expected


def audit(folder, *, partial=False):
    folder = folder.resolve()
    run = read(folder / "run.json")
    integrated = captured_callbacks(run)
    expected = inventory(run)
    if partial:
        groups = [read(p) for p in sorted(folder.glob("*/*/drivers.json"))]
    else:
        groups = read(folder / "manifest.json")
        check(
            {g["task"] for g in groups}
            == expected.keys()
            == {
                str(p.parent.relative_to(folder))
                for p in folder.glob("*/*/drivers.json")
            },
            "incomplete run inventory",
        )
    check(groups, "no completed tasks")
    file_hash = cache(sha)
    totals, excluded = defaultdict(Counter), 0
    for task, group in unique(groups, lambda g: g["task"]).items():
        suite, name = task.split("/")
        check(
            suite in {"fe", "qcp"}
            and name not in {"", ".", ".."}
            and group["inputs"]
            and group == read(folder / task / "drivers.json")
            and expected[task]
            == {
                p["id"]: (p["source_sha256"], p.get("main_sha256"))
                for p in group["inputs"]
            },
            "driver inventory",
        )
        if "fallback" in group:
            check(
                not integrated and "paired" not in group
                and all(
                    p["capture"] == "refused"
                    and p.get("fallback")
                    and p["reason"] == "callback symbol absent"
                    for p in group["inputs"]
                ),
                "unexpected fallback",
            )
            excluded += len(group["inputs"])
            continue
        check(all(p["capture"] == "ok" for p in group["inputs"]), "capture incomplete")
        totals[suite].update(
            audit_job(folder / task, group, run["binary_sha256"], file_hash)
        )
    return {
        "schema": "tespec-paired-admissions/v1",
        "complete": not partial,
        "binary_sha256": run["binary_sha256"],
        "manifest_sha256": None if partial else sha(folder / "manifest.json"),
        "scope": "C-main Require checks with retained kernel receipts",
        "compilation_scope": "successful proof compilations with receipts, excluding failed and internal retries",
        "excluded_callbacks": excluded,
        "suites": dict(totals),
        "total": sum(totals.values(), Counter()),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("out", type=Path, nargs="?")
    parser.add_argument(
        "--partial", action="store_true", help="inspect finished tasks only"
    )
    args = parser.parse_args()

    text = (
        json.dumps(
            audit(args.folder.resolve(), partial=args.partial), sort_keys=True, indent=2
        )
        + "\n"
    )
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text)
    else:
        print(text, end="")


if __name__ == "__main__":
    main()
