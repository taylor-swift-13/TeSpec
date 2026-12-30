"""Join fresh CN and QCP runs by checked C calls, preserving stage failures."""

import argparse
import csv
import json
import re
import sys
from collections import Counter, defaultdict
from functools import cache
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from spectest.execution_pair import _verdict
from tools.benchmark import effects_main as calls
from tools.benchmark import formaleval_main as fe
from tools.benchmark import formaleval_runtime as runtime
from tools.benchmark import fulminate_replay as cn
from tools.benchmark.formaleval_sources import _definitions
from tools.qcp_regression import sha

DECIDED = {"PASS", "FAIL"}
MODES = ("inline", "modular", "paired")


def check(condition, what):
    if not condition:
        raise ValueError(f"comparison mismatch at {what}")


def read(path):
    return json.loads(path.read_bytes())


def unique(rows, key):
    by_key = {}
    for row in rows:
        k = key(row)
        check(k not in by_key, f"duplicate {k}")
        by_key[k] = row
    return by_key


def cn_outcome(report):
    """The historical CN wrapper calls build failures UNKNOWN. Expose the stage."""
    value = report["status"]
    if value in DECIDED:
        check(report["stage"] == "execute", report)
        return value
    check(value in {"UNKNOWN", "RUNTIME_FAILURE"}, report)
    check(report["reason"] not in DECIDED | {"UNKNOWN", ""}, report)
    return report["reason"]


def stages(rows):
    timings = defaultdict(float)
    for row in rows:
        for stage in row["stages"]:
            timings[stage["stage"]] += stage["seconds"]
    return {k: round(v, 6) for k, v in sorted(timings.items())}


def launched_workload(rows, jobs):
    """Only compare entire jobs. A joint QCP duration cannot be split by call."""
    eligible = defaultdict(list)
    for row in rows:
        key = row["task"], row["id"]
        if row["same_code"] and jobs[key]["stage"] == "execute":
            check(cn_outcome(jobs[key]) == row["cn"], key)
            eligible[key[0]].append(key)
    sizes = Counter(row["task"] for row in rows)
    keys = sorted(
        key for task, group in eligible.items() if len(group) == sizes[task] for key in group
    )
    return [
        {"task": t, "id": i, "stage_seconds": stages([jobs[t, i]])}
        for t, i in keys
    ]


def check_prepared_source(job, report):
    """Recreate relocated includes and layout-specific module imports."""
    from tempfile import TemporaryDirectory

    from spectest.layout_job import stage_frontend

    entry = Path(report["branches"]["inline"]["report"]).parents[1] / "entry.json"
    root = entry.parent / "layout"
    receipt = read(root / "layout-job.json")
    original = read(entry)
    prepared = read(root / "job.json")
    check(receipt["original_job_sha256"] == sha(entry), entry)
    check(all(original[k] == job[k] for k in ("source", "function", "binds")), entry)
    origin = Path(job["source"])
    active = Path(prepared["source"])
    check(sha(active) == report["provenance"]["source_sha256"], active)
    for arm in report["branches"].values():
        data = read(Path(arm["report"]))
        check(
            data["source"] == str(active)
            and data["layout"]["original_source_sha256"] == sha(origin),
            active,
        )
    names = {m["module"]: m["active_module"] for m in receipt["libraries"]}
    frontend = root / "frontend"
    roots = tuple(Path(x) for x in job["qcp"]["include_dirs"])
    with TemporaryDirectory() as folder:
        tmp = Path(folder)
        fresh = stage_frontend(origin, roots, tmp, names)
        check(fresh.relative_to(tmp) == active.relative_to(frontend), active)
        for file in tmp.glob("*/*"):
            target = frontend / file.relative_to(tmp)
            check(
                file.read_bytes().replace(bytes(tmp), bytes(frontend))
                == target.read_bytes(),
                target,
            )


def qcp_data(root, expected_binary):
    """Read each fresh main_study report once. Require capture without sidecar hints."""
    rows = []
    seconds = 0.0
    scopes = set()
    effects, validation = Counter(), Counter()
    for drivers in sorted(root.glob("*/drivers.json")):
        trial = read(drivers)
        work = drivers.parent
        paired = trial.get("paired")
        captured = {x["id"] for x in trial["inputs"] if x["capture"] == "ok"}
        results = {}
        binds = {}
        if paired:
            job = read(work / "job.json")
            check(job["qcp"]["execution"] == "both", work)
            scopes.add(job["qcp"].get("memory_scope", "owned"))
            binds = unique(job["binds"], lambda x: x["id"])
            check(set(binds) == captured, work)
            if "error" not in paired:
                report = read(work / "report.json")
                prov = report["provenance"]
                check(prov["binary_sha256"] == expected_binary, work)
                check(
                    prov["job_sha256"]
                    == paired["job_sha256"]
                    == sha(work / "job.json"),
                    work,
                )
                if prov["source_sha256"] != sha(Path(job["source"])):
                    check_prepared_source(job, report)
                arms = {}
                for mode in ("inline", "modular"):
                    branch = report["branches"][mode]
                    check(not branch["itp"].get("model_calls"), work)
                    raw = read(Path(branch["report"]))
                    check(raw["provenance"]["binary_sha256"] == expected_binary, work)
                    arms[mode] = unique(raw["results"], lambda x: x["id"])
                results = unique(report["results"], lambda x: x["id"])
                check(set(results) == captured, work)
                seconds += report["summary"]["duration_seconds"]
        else:
            check(not captured, work)
        for point in trial["inputs"]:
            key = point["id"]
            folder = work / "inputs" / key
            check(sha(folder / "main.c") == point["main_sha256"], folder)
            if key in captured:
                initial = read(folder / "entry.json")
                check(sha(folder / "entry.json") == point["entry_sha256"], folder)
                check(
                    binds[key]
                    == {
                        "id": key,
                        "args": initial["args"],
                        "memory": initial["memory"],
                    },
                    folder,
                )
                check(point["source_sha256"] == sha(Path(job["source"])), folder)
            record = {
                "task": work.name,
                "id": key,
                "main_sha256": point["main_sha256"],
                "entry_sha256": point.get("entry_sha256", ""),
                "body_sha256": point.get("body_sha256"),
                "source_sha256": point["source_sha256"],
                "source": job["source"] if key in captured else None,
            }
            if key not in results:
                status = "job_error" if key in captured else "capture_failed"
                record.update({mode: status for mode in MODES})
            else:
                r = results[key]
                check(r["replay"] == "CAPTURE", folder)
                # Replay may discharge pending obligations and mark an instance
                # complete. Read both Auto reports before that transformation.
                left = arms["inline"][key]
                right = arms["modular"].get(
                    key, {"status": "NOT_RUN", "reason": "no_concrete_entry"}
                )
                instance = left.get("instance") or {}
                calls_observed = instance.get("external_calls", [])
                record["effects"] = len(calls_observed)
                record["pending_effect_vcs"] = bool(instance.get("pending_effect_vcs"))
                if calls_observed:
                    effects["inputs"] += 1
                    effects["complete_inputs"] += int(bool(instance.get("complete")))
                for call in calls_observed:
                    validation[call.get("validation", "not_recorded")] += 1
                    effects["calls"] += 1
                    for field in ("consumed", "returned", "created"):
                        if field in call:
                            effects[field] += call[field]
                pair, _ = _verdict(left, right, r["same_entry"], instance, r["replay"])
                record.update(
                    paired=pair,
                    complete=bool(instance.get("complete")),
                    same_entry=r["same_entry"],
                )
                for mode, arm in (("inline", left), ("modular", right)):
                    check(
                        arm["status"] == r[mode].get("auto_status", "NOT_RUN"), folder
                    )
                    record[mode] = arm["status"]
                    record[mode + "_reason"] = arm["reason"]
            rows.append(record)
    check(
        len(scopes) <= 1 and scopes <= {"owned", "caller"}, "inconsistent memory scopes"
    )
    return rows, {
        "memory_scope": next(iter(scopes), None),
        "binary_sha256": expected_binary,
        "inputs": len(rows),
        "paired_job_seconds": round(seconds, 6),
        "external_effects": dict(effects, by_validation=validation),
    }


def with_results(row, measured):
    common = None
    for name, report in measured.items():
        fingerprint = (report["main_sha256"], report["entry_sha256"])
        if common is not None:
            check(fingerprint == common, row)
        common = fingerprint
        row["main_sha256"], row["entry_sha256"] = fingerprint
        for key in (
            *MODES,
            "inline_reason",
            "modular_reason",
            "complete",
            "same_entry",
            "effects",
            "pending_effect_vcs",
        ):
            row[name + "_" + key] = report.get(key, "")


def diagnostic(table, key):
    """Pre-existing diagnostic protocol, independent of success or the expected answer."""
    variant = "ghost_native" if (*key, "ghost_native") in table else "cn"
    if table[(*key, variant)]["reason"] == "compile_failed":
        variant = "ghost_repaired" if variant == "ghost_native" else "repaired"
    return table[(*key, variant)]


def formaleval(base, root, receipt, builds):
    evidence = runtime.collect(base, root, receipt=receipt)
    native = unique(
        (r for r in evidence if r["variant"] == "cn"), lambda r: (r["task"], r["id"])
    )
    table = unique(evidence, lambda r: (r["task"], r["id"], r["variant"]))
    variants = {}
    for variant in runtime.ARMS:
        xs = [r for r in evidence if r["variant"] == variant]
        variants[variant] = {
            "inputs": len(xs),
            "outcomes": Counter(map(cn_outcome, xs)),
            "completed_and_detected": sum(
                r["status"] == "PASS" and r["negative_false"] for r in xs
            ),
        }
    reports, cost = {}, {}
    for name, run in builds.items():
        manifest = read(run / "run.json")
        check(manifest["without_hints"], run)
        rows, cost[name] = qcp_data(run / "fe", manifest["binary_sha256"])
        reports[name] = unique(rows, lambda r: (r["task"], r["id"]))
    output = []
    inventory = ROOT / "benchmark/formaleval/sources.jsonl"
    sources = fe.build_index(root)
    check(
        sources == list(map(json.loads, inventory.read_text().splitlines())), inventory
    )
    for row in sources:
        task = row["task"]
        target = row["qcp"]
        source = (root / target["path"]).read_text()
        prelude = fe.declarations(source, target)
        other = row["cn"]
        for p in fe.examples(root, row):
            key = (task, p["id"])
            args = json.dumps(p["args"], sort_keys=True, separators=(",", ":"))
            digest = sha256(args.encode()).hexdigest()
            call = prelude + "\n" + fe.driver(row, p)
            driver_sha = sha256(call.encode()).hexdigest()
            record = {
                "task": task,
                "id": p["id"],
                "basis": p["basis"],
                "input_sha256": digest,
                "main_sha256": driver_sha,
                "same_code": "",
                "cn": "no_cn",
                "cn_control": "",
                "cn_control_detected": "",
                "cn_report_sha256": "",
                "diagnostic": "",
                "diagnostic_variant": "",
                "diagnostic_control_detected": "",
            }
            if other:
                r = native.pop(key)
                check(
                    r["input_sha256"] == digest
                    and r["source_sha256"] == other["sha256"],
                    key,
                )
                check(other["same_signature"] and other["same_function"], key)
                control = {
                    "stage": r["negative_stage"],
                    "reason": r["negative_reason"],
                    "status": r["negative_status"],
                }
                chosen = diagnostic(table, key)
                check(
                    chosen["input_sha256"] == digest
                    and chosen["source_sha256"] == other["sha256"],
                    key,
                )
                record.update(
                    diagnostic=cn_outcome(chosen),
                    diagnostic_variant=chosen["variant"],
                    diagnostic_control_detected=chosen["negative_false"],
                    same_code=other["same_body"] and other["same_helpers"],
                    cn=cn_outcome(r),
                    cn_control=cn_outcome(control),
                    cn_control_detected=r["negative_false"],
                    cn_report_sha256=r["report_sha256"],
                )
            measured = {name: table.pop(key) for name, table in reports.items()}
            for obs in measured.values():
                check(
                    (obs["main_sha256"], obs["source_sha256"])
                    == (driver_sha, target["sha256"]),
                    key,
                )
            with_results(record, measured)
            output.append(record)
    check(not native and not any(reports.values()), "unexpected FormalEval inputs")
    cn_jobs = {
        (r["task"], r["id"]): read(
            base / "cn" / r["task"] / r["id"] / "original/report.json"
        )
        for r in output
        if r["cn"] != "no_cn"
    }
    cost["cn_stage_seconds"] = stages(cn_jobs.values())
    launches = launched_workload(output, cn_jobs)
    cost["matching_c_launches"] = launches
    launched = {r["task"] for r in launches}
    for name, run in builds.items():
        cost[name]["launched_job_seconds"] = round(sum(
            read(run / "fe" / task / "report.json")["summary"]["duration_seconds"]
            for task in sorted(launched)
        ), 6)
    for label, key in (("aligned", "cn"), ("same_code", "same_code")):
        tasks = {r["task"] for r in output if r["cn"] != "no_cn" and r[key]}
        if label == "same_code":
            cost["cn_same_code_stage_seconds"] = stages(
                job for (task, _), job in cn_jobs.items() if task in tasks
            )
        for name, run in builds.items():
            jobs = [run / "fe" / task / "report.json" for task in sorted(tasks)]
            cost[name][label + "_paired_job_seconds"] = round(
                sum(
                    read(p)["summary"]["duration_seconds"] for p in jobs if p.is_file()
                ),
                6,
            )
    return output, {
        "costs": cost,
        "cn_conditions": variants,
        "source_inventory_sha256": sha(inventory),
    }


@cache
def shape(path, function):
    """Match signatures and C tokens in the target and other local definitions."""
    target = None
    helpers = []
    for name, head, _, body, _, _ in _definitions((ROOT / path).read_text()):
        code = ([x[0] for x in head], body)
        if name == function:
            check(target is None, path)
            target = code
        elif name != "main":
            helpers.append(code)
    return (target, helpers) if target else None


def canonical_source(text):
    # The archived translations contain machine-specific strategy directories.
    # The executor rewrites those directories, preserving each strategy basename.
    return re.sub(
        r'(/\*@\s*include\s+strategies\s+")([^"\n]+)("\s*\*/)',
        lambda hit: hit[1] + Path(hit[2]).name + hit[3],
        text,
        flags=re.IGNORECASE,
    )


def audit_drivers(reports, native_index):
    for (src, target), points in calls.groups(native_index):
        qcp = (ROOT / src).read_text()
        for uid, (info, meta, body) in points.items():
            defs = calls.records(calls.expand(src, tuple(info["include_dirs"])))
            source = calls.expand(meta["cn_source"], tuple(meta["include_dirs"]))
            main = calls.driver(source, target, meta["cn_function"], body, qcp, defs)
            for table in reports.values():
                observed = table[uid]
                check(observed["main_sha256"] == sha256(main.encode()).hexdigest(), uid)
                if observed["source"]:
                    check(
                        canonical_source(Path(observed["source"]).read_text())
                        == canonical_source(qcp),
                        uid,
                    )


def legacy(base, builds):
    raw = cn.audit(base / "original")
    adapted = cn.audit(base / "compat", compat=True)
    tools = read(base / "original" / "toolchain.json")
    check(
        tools["receipt_sha256"]
        == read(base / "compat" / "toolchain.json")["receipt_sha256"],
        base,
    )
    costs = {"cn_stage_seconds": stages(raw), "adapted_stage_seconds": stages(adapted)}
    reports = {}
    scopes = set()
    for name, root in builds.items():
        summary = read(root / "summary.json")
        scopes.add(summary["native_inputs_sha256"])
        data, costs[name] = qcp_data(root / "runs", summary["binary_sha256"])
        check(costs[name]["memory_scope"] == summary.get("memory_scope", "owned"), root)
        check(sum(len(r["inputs"]) for r in summary["trials"]) == len(data), root)
        reports[name] = unique(data, lambda r: r["id"].removeprefix("entry_"))
    check(len(scopes) <= 1, "mismatched legacy selection")
    selection = next(iter(scopes), None)
    if selection:
        check(
            selection == sha(base / "original" / "results.jsonl"),
            "stale native input index",
        )
    if reports:
        audit_drivers(
            reports, base / "original" / "results.jsonl" if selection else None
        )
    with (ROOT / "benchmark/cn-qcp/pairs.csv").open(newline="") as f:
        pairs = unique(csv.DictReader(f), lambda r: r["pair_id"])
    with (ROOT / "benchmark/cn-qcp/cases.csv").open(newline="") as f:
        cases = list(csv.DictReader(f))
    output = []
    keys = set()
    for case, first, second in zip(cases, raw, adapted, strict=True):
        pair = pairs[case["pair_id"]]
        check(
            all(
                case[k] == first[k] == second[k]
                for k in ("pair_id", "case_id", "input_sha256", "scope")
            ),
            case,
        )
        check(
            first["harness_sha256"]
            == second["compatibility"]["original_harness_sha256"],
            case,
        )
        row = {
            k: case[k]
            for k in (
                "group",
                "pair_id",
                "case_id",
                "scope",
                "cn_function",
                "qcp_function",
                "qcp_input_id",
            )
        }
        row.update(
            origin=pair["cn_origin_kind"],
            body_sha256=first["body_sha256"],
            same_code="",
            cn=cn_outcome(first),
            cn_reason=first["reason"],
            adapted=cn_outcome(second),
            adapted_reason=second["reason"],
        )
        if case["scope"] == "source_reviewed":
            uid = case["qcp_input_id"]
            left = shape(pair["cn_source"], case["cn_function"])
            right = shape(pair["qcp_source"], case["qcp_function"])
            row["same_code"] = bool(left and left == right)
            if selection and not calls.native_call(first):
                output.append(row)
                continue
            keys.add(uid)
            measured = {name: table[uid] for name, table in reports.items()}
            for obs in measured.values():
                check(obs["body_sha256"] == row["body_sha256"], uid)
                name = (
                    sha256(pair["qcp_source"].encode()).hexdigest()[:16]
                    + "_"
                    + case["qcp_function"]
                )
                check(obs["task"] == name, uid)
            with_results(row, measured)
        output.append(row)
    check(all(set(xs) == keys for xs in reports.values()), "extra QCP inputs")
    return output, {
        "costs": costs,
        "qcp_keys": len(keys),
        "native_inputs_sha256": selection,
        "toolchain": {
            k: v for k, v in tools.items() if k.endswith(("_sha256", "_commit"))
        },
    }


def summary(rows, names, *, legacy=False):
    if legacy:
        eligible = [r for r in rows if r["scope"] == "source_reviewed"]
    else:
        eligible = [r for r in rows if r["cn"] != "no_cn"]
    same = [r for r in eligible if r["same_code"]]
    started = DECIDED | {"abnormal_exit", "signal", "execute_timeout"}
    sets = {
        "all": rows,
        "aligned_cn_started": [r for r in eligible if r["cn"] in started],
        "aligned": eligible,
        "same_code": same,
        "same_code_cn_started": [r for r in same if r["cn"] in started],
        "same_code_cn_decided": [r for r in same if r["cn"] in DECIDED],
    }
    if legacy:
        sets["original_same_code"] = [r for r in same if r["origin"] == "original_cn"]
    else:
        sets["qcp_only"] = [r for r in rows if r["cn"] == "no_cn"]

    def task(r):
        return (r["group"], r["cn_function"]) if legacy else r["task"]

    def complete_targets(xs, key):
        return len(
            {task(r) for r in xs} - {task(r) for r in xs if r[key] not in DECIDED}
        )

    result = {}
    for label, subset in sets.items():
        info = {
            "inputs": len(subset),
            "targets": len({task(r) for r in subset}),
            "cn": Counter(r["cn"] for r in subset),
            "cn_decided_targets": len({task(r) for r in subset if r["cn"] in DECIDED}),
            "cn_fully_decided_targets": complete_targets(subset, "cn"),
        }
        if not legacy:
            diagnostics = [r for r in subset if r.get("diagnostic")]
            info["diagnostic"] = Counter(r["diagnostic"] for r in diagnostics)
            info["diagnostic_completed_and_detected"] = sum(
                r["diagnostic"] == "PASS" and r["diagnostic_control_detected"]
                for r in diagnostics
            )
        if legacy:
            info["groups"] = len({r["group"] for r in subset})
            info["adapted"] = Counter(r["adapted"] for r in subset)
            if label == "all":
                result[label] = info
                continue
        if legacy and names:
            subset = [r for r in subset if "entry_sha256" in r]
            info["qcp_rows"] = len(subset)
        for name in names:
            measured = {"complete": sum(r[name + "_complete"] is True for r in subset)}
            for mode in MODES:
                key = name + "_" + mode
                joint = [r for r in subset if r[key] in DECIDED and r["cn"] in DECIDED]
                measured[mode] = {
                    "outcomes": Counter(r[key] for r in subset),
                    "fully_decided_targets": complete_targets(subset, key),
                    "both_decided": len(joint),
                    "joint": Counter(r["cn"] + "/" + r[key] for r in joint),
                    "disagreements": sum(r[key] != r["cn"] for r in joint),
                }
            info[name] = measured
        if "control" in names and "latest" in names:
            info["transitions"] = {
                m: Counter(r["control_" + m] + "->" + r["latest_" + m] for r in subset)
                for m in MODES
            }
        if "ablation" in names and "latest" in names:
            info["ablation_to_latest"] = {
                m: Counter(r["ablation_" + m] + "->" + r["latest_" + m] for r in subset)
                for m in MODES
            }
        result[label] = info
    return result


def save(out, name, rows, metadata, builds):
    out.mkdir(parents=True, exist_ok=True)
    fields = list(dict.fromkeys(k for r in rows for k in r))
    with (out / (name + ".csv")).open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    metadata["strata"] = summary(rows, builds, legacy=name == "legacy")
    (out / (name + ".json")).write_text(
        json.dumps(metadata, sort_keys=True, indent=2) + "\n"
    )


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("work", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--root", type=Path, required=True)
    ap.add_argument("--receipt", type=Path, required=True)
    for name in (
        "control",
        "latest",
        "legacy-control",
        "legacy-ablation",
        "legacy-latest",
    ):
        ap.add_argument("--" + name, type=Path)
    args = ap.parse_args()

    def builds(before, after):
        return {
            k: v.resolve() for k, v in (("control", before), ("latest", after)) if v
        }

    fe_builds = builds(args.control, args.latest)
    old_builds = builds(args.legacy_control, args.legacy_latest)
    if args.legacy_ablation:
        old_builds["ablation"] = args.legacy_ablation.resolve()
    rows, meta = formaleval(
        args.work / "fe", args.root.resolve(), args.receipt, fe_builds
    )
    paired, details = legacy(args.work / "primary", old_builds)
    check(details["toolchain"]["receipt_sha256"] == sha(args.receipt), "CN toolchain")
    save(args.out, "formaleval", rows, meta, fe_builds)
    save(args.out, "legacy", paired, details, old_builds)


if __name__ == "__main__":
    main()
