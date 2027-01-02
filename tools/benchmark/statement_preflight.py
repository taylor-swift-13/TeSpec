"""Account for early statement audits in two fixed C-main studies.

Supply --previous OLD/final --current NEW/final OUTPUT.json. --verify
rebuilds the evidence from both archives. --audit checks portable receipts
and accounting offline. Only a missing transcript needs an identity
compilation when creating the evidence. Arm times include concurrent work and
other changes between studies and are not estimates of probe savings.
"""
import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from spectest.auto_decide import _ASSUMPTIONS, _valid_roots
from spectest.auto_root_witnesses import root_bodies
from spectest.auto_vc import path_record
from spectest.certificates import QUALIFIED, goal_interface
from spectest.retry_policy import _outside
from tools.benchmark import credit_study as credit, declaration_footprint as df, vc_transitions as vc
from tools.benchmark.effect_study import check, check_policies, digest, read, sha, unique

SCHEMA = "tespec-statement-preflight/v1"
HASH = re.compile("[0-9a-f]{64}")
OUTSIDE = "original_statement_outside_policy"
DEPENDENCIES = ("coq_dependencies", "generated_coq_dependencies", "runtime_dependencies")


def checksum(text):
    return sha256(text.encode()).hexdigest()


def probes(obj, path=()):
    """Find every receipt, including ones nested under a secondary attempt."""
    if isinstance(obj, list):
        for i, item in enumerate(obj):
            yield from probes(item, (*path, i))
    elif isinstance(obj, dict):
        if "preflight" in obj:
            check(obj.get("reason") == OUTSIDE, "unrecognized preflight")
            yield path, {k: obj[k] for k in (
                "root", "outside", "compiler_sha256", "goal_sha256", "preflight")}
        elif obj.get("reason") == OUTSIDE:
            # The older retry-only diagnostic has no preflight receipt.
            check(path[-1:] == ("credit_attempt",), "missing initial audit")
        for name, child in obj.items():
            if isinstance(child, (list, dict)):
                yield from probes(child, (*path, name))


def query(case, item):
    i = item["vc_index"]
    raw = Path(item["artifact"]).read_bytes()
    check(sha256(raw).hexdigest() == item["sha256"], "decision artifact")
    obj = json.loads(raw)
    source = case["vc_results"][i].copy()
    vc.parent_status(case, source, item)
    source.pop("auto_decision")
    source["status"] = source.pop("original_status")
    check(obj["input"] == path_record(case["target_layout"], source)
          and all(obj[k] == item[k] for k in ("vc_index", "status", "reason", "certificate")),
          "original VC proposal")
    return obj


def scan(branch):
    """Inventory the whole new arm before selecting affected calls."""
    for case in branch["results"]:
        attempts = case.get("entry_match", {}).get("attempts", [])
        for path, receipt in probes(attempts):
            i = attempts[path[0]]["candidate"]
            yield case, "entry", i, path, receipt, None
        items = unique(case.get("auto_route", {}).get("results", []), lambda r: r["vc_index"])
        check(items.keys() == {i for i, v in enumerate(case.get("vc_results", []))
                               if "auto_decision" in v}, "query inventory")
        for i, item in items.items():
            obj = query(case, item)
            for path, receipt in probes(obj):
                check(path[:2] == ("original_decision", "proof"), "unexpected probe location")
                yield case, "positive", i, path, receipt, obj


def origin(branch, case, phase, index, obj=None):
    """Separate a change to the selected proposition from unrelated module edits."""
    if phase == "entry":
        # Later proposals have their own generated VC. Fail closed if that
        # candidate's source, substitutions and manifest were not retained.
        check(index == 0, "unarchived alternative entry")
        native = read(Path(branch["native_report"]))
        case = unique(native["results"], lambda c: c["id"])[case["id"]]
        names = [p["goal"] for p in case["preconditions"]]
        proposal = case.get("memory_search", {}).get("plan")
    else:
        if obj is None:
            items = unique(case["auto_route"]["results"], lambda r: r["vc_index"])
            if index not in items:
                return None
            obj = query(case, items[index])
        proposal = obj["input"]
        names = proposal["vc"]["proof_roots"]
    goal, _ = vc.context(branch["provenance"], case)
    manifest = case["vc"]
    raw = Path(manifest["files"]["goal"]).read_bytes()
    check(sha256(raw).hexdigest() == goal and sha(Path(case["generated_source"])) == case["generated_source_sha256"],
          "goal or generated source")
    interface = dict(goal_interface(raw.decode()))
    bodies = root_bodies(raw, names)
    check(_valid_roots(names) and all(interface.get("proof_of_" + n) == n and n in bodies for n in names),
          "unbound original root")
    deps = [[(d["module"], d["sha256"], d.get("compiled_sha256")) for d in manifest[field]]
            for field in DEPENDENCIES]
    binds = [case.get(k) for k in ("arguments", "bindings", "type_bindings", "spec", "target_layout")]
    return dict(roots=names, body=digest(bodies), goal=goal, generated=case["generated_source_sha256"],
                dependencies=digest([deps, manifest.get("opaque_imports"), branch["provenance"]["runtime_source_sha256"]]),
                proposal=digest([binds, proposal]))


def check_receipt(receipt, target):
    p = receipt["preflight"]
    names = receipt["outside"]
    root = receipt["root"]
    check(target["roots"] == [root] and _valid_roots([root]) and receipt["goal_sha256"] == target["goal"]
          and all(HASH.fullmatch(target[k]) for k in ("body", "goal", "generated", "dependencies", "proposal"))
          and HASH.fullmatch(receipt["compiler_sha256"]) and HASH.fullmatch(p["audit_sha256"])
          and p["program_sha256"] == checksum(df.program([root], {})), "identity program or target")
    check(names and sorted(set(names)) == names
          and all(re.fullmatch(QUALIFIED, n) and n.rsplit(".", 1)[-1] not in _ASSUMPTIONS for n in names),
          "ambiguous or permitted assumption")
    check(type(p["cost_ms"]) is type(p["limit_ms"]) is int
          and 0 < p["cost_ms"] <= p["limit_ms"] and 2000 <= p["limit_ms"] <= 3000, "probe cost")


def transcript(case, receipt, known):
    """Recover stdout by digest. It identifies a log, never the goal that produced it."""
    fingerprint = receipt["preflight"]["audit_sha256"]
    if fingerprint not in known:
        manifest = case["vc"]
        raw = Path(manifest["files"]["goal"]).read_bytes()
        check(sha256(raw).hexdigest() == receipt["goal_sha256"], "changed probe input")
        report = df.compile_group(dict(roots=[receipt["root"]], sizes={}), (manifest, None, raw))
        check(report["status"] == "compiled" and report["compiler"] == receipt["compiler_sha256"]
              and checksum(report["log"]) == fingerprint, "unrecovered transcript")
        known[fingerprint] = report["log"]
    return known[fingerprint]


def timing(branch, ids):
    """Whole-arm times once per job. Credits are per call and phase, not per root."""
    ledger = credit.verify_branch(branch)
    summary = branch["summary"]
    outcomes = {c["id"]: c["status"] for c in branch["results"] if c["id"] in ids}
    return dict(arm_us=round(summary["duration_seconds"] * 1e6),
                entry_us=round(summary["entry_match_seconds"] * 1e6),
                outcomes=outcomes, ledger=ledger)


def arm_record(key, old, new, hits):
    ids = {case["id"] for case, *_ in hits}
    before = unique(old["results"], lambda c: c["id"])
    rows = []
    for case, phase, i, path, receipt, obj in hits:
        name = case["id"]
        prev = origin(old, before[name], phase, i)
        curr = origin(new, case, phase, i, obj)
        check_receipt(receipt, curr)
        changed = None if prev is None else {k: v for k, v in prev.items() if v != curr[k]}
        rows.append(dict(input=name, phase=phase, index=i, path=list(path),
                         target=curr, changed_from=changed, receipt=receipt))
    return dict(key=list(key), previous=timing(old, ids), current=timing(new, ids), probes=rows)


def collect(previous, current, stored=None):
    endpoints = [credit.extract(f) for f in (previous, current)]
    (left, prior, old, _), (right, now, new, _) = endpoints
    check_policies(left["policies"], right["policies"])
    check(old.keys() == new.keys() and prior["manifest_sha256"] != now["manifest_sha256"],
          "same archive or different C population")
    jobs = defaultdict(set)
    drivers = {}
    for k, (facts, _) in sorted(new.items()):
        fields = ("entry", "function", "source_sha256", "main_sha256", "entry_sha256", "bind_sha256", "limits")
        row = [facts[f] for f in fields]
        check(row == [old[k][0][f] for f in fields], "different C invocation")
        drivers[k] = digest(row)
        jobs[(*k[:2], facts["entry"])].add(k[2])
    # A previously printed byte string is useful only if its digest matches
    # the new receipt. Distinct goals often print the same list of axioms.
    known = dict(stored or {})
    if stored is None:
        for name in ("entry-dependencies", "credit-declarations"):
            for report in read(credit.EVIDENCE / (name + ".json"))["reports"].values():
                if report["status"] == "compiled":
                    known[checksum(report["log"])] = report["log"]
    arms, inventory, audits = [], [], {}
    for (suite, task, driver), ids in jobs.items():
        paths = [(f if driver == "C" else credit.pair.callback_folder(f)) / suite / task
                 for f in (previous, current)]
        reports = [read(p / "report.json") for p in paths]
        for arm in credit.pair.ARMS:
            key = (suite, task, arm)
            files = [Path(r["branches"][arm]["report"]) for r in reports]
            check(all(p.resolve().is_relative_to(d) for p, d in zip(files, paths)), "foreign arm report")
            stamps = [sha(p) for p in files]
            inventory.append([key, stamps])
            branch = read(files[1])
            check({c["id"] for c in branch["results"]} == ids, "missing calls")
            hits = list(scan(branch))
            if hits:
                group = arm_record(key, read(files[0]), branch, hits)
                for case, _, _, _, receipt, _ in hits:
                    fingerprint = receipt["preflight"]["audit_sha256"]
                    check(stored is None or fingerprint in known, "missing stored transcript")
                    audits[fingerprint] = transcript(case, receipt, known)
                group.update(report_sha256=stamps, drivers={r["input"]: drivers[suite, task, r["input"]]
                                                           for r in group["probes"]})
                arms.append(group)
    return dict(schema=SCHEMA, calls=len(new), report_pairs=len(inventory),
                archives=[dict(manifest_sha256=m["manifest_sha256"], callbacks_sha256=m["callbacks_sha256"],
                               binary_sha256=f["binary_sha256"]) for f, m, *_ in endpoints],
                drivers_sha256=digest(sorted(drivers.items())), reports_sha256=digest(inventory),
                arms=arms, audits=audits)


def summarize(data):
    """Sum each touched arm once. No retry or entry time is inferred from an absent charge."""
    check(data["schema"] == SCHEMA and not re.search(r'"/|[a-zA-Z]:\\\\|/Users/|/home/|/tmp/|/private/',
                                                    json.dumps(data)), "schema or absolute path")
    groups = unique(data["arms"], lambda a: tuple(a["key"]))
    check(len(groups) <= data["report_pairs"] and len(data["archives"]) == 2
          and data["archives"][0]["manifest_sha256"] != data["archives"][1]["manifest_sha256"],
          "archive inventory")
    calls, changes, phases, costs = set(), Counter(), Counter(), Counter()
    transcripts, compilers, outcomes = set(), set(), Counter()
    times = {name: Counter() for name in ("previous", "current")}
    for (suite, task, arm), g in groups.items():
        rows = unique(g["probes"], lambda r: (r["input"], r["phase"], r["index"], tuple(r["path"])))
        ids = {k[0] for k in rows}
        check(ids == g["drivers"].keys() and ids and arm in credit.pair.ARMS
              and len(g["report_sha256"]) == 2
              and all(HASH.fullmatch(x) for x in (*g["report_sha256"], *g["drivers"].values())),
              "arm inventory")
        calls.update((suite, task, name) for name in ids)
        outcomes.update(g["previous"]["outcomes"][n] + "/" + g["current"]["outcomes"][n] for n in ids)
        current_events = {}
        for side, total in times.items():
            s = g[side]
            ledger = s["ledger"]
            events = unique(ledger["events"], lambda e: (e["id"], e["phase"]))
            if side == "current":
                current_events = events
            credit.account(ledger, {k[0] for k in events}, ledger["limit_ms"])
            check(ids == s["outcomes"].keys() and 0 <= s["entry_us"] <= s["arm_us"] + 1, "arm timing")
            total["arm_us"] += s["arm_us"]
            if any(r["phase"] == "entry" for r in rows.values()):
                total["entry_match_us"] += s["entry_us"]
            for (name, phase), event in events.items():
                if any(r["input"] == name and r["phase"] == ("positive" if phase == "retry" else phase)
                       for r in rows.values()):
                    total[phase + "_charged_ms"] += event["cost_ms"]
        charges = defaultdict(list)
        for (name, phase, index, path), row in rows.items():
            check(type(index) is int and index >= 0 and (
                (phase == "entry" and path == (index,)) or
                (phase == "positive" and path[:2] == ("original_decision", "proof"))), "probe location")
            target, changed = row["target"], row["changed_from"]
            receipt = row["receipt"]
            check_receipt(receipt, target)
            fingerprint = receipt["preflight"]["audit_sha256"]
            log = data["audits"][fingerprint]
            check(checksum(log) == fingerprint and _outside(log) == receipt["outside"],
                  "different audit transcript")
            transcripts.add(fingerprint)
            compilers.add(receipt["compiler_sha256"])
            if changed is None:
                changes["unmatched"] += 1
            else:
                check(all(target[k] != v for k, v in changed.items()), "spurious change")
                changes.update(changed.keys())
                if "roots" in changed or "body" in changed:
                    changes["changed_root"] += 1
            cost = row["receipt"]["preflight"]["cost_ms"]
            billed = "retry" if "credit_attempt" in path else phase
            phases[phase] += 1
            costs[phase] += cost
            charges[name, billed].append(cost)
        for key, entries in charges.items():
            # Both the outer and inner timers round up to whole milliseconds.
            check(key in current_events and sum(entries) <= current_events[key]["cost_ms"] + len(entries) - 1
                  and current_events[key].get("saved_ms", 0) <= 0, "unpaid or refunded preflight")
    check(len(calls) <= data["calls"] and transcripts == data["audits"].keys()
          and len(compilers) <= 1, "affected inputs or compiler")
    return dict(affected_calls=len(calls), affected_arms=len(groups), probes=phases, probe_ms=costs,
                call_arm_transitions=outcomes, changes=changes,
                affected_arm_totals=times, evidence_sha256=digest(data))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence", type=Path)
    parser.add_argument("--previous", type=Path)
    parser.add_argument("--current", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--audit", action="store_true")
    mode.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if args.audit:
        result = read(args.evidence)
        check(result["summary"] == summarize(result["evidence"]), "changed accounting")
    else:
        if not args.previous or not args.current:
            parser.error("supply --previous and --current")
        stored = read(args.evidence)["evidence"]["audits"] if args.verify else None
        data = collect(args.previous.resolve(), args.current.resolve(), stored)
        result = dict(evidence=data, summary=summarize(data))
        if args.verify:
            check(result == read(args.evidence), "different archived evidence")
        else:
            with args.evidence.open("x") as f:
                json.dump(result, f, sort_keys=True, separators=(",", ":"))
                f.write("\n")
    print(json.dumps(result["summary"], indent=2))


if __name__ == "__main__":
    main()
