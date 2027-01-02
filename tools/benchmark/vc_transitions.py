"""Track the earlier Auto run's unresolved VCs across two C-main studies.

The unit is one invocation of the decision procedure. A VC with several
original proof roots is decided only if the report covers the entire set.
The comparison never gives credit for a changed or missing obligation.
"""

from __future__ import annotations

import csv
from collections import Counter
from hashlib import sha256
from pathlib import Path

from tools.benchmark.effect_study import captured_callbacks, check, digest, read, sha, unique


def cases(folder):
    run = read(folder / "run.json")
    integrated = captured_callbacks(run)
    for group in read(folder / "manifest.json"):
        if not all(p["capture"] == "ok" for p in group["inputs"]):
            check(not integrated, "incomplete C capture")
            continue
        suite, task = group["task"].split("/")
        job = folder / group["task"]
        report = read(job / "report.json")
        check(sha(job / "job.json") == report["provenance"]["job_sha256"], job)
        for arm in ("inline", "modular"):
            branch = report["branches"][arm]
            data = read(Path(branch["report"]))
            check(data["provenance"]["binary_sha256"] == run["binary_sha256"], job)
            check(not branch["itp"].get("model_calls"), job)
            for case in data["results"]:
                yield (suite, task, case["id"], arm), data["provenance"], case


def context(prov, case):
    vc = case["vc"]
    manifest = read(Path(vc["manifest"]))
    layout = case["target_layout"]
    check(layout == manifest["target_layout"] == vc["target_layout"], "layout")
    goal = sha(Path(manifest["files"]["goal"]))
    check(
        goal == manifest["immutable_sha256"]["goal"] == vc["immutable_sha256"]["goal"],
        "goal",
    )
    deps = {}
    for field in (
        "coq_dependencies",
        "generated_coq_dependencies",
        "runtime_dependencies",
    ):
        check(vc.get(field, []) == manifest.get(field, []), field)
        deps[field] = []
        for dep in vc.get(field, []):
            path = Path(dep.get("staged") or dep["source"])
            check(sha(path) == dep["sha256"], path)
            if dep.get("compiled"):
                check(sha(Path(dep["compiled"])) == dep["compiled_sha256"], path)
            deps[field].append(
                (dep["module"], dep["sha256"], dep.get("compiled_sha256"))
            )
    check(vc.get("opaque_imports") == manifest.get("opaque_imports"), "opaque imports")
    binds = [case.get(k) for k in ("spec", "arguments", "bindings", "type_bindings")]
    key = [
        goal,
        layout,
        binds,
        deps,
        vc.get("opaque_imports"),
        prov["runtime_source_sha256"],
    ]
    return goal, digest(key)


def parent_status(case, source, decision):
    """A local model is diagnostic if the enclosing check kept the VC open."""
    check(source["auto_decision"] == decision, "different decision receipt")
    check(source["original_status"] == "UNKNOWN", "not a residual VC")
    if source["status"] != decision["status"]:
        check(
            case["status"] == source["status"] == "UNKNOWN"
            and decision["status"] == "INVALID"
            and decision["certificate"] == "NOT_CHECKED"
            and decision["vc_index"]
            not in case["auto_route"].get("refuted_roots", {}).values(),
            "unexplained parent status",
        )
    return source["status"]


def records(folder, *, wanted=None, recovered=False):
    for key, prov, case in cases(folder):
        if wanted is not None and key not in wanted:
            continue
        decisions = case.get("auto_route", {}).get("results", [])
        if recovered:
            decisions = [
                r for r in decisions if r["reason"] == "original_decide_kernel_checked"
            ]
        elif wanted is None:
            decisions = [
                r
                for r in decisions
                if case["vc_results"][r["vc_index"]]["status"] == "UNKNOWN"
            ]
        if not decisions:
            continue
        goal, ctx = context(prov, case)
        for decision in decisions:
            idx = decision["vc_index"]
            source = case["vc_results"][idx]
            path = Path(decision["artifact"])
            check(sha(path) == decision["sha256"], path)
            body = read(path)
            if recovered and "recovered_with_slack_ms" not in body:
                continue
            query = body["input"]
            check(idx == body["vc_index"], path)
            check(body["status"] == decision["status"], path)
            accepted = parent_status(case, source, decision)
            check(decision["certificate"] == body["certificate"], path)
            roots = query["vc"]["proof_roots"]
            check(roots and roots == source["proof_roots"], path)
            check(
                all(query["vc"][f] == source[f] for f in ("kind", "path", "goal")), path
            )
            proof = (body.get("original_decision") or {}).get("proof", {})
            reason = (
                proof.get("reason", "other")
                if accepted == decision["status"]
                else "diagnostic_only"
            )
            msg = proof.get("compiler_message", "")
            if reason == "compiler_rejected" and msg.endswith("No applicable tactic."):
                reason = "no_applicable_tactic"
            result = {
                "kind": source["kind"],
                "roots": " ".join(roots),
                "goal": goal,
                "identity": digest([ctx, query]),
                "reason": reason,
                "status": accepted,
                "local": decision["status"],
                "certificate": decision["certificate"],
                "proof": "",
            }
            if result["certificate"] == "KERNEL_CHECKED" and body.get("proof_program"):
                check(
                    goal == body["goal_sha256"] and roots == body["proof_roots"], path
                )
                check(
                    sha(Path(case["vc"]["manifest"])) == body["manifest_sha256"], path
                )
                program_hash = sha256(body["proof_program"].encode()).hexdigest()
                check(program_hash == body["proof_program_sha256"], path)
                result["proof"] = program_hash
            if recovered:
                check(result["proof"] and accepted == "VALID", path)
                result["budget_ms"] = body["recovered_with_slack_ms"]
            yield (*key, idx), result


def compare(old, new):
    for key, a in sorted(old.items()):
        b = new.get(key, {})
        same = a["identity"] == b.get("identity")
        yield dict(
            zip(("suite", "task", "input", "arm", "index"), key, strict=True),
            kind=a["kind"],
            before_local=a.get("local", a["status"]),
            after_local=b.get("local", b.get("status", "")) if same else "",
            roots=a["roots"],
            reason=a["reason"],
            original_goal_sha256=a["goal"],
            before_identity=a["identity"],
            after_identity=b.get("identity", ""),
            result=b["status"] if same else ("CHANGED" if b else "ABSENT"),
            certificate=b["certificate"] if same else "",
            proof_sha256=b["proof"] if same else "",
        )


def summary(rows):
    unique(
        rows, lambda r: tuple(r[k] for k in ("suite", "task", "input", "arm", "index"))
    )
    counts = Counter()
    for row in rows:
        status = row["result"]
        comparable = row["before_identity"] == row["after_identity"]
        check(row["before_local"] in ("INVALID", "UNKNOWN"), row)
        if not comparable:
            check(not row["after_local"], row)
            check(status == ("CHANGED" if row["after_identity"] else "ABSENT"), row)
            check(not row["certificate"] and not row["proof_sha256"], row)
        else:
            check(status in {"VALID", "INVALID", "UNKNOWN"}, row)
            if row["after_local"] != status:
                check(
                    row["after_local"] == "INVALID"
                    and status == "UNKNOWN"
                    and row["certificate"] == "NOT_CHECKED",
                    row,
                )
        if row["proof_sha256"]:
            check(row["certificate"] == "KERNEL_CHECKED" and status != "UNKNOWN", row)
        counts[status] += 1
    return counts


def inventory(items):
    result = {}
    for key, record in items:
        check(key not in result, ("duplicate native VC", key))
        result[key] = record
    return result


def export(before, after, path):
    old = inventory(records(before))
    current = inventory(records(after, wanted={key[:4] for key in old}))
    rows = list(compare(old, current))
    totals = summary(rows)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    return {"csv_sha256": sha(path), "counts": totals}


def reopened(delta):
    """current_only runs in reverse: the right endpoint is the *older* run."""
    rows = delta["current_only"]
    summary(rows)
    return {tuple(row[k] for k in ("suite", "task", "input", "arm", "index")): row
            for row in rows if row["result"] == "VALID" and row["certificate"] == "KERNEL_CHECKED"}


def replay_reopened(folder, delta_path, *, timeout_ms=20000):
    """Try each lost proof with its own budget. Never merge into the study."""
    import time
    from spectest.auto_decide import prove_original_batch

    delta = read(delta_path)
    check(sha(folder / "manifest.json") == delta["run"]["manifest_sha256"], "archive")
    pending = reopened(delta)
    trials = []
    for arm, provenance, case in cases(folder):
        keys = sorted(k for k in pending if k[:4] == arm)
        if not keys:
            continue
        goal, ctx = context(provenance, case)
        decisions = unique(case["auto_route"]["results"], lambda d: d["vc_index"])
        for key in keys:
            row = pending.pop(key)
            item = decisions[key[-1]]
            artifact = Path(item["artifact"])
            check(sha(artifact) == item["sha256"], "decision artifact")
            query = read(artifact)["input"]
            roots = row["roots"].split()
            check(goal == row["original_goal_sha256"] and item["status"] == row["before_local"]
                  and case["vc_results"][key[-1]]["status"] == "UNKNOWN"
                  and query["vc"]["proof_roots"] == roots
                  and digest([ctx, query]) == row["before_identity"], "reopened query")
            notes = [{}]
            start = time.monotonic()
            result, = prove_original_batch(case, [query], timeout_ms, diagnostics=notes)
            receipt = dict(key=list(key), identity=row["before_identity"], roots=roots,
                           seconds=round(time.monotonic() - start, 4), previous=row["reason"],
                           result="UNKNOWN", reason=notes[0].get("reason"))
            if result:
                check(result["status"] == "VALID" and result["certificate"] == "KERNEL_CHECKED"
                      and result["proof_roots"] == roots and result["goal_sha256"] == goal
                      and sha256(result["proof_program"].encode()).hexdigest()
                      == result["proof_program_sha256"], "incomplete isolated proof")
                receipt.update(result="VALID", reason=result["reason"],
                               program_sha256=result["proof_program_sha256"],
                               manifest_sha256=result["manifest_sha256"],
                               compiler_sha256=result["compiler"]["sha256"],
                               assumptions=result["assumptions"])
            trials.append(receipt)
    check(not pending, "missing reopened VC")
    return dict(schema="tespec-isolated-proofs/v1", comparison_sha256=sha(delta_path),
                timeout_ms=timeout_ms, trials=trials)
