"""Reconcile the timed run and the captured C panel without running a job.

Use the first paired report for each C call. Historical timers include numeric
callback substitutes. Integrated runs time all captured C drivers directly.
--check recomputes evidence from the original reports.
"""

import argparse
import csv
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.benchmark import driver_panel as panel, effect_study as study, paired_repeat as pair
from tools.benchmark.effect_study import MODES, check, digest, read, sha, unique
from tools.benchmark.effects_comparison import DECIDED

REFERENCE = study.ROOT / panel.EVIDENCE / "trails-c-main.csv"


def coverage(rows):
    keys = {k[:2] for k in rows}
    result = dict(inputs=len(rows), tasks=len(keys), complete=sum(r["complete"] for r in rows.values()))
    for mode in MODES:
        counts = Counter(r[mode] for r in rows.values())
        decided = sum(counts[s] for s in DECIDED)
        blocked = {k[:2] for k, r in rows.items() if r[mode] not in DECIDED}
        result[mode] = dict(counts=dict(counts), decided=decided,
                            percent=round(100 * decided / len(rows), 2),
                            fully_decided_tasks=len(keys - blocked))
    return result


def compare_callback(key, final, callbacks, old, new):
    """Compare outcomes, keeping an omitted heap distinct from an empty one."""
    def side(base, row, scope):
        facts, outcome = row
        job = read(base / key[0] / key[1] / "job.json")
        (bind,) = job.pop("binds")
        check(bind["id"] == key[2] and digest(bind) == facts["bind_sha256"], key)
        check(job["qcp"].pop("memory_scope") == scope, key)
        # The paired extractor checks the binary and runtime by content.
        for field in ("binary", "qcip_root"):
            del job["qcp"][field]
        return job, dict(memory_scope=scope, bind=bind,
                         **{f: outcome[f] for f in pair.OBSERVED})

    numeric, a = side(final / "fallback", old, "owned")
    captured, b = side(callbacks, new, "caller")
    check(numeric == captured, (key, "different target or limits"))
    return dict(zip(panel.KEY, key), numeric=a, captured=b,
                changed=[f for f in b if a[f] != b[f]])


def check_timed(final, calls):
    """Fail if re-evaluating an older verdict changes the published counts."""
    with (final / "results.csv").open(newline="") as stream:
        rows = unique(csv.DictReader(stream), lambda r: (*r["task"].split("/"), r["input"]))
    check(rows.keys() == calls.keys(), "timed call set")
    for k, (facts, result) in calls.items():
        row = rows[k]
        numeric = facts["entry"] == "callback"
        check(row["capture"] == ("refused" if numeric else "ok")
              and row["fallback"] == str(numeric)
              and row["main_sha256"] == facts["main_sha256"]
              and all(row[f] == result[f] for f in (*MODES, "reason"))
              and row["same_entry"] == ("" if result["same_entry"] is None else str(result["same_entry"]))
              and row["complete"] in (("True",) if result["complete"] else ("", "False")),
              (k, "timed result mismatch"))


def extract(final, callbacks, log=None):
    policies = {}
    meta, calls = study.collect(final, policies=policies)
    integrated = study.captured_callbacks(meta)
    if integrated:
        check(final.resolve() == callbacks.resolve(), "foreign callback archive")
    check_timed(final, calls)
    binary = meta["binary_sha256"]
    timed = {k: v for k, (_, v) in calls.items()}
    # callback_mains replaces values in place, including the bind digest.
    numeric = {k: (dict(f), v) for k, (f, v) in calls.items() if f["entry"] == "callback"}
    _, evidence = pair.callback_mains(callbacks, calls, binary, policies, {}, integrated=integrated)
    study.check_policies(policies, policies)
    (runtime,) = {f["runtime_sha256"] for f, _ in calls.values()}
    with REFERENCE.open(newline="") as stream:
        reference = unique(csv.DictReader(stream), pair.key)
    historical = study.historical()
    check(calls.keys() == reference.keys() == historical.keys(), "changed call set")
    external = {k for k, r in historical.items() if r["unassisted_reason"] == "inline_symbolic_external_call"}
    rows, captured = [], {}
    for k, (facts, outcome) in sorted(calls.items()):
        driver = "callback_main" if facts["entry"] == "callback" else "main"
        check(reference[k]["driver"] == driver and all(
            (facts[f] or "") == reference[k][f] for f in (*panel.IDENTITY, *panel.HASHES)
        ), (k, "changed C driver, source or entry"))
        rows.append(dict(driver=driver, external=k in external,
                         **{f: facts[f] for f in (*panel.IDENTITY, *panel.HASHES, "bind_sha256")},
                         **{f: outcome[f] for f in pair.OBSERVED}))
        captured[k] = outcome
    contrasts = [compare_callback(k, final, callbacks, numeric[k], calls[k]) for k in sorted(numeric)]
    cohorts = dict(all=captured, external={k: captured[k] for k in external})
    for suite in study.SUITES:
        cohorts[suite] = {k: v for k, v in captured.items() if k[0] == suite}
    if log:
        stamp = f"{len(calls) - len(numeric)}/{len(calls)} captured, 0 job errors"
        check(log.read_text().splitlines().count(stamp) == 1, "timed capture counts")
    common = dict(
        binary_sha256=binary, runtime_sha256=runtime,
        manifest_sha256=sha(final / "manifest.json"), callbacks_sha256=evidence,
        reference_sha256=sha(REFERENCE), inputs_sha256=digest(rows), policies=policies,
        all_c={name: coverage(values) for name, values in cohorts.items()},
    )
    timer = dict(timer=study.timing(log), results_sha256=sha(final / "results.csv"),
                 numeric_inputs=len(numeric), c_inputs=len(calls) - len(numeric), coverage=coverage(timed))
    if integrated:
        check(not numeric and timed == captured, "changed C results during callback audit")
        return dict(common, schema="tespec-c-main-audit/v2", timed_c=timer), rows
    return dict(
        common, schema="tespec-c-main-audit/v1", timed_mixed=timer,
        callback_agreement={f: sum(f not in c["changed"] for c in contrasts)
                            for f in (*panel.OUTCOMES, "same_entry", "bind")},
        callbacks=contrasts,
    ), rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("final", type=Path)
    parser.add_argument("--callbacks", type=Path, help="supplemental C archive for legacy runs")
    parser.add_argument("--log", type=Path, help="time -p log of the main study")
    parser.add_argument("--csv", type=Path, help="write captured input identities and decisions")
    parser.add_argument("--check", type=Path, help="verify a previous JSON result")
    args = parser.parse_args()
    final = args.final.resolve()
    callbacks = (args.callbacks or pair.callback_folder(final)).resolve()
    result, rows = extract(final, callbacks, args.log)
    if args.check:
        check(read(args.check) == result, "different C-main audit")
    if args.csv:
        with args.csv.open("x", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
