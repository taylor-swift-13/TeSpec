"""Audit the assumptions carried by the *statements* of unresolved original VCs.

For each frozen module compile identity functions P -> P, one per root P.
A successful audit concerns only that identity, never the truth or falsity of P.
The cohort is the entire open query inventory of the fixed C-main study. This
includes local diagnostic queries on calls already decided at a different VC.
--run compiles once per distinct frozen declaration context. --verify rebuilds
the selection and program from that study. --audit checks the public transcripts.
Neither verification mode invokes Rocq. An optional --table expands the result
to one row per query, with assumptions listed by the names printed by Rocq.
"""
import argparse
import csv
import json
import re
import subprocess
import sys
import time
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from spectest import auto_decide as ad
from spectest.auto_original_arm import _compile_original
from spectest.auto_post_views import checked_sizes, size_checks
from spectest.certificates import assumption_audit_from_output, goal_interface
from spectest.core import JobError
from spectest.heap_encoding import Unsupported
from tools.benchmark import vc_transitions as vc
from tools.benchmark.effect_study import check, digest, read, sha, unique

CREDITS = ROOT / "paper/evidence/credits.json"
SCHEMA = "tespec-declaration-footprint/v1"
LIMIT = 20
BEGIN = "TESPEC_DECIDE_ASSUMPTIONS\n"
MARK = "TESPEC_DECIDE_ROOT "
LOCATE = "TESPEC_LOCATE "
STATES = ("allowed", "outside_policy", "audit_rejected", "compile_failed", "timeout")


def key(r):
    return r["suite"], r["task"], r["input"], r["arm"], r["index"]


def cohort(credits):
    rows = [r for r in credits["previous_open"] if r["result"] == "UNKNOWN"]
    check(all(r["before_identity"] == r["after_identity"] for r in rows), "changed VC")
    # current_only was compared in the reverse direction. Its left-hand
    # declaration, query digest and proof roots belong to the current run.
    return unique(rows + credits["current_only"], key)


def program(roots, sizes):
    check(ad._valid_roots(roots), "invalid declaration names")
    defs = [f"Definition checked_{i} : ({root} -> {root}) := fun h => h.\n"
            for i, root in enumerate(roots)]
    return ad._audited_program("\nModule TeSpecAutoDecide.\n" + size_checks(sizes), defs,
                               len(roots), extra_names=sizes)


def inspect(log, roots, sizes):
    """Use the production assumption checker separately on every declaration."""
    check(log.count(BEGIN) == 1, "missing or ambiguous assumption marker")
    output = log.split(BEGIN)[1].split(LOCATE)
    header, *reports = output[0].split(MARK)
    check(not header.strip() and len(reports) == len(roots), "declaration count")
    bindings = [r.split("\n", 1)[0] for r in output[1:]]
    check(bindings == sorted(ad._ASSUMPTIONS.keys() | sizes.keys()), "lookup inventory")
    suffix = "".join(LOCATE + s for s in output[1:])
    result = {}
    for i, (root, report) in enumerate(zip(roots, reports, strict=True)):
        number, body = report.split("\n", 1)
        check(number == str(i), "declaration order")
        names, flags = assumption_audit_from_output(body)
        outside = sorted(names - ad._ASSUMPTIONS.keys() - sizes.keys())
        try:
            accepted = ad._verified_assumptions(BEGIN + MARK + "0\n" + body + suffix, 1, sizes=sizes)
        except (Unsupported, ValueError, JobError) as error:
            status = "outside_policy" if outside and not flags else "audit_rejected"
            result[root] = dict(status=status, names=sorted(names), outside=outside, flags=flags,
                                reason=str(error))
        else:
            result[root] = dict(status="allowed", names=sorted(names), identities=accepted)
    return result


def selection(source, credits):
    check(sha(source / "manifest.json") == credits["run"]["manifest_sha256"], "changed study")
    # vc.records excludes numeric fallbacks. The replacement C drivers have
    # no original VC submissions. Refuse a new population where this changes.
    callbacks = read(source.parent / "callbacks" / "callbacks.json")
    check(digest(callbacks) == credits["run"]["callbacks_sha256"]
          and all(not row[a]["original_vcs"] for row in callbacks["inputs"]
                  for a in ("inline", "modular")), "callback inventory")
    index = cohort(credits)
    actual = vc.inventory(vc.records(source))
    check(actual.keys() == index.keys(), "open query inventory")
    by_arm = defaultdict(list)
    for k, r in sorted(index.items()):
        point = actual[k]
        check(point["identity"] == r["before_identity"] and point["status"] == "UNKNOWN"
              and point["roots"] == r["roots"] and point["kind"] == r["kind"]
              and point["goal"] == r["original_goal_sha256"], k)
        by_arm[k[:4]].append(k)
    modules, jobs = {}, {}
    for arm, prov, case in vc.cases(source):
        if arm not in by_arm:
            continue
        keys = by_arm.pop(arm)
        manifest = case["vc"]
        original = read(Path(manifest["manifest"]))
        check(all(original.get(field) == manifest.get(field) for field in (
            "files", "immutable_sha256", "target_layout", "qcip_root", "coq_dependencies",
            "generated_coq_dependencies", "runtime_dependencies", "opaque_imports")), "frozen manifest")
        goal, context = vc.context(prov, case)
        raw = Path(manifest["files"]["goal"]).read_bytes()
        check(sha256(raw).hexdigest() == goal, "changed source")
        interface = dict(goal_interface(raw.decode()))
        roots = {r for k in keys for r in index[k]["roots"].split()}
        check(all(interface.get("proof_of_" + r) == r for r in roots), "unbound declaration")
        sizes = checked_sizes(case)
        guard = case.get("auto_guard_recheck")
        group = digest([context, Path(manifest["files"]["goal"]).name, sizes, guard])
        m = modules.setdefault(group, dict(context=context, goal=goal, sizes=sizes, keys=[]))
        m["keys"].extend(keys)
        jobs[group] = manifest, guard, raw
    check(not by_arm, "incomplete source")
    for group, m in modules.items():
        m["roots"] = sorted({r for k in m["keys"] for r in index[k]["roots"].split()})
        m["keys"] = [list(k) for k in sorted(m["keys"])]
        m["program"] = digest(program(m["roots"], m["sizes"]))
    return json.loads(json.dumps(modules)), jobs


def compile_group(m, job):
    manifest, guard, raw = job
    evidence = {}
    suffix = program(m["roots"], m["sizes"])
    start = time.monotonic()
    try:
        log = _compile_original(manifest, guard, raw, suffix, start + LIMIT, compiler_evidence=evidence)
    except (subprocess.TimeoutExpired, subprocess.CalledProcessError, Unsupported, JobError) as error:
        expired = isinstance(error, subprocess.TimeoutExpired) or str(error) == "original_proof_timeout"
        info = error.stderr if isinstance(error, subprocess.CalledProcessError) else str(error)
        return dict(status="timeout" if expired else "compile_failed", reason=type(error).__name__,
                    message_digest=digest(str(info)))
    check(log.count(BEGIN) == 1, "compiler audit framing")
    return dict(status="compiled", compiler=evidence["sha256"], log=BEGIN + log.split(BEGIN)[1])


def disposition(values):
    """Report the least determined root, preserving compiler interruptions."""
    return max(values, key=STATES.index)


def summarize(data, credits, *, table=None):
    check(data["schema"] == SCHEMA and data["reference"] == digest(credits)
          and data["limit_seconds"] == LIMIT, "study binding")
    index = cohort(credits)
    pending = {(r["suite"], r["task"], r["input"], r["arm"]) for r in credits["pending"]}
    seen, compilers = set(), set()
    counts = {k: Counter() for k in ("modules", "distinct_roots", "submitted", "pending",
                                     "diagnostic", "outside_names", "open_inputs")}
    calls = defaultdict(list)
    check(data["plan"].keys() == data["reports"].keys(), "missing or extra module")
    for group, m in data["plan"].items():
        keys = [tuple(k) for k in m["keys"]]
        check(keys and set(keys) <= index.keys() and not seen.intersection(keys)
              and keys == sorted(set(keys)), "invalid assignments")
        seen.update(keys)
        roots = sorted({r for k in keys for r in index[k]["roots"].split()})
        check(all(index[k]["original_goal_sha256"] == m["goal"] for k in keys)
              and m["roots"] == roots and m["program"] == digest(program(roots, m["sizes"])),
              "changed statement")
        r = data["reports"][group]
        counts["modules"][r["status"]] += 1
        if r["status"] == "compiled":
            check(re.fullmatch("[0-9a-f]{64}", r["compiler"]), "compiler identity")
            compilers.add(r["compiler"])
            details = inspect(r["log"], roots, m["sizes"])
        else:
            check(r["status"] in ("compile_failed", "timeout") and r["reason"]
                  and re.fullmatch("[0-9a-f]{64}", r["message_digest"]), "missing diagnostic")
            details = {root: dict(status=r["status"]) for root in roots}
        for info in details.values():
            counts["distinct_roots"][info["status"]] += 1
            counts["outside_names"].update(info.get("outside", []))
        for k in keys:
            names = index[k]["roots"].split()
            status = disposition(details[name]["status"] for name in names)
            counts["submitted"][status] += 1
            if k[:4] in pending:
                counts["pending"][status] += 1
                calls[k[:3]].append(status)
            else:
                counts["diagnostic"][status] += 1
            if table is not None:
                outside = sorted({x for n in names for x in details[n].get("outside", [])})
                table.append(dict(suite=k[0], task=k[1], input=k[2], arm=k[3], index=k[4],
                                  pending=k[:4] in pending, kind=index[k]["kind"],
                                  roots=index[k]["roots"], status=status, outside=" ".join(outside)))
    check(seen == index.keys() and len(compilers) <= 1, "population or toolchain changed")
    counts["open_inputs"].update(disposition(states) for states in calls.values())
    return counts


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("evidence", type=Path)
    p.add_argument("--source", type=Path)
    p.add_argument("--table", type=Path)
    mode = p.add_mutually_exclusive_group(required=True)
    for option in ("run", "verify", "audit"):
        mode.add_argument("--" + option, action="store_true")
    args = p.parse_args()
    credits = read(CREDITS)
    table = [] if args.table else None
    if not args.audit:
        if not args.source:
            p.error("supply the C study's final directory with --source")
        plan, jobs = selection(args.source.resolve(), credits)
    if args.run:
        check(not args.evidence.exists(), "use a new output file")
        reports = {}
        for i, (group, item) in enumerate(plan.items()):
            print(i + 1, len(plan), group[:12], flush=True, file=sys.stderr)
            reports[group] = compile_group(item, jobs[group])
        data = dict(schema=SCHEMA, reference=digest(credits), limit_seconds=LIMIT, plan=plan, reports=reports)
        data["summary"] = summarize(data, credits, table=table)
        with args.evidence.open("x") as f:
            json.dump(data, f, separators=(",", ":"))
            f.write("\n")
    else:
        data = read(args.evidence)
        if args.verify:
            check(data["plan"] == plan, "changed declaration selection")
        check(data["summary"] == summarize(data, credits, table=table), "summary")
    if args.table:
        table.sort(key=key)
        if args.table.exists():
            with args.table.open(newline="") as src:
                check(list(csv.DictReader(src)) == [{k: str(v) for k, v in r.items()} for r in table],
                      "changed query table")
        else:
            with args.table.open("x", newline="") as out:
                writer = csv.DictWriter(out, fieldnames=list(table[0]), lineterminator="\n")
                writer.writeheader()
                writer.writerows(table)
    print(json.dumps(data["summary"], indent=2))


if __name__ == "__main__":
    main()
