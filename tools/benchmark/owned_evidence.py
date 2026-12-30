"""Audit accepted owned-heap replays against a previous effects_main run.

Read the native outputs, VC artifacts and recorded Rocq receipts independently
of the replay decision. The auditor reads the recorded proof without invoking Rocq.
The JSON contains no machine paths. Pass two coverage directories (or two
directories of individual trials for a smaller study) and a new JSON path.
"""

import argparse
import json
import re
import sys
from collections import Counter
from hashlib import sha256
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from spectest import core
from spectest.auto_bound_entry import _STORES
from spectest.concrete_memory import Memory
from tools.benchmark.effects_comparison import check, read, sha, unique

FLAGS = ("call_vc", "assertion_vc", "invariant_vc")
POLICY = (
    "execution_strategy",
    "execution_semantics",
    "declaration_call_policy",
    "annotation_policy",
    *FLAGS,
    "resource_transfers",
    "abstraction_events",
    "sampling_events",
)
ENTRY = (
    "arguments",
    "bindings",
    "type_bindings",
    "spec",
    "target_layout",
    "preconditions",
)


def index(rows):
    return unique(rows, lambda row: row["id"])


def trials(root):
    if (root / "runs").is_dir():
        summary = read(root / "summary.json")
        check(summary["memory_scope"] == "caller", root)
        root = root / "runs"
        receipts = unique(summary["trials"], lambda t: t["task"])
        for row in receipts.values():
            path = root / row["task"] / "drivers.json"
            check(read(path) == {k: v for k, v in row.items() if k != "seconds"}, path)
        check(len(summary["trials"]) == len(list(root.glob("*/drivers.json"))), root)
    return {p.parent.name: p.parent for p in root.glob("*/drivers.json")}


def capture(folder, key, arm):
    """Link the on-disk capture to the job, paired report and exported driver."""
    trial = read(folder / "drivers.json")
    point = index(trial["inputs"])[key]
    job, pair = read(folder / "job.json"), read(folder / "report.json")
    case = index(pair["results"])[key]
    branch = pair["branches"][arm]
    files = folder / "inputs" / key
    initial = read(files / "entry.json")
    driver = case["driver"]
    check(
        point["capture"] == "ok"
        and case["replay"] == "CAPTURE"
        and case["same_entry"]
        and sha(folder / "job.json")
        == trial["paired"]["job_sha256"]
        == pair["provenance"]["job_sha256"]
        and index(job["binds"])[key] == {"id": key, **initial}
        and initial["args"] == case["arguments"]
        and driver["status"] == "EXPORTED"
        and Path(driver["path"]).is_relative_to(folder)
        and sha(Path(driver["path"])) == driver["sha256"]
        and sha(files / "main.c") == point["main_sha256"]
        and sha(files / "entry.json") == point["entry_sha256"]
        and sha(Path(job["source"])) == point["source_sha256"],
        files,
    )
    report = read(Path(branch["report"]))
    result = index(report["results"])[key]
    check(
        result["status"] == case[arm]["auto_status"]
        and branch["vc_policy"] == report["vc_policy"],
        files,
    )
    check(Path(report["report"]).is_relative_to(folder), files)
    hashes = {k: point[k] for k in ("source_sha256", "main_sha256", "entry_sha256")}
    return {**hashes, "driver_sha256": driver["sha256"]}, initial, result, report, case


def native(case, owned, supplied):
    """Cross-check one invocation with the raw executor and its VC manifest."""
    vc, obs, cmd = case["vc"], case["instance"], case["command"]
    artifact = Path(vc["manifest"])
    raw = read(Path(case["stdout"]))
    spec = raw["spec_test"]
    source = Path(case["generated_source"])
    check(
        read(artifact) == {k: v for k, v in vc.items() if k != "manifest"}
        and vc["case_id"] == case["id"]
        and vc["function"] == raw["functionName"]
        and str(source) == raw["fileName"] == vc["source"]
        and sha(source) == case["generated_source_sha256"]
        and f"--input-file={source}" in cmd
        and cmd[cmd.index("--coq-output-dir") + 1] == str(artifact.parent)
        and cmd[cmd.index("--entry-cells") + 1] == supplied.entry_cells(),
        artifact,
    )
    for name, digest in vc["immutable_sha256"].items():
        check(sha(Path(vc["files"][name])) == digest, artifact)
    check(
        raw["preconditions"] == case["preconditions"]
        and spec["precondition_result"] == case["precondition_result"] == "SAT"
        and spec["completed"]
        and not spec["limit_reason"]
        and case["returncode"] == 0
        and spec["overall"] == case["status"]
        and spec["instance"]["entry_branch"] == obs["entry_branch"] == 1
        and (obs.get("entry_confirmed") or obs["complete"])
        and spec["instance"]["predicate_view"] == obs["predicate_view"]
        and spec["vc_results"] == case["vc_results"]
        and case["vc_results"]
        and all(spec[k] == case[k] for k in POLICY)
        and all(("--" + k.replace("_", "-") in cmd) == case[k] for k in FLAGS),
        case["stdout"],
    )
    cells = [
        dict(c, address=int(c["address"]), value=int(c["value"]))
        for c in spec["instance"]["initial_memory"]
    ]
    check(owned.matches(cells) and owned.matches(obs["initial_memory"]), source)
    return source.read_text()


def continuation(source, case):
    """Retain With, Ensure, all other contracts, assertions and the C body."""
    cmd = case["command"]
    name = cmd[cmd.index("--spec") + 1]
    spec = core._find_function_spec(source, case["vc"]["function"], name)
    start, stop = core._require_span(spec.body)
    prefix = spec.body[:start].lstrip()
    check(prefix.startswith(name + " "), case["id"])
    # Paths, projected entry and selected spec may vary, strategy flags may not.
    options = [
        value
        for i, value in enumerate(cmd)
        if not value.startswith("--input-file=")
        and (not i or cmd[i - 1] not in ("--coq-output-dir", "--entry-cells", "--spec"))
    ]
    return (
        source[: spec.start],
        prefix[len(name) :],
        spec.body[stop:],
        source[spec.end :],
        options,
    )


def receipt(key, attempt, orig, owned):
    """Match the entry theorem and its cells to the original immutable goal."""
    proof = attempt["proof"]
    program = proof["proof_program"]
    (heap,) = re.findall(r"Lemma checked_0 : .*?forall state, (.+?) state ->", program)
    stores = re.findall(r"naive_C_Rules.store_(\w+) \((\d+)\) \((-?\d+)\)", heap)
    expected = [(_STORES[t], str(a), str(v)) for a, (t, v) in owned.cells.items()]
    check(Counter(stores) == Counter(expected), f"{key} Rocq heap")
    (pre,) = orig["preconditions"]
    goal = orig["vc"]["immutable_sha256"]["goal"]
    check(
        pre["status"] == "SAT"
        and proof["certificate"] == "KERNEL_CHECKED"
        and proof["proof_roots"] == [pre["goal"]]
        and f"unfold {pre['goal']} in {pre['goal']} in required_at state r" in program
        and proof["proof_program_sha256"] == sha256(program.encode()).hexdigest()
        and proof["manifest_sha256"] == sha(Path(orig["vc"]["manifest"]))
        and proof["goal_sha256"] == goal,
        f"{key} original Require receipt",
    )
    return proof["proof_program_sha256"], goal


def obligations(key, attempt, orig, strategy, new, goal):
    """Map each open original root and check the separate replay verdict."""
    fresh = new["vc"]["immutable_sha256"]["goal"]
    roots = attempt["original_roots"]
    for case, owners in (
        (orig, roots),
        (strategy, attempt.get("strategy_roots", roots)),
    ):
        records = case["vc_results"]
        check(
            owners
            and set(owners) <= set(case["residual_vcs"])
            and set(owners.values())
            == {i for i, v in enumerate(records) if v["status"] == "UNKNOWN"}
            and all(
                root.removeprefix("proof_of_") in records[i]["proof_roots"]
                for root, i in owners.items()
            ),
            f"{key} residual VC mapping",
        )
    check(
        attempt["original_residual_vcs"]
        == orig["residual_vcs"]
        == orig["vc"]["residual_goals"]
        and fresh == attempt["execution_goal_sha256"]
        and fresh not in {goal, strategy["vc"]["immutable_sha256"]["goal"]}
        and all(v["status"] != "UNKNOWN" for v in new["vc_results"]),
        f"{key} original and regenerated obligations",
    )
    if new["status"] == "PASS":
        check(
            all(v["status"] == "VALID" for v in new["vc_results"])
            and not new["residual_vcs"]
            and not new["vc"]["residual_goals"]
            and not new["vc"]["counterexample_goals"],
            f"{key} open replay VC",
        )
    else:
        kinds = {"FAIL": {"return", "entailment"}, "CRASH": {"safety"}}.get(
            new["status"], set()
        )
        check(
            any(
                v["status"] == "INVALID"
                and v["kind"] in kinds
                and any(
                    "proof_of_" + r in new["residual_vcs"] for r in v["proof_roots"]
                )
                for v in new["vc_results"]
            ),
            f"{key} missing negative replay VC",
        )
    return fresh


def replayed(case):
    attempts = (case.get("entry_match") or {}).get("attempts", [])
    matched = any(m.get("kind") == "owned-heap-replay" for m in attempts)
    projected = Path(case.get("generated_source") or "").parent.name == "owned"
    check(matched == projected, (case["id"], "missing replay evidence"))
    return matched


def verify_run(key, arm, entry, new, report, orig):
    """Check one replay against its own native report, independent of version."""
    (attempt,) = new["entry_match"]["attempts"]
    path = Path(attempt["strategy_manifest"])
    strategy = index(read(path.parents[3] / "report.json")["results"])[key]
    check(
        new["entry_match"]["status"] == "MATCHED"
        and attempt["kind"] == "owned-heap-replay"
        and attempt["strategy_manifest"] == strategy["vc"]["manifest"]
        and attempt["original_manifest"] == orig["vc"]["manifest"]
        and attempt["original_source"] == orig["generated_source"]
        and attempt["original_source_sha256"] == orig["generated_source_sha256"]
        and attempt["execution_source"] == new["generated_source"]
        and attempt["execution_status"] == new["status"]
        and orig["status"] == "UNKNOWN"
        and orig["instance"]["predicate_view"]
        and new["instance"]["predicate_view"] is False,
        f"{key} replay provenance",
    )
    full = Memory.from_binding(new["architecture_bits"], entry["memory"])
    owned = Memory.from_binding(full.bits, attempt["owned_cells"])
    frame = full.caller_frame(owned.snapshot())
    check(frame is not None and frame == attempt["caller_frame"], f"{key} caller frame")
    for case in (orig, strategy, new):
        search = case["memory_search"]
        check(
            case["execution_strategy"] == arm
            and case["arguments"] == entry["args"]
            and all(case[k] == orig[k] for k in POLICY + ENTRY)
            and search["fixed"]
            and search["plan"] == orig["memory_search"]["plan"]
            and search["plan"]["cells"] == full.snapshot()
            and search.get("caller_frame", []) == frame,
            f"{key} changed entry, call resources or annotations",
        )
    src, guarded, replay = [
        native(c, owned, owned if c is new else full) for c in (orig, strategy, new)
    ]
    check(
        guarded.startswith(src)
        and re.fullmatch(
            r'(?:\s*/\*@ include strategies "[^"]+" \*/\s*)*', guarded[len(src) :]
        )
        and continuation(guarded, strategy) == continuation(replay, new),
        f"{key} changed program outside Require",
    )
    program_hash, goal = receipt(key, attempt, orig, owned)
    fresh = obligations(key, attempt, orig, strategy, new, goal)
    return (
        src,
        full,
        owned,
        {
            "owned_cells": len(owned.cells),
            "frame_cells": len(frame),
            "transfers": len(new["resource_transfers"]),
            "annotation_policy": new["annotation_policy"],
            "checks": [k for k in FLAGS if new[k]],
            "entry_proof_sha256": program_hash,
            "original_goal_sha256": goal,
            "replay_goal_sha256": fresh,
            "original_open_roots": len(attempt["original_roots"]),
            "replay_vcs": len(new["vc_results"]),
        },
    )


def verify(before, after, key, arm):
    hashes, entry, old, baseline, previous = capture(before, key, arm)
    updated, current, new, report, pair = capture(after, key, arm)
    check(updated == hashes and current == entry, f"{key} changed driver or entry")
    check(report["vc_policy"] == baseline["vc_policy"], f"{key} changed VC policy")
    original_run = index(read(Path(baseline["native_report"]))["results"])[key]
    orig = index(read(Path(report["native_report"]))["results"])[key]
    src, full, owned, evidence = verify_run(key, arm, entry, new, report, orig)
    if replayed(old):
        old_src, _, previous_owned, prior = verify_run(
            key, arm, entry, old, baseline, original_run
        )
        check(previous_owned.snapshot() == owned.snapshot(), (key, "changed footprint"))
        for field in ("entry_proof_sha256", "replay_goal_sha256"):
            evidence["before_" + field] = prior[field]
    else:
        old_src = native(original_run, owned, full)
        check(
            old["vc"]["immutable_sha256"]["goal"] == evidence["original_goal_sha256"],
            (key, "baseline goal"),
        )
    for case in (old, original_run):
        search = case["memory_search"]
        check(
            all(case[k] == orig[k] for k in POLICY + ENTRY)
            and search["fixed"]
            and search["plan"] == orig["memory_search"]["plan"]
            and search.get("caller_frame", [])
            == orig["memory_search"].get("caller_frame", []),
            f"{key} changed baseline entry, call resources or annotations",
        )
    check(
        old_src.replace(
            str(Path(baseline["report"]).parents[1]),
            str(Path(report["report"]).parents[1]),
        )
        == src
        and original_run["vc"]["immutable_sha256"]["goal"]
        == evidence["original_goal_sha256"],
        (key, "changed original source or VC"),
    )
    return {
        "id": key,
        "arm": arm,
        "before": old["status"],
        "after": new["status"],
        "paired_before": previous["status"],
        "paired_after": pair["status"],
        **hashes,
        **evidence,
    }


def audit(baseline, latest):
    old, new = trials(baseline), trials(latest)
    check(old and old.keys() == new.keys(), "trial inventory")
    rows, unresolved = [], Counter()
    for task, folder in sorted(new.items()):
        trial = read(folder / "drivers.json")
        if not trial.get("paired") or "error" in trial["paired"]:
            continue
        pair = read(folder / "report.json")
        for arm, info in pair["branches"].items():
            for key, case in index(read(Path(info["report"]))["results"]).items():
                if "owned_replay" in case:
                    check(case["owned_replay"]["status"] == "INCONCLUSIVE", key)
                    unresolved[arm] += 1
                if replayed(case):
                    rows.append(verify(old[task], folder, key, arm))
    return {
        "trials": len(new),
        "inconclusive": unresolved,
        "verified": len(rows),
        "evidence": rows,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("baseline", "latest", "out"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    result = audit(args.baseline.resolve(), args.latest.resolve())
    with args.out.open("x") as stream:
        json.dump(result, stream, indent=2)
        stream.write("\n")
    print("Verified", result["verified"], "replays across", result["trials"], "trials")
