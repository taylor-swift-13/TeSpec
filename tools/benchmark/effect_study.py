"""Compare two C main studies by identical captured inputs, before optional ITP."""

import argparse
import csv
import json
import re
import sys
from collections import Counter
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from spectest.concrete_memory import Memory
from spectest.execution_pair import _verdict
from tools.benchmark.effects_comparison import (
    check,
    check_prepared_source,
    read,
    unique,
)
from tools.qcp_regression import sha

SUITES = {"qcp": "regression/qcp-398", "fe": "benchmark/formaleval"}
MODES = ("inline", "modular", "paired")
PREVIOUS = {
    "observations": "effects",
    "instantiation": "observations",
    "footprints": "instantiation",
    "relations": "footprints",
    "modules": "relations",
    "streams": "modules",
    "observers": "streams",
    "witnesses": "observers",
    "branches": "witnesses",
    "closure": "branches",
    "sharing": "closure",
    "joint": "sharing",
    "cuts": "joint",
    "joins": "cuts",
    "covers": "joins",
    "segments": "covers",
    "views": "segments",
    "bridges": "views",
    "discharge": "bridges",
    "contexts": "discharge",
    "conditions": "contexts",
    "trails": "conditions",
}


def series_from(first):
    """All successors inheriting an evidence requirement, including its first use."""
    series = [first]
    for name, previous in PREVIOUS.items():
        if previous in series:
            series.append(name)
    return tuple(series)


REVERSE_SERIES = series_from("footprints")


def digest(obj):
    return sha256(
        json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def observed(case):
    inst = case.get("instance", {})
    if not inst.get("complete"):
        return ""
    frame = case.get("memory_search", {}).get("caller_frame", [])
    return digest(
        [inst["return_value"], Memory.observed_cells(inst["final_memory"] + frame)]
    )


def unresolved(arm):
    """Keep the primary proof failure and the fallback reason distinct."""
    if arm["status"] != "UNKNOWN":
        return ""
    reasons = set()
    for attempt in arm.get("entry_match", {}).get("attempts", []):
        if attempt.get("reason") not in (None, "exact_bound_heap"):
            reasons.add("entry/" + attempt["reason"])
        if attempt.get("execution_error"):
            reasons.add("entry/bound_execution_error")
    for decision in arm.get("auto_route", {}).get("results", []):
        if decision["status"] != "UNKNOWN":
            continue
        reason = decision.get("reason", "unresolved").split(":")[0]
        reasons.add("auto/" + reason)
        if path := decision.get("artifact"):
            check(sha(Path(path)) == decision["sha256"], "decision evidence")
            phases = read(Path(path)).get("original_decision") or {}
            if (
                isinstance(phases, dict)
                and isinstance(phases.get("proof"), dict)
                and (why := phases["proof"].get("reason"))
            ):
                reasons.add("proof/" + why.split(":")[0])
    return "|".join(sorted(reasons))


def measurements(report, left, right):
    inst = left.get("instance", {})
    both, reason = _verdict(left, right, report["same_entry"], inst, report["replay"])
    row = {
        "paired": both,
        "reason": reason,
        "complete": int(bool(inst.get("complete"))),
        "outcome_sha256": observed(left),
        "same_entry": report["same_entry"],
    }
    for mode, arm in (("inline", left), ("modular", right)):
        check(arm["status"] == report[mode].get("auto_status", "NOT_RUN"), report["id"])
        row[mode] = arm["status"]
        row[mode + "_reason"] = arm["reason"]
        # A guarded path can stop at a permission check before it has a
        # validated trace. Keep the native cause distinct from the verdict.
        row[mode + "_fault"] = (arm.get("executor_error") or {}).get("fault_code")
        row[mode + "_detail"] = unresolved(arm)
        row[mode + "_kernel_vcs"] = sum(
            d.get("certificate") == "KERNEL_CHECKED"
            and d["status"] in ("VALID", "INVALID")
            for d in arm.get("auto_route", {}).get("results", [])
        )
    events = inst.get("external_calls", [])
    row["effects"] = len(events)
    row["validation"] = " ".join(c.get("validation", "legacy") for c in events)
    row["pending"] = len(inst.get("pending_effect_vcs", []))
    row["candidate_return"] = int(
        inst.get("return_count") == 1 and inst.get("final_memory") is not None
    )
    row["guarded_return_conflicts"] = int(
        any("guard_vc" in e for e in events)
        and any(
            v["kind"] == "return" and v["status"] == "INVALID"
            for v in left.get("vc_results", [])
        )
    )
    if row["pending"]:
        check(not row["complete"] and row["inline"] == "UNKNOWN", report["id"])
    row["frame"] = len(left.get("memory_search", {}).get("caller_frame", []))
    return row


def record_policy(policies, mode, branch, data, settings):
    """Pin the requested checks even when an execution ends before a VC."""
    policy = branch["vc_policy"]
    check(
        policy == data["vc_policy"]
        and policy["execution_strategy"] == mode
        and policy["backend"] == "auto",
        mode,
    )
    for limit in ("call_depth_limit", "loop_unroll_limit"):
        check(policy[limit] == settings[limit], limit)
    for case in data["results"]:
        for k in (
            "call_vc",
            "assertion_vc",
            "invariant_vc",
            "execution_strategy",
            "execution_semantics",
        ):
            if k in case:
                check(case[k] == policy[k], (mode, case["id"], k))
    # The declaration summary records observed calls, which can change with
    # a new executor. The table pins both bounds separately for each job.
    fixed = {
        k: v
        for k, v in policy.items()
        if k not in ("declaration_calls", "call_depth_limit", "loop_unroll_limit")
    }
    check(policies.setdefault(mode, fixed) == fixed, (mode, "mixed policies"))


def check_policies(before, after):
    check(
        before.keys() == set(MODES[:2]) and before == after, "changed execution policy"
    )
    for arm, policy in before.items():
        check(
            policy["execution_strategy"] == arm
            and policy["backend"] == "auto"
            and policy["call_vc"] is True
            and policy["invariant_vc"] is True
            and policy["assertion_vc"] is (arm == "modular"),
            (arm, "unexpected VC policy"),
        )


def captured_callbacks(meta):
    """Validate the two disjoint policies before choosing any report paths."""
    from tools.benchmark.callback_study import ARCHIVE

    captured = meta.get("callback_mains", False)
    check(meta.get("without_hints") is True and type(captured) is bool
          and meta.get("callback_fallback") is (not captured), "unexpected input policy")
    if captured:
        check(meta.get("callback_archive_sha256") == sha(ARCHIVE), "changed callback archive")
    else:
        check("callback_archive_sha256" not in meta, "ambiguous callback policy")
    return captured


def collect(folder, *, driver_pairing=False, policies=None, layouts_by_input=None):
    meta = read(folder / "run.json")
    binary = meta["binary_sha256"]
    integrated = captured_callbacks(meta)
    check(not integrated or not (folder / "fallback").exists(), "unexpected fallback directory")
    rows = {}
    for group in read(folder / "manifest.json"):
        suite, task = group["task"].split("/")
        check(suite in SUITES, task)
        points = unique(group["inputs"], lambda x: x["id"])
        is_c = all(p["capture"] == "ok" for p in points.values())
        if integrated:
            check(points and is_c and "paired" in group and "fallback" not in group
                  and all("fallback" not in p for p in points.values()), "incomplete C capture")
        else:
            check(all("callback_main" not in p for p in points.values()), "ambiguous C capture")
        work = (folder if is_c else folder / "fallback") / group["task"]
        run = group["paired" if is_c else "fallback"]
        if integrated:
            check(work.resolve().is_relative_to(folder.resolve())
                  and Path(run["job"]) == work / "job.json" and Path(run["report"]) == work / "report.json"
                  and group == read(work / "drivers.json"), "misplaced paired C job")
        job = read(work / "job.json")
        report = read(work / "report.json")
        prov = report["provenance"]
        check(
            prov["binary_sha256"] == binary
            and prov["job_sha256"] == run["job_sha256"] == sha(work / "job.json"),
            work,
        )
        original_source = sha(Path(job["source"]))
        if original_source != prov["source_sha256"]:
            check_prepared_source(job, report)
        layouts = []
        settings = job["qcp"]
        check(settings["execution"] == "both", work)
        cases = unique(report["results"], lambda x: x["id"])
        arms = {}
        for mode in ("inline", "modular"):
            if mode == "modular" and mode not in report["branches"]:
                check(
                    not is_c
                    and all(
                        c[mode]["status"] == "NOT_RUN"
                        and c[mode]["reason"] == "no_concrete_entry"
                        for c in cases.values()
                    ),
                    work,
                )
                arms[mode] = {}
                layouts.append("")
                continue
            branch = report["branches"][mode]
            check(not branch["itp"].get("model_calls"), work)
            data = read(Path(branch["report"]))
            check(data["provenance"]["binary_sha256"] == binary, work)
            if policies is not None:
                record_policy(policies, mode, branch, data, settings)
            layout = data.get("layout") or {}
            check(
                sha(Path(data["source"]))
                == prov["source_sha256"]
                == data["provenance"]["source_sha256"],
                work,
            )
            check(
                original_source
                == layout.get("original_source_sha256", prov["source_sha256"]),
                work,
            )
            layouts.append(layout.get("layout_sha256", ""))
            arms[mode] = unique(data["results"], lambda x: x["id"])
            if layouts_by_input is not None:
                for name, case in arms[mode].items():
                    raw = (case.get("vc") or {}).get("target_layout")
                    if raw:
                        layouts_by_input[(suite, task, name), mode] = (
                            digest(raw), layout.get("status")
                        )
        binds = unique(job["binds"], lambda x: x["id"])
        check(
            binds.keys() == points.keys() == cases.keys() == arms["inline"].keys(), work
        )
        for n, (name, point) in enumerate(points.items()):
            key = suite, task, name
            bind = binds[name]
            check(key not in rows and point["source_sha256"] == original_source, key)
            check(not bind.keys() - {"args", "id", "memory", "externals", "spec"}, key)
            if is_c:
                path = work / "inputs" / name
                if integrated:
                    check(path.resolve().is_relative_to(work.resolve())
                          and Path(point["driver"]) == path / "main.c"
                          and settings["memory_scope"] == "caller", "foreign C driver")
                check(sha(path / "main.c") == point["main_sha256"], key)
                check(sha(path / "entry.json") == point["entry_sha256"], key)
                check(
                    read(path / "entry.json")
                    == {k: bind[k] for k in ("args", "memory")},
                    key,
                )
            else:
                check(
                    suite == "qcp"
                    and point["capture"] == "refused"
                    and point["fallback"],
                    key,
                )
            check(cases[name]["replay"] == "CAPTURE", key)
            facts = {
                "suite": suite,
                "task": task,
                "input": name,
                "entry": "C" if is_c else "callback",
                "function": job["function"],
                "spec": job.get("spec"),
                "externals": len(bind.get("externals", {})),
                "source_sha256": point["source_sha256"],
                "inline_layout_sha256": layouts[0],
                "modular_layout_sha256": layouts[1],
                "main_sha256": point.get("main_sha256", ""),
                "entry_sha256": point.get("entry_sha256", ""),
                "bind_sha256": digest(bind),
                "runtime_sha256": prov["runtime_source_sha256"],
                "limits": "/".join(
                    str(settings[k])
                    for k in (
                        "loop_unroll_limit",
                        "call_depth_limit",
                        "timeout_seconds",
                    )
                ),
            }
            if driver_pairing:
                # Changing how the driver is captured may change arguments and
                # memory, never an external model or a spec selection.
                facts["environment_sha256"] = digest(
                    {k: x for k, x in bind.items() if k not in ("args", "memory")}
                )
            right = arms["modular"].get(
                name, {"status": "NOT_RUN", "reason": "no_concrete_entry"}
            )
            values = measurements(cases[name], arms["inline"][name], right)
            # A job with several calls contributes its duration once.
            values["job_seconds"] = (
                report["summary"]["duration_seconds"] if n == 0 else ""
            )
            rows[key] = facts, values
    return meta, rows


def restore_native_layouts(old, before, receipts):
    """Recompute the prior arm's published ABI from the original native VC."""
    for record in receipts:
        key = record["suite"], record["task"], record["input"]
        mode = record["mode"]
        check(key in old and mode in MODES[:2], (key, mode, "missing native arm"))
        field = mode + "_layout_sha256"
        facts, outcome = old[key]
        raw, status = before.get((key, mode), (None, None))
        check(
            not facts[field] and status == "not_required"
            and outcome[mode] == "PASS"
            and outcome[mode + "_reason"] == "qcp_full_auto_passed"
            and raw and raw == record["before_target_layout_sha256"]
            == record["after_target_layout_sha256"],
            (key, mode, "unconfirmed prior native layout"),
        )
        facts[field] = raw


def native_layout_receipts(old, new, before, after):
    """A native pass can skip the replay that normally records the ABI digest."""
    receipts = []
    for key in sorted(old.keys() & new.keys()):
        facts, _ = old[key]
        current, outcome = new[key]
        for mode in MODES[:2]:
            field = mode + "_layout_sha256"
            if not facts[field] or current[field]:
                continue
            previous, _ = before.get((key, mode), (None, None))
            actual, status = after.get((key, mode), (None, None))
            check(
                status == "not_required"
                and outcome[mode] == "PASS"
                and outcome[mode + "_reason"] == "qcp_full_auto_passed"
                and actual == previous == facts[field],
                (key, mode, "unconfirmed native target layout"),
            )
            current[field] = actual
            receipts.append({
                "suite": key[0], "task": key[1], "input": key[2], "mode": mode,
                "before_target_layout_sha256": previous, "after_target_layout_sha256": actual,
            })
    return receipts


def historical():
    rows = {}
    for suite, directory in SUITES.items():
        with (ROOT / directory / "main-study.csv").open() as f:
            for r in csv.DictReader(f):
                key = suite, r["task"], r["input"]
                check(key not in rows, key)
                rows[key] = r
    return rows


def join(old, new, cohort, *, driver_pairing=False):
    check(old.keys() == new.keys() == cohort.keys(), "incomplete study")
    for key in sorted(old):
        facts, a = old[key]
        after, b = new[key]
        if driver_pairing:
            old_hashes = {k: facts[k] for k in ("entry_sha256", "bind_sha256")}
            recaptured = facts["entry_sha256"] != after["entry_sha256"]
            if recaptured:
                check(
                    facts["entry"] == "C"
                    and facts["main_sha256"]
                    and facts["bind_sha256"] != after["bind_sha256"]
                    and facts["environment_sha256"],
                    key,
                )
            else:
                check(facts["bind_sha256"] == after["bind_sha256"], key)
            # A previously blocked arm can now reach layout-dependent proof
            # generation. Preserve missing receipts and reject changed layouts.
            for arm in MODES[:2]:
                field = arm + "_layout_sha256"
                if field in facts:
                    old_hashes[field] = facts[field]
                    if facts[field] != after[field]:
                        check(
                            not facts[field] and after[field] and a[arm] == "UNKNOWN",
                            key,
                        )
            check(facts == {**after, **old_hashes}, key)
            facts = dict(
                after,
                recaptured=int(recaptured),
                **{"before_" + k: v for k, v in old_hashes.items()},
            )
        else:
            check(facts == after, key)
        h = cohort[key]
        check(h["main_sha256"] == facts["main_sha256"], key)
        row = dict(
            facts,
            external_cohort=int(
                h["unassisted_reason"] == "inline_symbolic_external_call"
            ),
        )
        for prefix, run in (("before_", a), ("after_", b)):
            row.update({prefix + k: v for k, v in run.items()})
        row["same_outcome"] = (
            a["outcome_sha256"] == b["outcome_sha256"]
            if a["complete"] and b["complete"]
            else ""
        )
        yield row


def counts(seq):
    return dict(sorted(Counter(seq).items()))


def summary(rows, *, whole_jobs=True):
    out = {
        "inputs": len(rows),
        "tasks": len({r["task"] for r in rows}),
        "same_outcome": counts(
            str(r["same_outcome"]) for r in rows if r["same_outcome"] != ""
        ),
    }
    for label in ("before", "after"):
        p = label + "_"
        stats = {m: counts(r[p + m] for r in rows) for m in MODES}
        for m in MODES:
            reason = p + ("reason" if m == "paired" else m + "_reason")
            stats[m + "_unknowns"] = counts(
                r[reason] for r in rows if r[p + m] == "UNKNOWN"
            )
        stats.update(
            complete=sum(r[p + "complete"] for r in rows),
            external_inputs=sum(bool(r[p + "effects"]) for r in rows),
            external_events=counts(
                event for r in rows for event in r[p + "validation"].split()
            ),
            pending_inputs=sum(bool(r[p + "pending"]) for r in rows),
            candidate_returns=sum(r[p + "candidate_return"] for r in rows),
            guarded_return_conflicts=sum(
                r[p + "guarded_return_conflicts"] for r in rows
            ),
            framed_inputs=sum(bool(r[p + "frame"]) for r in rows),
            kernel_vcs=sum(r[p + m + "_kernel_vcs"] for r in rows for m in MODES[:2]),
            fully_decided_tasks=sum(
                all(
                    r[p + "paired"] in ("PASS", "FAIL")
                    for r in rows
                    if r["task"] == task
                )
                for task in {x["task"] for x in rows}
            ),
        )
        if whole_jobs:
            stats["job_seconds"] = round(
                sum(r[p + "job_seconds"] or 0 for r in rows), 6
            )
        out[label] = stats
    out["transitions"] = {
        m: counts(r["before_" + m] + "/" + r["after_" + m] for r in rows) for m in MODES
    }
    return out


def rows_at(path):
    with path.open() as table:
        for row in csv.DictReader(table):
            row["external_cohort"] = int(row["external_cohort"])
            for prefix in ("before_", "after_"):
                for suffix in (
                    "complete",
                    "effects",
                    "pending",
                    "frame",
                    "candidate_return",
                    "guarded_return_conflicts",
                    "inline_kernel_vcs",
                    "modular_kernel_vcs",
                ):
                    row[prefix + suffix] = int(row[prefix + suffix])
                row[prefix + "job_seconds"] = float(row[prefix + "job_seconds"] or 0)
                if row[prefix + "pending"]:
                    check(
                        not row[prefix + "complete"]
                        and row[prefix + "inline"] == "UNKNOWN",
                        row["task"],
                    )
                if row[prefix + "paired"] == "PASS":
                    check(
                        row[prefix + "inline"] == row[prefix + "modular"] == "PASS"
                        and row[prefix + "same_entry"] == "True"
                        and row[prefix + "complete"],
                        row["task"],
                    )
            same = ""
            if row["before_complete"] and row["after_complete"]:
                same = str(row["before_outcome_sha256"] == row["after_outcome_sha256"])
            check(same == row["same_outcome"], "outcome hash")
            yield row


def timing(path):
    if not path:
        return None
    pairs = re.findall(
        r"^(real|user|sys)\s+([0-9.]+)\s*$", path.read_text(), flags=re.MULTILINE
    )
    check(len(pairs) == 3 and len(dict(pairs)) == 3, path)
    return {k: float(v) for k, v in pairs}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for k in ("before", "after"):
        parser.add_argument("--" + k, type=Path, required=True)
        parser.add_argument("--" + k + "-time", type=Path)
    parser.add_argument("--out", type=Path, default=ROOT)
    parser.add_argument(
        "--driver-pairing",
        action="store_true",
        help="Compare the same C mains across capture versions and stratify changed entries",
    )
    parser.add_argument(
        "--series",
        choices=tuple(PREVIOUS),
        help="Name of the paired study to export (implies --driver-pairing)",
    )
    args = parser.parse_args()
    if args.series:
        args.driver_pairing = True
    policies = {"before": {}, "after": {}} if PREVIOUS.get(args.series) in REVERSE_SERIES else {}
    before, after = {}, {}
    a, old = collect(
        args.before, driver_pairing=args.driver_pairing,
        policies=policies.get("before"), layouts_by_input=before,
    )
    b, new = collect(
        args.after, driver_pairing=args.driver_pairing,
        policies=policies.get("after"), layouts_by_input=after,
    )
    check(
        sorted(a["manifests"].values()) == sorted(b["manifests"].values()), "manifests"
    )
    previous = PREVIOUS.get(args.series)
    if previous in REVERSE_SERIES:
        prior = read(ROOT / "paper/evidence" / (previous + ".json"))
        check(prior["binary_sha256"][1] == a["binary_sha256"], "baseline binary")
        restore_native_layouts(old, before, prior.get("native_layouts", ()))
    receipts = native_layout_receipts(old, new, before, after) if args.driver_pairing else []
    rows = list(join(old, new, historical(), driver_pairing=args.driver_pairing))
    basename = args.series or ("observations" if args.driver_pairing else "effects")
    report = {
        "binary_sha256": [x["binary_sha256"] for x in (a, b)],
        "timing": [timing(args.before_time), timing(args.after_time)],
    }
    if receipts:
        report["native_layouts"] = receipts
    if policies:
        check_policies(**policies)
        check(not any(r["recaptured"] for r in rows), "changed driver capture")
        report["policies"] = policies
    for suite, directory in SUITES.items():
        subset = [r for r in rows if r["suite"] == suite]
        path = args.out / directory / (basename + ".csv")
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
            writer.writeheader()
            writer.writerows(subset)
        report[suite] = summary(subset)
        report[suite]["csv_sha256"] = sha(path)
        if args.driver_pairing:
            for flag, field in enumerate(("unchanged_capture", "changed_capture")):
                report[suite][field] = summary(
                    [r for r in subset if r["recaptured"] == flag], whole_jobs=False
                )
        if suite == "qcp":
            for kind in ("C", "callback"):
                report[kind] = summary([r for r in subset if r["entry"] == kind])
    report["external_cohort"] = summary(
        [r for r in rows if r["external_cohort"]], whole_jobs=False
    )
    if args.series == "instantiation" or args.series in REVERSE_SERIES:
        from tools.benchmark.vc_transitions import export

        report["open_vcs"] = export(
            args.before, args.after, args.out / "paper/evidence" / f"{basename}-vcs.csv"
        )
        if args.series in REVERSE_SERIES:
            report["reverse_vcs"] = export(
                args.after,
                args.before,
                args.out / "paper/evidence" / f"{basename}-reverse.csv",
            )
    path = (
        args.out
        / "paper/evidence"
        / (basename + ".json" if args.driver_pairing else "effect-study.json")
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
