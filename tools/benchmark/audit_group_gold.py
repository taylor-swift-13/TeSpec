#!/usr/bin/env python3
"""Audit paired CN/QCP gold sources, outcomes, and kernel receipts."""

import argparse
import hashlib
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
ALLOWED_ASSUMPTIONS = {
    "CNotation.eval_addr_expr",
    "FunctionalExtensionality.functional_extensionality_dep",
    "PropExtensionality.propositional_extensionality",
}


def read(path):
    return json.loads(path.read_text())


def checked(reference):
    path = (ROOT / reference["path"]).resolve()
    if not path.is_relative_to(ROOT) or not path.is_file():
        raise ValueError(f"Missing gold artifact {path}")
    if hashlib.sha256(path.read_bytes()).hexdigest() != reference["sha256"]:
        raise ValueError(f"Gold artifact hash mismatch {path}")
    return path


def audit(gold_path):
    gold = read(gold_path)
    group = gold["program_group"]
    sources = gold["sources"]
    for reference in sources.values():
        checked(reference)
    for reference in gold["predicates"].values():
        checked(reference)
    plan = read(checked(gold["plan"]))
    validation = read(checked(gold["validation"]))
    cn = read(checked(validation["cn_verification"]))
    certificate = read(checked(validation["qcp_verification"]))
    assert cn["exit_code"] == 0 and cn["source"] == sources["cn"]
    assert certificate["source"] == sources["qcp"]
    checked(certificate["binary"])
    goal = checked(certificate["goal"]).read_text()
    candidate = checked(certificate["candidate"]).read_text()
    checked(certificate["audit"])
    for dependency in certificate["dependencies"]:
        checked(dependency)
    assert not re.search(r"(?m)^\s*(?:Axiom|Parameter|Admitted|admit)\b", candidate)
    targets = re.findall(
        r"Axiom (proof_of_\w+)\s*:", goal.split("Module Type VC_Correct.")[1]
    )
    assert len(targets) == certificate["obligations"] and targets == certificate["targets"]
    assert all(stage["exit_code"] == 0 for stage in certificate["stages"])
    assert len(certificate["stages"]) == 6
    assert certificate["audit_text"].count("Axioms:") == len(targets)
    assert set(certificate["assumptions"]) == ALLOWED_ASSUMPTIONS
    cases = {case["id"] for pair in plan["pairings"] for case in pair["cases"]}
    executions = validation["tespec"]["executions"]
    expected_keys = {(case, mode) for case in cases for mode in ("inline", "modular")}
    assert {(row["case"], row["strategy"]) for row in executions} == expected_keys
    assert len(executions) == len(expected_keys)
    for row in executions:
        assert row["source_sha256"] == sources["qcp"]["sha256"]
        assert row["expected"] == row["effective_status"] == "PASS"
        assert row["expected_match"] and row["branch_evaluation"] is not None
        for phase in ("native", "auto"):
            cost = row.get(phase)
            if cost:
                assert cost["wall_seconds"] >= 0 and cost["max_process_rss_kib"] > 0
                assert cost["tokens"] == 0
    for row in validation["fulminate"]["rows"]:
        assert row["status"] == row["expected"] == "PASS"
    control = validation["gold_control"]
    assert control["fulminate"]["status"] == gold["separating_control"]["expected"]
    control_exit = control["fulminate"]["test"]["exit_code"]
    assert (control_exit == 0) == (gold["separating_control"]["expected"] == "PASS")
    assert len(control["tespec"]) == 2
    assert all(row["effective_status"] == row["expected"] for row in control["tespec"])
    assert "storeA" not in checked(sources["qcp"]).read_text()
    assert "storeA" not in checked(gold["predicates"]["qcp"]).read_text()
    summary = validation["summary"]
    assert summary["auto_matches"] == len(expected_keys)
    assert summary["metered_cli_model_calls"] == summary["observed_cli_tokens"] == 0
    if certificate["proof_origin"]["status"] == "UNMETERED_CONVERSATION_ADAPTATION":
        assert certificate["proof_origin"]["tokens"] is None
    print(f"{group}: CN verified, {len(targets)} QCP roots kernel-checked, "
          f"{len(executions)} Auto matches, separating control matched")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--group", action="append")
    parser.add_argument("--gold", type=Path)
    args = parser.parse_args()
    if args.gold:
        audit(args.gold)
        return
    for group in args.group or ("dll_remove", "dll_remove_strong"):
        audit(ROOT / "benchmark/programs" / group / "gold.json")


if __name__ == "__main__":
    main()
