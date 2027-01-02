"""Compare Auto's two diagnostic receipts with independent first-access and VC replays.

Only --coverage reads production outputs. The offline check reconstructs the
expected claims and proof programs from published evidence without invoking
Rocq, either executor or a C compiler. CRASH stays a separate outcome.
"""

import argparse
import csv
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from spectest import auto_safety as safety
from spectest.core import specialize_entry_source
from tools.benchmark import access_audit as access, access_proof, safety_witnesses
from tools.benchmark.effects_comparison import check, qcp_data, read, sha, unique


def canonical(obj):
    # Keep false distinct from byte zero, and integers distinct from floats.
    return json.dumps(obj, sort_keys=True, allow_nan=False)


def access_claim(w, function):
    """Control for verify_panel's unconditional first action, never a production rule."""
    access_proof.statement(w)  # This independent replay admits only four-byte int and uint.
    entry = json.loads(w["capture"])
    source = (ROOT / w["source"]).read_text()
    unit, _ = specialize_entry_source(source, function, {}, argument_bindings=entry["args"])
    plain = re.sub(r'^\s*#include\s*"[.\w/-]+"', access.blank, unit, flags=re.MULTILINE)
    fn, = access.c_parser.CParser().parse(access.implementation(plain)).ext
    # For this restricted prefix the parameters and any local being initialized are live.
    slots = len(fn.decl.type.args.params) + isinstance(fn.body.block_items[0], access.c.Decl)
    p = w["address"]
    raw = w.get("read_obstruction") == "unspecified"
    witness = dict(read=w["operation"] == "read", raw=raw,
                   spans=[[p, p + 4, False]] if raw else [],
                   start=p, end=p + 4, byte=p, private_slots=slots)
    return dict(kind="denied_access", reason=w["inline_reason"], witness=witness,
                assumptions=[], source_sha256=safety.digest(unit),
                goal_sha256=safety.digest(safety.HEADER),
                program_sha256=safety.digest(safety.access_program(witness)))


def vc_claim(w):
    program, layout = safety.proof(w["root"], w["cells"])
    check(layout == w["layout"] and safety.digest(program) == w["program_sha256"],
          "original proof program")
    return dict(kind="safety_vc", reason=safety.FAULT, assumptions=[safety.PARAMETER],
                witness={k: w[k] for k in ("index", "root", "cells", "layout")},
                source_sha256=w["specialized_sha256"], goal_sha256=w["original_goal_sha256"],
                program_sha256=w["program_sha256"])


def reference(folder, evidence):
    """Join only by the captured QCP input. Keep repeated CN pairs in the counts."""
    series = folder.name
    panel = folder / "legacy.csv"
    with panel.open() as stream:
        rows = list(csv.DictReader(stream))
    access.verify_panel(folder)
    roots = evidence / (series + "-safety.json")
    safety_witnesses.verify_diagnostics(folder, roots)
    proofs = read(evidence / (series + "-access.json"))
    original = read(folder / "access.json")
    views = original["witnesses"] | original["read_obstructions"]
    vcs = read(roots)["witnesses"]
    check(proofs["panel_sha256"] == sha(panel) and proofs["assumptions"] == []
          and proofs["access_sha256"] == sha(folder / "access.json")
          and proofs["subjects"].keys() == views.keys()
          and read(panel.with_suffix(".json"))["qcp_settings"]["architecture_bits"] == 32,
          "independent access proof")
    identity = {k: proofs[k] for k in ("compiler_sha256", "prelude_sha256")}
    check(all(re.fullmatch("[0-9a-f]{64}", value) for value in identity.values())
          and all(w["prelude_sha256"] == identity["prelude_sha256"] for w in vcs.values()),
          "different proof contexts")
    expected = {}
    for row in rows:
        if row["latest_paired"] != "CRASH":
            continue
        key = "entry_" + row["qcp_input_id"]
        check(key in vcs or key in views, (key, "no independent witness"))
        claim = vc_claim(vcs[key]) if key in vcs else access_claim(views[key], row["qcp_function"])
        rec = dict(schema="tespec-safety-evidence/v1", **claim, **identity)
        check(rec == expected.setdefault(key, rec)
              and all(row["latest_" + arm] == "CRASH" and
                      row["latest_" + arm + "_reason"] == rec["reason"] for arm in access.ARMS),
              "conflicting diagnostics")
    check(expected.keys() == views.keys() | vcs.keys(), "diagnostic inventory")
    return rows, expected


def paired_receipt(point, branches):
    """Both views of each receipt must agree. No diagnostic on a functional verdict."""
    item = None
    for arm in access.ARMS:
        case, view = branches[arm][point["id"]], point[arm]
        check(case["id"] == point["id"] and case["execution_strategy"] == arm
              and case["status"] == view["auto_status"] == view["status"] == point["status"] == "CRASH"
              and case["reason"] == view["reason"] and point["same_entry"] is True,
              "different stops")
        receipt = case.get("safety_evidence")
        check(isinstance(receipt, dict)
              and receipt["reason"] == case["reason"]
              and receipt["source_sha256"] == case["generated_source_sha256"]
              and canonical(receipt) == canonical(view.get("safety_evidence"))
              and (item is None or canonical(receipt) == canonical(item)), "different receipts")
        if receipt["kind"] == "denied_access":
            native = read(Path(case["stdout"]))["spec_test"]
            request = native["instance"]["denied_access"]
            witness = safety.denied(request, case["reason"], native["architecture_bits"])
            check(native["execution_strategy"] == arm
                  and canonical(request) == canonical(case["instance"]["denied_access"])
                  and canonical(witness) == canonical(receipt["witness"]), "active footprint")
        item = receipt
    return item


def collect(run, rows, binary, *, inspect=None):
    summary = read(run / "summary.json")
    check(summary["native_inputs_sha256"] is None and summary["binary_sha256"] == binary,
          "coverage executor")
    records, meta = qcp_data(run / "runs", binary)
    points = unique(records, lambda r: r["id"])
    check(meta["memory_scope"] == "caller"
          and points.keys() == {"entry_" + row["qcp_input_id"] for row in rows},
          "coverage population")
    for row in rows:
        p = points["entry_" + row["qcp_input_id"]]
        check(all(row[k] == p[k] for k in ("main_sha256", "body_sha256", "entry_sha256"))
              and all(row["latest_" + k] == p[k] for k in
                      ("paired", "inline", "modular", "inline_reason", "modular_reason")),
              "different coverage row")
    result = {}
    for task in sorted({p["task"] for p in records if p["paired"] == "CRASH"}):
        work = run / "runs" / task
        report = read(work / "report.json")
        branches = {}
        for arm in access.ARMS:
            path = Path(report["branches"][arm]["report"])
            check(path.resolve().is_relative_to(work.resolve()) and path.parent.name == arm,
                  "foreign branch")
            branches[arm] = unique(read(path)["results"], lambda r: r["id"])
        for point in report["results"]:
            key = point["id"]
            if points[key]["paired"] == "CRASH":
                receipt = paired_receipt(point, branches)
                result[key] = receipt if inspect is None else inspect(
                    work, report, point, branches, receipt
                )
    return result


def publication(panel, rows, expected, receipts):
    check(expected and receipts.keys() == expected.keys(), "missing or extra Auto receipts")
    for key, record in receipts.items():
        check(canonical(record) == canonical(expected[key]), (key, "unmatched Auto evidence"))
    binary = read(panel.with_suffix(".json"))["costs"]["latest"]["binary_sha256"]
    pairs = Counter(receipts["entry_" + row["qcp_input_id"]]["kind"]
                    for row in rows if row["latest_paired"] == "CRASH")
    return dict(schema="tespec-paired-denials/v1", panel_sha256=sha(panel), binary_sha256=binary,
                scope="Conditional safety evidence only. Paired verdicts are unchanged.",
                paired=Counter(r["latest_paired"] for r in rows), diagnostic_pairs=pairs,
                diagnostic_inputs=Counter(r["kind"] for r in receipts.values()),
                arms_per_input=list(access.ARMS), receipts=receipts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--series", default="boundaries")
    parser.add_argument("--coverage", type=Path)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    if args.write and not args.coverage:
        parser.error("--write requires --coverage")
    folder = ROOT / "benchmark/comparison" / args.series
    panel, evidence = folder / "legacy.csv", ROOT / "paper/evidence"
    path = evidence / (args.series + "-denials.json")
    rows, expected = reference(folder, evidence)
    if args.coverage:
        binary = read(panel.with_suffix(".json"))["costs"]["latest"]["binary_sha256"]
        receipts = collect(args.coverage, rows, binary)
    else:
        receipts = read(path)["receipts"]
    result = publication(panel, rows, expected, receipts)
    if args.write and not path.exists():
        with path.open("x") as stream:
            json.dump(result, stream, indent=2, sort_keys=True)
            stream.write("\n")
    check(canonical(read(path)) == canonical(result), "published denial evidence")
    print("Production reports" if args.coverage else "Offline receipt audit",
          len(receipts), "inputs in both arms,", dict(result["diagnostic_pairs"]), "pairs")


if __name__ == "__main__":
    main()
