"""Refute fixed Require instances on the FormalEval C drivers that failed admission.

This separate replay attempts the negative arm of the original entry decision
once per shared VC. A reported input exclusion also needs a successful replay
of the quantified negative claim over every compatible binding.
"""

import argparse
import json
import sys
import time
from collections import Counter
from functools import cache
from hashlib import sha256
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from spectest.auto_entry_decide import decide_entry
from spectest.auto_entry_domain import refute_input
from spectest.concrete_memory import Memory
from tools.benchmark.effect_study import check, digest, read, sha, unique
from tools.benchmark.paired_admissions import ARMS, audit_job, inventory


def instance(case, directory, function, capture):
    """Require equal propositions, substitutions and imports across both arms."""
    match = case["entry_match"]
    (attempt,) = match["attempts"]
    (pre,) = case["preconditions"]
    vc = case["vc"]
    root = pre["goal"]
    check(
        (case["status"], match["status"], pre["status"], case["reason"])
        in {
            ("UNKNOWN", "UNKNOWN", "UNKNOWN", "concrete_entry_unavailable"),
            ("INVALID", "REJECTED", "UNSAT", "input_violates_require"),
        }
        and attempt["candidate"] == 0
        and attempt["reason"] in {"compiler_rejected", "timeout"}
        and case["arguments"] == capture["args"],
        "ambiguous failed binding",
    )
    paths = [Path(vc["manifest"]), Path(vc["source"]), Path(vc["files"]["goal"])]
    check(
        all(p.resolve().is_relative_to(directory.resolve()) for p in paths)
        and dict(read(paths[0]), manifest=str(paths[0])) == vc
        and vc["source"] == case["generated_source"]
        and vc["function"] == function
        and vc["case_id"] == case["id"]
        and vc["target_layout"] == case["target_layout"]
        and vc["residual_goals"] == ["proof_of_" + root]
        and sha(paths[1]) == case["generated_source_sha256"]
        and sha(paths[2]) == vc["immutable_sha256"]["goal"],
        "changed entry VC",
    )
    imports = {
        field: [(d["module"], d["sha256"], d.get("compiled_sha256")) for d in vc[field]]
        for field in (
            "coq_dependencies",
            "generated_coq_dependencies",
            "runtime_dependencies",
        )
    }
    return {
        "root": root,
        "binding_sha256": digest(
            [case[k] for k in ("arguments", "bindings", "type_bindings", "spec")]
        ),
        "generated_source_sha256": case["generated_source_sha256"],
        "goal_sha256": vc["immutable_sha256"]["goal"],
        "context_sha256": digest(
            [imports, vc.get("opaque_imports"), vc["target_layout"]]
        ),
    }


def refute(case, key, timeout_ms):
    target = "proof_of_" + key["root"]
    diag = {}
    proof = decide_entry(
        case, {target}, timeout_ms, diagnostics=diag, refute_ground=True
    )
    if proof is None:
        reason = diag.get("reason")
        check(reason in {"compiler_rejected", "timeout"}, "unable to replay VC")
        return {"decision": "UNKNOWN", "reason": reason}
    check(
        proof["certificate"] == "KERNEL_CHECKED"
        and proof["status"] == proof["entry_decision"] == "UNSAT"
        and proof["targets"] == [target]
        and proof["proof_roots"] == [key["root"]]
        and proof["goal_sha256"] == key["goal_sha256"]
        and proof["manifest_sha256"] == sha(Path(case["vc"]["manifest"]))
        and proof["proof_program_sha256"]
        == sha256(proof["proof_program"].encode()).hexdigest(),
        "unconfirmed refutation",
    )
    return {
        "decision": "BINDING_UNSAT",
        "certificate": proof["certificate"],
        "proof_program_sha256": proof["proof_program_sha256"],
        "assumptions": proof["assumptions"],
        "compiler_sha256": proof["compiler"]["sha256"],
        "support_sha256": digest(proof["compiler"]["proof_dependencies"]),
    }


def domain_refutation(pair, capture, timeout_ms):
    """Independently rebuild a generalized exclusion at the captured entry."""
    check(len(pair) == len(ARMS), "missing refutation arm")
    keys = []
    fresh = None
    for case, directory in pair:
        proof = case["entry_match"]["proof"]
        native = unique(
            read(directory / "native/report.json")["results"], lambda r: r["id"]
        )[case["id"]]
        check(
            all(
                native[f] == case[f]
                for f in (
                    "arguments",
                    "bindings",
                    "type_bindings",
                    "generated_inputs",
                    "memory_search",
                    "spec",
                    "vc",
                    "target_layout",
                    "generated_source_sha256",
                )
            ),
            "different native entry",
        )
        check(
            native["preconditions"]
            == [
                {
                    "goal": case["preconditions"][0]["goal"],
                    "status": "UNKNOWN",
                    "proof": "manual",
                }
            ],
            "not an open precondition",
        )
        memory = Memory.from_binding(
            case["target_layout"]["architecture_bits"], capture["memory"]
        )
        check(
            memory.snapshot() == case["memory_search"]["plan"]["cells"],
            "changed C snapshot",
        )
        if fresh is None:
            fresh = refute_input(native, memory, time.monotonic() + timeout_ms / 1000)
            check(
                fresh
                and fresh["certificate"] == "KERNEL_CHECKED"
                and fresh["status"] == fresh["entry_decision"] == "UNSAT",
                "domain exclusion did not replay",
            )
        check(
            proof["manifest_sha256"] == sha(Path(case["vc"]["manifest"]))
            and all(
                proof[k] == fresh[k]
                for k in (
                    "certificate",
                    "goal_sha256",
                    "proof_roots",
                    "proof_program",
                    "proof_program_sha256",
                    "targets",
                    "observation",
                    "status",
                    "assumptions",
                    "reason",
                    "entry_decision",
                )
            )
            and all(
                proof["compiler"][k] == fresh["compiler"][k]
                for k in ("proof_dependencies", "sha256", "qcp_prelude_object_sha256")
            ),
            "changed input refutation",
        )
        keys.append(proof["compiler"]["paired_entry"])
    check(
        len({r["request_sha256"] for r in keys}) == 1
        and len({r["owner"] for r in keys}) == 1
        and keys[0]["owner"] in ARMS
        and all(r["shared"] is (r["owner"] != arm) for r, arm in zip(keys, ARMS)),
        "inconsistent refutation sharing",
    )
    return {
        "decision": "INPUT_UNSAT",
        "observation": fresh["observation"],
        "certificate": fresh["certificate"],
        "proof_program_sha256": fresh["proof_program_sha256"],
        "assumptions": fresh["assumptions"],
        "compiler_sha256": fresh["compiler"]["sha256"],
        "support_sha256": digest(fresh["compiler"]["proof_dependencies"]),
    }


def audit(folder, timeout_ms):
    folder = folder.resolve()
    run = read(folder / "run.json")
    check(run["without_hints"], "hints")
    expected = {k: v for k, v in inventory(run).items() if k.startswith("fe/")}
    check(expected, "missing FormalEval inventory")
    file_hash = cache(sha)
    rows = []
    for task, points in sorted(expected.items()):
        directory = folder / task
        group = read(directory / "drivers.json")
        names = unique(group["inputs"], lambda r: r["id"])
        check(
            group["task"] == task
            and all(p["capture"] == "ok" for p in names.values())
            and points
            == {n: (p["source_sha256"], p["main_sha256"]) for n, p in names.items()},
            "FormalEval inventory",
        )
        audit_job(directory, group, run["binary_sha256"], file_hash)
        report = read(directory / "report.json")
        arms = [Path(report["branches"][a]["report"]) for a in ARMS]
        cases = [unique(read(p)["results"], lambda r: r["id"]) for p in arms]
        for name, point in names.items():
            pair = [c[name] for c in cases]
            if not any(
                c["reason"] in {"concrete_entry_unavailable", "input_violates_require"}
                for c in pair
            ):
                continue
            capture = read(directory / "inputs" / name / "entry.json")
            left, right = [
                instance(c, path.parent, report["function"], capture)
                for c, path in zip(pair, arms)
            ]
            check(
                left == right and pair[0]["status"] == pair[1]["status"],
                "different failed Require instances",
            )
            decision = (
                domain_refutation(
                    [(c, p.parent) for c, p in zip(pair, arms)], capture, timeout_ms
                )
                if pair[0]["status"] == "INVALID"
                else refute(pair[0], left, timeout_ms)
            )
            rows.append(
                {
                    "task": task.split("/")[1],
                    "input": name,
                    "main_sha256": point["main_sha256"],
                    "entry_sha256": point["entry_sha256"],
                    "admission_reasons": {
                        arm: c["entry_match"]["attempts"][0]["reason"]
                        for arm, c in zip(ARMS, pair)
                    },
                    **left,
                    **decision,
                }
            )
    observed = any(row["decision"] == "INPUT_UNSAT" for row in rows)
    return {
        "schema": "tespec-ground-rejections/v2"
        if observed
        else "tespec-ground-rejections/v1",
        "scope": "FormalEval failed admissions and observed input exclusions"
        if observed
        else "FormalEval failed admissions, inferred binding only",
        "binary_sha256": run["binary_sha256"],
        "drivers": sum(map(len, expected.values())),
        "timeout_ms": timeout_ms,
        "counts": Counter(r["decision"] for r in rows),
        "inputs": rows,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--timeout-ms", type=int, default=20000)
    args = parser.parse_args()
    result = audit(args.folder, args.timeout_ms)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, sort_keys=True, indent=2) + "\n")
