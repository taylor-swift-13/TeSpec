"""Audit the modular loop and declaration experiments on identical bindings.

Default: reconstruct the tables without a compiler or a FormalEval checkout.
--batch: import fresh raw reports after the entire proof batch passed coqchk.
"""

import argparse
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.benchmark.comparison import (
    FE,
    OUT,
    check,
    control_checks,
    digest,
    export,
    read,
    task_hits,
    unique,
)

ARCHIVE = FE / "finite"
SUPPORT = ROOT / "runtime/tespec/GroundIntervals.v"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path):
    return json.loads(path.read_bytes())


def jsonl(items):
    return "".join(
        json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n" for r in items
    )


def collect_jobs(batch, engine, source, queries):
    from tools.benchmark.formaleval_jobs import bindings, timed_out

    # These jobs are independent of the corpus-specific proof load path.
    # They must get exactly the same inputs and requested output coordinates.
    for task in sorted({r["task"] for r in queries}):
        path = batch / "public" / task
        plan = load(batch / "qcp" / task / "plan.json")
        rows = unique([r for r in queries if r["task"] == task], "id", "side")
        requests = bindings(plan["points"], rows)
        collected = {}
        runs = [("", path)]
        if timed_out(path):
            runs.append(("retry_", batch / "serial" / task))
        for prefix, path in runs:
            report = load(path / "report.json")
            check(
                report["executor_sha256"] == engine
                and report["source_sha256"] == plan["source"],
                task,
            )
            check(load(path / "job.json")["binds"] == requests, task)
            for b, r in zip(requests, report["results"], strict=True):
                check(r["bind"] == b and r["execution"] == "NOT_RUN", task)
                side = "require" if "law" in b else "ensure"
                key = b["id"].removesuffix("_answer"), side
                check(key in rows, key)
                record = {
                    "status": r["status"],
                    "reason": r["reason"],
                    "attempt": r.get("ground_attempt", ""),
                }
                if proof := r.get("ground_evidence"):
                    file = path / proof["proof"]
                    check(
                        sha(file) == proof["proof_sha256"]
                        and proof["support_sha256"] == sha(SUPPORT),
                        file,
                    )
                    for name, h in proof["modules"].items():
                        check(
                            sha(source / "input/humaneval" / (name + ".v")) == h, name
                        )
                    record["proof_sha256"] = proof["proof_sha256"]
                collected.setdefault(key, {}).update(
                    {prefix + k: v for k, v in record.items()}
                )
        for (ident, side), record in collected.items():
            yield {"task": task, "id": ident, "side": side, **record}


def composition_evidence(result, case):
    """Keep proof ownership separate from witness and successor statistics."""
    case["transfers"] = result["resource_transfers"]
    case["open"] = Counter()
    case["diagnostics"] = Counter()
    case["proved"] = []
    for index, vc in enumerate(result.get("vc_results", [])):
        if vc["status"] == "UNKNOWN":
            case["open"][vc["kind"]] += 1
        decision = vc.get("auto_decision", {})
        if vc["status"] == "UNKNOWN":
            reason = "native_open"
            if decision:
                path = Path(decision["artifact"])
                check(sha(path) == decision["sha256"], path)
                proof = load(path).get("original_decision", {}).get("proof", {})
                reason = proof.get("reason") or decision["reason"]
                if reason == "compiler_rejected" and "No applicable tactic" in proof.get("compiler_message", ""):
                    reason = "tactic_incomplete"
            case["diagnostics"][vc["kind"] + "/" + reason] += 1
        if decision.get("reason") != "original_decide_kernel_checked":
            continue
        path = Path(decision["artifact"])
        check(sha(path) == decision["sha256"], path)
        proof = load(path)
        roots = vc["proof_roots"]
        check(
            proof["vc_index"] == index
            and proof["status"] == vc["status"] == "VALID"
            and proof["certificate"] == decision["certificate"] == "KERNEL_CHECKED"
            and roots and proof["proof_roots"] == roots
            and set(roots) <= set(proof.get("batch_roots", roots))
            and proof["goal_sha256"] == result["vc"]["immutable_sha256"]["goal"]
            and hashlib.sha256(proof["proof_program"].encode()).hexdigest()
            == proof["proof_program_sha256"],
            path,
        )
        case["proved"].append({
            "vc": index, "kind": vc["kind"], "roots": roots,
            "goal": proof["goal_sha256"], "program": proof["proof_program_sha256"],
            "batch": len(proof.get("batch_roots", roots)),
        })


def execution_records(batch, binary, source, mode, *, observations=False):
    from tools.benchmark.formaleval_results import collect_mode, negative, proposed
    from tools.benchmark.formaleval_sources import build_index

    base = batch / "qcp"
    inventory = build_index(source)
    align = load(FE / "alignment.json")
    check(
        inventory == read(FE / "sources.jsonl") == load(base / "index.json"),
        "population",
    )
    engine = sha(binary)
    build = load(Path(str(binary) + ".build.json"))
    check(
        engine == build["binary_sha256"]
        and not build["source_dirty"]
        and not build["smt_source_dirty"],
        "engine",
    )
    runtime = set()
    evidence = []
    for row in inventory:
        k, q = row["task"], row["qcp"]
        folder = base / k
        data = load(folder / "plan.json")
        path = folder / "source/contracts/unbound/frontend.json"
        points = proposed(source, row, load(path)["contract"])
        original = align["cases"][k]
        check(
            sha(path) == data["export"]
            and data["points"] == points
            and digest(points) == original["points"],
            k,
        )
        modes = {"original": folder}
        if row["cn"]:
            control = batch / "neg" / k
            text = negative((source / q["path"]).read_bytes().decode(), q)
            check((control / Path(q["path"]).name).read_bytes() == text.encode(), k)
            check(hashlib.sha256(text.encode()).hexdigest() == original["negative"], k)
            check(
                load(control / "plan.json") == dict(data, source=original["negative"]),
                k,
            )
            modes["negative"] = control
        checked = {}
        for key, d in modes.items():
            expected = q["sha256"] if key == "original" else original["negative"]
            cases = collect_mode(d, mode, expected, engine, points, runtime)
            report = d / mode / "out/report.json"
            if report.is_file():
                for result in load(report)["results"]:
                    case = cases[result["id"]]
                    if observations:
                        case["complete"] = bool(
                            (result.get("instance") or {}).get("complete")
                        )
                        match = result.get("entry_match", {})
                        case["entry_match"] = match.get("status")
                        if "resource_transfers" in result:
                            composition_evidence(result, case)
                        if match.get("status") == "REJECTED":
                            proof = match["proof"]
                            root, = result["preconditions"]
                            check(
                                proof["targets"] == ["proof_of_" + root["goal"]]
                                and proof["goal_sha256"] == result["vc"]["immutable_sha256"]["goal"]
                                and hashlib.sha256(proof["proof_program"].encode()).hexdigest()
                                == proof["proof_program_sha256"],
                                k,
                            )
                            case["rejection"] = {field: proof[field] for field in (
                                "status", "certificate", "targets", "goal_sha256", "proof_program_sha256"
                            )}
                        trials = match.get("attempts", [])
                        case["entry_attempts"] = []
                        for attempt in trials:
                            proof = attempt.get("proof") or {}
                            receipt = {"reason": attempt.get("reason")}
                            if proof.get("certificate") == "KERNEL_CHECKED":
                                check(
                                    hashlib.sha256(proof["proof_program"].encode()).hexdigest()
                                    == proof["proof_program_sha256"],
                                    k,
                                )
                                receipt.update({
                                    field: proof[field] for field in
                                    ("certificate", "goal_sha256", "proof_program_sha256")
                                })
                            case["entry_attempts"].append(receipt)
                    case["events"] = result.get("abstraction_events", [])
                    case["entry"] = result.get("precondition_result")
                    case["frontier"] = sum(
                        e["count"]
                        for e in case["events"]
                        if e["kind"] == "modular-loop-frontier"
                    )
            checked[key] = cases
        for pt in points:
            ident = pt["id"]
            evidence.append(
                {
                    "task": k,
                    "id": ident,
                    "point_sha256": digest(pt),
                    **{name: records[ident] for name, records in checked.items()},
                }
            )
    check(runtime == {align["runtime_source_sha256"]}, "runtime")
    return evidence, build, runtime


def collect(batch, binary, source):
    evidence, build, runtime = execution_records(batch, binary, source, "modular")
    proof = batch / "finite"
    check(sha(proof / SUPPORT.name) == sha(SUPPORT), "checked support changed")
    scripts = {}
    for a in read(proof / "atoms.jsonl"):
        task = a["task"]
        for mod, h in a["scope"].items():
            check(sha(source / "input/humaneval" / (mod + ".v")) == h, mod)
        if a["theorem"]:
            file = proof / ("Observe_" + task + ".v")
            check(sha(file) == a["proof_sha256"], file)
            scripts[task] = file.read_text()
    meta = {
        key: build[key]
        for key in ("sac_revision", "smt_revision", "binary_sha256", "build_type")
    }
    meta.update(runtime_source_sha256=runtime.pop(), support_sha256=sha(SUPPORT))
    queries = read(proof / "queries.jsonl")
    return {
        "public.jsonl": jsonl(collect_jobs(batch, build["binary_sha256"], source, queries)),
        "engine.json": json.dumps(meta, indent=2) + "\n",
        "modular.jsonl": jsonl(evidence),
        "atoms.jsonl": jsonl(read(proof / "atoms.jsonl")),
        "imports.jsonl": jsonl(read(proof / "imports/queries.jsonl")),
        "queries.jsonl": jsonl(queries),
        "proofs.jsonl": jsonl(
            {"task": k, "script": s} for k, s in sorted(scripts.items())
        ),
    }


def rebuild(folder):
    index = unique(read(folder / "modular.jsonl"), "task", "id")
    baseline = unique(read(OUT / "transfer.csv"), "task", "id")
    check(index.keys() == baseline.keys(), "input set")
    old = read(FE / "results.jsonl")
    old_queries = unique(read(FE / "observations/queries.jsonl"), "task", "id", "side")
    queries = unique(read(folder / "queries.jsonl"), "task", "id", "side")
    public = unique(read(folder / "public.jsonl"), "task", "id", "side")
    imports = unique(read(folder / "imports.jsonl"), "task", "id", "side")
    check(imports.keys() == queries.keys(), "imports")
    check(old_queries.keys() == queries.keys() == public.keys(), "query population")
    scripts = unique(read(folder / "proofs.jsonl"), "task")
    engine = load(folder / "engine.json")
    check(engine["support_sha256"] == sha(SUPPORT), "proof support")
    check(
        engine["runtime_source_sha256"]
        == load(FE / "alignment.json")["runtime_source_sha256"],
        "runtime identity",
    )
    facts = Counter()
    atoms = unique(read(folder / "atoms.jsonl"), "task", "id", "side", "fact")
    for key, a in atoms.items():
        check(key[:3] in queries, key)
        check(
            a["status"] == {"RANGE": "YES", "COVER": "YES"}.get(a["rule"], a["rule"]),
            key,
        )
        facts[a["rule"]] += 1
        if a["status"] == "OPEN":
            check(not a["theorem"] and not a["proof_sha256"], key)
            continue
        script = scripts[a["task"],]["script"]
        prefix = {"YES": "", "NO": "~ "}[a["status"]]
        check(
            hashlib.sha256(script.encode()).hexdigest() == a["proof_sha256"]
            and f"Example {a['theorem']} : {prefix}({a['claim']})."
            in script.splitlines()
            and "Abort." not in script,
            key,
        )
    rows = []
    for data in old:
        key = data["task"], data["point"]["id"]
        record = index[key]
        check(record["point_sha256"] == digest(data["point"]), key)
        prior = baseline[key]
        before = data["checks"]["modular"]
        pos = record["original"]
        neg = record.get("negative")
        check(bool(neg) == bool(prior["cn"]), key)
        check(pos["status"] in {"PASS", "FAIL", "UNKNOWN", "UNSUPPORTED_BIND"}, key)
        if pos["status"] == "PASS":
            check(
                pos["entry"] == "SAT"
                and pos["execution_completed"]
                and pos["returns"]
                and all(v["status"] == "VALID" for v in pos["returns"]),
                key,
            )
        if neg:
            outcome = control_checks(pos, neg)
            check(neg["status"] in {"UNKNOWN", "UNSUPPORTED_BIND", "PASS", "FAIL"}, key)
        row = {
            "task": key[0],
            "id": key[1],
            "before": before["status"],
            "before_reason": before["reason"],
            "after": pos["status"],
            "after_reason": pos["reason"],
            "frontier": pos.get("frontier", 0),
            "inline": prior["inline"],
            "annotated": prior["annotated"],
            "negative": neg["status"] if neg else "",
            "same": prior["same"],
            "detected": outcome["detect"] if neg else "",
            "strict": outcome["detect"] and outcome["closed_phases"] if neg else "",
            "old_detected": prior.get("modular_detect", "") == "True" if neg else "",
            "cn_detected": prior.get("cn_detect", "") == "True" if neg else "",
        }
        for side in ("require", "ensure"):
            q = (*key, side)
            if q not in queries:
                continue
            x = old_queries[q]["reduced"]["status"]
            y = queries[q]["reduced"]["status"]
            check("UNKNOWN" in (x, y) or x == y, q)
            row[side + "_old"] = x
            i = imports[q]
            check(i["direct"] == queries[q]["direct"], q)
            mid = i["reduced"]["status"]
            check(mid in {"UNKNOWN", y}, q)
            row[side + "_imports"] = mid
            row[side + "_new"] = y
            z = public[q]["status"]
            check("UNKNOWN" in (z, y) or z == y, q)
            row[side + "_public"] = z
            retry = public[q].get("retry_status", "")
            if retry:
                check("UNKNOWN" in (retry, y) or retry == y, q)
            row[side + "_retry"] = retry
        rows.append(row)
    check(len(rows) == len(index), "population")
    focus = [r for r in rows if r["before_reason"] == "modular_loop_missing_invariant"]
    summary = {
        "changed": Counter(r["before"] + "_" + r["after"] for r in rows),
        "missing": Counter(r["after_reason"] for r in focus),
        "frontier": Counter(r["after"] for r in focus if r["frontier"]),
        "after": task_hits(rows, lambda r: r["after"] == "PASS"),
        "before": task_hits(rows, lambda r: r["before"] == "PASS"),
        "gains": task_hits(
            rows, lambda r: r["after"] == "PASS" and r["before"] != "PASS"
        ),
        "rules": facts,
        "imports": Counter(
            q["side"] + "_" + q["reduced"]["status"] for q in imports.values()
        ),
        "public": Counter(
            f"{s}_{r[s + '_new']}_{r[s + '_public']}"
            for s in ("require", "ensure")
            for r in rows
            if s + "_new" in r
        ),
        "after_retries": Counter(
            f"{s}_{r[s + '_retry'] or r[s + '_public']}"
            for s in ("require", "ensure")
            for r in rows
            if s + "_public" in r
        ),
        "timeout_tasks": len(
            {r["task"] for r in public.values() if "retry_status" in r}
        ),
        "resolved": {
            s: task_hits(
                [r for r in rows if s + "_new" in r],
                lambda r, s=s: r[s + "_new"] != "UNKNOWN",
            )
            for s in ("require", "ensure")
        },
        "with_annotations": Counter(r["annotated"] + "_" + r["after"] for r in focus),
        "remaining": Counter(
            q["reduced"]["reason"].split(":")[0]
            for q in queries.values()
            if q["reduced"]["status"] == "UNKNOWN"
        ),
        "scripts": len(scripts),
        "queries": Counter(
            f"{s}_{r[s + '_old']}_{r[s + '_new']}"
            for s in ("require", "ensure")
            for r in rows
            if s + "_new" in r
        ),
        "proof_inputs": {
            p.name: sha(p)
            for p in [
                folder / x
                for x in (
                    "public.jsonl",
                    "imports.jsonl",
                    "engine.json",
                    "proofs.jsonl",
                    "atoms.jsonl",
                    "modular.jsonl",
                    "queries.jsonl",
                )
            ]
        },
    }
    for arm, pairs in (
        ("pairs", [r for r in rows if r["negative"]]),
        ("same", [r for r in rows if r["same"] == "True"]),
    ):
        summary[arm] = {
            "inputs": len(pairs),
            **{
                k: task_hits(pairs, lambda r, k=k: r[k])
                for k in ("old_detected", "detected", "cn_detected", "strict")
            },
            "both": task_hits(pairs, lambda r: r["detected"] and r["cn_detected"]),
            "negative": Counter(r["negative"] for r in pairs),
        }
    return {
        "comparison.csv": export(rows),
        "summary.json": json.dumps(summary, indent=2, sort_keys=True) + "\n",
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--batch", type=Path)
    p.add_argument("--binary", type=Path)
    p.add_argument("--root", type=Path)
    p.add_argument("--out", type=Path, default=ARCHIVE)
    args = p.parse_args()
    if args.batch:
        if not args.binary or not args.root:
            p.error("--batch needs --root and --binary")
        files = collect(args.batch, args.binary, args.root)
        args.out.mkdir(parents=True, exist_ok=True)
        for name, text in files.items():
            (args.out / name).write_text(text)
    for name, text in rebuild(args.out).items():
        path = args.out / name
        if args.batch:
            path.write_text(text)
        else:
            check(path.read_text() == text, path)
    print("Checked", args.out)


if __name__ == "__main__":
    main()
