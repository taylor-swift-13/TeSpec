"""Diagnose dependence on uninterpreted functions without changing test verdicts.

Given a C-main study and its reverse VC ledger, select open roots in the
admissible Extern fragment. For integer-valued signatures try two total
interpretations, all zero and all one, in both directions. Only a kernel
proof of P(a) and not P(b) for the SAME original root is a witness.
A failed search gives no evidence of independence. Rerun with --check to
rebuild the proofs and compare the complete report on the same toolchain.
"""

import argparse
import csv
import json
import re
import sys
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
from time import monotonic

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from spectest.auto_abstract_context import prepare
from spectest.auto_decide import (
    _audited_program,
    _batch_program,
    _batch_roots,
    _verified_assumptions,
)
from spectest.auto_original_arm import _compile_original
from spectest.heap_encoding import Unsupported
from tools.benchmark.effect_study import check, read, sha, unique
from tools.benchmark.paired_admissions import audit_job
from tools.benchmark.vc_transitions import cases, inventory, records

# Closing the Section quantifies exactly the function variables used by each
# root, in Rocq's dependency order. Read the binders back from the type. Never
# instantiate the universal quantifiers inside the resulting proposition.
_TACTICS = r"""
End TeSpecAbstract.
Ltac constant_result T v :=
  lazymatch T with
  | Z => constr:(v)
  | ?A -> ?B => let t := constant_result B v in constr:(fun _ : A => t)
  end.
Ltac interpret term v :=
  lazymatch type of term with
  | Prop => constr:(term)
  | ?A -> Prop => let f := constant_result A v in constr:(term f)
  | ?A -> _ => let f := constant_result A v in
               let u := constr:(term f) in interpret u v
  end.
Ltac model_holds :=
  cbv beta iota zeta delta
    [naive_C_Rules.derivable1 naive_C_Rules.andp naive_C_Rules.orp
     naive_C_Rules.truep naive_C_Rules.coq_prop naive_C_Rules.exp];
  repeat (intros; subst; repeat match goal with H : _ /\ _ |- _ => destruct H end;
    first [assumption | reflexivity | exact I | lia | left | split | exists 0%Z]).
Ltac refute_model H v :=
  lazymatch type of H with
  | _ \/ _ => destruct H as [H|H]; refute_model H v
  | naive_C_Rules.derivable1 _ _ =>
     specialize (H (@SimpleC.SL.ConAssertion.empty_state naive_C_Rules.sts)
        (Coq.Init.Logic.conj Coq.Init.Logic.I
        (@SimpleC.SL.ConAssertion.empty_state_is_empty naive_C_Rules.sts)));
     cbv beta iota zeta delta
       [naive_C_Rules.andp naive_C_Rules.orp naive_C_Rules.exp
        naive_C_Rules.truep naive_C_Rules.coq_prop] in H;
     repeat match goal with
     | W : exists _, _ |- _ => let k := fresh in destruct W as [k W]
     | W : _ /\ _ |- _ => destruct W
     end; lia
  | forall _ : Z, _ => specialize (H v); refute_model H v
  | forall _ : _, _ => specialize (H ltac:(first [reflexivity | lia])); refute_model H v
  | _ => lia
  end.
"""


def program(roots):
    check(roots and len(roots) == len(set(roots)), "missing or duplicate roots")
    targets, declarations, lemmas = {}, [], []
    for root in roots:
        check(re.fullmatch(r"[A-Za-z_]\w*", root, flags=re.ASCII), "bad root")
        for value in (0, 1):
            i = len(targets)
            name = f"sensitivity_{i}"
            targets[name] = (root, value)
            declarations.append(
                f"Definition {name} : Prop := ltac:("
                f"let p := interpret {root} {value}%Z in "
                f"let q := interpret {root} {1 - value}%Z in exact (p /\\ ~q)).\n"
            )
            lemmas.append(
                f"Lemma checked_{i} : {name}.\nProof. unfold {name}, {root}. "
                "timeout 1 (split; [model_holds | intro H; "
                "first [solve [refute_model H 0%Z] | refute_model H 1%Z]]). Qed.\n"
            )
    source = _audited_program(_TACTICS + "".join(declarations), lemmas, len(targets))
    return _batch_program(source, list(targets)), targets


def witnesses(log, targets):
    # Reports include both proved and skipped directions. Withhold the
    # entire result if any proof has an axiom or its audit is incomplete.
    check(not _verified_assumptions(log, len(targets)), "conditional model proof")
    result = {}
    for name in _batch_roots(log, list(targets)):
        root, value = targets[name]
        check(root not in result, "contradictory model proofs")
        result[root] = {"holds": value, "refuted": 1 - value}
    return result


def open_roots(folder, ledger):
    """Pin the denominator and identities to the published open queries."""
    queries = inventory(records(folder))
    with ledger.open() as source:
        rows = unique(csv.DictReader(source), lambda r: (
            r["suite"], r["task"], r["input"], r["arm"], int(r["index"])
        ))
    check(rows.keys() == queries.keys(), "different open query inventory")
    groups = defaultdict(list)
    for key, query in sorted(queries.items()):
        row = rows[key]
        check(query["status"] == "UNKNOWN" and query["roots"] == row["roots"]
              and query["identity"] == row["before_identity"]
              and query["goal"] == row["original_goal_sha256"], "different open query")
        groups[key[:4]].append({
            "index": key[4], "kind": query["kind"], "identity": query["identity"],
            "roots": query["roots"].split(),
        })
    return groups


def audit(folder, ledger):
    folder = folder.resolve()
    binary = read(folder / "run.json")["binary_sha256"]
    groups = open_roots(folder, ledger)
    total = sum(map(len, groups.values()))
    batches, excluded = [], Counter()
    for key, _, case in cases(folder):
        if key not in groups:
            continue
        suite, task, name, arm = key
        work = folder / suite / task
        queries = groups.pop(key)
        roots = list(dict.fromkeys(root for q in queries for root in q["roots"]))
        manifest = case["vc"]
        raw = Path(manifest["files"]["goal"]).read_bytes()
        try:
            prefix, context = prepare(case, raw, roots)
        except Unsupported as exc:
            if str(exc) == "definition_dependency_hash_mismatch":
                raise
            excluded[str(exc)] += 1
            continue
        if not all(t.endswith(" -> Coq.Numbers.BinNums.Z")
                   for t in context["signatures"].values()):
            excluded["non_integer_result"] += 1
            continue
        drivers = read(work / "drivers.json")
        audit_job(work, drivers, binary, sha)
        point = unique(drivers["inputs"], lambda p: p["id"])[name]
        check(drivers["task"] == f"{suite}/{task}" and point["capture"] == "ok"
              and dict(read(Path(manifest["manifest"])), manifest=manifest["manifest"]) == manifest
              and manifest["case_id"] == name
              and manifest["function"] == read(work / "job.json")["function"]
              and all("proof_of_" + r in manifest["residual_goals"] for r in roots),
              "unbound original goals")
        suffix, targets = program(roots)
        compiler = {}
        log = _compile_original(
            manifest, None, prefix, suffix, monotonic() + 20, compiler_evidence=compiler
        )
        models = witnesses(log, targets)
        batches.append({
            "task": drivers["task"], "input": name, "arm": arm,
            "main_sha256": point["main_sha256"], "entry_sha256": point["entry_sha256"],
            "goal_sha256": sha256(raw).hexdigest(), "context": context,
            "proof_program_sha256": sha256(suffix.encode()).hexdigest(),
            "compiler_sha256": compiler["sha256"],
            "prelude_sha256": compiler["qcp_prelude_object_sha256"],
            "assumptions": [], "queries": queries, "witnesses": models,
        })
    check(not groups, "missing open queries")
    return {
        "schema": "tespec-extern-sensitivity/v1",
        "scope": "original roots only, no change to input verdicts",
        "interpretations": "all integer-valued Extern functions constant 0 or constant 1",
        "ledger_sha256": sha(ledger), "binary_sha256": binary,
        "excluded_input_arms": dict(excluded), "batches": batches,
        "open_queries": total,
        "probed_queries": sum(len(b["queries"]) for b in batches),
        "probed_roots": sum(len({r for q in b["queries"] for r in q["roots"]}) for b in batches),
        "sensitive_roots": sum(len(b["witnesses"]) for b in batches),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("study", "ledger", "report"):
        parser.add_argument(arg, type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    result = audit(args.study, args.ledger)
    if args.check:
        check(result == read(args.report), "different model evidence")
    else:
        args.report.write_text(json.dumps(result, sort_keys=True, indent=2) + "\n")
    print("Sensitive roots", result["sensitive_roots"], "of", result["probed_roots"])
