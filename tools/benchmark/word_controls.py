"""Challenge Auto with a one-element change to the final imported word proposal.

Use the exact captured arguments, memory and inline policy. Run a second
job with the proposal generator perturbed. Never change the contract, the
caller, the proof procedure, the primary evidence or the executor binary.
"""

import argparse
import json
import sys
from collections import Counter
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from spectest import effect_words
from spectest.core import run_job
from tools.benchmark.effect_study import check, digest, read, sha
from tools.benchmark.main_study import save
from tools.benchmark.vc_transitions import context, parent_status


def change_one(batches):
    """Pick by position and spelling, independently of the checked result."""
    for i in reversed(range(len(batches))):
        for term, word in sorted(batches[i].items()):
            if not word:
                continue
            head, *rest = word.split(",")
            # Remain in range even when the first cell lies on a type bound.
            replacement = str(int(head) - 1 if int(head) > 0 else int(head) + 1)
            return i, term, ",".join([replacement, *rest])
    raise ValueError("no nonempty proposal")


def post_proofs(case, goal):
    proofs = []
    for event in case["instance"]["external_calls"]:
        if "post" not in event["validation"]:
            continue
        i = event.get("post_guard_vc", event["guard_vc"])
        source = case["vc_results"][i]
        decision = source["auto_decision"]
        check(decision["vc_index"] == i and source["kind"] == "partial_solve", event)
        check(parent_status(case, source, decision) == "VALID", event)
        path = Path(decision["artifact"])
        check(sha(path) == decision["sha256"], path)
        body = read(path)
        check(
            body["goal_sha256"] == goal
            and body["manifest_sha256"] == sha(Path(case["vc"]["manifest"]))
            and body["proof_roots"] == source["proof_roots"]
            and body["proof_program_sha256"]
            == sha256(body["proof_program"].encode()).hexdigest()
            and all(
                body["input"]["vc"][k] == source[k] for k in ("kind", "path", "goal")
            )
            and body["certificate"] == decision["certificate"] == "KERNEL_CHECKED"
            and body["status"] == "VALID"
            and body["vc_index"] == i,
            path,
        )
        proofs.append(
            {
                "index": i,
                "roots": source["proof_roots"],
                "proof": body["proof_program_sha256"],
            }
        )
    check(len({p["index"] for p in proofs}) == len(proofs), "shared guard")
    return proofs


def challenge(path, binding, batches, directory):
    job = read(path)
    check(job["qcp"]["execution"] == "inline" and job["qcp"]["call_vc"], path)
    job.pop("output_dir", None)
    job["binds"] = [binding]
    directory.mkdir(parents=True)
    save(directory / "job.json", job)
    index, key, replacement = change_one(batches)
    propose = effect_words.propose
    queries = []

    def changed(*args):
        result = propose(*args)
        i = len(queries)
        queries.append(result)
        if i <= index:
            check(result == batches[i], "changed proposal prefix")
        if i == index:
            return {**result, key: replacement}
        return result

    with patch.object(effect_words, "propose", changed):
        replay = run_job(directory / "job.json", directory)
    [case] = replay["results"]
    records = case.get("effect_queries", [])
    check(
        len(records) > index and records[index]["proposals"][key] == replacement,
        "mutated proposal was never tried",
    )
    return replay, index, key, replacement


def experiment(group, folder, work):
    report = read(folder / "report.json")
    inline = Path(report["branches"]["inline"]["report"])
    branch = read(inline)
    policy = inline.parent / "job.json"
    job = read(policy)
    prov = branch["provenance"]
    check(sha(policy) == prov["job_sha256"], policy)
    points = {p["id"]: p for p in group["inputs"]}
    for case in branch["results"]:
        batches = [q["proposals"] for q in case.get("effect_queries", [])]
        if not batches:
            continue
        uid = case["id"]
        point = points[uid]
        check(sha(Path(point["driver"])) == point["main_sha256"], uid)
        captured = folder / "inputs" / uid / "entry.json"
        check(sha(captured) == point["entry_sha256"], uid)
        binding = dict(read(captured), id=uid)
        check(binding in job["binds"], "unexpected hints")
        goal, _ = context(prov, case)
        row = {
            "task": group["task"],
            "input": uid,
            "main_sha256": point["main_sha256"],
            "entry_sha256": point["entry_sha256"],
            "binary_sha256": prov["binary_sha256"],
            "goal_sha256": goal,
            "inline": case["status"],
            "requests": len(batches),
            "proposals": sum(map(len, batches)),
            "proposals_sha256": digest(batches),
        }
        if case["status"] != "PASS" or not any(any(q.values()) for q in batches):
            yield row
            continue
        row["guards"] = post_proofs(case, goal)
        check(row["guards"], "accepted proposals lack any post proof")
        replay, index, key, value = challenge(
            policy,
            binding,
            batches,
            work / group["task"] / uid,
        )
        for field in ("binary_sha256", "source_sha256", "runtime_source_sha256"):
            check(replay["provenance"][field] == prov[field], field)
        [changed] = replay["results"]
        for field in (
            "arguments",
            "bindings",
            "type_bindings",
            "spec",
            "target_layout",
            "execution_strategy",
            "call_vc",
            "assertion_vc",
            "invariant_vc",
        ):
            check(changed[field] == case[field], field)
        obs = changed.get("instance", {})
        row["control"] = {
            "round": index + 1,
            "change_sha256": digest([key, value]),
            "status": changed["status"],
            "reason": changed["reason"],
            "complete": bool(obs.get("complete")),
            "pending": obs.get("pending_effect_vcs", []),
        }
        yield row


def summary(rows):
    controls = [r["control"] for r in rows if "control" in r]
    return {
        "inputs": len(rows),
        "requests": sum(r["requests"] for r in rows),
        "proposals": sum(r["proposals"] for r in rows),
        "post_guards": sum(len(r.get("guards", ())) for r in rows),
        "inline": Counter(r["inline"] for r in rows),
        "controls": len(controls),
        "control_status": Counter(c["status"] for c in controls),
        "control_reason": Counter(c["reason"] for c in controls),
        "control_complete": sum(c["complete"] for c in controls),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="main_study output")
    parser.add_argument("work", type=Path, help="new directory for control jobs")
    args = parser.parse_args()
    args.work.mkdir(parents=True)
    rows = []
    for path in sorted(args.folder.glob("*/*/drivers.json")):
        group = read(path)
        if "paired" not in group:
            continue
        for row in experiment(group, path.parent, args.work):
            print(row["task"], row["input"], row.get("control"), flush=True)
            rows.append(row)
    result = summary(rows)
    save(args.work / "words.json", {"summary": result, "inputs": rows})
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
