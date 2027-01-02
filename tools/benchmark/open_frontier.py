"""Join a resumed C-main table to both raw arms of each joint UNKNOWN.

Pending VCs include interruptions before Auto submission. Queries are the
submitted subset. Both root counts sum occurrences, retaining multi-root VCs.
Preflight and abstract-context fields describe observed evidence. A resource
law is a conditional diagnostic. No field overrides a verdict or infers cause.
Use --write once, then omit it to check the CSV without rerunning Rocq.
"""
import argparse
import csv
import io
import json
import sys
from collections import Counter
from operator import itemgetter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from spectest.auto_abstract_context import prepare
from tools.benchmark import paired_repeat as pair, resource_law_study as laws, statement_preflight as pre
from tools.benchmark.effect_study import check, measurements, read, sha, unique

INPUT = (*pair.panel.KEY, "driver", "selected", "joint_reason", "joint_complete")
DETAIL = ("reason", "pending_vcs", "pending_roots", "queries", "query_roots", "proof_reasons",
          "outside", "resource_law", "signatures", "vc_roots")


def compact(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")) if value else ""


def contexts(proof):
    """A credit or slack retry may have reached the abstract context first."""
    if "abstract_context" in proof:
        yield proof["abstract_context"]
    for key, attempt in proof.items():
        if key.endswith("_attempt") and isinstance(attempt, dict):
            yield from contexts(attempt)


def pending(case, branch, parent, key):
    attempts = case.get("entry_match", {}).get("attempts", [])
    outside, expected, reasons = set(), None, Counter()
    for path, receipt in pre.probes(attempts):
        target = pre.origin(branch, case, "entry", attempts[path[0]]["candidate"])
        pre.check_receipt(receipt, target)
        outside.update(receipt["outside"])
    law = ""
    for i, attempt in enumerate(attempts):
        if "resource_law" in attempt:
            check(i == 0, "unbound law proposal")
            subject, _ = laws.subject(branch, case, parent, key)
            laws.validate(subject)
            law = compact({k: attempt["resource_law"][k]
                           for k in ("rule", "conclusion", "specialized_assumptions")})

    vcs = case.get("vc_results", [])
    receipts = unique(case.get("auto_route", {}).get("results", []), itemgetter("vc_index"))
    check(receipts.keys() == {i for i, v in enumerate(vcs) if "auto_decision" in v}, "query inventory")
    roots = {i: v["proof_roots"] for i, v in enumerate(vcs) if v["status"] == "UNKNOWN"}
    submitted = roots.keys() & receipts.keys()
    diagnostics = {}
    for i in sorted(submitted):
        obj = pre.query(case, receipts[i])
        for _, receipt in pre.probes(obj):
            pre.check_receipt(receipt, pre.origin(branch, case, "positive", i, obj))
            outside.update(receipt["outside"])
        # One projected query can fail for a different reason from the
        # proof of its parent. Index both by the original VC occurrence.
        original = obj.get("original_decision") or {}
        proof = original.get("proof") or {}
        reasons[proof.get("reason", "unrecorded")] += 1
        diagnostics[i] = dict(query=obj["reason"], **{
            k: result["reason"] for k, result in original.items()
            if isinstance(result, dict) and "reason" in result
        })
        for context in contexts(proof):
            if expected is None:
                _, expected = prepare(case, Path(case["vc"]["files"]["goal"]).read_bytes(), roots[i])
            check(context == expected, "changed abstract context")
    return dict(pending_vcs=len(roots), pending_roots=sum(map(len, roots.values())),
                queries=len(submitted), query_roots=sum(len(roots[i]) for i in submitted),
                proof_reasons=compact(reasons), vc_attempts=compact(diagnostics),
                outside=" ".join(sorted(outside)),
                resource_law=law, signatures=compact(expected and expected["signatures"]), vc_roots=compact(roots))


def reports(folder, binary):
    parent = read(folder / "report.json")
    prov = parent["provenance"]
    check(prov["job_sha256"] == sha(folder / "job.json") and prov["binary_sha256"] == binary, folder)
    return {k: (folder, parent, case) for k, case in unique(parent["results"], itemgetter("id")).items()}


def frontier(row, base, run):
    folder, parent, call = run
    key = pair.key(row)
    main = base / "inputs" / row["input"] / "main.c"
    job = read(folder / "job.json")
    bind = unique(job["binds"], itemgetter("id"))[row["input"]]
    entry = main.with_name("entry.json")
    check(sha(main) == row["main_sha256"] and sha(entry) == row["entry_sha256"]
          and read(entry) == {k: bind[k] for k in ("args", "memory")}
          and sha(Path(job["source"])) == row["source_sha256"], "different C invocation")
    result = {k: row[k] for k in INPUT}
    cases = {}
    for arm in pair.ARMS:
        ref = parent["branches"][arm]
        path = Path(ref["report"])
        branch = read(path)
        check(path.resolve().is_relative_to(folder) and not ref["itp"].get("model_calls")
              and branch["provenance"]["binary_sha256"] == parent["provenance"]["binary_sha256"]
              and read(Path(branch["job"]))["binds"] == job["binds"], "different arm")
        case = cases[arm] = unique(branch["results"], itemgetter("id"))[row["input"]]
        check(case["execution_strategy"] == arm and case["reason"] == call[arm]["reason"], "arm provenance")
        result[arm], result[arm + "_reason"] = case["status"], case["reason"]
        detail = pending(case, branch, parent, (*key, arm))
        result.update({arm + "_" + name: value for name, value in detail.items()})
    observed = measurements(call, cases["inline"], cases["modular"])
    check(all(str(observed[k]) == row["joint_" + k] for k in pair.panel.OUTCOMES), key)
    return result


def extract(source, table, retries=None):
    source = source.resolve()
    retries = retries.resolve() if retries else source.parent / "retries"
    binary = read(source / "run.json")["binary_sha256"]
    with table.open() as f:
        rows = unique(csv.DictReader(f), pair.key)
    result = []
    for group in read(source / "manifest.json"):
        name = group["task"]
        regular = "paired" in group
        base = (source if regular else source.parent / "callbacks") / name
        first = reports(base, binary)
        check(first.keys() == unique(group["inputs"], itemgetter("id")).keys(), name)
        # Both the original single retry and adaptive sub-batches are supported.
        folders = [retries / name, *(retries / name).glob("retry-*")]
        retry = unique((run for d in folders if (d / "report.json").is_file()
                        for run in reports(d, binary).values()), lambda x: x[2]["id"])
        check(retry.keys() <= first.keys(), "unknown retry input")
        for uid, original in first.items():
            key = (*name.split("/"), uid)
            check(key in rows, key)
            row = rows.pop(key)
            run = retry.get(uid, original)
            call = run[2]
            check(row["driver"] == ("main" if regular else "callback_main")
                  and row["selected"] == str(uid in retry)
                  and row["first_paired"] == original[2]["status"]
                  and row["joint_paired"] == call["status"] and row["joint_reason"] == call["reason"]
                  and all(row["joint_" + m] == call[m]["status"] for m in pair.ARMS), key)
            if call["status"] == "UNKNOWN":
                result.append(frontier(row, base, run))
    check(not rows, "unmatched panel inputs")
    return sorted(result, key=pair.key)


def profile(rows):
    """Count whole inputs by the evidence still needed on their open arms.

    Closing a single arm only suffices for a joint PASS if its peer passed.
    Group labels record the first visible obstacles, without predicting that
    removing any of them proves the remaining obligations.
    """
    groups = {}
    for key, row in unique(rows, pair.key).items():
        labels = set()
        unresolved = [arm for arm in pair.ARMS if row[arm] == "UNKNOWN"]
        check(unresolved, "no open arm")
        for arm in unresolved:
            if row[arm + "_resource_law"]:
                labels.add("conditional_law")
            elif row[arm + "_outside"]:
                labels.add("assumptions_outside_policy")
            elif row[arm + "_signatures"]:
                labels.add("abstract_signature")
            else:
                labels.add(row[arm + "_reason"])
        bucket = groups.setdefault(tuple(sorted(labels)), Counter())
        bucket["calls"] += 1
        bucket["single_open_arm"] += int(len(unresolved) == 1 and any(row[a] == "PASS" for a in pair.ARMS))
        bucket["complete"] += int(row["joint_complete"])
        for a in unresolved:
            submitted = int(row[a + "_queries"])
            count = int(row[a + "_pending_vcs"])
            check(0 <= submitted <= count, f"query count {key}")
            bucket["submitted"] += submitted
            bucket["not_submitted"] += count - submitted
    return [dict(observed=list(k), **v) for k, v in sorted(groups.items())]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path, help="fixed run final directory, with callbacks and retries siblings")
    p.add_argument("panel", type=Path, help="resumed C-main CSV")
    p.add_argument("output", type=Path)
    p.add_argument("--retries", type=Path)
    p.add_argument("--write", action="store_true")
    p.add_argument("--per-vc", action="store_true", help="include the query and original proof diagnostics for each submitted VC")
    p.add_argument("--profile", action="store_true", help="group joint UNKNOWN calls across both arms")
    args = p.parse_args()
    rows = extract(args.source, args.panel, args.retries)
    buf = io.StringIO()
    fields = list(INPUT)
    for arm in pair.ARMS:
        fields.extend([arm, *(arm + "_" + name for name in DETAIL)])
        if args.per_vc:
            fields.append(arm + "_vc_attempts")
        else:
            for row in rows:
                del row[arm + "_vc_attempts"]
    writer = csv.DictWriter(buf, fields, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    if args.write:
        with args.output.open("x") as out:
            out.write(buf.getvalue())
    check(args.output.read_bytes() == buf.getvalue().encode(), "different open frontier")
    if args.profile:
        print(json.dumps(profile(rows), indent=2))
    else:
        print(len(rows), "joint UNKNOWN inputs")


if __name__ == "__main__":
    main()
