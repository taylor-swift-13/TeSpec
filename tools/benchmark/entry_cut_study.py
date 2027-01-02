"""Audit modular entry assertions without executing a driver or invoking Rocq.

Pass OUTPUT --previous OLD/final --current NEW/final to extract portable
receipts. Add --verify to compare with the archives, or use OUTPUT --audit
to check the cohort, proof accounting and public totals without the archives.
"""

import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from spectest import auto_entry_cut as cut, core, instance
from spectest.concrete_memory import Memory
from spectest.itp_schedule import bind_proof_roots
from spectest.run_certificates import _decision_binding
from tools.benchmark import credit_study, next_study, paired_admissions, vc_transitions as vc
from tools.benchmark.effect_study import check, digest, read, sha, unique
from tools.benchmark.effects_comparison import check_prepared_source
from tools.benchmark.entry_recovery import checked_entry
from tools.benchmark.transfer_evidence import proof

SCHEMA = "tespec-entry-cuts/v1"
BLOCK = "unresolved_call_permission"
CAPTURE = ("source_sha256", "main_sha256", "entry_sha256", "bind_sha256")


def blocked(case):
    return (case.get("status") == "UNKNOWN" and case.get("reason") == BLOCK
            and case.get("execution_strategy") == "modular"
            and case.get("execution_completed") is False
            and case.get("precondition_result") == "SAT"
            and case.get("instance", {}).get("entry_confirmed") is True
            and case.get("memory_search", {}).get("fixed") is True)


def cohort(folder):
    # Check the complete driver inventory and paired Require receipts, then
    # retain only interrupted runs and all accepted or abandoned proposals.
    audit = paired_admissions.audit(folder)
    selected = set()

    def proposed(case):
        return "entry_cut" in case or any("cut_attempt" in a
                                         for a in case.get("entry_match", {}).get("attempts", []))

    for key, _, case in vc.cases(folder):
        if blocked(case) or proposed(case):
            selected.add(key)
    for path in folder.glob("fallback/*/*/report.json"):
        for branch in read(path)["branches"].values():
            check(not any(map(proposed, read(Path(branch["report"]))["results"])),
                  "entry cut outside a C capture")
    return audit, selected


def capture(folder, key):
    suite, task, name, arm = key
    work = folder / suite / task
    pair, job = read(work / "report.json"), read(work / "job.json")
    bind = unique(job["binds"], lambda r: r["id"])[name]
    row = unique(pair["results"], lambda r: r["id"])[name]
    point = unique(read(work / "drivers.json")["inputs"], lambda r: r["id"])[name]
    check(row["same_entry"] is True and row["replay"] == "CAPTURE"
          and sha(Path(job["source"])) == point["source_sha256"], key)
    if pair["provenance"]["source_sha256"] != point["source_sha256"]:
        check_prepared_source(job, pair)
    return (read(Path(pair["branches"][arm]["report"])), bind,
            {**{f: point[f] for f in CAPTURE[:-1]}, "bind_sha256": digest(bind),
             "function": job["function"]})


def native(case):
    raw = Path(case["stdout"]).read_text()
    initial = core._executor_result(raw, case["returncode"], case["vc"],
                                    expected_strategy="modular", expected_vcs=(True,) * 3)
    instance.check_observation(initial, raw, case["generated_inputs"])
    check(initial["instance"] == case["instance"], "changed physical observation")
    return {**case, **initial}


def staged(report, physical, attempt):
    """Only relocate #include and -I prefixes of the checked layout tree."""
    prefix = re.escape(str(Path(report["job"]).parents[1] / "layout") + "/")

    def source(text):
        return re.sub(r'(?m)^([ \t]*#[ \t]*include[ \t]*")' + prefix, r'\1$LAYOUT/', text)

    flags = tuple(re.sub("^-I" + prefix, "-I$LAYOUT/", arg) for arg in cut._command(physical))
    return source(Path(attempt["original_source"]).read_text()), source(cut._source(physical)), flags


def decisions(case, provenance):
    """Authenticate every transition from native status to final Auto status."""
    raw = read(Path(case["stdout"]))["spec_test"]
    records = raw["vc_results"]
    goal, context = vc.context(provenance, case)
    route = case["auto_route"]
    receipts = unique(route["results"], lambda r: r["vc_index"])
    check(set(receipts) == {i for i, r in enumerate(records) if r["status"] == "UNKNOWN"},
          "missing or extra refinement")
    if receipts:
        binding = _decision_binding(case)
        check(binding and route["proof_root_vc_indices"] == binding[1]
              and route["parent_coverage"] and sha(Path(case["stdout"])) == route["executor_sha256"],
              "changed VC ownership")
    items = []
    for i, (src, dst) in enumerate(zip(records, case["vc_results"], strict=True)):
        method, program = "native", ""
        if i in receipts:
            receipt = receipts[i]
            artifact = Path(receipt["artifact"])
            check(sha(artifact) == receipt["sha256"] and read(artifact)["input"]["vc"] == src,
                  "changed VC receipt")
            state = vc.parent_status(case, dst, receipt)
            if state == "UNKNOWN":
                method = "open"
            elif receipt["certificate"] == "KERNEL_CHECKED":
                method = "kernel"
                program = proof(case, raw, i, goal)["program_sha256"]
            else:
                check(state == "VALID", "invalid transfer")
                method = "solver"
        else:
            check(src == dst and src["status"] == "VALID", "changed native decision")
        items.append(dict(kind=src["kind"], roots=src["proof_roots"], method=method,
                          **({"program_sha256": program} if program else {})))
    return dict(goal_sha256=goal, context_sha256=context, vcs=items,
                inventory_sha256=digest(items))


def compare(before, after, bind):
    """Replay only the receipt checks. The blocked arm has no printed goal file."""
    name = bind["id"]
    old, case = [unique(r["results"], lambda c: c["id"])[name] for r in (before, after)]
    check(blocked(old) and not old.get("entry_cut"), "unmatched baseline")
    check(all(old.get(k) == case.get(k) for k in (
        "spec", "arguments", "bindings", "type_bindings", "externals", "generated_inputs",
        "target_layout", "instance", "memory_search", "preconditions",
    )) and case["arguments"] == bind["args"], "changed bound entry")
    full = Memory.from_binding(case["architecture_bits"], bind["memory"])
    cells = case["instance"]["initial_memory"]
    heap = Memory.from_binding(full.bits, Memory.observed_cells(cells))
    check(full.caller_frame(cells) == case["memory_search"].get("caller_frame", []),
          "changed caller frame")
    prior, attempt = [c["entry_match"]["attempts"][-1] for c in (old, case)]
    entry = checked_entry(name, attempt)
    previous = checked_entry(name, prior)
    check(entry and all(entry[k] == previous[k] for k in ("original_goal", "roots", "proof"))
          and all(c["entry_match"]["status"] == "MATCHED" for c in (old, case))
          and all(a["reason"] == "exact_bound_heap" for a in (prior, attempt))
          and attempt["execution_source"] == case["generated_source"], "changed Require")
    original = unique(read(Path(after["native_report"]))["results"], lambda c: c["id"])[name]
    check(original["vc"]["manifest"] == attempt["original_manifest"], "wrong entry origin")
    marker = case.get("entry_cut")
    physical = marker["physical"] if marker else case
    raw = read(Path(physical["stdout"]))
    base = native(old)
    cmd = physical["command"]
    path = Path(cmd[cmd.index("--coq-output-dir") + 1]) / "manifest.json"
    manifest = dict(read(path), manifest=str(path))
    check(blocked(base) and old["vc_results"] == base["vc_results"]
          and raw["fileName"] == physical["generated_source"] == manifest["source"]
          and raw["functionName"] == before["function"] == after["function"] == manifest["function"]
          and manifest["target_layout"] == case["target_layout"] and manifest["case_id"] == name
          and raw["preconditions"] == case["preconditions"]
          and raw["errormessage"]["fault_code"] == BLOCK
          and raw["spec_test"] == read(Path(old["stdout"]))["spec_test"]
          and physical["reason"] == BLOCK and physical["status"] == "UNKNOWN",
          "changed physical interruption")
    check(staged(before, old, prior) == staged(after, physical, attempt),
          "changed physical source or flags")
    physical = {**base, **physical, "vc": manifest}
    plan = cut._prepare(original, physical, attempt["proof"], 0)
    result = dict(status=case["status"], physical_sha256=physical["generated_source_sha256"],
                  physical_vcs=len(base["vc_results"]), interruption_sha256=digest(raw["spec_test"]),
                  entry_goal_sha256=entry["original_goal"], entry_proof_sha256=entry["proof"])
    if marker:
        replay = native(case)
        roots = cut._validate(original, physical, replay, plan, heap)
        check("cut_attempt" not in attempt and marker["vc_index"] == 0
              and marker["entry_goal_sha256"] == entry["original_goal"]
              and marker["physical_stdout_sha256"] == sha(Path(physical["stdout"]))
              and marker["proof_roots"] == roots
              and marker["goal_sha256"] == case["vc"]["immutable_sha256"]["goal"],
              "unbound assertion")
        return dict(result, action="accepted", cut_sha256=case["generated_source_sha256"],
                    **decisions(case, after["provenance"]))
    check(blocked(case) and case["vc_results"] == old["vc_results"], "lost failed execution")
    trial = attempt.get("cut_attempt")
    if trial and trial.get("source"):
        path = Path(trial["source"])
        check(path.read_text() == plan.source and path != Path(case["generated_source"]),
              "changed rejected assertion")
        result["cut_sha256"] = sha(path)
        if trial.get("execution_reason") == BLOCK:
            stopped = read(Path(trial["stdout"]))
            check(stopped["fileName"] == str(path) and stopped["errormessage"]["fault_code"] == BLOCK
                  and stopped["spec_test"]["completed"] is False
                  and stopped["spec_test"]["instance"] == raw["spec_test"]["instance"],
                  "changed failed attempt")
            result["discarded_vcs"] = len(stopped["spec_test"]["vc_results"])
    else:
        check(not Path(case["generated_source"]).parents[1].joinpath("cut/input.c").exists(),
              "unreported assertion")
    return dict(result, action="discarded" if trial else "unchanged")


def build(previous, current):
    (left, old), (right, new) = map(cohort, (previous, current))
    check(left["binary_sha256"] == right["binary_sha256"] and old == new, "entry cut cohort")
    rows = []
    for key in sorted(old):
        before, bind, fields = capture(previous, key)
        after, other, fresh = capture(current, key)
        check(bind == other and fields == fresh and before["vc_policy"] == after["vc_policy"],
              "changed C main or policy")
        rows.append(dict(key=list(key), **fields, **compare(before, after, bind)))
    return dict(schema=SCHEMA, binary_sha256=left["binary_sha256"],
                previous=left["manifest_sha256"], current=right["manifest_sha256"], rows=rows)


def baseline(manifest):
    references = (next_study.BASELINE, next_study.SNAPSHOT, *next_study.DELTAS)
    ref, = [p for p in references if p.is_file() and read(p)["run"]["manifest_sha256"] == manifest]
    panel, _, _ = next_study.published(sha(ref))
    return panel["fixed"]["binary_sha256"], {
        (r["suite"], r["task"], r["input"], "modular"): {f: r[f] for f in (*CAPTURE, "function")}
        for r in panel["inputs"] if r["entry"] == "C" and r["repeat"]["same_entry"] is True
        and r["repeat"]["modular_reason"] == BLOCK
    }


def summarize(data, *, table=None):
    binary, expected = baseline(data["previous"])
    rows = unique(data["rows"], lambda r: tuple(r["key"]))
    check(data["schema"] == SCHEMA and data["binary_sha256"] == binary
          and data["current"] != data["previous"] and rows.keys() == expected.keys()
          and not re.search(r'"/|[a-zA-Z]:\\\\|/Users/|/home/|/tmp/', json.dumps(data)),
          "unmatched public cohort")
    counts, others, kinds = Counter(), Counter(), Counter()
    for key, row in rows.items():
        check(all(row[k] == v for k, v in expected[key].items()), "different captured main")
        action = row["action"]
        items = row.get("vcs", [])
        check(action in ("accepted", "discarded", "unchanged")
              and bool(items) == (action == "accepted")
              and type(row["physical_vcs"]) is int and row["physical_vcs"] >= 0
              and all(re.fullmatch("[0-9a-f]{64}", val)
                      for r in (row, *items) for k, val in r.items() if k.endswith("_sha256")),
              "invalid cut action or digest")
        counts[action] += 1
        if items:
            check(items[0]["kind"] == "entailment" and any(r["kind"] == "return" for r in items),
                  "missing cut or return")
            check(row["inventory_sha256"] == digest(items) and row["cut_sha256"] != row["physical_sha256"]
                  and row["goal_sha256"] != row["entry_goal_sha256"], "changed VC inventory")
            counts["cut_" + items[0]["method"]] += 1
            roots = ["proof_of_" + s for item in items for s in item["roots"]]
            bind_proof_roots(row["function"],
                             [dict(kind=r["kind"], proof_roots=r["roots"]) for r in items],
                             dict(interface_roots=roots, all_interface_roots=roots))
            for i, item in enumerate(items):
                check(item["method"] in {"native", "solver", "kernel", "open"}
                      and ("program_sha256" in item) == (item["method"] == "kernel")
                      and item["roots"], "invalid proof classification")
                if i:
                    others[item["method"]] += 1
                    kinds[item["kind"]] += 1
        passed = bool(items) and all(r["method"] != "open" for r in items)
        check(row["status"] == ("PASS" if passed else "UNKNOWN"), "incomplete transfer")
        counts[row["status"]] += 1
        if table is not None:
            table.append(dict(zip(("suite", "task", "input", "arm"), key),
                              action=action, status=row["status"], vcs=len(items)))
    return dict(arms=len(rows), results=counts, other_vcs=others, other_kinds=kinds,
                receipts_sha256=digest({k: v for k, v in data.items() if k != "summary"}))


if __name__ == "__main__":
    credit_study.run_cli(__doc__, ("previous", "current"), build, summarize)
