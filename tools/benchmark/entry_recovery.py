"""Attribute newly completed C executions to observable changes in their entries."""

import argparse
import json
import sys
from collections import Counter
from hashlib import sha256
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tools.benchmark.effect_study import (
    REVERSE_SERIES,
    SUITES,
    check,
    observed,
    read,
    rows_at,
    sha,
    unique,
)
from tools.benchmark.vc_transitions import cases


def image_terms(case):
    """Identify the fully applied binary lambdas emitted by image synthesis."""
    terms = {
        k: v
        for k, v in case.get("bindings", {}).items()
        if isinstance(v, dict) and "rocq" in v and k in case["generated_inputs"]
    }
    # Keep the generated lambda, including the full term and its type.
    # A successfully checked application need not have a nonempty image.
    if not any(
        v["rocq"].startswith("(fun r s => ") and v["type"].endswith(" -> Prop")
        for v in terms.values()
    ):
        return {}
    return terms


def classify(before, after, proof, attempt):
    """Classify only changes to inferred names on an exact fixed capture."""
    mem = after["memory_search"]
    if not (mem.get("fixed") and mem.get("exact_memory_match")):
        return "other"
    old, new = (r.get("bindings", {}) for r in (before, after))
    inferred = set(after["generated_inputs"])
    diff = {k: v for k, v in new.items() if k not in old or old[k] != v}
    if proof.get("entry_scope"):
        check(old == new and inferred and inferred <= new.keys(), "scope inputs")
        check(not inferred & (after["arguments"].keys() | after["type_bindings"].keys()), "With")
        check(before["generated_source_sha256"] == attempt["original_source_sha256"], "source")
        check(before["vc"]["immutable_sha256"]["goal"] == proof["goal_sha256"], "same VC")
        for symbol, modules in proof["entry_scope"].items():
            check(proof["compiler"]["resolved_symbols"][symbol] == [modules[-1]], symbol)
        return "same_goal_scope"
    if not diff or not diff.keys() <= inferred:
        return "other"
    if proof and (images := image_terms(after)) and images.keys() <= diff.keys():
        check(all(any(t["rocq"] in s and "is_ground t" in s
                      for s in proof["proof_program"].splitlines()) for t in images.values()),
              "unverified relation image")
        return "relation_image"
    reads = mem.get("observed_read_addresses", {})
    cells = {c["address"]: c for c in mem["plan"]["cells"]}
    if proof and all(
        isinstance(v, dict) and v.get("rocq", "").startswith("(fun ")
        and any(v["rocq"] in s and "is_ground t" in s for s in proof["proof_program"].splitlines())
        for v in diff.values()
    ):
        return "closed_function"
    if all(
        len(reads.get(k, [])) == 1 and cells[reads[k][0]].get("lvalue")
        and cells[reads[k][0]]["value"] == v for k, v in diff.items()
    ):
        return "named_field"
    if len(diff) == 1 and attempt.get("candidate", 0) > 0:
        (k, v), = diff.items()
        if type(v) is int and k not in reads and any(c["value"] == v for c in cells.values()):
            return "observed_scalar"
        prev = before.get("memory_search", {}).get("plan", {}).get("read_addresses", {}).get(k, [])
        cut = len(reads.get(k, []))
        if (isinstance(v, list) and isinstance(old.get(k), list)
                and old[k][:len(v)] == v and len(v) < len(old[k])
                and cut < len(prev) and prev[:cut] == reads.get(k)
                and any(c["type"] == "void*" and c["value"] == prev[cut] for c in cells.values())):
            return "shorter_segment"
    return "other"


def checked_entry(key, attempt):
    proof = attempt.get("proof") or {}
    if not proof:
        return {}
    original = Path(attempt["original_manifest"])
    goal = Path(read(original)["files"]["goal"])
    check(sha(original) == proof["manifest_sha256"] and sha(goal) == proof["goal_sha256"], key)
    check(sha(Path(attempt["original_source"])) == attempt["original_source_sha256"], key)
    check(sha256(proof["proof_program"].encode()).hexdigest() == proof["proof_program_sha256"], key)
    check(proof["certificate"] == "KERNEL_CHECKED" and proof["proof_roots"], key)
    return {
        "original_goal": proof["goal_sha256"], "roots": proof["proof_roots"],
        "proof": proof["proof_program_sha256"], "source": attempt["original_source_sha256"],
    }


def receipt(key, before, after, call):
    check(after["precondition_result"] == "SAT" and after["instance"]["complete"], key)
    check(observed(after) == call["after_outcome_sha256"], key)
    entry = after.get("entry_match", {})
    attempt = entry["attempts"][-1] if entry.get("status") == "MATCHED" else {}
    proof = attempt.get("proof") or {}
    identity = checked_entry(key, attempt)
    prior = {}
    if identity:
        for old in before.get("entry_match", {}).get("attempts", []):
            if (old.get("proof") or {}).get("certificate") != "KERNEL_CHECKED":
                continue
            candidate = checked_entry(key, old)
            if candidate == identity:
                prior = candidate
                break
    return {
        "key": key, "entry_sha256": call["entry_sha256"], "outcome": observed(after),
        "category": "same_entry_proof" if prior else classify(before, after, proof, attempt),
        "prior": prior, "source": identity.get("source", ""),
        "roots": proof.get("proof_roots", []), "original_goal": proof.get("goal_sha256", ""),
        "proof": proof.get("proof_program_sha256", ""), "native": sha(Path(after["stdout"])),
    }


def gained(calls):
    return {k for k, r in calls.items()
            if r["entry"] == "C" and r["after_complete"] and not r["before_complete"]}


def summarize(calls, rows):
    expected = gained(calls)
    for row in rows:
        k = tuple(row["key"])
        check(k in expected, k)
        expected.remove(k)
        check(row["entry_sha256"] == calls[k]["entry_sha256"], k)
        check(row["outcome"] == calls[k]["after_outcome_sha256"] and len(row["native"]) == 64, k)
        check(bool(row["roots"]) == bool(row["proof"]) == bool(row["original_goal"]), k)
        if row["roots"]:
            check(len(row["original_goal"]) == len(row["proof"]) == 64, k)
        if row["category"] == "same_entry_proof" or row.get("prior"):
            check(row["category"] == "same_entry_proof" and row["roots"]
                  and len(row["source"]) == 64
                  and row["prior"] == {f: row[f] for f in ("source", "original_goal", "roots", "proof")},
                  (k, "different entry evidence"))
    check(not expected, "missing new exits")
    return {
        "categories": Counter(r["category"] for r in rows),
        "kernel_entries": sum(bool(r["roots"]) for r in rows),
        "joint": Counter(calls[tuple(r["key"])]["after_paired"] for r in rows),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("data", type=Path)
    parser.add_argument("--series", choices=REVERSE_SERIES, default="relations")
    args = parser.parse_args()
    calls = unique(
        (r for d in SUITES.values() for r in rows_at(args.data / d / f"{args.series}.csv")),
        lambda r: (r["suite"], r["task"], r["input"]),
    )
    needed = gained(calls)

    def entries(folder):
        return {k[:3]: c for k, _, c in cases(folder) if k[3] == "inline" and k[:3] in needed}

    old, new = entries(args.before), entries(args.after)
    rows = [receipt(k, old[k], new[k], calls[k]) for k in sorted(needed)]
    doc = {"summary": summarize(calls, rows), "inputs": rows}
    print(doc["summary"])
    path = args.data / "paper/evidence" / f"{args.series}-entries.json"
    path.write_text(json.dumps(doc, indent=2) + "\n")


if __name__ == "__main__":
    main()
