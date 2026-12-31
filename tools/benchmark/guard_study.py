"""Isolate branch projection or finite index reasoning on open batches.

Use the archived executor goals and their own inputs in both arms of the
experiment. Only the selected proof generator is switched off. Each
measurement starts with empty compiled dependency caches. No proof attempt
is carried over, even when the same batch recurs in the second order.
"""

import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path
from time import monotonic
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from spectest import auto_finite_views, auto_path_guards, coq_objects
from spectest.auto_decide import _proof_units, _use_post_views, prove_original_batch
from spectest.auto_original_arm import _compile_original
from spectest.auto_root_witnesses import root_bodies
from spectest.auto_route import DEFAULT_ROCQ_TIMEOUT_MS
from spectest.auto_vc import path_record
from tools.benchmark.effect_study import check, digest, read, sha
from tools.benchmark.vc_transitions import cases, inventory, records

ORDER = (False, True, True, False)


def eligible(folder, *, finite=False):
    """Reassemble same-kind batches from earlier unresolved parent queries."""
    ledger = inventory(records(folder))
    for key, _, case in cases(folder):
        groups = defaultdict(list)
        queries, indices = [], []
        for d in case.get("auto_route", {}).get("results", []):
            idx = d["vc_index"]
            if (*key, idx) not in ledger:
                continue
            source = case["vc_results"][idx]
            path = Path(d["artifact"])
            check(sha(path) == d["sha256"], path)
            query = read(path)["input"]
            check(query == path_record(case["target_layout"], query["vc"]), path)
            groups[query["check_mode"], source["kind"]].append(len(queries))
            queries.append(query)
            indices.append(idx)
        for (mode, kind), group in groups.items():
            if not finite and kind not in ("return", "partial_solve"):
                continue
            for unit, names, _ in _proof_units(queries, [group], DEFAULT_ROCQ_TIMEOUT_MS):
                raw = Path(case["vc"]["files"]["goal"]).read_bytes()
                if finite:
                    _, affected = auto_finite_views.finite_views(raw, names)
                    if not affected:
                        continue
                    fields = {"affected": len(affected)}
                else:
                    if len(names) < 2 or not _use_post_views(case, raw, is_return=True):
                        continue
                    source, uses = auto_path_guards.projections(root_bodies(raw, names))
                    if "Definition projected_" not in source:
                        continue
                    fields = {
                        "proposals": source.count("Definition projected_"),
                        "uses": sum(s.count("exact (projected_") for s in uses.values()),
                        "affected": sum("exact (projected_" in s for s in uses.values()),
                    }
                subset = [queries[i] for i in unit]
                ids = [indices[i] for i in unit]
                yield case, subset, {
                    "arm": list(key), "mode": mode, "kind": kind,
                    "goal_sha256": case["vc"]["immutable_sha256"]["goal"],
                    "indices": ids,
                    "identities": [ledger[(*key, i)]["identity"] for i in ids],
                    "roots": [q["vc"]["proof_roots"] for q in subset],
                    **fields,
                }


def run(case, queries, enabled, *, finite=False):
    if finite:
        module, name, marker = auto_finite_views, "finite_views", "Ltac finite_view :="
    else:
        module, name, marker = auto_path_guards, "projections", "Definition projected_0 :="
    fn = getattr(module, name) if enabled else lambda *args: ("", {})
    notes = [{} for _ in queries]
    token = coq_objects.enabled.set(False)
    try:
        with patch.object(module, name, fn):
            start = monotonic()
            answers = prove_original_batch(
                case, queries, DEFAULT_ROCQ_TIMEOUT_MS, diagnostics=notes
            )
            elapsed = monotonic() - start
    finally:
        coq_objects.enabled.reset(token)
    checked = []
    programs = set()
    for i, (q, result) in enumerate(zip(queries, answers, strict=True)):
        if result is None:
            continue
        check(
            result["certificate"] == "KERNEL_CHECKED" and result["status"] == "VALID"
            and result["proof_roots"] == q["vc"]["proof_roots"]
            and result["goal_sha256"] == case["vc"]["immutable_sha256"]["goal"]
            and (marker in result["proof_program"]) == enabled,
            "unexpected proof receipt",
        )
        checked.append(i)
        programs.add(result["proof_program_sha256"])
    return {
        "enabled": enabled, "seconds": round(elapsed, 6), "checked": checked,
        "programs": sorted(programs), "open": dict(Counter(
            n["reason"] for n, a in zip(notes, answers, strict=True) if a is None
        )),
    }


def summarize(rows, *, finite=False):
    totals = Counter()
    ids = set()
    for entry in rows:
        n = len(entry["indices"])
        check(len(entry["roots"]) == n == len(entry["identities"]), "query list")
        roots = {r for group in entry["roots"] for r in group}
        check(0 < entry["affected"] <= len(roots), "root list")
        if not finite:
            check(2 * entry["proposals"] <= entry["uses"], "repeated guard")
            totals.update(proposals=entry["proposals"], uses=entry["uses"])
        for idx in entry["indices"]:
            key = (*entry["arm"], idx)
            check(key not in ids, "duplicate VC")
            ids.add(key)
        check(tuple(s["enabled"] for s in entry["runs"]) == ORDER, "run order")
        totals.update(batches=1, queries=n, roots=len(roots), affected=entry["affected"])
        for s in entry["runs"]:
            check(s["checked"] == sorted(set(s["checked"])), "duplicate result")
            check(set(s["checked"]) <= set(range(n)), "foreign query")
            check(len(s["checked"]) + sum(s["open"].values()) == n, "missing query")
            check(len(s["programs"]) == int(bool(s["checked"])), "proof programs")
            check(all(len(d) == 64 for d in s["programs"]), "proof digest")
        for name, (first, second) in (("off", (0, 3)), ("on", (1, 2))):
            a, b = (entry["runs"][i] for i in (first, second))
            totals[name + "_both"] += len(set(a["checked"]) & set(b["checked"]))
            totals[name + "_either"] += len(set(a["checked"]) | set(b["checked"]))
            totals[name + "_seconds"] += (a["seconds"] + b["seconds"]) / 2
    return dict(totals)


def split_summary(rows, width):
    """An independent deadline per piece raises the aggregate time allowance."""
    check(width > 0, "width")
    total = Counter()
    for row in rows:
        n = len(row["indices"])
        pieces = row["runs"]
        check(len(pieces) == (n + width - 1) // width, "piece count")
        total.update(batches=1, queries=n)
        complete = True
        for offset, sample in zip(range(0, n, width), pieces, strict=True):
            size = min(n - offset, width)
            checked = sample["checked"]
            check(sample["enabled"] and sample["offset"] == offset, "piece order")
            check(checked == sorted(set(checked)) and set(checked) <= set(range(size)), "indices")
            check(len(checked) + sum(sample["open"].values()) == size, "coverage")
            check(len(sample["programs"]) == int(bool(checked))
                  and all(len(d) == 64 for d in sample["programs"]), "proof digest")
            total.update(pieces=1, checked=len(checked), seconds=sample["seconds"])
            complete &= len(checked) == size
        total.update(complete_batches=int(complete))
    return dict(total)


def load_only(folder, repeats):
    """Compile each distinct frozen VC without a proof suffix. Never issue a verdict."""
    entries = {}
    for case, _, batch in eligible(folder):
        key = batch["goal_sha256"]
        if key not in entries:
            entries[key] = case
    check(entries, "no original goals")
    results = {}
    for i in range(repeats):
        for key in (reversed(entries) if i % 2 else entries):
            case = entries[key]
            vc = case["vc"]
            goal = Path(vc["files"]["goal"])
            check(sha(goal) == key, "original source")
            raw = goal.read_bytes()
            token = coq_objects.enabled.set(False)
            try:
                start = monotonic()
                _compile_original(vc, case.get("auto_guard_recheck"), raw, "", start + 120)
                elapsed = round(monotonic() - start, 6)
            finally:
                coq_objects.enabled.reset(token)
            results.setdefault(key, {
                "bytes": len(raw), "vcs": len(case["vc_results"]), "seconds": []
            })["seconds"].append(elapsed)
            print(i, key, elapsed, flush=True)
    return {"goals": results, "repeats": repeats, "limit_seconds": 120}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("output", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--finite", action="store_true", help="toggle finite index reasoning")
    mode.add_argument("--split", type=int, help="separate sensitivity run with a fresh budget per piece")
    mode.add_argument("--load-only", type=int, metavar="N", help="N repetitions with no proof suffix")
    args = parser.parse_args()
    if args.load_only is not None:
        if args.load_only < 1:
            parser.error("--load-only must be positive")
        data = load_only(args.before, args.load_only)
        args.output.parent.mkdir(exist_ok=True, parents=True)
        args.output.write_text(json.dumps(data, indent=2) + "\n")
        return
    if args.split is not None and args.split < 1:
        parser.error("--split must be positive")
    rows = []
    for case, queries, row in eligible(args.before, finite=args.finite):
        print(row["arm"], row["kind"], len(queries), flush=True)
        row["runs"] = []
        width = args.split or len(queries)
        for offset, enabled in (
            [(i, True) for i in range(0, len(queries), width)] if args.split
            else [(0, enabled) for enabled in ORDER]
        ):
            sample = run(case, queries[offset:offset + width], enabled, finite=args.finite)
            if args.split:
                sample["offset"] = offset
            row["runs"].append(sample)
            print(enabled, sample["seconds"], len(sample["checked"]), sample["open"], flush=True)
        rows.append(row)
    check(rows, "no applicable batches")
    data = {
        "baseline_binary_sha256": read(args.before / "run.json")["binary_sha256"],
        "timeout_ms": DEFAULT_ROCQ_TIMEOUT_MS,
        "cohort_sha256": digest([{k: v for k, v in r.items() if k != "runs"} for r in rows]),
        "summary": split_summary(rows, args.split) if args.split else summarize(rows, finite=args.finite),
        "batches": rows,
    }
    if args.split:
        data["width"] = args.split
    args.output.parent.mkdir(exist_ok=True, parents=True)
    args.output.write_text(json.dumps(data, indent=2) + "\n")
    print(data["summary"])


if __name__ == "__main__":
    main()
