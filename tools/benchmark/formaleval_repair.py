"""Retry only code-generation compile failures in a separate directory.

Reuse the exact generated translation unit. No CN inputs, definitions,
linker options or runtime checks are added. A zero-edit retry is recorded
explicitly so the outcome of every failed compilation stays visible.
"""

import argparse
import json
import shutil
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.benchmark.fulminate_codegen import repair
from tools.benchmark.fulminate_replay import (
    _classify,
    _hash,
    _stage,
    _write_json,
    commands,
    finalize,
    target_checks,
    toolchain,
)

UNIT = "out/case.exec.c"
BINARY = "out/case.exec.out"


def checked(path, tools):
    """Validate evidence without executing any command taken from a report."""
    r = json.loads((path / "report.json").read_bytes())
    plan = commands(tools)
    if any(r[k] != tools[k] for k in ("cn_commit", "receipt_sha256")) or (
        r["harness_sha256"] != _hash(path / "case.c")
    ):
        raise ValueError(f"changed toolchain or harness: {path}")
    if not 1 <= len(r["stages"]) <= len(plan):
        raise ValueError(f"invalid stage count: {path}")
    for i, stage in enumerate(r["stages"]):
        name, argv = plan[i]
        log = path / (name + ".log")
        if (
            stage["stage"] != name
            or stage["argv"] != argv
            or stage["log"] != log.name
            or stage["log_sha256"] != _hash(log)
            or (
                i + 1 < len(r["stages"]) and (stage["timed_out"] or stage["returncode"])
            )
        ):
            raise ValueError(f"changed {name} evidence: {path}")
    if name != "execute" and not stage["timed_out"] and not stage["returncode"]:
        raise ValueError(f"interrupted pipeline: {path}")
    if r["stage"] != name or (r["status"], r["reason"]) != _classify(
        r, log.read_text(encoding="utf-8", errors="replace")
    ):
        raise ValueError(f"changed verdict: {path}")
    if name != "instrument":
        unit = path / UNIT
        if _hash(unit) != r["unit_sha256"]:
            raise ValueError(f"changed generated C: {path}")
        checks = target_checks(unit.read_text(), r["function"])
        if any(r[k] != v for k, v in checks.items()):
            raise ValueError(f"changed target checks: {path}")
    if name == "execute" and _hash(path / BINARY) != r["binary_sha256"]:
        raise ValueError(f"changed executable: {path}")
    return r


def transform(source, function):
    """Accept only replayable, idempotent edits preserving target check sites."""
    output, edits = repair(source)
    replay = source
    for edit in reversed(edits):
        lo, hi = edit["start"], edit["end"]
        if replay[lo:hi] != edit["before"]:
            raise ValueError("stale edit")
        replay = replay[:lo] + edit["after"] + replay[hi:]
    if replay != output or repair(output) != (output, []):
        raise ValueError("unstable edit log")
    if target_checks(source, function) != target_checks(output, function):
        raise ValueError("changed target instrumentation")
    return output, edits


def _delta(original, work, prior, edits):
    return {
        "base_report_sha256": _hash(original / "report.json"),
        "base_unit_sha256": prior["unit_sha256"],
        "edits_sha256": _hash(work / "edits.json"),
        "counts": dict(Counter(e["kind"] for e in edits)),
    }


def retry(original, work, tools, prior):
    if "support" in tools:
        raise ValueError("additional linker inputs are outside the codegen condition")
    if prior["reason"] != "compile_failed" or prior["stage"] != "compile":
        raise ValueError("expected a failed compilation")
    code, edits = transform((original / UNIT).read_text(), prior["function"])
    (work / "out").mkdir(parents=True)
    for name in ("case.c", "instrument.log"):
        shutil.copyfile(original / name, work / name)
    (work / UNIT).write_text(code)
    _write_json(work / "edits.json", edits)
    report = {
        k: prior[k]
        for k in (
            "function",
            "cn_commit",
            "receipt_sha256",
            "harness_sha256",
            "instrumented",
            "direct_call",
            "check_modes",
        )
    }
    report.update(
        stages=[dict(prior["stages"][0], reused=True, seconds=0)],
        unit_sha256=_hash(work / UNIT),
        binary_sha256=None,
        repair=_delta(original, work, prior, edits),
    )
    for name, argv in commands(tools)[1:]:
        entry = _stage(work, name, argv, 30)
        report["stages"].append(entry)
        if entry["timed_out"] or entry["returncode"]:
            break
        if name == "link":
            report["binary_sha256"] = _hash(work / BINARY)
    return finalize(work, report)


def audit(original, work, tools, prior):
    row = checked(work, tools)
    raw, edits = transform((original / UNIT).read_text(), prior["function"])
    if (
        prior["reason"] != "compile_failed"
        or row["function"] != prior["function"]
        or row["harness_sha256"] != prior["harness_sha256"]
        or row["stages"][0] != dict(prior["stages"][0], reused=True, seconds=0)
        or (work / UNIT).read_text() != raw
        or json.loads((work / "edits.json").read_bytes()) != edits
        or row["repair"] != _delta(original, work, prior, edits)
    ):
        raise ValueError(f"cannot reproduce repaired unit: {work}")
    return row


def batch(base, out, tools, jobs=2, verify=False):
    paths = sorted(p.parent.relative_to(base) for p in base.glob("*/*/*/report.json"))
    if not paths or set(paths) != {
        p.parent / k for p in paths for k in ("original", "negative")
    }:
        raise ValueError("expected complete paired reports")
    if not verify:
        out.mkdir(parents=True)

    def run(p):
        original, work = base / p, out / p
        old = checked(original, tools)
        if old["reason"] != "compile_failed":
            return None
        if not verify:
            retry(original, work, tools, old)
        new = audit(original, work, tools, old)
        return (p, new)

    with ThreadPoolExecutor(max_workers=jobs) as pool:
        rows = dict(x for x in pool.map(run, paths) if x)
    if set(rows) != {p.parent.relative_to(out) for p in out.glob("*/*/*/report.json")}:
        raise ValueError("unexpected extra or missing retries")
    print(
        "base",
        len(paths),
        "retried",
        len(rows),
        "edited",
        sum(bool(r["repair"]["counts"]) for r in rows.values()),
    )
    for kind in ("original", "negative"):
        print(kind, Counter(r["reason"] for p, r in rows.items() if p.name == kind))
    return rows


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("base", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--receipt", type=Path, required=True)
    p.add_argument("--jobs", type=int, choices=(1, 2), default=2)
    p.add_argument(
        "--verify", action="store_true", help="validate without recompilation"
    )
    a = p.parse_args()
    batch(a.base.resolve(), a.out.resolve(), toolchain(a.receipt), a.jobs, a.verify)


if __name__ == "__main__":
    main()
