"""Independently check closed column obligations at stalled calls.

This experiment does not modify a declaration, construct the caller frame, or
supply a result to either execution. The selector proposes an ordinal. Its
conjunction must compile separately with no assumptions.
"""

import argparse
import json
import re
import subprocess
import sys
import time
from collections import Counter
from hashlib import sha256
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from spectest.auto_definitions import frozen_bytes, require
from spectest.auto_original_arm import _compile_original
from spectest.coq_objects import entry_dependency_cache
from spectest.core import source_with_local_includes
from spectest.heap_encoding import Unsupported
from tools.benchmark.effect_study import digest
from tools.benchmark.effects_comparison import check_prepared_source
from tools.benchmark.relation_candidates import Projection, plans, propose

TACTIC = Path(__file__).with_name("Projection.v").read_text()


def claim(row):
    terms = row["pre"] + row["post"]
    require(
        row["pre"]
        and row["post"]
        and all(re.fullmatch(r"[A-Za-z0-9_@%()= .-]+", term) for term in terms),
        "unsafe_projection",
    )
    return "(" + r" /\ ".join(terms) + ")"


def permutations_to_test(before, after):
    """Perturb observations, not the declaration. A perturbation may still be legal."""
    key = next(
        (k for k, xs in after.items() if xs and all(type(x) is int for x in xs)), None
    )
    if not key:
        return
    n = 1 + max(
        x for xs in (*before.values(), *after.values()) for x in xs if type(x) is int
    )
    values = after[key]
    yield "fresh", {**after, key: (n, *values[1:])}
    if len(values) > 1:
        yield "exchange", {**after, key: (values[-1], *values[1:-1], values[0])}
        yield "duplicate", {k: (*xs[:-1], xs[-2]) for k, xs in after.items()}
        yield "reverse", {k: xs[::-1] for k, xs in after.items()}


def refutations(plan, selected):
    for name, after in permutations_to_test(selected["with"], selected["exists"]):
        changed = plan.render(selected["with"], after)
        if changed["post"] == selected["post"]:
            continue
        require(changed["pre"] == selected["pre"], "different_input")
        target = "(" + claim(changed) + r" \/ False)"
        yield (
            name,
            (
                f"Goal {target}. Proof. Fail solve [select_closed]. Abort.\n"
                f"Lemma check_{name} : ~ {target}. Proof. reject_closed. Qed.\n"
                f"Print Assumptions check_{name}.\n"
            ),
        )


def program(prop, tactic):
    return (
        f"\n{TACTIC}\nLemma checked_projection : {prop}.\n"
        f"Proof. {tactic}. Qed.\nPrint Assumptions checked_projection.\n"
    )


def alternatives(choices):
    prop = r" \/ ".join([*map(claim, choices), "False"])
    require(len(prop) <= 1_048_576, "projection_budget")
    return prop


def control_script(probes):
    return "\n" + TACTIC + "\n" + "".join(probes.values())


def prove(plan, case, choices):
    a = case["entry_match"]["attempts"][-1]
    proof = a["proof"]
    require(
        case["entry_match"]["status"] == "MATCHED"
        and proof["certificate"] == "KERNEL_CHECKED",
        "unchecked_entry",
    )
    manifest = json.loads(
        frozen_bytes(a["original_manifest"], proof["manifest_sha256"])
    )
    require(
        manifest["immutable_sha256"]["goal"] == proof["goal_sha256"], "different_goal"
    )
    raw = frozen_bytes(manifest["files"]["goal"], proof["goal_sha256"])
    deadline = time.monotonic() + 30

    def check(prop, tactic):
        tail = program(prop, tactic)
        tool = {}
        log = _compile_original(
            manifest, None, raw, tail, deadline, compiler_evidence=tool
        )
        require(tool["sha256"] == proof["compiler"]["sha256"], "different_compiler")
        return log.strip(), sha256(tail.encode()).hexdigest()

    log, select = check(alternatives(choices), "select_closed")
    arm = re.fullmatch(
        r"CLOSED_ARM ([0-9]+)(?:%nat)?\s+Closed under the global context", log
    )
    require(arm and int(arm[1]) < len(choices), "bad_selection")
    i = int(arm[1])
    log, checked = check(claim(choices[i]), "closed_pairs")
    require(log == "Closed under the global context", "unchecked_assumptions")
    probes = dict(refutations(plan, choices[i]))
    controls = {}
    if probes:
        script = control_script(probes)
        controls = {
            "status": "UNKNOWN",
            "mutations": list(probes),
            "script_sha256": sha256(script.encode()).hexdigest(),
        }
        try:
            log = _compile_original(manifest, None, raw, script, time.monotonic() + 30)
            if log.strip().splitlines() == ["Closed under the global context"] * len(
                probes
            ):
                controls["status"] = "REFUTED"
        except (Unsupported, subprocess.SubprocessError):
            pass
    return i, select, checked, controls


def audit_call(source, case):
    """Only ground occurrences in a stalled diagnostic are observations."""
    transitions = list(plans(source, case["executor_error"]))
    choices = list(propose(transitions, case["bindings"]))
    if not choices:
        return {"status": "NO_PROPOSAL"}
    (plan,) = transitions
    i, select, checked, controls = prove(plan, case, choices)
    return {
        "status": "CLOSED_PROJECTION",
        "projection": plan.snapshot(),
        "bindings": list(case["bindings"].items()),
        "attempt_space": len(choices),
        "selected": i,
        "candidate": choices[i],
        "controls": controls,
        "selection_sha256": select,
        "conjunction_sha256": checked,
        "context_sha256": case["entry_match"]["attempts"][-1]["proof"]["goal_sha256"],
    }


def audit(root):
    jobs = sorted(root.glob("*/*/drivers.json"))
    if not jobs:
        raise ValueError("missing C driver reports")
    receipts = []
    runs = 0
    with entry_dependency_cache():
        for p in jobs:
            drivers = json.loads(p.read_bytes())
            if "paired" not in drivers:
                require("fallback" in drivers, "missing_C_captures")
                continue
            require("report" in drivers["paired"], "missing_paired_report")
            runs += 1
            report = json.loads(p.with_name("report.json").read_bytes())
            job = json.loads(p.with_name("job.json").read_bytes())
            inputs = {r["id"]: r for r in drivers["inputs"]}
            original = next(iter(inputs.values()))["source_sha256"]
            if report["provenance"]["source_sha256"] != original:
                check_prepared_source(job, report)
            for arm in ("inline", "modular"):
                r = json.loads(Path(report["branches"][arm]["report"]).read_bytes())
                for case in r["results"]:
                    error = case.get("executor_error") or {}
                    if error.get("fault_code") != "unresolved_call_permission":
                        continue
                    src = r["provenance"]["source_sha256"]
                    require(
                        src == report["provenance"]["source_sha256"],
                        "different_arm_source",
                    )
                    point = inputs[case["id"]]
                    source = source_with_local_includes(
                        Path(r["source"]),
                        job["qcp"].get("include_dirs", []),
                        primary_source=frozen_bytes(r["source"], src).decode(),
                    )
                    require(
                        sha256(source.encode()).hexdigest()
                        == r["provenance"]["included_source_sha256"],
                        "different_signature_context",
                    )
                    try:
                        outcome = audit_call(source, case)
                    except (
                        Unsupported,
                        ValueError,
                        KeyError,
                        TypeError,
                        RecursionError,
                    ):
                        outcome = {"status": "OUTSIDE_FRAGMENT"}
                    except subprocess.TimeoutExpired:
                        outcome = {"status": "TIMEOUT"}
                    except subprocess.CalledProcessError:
                        outcome = {"status": "OPEN_PROJECTION"}
                    receipts.append(
                        {
                            "task": drivers["task"],
                            "id": case["id"],
                            "arm": arm,
                            "source_sha256": point["source_sha256"],
                            "main_sha256": point["main_sha256"],
                            "entry_sha256": point["entry_sha256"],
                            "compiled_source_sha256": src,
                            "binary_sha256": r["provenance"]["binary_sha256"],
                            "result": case["status"],
                            **outcome,
                        }
                    )
    return {
        "schema": "tespec-column-projection/v1",
        "scope": "pure conjuncts mentioning changed columns at unresolved call permissions",
        "jobs": runs,
        "fallback_jobs": len(jobs) - runs,
        "status": Counter(r["status"] for r in receipts),
        "calls": receipts,
    }


def verify_projection(report, calls, binary):
    """Check per-arm accounting independently of the original paired verdicts."""
    expected = {
        (key, arm)
        for key, case in calls.items()
        for arm in ("inline", "modular")
        if case["entry"] == "C"
        and case[f"after_{arm}_fault"] == "unresolved_call_permission"
    }
    require(
        report["schema"] == "tespec-column-projection/v1"
        and report["status"] == Counter(r["status"] for r in report["calls"])
        and report["jobs"]
        == len({k[:2] for k, r in calls.items() if r["entry"] == "C"})
        and report["jobs"] + report["fallback_jobs"] == len({k[:2] for k in calls}),
        "projection_inventory",
    )
    seen, closed, controls = set(), {}, {}
    for row in report["calls"]:
        key = (*row["task"].split("/"), row["id"])
        arm = row["arm"]
        require(
            (key, arm) in expected
            and (key, arm) not in seen
            and row["binary_sha256"] == binary
            and all(
                row[k] == calls[key][k]
                for k in ("source_sha256", "entry_sha256", "main_sha256")
            )
            and row["result"] == calls[key]["after_" + arm] == "UNKNOWN",
            "different_call",
        )
        seen.add((key, arm))
        if row["status"] != "CLOSED_PROJECTION":
            require(
                row["status"]
                in ("NO_PROPOSAL", "OUTSIDE_FRAGMENT", "TIMEOUT", "OPEN_PROJECTION"),
                "unknown_projection_status",
            )
            continue
        plan = Projection.restore(row["projection"])
        choices = list(propose([plan], dict(row["bindings"])))
        selection = program(alternatives(choices), "select_closed")
        c = row["candidate"]
        proof = program(claim(c), "closed_pairs")
        require(
            row["conjunction_sha256"] == sha256(proof.encode()).hexdigest()
            and 0 <= row["selected"] < row["attempt_space"] == len(choices) <= 256
            and digest(c) == digest(choices[row["selected"]])
            and sha256(selection.encode()).hexdigest() == row["selection_sha256"]
            and sorted(c["order"]) == list(range(len(c["order"])))
            and all(
                re.fullmatch("[0-9a-f]{64}", row[f])
                for f in ("selection_sha256", "context_sha256")
            )
            and c["unprojected"]["require"]
            and c["unprojected"]["ensure"],
            "unbound_projection",
        )
        view = {
            k: row[k]
            for k in (
                "candidate",
                "attempt_space",
                "selected",
                "controls",
                "conjunction_sha256",
                "selection_sha256",
            )
        }
        require(view == closed.setdefault(key, view), "different_columns")
        probes = dict(refutations(plan, choices[row["selected"]]))
        require(
            (not probes and row["controls"] == {})
            or (
                probes
                and row["controls"]["status"] in ("REFUTED", "UNKNOWN")
                and list(probes) == row["controls"]["mutations"]
                and sha256(control_script(probes).encode()).hexdigest()
                == row["controls"]["script_sha256"]
            ),
            "different_control_script",
        )
        if row["controls"].get("status") == "REFUTED":
            controls[key] = len(probes)
    require(seen == expected, "missing_projection_attempt")
    return {
        "attempted_arms": len(seen),
        "status": report["status"],
        "inputs_with_projection": len(closed),
        "refuted_variants": sum(controls.values()),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    data = audit(args.study)
    args.output.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")
    print(data["status"])
