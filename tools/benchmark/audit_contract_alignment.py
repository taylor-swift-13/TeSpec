#!/usr/bin/env python3
"""Check reviewed contract bindings and reuse existing measurements; not an equivalence prover."""
import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path

from organize_tespec_routes import digest, inputs, reusable_row

ROOT = Path(__file__).resolve().parents[2]


def load(path):
    return json.loads((ROOT / path).read_bytes())


def sha(path):
    return hashlib.sha256((ROOT / path).read_bytes()).hexdigest()


def ref(path):
    return {"path": str(path), "sha256": sha(path)}


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def checked(record):
    require(ref(record["path"]) == {"path": record["path"], "sha256": record["sha256"]},
            "changed artifact: " + record["path"])


def contract(path, function, text=None):
    if text is None:
        text = (ROOT / path).read_text()
    matches = re.findall(r"\b" + re.escape(function) +
                         r"\s*\([^;{}]*\)\s*(/\*@.*?\*/)\s*\{", text, re.S)
    require(len(matches) == 1, "ambiguous function contract: " + path + "/" + function)
    return matches[0]


def audit(group):
    base = Path("benchmark/programs") / group
    plan = load(base / "evaluation-plan.json")
    review_path = base / "contract-alignment.json"
    review = load(review_path)
    require(review["schema"] == "benchmark-contract-alignment/v1", "unsupported review schema")
    require(review["program_group"] == group, "wrong review group")
    checked(review["plan"])
    require(review["plan"] == ref(base / "evaluation-plan.json"), "wrong reviewed plan")
    files = {v["id"]: load(v["manifest"])["files"] for v in load(base / "manifest.json")["variants"]}
    declared = {}
    for item in review["reviewed_pairs"]:
        key = item["cn_variant"], item["qcp_variant"], item["qcp_function"]
        require(key not in declared, "duplicate review")
        declared[key] = item
        require(item["review_status"] == "REVIEWED_STRUCTURAL_CORRESPONDENCE",
                "review status does not authorize a correspondence claim")
        require(item["family"] in review["families"], "missing semantic correspondence")
        for lang in ("cn", "qcp"):
            checked(item[lang + "_source"])
            expected = files[item[lang + "_variant"]][lang]
            require(item[lang + "_source"] == ref(expected["path"]) and sha(expected["path"]) == expected["sha256"],
                    "review is not bound to current manifest")
            raw = contract(expected["path"], item[lang + "_function"])
            require(hashlib.sha256(raw.encode()).hexdigest() == item[lang + "_contract_sha256"],
                    "contract changed since semantic review")
    pending = {(r["cn_variant"], r["qcp_variant"], r["qcp_function"]) for r in review["pending_pairs"]}
    require(not (pending & declared.keys()), "scope is both pending and reviewed")
    pair_keys = {(p["cn_variant"], p["qcp_variant"], p["function"]) for p in plan["pairings"]}
    require(len(pair_keys) == len(plan["pairings"]) and pair_keys == declared.keys() | pending,
            "review does not account for every pairing")
    for p in plan["pairings"]:
        key = p["cn_variant"], p["qcp_variant"], p["function"]
        require(p["contract_comparison"]["same_contract_comparison"] == (key in declared),
                "pending/reviewed fair-comparison flag disagrees")
    execution_path = Path("benchmark/results") / group / "tespec/current-executions.json"
    execution = load(execution_path)
    tasks, _, _ = inputs(group)
    rows = execution["executions"]
    index = {(r["variant"], r["case"], r["strategy"]): i for i, r in enumerate(rows)}
    require(len(index) == len(rows) and index.keys() == tasks.keys(), "execution matrix changed")
    for key, detail in tasks.items():
        require(reusable_row(rows[index[key]], detail), "execution identity changed: " + repr(key))
    rebound = execution.get("plan_metadata_rebinding")
    task_hash = digest({json.dumps(k): v for k, v in tasks.items()})
    if rebound:
        require(rebound["tasks_sha256_before"] == rebound["tasks_sha256_after"] == task_hash,
                "pairing-only revision changed native tasks")
        require(rebound["current_plan_sha256"] == sha(base / "evaluation-plan.json"),
                "stale plan rebinding")
        require(rebound["plan_at_execution_sha256"] == execution["profile"]["plan_sha256"],
                "original measurement plan lost")
        require(rebound["execution_rows_sha256"] == digest(rows), "measured rows were changed")
        require(rebound["alignment"] == ref(review_path), "wrong reviewed alignment")
    else:
        require(execution["profile"]["plan_sha256"] == sha(base / "evaluation-plan.json"),
                "changed measurement plan without identity audit")

    # Archival checks, not a new Coq/CN run; keep the primary function scope.
    primary = review["primary_verification"]
    for name in ("cn_result", "cn_receipt", "qcp_result", "qcp_receipt"):
        checked(primary[name])
    for lang in ("cn", "qcp"):
        result = load(primary[lang + "_result"]["path"])
        checked({"path": result["source"]["path"], "sha256": result["source"]["sha256"]})
        require(result["source"]["path"] == files[plan["primary_" + lang + "_variant"]][lang]["path"],
                "certificate covers a different primary source")
    cn_receipt = load(primary["cn_receipt"]["path"])
    qcp_receipt = load(primary["qcp_receipt"]["path"])
    require(cn_receipt["cn"]["exit_code"] == 0, "CN primary was not verified")
    require(cn_receipt["cn_source_sha256"] == files[plan["primary_cn_variant"]]["cn"]["sha256"]
            and cn_receipt["qcp_source_sha256"] == files[plan["primary_qcp_variant"]]["qcp"]["sha256"],
            "primary receipt source identity mismatch")
    require(sha(qcp_receipt["original_goal"]) == qcp_receipt["original_goal_sha256"]
            and sha(qcp_receipt["proof"]) == qcp_receipt["proof_sha256"],
            "QCP original VC or proof changed")
    require(all(m["exit_code"] == 0 for m in qcp_receipt["compilation"])
            and qcp_receipt["kernel_check"]["exit_code"] == 0,
            "QCP compilation/audit/kernel receipt is not successful")
    # Reuse original Fulminate calls by exact CN source, concrete harness and
    # logical input. Different QCP wrappers need the same reviewed helper contract.
    require("fulminate_archive" in review, "review must name its measurement archive")
    archive_path = Path(review["fulminate_archive"])
    archive = load(archive_path)["runs"]
    reused = []
    used_cn, used_qcp = set(), set()
    repaired_count = repaired_cases = 0
    for p in plan["pairings"]:
        key = p["cn_variant"], p["qcp_variant"], p["function"]
        if key not in declared:
            continue
        item = declared[key]
        repaired = "previous_cn_variant" in item
        repaired_count += int(repaired)
        for case in p["cases"]:
            candidates = []
            for i, r in enumerate(archive):
                if r["variant"] != p["cn_variant"]:
                    continue
                if not all(r["plan_case"].get(k) == case.get(k) for k in
                           ("value", "cn_body", "binds", "expected", "precondition_valid")):
                    continue
                other = files[r["paired_qcp_variant"]]["qcp"]
                data = (ROOT / other["path"]).read_bytes()
                if hashlib.sha256(data).hexdigest() != r["qcp_source_sha256"]:
                    commit = review.get("fulminate_source_commit", "")
                    require(bool(re.fullmatch(r"[0-9a-f]{40}", commit)),
                            "missing pinned source commit for historical QCP input")
                    data = subprocess.check_output(
                        ["git", "show", commit + ":" + other["path"]], cwd=ROOT)
                require(hashlib.sha256(data).hexdigest() == r["qcp_source_sha256"],
                        "historical QCP source hash mismatch")
                if re.sub(r"\s+", "", contract(other["path"], item["qcp_function"], data.decode())) != re.sub(
                        r"\s+", "", contract(item["qcp_source"]["path"], item["qcp_function"])):
                    continue
                candidates.append(i)
            require(bool(candidates), "no matching measured CN input: " + case["id"])
            i = min(candidates)
            r = archive[i]
            require(r["cn_source_sha256"] == item["cn_source"]["sha256"],
                    "archived CN source mismatch")
            require(r["fulminate_pipeline"]["exit_code"] == r["fulminate_test"]["exit_code"] == 0,
                    "unresolved Fulminate result")
            require(case["expected"] == "PASS", "negative reuse needs explicit fault evidence")
            erows = [index[p["qcp_variant"], case["id"], s] for s in ("inline", "modular")]
            for j in erows:
                require(rows[j]["effective_status"] == rows[j]["expected"] == "PASS"
                        and rows[j]["expected_match"], "unresolved teSpec result")
            used_cn.add(i)
            used_qcp.update(erows)
            repaired_cases += int(repaired)
            reused.append({"cn_variant": p["cn_variant"], "qcp_variant": p["qcp_variant"],
                           "case": case["id"], "fulminate_archive_row": i,
                           "tespec_execution_rows": erows, "repaired_pairing": repaired})
    def metric(items, resource):
        return {"measured_calls": len(items),
                "wall_seconds": sum(m["wall_seconds"] for m in items),
                "max_process_rss_kib": max((resource(m) for m in items), default=None),
                "tokens": sum(m["tokens"] for m in items)}
    cn_rows = [archive[i] for i in sorted(used_cn)]
    qcp_rows = [rows[i] for i in sorted(used_qcp)]
    costs = {name: metric([r[name] for r in cn_rows], lambda m: m["resources"]["max_process_rss_kib"])
             for name in ("fulminate_pipeline", "fulminate_test")}
    costs.update({name: metric([r[name] for r in qcp_rows if r.get(name)],
                              lambda m: m["max_process_rss_kib"]) for name in ("native", "auto")})
    return {
        "schema": "benchmark-contract-alignment-evidence/v1", "program_group": group,
        "alignment": ref(review_path), "plan": ref(base / "evaluation-plan.json"),
        "scope": "Reviewed function contracts only. Row offsets are zero based. Pending clients and historical cohorts retain their original scope. Structural review is not a mechanized cross-logic equivalence proof.",
        "evidence_reuse": {"fresh_tool_or_model_calls": 0, "new_cli_tokens": 0,
                           "original_plan_sha256": execution["profile"]["plan_sha256"],
                           "tespec_tasks_sha256_before": task_hash, "tespec_tasks_sha256_after": task_hash,
                           "execution_tasks_unchanged": len(tasks),
                           "teSpec": ref(execution_path), "fulminate": ref(archive_path)},
        "summary": {"reviewed_cn_source_variants": len({k[0] for k in declared}),
                    "reviewed_helper_pairings": len(declared), "reviewed_case_pairs": len(reused),
                    "auto_executions": len(used_qcp), "auto_pass": len(used_qcp),
                    "repaired_helper_pairings": repaired_count, "repaired_case_pairs": repaired_cases,
                    "repaired_auto_executions": repaired_cases * 2, "repaired_auto_pass": repaired_cases * 2,
                    "unique_fulminate_executions_reused": len(used_cn), "pending_client_pairings": len(pending),
                    "whole_group_auto_pass": sum(r["effective_status"] == "PASS" for r in rows),
                    "whole_group_auto_executions": len(rows),
                    "whole_group_auto_unknown": sum(r["effective_status"] == "UNKNOWN" for r in rows),
                    "formal_cross_logic_equivalence": "NOT_PROVED"},
        "primary_verification": review["primary_verification"],
        "costs": {"basis": "Existing measured calls, once per actual execution. This is a subset of group costs, not additional work. No new benchmark or proof run.",
                  "reused_stages": costs, "formal_verification": "Reuse existing group stage costs without duplication.",
                  "itp": "NOT_RUN_THIS_ALIGNMENT"},
        "rows": reused,
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--group", required=True)
    ap.add_argument("--publish", action="store_true")
    args = ap.parse_args()
    receipt = audit(args.group)
    path = ROOT / "benchmark/results" / args.group / "evidence/contract-alignment.json"
    if args.publish:
        path.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n")
    else:
        require(json.loads(path.read_bytes()) == receipt, "published receipt is stale")
    print(json.dumps(receipt["summary"], ensure_ascii=False))


if __name__ == "__main__":
    main()
