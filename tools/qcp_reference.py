"""Execute one fixed reference per active QCP target. C checks have no QCP verdict."""

import argparse
import csv
import json
import os
import re
import subprocess
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools import qcp_regression as suite


def fixture(name):
    if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z_]\w*\.c", name):
        raise ValueError("Invalid C reference name")
    path = suite.ACTIVE / "c" / name
    if not path.is_file():
        raise ValueError(f"Missing reference {path}")
    return path


def run_c(row, job, folder, compiler, name):
    """Build the original translation unit and its small assertion harness together."""
    folder.mkdir(parents=True)
    exe = folder / "check"
    command = [
        compiler,
        "-std=c11",
        "-O0",
        "-ffunction-sections",
        "-fdata-sections",
        "-Wl,-dead_strip" if sys.platform == "darwin" else "-Wl,--gc-sections",
    ]
    for path in job["qcp"]["include_dirs"]:
        command.extend(["-I", path])
    command.extend(
        [
            "-include",
            job["source"],
            "-DTARGET=" + row["function"],
            "-UNDEBUG",
            str(fixture(name)),
            "-o",
            str(exe),
        ]
    )
    suite.write(folder / "compile.json", command)
    with (folder / "log.txt").open("wb") as log:
        for args in (command, [str(exe)]):
            result = subprocess.run(
                args, cwd=folder, stdout=log, stderr=log, timeout=30, check=False
            )
            if result.returncode:
                return (
                    "BUILD_ERROR" if args == command else "ASSERTION_OR_RUNTIME_ERROR"
                )
    return "CHECKED"


def run_reference(task):
    row, job, ref, output, cc = task
    key = row["id"]
    folder = output / "runs" / key
    record = {"id": int(key), "kind": "qcp" if "bind" in ref else "c"}
    try:
        if set(ref) == {"c"}:
            record["check"] = run_c(row, job, folder, cc, ref["c"])
        elif "bind" in ref and ref.keys() <= {"bind", "loop_unroll_limit"}:
            if "loop_unroll_limit" in ref:
                job["qcp"]["loop_unroll_limit"] = ref["loop_unroll_limit"]
            job["binds"] = [ref["bind"]]
            result = suite.run_one((row, job, output))
            record.update(
                status=result["status"],
                reason=result["reason"],
                entry_sha256=result["entry_sha256"],
                trace_sha256=result["trace_sha256"],
            )
            record["check"] = "INCOMPLETE"
            if result["complete"] and result["entry_sha256"]:
                report = json.loads((folder / "report.json").read_bytes())
                (case,) = report["results"]
                if case.get("generated_inputs") == [] and result["status"] in (
                    "PASS",
                    "FAIL",
                    "UNKNOWN",
                ):
                    record["check"] = "EXECUTED"
        else:
            raise ValueError("Expected exactly one reference per target")
    except (KeyError, OSError, ValueError, subprocess.SubprocessError) as exc:
        record.update(check="ERROR", error=str(exc))
    return record


def differences(records):
    """A known failing specification is still a reproducible regression test."""
    with (suite.ACTIVE / "results.csv").open(encoding="utf-8", newline="") as stream:
        expected = {int(row["id"]): row for row in csv.DictReader(stream)}
    changed = []
    for result in records:
        row = expected[result["id"]]
        if (
            result["check"] != row["reference_check"]
            or result.get("status", "") != row["reference_qcp_status"]
            or result.get("entry_sha256", "") != row["reference_entry_sha256"]
            or result.get("trace_sha256", "") != row["reference_trace_sha256"]
        ):
            changed.append(result["id"])
    return changed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="A new destination")
    parser.add_argument(
        "--id", type=int, action="append", help="Original target ID (repeatable)"
    )
    parser.add_argument("--kind", choices=("c", "qcp", "all"), default="all")
    parser.add_argument("--jobs", type=int, default=1)
    parser.add_argument("--cc", default=os.environ.get("CC", "clang"))
    parser.add_argument("--examples", type=Path, default=suite.EXAMPLES)
    parser.add_argument("--runtime", type=Path, default=suite.ROOT / "runtime/qcip")
    parser.add_argument(
        "--binary", type=Path, default=suite.ROOT / "bin/tespec-symexec"
    )
    parser.add_argument(
        "--verify",
        action="store_true",
        help="Compare each check, QCP verdict, entry and trace with the published run",
    )
    args = parser.parse_args()
    output = args.output.resolve()
    manifest, rows, refs = suite.active_suite()
    if args.kind != "all":
        rows = [r for r in rows if ("c" in refs[r["id"]]) == (args.kind == "c")]
    if args.id:
        ids = set(args.id)
        rows = [r for r in rows if int(r["id"]) in ids]
        if len(rows) != len(ids):
            parser.error("Unknown target or incompatible reference kind")
    if output.exists() or args.jobs < 1 or not rows:
        parser.error(
            "Use a new output directory, at least one target and a positive job count"
        )
    tasks = suite.prepare(manifest, rows, args.examples, args.binary, args.runtime)
    output.mkdir(parents=True)
    with ProcessPoolExecutor(args.jobs) as pool:
        records = list(
            pool.map(
                run_reference,
                [(row, job, refs[row["id"]], output, args.cc) for row, job in tasks],
            )
        )
    suite.write(output / "references.json", records)
    summary = {
        "counts": Counter(r["check"] for r in records),
        "qcp_statuses": Counter(r["status"] for r in records if "status" in r),
        "failed": [
            r["id"] for r in records if r["check"] not in ("EXECUTED", "CHECKED")
        ],
    }
    if args.verify:
        summary["changed"] = differences(records)
    suite.write(output / "summary.json", summary)
    print(json.dumps(summary))
    return int(bool(summary["failed"] or summary.get("changed")))


if __name__ == "__main__":
    sys.exit(main())
