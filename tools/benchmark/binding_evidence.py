"""Tie inferred higher-order entries and pending call bindings to the original VCs."""

import argparse
import json
import sys
from collections import Counter
from functools import cache
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tools.benchmark.effect_study import SUITES, check, digest, read, rows_at, sha, unique
from tools.benchmark.entry_recovery import checked_entry, image_terms
from tools.benchmark.paired_admissions import identity
from tools.benchmark.vc_transitions import cases, context, records


def unsubmitted(key, provenance, case, indices):
    """Account for an emitted guard even when the arm stops before Auto."""
    route = case.get("auto_route") or {}
    if not indices or route.get("status") != "NOT_RUN":
        return {}
    native = read(Path(case["stdout"]))["spec_test"]
    check(
        native["execution_strategy"] == key[-1]
        and native["overall"] == case["status"] == route["native_status"] == "UNKNOWN"
        and route["attempted"] == 0 and route["results"] == []
        and native["vc_results"] == case["vc_results"]
        and not case["instance"]["complete"],
        (key, "unsubmitted guard"),
    )
    goal, ctx = context(provenance, case)
    result = {}
    for index in indices:
        vc = native["vc_results"][index]
        check(vc["status"] == "UNKNOWN" and vc["binding_guard"], (key, index))
        result[str(index)] = {
            "kind": vc["kind"], "roots": " ".join(vc["proof_roots"]),
            "goal": goal, "identity": digest([ctx, index, vc]),
            "status": "UNSUBMITTED", "certificate": "NOT_CHECKED",
            "reason": case["reason"], "proof": "",
        }
    return result


def image_receipt(key, case, folder, file_hash):
    match = case.get("entry_match") or {}
    if match.get("status") != "MATCHED":
        return {}
    terms = image_terms(case)
    if not terms:
        return {}
    attempt = match["attempts"][-1]
    proof = checked_entry(key, attempt)
    program = attempt["proof"]["proof_program"]
    memory = case["memory_search"]
    check(proof and memory["fixed"] and memory["exact_memory_match"], key)
    for v in terms.values():
        check(
            any(
                v["rocq"] in line and "is_ground t" in line
                for line in program.splitlines()
            ),
            (key, "ungrounded term"),
        )
    pair = read(folder / key[0] / key[1] / "report.json")
    directory = Path(pair["branches"][key[3]]["report"]).parent
    context = identity(attempt, case, directory, pair["function"], file_hash)
    return dict(terms=terms, context=context, **proof)


def inventory(folder):
    selected = {}
    file_hash = cache(sha)
    for key, provenance, case in cases(folder):
        image = image_receipt(key, case, folder, file_hash)
        guards = [
            i
            for i, v in enumerate(case.get("vc_results", []))
            if v.get("binding_guard")
        ]
        instance = case.get("instance") or {}
        check(len(guards) == instance.get("binding_proposals", 0), (key, "proposals"))
        if guards or image:
            selected[key] = {
                "key": key,
                "image": image,
                "guards": unsubmitted(key, provenance, case, guards),
                "indices": guards,
                "pending": instance.get("pending_effect_vcs", []),
                "status": case["status"],
            }
    wanted = {k for k, row in selected.items() if row["indices"]}
    for (*arm, index), evidence in records(folder, wanted=wanted):
        row = selected[tuple(arm)]
        if index in row["indices"]:
            check(str(index) not in row["guards"], "duplicate guard")
            row["guards"][str(index)] = evidence
    return list(selected.values())


def summarize(rows, calls):
    by_arm = unique(rows, lambda r: tuple(r["key"]))
    counts = Counter()
    images, guards = set(), set()
    for key, row in by_arm.items():
        point, mode = key[:3], key[3]
        call = calls[point]
        check(
            call["entry"] == "C"
            and mode in {"inline", "modular"}
            and call["after_" + mode] == row["status"],
            key,
        )
        if image := row["image"]:
            images.add(point)
            check(
                image["roots"]
                and image["terms"]
                and all(
                    len(image[k]) == 64
                    for k in ("source", "original_goal", "proof", "context")
                ),
                key,
            )
            other = by_arm[(*point, "modular" if mode == "inline" else "inline")]
            # Arm-local C includes are staged under different directories.
            # The original Require, its binders, layout and proof environment
            # must still coincide. Keep both per-arm source digests.
            check(
                other["image"] == dict(image, source=other["image"]["source"]),
                (key, "distinct entry proofs"),
            )
        check(sorted(map(int, row["guards"])) == row["indices"], (key, "guard IDs"))
        certified = 0
        for i, vc in row["guards"].items():
            guards.add(point)
            check(
                vc["kind"] == "partial_solve"
                and vc["roots"]
                and len(vc["goal"]) == len(vc["identity"]) == 64,
                key,
            )
            counts[mode + "_" + vc["status"]] += 1
            if vc["status"] == "UNSUBMITTED":
                check(
                    row["status"] == "UNKNOWN"
                    and vc["reason"] == call["after_" + mode + "_reason"]
                    and not call["after_" + mode + "_kernel_vcs"]
                    and not vc["proof"] and vc["certificate"] == "NOT_CHECKED",
                    (key, "spurious guard receipt"),
                )
            elif vc["status"] == "VALID":
                certified += 1
                check(
                    vc["certificate"] == "KERNEL_CHECKED"
                    and len(vc["proof"]) == 64
                    and int(i) not in row["pending"],
                    (key, i),
                )
            else:
                check(int(i) in row["pending"] and row["status"] == "UNKNOWN", (key, i))
        check(certified <= call["after_" + mode + "_kernel_vcs"], key)

    def panel(keys):
        return {
            "inputs": len(keys),
            "new_exits": sum(
                not calls[k]["before_complete"] and calls[k]["after_complete"]
                for k in keys
            ),
            "paired": Counter(
                calls[k]["before_paired"] + "/" + calls[k]["after_paired"]
                for k in sorted(keys)
            ),
        }

    return {"images": panel(images), "guarded": panel(guards), "checks": counts}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("data", type=Path)
    parser.add_argument("--series", default="witnesses")
    args = parser.parse_args()
    calls = unique(
        (
            r
            for p in SUITES.values()
            for r in rows_at(args.data / p / f"{args.series}.csv")
        ),
        lambda r: (r["suite"], r["task"], r["input"]),
    )
    rows = inventory(args.run)
    result = {
        "binary_sha256": read(args.run / "run.json")["binary_sha256"],
        "manifest_sha256": sha(args.run / "manifest.json"),
        "inputs": rows,
        "summary": summarize(rows, calls),
    }
    dest = args.data / "paper/evidence" / f"{args.series}-bindings.json"
    dest.write_text(json.dumps(result, indent=2) + "\n")
    print(result["summary"])
