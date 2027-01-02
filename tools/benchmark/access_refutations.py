"""Verify paired refutations of the QCP local-access obligation.

The body stop had no generated safety root. --executor reruns only Require
generation from the source and actual arguments. --runtime recompiles the
closed proof programs. Neither switch trusts commands in a saved report.
"""

import argparse
from collections import Counter
import json
from pathlib import Path
import re
import sys
import time
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from spectest import safety_entry
from spectest.core import specialize_entry_source
from tools.benchmark import denial_evidence as denial, realization_evidence as realized
from tools.benchmark.denial_evidence import canonical
from tools.benchmark.effects_comparison import check, read, sha


def observe(work, report, point, branches, diag):
    if diag["kind"] != "denied_access":
        return None
    key = point["id"]
    entries = {}
    for arm in realized.access.ARMS:
        case = branches[arm][key]
        entry = case.get("safety_refutation")
        check(
            canonical(entry) == canonical(point[arm].get("safety_refutation")),
            (key, "paired receipt"),
        )
        if entry is not None:
            entries[arm] = entry
    return entries


def verify(rows, expected, records, binary, receipts, *, runtime=None, executor=None):
    """Rebuild the ordered proof batch independently of the coverage tree."""
    index = {
        "entry_" + row["qcp_input_id"]: row
        for row in rows
        if row["latest_paired"] == "CRASH"
    }
    wanted = {k for k, d in expected.items() if d["kind"] == "denied_access"}
    check(receipts.keys() <= wanted, "non-access refutation")
    if executor:
        check(runtime is not None and sha(executor) == binary, "different executor")
    completed = set()
    causes = Counter()
    for key, entry in receipts.items():
        if key in completed:
            continue
        batch = entry["batch"]
        check(
            key in batch
            and 0 < len(batch) <= 16
            and len(set(batch)) == len(batch)
            and not (set(batch) & completed)
            and set(batch) <= receipts.keys(),
            "broken batch",
        )
        root = index[key]["qcp_function"]
        items = []
        for k in batch:
            rec = records[k]
            diag = expected[k]
            prior = rec["receipt"]
            check(
                index[k]["qcp_function"] == root
                and all(
                    diag[a] == expected[key][a]
                    for a in ("compiler_sha256", "prelude_sha256", "source_sha256")
                )
                and prior["assumptions"] == [],
                "different local context",
            )
            replay = realized.reconstructed(index[k], rec, diag)
            args = json.loads(rec["capture"])["args"]
            items.append(
                safety_entry._item(
                    dict(id=k, arguments=args, bindings={}, safety_realization=prior)
                )
            )
            check(
                canonical(replay) == canonical(items[-1]["replay"]),
                "invalid source replay",
            )
            causes[replay["operation"]["kind"]] += 1
        if executor:
            path = (ROOT / records[key]["source"]).resolve()
            check(path.is_relative_to(ROOT / "benchmark"), "foreign source")
            source, spec = specialize_entry_source(
                path.read_text(),
                root,
                {},
                argument_bindings=json.loads(records[key]["capture"])["args"],
            )
            cfg = SimpleNamespace(
                binary=executor.resolve(),
                include_dirs=[
                    path.parent,
                    runtime.resolve() / "QCP_examples/QCP_demos_human",
                ],
                timeout_seconds=10,
            )
            check(
                safety_entry._probe(cfg, root, source, spec, time.monotonic() + 10)
                == entry["goal"],
                (key, "different original Require"),
            )
        safety_entry.verify_batch(
            root,
            items,
            [receipts[k] for k in batch],
            binary,
            expected[key]["compiler_sha256"],
            expected[key]["prelude_sha256"],
            runtime=runtime,
            deadline=time.monotonic() + 20,
        )
        completed.update(batch)
    return dict(
        inputs=len(wanted),
        checked=len(completed),
        uncovered=sorted(wanted - completed),
        causes=causes,
        batches=sum(rec["position"] == 0 for rec in receipts.values()),
    )


def audit(folder, evidence, report, *, runtime=None, executor=None):
    series = folder.name
    rows, expected = denial.reference(folder, evidence)
    diagnostics = evidence / (series + "-denials.json")
    original = evidence / (series + "-realized.json")
    sources = read(diagnostics)
    full = read(original)
    check(
        canonical(
            denial.publication(
                folder / "legacy.csv", rows, expected, sources["receipts"]
            )
        )
        == canonical(sources)
        and full["diagnostic_sha256"] == sha(diagnostics),
        "unmatched diagnostic evidence",
    )
    records = full["records"]
    check(
        canonical(realized.audit(rows, expected, records))
        == canonical(full["summary"]),
        "unmatched realization evidence",
    )
    binary = sources["binary_sha256"]
    wanted = {k for k, d in expected.items() if d["kind"] == "denied_access"}
    arms = realized.access.ARMS
    check(
        report.keys() == wanted and all(set(x) <= set(arms) for x in report.values()),
        "access population",
    )
    shared = {}
    single = {}
    for k, observations in report.items():
        if len(observations) == len(arms):
            check(
                len({canonical(x) for x in observations.values()}) == 1,
                "different arm receipts",
            )
            shared[k] = observations[arms[0]]
        elif observations:
            single[k] = next(iter(observations))
    stats = verify(
        rows, expected, records, binary, shared, runtime=runtime, executor=executor
    )
    return dict(
        schema="tespec-paired-access-refutations/v1",
        realized_sha256=sha(original),
        summary=stats,
        one_sided=single,
        arms=list(arms),
        receipts=shared,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--series", required=True)
    for flag in ("coverage", "executor", "runtime"):
        parser.add_argument("--" + flag, type=Path)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    if not re.fullmatch("[a-z0-9_-]+", args.series):
        parser.error("invalid series")
    if args.write and not (args.coverage and args.executor and args.runtime):
        parser.error("--write requires --coverage, --executor and --runtime")
    if args.executor and not args.runtime:
        parser.error("--executor also requires --runtime")
    folder = ROOT / "benchmark/comparison" / args.series
    evidence = ROOT / "paper/evidence"
    path = evidence / (args.series + "-access-entries.json")
    if args.coverage:
        rows, _ = denial.reference(folder, evidence)
        binary = read(evidence / (args.series + "-denials.json"))["binary_sha256"]
        reports = denial.collect(args.coverage, rows, binary, inspect=observe)
        access = {k: v for k, v in reports.items() if v is not None}
    else:
        saved = read(path)
        access = {
            k: dict.fromkeys(saved["arms"], entry)
            for k, entry in saved["receipts"].items()
        }
        access.update((k, {}) for k in saved["summary"]["uncovered"])
        # Only shared proofs carry decisions. Verify the indicated side's
        # record independently in the coverage audit.
        for k, arm in saved["one_sided"].items():
            access[k] = {arm: None}
    result = audit(
        folder, evidence, access, runtime=args.runtime, executor=args.executor
    )
    if args.write and not path.exists():
        with path.open("x") as f:
            json.dump(result, f, indent=2, sort_keys=True)
            f.write("\n")
    check(canonical(read(path)) == canonical(result), "changed refutations")
    print(result["summary"])


if __name__ == "__main__":
    main()
