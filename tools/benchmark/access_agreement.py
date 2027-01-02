"""Join public Fulminate access logs to first-access receipts, preserving verdicts."""

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.benchmark import access_audit, audit_replay as cn, effects_main as calls
from tools.benchmark.effects_comparison import check, cn_outcome, read, shape, unique
from tools.benchmark.safety_witnesses import verify_diagnostics


def key(row):
    return row["pair_id"], row["case_id"]


def access_event(trial, log):
    """Decode the failing operation and owner, never compare process addresses."""
    text = re.sub(r"\x1b\[[0-9;]*m", "", log).strip()
    site = f"function {trial['failed_function']}, file out/case.exec.c, line {trial['failed_line']}"
    event = re.fullmatch(
        r"\*+ Failed at \*+\n" + re.escape(site) + r"\n(Load|Store) failed\.\n  ==> (.*)",
        text, re.DOTALL,
    )
    check(event and trial["stage"] == "execute" and trial["returncode"] == "5"
          and trial["status"] == "FAIL" and trial["reason"] == "check_c_access", "CN access")
    op = "read" if event[1] == "Load" else "write"
    if event[2] == "0[0] (0) not owned":
        return "null_" + op
    frame = re.fullmatch(
        r"(0x[\da-fA-F]+)\[0\] \(\1\) not owned at expected function call stack depth 1\n"
        r"  ==> \(owned at stack depth: 0\)", event[2],
    )
    check(frame and int(frame[1], 16) > 0, "CN ownership")
    return "frame_" + op


def classification(row, witness, control, trial):
    if row["latest_paired"] != "CRASH":
        return "no_crash"
    if witness:
        obstruction = witness.get("read_obstruction")
        if obstruction == "unspecified":
            return "uninitialized_read"
        if obstruction == "absent":
            return "null_read"
        return "frame_" + witness["operation"]
    if row["latest_inline_reason"] == row["latest_modular_reason"] == "invalid_safety_vc":
        # A false safety goal alone does not identify the arithmetic operation.
        if control:
            check(control["harness_sha256"] == trial["original_harness_sha256"]
                  and control["clang_sha256"] == trial["clang_sha256"]
                  and control["qcp_input_id"] == row["qcp_input_id"], "UBSan control")
            if type(control["ubsan_exit"]) is int and control["ubsan_exit"] and re.match(
                r"case\.c:\d+:\d+: runtime error: (signed integer overflow:|negation of -?\d+ cannot be represented)",
                control["runtime_errors"],
            ):
                return "arithmetic_vc"
        return "other_safety_vc"
    return "unexplained"


def first_action(row, trial, witness, pair):
    """Reconstruct the main digest from the reviewed call, then compare C operations."""
    check(pair["qcp_source"] == witness["source"]
          and pair["qcp_function"] == row["qcp_function"], key(row))
    source = (ROOT / trial["cn_source"]).read_text()
    qcp = (ROOT / witness["source"]).read_text()
    plan = ROOT / "benchmark/programs" / row["group"] / "evaluation-plan.json"
    _, _, i, _, j = trial["plan_pointer"].split("/")
    body = calls.catalog.load_current_plan(plan)[0]["pairings"][int(i)]["cases"][int(j)]["cn_body"]
    main = calls.driver(source, row["qcp_function"], trial["cn_function"], body, qcp, {})
    check(cn.digest(body) == row["body_sha256"] and cn.digest(main) == witness["main_sha256"],
          "different main")
    op = access_audit.first_access(source, trial["cn_function"])
    left = shape(trial["cn_source"], trial["cn_function"])
    return bool(op and row["same_code"] == "True" and left
                and left == shape(witness["source"], row["qcp_function"])
                and all(op[k] == witness[k] for k in ("type", "operation", "parameter")))


def same_event(row, trial, observed, kind):
    return (row["latest_inline"] == row["latest_modular"] == "CRASH"
            and all(observed.get(p) == kind for p in cn.PROFILES)
            and all(trial[p + "_failed_function"] == row["cn_function"] for p in cn.PROFILES)
            and all(trial["original_" + f] == trial["compat_" + f]
                    for f in ("harness_sha256", "unit_sha256", "failed_line")))


def audit(folder, *, safety=None, details=False):
    access_audit.verify_panel(folder)
    panel = cn.table(folder / "legacy.csv")
    access = read(folder / "access.json")
    witnesses = access["witnesses"] | access.get("read_obstructions", {})
    controls = unique(read(folder / "legacy.json").get("original_safety", {}).get("rows", []), key)
    pairs = unique(cn.table(cn.CATALOG / "pairs.csv"), lambda r: r["pair_id"])
    trials = unique((r for r in cn.audit() if r["scope"] == "source_reviewed"), key)
    check(trials.keys() == unique(panel, key).keys(), "different pair inventory")
    logs = read(cn.ARCHIVE / "logs.json")
    counts, events, matches = Counter(), defaultdict(Counter), Counter()
    outcomes = defaultdict(lambda: defaultdict(Counter))
    records = []
    for number, row in enumerate(panel, 2):
        trial = trials[key(row)]
        check(all(row[k] == trial[k] for k in
                  ("scope", "group", "cn_function", "body_sha256", "qcp_input_id")), key(row))
        witness = witnesses.get("entry_" + row["qcp_input_id"])
        kind = classification(row, witness, controls.get(key(row)), trial)
        if kind != "no_crash":
            counts[kind] += 1
        observed = {}
        for profile, field in (("original", "cn"), ("compat", "adapted")):
            arm = cn.arm(trial, profile)
            check(row[field] == cn_outcome(arm) and row[field + "_reason"] == arm["reason"], key(row))
            if kind != "no_crash":
                outcomes[kind][profile][arm["reason"]] += 1
            if arm["reason"] == "check_c_access":
                event = access_event(arm, logs[arm["execute_log_sha256"]])
                events[profile][event] += 1
                observed[profile] = event
        if not observed and kind == "no_crash":
            continue
        agree = bool(witness and same_event(row, trial, observed, kind)
                     and first_action(row, trial, witness, pairs[row["pair_id"]]))
        if agree:
            matches[kind] += 1
        if details:
            records.append(dict(pair_id=row["pair_id"], case_id=row["case_id"],
                                comparison_row=int(trial["index"]) + 2, legacy_row=number,
                                diagnosis=kind, access_logs=observed, matching_access=agree))
    return {
        "paired": Counter(r["latest_paired"] for r in panel),
        "diagnostics": counts, "cn_reasons_on_crashes": outcomes,
        "access_logs": events, "matching_first_access_both_profiles": matches,
        "safety_receipts": verify_diagnostics(folder, safety) if safety else None,
        "scope": "Static comparison of source, call digests, access receipts and logs. "
                 "Generated CN units and binaries have archived hashes only. "
                 "No runtime address equality, fresh execution, proof replay or verdict changes.",
        **({"rows": records} if details else {}),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="comparison directory with legacy.csv, legacy.json and access.json")
    parser.add_argument("--safety", type=Path, help="also audit published safety VC receipts")
    parser.add_argument("--details", action="store_true", help="include per-pair row locations")
    args = parser.parse_args()
    print(json.dumps(audit(args.folder, safety=args.safety, details=args.details), indent=2, sort_keys=True))
