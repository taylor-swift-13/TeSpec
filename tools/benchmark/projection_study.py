"""Compare full and projected shared modules on large archived Auto inputs.

Select by raw size and eligibility before running either treatment. Every
archived Auto query participates, regardless of its old verdict. One fresh
process per measurement, one worker, AB then BA. The elapsed time is the
whole call to prove_original_batch, including all preparation and audits.
"""

import argparse
import json
import os
import sys
from collections import Counter, defaultdict
from hashlib import sha256
from multiprocessing import get_context
from pathlib import Path
from time import monotonic
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from spectest import auto_decide, coq_objects, goal_module
from spectest.auto_original_arm import _decision_compiler
from spectest.auto_route import DEFAULT_ROCQ_TIMEOUT_MS
from spectest.auto_vc import path_record
from tools.benchmark.effect_study import check, digest, read, sha
from tools.benchmark.guard_study import ORDER
from tools.benchmark.vc_transitions import cases, inventory, records

SEQUENCES = [["full", "projected"], ["projected", "full"]]


def cohort(folder, min_bytes):
    candidates = {}
    for key, _, case in cases(folder):
        if not case.get("auto_route", {}).get("results"):
            continue
        goal = Path(case["vc"]["files"]["goal"])
        if goal.stat().st_size >= min_bytes:
            check(key not in candidates, key)
            candidates[key] = case
    # Supplying a cohort explicitly includes all recorded Auto inputs,
    # including prior successes, and checks their provenance and identities.
    ledger = inventory(records(folder, wanted=set(candidates)))
    for key, case in candidates.items():
        vc = case["vc"]
        goal = Path(vc["files"]["goal"])
        queries, indices, identities = [], [], []
        groups = defaultdict(list)
        for d in case["auto_route"]["results"]:
            i = d["vc_index"]
            archived = ledger[(*key, i)]
            path = Path(d["artifact"])
            check(sha(path) == d["sha256"], path)
            q = read(path)["input"]
            check(q == path_record(case["target_layout"], q["vc"]), path)
            groups[q["check_mode"], archived["kind"]].append(len(queries))
            queries.append(q)
            indices.append(i)
            identities.append(archived["identity"])
        raw = goal.read_bytes()
        if case.get("auto_guard_recheck") or not goal_module.worth_sharing(len(raw), len(groups)):
            continue
        roots = [q["vc"]["proof_roots"] for q in queries]
        names = tuple(dict.fromkeys(r for batch in roots for r in batch))
        if not goal_module.eligible(raw, goal.stem, names):
            continue
        dep = (Path(d["staged"]).read_bytes()
               for f in ("coq_dependencies", "generated_coq_dependencies") for d in vc[f])
        projection = goal_module.project(raw, names, dep)
        if not projection:
            continue
        units = [unit for unit, _, _ in auto_decide._proof_units(
            queries, groups.values(), DEFAULT_ROCQ_TIMEOUT_MS)]
        yield case, queries, {
            "arm": list(key), "indices": indices, "identities": identities, "roots": roots,
            "groups": len(groups), "units": units, "bytes": len(raw), "goal": sha(goal),
            "manifest": sha(Path(vc["manifest"])), "projection": projection.evidence(),
            "projected_bytes": len(projection.data),
        }


def tools():
    files = [p for pattern in ("spectest/**/*.py", "runtime/tespec/*.v")
             for p in ROOT.glob(pattern)]
    return {
        "compiler": _decision_compiler(monotonic() + 20, ROOT, os.environ.copy()),
        "sources": {str(p.relative_to(ROOT)): sha(p) for p in files},
    }


def selected_cases(folder, min_bytes):
    return sorted(cohort(folder, min_bytes), key=lambda x: (-x[2]["bytes"], x[2]["arm"]))


def artifact(folder, data, suffix):
    data = data.encode()
    h = sha256(data).hexdigest()
    path = folder / (h + suffix)
    if path.exists():
        check(sha(path) == h, path)
    else:
        path.write_bytes(data)
    return h


def replay(directory, toolchain, case, queries, row, enabled):
    check(tools() == toolchain, "changed Auto or compiler")
    check(not coq_objects._checked_objects, "warm dependency cache")
    check(sha(Path(case["vc"]["manifest"])) == row["manifest"], "changed manifest")
    notes = [{} for _ in queries]
    events = []
    original_compile = auto_decide._compile_original
    original_check = auto_decide.check_original_decision

    def compile_unit(manifest, receipt, raw, program, deadline, **kwargs):
        events[-1]["program"] = program
        log = original_compile(manifest, receipt, raw, program, deadline, **kwargs)
        events[-1]["log"] = log
        return log

    def check_unit(case, record, deadline, **kwargs):
        events.append({"roots": record["vc"]["proof_roots"]})
        receipt = original_check(case, record, deadline, **kwargs)
        events[-1]["receipt"] = receipt
        return receipt

    fn = goal_module.project if enabled else lambda *_: None
    with (
        coq_objects.entry_dependency_cache(),
        patch.object(auto_decide, "check_original_decision", check_unit),
        patch.object(auto_decide, "_compile_original", compile_unit),
        patch.object(goal_module, "project", fn),
    ):
        start = monotonic()
        results = auto_decide.prove_original_batch(
            case, queries, DEFAULT_ROCQ_TIMEOUT_MS, diagnostics=notes)
        elapsed = monotonic() - start

    # Store proof text and the kernel audit only after stopping the timer.
    for event in events:
        for field, suffix in (("program", ".v"), ("log", ".txt")):
            if field in event:
                event[field] = artifact(directory, event[field], suffix)
        if "receipt" in event:
            receipt = event["receipt"]
            receipt.pop("proof_program")
            check(receipt["proof_program_sha256"] == event["program"], "program")
    checked = []
    for i, r in enumerate(results):
        if r is not None:
            check(r["status"] == "VALID" and r["certificate"] == "KERNEL_CHECKED"
                  and r["proof_roots"] == row["roots"][i], i)
            checked.append(i)
    return {
        "projected": enabled, "seconds": round(elapsed, 6), "checked": checked,
        "open": {str(i): n for i, n in enumerate(notes) if n}, "events": events,
    }


def write(path, content):
    with path.open("x") as stream:
        json.dump(content, stream, indent=2)
        stream.write("\n")


def measure(folder, output, min_bytes):
    os.environ.setdefault("PYTHONHASHSEED", "0")
    selected = selected_cases(folder, min_bytes)
    check(selected, "empty cohort")
    toolchain = tools()
    plan = {
        "folder": str(folder.resolve()), "binary_sha256": read(folder / "run.json")["binary_sha256"],
        "group_ms": DEFAULT_ROCQ_TIMEOUT_MS, "min_bytes": min_bytes, "order": list(ORDER),
        "tools": toolchain, "arms": [row for _, _, row in selected],
    }
    output.mkdir(exist_ok=True, parents=True)
    write(output / "plan.json", plan)
    evidence = output / "evidence"
    evidence.mkdir()
    for i, (case, queries, row) in enumerate(selected):
        print(i, row["arm"], row["bytes"], "->", row["projected_bytes"], flush=True)
        for j, enabled in enumerate(ORDER):
            with get_context("spawn").Pool(1) as pool:
                run = pool.apply(replay, (evidence, toolchain, case, queries, row, enabled))
            write(output / f"run-{i}-{j}.json", run)
            print(j, enabled, run["seconds"], len(run["checked"]),
                  Counter(x["reason"] for x in run["open"].values()), flush=True)


def audit_evidence(directory, row, event, compiler, sizes):
    """Check saved program and Rocq output against the exact proof receipt."""
    for field, suffix in (("program", ".v"), ("log", ".txt")):
        if field in event:
            h = event[field]
            check(len(h) == 64 and all(c in '0123456789abcdef' for c in h), "digest")
            check(sha(directory / (h + suffix)) == h, field)
    if proof := event.get("receipt"):
        check(all(proof["compiler"][k] == v for k, v in compiler.items()), "compiler")
        check(proof["proof_program_sha256"] == event["program"]
              and proof["goal_sha256"] == row["goal"]
              and proof["manifest_sha256"] == row["manifest"], "receipt")
        obj = proof["compiler"]["declarations"]
        check(len(obj["object_sha256"]) == len(obj["wrapper_sha256"]) == 64, "declarations")
        log = (directory / (event["log"] + ".txt")).read_text()
        roots = event["roots"]
        assumptions = auto_decide._verified_assumptions(log, len(roots), sizes=sizes)
        check(assumptions == proof["assumptions"], "assumptions")
        if "batch_roots" in proof:
            check(proof["batch_roots"] == roots, "batch")
            roots = auto_decide._batch_roots(log, roots)
        check(roots == proof["proof_roots"], "root audit")


def outcomes(row, run):
    """Only a receipt covering all roots of this VC in its own unit counts."""
    n = len(row["indices"])
    check(sorted(i for ids in row["units"] for i in ids) == list(range(n)), "population")
    confirmed, roots = set(), set()
    for ids, e in zip(row["units"], run["events"], strict=True):
        names = list(dict.fromkeys(r for i in ids for r in row["roots"][i]))
        check(names == e["roots"], "unit roots")
        if "receipt" not in e:
            continue
        p = e["receipt"]
        obj = p["compiler"]["declarations"]
        expected = row["projection"] if run["projected"] else None
        check(bool(obj) and obj.get("projection") == expected, "treatment")
        check(p["certificate"] == "KERNEL_CHECKED" and
              ("batch_roots" in p) == (len(ids) > 1), "certificate")
        solved = set(p["proof_roots"])
        check(p["proof_roots"] == [r for r in names if r in solved], "foreign root")
        roots.update(solved)
        confirmed.update(i for i in ids if set(row["roots"][i]) <= solved)
    check(run["seconds"] > 0 and run["checked"] == sorted(confirmed), "checked")
    check(set(run["open"]) == {str(i) for i in range(n) if i not in confirmed}
          and all(d.get("reason") for d in run["open"].values()), "unaccounted VC")
    return confirmed, roots


def summarize(row, runs):
    check(tuple(r["projected"] for r in runs) == ORDER, "run order")
    check(len(row["indices"]) == len(set(row["indices"])) == len(row["roots"]), "VCs")
    # Compare generated proof scripts even when a module timed out before
    # its wrapper could be checked.
    values = [outcomes(row, run) for run in runs]
    for unit in zip(*(run["events"] for run in runs), strict=True):
        check(all(e.get("program") for e in unit)
              and len({e["program"] for e in unit}) == 1, "proof generator changed")
        wrappers = {
            e["receipt"]["compiler"]["declarations"]["wrapper_sha256"]
            for e in unit if "receipt" in e
        }
        check(len(wrappers) <= 1, "proof wrapper changed")
    stats = {
        "vcs": len(row["indices"]), "roots": len({r for rs in row["roots"] for r in rs}),
        "bytes": row["bytes"], "projected_bytes": row["projected_bytes"],
    }
    for name, i, j in (("full", 0, 3), ("projected", 1, 2)):
        stats[name + "_mean_seconds"] = round((runs[i]["seconds"] + runs[j]["seconds"]) / 2, 6)
        for k, label in enumerate(("vcs", "roots")):
            a, b = values[i][k], values[j][k]
            prefix = name + "_" + label
            stats[prefix + "_checked_twice"] = len(a & b)
            stats[prefix + "_open_twice"] = stats[label] - len(a | b)
            stats[prefix + "_unstable"] = len(a ^ b)
            stats[prefix + "_checked_across_runs"] = len(a) + len(b)
            stats[prefix + "_open_across_runs"] = 2 * stats[label] - len(a) - len(b)
    full, projected = (values[i][0] & values[j][0] for i, j in ((0, 3), (1, 2)))
    stats["gained_twice"] = len(projected - full)
    stats["lost_twice"] = len(full - projected)
    return stats


def audit(folder, output):
    from spectest.auto_post_views import checked_sizes

    plan = read(output / "plan.json")
    check(plan["tools"] == tools() and plan["group_ms"] == DEFAULT_ROCQ_TIMEOUT_MS
          and tuple(plan["order"]) == ORDER, "toolchain")
    check(read(folder / "run.json")["binary_sha256"] == plan["binary_sha256"], "archive")
    selected = selected_cases(folder, plan["min_bytes"])
    check(selected and [row for _, _, row in selected] == plan["arms"], "cohort")
    total, details = Counter(), []
    files = {"plan.json": sha(output / "plan.json")}
    for i, (case, _, row) in enumerate(selected):
        runs = []
        for j in range(len(ORDER)):
            path = output / f"run-{i}-{j}.json"
            files[path.name] = sha(path)
            runs.append(read(path))
            for event in runs[-1]["events"]:
                audit_evidence(output / "evidence", row, event, plan["tools"]["compiler"],
                               checked_sizes(case))
        stats = summarize(row, runs)
        details.append({"arm": row["arm"], **stats})
        total.update(stats)
    result = {"inputs": files, "arms": details, "summary": dict(total)}
    path = output / "summary.json"
    if path.exists():
        check(read(path) == result, "changed summary")
    else:
        write(path, result)
    print(json.dumps(result["summary"], indent=2))


def _portable_run(run, index):
    """Intern root names, retain audit hashes, and omit local compiler paths."""
    events = []
    for e in run["events"]:
        event = {"roots": [index[r] for r in e["roots"]], "program": e["program"]}
        if "log" in e:
            event["log"] = e["log"]
        if p := e.get("receipt"):
            proof = {k: p[k] for k in (
                "certificate", "goal_sha256", "manifest_sha256", "proof_program_sha256",
                "assumptions",
            )}
            for field in ("proof_roots", "batch_roots"):
                if field in p:
                    proof[field] = [index[r] for r in p[field]]
            compiler = p["compiler"]
            proof["compiler"] = {k: compiler[k] for k in ("sha256", "declarations")}
            event["receipt"] = proof
        events.append(event)
    return {
        **{k: run[k] for k in ("projected", "seconds", "checked")},
        "open": {k: {"reason": d["reason"]} for k, d in run["open"].items()},
        "events": events,
    }


def compact(folder):
    """Package audited results. No source text, absolute paths or proof bodies."""
    report = read(folder / "summary.json")
    for filename, expected in report["inputs"].items():
        check(sha(folder / filename) == expected, filename)
    plan = read(folder / "plan.json")
    data = {
        **{k: plan[k] for k in ("binary_sha256", "order", "group_ms", "min_bytes")},
        "workers": 1, "fresh_process": True, "inputs": report["inputs"],
        "sequences": SEQUENCES, "timing": "prove_original_batch",
        "compiler_sha256": plan["tools"]["compiler"]["sha256"],
        "auto_sha256": digest(plan["tools"]["sources"]),
        "arms": [], "summary": report["summary"],
    }
    for i, row in enumerate(plan["arms"]):
        names = list(dict.fromkeys(r for rs in row["roots"] for r in rs))
        index = {r: j for j, r in enumerate(names)}
        runs = [_portable_run(read(folder / f"run-{i}-{j}.json"), index)
                for j in range(len(ORDER))]
        data["arms"].append({
            **row, "root_names": names, "runs": runs,
            "roots": [[index[r] for r in rs] for rs in row["roots"]],
        })
    data["payload_sha256"] = digest(data)
    audit_compact(data)
    return data


def _compact_totals(data):
    def valid_hash(h):
        return len(h) == 64 and all(c in "0123456789abcdef" for c in h)

    check(digest({k: v for k, v in data.items() if k != "payload_sha256"})
          == data["payload_sha256"], "payload")
    encoded = json.dumps(data)
    check("/" not in encoded and "\\\\" not in encoded, "local paths")
    check(data["workers"] == 1 and data["fresh_process"] is True
          and data["sequences"] == SEQUENCES and data["timing"] == "prove_original_batch"
          and data["group_ms"] == DEFAULT_ROCQ_TIMEOUT_MS and tuple(data["order"]) == ORDER
          and data["min_bytes"] > 0 and data["arms"], "setup")
    expected = {f"run-{i}-{j}.json" for i in range(len(data["arms"])) for j in range(len(ORDER))}
    check(set(data["inputs"]) == expected | {"plan.json"}, "measurement files")
    check(all(valid_hash(h) for h in (data["binary_sha256"], data["auto_sha256"],
                                      data["compiler_sha256"], *data["inputs"].values())), "source")
    seen, total = set(), Counter()
    for row in data["arms"]:
        key = tuple(row["arm"])
        check(key not in seen and len(key) == 4 and row["bytes"] >= data["min_bytes"]
              and 0 < row["groups"] <= len(row["units"]), key)
        seen.add(key)
        check(len(row["identities"]) == len(row["indices"])
              and all(valid_hash(h) for h in row["identities"])
              and valid_hash(row["goal"]) and valid_hash(row["manifest"]), key)
        names = row["root_names"]
        check(names and len(set(names)) == len(names) and all(row["roots"])
              and list(dict.fromkeys(r for rs in row["roots"] for r in rs)) == list(range(len(names))),
              "root dictionary")
        projection = row["projection"]
        pos = size = 0
        for a, b in projection["source_ranges"]:
            check(pos <= a < b <= row["bytes"], "source ranges")
            pos, size = b, size + b - a
        check(size == row["projected_bytes"] < row["bytes"]
              and projection["definitions"] >= len(names)
              and valid_hash(projection["source_sha256"]), "projection")
        for run in row["runs"]:
            for e in run["events"]:
                check(valid_hash(e["program"]), "program")
                if p := e.get("receipt"):
                    c = p["compiler"]
                    obj = c["declarations"]
                    check(p["goal_sha256"] == row["goal"] and p["manifest_sha256"] == row["manifest"]
                          and p["proof_program_sha256"] == e["program"]
                          and c["sha256"] == data["compiler_sha256"]
                          and valid_hash(e["log"]) and valid_hash(obj["wrapper_sha256"])
                          and valid_hash(obj["object_sha256"]), "proof receipts")
                    if "batch_roots" in p:
                        check(p["batch_roots"] == e["roots"], "batch")
        total.update(summarize(row, row["runs"]))
    check(dict(total) == data["summary"], "summary")
    return dict(total)


def audit_compact(data):
    """Recompute the portable ledger, without re-executing the Rocq compiler."""
    try:
        return _compact_totals(data)
    except (KeyError, TypeError, IndexError, AttributeError) as exc:
        raise ValueError("malformed projection ledger") from exc


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--min-bytes", type=int, default=4 * 1024 * 1024)
    parser.add_argument("--audit-only", action="store_true")
    parser.add_argument("--compact", type=Path, help="Write an audited portable JSON ledger")
    args = parser.parse_args()
    if not args.audit_only:
        measure(args.before, args.output, args.min_bytes)
    audit(args.before, args.output)
    if args.compact:
        ledger = compact(args.output)
        args.compact.parent.mkdir(exist_ok=True, parents=True)
        args.compact.write_text(json.dumps(ledger, separators=(",", ":")) + "\n")


if __name__ == "__main__":
    main()
