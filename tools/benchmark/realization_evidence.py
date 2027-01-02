"""Link both safety reports to archived C captures and replay their QCP proofs.

With no coverage folder, reconstruct each claim and every proof program from
the publication. --runtime also runs Rocq on closed access lemmas and on the
two declarations extracted from each frozen arithmetic goal. No archived
proof command is ever submitted to Rocq.
"""

import argparse
import json
import re
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from spectest import auto_safety as safety
from spectest.auto_projection import frozen_goal
from spectest.auto_root_witnesses import root_bodies
from spectest.concrete_memory import Memory
from spectest.core import specialize_entry_source
from spectest.safety_access import realization_program
from spectest.safety_obstruction import entry_context
from spectest.safety_prefix import _Prefix, align_layout
from tools.benchmark import access_audit as access
from tools.benchmark import denial_evidence as denial
from tools.benchmark import safety_witnesses
from tools.benchmark.denial_evidence import canonical
from tools.benchmark.effects_comparison import check, read, sha


def inspect(work, report, point, branches, receipt):
    item = None
    key = point["id"]
    for arm in access.ARMS:
        case = branches[arm][key]
        data = read(Path(report["branches"][arm]["report"]))
        source = Path(data["source"]).resolve()
        witness = case["safety_realization"]
        replay = safety._recover(case, report["function"], source)
        goal = None
        context = {}
        if receipt["kind"] == "safety_vc":
            align_layout(replay, receipt["witness"])
            raw = frozen_goal(case, case["target_layout"])
            context = entry_context(case, raw, receipt["witness"]["root"])
            goal = raw.decode()
        check(
            canonical(witness) == canonical(point[arm]["safety_realization"])
            and canonical(replay) == canonical(witness["replay"])
            and canonical(context) == canonical(witness["entry"]),
            "inconsistent realization",
        )
        evidence = dict(
            source=str(source.relative_to(ROOT)),
            goal=goal,
            capture=(work / "inputs" / key / "entry.json").read_text(),
            receipt=witness,
        )
        check(
            item is None or canonical(item) == canonical(evidence),
            "different realizations",
        )
        item = evidence
    return item


def reconstructed(row, evidence, diag):
    """Recover the owned heap from the independent access/VC classification."""
    entry = json.loads(evidence["capture"])
    check(
        safety.digest(evidence["capture"]) == row["entry_sha256"], "different capture"
    )
    mem = Memory.from_binding(32, entry["memory"])
    w = diag["witness"]
    # This panel contains exactly empty and one-cell unspecified access
    # entries and exact arithmetic footprints. Decline other shapes.
    if diag["kind"] == "denied_access":
        check(evidence["goal"] is None, "fabricated access VC")
        if w["raw"]:
            check(
                len(mem.cells) == 1 and mem.cells[w["start"]][1] is None,
                "noninit entry",
            )
        else:
            check(not w["spans"], "nonempty private heap")
        private = mem.snapshot() if w["raw"] else []
        frame = mem.caller_frame(private)
    else:
        check(
            safety.digest(evidence["goal"]) == diag["goal_sha256"],
            "changed original unit",
        )
        private, frame = mem.snapshot(), []
    name = row["qcp_function"]
    path = (ROOT / evidence["source"]).resolve()
    check(path.is_relative_to(ROOT / "benchmark"), "foreign source")
    context = evidence["receipt"]["entry"]
    bindings = {
        k: v for k, v in context.get("bindings", {}).items() if k not in entry["args"]
    }
    unit, _ = specialize_entry_source(
        path.read_text(), name, bindings, argument_bindings=entry["args"]
    )
    check(safety.digest(unit) == diag["source_sha256"], "source or binding changed")
    plain = re.sub(r'^\s*#include\s*"[.\w/-]+"', access.blank, unit, flags=re.MULTILINE)
    (fn,) = access.c_parser.CParser().parse(access.implementation(plain)).ext
    check(fn.decl.name == name, "different function")
    prefix = _Prefix(private, frame)
    op = prefix.run(fn, entry["args"])
    replay = dict(
        operation=op,
        slots=prefix.slots(op.get("address")),
        private=private,
        frame=frame,
        steps=prefix.steps,
    )
    if diag["kind"] == "safety_vc":
        align_layout(replay, w)
        target = w["root"].rsplit("_safety_wit_", 1)[0] + "_precondition_wit_1"
        case = dict(
            preconditions=[dict(goal=target, status="SAT")],
            instance=dict(entry_branch=1),
            arguments=entry["args"],
            bindings=bindings,
        )
        check(
            canonical(entry_context(case, evidence["goal"].encode(), w["root"]))
            == canonical(context),
            "different original binders",
        )
    else:
        check(
            not context
            and len(replay["slots"]) == w["private_slots"]
            and op["address"] == w["start"] == w["byte"] == w["end"] - 4
            and (op["op"] == "read") == w["read"]
            and (op["kind"] == "Uninitialized") == w["raw"],
            "different first action",
        )
    return replay


def arithmetic_goal(unit, root, pre):
    """Only definitions in a restricted integer assertion syntax may be replayed."""
    terms = root_bodies(unit.encode(), [root, pre])
    body = terms[pre]
    check(
        pre == root.rsplit("_safety_wit_", 1)[0] + "_precondition_wit_1"
        and len(body) <= 65536
        and re.fullmatch(r"[\w\s()#:=,~“”&|<>-]+", body),
        "unsupported entry syntax",
    )
    return (
        safety_witnesses.root_unit(root, terms[root]) + f"Definition {pre} := {body}.\n"
    ).encode()


def audit(rows, expected, records, runtime=None):
    check(expected.keys() == records.keys(), "realization population")
    index = {
        "entry_" + r["qcp_input_id"]: r for r in rows if r["latest_paired"] == "CRASH"
    }
    programs, counts = {}, Counter()
    for key, item in records.items():
        diag, receipt = expected[key], item["receipt"]
        for k in (
            "assumptions",
            "goal_sha256",
            "source_sha256",
            "prelude_sha256",
            "compiler_sha256",
        ):
            check(canonical(receipt[k]) == canonical(diag[k]), (key, k))
        replay = reconstructed(index[key], item, diag)
        check(
            receipt["schema"] == "tespec-safety-realization/v1"
            and receipt["diagnostic_sha256"] == diag["program_sha256"]
            and canonical(replay) == canonical(receipt["replay"]),
            (key, "C prefix"),
        )
        counts[replay["operation"].get("kind", "SignedOverflow")] += 1
        batch = tuple(receipt["batch"])
        check(
            key in batch
            and 0 < len(set(batch)) == len(batch) <= 16
            and all(tuple(records[n]["receipt"]["batch"]) == batch for n in batch),
            "broken batch",
        )
        if batch not in programs:
            if diag["kind"] == "safety_vc":
                w = diag["witness"]
                check(batch == (key,), "mixed arithmetic goals")
                context = receipt["entry"]
                program, layout = safety.proof(
                    w["root"], w["cells"], operation=replay["operation"], **context
                )
                check(layout == w["layout"], "changed layout")
                goal = arithmetic_goal(
                    item["goal"], w["root"], context["precondition"]["root"]
                )
                nroots = 3
            else:
                check(
                    all(expected[n]["kind"] == "denied_access" for n in batch),
                    "mixed batch",
                )
                program = realization_program(
                    [records[n]["receipt"]["replay"] for n in batch]
                )
                goal, nroots = safety.HEADER.encode(), len(batch)
            if runtime:
                vc = dict(
                    files={"goal": "Review.v"},
                    qcip_root=str(runtime.resolve()),
                    coq_dependencies=[],
                    generated_coq_dependencies=[],
                    runtime_dependencies=[],
                )
                safety._verify(
                    vc,
                    goal,
                    program,
                    nroots,
                    diag["assumptions"],
                    time.monotonic() + 20,
                )
            programs[batch] = safety.digest(program)
        check(programs[batch] == receipt["program_sha256"], "different proof program")
    return dict(
        inputs=len(records),
        pairs=sum(r["latest_paired"] == "CRASH" for r in rows),
        batches=len(programs),
        causes=counts,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--series", required=True)
    parser.add_argument("--coverage", type=Path)
    parser.add_argument("--runtime", type=Path)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    if args.write and not (args.coverage and args.runtime):
        parser.error("--write requires --coverage and --runtime")
    folder = ROOT / "benchmark/comparison" / args.series
    evidence = ROOT / "paper/evidence"
    path = evidence / (args.series + "-realized.json")
    rows, expected = denial.reference(folder, evidence)
    panel = folder / "legacy.csv"
    previous = evidence / (args.series + "-denials.json")
    diagnostics = read(previous)
    check(
        canonical(denial.publication(panel, rows, expected, diagnostics["receipts"]))
        == canonical(diagnostics),
        "changed diagnostics",
    )
    records = (
        denial.collect(
            args.coverage, rows, diagnostics["binary_sha256"], inspect=inspect
        )
        if args.coverage
        else read(path)["records"]
    )
    stats = audit(rows, expected, records, args.runtime)
    result = dict(
        schema="tespec-paired-realizations/v1",
        diagnostic_sha256=sha(previous),
        scope="Typed countermodels at replayed prefixes. Functional verdicts unchanged.",
        arms=list(access.ARMS),
        summary=stats,
        records=records,
    )
    if args.write and not path.exists():
        with path.open("x") as stream:
            json.dump(result, stream, indent=2, sort_keys=True)
            stream.write("\n")
    check(canonical(read(path)) == canonical(result), "published realization evidence")
    print(stats, "with Rocq" if args.runtime else "offline")


if __name__ == "__main__":
    main()
