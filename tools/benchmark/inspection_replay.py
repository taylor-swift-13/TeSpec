"""Replay the cost of inspecting the same frozen entry in two execution arms.

--audit validates the published requests and the independent cold transcript.
--verify also binds all arm records to the original C-main reports. --cold
rebuilds the reference with no dependency cache or paired compilation, once
per distinct declaration. --run performs that check and the timed ABBA runs
on a fresh output. All but --audit require --source FINAL of the interfaces
study. Only the preflight identity and rule lookup change sharing policy.
The conditional proof is shared in both arms of the experiment.

Times cover the diagnostic phase only, with warm dependency objects. CPU
includes child compilers. Each call row in a trial gives the operation,
whether it consumed another compilation, and the opaque request fingerprint
if sharing was enabled. Rows are in completion order. The requests totals
count compilations. No invocation verdict is updated.
"""
import argparse
import json
import math
import os
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from itertools import groupby
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from spectest import auto_decide, auto_resource_laws, coq_objects, paired_entry, retry_policy
from tools.benchmark import resource_law_study as laws, statement_preflight
from tools.benchmark.effect_study import check, read, sha, unique

SCHEMA = "tespec-inspection-replay/v1"
REFERENCE = ROOT / "paper/evidence/interfaces-laws.json"
FROZEN = "341ccd947c110f86a7f057fa7a62873de73f12df16f62a2a2f7afc099da8adb3"
ORDER = (False, True, True, False)
ARMS = ("inline", "modular")
PHASES = ("identity", "search", "proof")


def reference():
    data = read(REFERENCE)
    check(sha(REFERENCE) == FROZEN and laws.audit(data) == data["summary"], "frozen law receipts")
    return data


def verify(source, *, cold):
    """The independent lookup includes Locate for every name used in the proof."""
    check(not coq_objects.enabled.get() and not paired_entry.active_pair(), "expected cold context")
    data = laws.collect(source, replay=cold)
    data["summary"] = laws.audit(data)
    if cold:
        encoded = (json.dumps(data, indent=2, sort_keys=True) + "\n").encode()
        check(sha256(encoded).hexdigest() == FROZEN, "cold replay differs")
    else:
        prior = reference()
        prior["transcripts"] = None
        for row in prior["records"]:
            row.pop("lookup")
        prior["summary"] = laws.audit(prior)
        check(data == prior, "changed source or diagnostic")


def jobs(records):
    for _, group in groupby(records, key=lambda r: r["key"][:2]):
        yield list(group)


def load(source):
    for group in jobs(reference()["records"]):
        suite, task = group[0]["key"][:2]
        parent = read(source / suite / task / "report.json")
        arms = {}
        for arm in ARMS:
            report = read(Path(parent["branches"][arm]["report"]))
            cases = unique(report["results"], lambda c: c["id"])
            arms[arm] = []
            for row in group:
                key = row["key"]
                if key[-1] == arm:
                    case = cases[key[2]]
                    subject, raw = laws.subject(report, case, parent, key)
                    check(dict(subject, lookup=row["lookup"]) == row, "changed frozen entry")
                    arms[arm].append((row, case["vc"], raw))
        yield arms


def diagnose(row, manifest, pair):
    key, expected = row["key"], row["attempt"]
    started = time.monotonic()
    deadline = started + 14
    with coq_objects.entry_dependency_cache(), pair.arm(key[-1]):
        case = dict(vc=manifest, preconditions=[dict(goal=expected["root"])])
        record = dict(layout=manifest["target_layout"], vc=dict(proof_roots=[expected["root"]]))
        receipt = {}
        attempt = retry_policy._probe(case, record, deadline, receipt=receipt)
        check(attempt and all(attempt[k] == expected[k] for k in attempt)
              and receipt == {k: expected["preflight"][k] for k in ("program_sha256", "audit_sha256")},
              "changed preflight transcript")
        check(auto_resource_laws.diagnose(case, attempt, deadline) == expected["resource_law"],
              "changed conditional proof or audit")
    return dict(key=key, elapsed=round(time.monotonic() - started, 4))


def trial(work, reuse):
    calls, results = [], []
    compile_original = auto_decide._compile_original

    def measured(*args, **kwargs):
        request = kwargs["request"]
        if isinstance(request, paired_entry.Inspection):
            kind = "identity" if request.root else "search"
            if not reuse:
                del kwargs["request"]
        else:
            check(isinstance(request, paired_entry.Original), "unexpected compilation")
            kind = "proof"
        log = compile_original(*args, **kwargs)
        compiler = kwargs["compiler_evidence"]
        marker = compiler.get("paired_inspection") or compiler.get("paired_original") or {}
        calls.append([kind, bool(marker.get("shared")), marker.get("request_sha256")])
        return log

    started, cpu = time.monotonic(), sum(os.times()[:4])
    with patch.object(auto_decide, "_compile_original", measured):
        for job in work:
            pair = paired_entry.Admissions()

            def worker(arm):
                return [diagnose(r, m, pair) for r, m, _ in job[arm]]

            with ThreadPoolExecutor(max_workers=2) as pool:
                for rows in pool.map(worker, ARMS):
                    results.extend(rows)
    counts = Counter(k for k, shared, _ in calls if not shared)
    return dict(mode=reuse, requests=counts, results=results,
                wall=round(time.monotonic() - started, 4),
                cpu=round(sum(os.times()[:4]) - cpu, 4), calls=calls)


def run(source):
    work = list(load(source))
    with coq_objects.entry_dependency_cache():
        for job in work:
            row, manifest, raw = job["inline"][0]
            query = paired_entry.Inspection(root=row["attempt"]["root"])
            with paired_entry.Admissions().arm("warm"):
                auto_decide._compile_original(manifest, None, raw, query.program(), time.monotonic() + 20)
    return [trial(work, reuse) for reuse in ORDER]


def ledger(calls, reuse, pairs):
    """Check ownership, disjoint request kinds and all completed lookups."""
    counts, completed, keys = Counter(), Counter(), {}
    for phase, shared, key in calls:
        check(phase in PHASES and type(shared) is bool, "unexpected operation")
        completed[phase] += 1
        check(completed["proof"] <= completed["search"] <= completed["identity"]
              <= completed["proof"] + len(ARMS), "operation order")
        if phase == "proof" or reuse:
            check(isinstance(key, str) and statement_preflight.HASH.fullmatch(key), "request identity")
            keys.setdefault(key, []).append((phase, shared))
        else:
            check(key is None and not shared, "control inspection reused")
        counts[phase] += not shared
    for uses in keys.values():
        name = uses[0][0]
        check(sorted(uses) == [(name, False), (name, True)], "request owner or consumer")
    check(counts == {k: pairs if reuse or k == "proof" else 2 * pairs for k in PHASES},
          "unexpected compilation counts")
    return counts, {key: uses[0][0] for key, uses in keys.items()}


def summary(data):
    frozen = reference()["records"]
    check(data["schema"] == SCHEMA and data["cold_sha256"] == FROZEN, "cold transcript")
    check(sha256(json.dumps(data["trials"], indent=2).encode()).hexdigest()
          == data["trials_sha256"], "changed measurements")
    signatures, runs = {}, []
    for reuse, result in zip(ORDER, data["trials"], strict=True):
        check(result["mode"] is reuse and [r["key"] for r in result["results"]]
              == [r["key"] for r in frozen], "treatment or entry order")
        times = [result["cpu"], result["wall"], *(r["elapsed"] for r in result["results"])]
        check(all(type(t) in (int, float) and math.isfinite(t) and t > 0 for t in times)
              and max(times[2:]) <= result["wall"], "invalid times")
        check(len(result["calls"]) == len(frozen) * len(PHASES), "missing or extra operation")
        calls, totals, seen = iter(result["calls"]), Counter(), set()
        for group in jobs(frozen):
            batch = [next(calls) for _ in range(len(group) * len(PHASES))]
            counts, keys = ledger(batch, reuse, len(group) // 2)
            check(not seen.intersection(keys), "cross-job transfer")
            seen.update(keys)
            totals.update(counts)
            for phase in PHASES if reuse else ("proof",):
                ids = {k for k, v in keys.items() if v == phase}
                index = (*group[0]["key"][:2], phase)
                check(signatures.setdefault(index, ids) == ids, "changed compilation fingerprint")
        check(totals == result["requests"], "uncounted request")
        runs.append(dict(reuse=reuse, compilations=sum(totals.values()),
                         cpu=result["cpu"], wall=result["wall"]))
    return dict(arms=len(frozen), runs=runs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence", type=Path)
    parser.add_argument("--source", type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    for name in ("audit", "verify", "cold", "run"):
        mode.add_argument("--" + name, action="store_true")
    args = parser.parse_args()
    if args.run:
        check(not args.evidence.exists(), "use fresh output")
    if not args.audit:
        if not args.source:
            parser.error("supply --source FINAL")
        source = args.source.resolve()
        verify(source, cold=args.cold or args.run)
    if args.run:
        trials = run(source)
        data = dict(schema=SCHEMA, cold_sha256=FROZEN, trials=trials,
                    trials_sha256=sha256(json.dumps(trials, indent=2).encode()).hexdigest())
        data["summary"] = summary(data)
        with args.evidence.open("x") as stream:
            json.dump(data, stream, indent=2)
            stream.write("\n")
    else:
        data = read(args.evidence)
    check(summary(data) == data["summary"], "changed inspection totals")
    print(json.dumps(data["summary"], indent=2))


if __name__ == "__main__":
    main()
