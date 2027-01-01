"""Check the first access against the admitted heap without changing verdicts.

The only admitted prefix is an unconditional dereference of a pointer parameter,
before any other action. Distinguish foreign, absent and unspecified bytes.
Both native arms must confirm the same action. See paper/theory/FramedAccess.v.
"""

import argparse
import csv
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

from pycparser import c_ast as c
from pycparser import c_parser

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from spectest.concrete_memory import Memory
from spectest.core import (
    _find_function_spec,
    qcp_annotations,
    run_job,
    source_with_local_includes,
    specialize_entry_source,
)
from tools.benchmark.effects_comparison import check, qcp_data, read, sha, unique

PANEL = ROOT / "benchmark/comparison/views/legacy.csv"
ARMS = ("inline", "modular")
MISSING = {"missing_read_permission", "missing_write_permission"}


def blank(match):
    return re.sub(r"[^\n]", " ", match[0])


def implementation(source):
    """Erase contract syntax while keeping native line and column numbers."""
    return re.sub(r"/\*.*?\*/", blank, source, flags=re.DOTALL)


def first_access(source, function):
    """Recover the operation from C, independently of diagnostic text."""
    unit = implementation(source)
    if any(t in unit for t in ("#", "\\", "//")):
        return None
    try:
        tree = c_parser.CParser().parse(unit)
    except c_parser.ParseError:
        return None
    if len(tree.ext) != 1 or not isinstance(tree.ext[0], c.FuncDef):
        return None
    fn = tree.ext[0]
    args = fn.decl.type.args
    if fn.decl.name != function or not fn.body.block_items or not args:
        return None
    # No VLA bounds or other effects on function entry.
    if any(
        not isinstance(a, c.Decl)
        or not isinstance(
            a.type.type if isinstance(a.type, c.PtrDecl) else a.type, c.TypeDecl
        )
        for a in args.params
    ):
        return None
    stmt = fn.body.block_items[0]
    op = "read"
    if (
        isinstance(stmt, c.Decl)
        and isinstance(stmt.type, c.TypeDecl)
        and not stmt.storage
    ):
        access = stmt.init
    elif isinstance(stmt, c.Return):
        access = stmt.expr
    elif (
        isinstance(stmt, c.Assignment)
        and stmt.op == "="
        and isinstance(stmt.rvalue, c.Constant)
    ):
        op, access = "write", stmt.lvalue
    elif (
        isinstance(stmt, c.Assignment)
        and stmt.op == "="
        and isinstance(stmt.lvalue, c.UnaryOp)
        and stmt.lvalue.op == "*"
        and isinstance(stmt.lvalue.expr, c.ID)
        and isinstance(stmt.rvalue, c.BinaryOp)
        and stmt.rvalue.op in {"+", "-", "*", "&", "|", "^"}
        and isinstance(stmt.rvalue.right, c.Constant)
        and stmt.rvalue.right.type == "int"
    ):
        # A pure address and an integer constant require no heap access.
        # The write follows the sole load. Reject a second lvalue base.
        access = stmt.rvalue.left
        if not isinstance(access, c.UnaryOp) or not isinstance(access.expr, c.ID):
            return None
        if access.expr.name != stmt.lvalue.expr.name:
            return None
    else:
        return None
    if not (
        isinstance(access, c.UnaryOp)
        and access.op == "*"
        and isinstance(access.expr, c.ID)
    ):
        return None
    name = access.expr.name
    param = next((a for a in args.params if a.name == name), None)
    if (
        not param
        or not isinstance(param.type, c.PtrDecl)
        or param.type.quals
        or param.type.type.quals
        or not isinstance(param.type.type.type, c.IdentifierType)
    ):
        return None
    ctype = " ".join(param.type.type.type.names)
    line = access.expr.coord.line
    # sac columns are zero based. Do not infer an address from pretty-printed terms.
    star = re.search(
        r"\*\s*$", unit.splitlines()[line - 1][: access.expr.coord.column - 1]
    )
    if star:
        return {
            "operation": op,
            "parameter": name,
            "type": ctype,
            "line": line,
            "column": star.start(),
        }


def read_obstruction(access, entry, spec):
    """Identify a legal first-byte counterexample for a scalar read."""
    if access["operation"] != "read":
        return None
    addr = entry["args"].get(access["parameter"])
    if type(addr) is not int:
        return None
    if not entry["memory"] and addr == 0 and re.match(r"\s*Require\s+emp\s+Ensure\b", spec):
        return "absent"
    if not re.match(
        r"\s*Require\s+undef_data_at\s*\(\s*" + re.escape(access["parameter"])
        + r"\s*,\s*" + re.escape(access["type"]) + r"\s*\)\s+Ensure\b", spec
    ):
        return None
    if addr > 0 and entry["memory"] == [{"address": addr, "value": None, "type": access["type"]}]:
        return "unspecified"
    return None


def witness(access, entry, case, *, obstruction=None):
    """Corroborate a source-level first access with a typed entry and fault."""
    obs, search = case["instance"], case["memory_search"]
    error = case["executor_error"]
    fault = ("uninitialized_read" if obstruction == "unspecified"
             else f"missing_{access['operation']}_permission")
    if not (
        access["operation"] in ("read", "write")
        and case["status"] == case["executor_reported_status"] == "CRASH"
        and case["returncode"] == 1
        and case["architecture_bits"] in (32, 64)
        and case["scope"] == "execution"
        and case["precondition_result"] == "SAT"
        and case["execution_completed"] is False
        and case["arguments"] == entry["args"]
        and case["reason"] == error["fault_code"] == fault
        and (error["line"], error["column"]) == (access["line"], access["column"])
        and case["vc_results"]
        == case["resource_transfers"]
        == case["sampling_events"]
        == case["abstraction_events"]
        == []
        and obs["final_memory"] is None
        and not obs.get("external_calls")
        and obs["return_count"] == 0
        and obs["entry_branch"] == 1
        and obs["predicate_unfolds"] == 0
        and search["fixed"]
        and search["memory_scope"] == "caller"
        and search["plan"]["cells"] == entry["memory"]
    ):
        return None
    addr = entry["args"].get(access["parameter"])
    if obstruction:
        memory = Memory.from_binding(case["architecture_bits"], entry["memory"])
        if (access["operation"] == "read" and search.get("exact_memory_match") is True
                and memory.matches(obs["initial_memory"]) and not search.get("caller_frame")):
            return {**access, "address": addr, "read_obstruction": obstruction,
                    "architecture_bits": memory.bits}
        return None
    if obs["initial_memory"] != []:
        return None
    if type(addr) is not int or addr <= 0 or not search.get("caller_frame"):
        return None
    memory = Memory.from_binding(case["architecture_bits"], entry["memory"])
    frame = memory.check_frame(obs)
    check(
        frame == search["caller_frame"] and len(frame) == len(entry["memory"]),
        "different frame",
    )
    for cell in frame:
        if cell["address"] == addr and cell["type"] == access["type"]:
            if cell["value"] is None and access["operation"] == "read":
                return None
            return {**access, **cell, "frame_cells": len(frame)}


def certificate(work, point, *, include_reads=False):
    name = point["id"]
    report = read(work / "report.json")
    function = report["function"]
    entry = read(work / "inputs" / name / "entry.json")
    source_path = Path(point["source"])
    source = source_path.read_text()
    # Explicit empty ownership is independent of the postcondition.
    spec = _find_function_spec(source, function)
    if len(list(qcp_annotations(source, include_line=True))) != 1:
        return None
    generated, _ = specialize_entry_source(
        source, function, {}, argument_bindings=entry["args"]
    )
    # Only erase resolved, annotation-only headers. Reject macro definitions,
    # missing headers and any other code that could change the first action.
    job = read(work / "job.json")
    roots = tuple(map(Path, job["qcp"].get("include_dirs", ())))
    expanded = source_with_local_includes(source_path, roots, ordered=True)
    plain = re.sub(r'^\s*#include\s*"[.\w/-]+"', blank, generated, flags=re.MULTILINE)
    if implementation(expanded).split() != implementation(plain).split():
        return None
    access = first_access(plain, function)
    if not access:
        return None
    obstruction = read_obstruction(access, entry, spec.body) if include_reads else None
    if not obstruction and not re.match(r"\s*Require\s+emp\s+Ensure\b", spec.body):
        return None
    receipts = []
    for arm in ARMS:
        path = Path(report["branches"][arm]["report"])
        check(
            path.resolve().is_relative_to(work) and path.parent.name == arm,
            "branch path",
        )
        data = read(path)
        case = unique(data["results"], lambda r: r["id"])[name]
        unit = path.parent / "native/artifacts" / name / "input.c"
        check(
            unit.resolve().is_relative_to(work)
            and unit == Path(case["generated_source"])
            and unit.read_text() == generated
            and sha(unit) == case["generated_source_sha256"]
            and data["function"] == function
            and data["source"] == point["source"]
            and unit.with_name("executor.json") == Path(case["stdout"]),
            "specialized unit",
        )
        raw = read(Path(case["stdout"]))
        native = raw["spec_test"]
        check(
            raw["fileName"] == str(unit)
            and raw["functionName"] == function
            and native["schema"] == "sac-spec-test/v1"
            and native["execution_strategy"] == case["execution_strategy"] == arm
            and native["architecture_bits"] == case["architecture_bits"]
            and native["overall"] == case["status"]
            and not native["limit_reason"]
            and native["precondition_result"] == case["precondition_result"]
            and native["completed"] == case["execution_completed"]
            and raw["errormessage"] == case["executor_error"]
            and all(
                native[k] == case[k]
                for k in (
                    "scope",
                    "vc_results",
                    "resource_transfers",
                    "sampling_events",
                    "abstraction_events",
                )
            )
            # Native scalar addresses are decimal strings. In the admitted
            # prefix the only nonempty initial heap has unspecified values.
            and native["instance"]["initial_memory"] == [
                dict(cell, address=str(cell["address"]))
                for cell in case["instance"]["initial_memory"]
            ]
            and all(
                native["instance"][k] == case["instance"][k]
                for k in (
                    "entry_branch",
                    "predicate_unfolds",
                    "final_memory",
                    "return_count",
                )
            )
            and not native["instance"].get("external_calls"),
            "unconfirmed native fault",
        )
        receipts.append(witness(access, entry, case, obstruction=obstruction))
    check(receipts[0] == receipts[1], "different access witnesses")
    return receipts[0]


def variants(source, function):
    """Hold implementation bytes fixed. Use the declared parent for controls only."""
    meta = read(source.parent.parent / "manifest.json")
    base = meta["baseline"]
    check(re.fullmatch(r"[\w:]+", base), "parent id")
    parent = read(source.parents[2] / base.replace(":", "_") / "manifest.json")
    good = ROOT / parent["files"]["qcp"]["path"]
    check(
        parent["id"] == base
        and parent["implementation_id"] == meta["implementation_id"]
        and good.resolve().is_relative_to(ROOT)
        and sha(good) == parent["files"]["qcp"]["sha256"]
        and sha(source) == meta["files"]["qcp"]["sha256"],
        "parent source",
    )
    original, accepted = source.read_text(), good.read_text()
    old = _find_function_spec(original, function)
    new = _find_function_spec(accepted, function)
    check(
        original[: old.start] == accepted[: new.start]
        and original[old.end :] == accepted[new.end :],
        "changed implementation",
    )

    def boundary(text, spec):
        positions = list(re.finditer(r"\bEnsure\b", text[spec.start : spec.end]))
        check(len(positions) == 1, "ambiguous contract")
        return spec.start + positions[0].start()

    hybrid = accepted[: boundary(accepted, new)] + original[boundary(original, old) :]
    return {"original": original, "parent_require": hybrid, "parent": accepted}


def controls(work, destination, ids, binary_sha):
    job = read(work / "job.json")
    check(sha(Path(job["qcp"]["binary"])) == binary_sha, "control executor")
    job["binds"] = [b for b in job["binds"] if b["id"] in ids]
    results = {}
    for mode, text in variants(Path(job["source"]), job["function"]).items():
        folder = destination / mode
        folder.mkdir(parents=True)
        source = folder / "control.c"
        source.write_text(text)
        job["source"] = str(source)
        path = folder / "job.json"
        path.write_text(json.dumps(job))
        report = run_job(path, folder / "run")
        check(report["provenance"]["binary_sha256"] == binary_sha, "control binary")
        cases = unique(report["results"], lambda r: r["id"])
        check(cases.keys() == ids, "missing control")
        results[mode] = {
            "source_sha256": sha(source),
            "inputs": {
                key: {
                    "status": q["status"],
                    "same_entry": q["same_entry"],
                    **{a: q[a]["auto_status"] for a in ARMS},
                    **{a + "_reason": q[a]["reason"] for a in ARMS},
                }
                for key, q in cases.items()
            },
        }
    return results


def audit(run, panel, scratch=None):
    summary = read(run / "summary.json")
    binary = summary["binary_sha256"]
    check(
        summary["native_inputs_sha256"] is None
        and binary
        == read(panel.with_suffix(".json"))["costs"]["latest"]["binary_sha256"],
        "coverage provenance",
    )
    records, meta = qcp_data(run / "runs", binary)
    check(meta["memory_scope"] == "caller", "missing caller capture")
    points = unique(records, lambda r: r["id"])
    with panel.open() as stream:
        rows = list(csv.DictReader(stream))
    unique(rows, lambda r: (r["pair_id"], r["case_id"]))
    check(
        points.keys() == {"entry_" + r["qcp_input_id"] for r in rows},
        "coverage inventory",
    )
    for row in rows:
        point = points["entry_" + row["qcp_input_id"]]
        check(
            all(
                row[k] == point[k]
                for k in ("main_sha256", "entry_sha256", "body_sha256")
            )
            and all(
                row["latest_" + k] == point[k]
                for k in (
                    "paired",
                    "inline",
                    "modular",
                    "inline_reason",
                    "modular_reason",
                )
            ),
            "published entry or verdict",
        )
    found, reads, selected = {}, {}, defaultdict(set)
    for key, p in points.items():
        if p["paired"] != "CRASH" or p["same_entry"] is not True:
            continue
        if (
            p["inline_reason"] not in MISSING | {"uninitialized_read"}
            or p["modular_reason"] != p["inline_reason"]
        ):
            continue
        proof = certificate(run / "runs" / p["task"], p, include_reads=True)
        if proof:
            record = {
                "source": str(Path(p["source"]).resolve().relative_to(ROOT)),
                "capture": (
                    run / "runs" / p["task"] / "inputs" / key / "entry.json"
                ).read_text(),
                **proof,
                **{
                    k: p[k]
                    for k in (
                        "task",
                        "main_sha256",
                        "entry_sha256",
                        "source_sha256",
                        "inline_reason",
                    )
                },
            }
            if "read_obstruction" in proof:
                reads[key] = record
            else:
                found[key] = dict(record, permission="FAIL")
                selected[p["task"]].add(key)
    covered = [r for r in rows if "entry_" + r["qcp_input_id"] in found]
    result = {
        "schema": "tespec-first-access/v1",
        "panel_sha256": sha(panel),
        "binary_sha256": binary,
        "pairs": len(rows),
        "inputs": len(records),
        "original": Counter(r["latest_paired"] for r in rows),
        "permission_pairs": len(covered),
        "native": Counter(r["cn"] for r in covered),
        "adapted": Counter(r["adapted"] for r in covered),
        "witnesses": found,
        "read_obstructions": reads,
    }
    if scratch is not None:
        scratch.mkdir(parents=True)
        result["controls"] = {
            task: controls(run / "runs" / task, scratch / task, ids, binary)
            for task, ids in selected.items()
        }
    return result


def verify_panel(folder):
    """Rebuild the public witness counts and every source/entry/control join."""
    from hashlib import sha256

    report = read(folder / "access.json")
    panel = folder / "legacy.csv"
    with panel.open() as f:
        rows = list(csv.DictReader(f))
    found = report["witnesses"]
    check(
        report["schema"] == "tespec-first-access/v1"
        and report["binary_sha256"]
        == read(panel.with_suffix(".json"))["costs"]["latest"]["binary_sha256"]
        and report["panel_sha256"] == sha(panel)
        and report["pairs"] == len(rows)
        and report["inputs"] == len({r["qcp_input_id"] for r in rows})
        and report["original"] == Counter(r["latest_paired"] for r in rows),
        "wrong access panel",
    )
    affected = [r for r in rows if "entry_" + r["qcp_input_id"] in found]
    check(
        set(found) == {"entry_" + r["qcp_input_id"] for r in affected}
        and len(affected) == report["permission_pairs"]
        and report["native"] == Counter(r["cn"] for r in affected)
        and report["adapted"] == Counter(r["adapted"] for r in affected),
        "unmatched permission evidence",
    )
    reads = report.get("read_obstructions", {})
    extra = [r for r in rows if "entry_" + r["qcp_input_id"] in reads]
    check(not (reads.keys() & found.keys())
          and reads.keys() == {"entry_" + r["qcp_input_id"] for r in extra},
          "unmatched read evidence")
    selected = defaultdict(set)
    counts = Counter()
    obstructions = Counter()
    sources = {}
    for r in affected + extra:
        uid = "entry_" + r["qcp_input_id"]
        w = reads[uid] if uid in reads else found[uid]
        task = w["task"]
        path = (ROOT / w["source"]).resolve()
        check(
            path.is_relative_to(ROOT / "benchmark/programs")
            and sha(path) == w["source_sha256"]
            and path == sources.setdefault(task, path),
            "wrong source",
        )
        entry = json.loads(w["capture"])
        check(
            r["latest_paired"] == "CRASH"
            and r["latest_same_entry"] == "True"
            and r["inline_precondition"] == "SAT"
            and r["latest_complete"] == "False"
            and all(r["latest_" + a + "_reason"] == w["inline_reason"] for a in ARMS)
            and w["main_sha256"] == r["main_sha256"]
            and w["entry_sha256"]
            == r["entry_sha256"]
            == sha256(w["capture"].encode()).hexdigest()
            and entry["args"][w["parameter"]] == w["address"],
            "unmatched access",
        )
        text = path.read_text()
        function = r["qcp_function"]
        spec = _find_function_spec(text, function)
        unit, _ = specialize_entry_source(
            text, function, {}, argument_bindings=entry["args"]
        )
        op = first_access(
            re.sub(r'^\s*#include\s*"[.\w/-]+"', blank, unit, flags=re.MULTILINE),
            function,
        )
        check(op and op == {k: w[k] for k in op}, "different operation")
        if uid in reads:
            obstruction = read_obstruction(op, entry, spec.body)
            check(obstruction and obstruction == w["read_obstruction"]
                  and w["architecture_bits"] in (32, 64)
                  and w["inline_reason"] == ("uninitialized_read" if obstruction == "unspecified"
                                              else "missing_read_permission"),
                  "different read obstruction")
            Memory.from_binding(w["architecture_bits"], entry["memory"])
            obstructions[obstruction] += 1
            continue
        cell = {k: w[k] for k in ("type", "value", "address")}
        check(
            re.match(r"\s*Require\s+emp\s+Ensure\b", spec.body)
            and w["inline_reason"] == f"missing_{w['operation']}_permission"
            and w["permission"] == "FAIL"
            and w["address"] > 0
            and w["frame_cells"] == len(entry["memory"])
            and cell in entry["memory"]
            and (w["operation"] == "write" or w["value"] is not None),
            "different frame",
        )
        counts[w["operation"]] += 1
        selected[task].add(uid)
    check(report["controls"].keys() == selected.keys(), "control inventory")
    controls = defaultdict(Counter)
    for task, ids in selected.items():
        versions = variants(
            sources[task],
            next(
                r["qcp_function"]
                for r in affected
                if "entry_" + r["qcp_input_id"] in ids
            ),
        )
        group = report["controls"][task]
        check(group.keys() == versions.keys(), "altered experiment")
        for name, trial in group.items():
            check(
                sha256(versions[name].encode()).hexdigest() == trial["source_sha256"]
                and trial["inputs"].keys() == ids,
                "different controls",
            )
            for uid, case in trial["inputs"].items():
                check(
                    case["same_entry"] and all(case[a] == case["status"] for a in ARMS),
                    "control agreement",
                )
                if name == "original":
                    check(
                        case["status"] == "CRASH"
                        and all(
                            case[a + "_reason"] == found[uid]["inline_reason"]
                            for a in ARMS
                        ),
                        "different original access",
                    )
                controls[name][case["status"]] += 1
    return {
        "operations": counts,
        "controls": dict(controls),
        **({"read_obstructions": obstructions} if "read_obstructions" in report else {}),
        "other_diagnostics": report["original"]["CRASH"] - len(affected) - len(extra),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path, help="original trusted coverage archive")
    parser.add_argument("--panel", type=Path, default=PANEL)
    parser.add_argument(
        "--controls", type=Path, help="fresh directory for paired control runs"
    )
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = audit(
        args.run.resolve(), args.panel, args.controls and args.controls.resolve()
    )
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
