"""Replay observations, import dual-mode batches and audit the paired study."""

import argparse
import hashlib
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.benchmark import audit_runtime, finite_regression
from tools.benchmark.comparison import (
    FE,
    OUT,
    check,
    control_checks,
    digest,
    export,
    read,
    unique,
)
from tools.benchmark.finite_study import execution_records, jsonl, load, sha

ARCHIVE = FE / "guided"
REG = finite_regression.ACTIVE / "guided"
MODES = finite_regression.MODES
STAMPS = tuple(
    prefix + k
    for prefix in ("", "negative_")
    for k in ("binary_sha256", "report_sha256")
)


def traces(batch, *, run):
    """Only complete original inline observations, independent of their verdict."""
    from spectest.instance import execution_bind
    from tools.contract_regression import check as query

    for path in sorted((batch / "qcp").glob("*/inline/out/report.json")):
        task = path.parents[2].name
        report = load(path)
        job = load(path.parents[1] / "job.json")
        inputs = [
            execution_bind(r)
            for r in report["results"]
            if (r.get("instance") or {}).get("complete")
        ]
        if not inputs:
            continue
        q = {k: job["qcp"][k] for k in ("binary", "include_dirs", "qcip_root")}
        request = dict(job, binds=inputs, qcp=q, query="contract")
        out = batch / "observations" / task
        if run:
            query(request, out)
        file = out / "report.json"
        proof = load(file)
        check(
            load(out / "job.json") == request
            and proof["executor_sha256"] == report["provenance"]["binary_sha256"]
            and proof["source_sha256"] == report["provenance"]["source_sha256"],
            file,
        )
        for b, r in zip(inputs, proof["results"], strict=True):
            check(
                r["execution"] == "NOT_RUN" and b == r["bind"] and b["id"] == r["id"],
                file,
            )
            yield {
                "task": task,
                "id": r["id"],
                "observation": digest(b),
                "source_report": sha(path),
                "report": sha(file),
                "status": r["status"],
                "reason": r["reason"],
            }


def cn_archive(path):
    # Build paths and logs change. All tool, input, stage and verdict fields must agree.
    fresh = read(path)
    keys = ("task", "id", "variant")
    old = unique(read(FE / "runtime/runtime.jsonl"), *keys)
    check(old.keys() == unique(fresh, *keys).keys(), "CN roster")
    for r in fresh:
        key = tuple(r[k] for k in keys)
        check(r == {**old[key], **{k: r[k] for k in STAMPS}}, key)
        yield {k: r[k] for k in (*keys, *STAMPS)}


def collect(batch, binary, source, cn, dest=ARCHIVE):
    from tools.benchmark.formaleval_results import collect_mode

    dest.mkdir(exist_ok=True)
    for m in MODES:
        records, build, runtime = execution_records(
            batch, binary, source, m, observations=True
        )
        (dest / (m + ".jsonl")).write_text(jsonl(records))
    meta = {
        k: build[k]
        for k in ("sac_revision", "smt_revision", "binary_sha256", "build_type")
    }
    meta["runtime_source_sha256"] = next(iter(runtime))
    meta["cn_batch_sha256"] = sha(cn)
    (dest / "engine.json").write_text(json.dumps(meta, indent=2) + "\n")
    entries = []
    for row in load(batch / "qcp/index.json"):
        folder = batch / "qcp" / row["task"]
        points = load(folder / "plan.json")["points"]
        checks = collect_mode(
            folder,
            "entry",
            row["qcp"]["sha256"],
            build["binary_sha256"],
            points,
            runtime,
        )
        entries.extend(dict(task=row["task"], id=k, **r) for k, r in checks.items())
    (dest / "entry.jsonl").write_text(jsonl(entries))
    (dest / "observations.jsonl").write_text(jsonl(traces(batch, run=False)))
    (dest / "cn.csv").write_text(export(list(cn_archive(cn))))
    return meta


def cn_records(dest):
    keys = ("task", "id", "variant")
    old = unique(read(FE / "runtime/runtime.jsonl"), *keys)
    stamps = read(dest / "cn.csv")
    check(unique(stamps, *keys).keys() == old.keys(), "CN coverage")
    arms = defaultdict(dict)
    rows = []
    for r in stamps:
        key = tuple(r[k] for k in keys)
        row = old[key] | {k: r[k] or None for k in STAMPS}
        arms[key[:2]][key[2]] = row
        rows.append(row)
    encoded = "".join(
        json.dumps(r, sort_keys=True, separators=(",", ":")) + "\n" for r in rows
    )
    engine = load(dest / "engine.json")
    check(
        hashlib.sha256(encoded.encode()).hexdigest() == engine["cn_batch_sha256"],
        "CN batch hash",
    )
    build = load(FE / "runtime/toolchain.json")
    check(audit_runtime.summarize(rows, build) == audit_runtime.audit(), "CN rerun")
    return arms


def check_rejections(dest):
    """Check receipts for rejected observations recorded before an executor fix."""
    sources = unique(read(FE / "sources.jsonl"), "task")
    for row in read(dest / "rejected.jsonl"):
        task, point = row["task"], row["id"]
        check(
            row["status"] == "FAIL"
            and row["reason"] == "rejecting_entry_binding"
            and row["source_sha256"] == sources[task,]["qcp"]["sha256"]
            and row["replay_executor"] != row["executor_sha256"]
            and row["bind"]["id"] == point
            and row["bind"]["check"] == "execution"
            and digest(row["bind"]) == row["observation"]
            and sha(dest / row["proof"]["proof"]) == row["proof"]["proof_sha256"],
            (task, point),
        )


def audit(dest=ARCHIVE, *, composition=False):
    statuses = {"PASS", "FAIL", "UNKNOWN", "UNSUPPORTED_BIND"}
    if composition:
        statuses.add("INVALID")

    def index(path):
        return unique(read(path), "task", "id")

    runs = {m: index(dest / (m + ".jsonl")) for m in MODES}
    old = index(FE / "finite/comparison.csv")
    matched = index(OUT / "transfer.csv")
    entries = index(dest / "entry.jsonl")
    previous_entries = unique(
        [r for r in read(FE / "outputs/queries.jsonl") if r["side"] == "require"],
        "task",
        "id",
    )
    observed = index(dest / "observations.jsonl")
    arms = cn_records(dest)
    types = {
        r["name"]: r["type"]
        for r in read(FE / "intent/queries.jsonl")
        if r["suite"] == "formal"
    }
    for group in [matched, entries, *runs.values()]:
        check(old.keys() == group.keys(), "FormalEval coverage")
    check(
        observed.keys()
        == {k for k, r in runs["inline"].items() if r["original"].get("complete")},
        "visible transitions",
    )
    rows = []
    for source in read(FE / "results.jsonl"):
        point = source["point"]
        k = source["task"], point["id"]
        x, b = matched[k], old[k]
        same = b["same"] == "True"
        ptr = "*" in types[k[0]]
        entry = entries[k]["status"]
        prior_entry = "UNSUPPORTED_BIND"
        if "bind" in point:
            baseline = previous_entries[k]
            check(
                baseline["binding"] == digest(point["bind"] | {"law": {"entry": True}}),
                k,
            )
            prior_entry = baseline["first"]
        reason = b["after_reason"]
        focus = ""
        if same:
            if reason == "concrete_entry_unavailable" and prior_entry == "PASS":
                focus = "entry"
            elif reason == "unresolved_call_permission":
                focus = "call"
            elif reason == "residual_vc_requires_proof" and ptr:
                focus = "pointer"
        row = {
            "task": k[0],
            "id": k[1],
            "same": same,
            "paired": k in arms,
            "pointer": ptr,
            "entry": entry,
            "previous_entry": prior_entry,
            "focus": focus,
            "previous_reason": reason,
            "previous_inline": b["inline"],
            "previous_modular": b["after"],
            "inline_old": x["inline_detect"] == "True",
            "modular_old": b["detected"] == "True",
            "observation": observed.get(k, {}).get("status", ""),
        }
        check(same == (x["same"] == "True") and bool(x["cn"]) == (k in arms), k)
        if k in arms:
            family = arms[k]
            diag = next(family[a] for a in reversed(audit_runtime.ORDER) if a in family)
            if composition:
                for arm, result in (("native", family["cn"]), ("diagnostic", diag)):
                    row[arm + "_built"] = bool(
                        result["binary_sha256"] and result["negative_binary_sha256"]
                    )
                    row[arm + "_outcome"] = audit_runtime.category(result)
            row["native"] = audit_runtime.category(family["cn"]) == "detected"
            row["diagnostic"] = audit_runtime.category(diag) == "detected"
            check(
                str(row["native"]) == x["cn_detect"]
                and str(row["diagnostic"]) == x["diagnostic_detect"],
                k,
            )
        for m in MODES:
            data = runs[m][k]
            check(data["point_sha256"] == digest(point), k)
            pos, neg = data["original"], data.get("negative")
            check(bool(neg) == (k in arms), k)
            check(pos["status"] in statuses, k)
            if pos["status"] == "PASS":
                check(
                    pos["entry"] == "SAT"
                    and pos["execution_completed"]
                    and pos["returns"]
                    and all(v["status"] == "VALID" for v in pos["returns"]),
                    k,
                )
            if m == "inline" and k in observed:
                check(observed[k]["source_report"] == pos["report_sha256"], k)
            row[m] = pos["status"]
            row[m + "_reason"] = pos["reason"]
            attempts = pos.get("entry_attempts", [])
            row[m + "_entry_proof"] = any(
                t.get("certificate") == "KERNEL_CHECKED" for t in attempts
            )
            row[m + "_attempts"] = "|".join(t.get("reason") or "" for t in attempts)
            row[m + "_complete"] = pos.get("complete", False)
            row[m + "_matched"] = pos.get("entry_match") == "MATCHED"
            row[m + "_admitted"] = pos.get("entry") == "SAT"
            row[m + "_finished"] = bool(pos.get("execution_completed"))
            row[m + "_post"] = pos.get("phases", {}).get("postcondition", "")
            if row[m + "_post"] == "PASS" and row[m + "_finished"]:
                check(
                    pos["returns"]
                    and all(v["status"] == "VALID" for v in pos["returns"]),
                    k,
                )
            if neg:
                check(
                    neg["status"] in statuses, k
                )
                pair = control_checks(pos, neg)
                row[m + "_negative"] = neg["status"]
                row[m + "_detect"] = pair["detect"]
                row[m + "_strict"] = pair["detect"] and pair["closed_phases"]
        rows.append(row)
    check(
        len(rows) == len(old) and unique(rows, "task", "id").keys() == old.keys(),
        "population",
    )
    check(
        Counter(r["focus"] for r in rows if r["focus"])
        == {"entry": 63, "call": 62, "pointer": 29},
        "baseline strata",
    )
    return rows


def counts(rows, *, strata=None):
    def number(group):
        return [len(group), len({r["task"] for r in group})]

    def stats(group):
        result = {"population": number(group)}
        for m in MODES:
            result[m] = Counter(r[m] for r in group)
            result[m + "_transitions"] = Counter(
                r["previous_" + m] + "_" + r[m] for r in group
            )
            result[m + "_finished"] = sum(r[m + "_finished"] for r in group)
            result[m + "_post"] = sum(
                r[m + "_finished"] and r[m + "_post"] == "PASS" for r in group
            )
            result[m + "_entry_proof"] = sum(r[m + "_entry_proof"] for r in group)
            result[m + "_matched"] = sum(r[m + "_matched"] for r in group)
            result[m + "_complete"] = sum(r[m + "_complete"] for r in group)
            result[m + "_admitted"] = sum(r[m + "_admitted"] for r in group)
        if all(r["paired"] for r in group):
            for col in (
                "native",
                "diagnostic",
                "inline_detect",
                "modular_detect",
                "inline_old",
                "modular_old",
                "inline_strict",
                "modular_strict",
            ):
                result[col] = number([r for r in group if r[col]])
            for c in ("native", "diagnostic", "modular_old"):
                result["both_" + c] = number(
                    [r for r in group if r[c] and r["modular_detect"]]
                )
        return result

    paired = [r for r in rows if r["paired"]]
    same = [r for r in paired if r["same"]]
    return {
        "all": stats(rows),
        "paired": stats(paired),
        "matched": stats(same),
        "pointer_returns": stats([r for r in same if r["pointer"]]),
        "entry_verdicts": Counter(r["entry"] for r in rows),
        "entry_changes": Counter(
            r["previous_entry"] + "_" + r["entry"]
            for r in rows
            if r["entry"] != r["previous_entry"]
        ),
        "observations": Counter(r["observation"] for r in rows if r["observation"]),
        "targets": {
            f: stats([r for r in (rows if strata else same) if r["focus"] == f])
            for f in (strata or ("entry", "call", "pointer"))
        },
    }


def fixed(rows, baseline_dir=finite_regression.DEST):
    """Compare the same retry policy across versions, retaining all first runs."""
    baseline = read(baseline_dir / "runs.csv")
    summary = json.loads(finite_regression.summarize(rows))
    previous = unique(baseline, "mode", "id")
    pairs = []

    def verdict(r):
        return r.get("archive_status") or r.get("retry_status") or r["status"]

    for r in rows:
        old = previous[r["mode"], r["id"]]
        check(
            all(r[k] == old[k] for k in ("function", "source", "spec", "native_limit")),
            r["id"],
        )
        pairs.append(
            {
                "mode": r["mode"],
                "id": r["id"],
                "source": r["source"],
                "function": r["function"],
                "spec": r["spec"],
                "before": verdict(old),
                "after": verdict(r),
                "before_first": old["status"],
                "after_first": r["status"],
                "reason": r.get("archive_reason")
                or r.get("retry_reason")
                or r["reason"],
            }
        )
    for m in MODES:
        group = [r for r in pairs if r["mode"] == m]
        stats = summary[m]
        stats["baseline"] = Counter(r["before"] for r in group)
        stats["transitions"] = Counter(r["before"] + "_" + r["after"] for r in group)
        stats["first_job_seconds"] = {
            label: round(sum(float(r["seconds"]) for r in batch if r["mode"] == m), 3)
            for label, batch in [("before", baseline), ("after", rows)]
        }
    return export(pairs), json.dumps(summary, indent=2, sort_keys=True) + "\n"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--observations",
        type=Path,
        help="run transition checks after the original inline batch",
    )
    p.add_argument("--batch", type=Path, help="import <batch>/{fe,reg,cn-run-data}")
    p.add_argument("--binary", type=Path)
    p.add_argument("--root", type=Path)
    a = p.parse_args()
    if a.observations:
        print(Counter(r["status"] for r in traces(a.observations, run=True)))
        return
    if a.batch:
        if not a.binary or not a.root:
            p.error("--batch requires --binary and --root")
        engine = collect(
            a.batch / "fe", a.binary, a.root, a.batch / "cn-run-data/runtime.jsonl"
        )
        REG.mkdir(exist_ok=True)
        (REG / "runs.csv").write_text(
            finite_regression.collect(a.batch / "reg", engine)
        )
    rows = audit()
    check_rejections(ARCHIVE)
    comparison, summary = fixed(read(REG / "runs.csv"))
    files = {
        ARCHIVE / "comparison.csv": export(rows),
        ARCHIVE / "summary.json": json.dumps(counts(rows), indent=2, sort_keys=True)
        + "\n",
        REG / "comparison.csv": comparison,
        REG / "summary.json": summary,
    }
    for path, expected in files.items():
        if a.batch:
            path.write_text(expected)
        check(path.read_text() == expected, path)
    print("Checked", len(rows), "FormalEval inputs and both fixed regression runs")


if __name__ == "__main__":
    main()
