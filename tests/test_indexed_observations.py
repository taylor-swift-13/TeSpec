"""Check indexed witnesses, guarded spatial choices and the entire residual heap."""

import os
import shutil
import subprocess
import time
import unittest

from spectest.auto_bound_entry import bound_post_program
from spectest.auto_decide import (
    _audited_program,
    _batch_program,
    _batch_roots,
    _verified_assumptions,
)
from spectest.auto_original_arm import _compile_original
from spectest.core import bundled_qcip_root


_HEADER = """From SimpleC.Verification Require Import VCPrelude.
Import naive_C_Rules.
Local Open Scope sac.
Local Open Scope Z_scope.
Definition gap (base index : Z) (contents : list Z) : Assertion :=
  EX xs : list Z, “ xs = contents ” && IntArray.missing_i base index 0 3 xs.
"""

# The same two occurrences must support either choice depending on the frame.
_PAIR = "(64 # Int |-> 7) ** (2080 # Int |-> 7)"
_REQUEST = "EX i : Z, “ 0 <= i < 2048 ” && ((64 + i * 4) # Int |-> 7)"
_HOLE = """(68 # Int |-> 6) ** (72 # Int |-> 9) ** (64 # Int |-> 5) |--
  gap 64 1 (5 :: 6 :: 9 :: nil) ** (68 # Int |-> 6)"""
_ROWS = """(80 # Ptr |-> 320) ** (84 # Ptr |-> 480) ** (320 # Int |-> 7) ** (480 # Int |-> 9)
  |-- EX i : Z, “ 0 <= i < 2048 ” &&
      IntPtrArray2.missing_i 80 2 i 480 ((7 :: nil) :: (9 :: nil) :: nil) **
      ((80 + i * 4) # Ptr |-> 480) ** (480 # Int |-> 9)"""
_EXIT = {
    "far_slot": f"{_PAIR} |-- {_REQUEST} ** (64 # Int |-> 7)",
    "near_slot": f"{_PAIR} |-- {_REQUEST} ** (2080 # Int |-> 7)",
    "spent_twice": f"{_PAIR} |-- {_REQUEST.replace('2048', '500')} ** (64 # Int |-> 7)",
    "wrong_value": f"(2080 # Int |-> 8) |-- {_REQUEST}",
    "misaligned": "(72 # Int |-> 7) |-- EX i : Z, ((64 + i * 12) # Int |-> 7)",
    "before_base": "(116 # Int |-> 7) |-- EX i : Z, “ i < 0 ” && ((128 + i * 4) # Int |-> 7)",
    "pointer_rows": _ROWS,
    "wrong_row": _ROWS.replace("((7 :: nil)", "((4 :: nil)"),
    "wrong_type": _ROWS.replace("((80 + i * 4) # Ptr", "((80 + i * 4) # Int"),
    "middle_hole": _HOLE,
    "wrong_contents": _HOLE.replace("9 :: nil", "3 :: nil"),
    "wrong_replacement": _HOLE.replace("** (68 # Int |-> 6)", "** (68 # Int |-> 7)"),
}


def _choice(left_guard, left, right_guard, right):
    return f"""(12 # Int |-> 7) ** (16 # Int |-> 8) ** (20 # Int |-> 9) |--
      (20 # Int |-> 9) ** ((16 # Int |-> 8) **
      ((“ {left_guard} ” && ({left})) || (“ {right_guard} ” && ({right}))))"""


_NEED = "12 # Int |-> 7"
_OTHER = "12 # Int |-> 4"
_RETAIN = f"(({_NEED}) || ({_OTHER}))"
_BRANCH = {
    "nested_right": _choice("0 = 1", _OTHER, "0 < 2", _NEED),
    "both_enabled": _choice("1 = 1", _OTHER, "0 < 2", _NEED),
    "nested_left": _choice("1 = 1", _NEED, "2 < 2", _OTHER),
    "false_guard": _choice("0 = 1", _OTHER, "2 < 2", _NEED),
    "duplicate": _choice("0 = 1", _OTHER, "0 < 2", "16 # Int |-> 8"),
    "intact_choice": f"{_RETAIN} ** (16 # Int |-> 8) |-- (16 # Int |-> 8) ** {_RETAIN}",
}

# Test the proposal predicate itself. A bad address or value must be rejected
# before the continuation even when that continuation would accept anything.
_PROBES = """
Ltac probe_slot heap stride :=
  let i := open_constr:(_ : Z) in
  let post := constr:((64 + i * stride) # Int |-> 7) in
  exit_locate heap post ltac:(fun _ => exact I).
Goal True.
  Fail solve [probe_slot (72 # Int |-> 7) 12].
  Fail solve [probe_slot (76 # Int |-> 8) 12].
  Fail solve [probe_slot (64 # Int |-> 7) 0].
  Fail solve [probe_slot (52 # Int |-> 7) (-12)].
  Fail solve [probe_slot (76 # Ptr |-> 7) 12].
  solve [probe_slot (76 # Int |-> 7) 12].
Qed.
"""


class IndexedObservations(unittest.TestCase):
    def test_index_and_guarded_heap_are_checked_together(self):
        compiler = shutil.which(os.environ.get("COQC", "coqc"))
        if not compiler or "version 8.20.1" not in subprocess.check_output(
            [compiler, "-v"], text=True
        ):
            self.skipTest("requires the QCP Coq 8.20.1 environment")
        cases = _EXIT | _BRANCH
        roots = list(cases)
        raw = (_HEADER + "".join(
            f"Definition {name} := {goal}.\n" for name, goal in cases.items()
        )).encode()
        generated = bound_post_program(roots, [], {}, {}, guided=True, raw=raw)
        prefix = generated[:generated.index("Lemma checked_0 :")]
        lemmas = []
        for i, root in enumerate(roots):
            tactic = "guided_return" if root in _EXIT else "exit_permute"
            lemmas.append(
                f"Lemma checked_{i} : {root}.\nProof. unfold {root}. unshelve {tactic}. Qed.\n"
            )
        manifest = {
            "files": {"goal": "IndexedReturns.v"},
            "coq_dependencies": [],
            "generated_coq_dependencies": [],
            "runtime_dependencies": [],
            "qcip_root": str(bundled_qcip_root()),
        }
        program = _audited_program(prefix + _PROBES, lemmas, len(roots))
        log = _compile_original(
            manifest, None, raw, _batch_program(program, roots), time.monotonic() + 35,
        )
        _verified_assumptions(log, len(roots))
        self.assertEqual(
            _batch_roots(log, roots),
            [
                "far_slot", "near_slot", "before_base", "pointer_rows", "middle_hole",
                "nested_right", "both_enabled", "nested_left", "intact_choice",
            ],
        )
