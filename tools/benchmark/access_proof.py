"""Recheck frozen first-access evidence using QCP's concrete separation logic.

The compiler receives independent statements about the archived entries. No
QCP execution root is reconstructed and no verdict is updated. The public
source and capture checks remain outside the kernel.
"""

import argparse
import json
import sys
import time
from collections import Counter
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from spectest.auto_decide import _audited_program, _verified_assumptions
from spectest.auto_original_arm import _compile_original
from spectest.concrete_memory import Memory
from spectest.core import bundled_qcip_root
from tools.benchmark import access_audit, safety_witnesses
from tools.benchmark.effects_comparison import check, read

THEORY = ROOT / "paper/theory/AccessReplay.v"
TYPES = {"int": "int", "unsigned int": "uint"}

# Reuse the byte constructors and QCP joins from the safety countermodels.
# The extra witness chooses Noninit for uninitialized storage. All addresses
# in the frame are closed, so each disjointness check reduces by computation.
EXTRA = r"""
Import AccessReplay.

Lemma raw_byte p : store_byte_noninit p (wrap (Mem.single_Noninit_mem p)).
Proof. split; [reflexivity|]. split; [reflexivity|]. left; reflexivity. Qed.

Lemma raw_word p : CommonAssertion.isvalidptr_int p ->
  undef_store_int p
    (wrap (Mem.merge (Mem.single_Noninit_mem p)
      (Mem.merge (Mem.single_Noninit_mem (p+1))
        (Mem.merge (Mem.single_Noninit_mem (p+2)) (Mem.single_Noninit_mem (p+3)))))).
Proof.
  intro H. split; [exact H|].
  unfold store_4byte_noninit.
  repeat first [apply raw_byte | eapply combine; [shelve | | ]].
  Unshelve. all: unfold Mem.single_Noninit_mem; separate.
Qed.

Ltac frame :=
  lazymatch goal with
  | |- naive_C_Rules.emp _ => apply ConAssertion.empty_state_is_empty
  | |- naive_C_Rules.sepcon _ _ _ => eapply combine; [shelve | frame | frame]
  | |- _ => first [apply raw_word; vm_compute; repeat split; congruence | make_heap]
  end.
Ltac confirm :=
  first [apply empty_entry | apply uninitialized_entry];
  [unfold word; auto|];
  eexists; split; [frame | vm_compute; congruence].
Ltac apart :=
  cbv beta delta [Mem.disjoint Mem.merge Mem.single_byte_mem Mem.single_Noninit_mem];
  let i := fresh in intro i;
  repeat lazymatch goal with
  | |- context [Mem.addr_eqb i ?p] =>
    let H := fresh in destruct (Mem.addr_eqb i p) eqn:H;
    [apply Mem.addr_eqb_eq in H; subst i; vm_compute; exact I |]
  | _ => exact I
  end.
"""


def statement(w):
    """Translate only validated closed integers and fixed vocabulary to Rocq."""
    entry = json.loads(w["capture"])
    cells = entry["memory"]
    check(w.get("architecture_bits", 32) == 32 and len(cells) <= 16, "access layout")
    Memory.from_binding(32, cells)
    p = entry["args"][w["parameter"]]
    ctype, op = w["type"], w["operation"]
    check(type(p) is int and p == w["address"] and ctype in TYPES and op in ("read", "write"),
          "unsupported access")
    ty = "FET_" + TYPES[ctype]
    reason = w.get("read_obstruction")
    if reason == "unspecified":
        check(op == "read" and cells == [dict(address=p, type=ctype, value=None)],
              "missing uninitialized observation")
        return f"replay true {ty} {p} (poly_undef_store {ty} {p}) emp true"
    if reason == "absent":
        check(op == "read" and p == 0 and not cells, "missing empty entry")
        return f"replay true {ty} 0 emp emp false"
    check(reason is None and w["frame_cells"] == len(cells)
          and dict(address=p, type=ctype, value=w["value"]) in cells
          and (op == "write" or w["value"] is not None), "missing foreign cell")
    terms = []
    for c in cells:
        check(c["type"] in TYPES and "lvalue" not in c, "unsupported frame")
        addr, v = c["address"], c["value"]
        store = "store_" + TYPES[c["type"]]
        terms.append(f"undef_{store} {addr}" if v is None else f"{store} {addr} ({v})")
    load = "true" if op == "read" else "false"
    return f"replay {load} {ty} {p} emp ({' ** '.join(terms)}) false"


def statement_program(statements):
    lemmas = [
        f"Lemma checked_{i} : {claim}.\nProof. confirm. Unshelve. all: apart. Qed.\n"
        for i, claim in enumerate(statements)
    ]
    return _audited_program(safety_witnesses.RULES + EXTRA, lemmas, len(lemmas))


def _compile_statements(runtime, statements):
    proof = statement_program(statements)
    # Use the same isolated compiler, prelude pins and assumption audit as Auto.
    manifest = dict(files={"goal": THEORY.name}, qcip_root=str(runtime.resolve()),
                    coq_dependencies=[], generated_coq_dependencies=[], runtime_dependencies=[])
    identity = {}
    theory = THEORY.read_bytes()
    log = _compile_original(manifest, None, theory, proof, time.monotonic() + 60,
                            compiler_evidence=identity)
    assumptions = _verified_assumptions(log, len(statements))
    check(assumptions == [], "first-access proof assumptions")
    return dict(assumptions=assumptions, prelude_sha256=identity["qcp_prelude_object_sha256"],
                compiler_sha256=identity["sha256"], theory_sha256=sha256(theory).hexdigest(),
                proof_sha256=sha256(proof.encode()).hexdigest())


def replay(folder, runtime):
    evidence = (folder / "access.json").read_bytes()
    access_audit.verify_panel(folder)
    check(read(folder / "legacy.json")["qcp_settings"]["architecture_bits"] == 32, "layout")
    check(evidence == (folder / "access.json").read_bytes(), "changed access evidence")
    inputs = json.loads(evidence)
    witnesses = inputs["witnesses"] | inputs.get("read_obstructions", {})
    check(witnesses, "no first-access evidence")
    # Only identical propositions share a proof. Keep every receipt's identity.
    claims, subjects = {}, {}
    for name, witness in sorted(witnesses.items()):
        claim = statement(witness)
        subjects[name] = claims.setdefault(claim, len(claims))
    return dict(
        scope="Frozen QCP first-access states. Local storage must be fresh at the first "
              "byte. Uninitialized reads require a Noninit byte in addition to undef_store. "
              "At address zero only absence of permission in emp is checked.",
        inputs=len(subjects), distinct_statements=len(claims), subjects=subjects,
        categories=Counter(w.get("read_obstruction", "foreign_" + w["operation"])
                           for w in witnesses.values()),
        panel_sha256=inputs["panel_sha256"], access_sha256=sha256(evidence).hexdigest(),
        **_compile_statements(runtime, claims),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="comparison directory with first-access receipts")
    parser.add_argument("--runtime", type=Path, default=bundled_qcip_root())
    args = parser.parse_args()
    print(json.dumps(replay(args.folder, args.runtime), sort_keys=True, indent=2))
