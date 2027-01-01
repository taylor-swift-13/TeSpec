"""Refute the first failing QCP safety obligation under explicit stack-layout premises.

The diagnostic is separate from the caller's verdict. The checker constructs
a legal layout and a byte heap for the entire observed path. In the original
goal module it proves the refutation for *all* such layouts. We do not assume
a concrete interpretation of QCP's address parameter or use an unsafe return.
"""

import argparse
import csv
import json
import re
import sys
import time
from collections import Counter
from hashlib import sha256
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from spectest import qcp_import as qcp
from spectest.auto_decide import _audited_program, _verified_assumptions
from spectest.auto_original_arm import _compile_original
from spectest.auto_projection import frozen_goal
from spectest.auto_root_witnesses import root_bodies
from spectest.concrete_memory import Memory
from spectest.core import specialize_entry_source
from spectest.itp_schedule import bind_proof_roots, native_negative_for_test
from spectest.native_obligations import _checked_events, _obligation_artifacts
from tools.benchmark.effects_comparison import MODES, check, qcp_data, read, sha, unique

STORES = {"ptr": "store_ptr", "u32": "store_uint", "i32": "store_int"}
FAULT = "invalid_safety_vc"
PARAMETER = "SimpleC.SL.CNotation.eval_addr_expr"
HEADER = """From SimpleC.Verification Require Import VCPrelude.
Import naive_C_Rules.
Local Open Scope sac.
Local Open Scope Z_scope.
"""

# The witnesses use QCP's big-endian four-byte stores and its own join.
# A failed split, alignment test, range check or parent conversion fails coqc.
RULES = r"""
Module TeSpecAutoDecide.
Definition wrap (m:Mem.mem) : model :=
  @ConAssertion.mk_Lstate naive_C_Rules.sts m (fun _ => True) (fun _ => False).

Lemma combine p q m n :
  Mem.disjoint m n -> p (wrap m) -> q (wrap n) ->
  (p ** q) (wrap (Mem.merge m n)).
Proof.
  intros D X Y. exists (wrap m), (wrap n).
  split; [|now split].
  split; [apply Mem.disjoint_merge_mem_join; exact D|].
  split; [split|]; cbv; tauto.
Qed.

Lemma octet p v : store_byte p v (wrap (Mem.single_byte_mem p v)).
Proof.
  exists v. split; [apply Byte.eqm_refl |].
  split; [reflexivity|]. split; reflexivity.
Qed.

Ltac separate :=
 unfold Mem.disjoint, Mem.merge, Mem.single_byte_mem;
 let i := fresh "i" in intro i;
 repeat lazymatch goal with
 | |- context [Mem.addr_eqb i ?p] =>
   let H := fresh in destruct (Mem.addr_eqb i p) eqn:H;
    [apply Mem.addr_eqb_eq in H; try solve [lia] |]
 | _ => exact I
 end.

Ltac make_heap :=
 lazymatch goal with
 | |- (naive_C_Rules.sepcon ?l ?r) _ =>
   eapply combine; [shelve | make_heap | make_heap]
 | |- naive_C_Rules.store_byte ?p ?v _ => apply octet
 | |- _ =>
   cbv beta zeta delta [naive_C_Rules.store_int naive_C_Rules.store_ptr
      naive_C_Rules.store_uint naive_C_Rules.andp naive_C_Rules.coq_prop];
   split; [split; [first [assumption | vm_compute; repeat split; congruence] |
      vm_compute; repeat split; congruence] |];
   lazymatch goal with |- naive_C_Rules.store_4byte ?p ?v _ =>
     let a := eval vm_compute in (v / 16777216 mod 256) in
     let b := eval vm_compute in (v / 65536 mod 256) in
     let c := eval vm_compute in (v / 256 mod 256) in
     let d := eval vm_compute in (v mod 256) in
     exists a,b,c,d; split; [reflexivity|make_heap]
   end
 end.
"""


def digest(text):
    return sha256(text.encode()).hexdigest()


def first_failure(records):
    """Only a clean prefix can support a safety counterexample."""
    for index, record in enumerate(records):
        if record["status"] == "VALID":
            continue
        check(record["status"] == "INVALID" and record["kind"] == "safety", "open prefix")
        (root,) = record["proof_roots"]
        check(re.fullmatch(r"[A-Za-z_]\w*_safety_wit_\d+", root), "original safety root")
        return index, root
    raise ValueError("no failing safety obligation")


def footprint(path, args, initial):
    """Ground the whole native spatial antecedent against the fixed entry."""
    (part,) = qcp.assertion_parts(path)
    check(not part["ex"].strip() and not part["pure"].strip(), "non-ground path")
    locals_ = qcp.local_bindings(part)
    check(locals_.keys() == args.keys(), "changed local scope")
    by_address = {}
    for name, (address, _) in locals_.items():
        match = re.fullmatch(re.escape(name) + r"_(\d+)_addr", address)
        check(match and address not in by_address, "local address")
        by_address[address] = (name + "_spec_" + match[1], args[name])
    fixed = unique(initial, lambda c: str(c["address"]))
    cells = []
    for item in qcp.split_top(part["spatial"], ";"):
        cell = qcp.spatial(item)
        check(cell["kind"] == "cell" and cell["type"] in STORES, "unsupported storage")
        address = cell["address"]
        if address in by_address:
            place, value = by_address.pop(address)
        else:
            check(address in fixed, "unobserved address")
            entry = fixed.pop(address)
            check(qcp.scalar_type(entry["type"]) == cell["type"], "changed cell type")
            place, value = entry["address"], entry["value"]
        check(type(value) is int and str(value) == cell["value"], "changed cell value")
        cells.append([place, cell["type"], value])
    check(cells and not by_address and not fixed, "incomplete entry footprint")
    return cells


def proof(root, cells):
    """Represent the path once. Conversion checks *every* disjunct of the parent."""
    check(re.fullmatch(r"[A-Za-z_]\w*_safety_wit_\d+", root), "invalid safety root")
    names, fixed, stores = [], [], []
    for place, tag, value in cells:
        if type(place) is int:
            check(0 < place < 2**32 and place % 4 == 0, "unaligned or null storage")
            fixed.append(place)
            address = str(place)
        else:
            check(re.fullmatch(r"[a-zA-Z_]\w*_spec_\d+", place), "invalid address label")
            address = f"a{len(names)}"
            names.append(place)
        check(type(value) is int and tag in STORES, "unsupported word")
        lower = -(2**31) if tag == "i32" else 0
        check(lower <= value < lower + 2**32, "word out of range")
        stores.append(f"naive_C_Rules.{STORES[tag]} {address} ({value})")
    check(
        len(names) == len(set(names)) and len(fixed) == len(set(fixed)),
        "aliased storage",
    )
    check(names and len(cells) <= 16, "layout budget")
    syms = [f"a{i}" for i in range(len(names))]
    labels = " ".join(f'(&("{n}"))' for n in names)
    slots = (p for p in range(4, 2**32, 4) if p not in fixed)
    witness = {name: next(slots) for name in names}
    concrete = " ".join(map(str, witness.values()))
    parameters = " ".join(syms)
    conditions = [rf"CommonAssertion.isvalidptr_int {x} /\ 0 < {x}" for x in syms]
    conditions.extend(
        rf"({x}+4 <= {y} \/ {y}+4 <= {x})"
        for x, y in combinations(syms + [str(n) for n in fixed], 2)
        if x in syms
    )
    bounds = r" /\ ".join(conditions)
    program = rf"""
Definition layout ({parameters} : Z) := {bounds}.
Definition footprint ({parameters} : Z) := {" ** ".join(stores)}.

Lemma checked_0 : forall {parameters}, layout {parameters} ->
  ~ (footprint {parameters} |-- “ False ”).
Proof.
  intros {parameters} HL H. unfold layout in HL.
  repeat match goal with E : _ /\ _ |- _ => destruct E end.
  unfold footprint in H.
  unshelve (eapply H; make_heap); separate.
Qed.

Lemma checked_1 : layout {concrete} /\ ~ (footprint {concrete} |-- “ False ”).
Proof.
  assert (L:layout {concrete}) by
    (vm_compute; repeat split; first [congruence | left; congruence | right; congruence]).
  split; [exact L | apply checked_0; exact L].
Qed.

Lemma checked_2 : layout {labels} -> ~ {root}.
Proof.
  intros L H. apply (checked_0 {labels} L).
  unfold {root} in H. repeat destruct H as [H|H]; exact H.
Qed.
"""
    return _audited_program(RULES, [program], 3), witness


def prove(vc, goal, suffix):
    compiler = {}
    output = _compile_original(
        vc, None, goal, suffix, time.monotonic() + 12, compiler_evidence=compiler
    )
    check(
        _verified_assumptions(output, 3) == [PARAMETER]
        and all(
            f"TESPEC_DECIDE_ROOT {i}\nClosed under the global context\n" in output for i in (0, 1)
        ),
        "unexpected proof assumptions",
    )
    return compiler["qcp_prelude_object_sha256"]


def root_unit(root, body):
    """Reconstruct a declaration in the pinned prelude, never execute a stored script."""
    check(re.fullmatch(r"[A-Za-z_]\w*_safety_wit_\d+", root), "invalid root")
    # Only integers, address constants, stores, separation, falsehood and
    # disjunction. There are no command terminators, comments or tactic terms.
    check(
        len(body) <= 65536
        and "(*" not in body
        and "*)" not in body
        and re.fullmatch(
            r'(?:[\s()&#\d-]|"[\w]+_spec_\d+"|Int|UInt|Ptr|INT_MIN|INT_MAX|'
            r"\|->|\|--|\*\*|“|”|False|\\/)+",
            body,
        ),
        "unsupported root syntax",
    )
    return HEADER + f"Definition {root} := {body}.\n"


def replay(runtime, witness):
    """Check the published root alone. Full provenance also requires --coverage."""
    vc = {
        "files": {"goal": "input_goal.v"},
        "qcip_root": str(runtime.resolve()),
        "coq_dependencies": [],
        "generated_coq_dependencies": [],
        "runtime_dependencies": [],
    }
    root = witness["root"]
    goal = root_unit(root, witness["body"])
    program, _ = proof(root, witness["cells"])
    return prove(vc, goal.encode(), program)


def verify_arm(work, arm, report, point, entry):
    key = point["id"]
    path = Path(report["branches"][arm]["report"])
    check(path.resolve().is_relative_to(work.resolve()) and path.parent.name == arm, key)
    data = read(path)
    case = unique(data["results"], lambda row: row["id"])[key]
    unit = path.parent / "native/artifacts" / key / "input.c"
    function = report["function"]
    source = Path(point["source"]).read_text()
    specialized, _ = specialize_entry_source(
        source, function, case["bindings"], argument_bindings=entry["args"]
    )
    check(
        case["arguments"] == entry["args"]
        and Path(case["generated_source"]) == unit
        and unit.read_text() == specialized
        and Path(case["stdout"]) == unit.with_name("executor.json"),
        "entry specialization",
    )
    raw = read(Path(case["stdout"]))
    native = raw["spec_test"]
    records = case["vc_results"]
    target = case["target_layout"]
    check(
        data["function"] == raw["functionName"] == function
        and native["schema"] == "sac-spec-test/v1"
        and native["vc_semantics"] == "path-vc/v1"
        and native["result_semantics"] == "three-valued-conjunction/v1"
        and native["execution_strategy"] == case["execution_strategy"] == arm
        and native["precondition_result"] == case["precondition_result"] == "SAT"
        and native["overall"] == case["executor_reported_status"] == "FAIL"
        and native["test_result"] == case["test_result"] == "FAIL"
        and native["scope"] == case["scope"] == "execution"
        and native["completed"] is True
        and not native["limit_reason"]
        and native["vc_results"] == records
        and not native["instance"].get("external_calls")
        and native["resource_transfers"] == native["abstraction_events"] == []
        and native["sampling_events"] == []
        and _checked_events(case, native, function)
        and target["memory_rules"] == "naive_C_Rules"
        and target["architecture_bits"] == 32
        and target["byte_order"] == "big"
        and target["pointer_size"] == 4,
        "unexpected native execution",
    )
    initial = [
        {"address": int(c["address"]), "value": int(c["value"]), "type": c["type"]}
        for c in native["instance"]["initial_memory"]
    ]
    check(
        initial == case["instance"]["initial_memory"]
        and Memory.from_binding(32, entry["memory"]).matches(initial),
        "missing exact entry",
    )
    index, root = first_failure(records)
    owners = bind_proof_roots(function, records, _obligation_artifacts(case, raw))
    check(
        owners.get("proof_of_" + root) == index and native_negative_for_test(case, records, owners),
        "unverified native owner",
    )
    cells = footprint(records[index]["path"], entry["args"], initial)
    program, layout = proof(root, cells)
    goal = frozen_goal(case, target)
    body = root_bodies(goal, [root])[root]
    return {
        "index": index,
        "root": root,
        "body": body,
        "declaration_sha256": digest(root_unit(root, body)),
        "cells": cells,
        "layout": layout,
        "source_sha256": point["source_sha256"],
        "specialized_sha256": case["generated_source_sha256"],
        "original_goal_sha256": sha256(goal).hexdigest(),
        "program_sha256": digest(program),
        "prelude_sha256": prove(case["vc"], goal, program),
    }


def selected(rows):
    """Count pairs separately from original QCP inputs. Never filter on CN outcomes."""
    unique(rows, lambda r: (r["pair_id"], r["case_id"]))
    subset = {}
    for row in rows:
        if not any(row["latest_" + a + "_reason"] == FAULT for a in MODES[:2]):
            continue
        check(
            row["latest_same_entry"] == "True"
            and all(row["latest_" + m] == "CRASH" for m in MODES)
            and all(row["latest_" + a + "_reason"] == FAULT for a in MODES[:2]),
            "nonmatching safety arms",
        )
        key = "entry_" + row["qcp_input_id"]
        facts = {k: row[k] for k in ("main_sha256", "body_sha256", "entry_sha256")}
        check(facts == subset.setdefault(key, facts), "conflicting input digests")
    return subset


def collect(run, binary, rows):
    summary = read(run / "summary.json")
    check(
        summary["native_inputs_sha256"] is None and binary == summary["binary_sha256"],
        "binary",
    )
    records, meta = qcp_data(run / "runs", binary)
    check(meta["memory_scope"] == "caller", "caller capture")
    points = unique(records, lambda r: r["id"])
    check(
        points.keys() == {"entry_" + r["qcp_input_id"] for r in rows},
        "input population",
    )
    for row in rows:
        point = points["entry_" + row["qcp_input_id"]]
        check(
            all(row[k] == point[k] for k in ("main_sha256", "body_sha256", "entry_sha256"))
            and all(
                row["latest_" + k] == point[k] for k in (*MODES, "inline_reason", "modular_reason")
            )
            and row["latest_same_entry"] == str(point["same_entry"]),
            "panel row",
        )
    result = {}
    for key, facts in sorted(selected(rows).items()):
        point = points[key]
        work = run / "runs" / point["task"]
        report = read(work / "report.json")
        entry = read(work / "inputs" / key / "entry.json")
        left, right = (verify_arm(work, arm, report, point, entry) for arm in MODES[:2])
        check(left == right, (key, "different original safety obligations"))
        result[key] = {**facts, **left}
    return result


def evidence(panel, rows, witnesses):
    subjects = selected(rows)
    check(witnesses.keys() == subjects.keys() and witnesses, "missing or extra proof")
    for key, w in witnesses.items():
        check(all(w[k] == v for k, v in subjects[key].items()), "witness assignment")
        program, layout = proof(w["root"], w["cells"])
        check(
            w["layout"] == layout
            and w["program_sha256"] == digest(program)
            and w["declaration_sha256"] == digest(root_unit(w["root"], w["body"])),
            "proof program",
        )
    affected = [r for r in rows if "entry_" + r["qcp_input_id"] in subjects]
    return {
        "schema": "tespec-safety-layout/v1",
        "scope": "first_invalid_safety_under_valid_disjoint_local_layout",
        "parameter": PARAMETER,
        "panel_sha256": sha(panel),
        "binary_sha256": read(panel.with_suffix(".json"))["costs"]["latest"]["binary_sha256"],
        "inputs": len(subjects),
        "pairs": len(affected),
        "arms_per_input": list(MODES[:2]),
        "native": Counter(r["cn"] for r in affected),
        "adapted": Counter(r["adapted"] for r in affected),
        "witnesses_sha256": digest(json.dumps(witnesses, sort_keys=True)),
        "witnesses": witnesses,
    }


def diagnostic_partition(rows, access, roots):
    """Join the independently checked evidence. Count repeated pairs only here."""
    check(access["panel_sha256"] == roots["panel_sha256"]
          and access["binary_sha256"] == roots["binary_sha256"], "different safety run")
    cases = {}
    for group, entries in (("foreign", access["witnesses"]),
                           ("read", access["read_obstructions"]),
                           ("safety_vc", roots["witnesses"])):
        check(not cases.keys() & entries.keys(), "multiple explanations")
        for key, w in entries.items():
            kind = group if group != "read" else w["read_obstruction"]
            cases[key] = (kind, w)
    diagnostics = [r for r in rows if r["latest_paired"] == "CRASH"]
    check(cases.keys() <= {"entry_" + r["qcp_input_id"] for r in diagnostics},
          "safety proof without diagnostic")
    counts = Counter()
    by_port = {}
    for row in diagnostics:
        kind, receipt = cases.get("entry_" + row["qcp_input_id"], ("unexplained", None))
        if receipt is not None:
            check(all(receipt[k] == row[k] for k in ("main_sha256", "entry_sha256")),
                  "safety capture")
        counts[kind] += 1
        by_port.setdefault(kind, Counter())[row["adapted"]] += 1
    return {"pairs": len(diagnostics), "explained_inputs": len(cases),
            "categories": counts, "adapted": by_port}


def verify_diagnostics(folder, path):
    """Check published receipts and their disjointness, without a fresh compilation."""
    panel = folder / "legacy.csv"
    with panel.open() as stream:
        rows = list(csv.DictReader(stream))
    roots = read(path)
    check(roots == evidence(panel, rows, roots["witnesses"]), "safety receipts")
    return diagnostic_partition(rows, read(folder / "access.json"), roots)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=ROOT)
    parser.add_argument("--series", default="conditions")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--runtime", type=Path, help="check the published roots in this QCP runtime")
    mode.add_argument(
        "--coverage", type=Path, help="replay both arms from the original C driver run"
    )
    parser.add_argument("--write", action="store_true", help="create evidence after full replay")
    args = parser.parse_args()
    if args.write and not args.coverage:
        parser.error("--write requires --coverage")
    panel = args.data / "benchmark/comparison" / args.series / "legacy.csv"
    output = args.data / "paper/evidence" / (args.series + "-safety.json")
    with panel.open() as stream:
        rows = list(csv.DictReader(stream))
    if args.coverage:
        binary = read(panel.with_suffix(".json"))["costs"]["latest"]["binary_sha256"]
        witnesses = collect(args.coverage, binary, rows)
    else:
        witnesses = read(output)["witnesses"]
    result = evidence(panel, rows, witnesses)
    if args.write and not output.exists():
        with output.open("x") as stream:
            json.dump(result, stream, indent=2, sort_keys=True)
            stream.write("\n")
    check(read(output) == result, "safety receipts")
    if args.runtime:
        for witness in witnesses.values():
            replay(args.runtime, witness)
    print(
        "Rocq replay" if args.coverage else "Rocq roots" if args.runtime else "Receipt audit only",
        result["inputs"],
        "inputs",
        result["pairs"],
        "pairs",
    )


if __name__ == "__main__":
    main()
