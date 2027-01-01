"""Follow a frozen binder screen across two C-main studies.

Compare the same input, arm, VC kind and original name, independent of the
decision index or module digest. Structural changes and local VC outcomes
are separate observations. --audit checks the public ledger. --verify also
rebuilds it from the two archives. No mode invokes a compiler.
"""
import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from spectest.certificates import goal_interface
from tools.benchmark import binder_audit as ba, declaration_footprint as df, vc_transitions as vc
from tools.benchmark.effect_study import check, digest, read, sha, unique

SCHEMA = "tespec-binder-followup/v1"


def selection(plan, declarations, credits):
    """Only indices from the first study are identifiers in the frozen ledger."""
    index = df.cohort(credits)
    selected = defaultdict(dict)
    for group, hits in plan.items():
        module = declarations["plan"][group]
        for k in map(tuple, module["keys"]):
            row = index[k]
            for root in set(row["roots"].split()) & hits.keys():
                check(root not in selected[k[:4]], "ambiguous historical root")
                selected[k[:4]][root] = dict(index=k[4], kind=row["kind"], goal=module["goal"],
                                             hits=hits[root]["hits"])
    return dict(selected)


def by_id(rows, name):
    return unique(rows, lambda r: r["id"])[name]


def input_record(folder, key, groups, binary):
    suite, task, name, arm = key
    group = groups[f"{suite}/{task}"]
    path = folder / group["task"]
    job, paired = read(path / "job.json"), read(path / "report.json")
    branch = paired["branches"][arm]
    report = read(Path(branch["report"]))
    prov = report["provenance"]
    check(not branch["itp"].get("model_calls") and prov["binary_sha256"] ==
          paired["provenance"]["binary_sha256"] == binary, key)
    check(group["paired"]["job_sha256"] == paired["provenance"]["job_sha256"] ==
          sha(path / "job.json"), "job")
    point, bind = by_id(group["inputs"], name), by_id(job["binds"], name)
    capture = path / "inputs" / name
    check(point["capture"] == "ok" and sha(capture / "main.c") == point["main_sha256"]
          and sha(capture / "entry.json") == point["entry_sha256"]
          and read(capture / "entry.json") == {k: bind[k] for k in ("args", "memory")}, key)
    case = by_id(report["results"], name)
    resolved = by_id(read(Path(report["resolved_binds"])), name)
    check(all(resolved.get(k) == value for k, value in bind.items())
          and resolved["values"] == case["bindings"] and resolved["args"] == case["arguments"]
          and resolved["types"] == case["type_bindings"] and resolved["spec"] == case["spec"],
          "different resolved bind")
    check(sha(Path(job["source"])) == point["source_sha256"]
          and sha(Path(report["source"])) == prov["source_sha256"]
          and sha(Path(case["generated_source"])) == case["generated_source_sha256"]
          and case["execution_strategy"] == arm and report["function"] == job["function"], key)
    inputs = dict(function=job["function"], main=point["main_sha256"], entry=point["entry_sha256"],
                  source=point["source_sha256"], prepared=prov["source_sha256"],
                  included=prov["included_source_sha256"], generated=case["generated_source_sha256"],
                  bind=digest(bind), resolved=digest(resolved), abi=digest(case["target_layout"]),
                  memory=digest(sorted(case["instance"]["initial_memory"], key=digest)))
    return inputs, case, prov


def root_record(root, body, query):
    try:
        hits = sorted(ba.unbound(body, strict=True))
    except (ValueError, ba.Unsupported, ba.JobError, RecursionError):
        hits = None
    return dict(name=root, statement=digest(body), hits=hits, query=query)


def snapshot(folder, selected, before=None):
    run = read(folder / "run.json")
    binary = run["binary_sha256"]
    groups = unique(read(folder / "manifest.json"), lambda g: g["task"])
    decisions = vc.inventory(vc.records(folder, wanted=selected))
    cases = []
    for key, targets in sorted(selected.items()):
        inputs, case, prov = input_record(folder, key, groups, binary)
        goal, context = vc.context(prov, case)
        raw = Path(case["vc"]["files"]["goal"]).read_bytes()
        definitions = ba.original_definitions(raw)
        interface = {name for label, name in goal_interface(raw.decode()) if label == "proof_of_" + name}
        queries = {}
        for i, item in enumerate(case["vc_results"]):
            d = decisions.get((*key, i))
            check(bool(d) == bool(item.get("auto_decision")), "incomplete decision")
            for root in item["proof_roots"]:
                check(root in interface and root not in queries, "ambiguous VC attribution")
                queries[root] = dict(index=i, kind=item["kind"], line=item.get("line"),
                                     status=item["status"], local=d["local"] if d else None,
                                     certificate=d["certificate"] if d else None,
                                     proof=d["proof"] if d else "", path=digest(item["path"]))
        wanted = targets.keys() & interface
        if before is not None:
            wanted |= interface - set(before[key]["interface"])
        rows = [root_record(n, definitions[n], queries.get(n)) for n in sorted(wanted)]
        cases.append(dict(key=key, inputs=inputs, goal=goal, context=context,
                          interface=sorted(interface), roots=rows, arm_status=case["test_result"]))
    return json.loads(json.dumps(dict(binary=binary, manifest=sha(folder / "manifest.json"), cases=cases)))


def indexed(study):
    return unique(study["cases"], lambda c: tuple(c["key"]))


def measure(before, after, selected):
    baseline, current = indexed(before), indexed(after)
    check(baseline.keys() == current.keys() == selected.keys(), "input inventory")
    screens, outcomes, changes, local = Counter(), Counter(), Counter(), Counter()
    new, missing, queries, checked = [], [], set(), 0
    for key, targets in sorted(selected.items()):
        left, right = baseline[key], current[key]
        check(left["inputs"] == right["inputs"], "different input, capture, binding, source or ABI")
        old = unique(left["roots"], lambda r: r["name"])
        now = unique(right["roots"], lambda r: r["name"])
        added = set(right["interface"]) - set(left["interface"])
        check(old.keys() == targets.keys() and old.keys() <= set(left["interface"])
              and now.keys() == (targets.keys() & set(right["interface"])) | added, "root inventory")
        new.extend([*key, root] for root in sorted(added))
        for root, initial in targets.items():
            prev = old[root]["query"]
            check(initial["goal"] == left["goal"] and old[root]["hits"] == initial["hits"]
                  and prev["index"] == initial["index"] and prev["kind"] == initial["kind"]
                  and prev["status"] == "UNKNOWN", "changed historical attribution")
            queries.add((*key, initial["index"]))
            row = now.get(root)
            q = row and row["query"]
            if not q or q["kind"] != prev["kind"] or q["line"] != prev["line"]:
                reason = ("missing_root" if not row else "missing_query" if not q
                          else "kind_changed" if q["kind"] != prev["kind"] else "location_changed")
                missing.append([*key, root, reason])
                continue
            same = row["statement"] == old[root]["statement"]
            check(not same or row["hits"] == initial["hits"], "inconsistent screen")
            check(same or left["goal"] != right["goal"], "inconsistent module")
            changes["same" if same else "rewritten"] += 1
            screens["unparsed" if row["hits"] is None else "flagged" if row["hits"] else "clear"] += 1
            outcomes[q["status"]] += 1
            local[q["local"] or "native_only"] += 1
            if q["proof"]:
                check(q["certificate"] == "KERNEL_CHECKED" and re.fullmatch("[0-9a-f]{64}", q["proof"]),
                      "missing kernel receipt")
                checked += int(q["status"] == q["local"] == "VALID")
    return dict(inputs=len({k[:3] for k in selected}), queries=len(queries),
                roots=sum(map(len, selected.values())), statements=dict(changes), screen=dict(screens),
                vc_status=dict(outcomes), auto_local=dict(local), kernel_valid=checked,
                missing=missing, new_roots=new)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("evidence", nargs="?", type=Path)
    p.add_argument("--declarations", type=Path, default=ba.DEFAULT)
    p.add_argument("--binders", type=Path, default=ROOT / "paper/evidence/credit-binders.json")
    p.add_argument("--before", type=Path)
    p.add_argument("--after", type=Path)
    modes = p.add_mutually_exclusive_group(required=True)
    for name in ("plan", "run", "verify", "audit"):
        modes.add_argument("--" + name, action="store_true")
    args = p.parse_args()
    if not args.audit and not (args.before and args.after):
        p.error("supply --before and --after study directories")
    if not args.plan and not args.evidence:
        p.error("supply an evidence file")
    credits, decl = read(df.CREDITS), read(args.declarations)
    check(df.summarize(decl, credits) == decl["summary"], "declaration audit")
    if not args.audit:
        plan, _ = ba.selection(args.before, decl, credits)
    if not args.plan:
        audit = read(args.binders)
        check(ba.summarize(audit, decl, credits) == audit["summary"], "binder audit")
        check(args.audit or audit["plan"] == plan, "historical screen")
        plan = audit["plan"]
    selected = selection(plan, decl, credits)
    if not args.audit:
        before = snapshot(args.before, selected)
        after = snapshot(args.after, selected, indexed(before))
    if args.plan or args.run:
        summary = measure(before, after, selected)
        if args.run:
            data = dict(schema=SCHEMA, reference=digest(audit), before=before, after=after, summary=summary)
            with args.evidence.open("x") as out:
                json.dump(data, out, separators=(",", ":"))
                out.write("\n")
    else:
        data = read(args.evidence)
        check(data["schema"] == SCHEMA and data["reference"] == digest(audit)
              and data["before"]["manifest"] == credits["run"]["manifest_sha256"], "audit reference")
        check(args.audit or (data["before"] == before and data["after"] == after), "changed archive")
        summary = measure(data["before"], data["after"], selected)
        check(summary == data["summary"], "follow-up counts")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
