"""Challenge call witnesses by shortening one output column per inline trace.

Read trusted local main-study reports. Replay the archived command in a new
directory, changing only the VC destination and one --effect-values entry.
Run Auto before proving the negation of the changed guard independently.
The audit succeeds only if this guard alone blocks an otherwise valid trace.
"""

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from spectest.auto_decide import _audited_program, check_original_decision
from spectest.auto_route import run_auto
from spectest.auto_vc import path_record
from spectest.core import _executor_result, _write_vc_manifest
from spectest.instance import check_observation
from tools.benchmark.effect_study import check, digest, read, sha
from tools.benchmark.main_study import save


def truncate(command):
    """Prefer a nested column so a parallel address vector can remain intact."""
    flag = "--effect-values"
    if flag not in command:
        return
    index = command.index(flag) + 1
    entries = command[index].split(";")
    if not all(any(s.startswith(p) for s in entries) for p in ("I:", "O:")):
        return
    check(command.count(flag) == 1, "multiple effect batches")
    choices = []
    for i, text in enumerate(entries):
        if not text.startswith("O:"):
            continue
        key, encoded = text.split("=", 1)
        values = json.loads(encoded)
        if not isinstance(values, list) or not values:
            continue
        nested = all(
            isinstance(xs, list) and all(type(x) is int for x in xs) for xs in values
        )
        if nested or all(type(x) is int for x in values):
            choices.append((nested, i, key, values))
    check(choices, "no non-empty numeric output column")
    _, i, key, before = max(choices, key=lambda x: x[0])
    check(sum(e.startswith(key + "=") for e in entries) == 1, "ambiguous column")
    after = before[:-1]
    entries[i] = key + "=" + json.dumps(after, separators=(",", ":"))
    changed = command.copy()
    changed[index] = ";".join(entries)
    return changed, {"column": key, "before": before, "after": after}


def negate(roots):
    """Check every disjunct on the empty heap, then refute a closed equality."""
    lemmas = [
        rf"""
Lemma checked_{i} : Coq.Init.Logic.not {root}.
Proof.
  unfold {root}. intro claim.
  repeat match goal with H : _ \/ _ |- _ => destruct H as [H|H] end;
    specialize (claim (@SimpleC.SL.ConAssertion.empty_state naive_C_Rules.sts)
      (Coq.Init.Logic.conj Coq.Init.Logic.I
       (@SimpleC.SL.ConAssertion.empty_state_is_empty naive_C_Rules.sts)));
    cbv beta iota zeta delta [naive_C_Rules.coq_prop naive_C_Rules.andp] in claim;
    repeat match goal with H : _ /\ _ |- _ => destruct H end;
    match goal with H : _ = _ |- _ => vm_compute in H; discriminate H end.
Qed.
"""
        for i, root in enumerate(roots)
    ]
    return _audited_program("Module TeSpecAutoDecide.\n", lemmas, len(roots))


def replay(report, original, command, work):
    source = Path(original["generated_source"])
    check(
        sha(source) == original["generated_source_sha256"]
        and "--input-file=" + str(source) in command,
        "changed generated input",
    )
    vc = work / "vc"
    vc.mkdir(parents=True)
    check(command.count("--coq-output-dir") == 1, "missing output flag")
    command[command.index("--coq-output-dir") + 1] = str(vc)
    p = subprocess.run(command, check=False, cwd=work, capture_output=True, timeout=60)
    stdout = work / "executor.json"
    stdout.write_bytes(p.stdout)
    (work / "stderr.log").write_bytes(p.stderr)
    check(p.returncode in (0, 3), "executor error")
    text = p.stdout.decode()
    old = original["vc"]
    manifest = _write_vc_manifest(
        vc,
        source,
        Path(report["source"]),
        Path(old["qcip_root"]),
        report["function"],
        original["id"],
        executor_output=text,
        include_dirs=[Path(x[2:]) for x in command if x.startswith("-I")],
        opaque_imports=old.get("opaque_imports"),
    )

    def signature(deps):
        return [(d["module"], d["sha256"], d.get("compiled_sha256")) for d in deps]

    for k in ("runtime_dependencies", "generated_coq_dependencies", "coq_dependencies"):
        check(signature(manifest[k]) == signature(old[k]), k)
    flags = tuple(original[k] for k in ("call_vc", "assertion_vc", "invariant_vc"))
    case = _executor_result(
        text, p.returncode, manifest, expected_strategy="inline", expected_vcs=flags
    )
    check_observation(case, text, original.get("generated_inputs"))
    for k in (
        "id",
        "arguments",
        "bindings",
        "type_bindings",
        "generated_inputs",
        "generated_source",
        "generated_source_sha256",
    ):
        if k in original:
            case[k] = original[k]
    case.update(
        stdout=str(stdout),
        stderr=str(work / "stderr.log"),
        returncode=p.returncode,
        command=command,
        vc=manifest,
    )
    policy = report["vc_policy"]
    native = {
        "schema": "qcp-spectest-report/v1",
        "results": [case],
        "function": report["function"],
        "vc_policy": policy,
    }
    save(work / "native.json", native)
    auto = run_auto(
        native,
        work / "auto",
        timeout_ms=policy["smt_timeout_ms"],
        rocq_timeout_ms=policy["rocq_timeout_ms"],
    )
    return case, auto["results"][0]


def control(report, original, command, mutation, work):
    check(original["status"] == "PASS" and original["instance"]["complete"], "baseline")
    previous = Path(original["stdout"])
    check(sha(previous) == original["auto_route"]["executor_sha256"], "archive")
    source_sha256 = report["provenance"]["source_sha256"]
    check(source_sha256 == sha(Path(report["source"])), "changed original source")
    original_manifest = Path(original["vc"]["manifest"])
    entry = original["entry_match"]["attempts"][-1]
    entry_manifest = Path(entry["original_manifest"])
    check(
        read(original_manifest)["immutable_sha256"]
        == original["vc"]["immutable_sha256"]
        and sha(entry_manifest) == entry["proof"]["manifest_sha256"],
        "changed manifest",
    )
    old = read(previous)["spec_test"]
    case, auto = replay(report, original, command, work)
    new = read(Path(case["stdout"]))["spec_test"]
    before, after = old["instance"], new["instance"]
    check(after["binding_proposals"] == before["binding_proposals"] > 0, "no binding")
    check(new["completed"] and after["return_count"] == 1, "no return")
    check(
        all(
            before[k] == after[k]
            for k in ("return_value", "initial_memory", "final_memory")
        ),
        "changed execution",
    )
    changes = [
        (a, b)
        for a, b in zip(before["external_calls"], after["external_calls"], strict=True)
        if a != b
    ]
    check(len(changes) == 1, "expected one changed call")
    ((a, b),) = changes
    check(dict(a, post=b["post"]) == b and b["post"] != a["post"], "call changed")
    pre, post = b["guard_vc"], b["post_guard_vc"]
    check(
        type(pre) is int
        and type(post) is int
        and pre != post
        and {pre, post} <= set(case["instance"]["pending_effect_vcs"]),
        "no guard",
    )
    old_vcs, new_vcs = old["vc_results"], new["vc_results"]
    check(
        [i for i, (x, y) in enumerate(zip(old_vcs, new_vcs, strict=True)) if x != y]
        == [post],
        "other changed VC",
    )
    check(
        new_vcs[pre].get("binding_guard") and new_vcs[pre]["proof_roots"],
        "no binding guard",
    )
    guard = new_vcs[post]
    check(
        guard == dict(old_vcs[post], goal=guard["goal"])
        and guard["proof_roots"]
        and guard["kind"] == "partial_solve"
        and guard["status"] == "UNKNOWN",
        "changed guard identity",
    )
    info = auto["auto_route"]
    check(
        info["parent_coverage"]
        and info["original_goal_sha256"] == case["vc"]["immutable_sha256"]["goal"],
        "unmapped root",
    )
    check(
        all(
            info["proof_root_vc_indices"]["proof_of_" + r] == post
            for r in guard["proof_roots"]
        ),
        "wrong guard owner",
    )
    check(
        auto["overall"] == auto["test_result"] == auto["status"] == "UNKNOWN"
        and auto["satisfied"] is None
        and not auto["instance"]["complete"]
        and post in auto["instance"]["pending_effect_vcs"],
        "unguarded result",
    )
    vcs = auto["vc_results"]
    check(
        [i for i, v in enumerate(vcs) if v["status"] != "VALID"] == [post]
        and vcs[pre]["status"] == "VALID"
        and any(v["kind"] == "return" for v in vcs),
        "another blocker",
    )
    returns = [
        {"index": i, "roots": v.get("proof_roots", []), "status": v["status"]}
        for i, v in enumerate(vcs)
        if v["kind"] == "return"
    ]
    proof = check_original_decision(
        case, path_record(case["target_layout"], guard), time.monotonic() + 60, negate
    )
    check(
        proof["certificate"] == "KERNEL_CHECKED"
        and proof["proof_roots"] == guard["proof_roots"],
        "missing refutation",
    )
    save(work / "refutation.json", dict(proof, polarity="negated", guard_vc=post))
    return {
        "input": case["id"],
        "mutation": mutation,
        "command_sha256": digest(command),
        "source_sha256": source_sha256,
        "generated_source_sha256": original["generated_source_sha256"],
        "original_manifest_sha256": sha(original_manifest),
        "entry_manifest_sha256": sha(entry_manifest),
        "entry_goal_sha256": entry["proof"]["goal_sha256"],
        "manifest_sha256": proof["manifest_sha256"],
        "original_command_sha256": digest(original["command"]),
        "original_executor_sha256": sha(previous),
        "executor_sha256": sha(Path(case["stdout"])),
        "binding_proposals": after["binding_proposals"],
        "guard_vc": pre,
        "post_guard_vc": post,
        "return_value": after["return_value"],
        "final_memory_sha256": digest(after["final_memory"]),
        "original_guard_sha256": digest(old_vcs[post]),
        "changed_guard_sha256": digest(guard),
        "return_vcs": returns,
        "overall": auto["status"],
        "complete": auto["instance"]["complete"],
        "original_status": original["status"],
        "changed_guard_status": vcs[post]["status"],
        "pre_guard_status": vcs[pre]["status"],
        "post_guard_pending": post in auto["instance"]["pending_effect_vcs"],
        "binding_roots": new_vcs[pre]["proof_roots"],
        "binding_guard_sha256": digest(new_vcs[pre]),
        "valid_vcs": len(vcs) - 1,
        "blocked_vcs": [post],
        "negated_roots": proof["proof_roots"],
        "certificate": proof["certificate"],
        "assumptions": proof["assumptions"],
        "original_goal_sha256": original["vc"]["immutable_sha256"]["goal"],
        "goal_sha256": proof["goal_sha256"],
        "proof_sha256": proof["proof_program_sha256"],
        "refutation_sha256": sha(work / "refutation.json"),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "archive", type=Path, help="main study or one inline/report.json"
    )
    parser.add_argument("output", type=Path, help="fresh evidence directory")
    parser.add_argument(
        "--binary", type=Path, required=True, help="trusted original executor"
    )
    args = parser.parse_args()
    out, source = args.output.resolve(), args.archive.resolve()
    out.mkdir(parents=True)
    controls = []
    paths = [source] if source.is_file() else sorted(source.rglob("inline/report.json"))
    for path in paths:
        report = read(path)
        for case in report["results"]:
            proposal = truncate(case.get("command", []))
            if not proposal or case.get("execution_strategy") != "inline":
                continue
            command, mutation = proposal
            check(
                command[0] == report["qcp_binary"] == str(args.binary.resolve())
                and sha(Path(command[0])) == report["provenance"]["binary_sha256"],
                "executor",
            )
            label = str(len(controls))
            row = control(report, case, command, mutation, out / label)
            controls.append(dict(row, directory=label, report_sha256=sha(path)))
            print(
                label, path, case["id"], row["overall"], row["certificate"], flush=True
            )
    check(controls, "no input/output column pairs")
    save(
        out / "controls.json",
        {
            "schema": "tespec-column-controls/v1",
            "script_sha256": sha(Path(__file__)),
            "binary_sha256": sha(args.binary),
            "controls": controls,
        },
    )


if __name__ == "__main__":
    main()
