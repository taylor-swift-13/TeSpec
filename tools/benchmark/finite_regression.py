"""Compare both fixed-input batches and one serial pass over every difference."""

import argparse
import json
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.benchmark.comparison import check, export, read, unique
from tools.benchmark.finite_study import ARCHIVE, load
from tools.compare_contract_runs import COLUMNS
from tools.compare_contract_runs import load as declarations
from tools.qcp_regression import ACTIVE, SUITE, active_suite, compare, differences, sha

DEST = ACTIVE / "finite"
MODES = ("inline", "modular")


def measure(base, mode, selected, engine, refs, manifest, minimum=None):
    summary = load(base / "summary.json")
    check(
        summary["binary_sha256"] == engine["binary_sha256"]
        and summary["manifest_sha256"] == sha(SUITE / "manifest.json")
        and summary["references_sha256"] == sha(ACTIVE / "references.json")
        and summary["min_timeout_seconds"] == minimum
        and summary["execution"] == mode
        and summary["selected"] == len(selected),
        base,
    )
    data = load(base / "comparison.json")
    for row, evidence in zip(selected, data, strict=True):
        k = row["id"]
        folder = base / "runs" / k
        job = load(folder / "job.json")
        report = load(folder / "report.json")
        src = report["provenance"]
        q = job["qcp"]
        ref = refs[k]
        limits = dict(manifest["qcp"], **ref)
        limits["timeout_seconds"] = max(limits["timeout_seconds"], minimum or 0)
        layout = report.get("layout", {})
        if Path(report["job"]).resolve() != (folder / "job.json").resolve():
            actual = folder / "layout/job.json"
            expanded = load(actual)
            check(
                layout.get("status") == "bound"
                and Path(report["job"]).resolve() == actual.resolve()
                and src["job_sha256"] == sha(actual)
                and src["source_sha256"] == sha(Path(expanded["source"]))
                and all(expanded[f] == job[f] for f in ("function", "spec", "binds")),
                k,
            )
            original = (layout["original_source_sha256"], layout["original_job_sha256"])
        else:
            original = (src["source_sha256"], src["job_sha256"])
        check(
            job["binds"] == [ref["bind"]]
            and job["function"] == row["function"]
            and job["spec"] == (row["spec"] or None)
            and original == (manifest["files"][row["source"]], sha(folder / "job.json"))
            and all(
                src[f] == engine[f] for f in ("binary_sha256", "runtime_source_sha256")
            ),
            k,
        )
        check(
            q["execution"] == mode
            and all(
                report["vc_policy"][f] is (mode == "modular")
                for f in ("call_vc", "assertion_vc")
            )
            and all(
                q[f] == limits[f]
                for f in ("loop_unroll_limit", "timeout_seconds", "call_depth_limit")
            ),
            k,
        )
        (result,) = report["results"]
        check(evidence == compare(row, result, mode), k)
        yield {
            "id": k,
            "mode": mode,
            "source": row["source"],
            "function": row["function"],
            "spec": row["spec"],
            "status": evidence["status"],
            "reason": evidence["reason"],
            "native_limit": q["timeout_seconds"],
            "bound_attempts": "|".join(
                a.get("reason", "")
                for a in result.get("entry_match", {}).get("attempts", [])
            ),
            "frontier": sum(
                e["count"]
                for e in result.get("abstraction_events", [])
                if e["kind"] == "modular-loop-frontier"
            ),
            "entry_sha256": evidence["entry_sha256"],
            "trace_sha256": evidence["trace_sha256"],
            "seconds": report["summary"]["duration_seconds"],
            "report_sha256": sha(folder / "report.json"),
        }


def selections(batch, mode, targets):
    changed = set(differences(load(batch / mode / "comparison.json"), mode))
    if changed:
        yield (
            "retry_",
            batch / ("confirm-" + mode),
            None,
            [t for t in targets if int(t["id"]) in changed],
        )
    # Reproduce the original comparison's fixed retry roster, independently
    # of which verdicts, entry states or traces changed in the new run.
    grouped = defaultdict(set)
    for old in read(ACTIVE / "results.csv"):
        if old[mode + "_retry"] == "1":
            grouped[int(old[mode + "_timeout_seconds"])].add(old["id"])
    for limit, ids in sorted(grouped.items(), reverse=True):
        yield (
            "archive_",
            batch / f"archive-{mode}-{limit}",
            limit,
            [t for t in targets if t["id"] in ids],
        )


def recheck(batch, binary, runtime, modes=MODES):
    _, targets, _ = active_suite()
    for mode in modes:
        for _, dest, limit, selected in selections(batch, mode, targets):
            args = [
                sys.executable,
                str(ACTIVE.parents[1] / "tools/qcp_regression.py"),
                "--fixed",
                "--execution",
                mode,
                "--output",
                str(dest),
                "--binary",
                str(binary),
                "--runtime",
                str(runtime),
                "--jobs",
                "1",
            ]
            if limit:
                args.extend(["--min-timeout-seconds", str(limit)])
            for row in selected:
                args.extend(["--id", row["id"]])
            subprocess.run(args, check=True)


def collect(batch, engine=None):
    manifest, targets, refs = active_suite()
    engine = engine or load(ARCHIVE / "engine.json")
    rows = []
    for mode in MODES:
        primary = list(measure(batch / mode, mode, targets, engine, refs, manifest))
        by_id = {r["id"]: r for r in primary}
        for prefix, folder, budget, selected in selections(batch, mode, targets):
            for r in measure(folder, mode, selected, engine, refs, manifest, budget):
                by_id[r["id"]].update(
                    {
                        prefix + k: v
                        for k, v in r.items()
                        if k not in ("id", "mode", "source", "function", "spec")
                    }
                )
        rows.extend(primary)
    return export(rows)


def summarize(rows):
    expected = read(ACTIVE / "results.csv")
    by_key = unique(rows, "mode", "id")
    check(len(rows) == len(expected) * len(MODES), "coverage")
    summary = {}
    for m in MODES:
        counts = {
            k: Counter()
            for k in (
                "prior",
                "prior_first",
                "first",
                "confirmed",
                "archive_only",
                "reviewed",
                "changes",
                "frontiers",
            )
        }
        for old in expected:
            r = by_key[m, old["id"]]
            check(all(old[f] == r[f] for f in ("source", "function", "spec")), r["id"])
            fields = {
                "status": old[m],
                "entry_sha256": old[m + "_entry_sha256"],
                "trace_sha256": old.get(m + "_trace_sha256", ""),
            }
            changed = any(r[k] != v for k, v in fields.items())
            check(bool(r.get("retry_status")) == changed, r["id"])
            prefix = "retry_" if changed else ""
            counts["confirmed"][r[prefix + "status"]] += 1
            archived = old[m + "_retry"] == "1"
            check(bool(r.get("archive_status")) == archived, r["id"])
            if archived:
                check(r["archive_native_limit"] == old[m + "_timeout_seconds"], r["id"])
                prefix = "archive_"
            counts["archive_only"][r[("archive_" if archived else "") + "status"]] += 1
            counts["prior_first"][old[m + "_primary"]] += 1
            verdict = r[prefix + "status"]
            counts["prior"][old[m]] += 1
            counts["first"][r["status"]] += 1
            counts["reviewed"][verdict] += 1
            if changed or old[m] != verdict:
                counts["changes"][old[m] + "_" + r["status"] + "_" + verdict] += 1
            if int(r[prefix + "frontier"]):
                counts["frontiers"][old[m] + "_" + verdict] += 1
            for k in ("entry_sha256", "trace_sha256"):
                if fields[k] != r[prefix + k]:
                    counts.setdefault("differences", Counter())[k] += 1
        summary[m] = counts
    return json.dumps(summary, indent=2, sort_keys=True) + "\n"


def verify_declarations(path):
    base = ACTIVE / "cardinality"
    old = declarations(base, base)
    latest = unique(read(path), "id")
    check(len(old) == len(latest), path)
    for key, row in old.items():
        new = latest[key,]
        check(
            all(row[f] == new[f] for f in ("source", "function", "spec", *COLUMNS)), key
        )
    print("Checked", len(old) * len(COLUMNS), "declaration outcomes")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    command = parser.add_mutually_exclusive_group()
    command.add_argument(
        "--batch", type=Path, help="import primary runs and both serial comparisons"
    )
    command.add_argument(
        "--recheck",
        type=Path,
        help="run both serial comparisons after the primary runs",
    )
    parser.add_argument("--binary", type=Path)
    parser.add_argument("--runtime", type=Path)
    parser.add_argument("--mode", choices=MODES, help="recheck one finished mode")
    a = parser.parse_args()
    if a.mode and not a.recheck:
        parser.error("--mode applies only to --recheck")
    if a.recheck:
        if not a.binary or not a.runtime:
            parser.error("--recheck requires --binary and --runtime")
        recheck(a.recheck, a.binary, a.runtime, (a.mode,) if a.mode else MODES)
        sys.exit(0)
    verify_declarations(DEST / "declarations.csv")
    results = DEST / "runs.csv"
    summary = DEST / "summary.json"
    if a.batch:
        DEST.mkdir(exist_ok=True)
        results.write_text(collect(a.batch))
        summary.write_text(summarize(read(results)))
    check(summary.read_text() == summarize(read(results)), summary)
    print("Checked", results)
