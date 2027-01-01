"""Audit additional lexical body Require queries in a paired C-main archive.

Ordinary admissions retain their own denominator. Count a compilation only
when its kernel receipt survives, even if the subsequent replay failed.
Unrecorded retries and failed compiler invocations cannot be counted.
"""

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from dataclasses import replace
from functools import cache
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from spectest import auto_bound_entry as entry
from spectest import body_witness, core
from spectest.concrete_memory import Memory
from spectest.concrete_search import project_entry
from spectest.instance import check_observation
from tools.benchmark import paired_admissions as admissions
from tools.benchmark.effect_study import check, collect, digest, read, sha, unique

SCHEMA = "tespec-body-entries/v1"
ARMS = admissions.ARMS
IDENTITY = ("source_sha256", "main_sha256", "entry_sha256", "bind_sha256")


def _observe(source, case, arm, memory, *, replay=False):
    """Read the archived executor output, including the pre-extension entry."""
    text = (source.parent / "executor.json").read_text()
    raw = json.loads(text)
    manifest = (
        Path(case["vc"]["manifest"])
        if replay
        else Path(case.get("body_entry", {}).get("selected_manifest", source.parent / "vc/manifest.json"))
    )
    vc = read(manifest)
    check(
        manifest.parent.parent == source.parent
        and raw["file"] == vc["source"] == str(source)
        and vc["case_id"] == case["id"]
        and vc["function"] == case["vc"]["function"],
        "executor source",
    )
    # The discarded first run has an executor trace but no retained exit code.
    # Decode its entry without inferring a program verdict.
    trace = raw["spec_test"]
    check(
        trace["overall"] != "ERROR"
        and trace["execution_strategy"] == arm
        and (replay or trace["limit_reason"] == arm + "_unbound_annotation"),
        "body trigger",
    )
    verdict = dict(trace, status=trace["overall"], execution_completed=trace["completed"])
    check_observation(verdict, text, [])
    check(
        verdict["target_layout"] == vc["target_layout"] == case["target_layout"]
        and verdict["precondition_result"] == "SAT"
        and verdict["instance"]["entry_branch"]
        and memory.matches(verdict["instance"]["initial_memory"])
        and (not replay or verdict["instance"]["entry_branch"] == case["instance"]["entry_branch"]),
        "selected entry heap",
    )
    return {"vc": vc}


def _sources(job, bound, case, body, memory, projected, binary):
    """Recreate all three sources from the staged unit and the two binding maps."""
    path, fn = Path(job["source"]), job["function"]
    source = core.read_source_text(path)
    root = Path(job["qcp"].get("qcip_root") or core.bundled_qcip_root())
    headers = [path.parent, *(root / d for d in job["qcp"].get("include_dirs", []))]
    sig = core.source_with_local_includes(path, headers, primary_source=source)
    unit = core._bind_externals(source, fn, bound.externals)
    scope = body_witness._scope(unit, fn, bound, core._extern_logic_signatures(sig))
    check(scope, "independent body scope")
    proposal, types = scope
    annotation, _ = core.prepared_guard_activation(job, binary)
    hidden = body["bindings"]
    check(
        proposal.spec == body["spec"]
        and hidden.keys() == types.keys()
        and all(map(body_witness._closed, hidden.values())),
        "body scope",
    )
    proposal = replace(proposal, values=proposal.values | hidden)

    def specialize(b):
        return core.specialize_entry_source(
            unit,
            fn,
            b.values,
            b.spec,
            type_bindings=b.types,
            signature_source=sig,
            argument_bindings=b.arguments,
        )

    def compare(text, location):
        expected = core._relocate_strategy_includes(text, path) + annotation
        check(expected.encode() == Path(location).read_bytes(), "entry specialization")

    original, name = specialize(bound)
    if projected:
        compare(original, projected["original_source"])
        original, name = project_entry(
            unit,
            core._find_function_spec(unit, fn, bound.spec),
            fn,
            bound,
            sig,
            memory,
            [],
            entry="__tespec_bound",
            replay_layout=case["target_layout"],
        )
    compare(original, body.get("selected_source", case["generated_source"]))
    compare(specialize(proposal)[0], body["original_source"])
    if body["status"] == "MATCHED":
        types = {k: v["type"] if isinstance(v, dict) and "rocq" in v else types[k] for k, v in hidden.items()}
        compare(body_witness.extend(original, fn, name, (types, hidden), sig), case["generated_source"])
        command = case["command"]
        check(
            command[command.index("--spec") + 1] == name
            and "--input-file=" + case["generated_source"] in command,
            "replay spec",
        )
    return proposal.values


def _program(query, memory, body):
    """Bind the retained proof to the exact captured cells, including addresses."""
    proof = body["proof"]
    sizes = entry._layout_sizes(query["target_layout"])
    terms = entry._closed_terms(query)
    addresses = entry._global_fields(query, memory)
    finite = all(map(entry._finite_data, query["bindings"].values()))
    check(
        sizes == body["layout_premises"]
        and any(
            terms
            + entry._program(
                proof["proof_roots"], memory, sizes, addresses=addresses, finite=finite, extended=extended
            )
            == proof["proof_program"]
            for extended in ((False, True) if finite else (False,))
        ),
        "body proof does not check captured memory",
    )


def _requested(case):
    """An instantiated run cannot silently disappear from the receipt inventory."""
    if "body_entry" in case:
        check(isinstance(case["body_entry"], dict), "invalid body entry")
        return True
    if case.get("generated_source"):
        folder = Path(case["generated_source"]).parent
        if folder.name == "instantiated":
            folder = folder.parent
        check(not (folder / "body-entry/input.c").exists(), "unreported body query")
    return False


def _staged_job(branch, file_hash):
    layout = branch.get("layout") or {}
    native = read(Path(layout["resolved_report"])) if layout.get("resolved_report") else branch
    path = Path(native["job"])
    job = read(path)
    source = (path.parent / job["source"]).resolve()
    provenance = native["provenance"]
    check(
        path == Path(layout.get("job", branch["job"]))
        and source == Path(native["source"]).resolve()
        and file_hash(path) == provenance["job_sha256"]
        and file_hash(source) == provenance["source_sha256"]
        and provenance["binary_sha256"] == branch["provenance"]["binary_sha256"],
        "staged job",
    )
    return dict(job, source=source)


def _arm(branch, arm, case, bound, file_hash):
    body = case.get("body_entry")
    if body is None:
        return {"status": "ABSENT"}
    status = body["status"]
    if "proof" not in body:
        check(
            status == "UNKNOWN" and not body.keys() & {"bindings", "original_manifest"}, "missing body proof"
        )
        if "selected_source" in body:
            check(
                body["selected_source"] == case["generated_source"]
                and file_hash(Path(body["selected_source"]))
                == body["selected_source_sha256"]
                == case["generated_source_sha256"]
                and body["selected_manifest"] == case["vc"]["manifest"],
                "unconfirmed entry",
            )
        return {"status": status}
    check(
        status in ("UNKNOWN", "MATCHED")
        and case["precondition_result"] == "SAT"
        and bound.arguments == case["arguments"]
        and bound.spec == case["spec"]
        and not case["type_bindings"]
        and bound.externals == case.get("externals", {}),
        "selected binding",
    )
    bound = replace(bound, values=case["bindings"])
    memory = Memory.from_binding(case["target_layout"]["architecture_bits"], bound.memory)
    directory = Path(branch["job"]).parent
    job = _staged_job(branch, file_hash)
    fn = branch["function"]
    selected = Path(body.get("selected_source", case["generated_source"]))
    source = Path(body["original_source"])
    path = Path(body["original_manifest"])
    check(
        job["function"] == fn
        and selected.resolve().is_relative_to(directory.resolve())
        and source == selected.parent / "body-entry/input.c"
        and path == source.parent / "vc/manifest.json"
        and file_hash(selected) == body.get("selected_source_sha256", case["generated_source_sha256"]),
        "independent body source",
    )
    match = case.get("entry_match", {})
    attempts = match.get("attempts", [])
    projected = attempts[-1] if attempts and attempts[-1]["reason"] == "exact_bound_heap" else None
    check(not projected or match["status"] == "MATCHED", "unconfirmed ordinary admission")
    bindings = _sources(job, bound, case, body, memory, projected, branch["provenance"]["binary_sha256"])
    executor = read(source.parent / "executor.json")
    check(
        executor["file"] == str(source)
        and executor["spec_test"]["execution_strategy"] == arm
        and executor["spec_test"]["target_layout"] == case["target_layout"]
        and [p["status"] for p in executor["preconditions"]] in (["SAT"], ["UNKNOWN"]),
        "body query",
    )
    query = dict(
        case,
        vc=read(path),
        bindings=bindings,
        generated_source=str(source),
        preconditions=executor["preconditions"],
    )
    evidence = admissions.identity(body, query, directory, fn, file_hash)
    _program(query, memory, body)
    before = _observe(selected, case, arm, memory)
    entry._validate_dependencies(before, query, check_imports=True)
    proof = body["proof"]
    marker = proof["compiler"]["paired_entry"]
    record = {
        "status": status,
        "selected_sha256": file_hash(selected),
        "query_sha256": file_hash(source),
        "goal_sha256": proof["goal_sha256"],
        "witness_sha256": digest([bound.spec, bound.values, body["spec"], body["bindings"]]),
        "request_sha256": marker["request_sha256"],
        "owner": marker["owner"],
        "shared": marker["shared"],
        "evidence_sha256": evidence,
    }
    if projected:
        record["selected_goal_sha256"] = projected["proof"]["goal_sha256"]
    if status == "MATCHED":
        replay = Path(case["generated_source"])
        check(
            replay == selected.parent / "instantiated/input.c"
            and file_hash(replay) == case["generated_source_sha256"]
            and memory.matches(case["instance"]["initial_memory"]),
            "replay source or captured memory",
        )
        after = _observe(replay, case, arm, memory, replay=True)
        entry._validate_dependencies(before, after, check_imports=True)
        record["replay_sha256"] = file_hash(replay)
    return record


def _hex(value):
    return isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value)


def _summary(rows, calls=None):
    total, items, confirmed = Counter(), defaultdict(list), defaultdict(set)
    for key, row in unique(rows, lambda r: tuple(r["key"])).items():
        suite, task, name = key
        check(
            set(row) == {"key", "arms", "same_entry", "input_sha256"}
            and (row["same_entry"] is None or type(row["same_entry"]) is bool)
            and suite in ("qcp", "fe")
            and all(re.fullmatch(r"[\w.-]+", s) for s in key)
            and _hex(row["input_sha256"])
            and set(row["arms"]) == set(ARMS),
            "input identity",
        )
        if calls is not None:
            call = calls[key]
            check(
                call["entry"] == "C"
                and digest([call[k] for k in IDENTITY]) == row["input_sha256"]
                and str(call["after_same_entry"])
                == ("" if row["same_entry"] is None else str(row["same_entry"])),
                key,
            )
        total["inputs"] += 1
        witnesses = []
        for arm, data in row["arms"].items():
            status = data["status"]
            if status == "ABSENT":
                check(data == {"status": status}, "unexpected receipt")
                continue
            total["attempts"] += 1
            matched = status == "MATCHED"
            if "request_sha256" not in data:
                check(data == {"status": "UNKNOWN"}, "missing proof")
                total["attempts_without_proof"] += 1
                continue
            fields = {
                "selected_sha256",
                "query_sha256",
                "goal_sha256",
                "witness_sha256",
                "request_sha256",
                "evidence_sha256",
            }
            if matched:
                fields.add("replay_sha256")
            if "selected_goal_sha256" in data:
                fields.add("selected_goal_sha256")
                check(data["goal_sha256"] != data["selected_goal_sha256"], "same Require proof")
            check(
                status in ("MATCHED", "UNKNOWN")
                and set(data) == fields | {"status", "owner", "shared"}
                and all(_hex(data[k]) for k in fields)
                and len({data["selected_sha256"], data["query_sha256"], data.get("replay_sha256")}) == 3
                and data["owner"] in ARMS
                and data["shared"] is (arm != data["owner"]),
                "invalid body receipt",
            )
            total["matches" if matched else "unconfirmed_proofs"] += 1
            items[suite, task].append(
                admissions.Receipt(
                    name,
                    arm,
                    data["owner"],
                    data["shared"],
                    data["request_sha256"],
                    digest([data["goal_sha256"], data["evidence_sha256"]]),
                    matched,
                )
            )
            witnesses.append(data["witness_sha256"])
        check(any(d["status"] != "ABSENT" for d in row["arms"].values()), "empty body row")
        if len(witnesses) == 2:
            check(len(set(witnesses)) == 1, "different body witnesses")
            total["paired_witnesses"] += 1
        if all(d["status"] == "MATCHED" for d in row["arms"].values()):
            check(row["same_entry"] is True, "different selected entries")
            confirmed[suite, task].add(name)
            total["both_matched"] += 1
    for task, receipts in items.items():
        total.update(admissions.reconcile(receipts, confirmed[task]))
    return dict(total)


def verify(data, calls=None, binary=None, manifest_sha256=None):
    """Reconcile the compact receipts, optionally against the paper's input table."""
    check(
        set(data) == {"schema", "binary_sha256", "manifest_sha256", "captured_inputs", "rows", "total"}
        and data["schema"] == SCHEMA
        and _hex(data["binary_sha256"])
        and _hex(data["manifest_sha256"])
        and type(data["captured_inputs"]) is int
        and data["captured_inputs"] >= len(data["rows"])
        and (binary is None or binary == data["binary_sha256"])
        and (manifest_sha256 is None or manifest_sha256 == data["manifest_sha256"]),
        "run identity",
    )
    if calls is not None:
        check(data["captured_inputs"] == sum(r["entry"] == "C" for r in calls.values()), "input count")
    summary = _summary(data["rows"], calls)
    check(summary == data["total"], "body receipt totals")
    return summary


def audit(folder):
    folder = folder.resolve()
    ordinary = admissions.audit(folder)
    _, points = collect(folder)
    rows, file_hash = [], cache(sha)
    for group in read(folder / "manifest.json"):
        if "fallback" in group:
            continue
        work = folder / group["task"]
        branches = read(work / "report.json")["branches"]
        reports = {a: read(Path(branches[a]["report"])) for a in ARMS}
        cases = {a: unique(r["results"], lambda c: c["id"]) for a, r in reports.items()}
        selected = {
            t["proof"]["compiler"]["paired_entry"]["request_sha256"]
            for report in reports.values()
            for c in report["results"]
            for t in c.get("entry_match", {}).get("attempts", [])
            if "proof" in t
        }
        requested = {c["id"] for report in reports.values() for c in report["results"] if _requested(c)}
        if not requested:
            continue
        for bound in core._job_bind_cases(read(work / "job.json")):
            key = (*group["task"].split("/"), bound.case_id)
            if bound.case_id not in requested:
                continue
            facts, values = points[key]
            arms = {a: _arm(reports[a], a, cases[a][bound.case_id], bound, file_hash) for a in ARMS}
            check(
                all(r.get("request_sha256") not in selected for r in arms.values()),
                "body request also counted as ordinary admission",
            )
            rows.append(
                {
                    "key": list(key),
                    "input_sha256": digest([facts[k] for k in IDENTITY]),
                    "same_entry": values["same_entry"],
                    "arms": arms,
                }
            )
    return {
        "schema": SCHEMA,
        "binary_sha256": ordinary["binary_sha256"],
        "manifest_sha256": ordinary["manifest_sha256"],
        "captured_inputs": ordinary["total"]["inputs"],
        "rows": rows,
        "total": _summary(rows),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    data = audit(args.folder)
    verify(data)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")
    print(json.dumps(data["total"], sort_keys=True))


if __name__ == "__main__":
    main()
