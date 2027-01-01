"""Branch-local observations propose terms. Rocq checks the entire original root."""

import os
import shutil
import subprocess
import time
import unittest

from spectest.auto_bound_entry import bound_post_program
from spectest.auto_decide import _batch_program, _batch_roots, _verified_assumptions
from spectest.auto_original_arm import _compile_original
from spectest.auto_root_witnesses import proposals, pure_projection
from spectest.core import bundled_qcip_root

_WORD = "((@cons Z) (5) (((@cons Z) (-7) (((@cons Z) (11) ((@nil Z)))))))"
_HEADER = """From SimpleC.Verification Require Import VCPrelude.
Import naive_C_Rules.
Local Open Scope sac.
Local Open Scope Z_scope.
"""
_SOURCE = _HEADER + f"""
Definition local_cut :=
  ((40) # Int |-> 8) |--
  EX (x: (@list Z)) (y: (@list Z)) (k: Z),
  “ ({_WORD} = ((@app Z) (((@rev Z) (x))) (((@cons Z) (k) (y))))) ”
  && “ (2 = ((@Zlength Z) (x))) ” && ((40) # Int |-> 8).
Definition broken_heap :=
  ((40) # Int |-> 8) |--
  EX (x: (@list Z)) (y: (@list Z)) (k: Z),
  “ ({_WORD} = ((@app Z) (((@rev Z) (x))) (((@cons Z) (k) (y))))) ”
  && “ (2 = ((@Zlength Z) (x))) ” && ((40) # Int |-> 9).
Definition via_alias :=
  forall (input : (@list Z)) (addr : Z) (PreH1 : (addr = 128)) (PreH2 : (input = {_WORD})),
  (IntArray.full addr 3 input) ** (480 # Int |-> 4) |--
  (“ False ” && emp) ||
  (EX (out : (@list Z)), “ (3 = ((@Zlength Z) (out))) ”
     && (480 # Int |->_) ** (IntArray.full 128 3 out)).
"""

_STRIDE = """Fixpoint stride (p : Z) (xs : list Z) : Assertion :=
  match xs with
  | nil => emp
  | x :: rest => (p # Int |-> x) ** stride (p + 8) rest
  end.
"""
_SPLIT = f"""
  ((96) # Int |-> 11) ** ((56) # Int |-> (-7)) ** ((48) # Int |-> 5)
  |-- EX (a : (@list Z)) (b : (@list Z)),
    “ (((@app Z) (a) (b)) = {_WORD}) ”
    && (stride 48 a) ** (stride 96 b)"""
_BAD = _SPLIT.replace("56) # Int |-> (-7)", "56) # Int |-> 9")
_EXTRA = _SPLIT.replace("((96)", "((160) # Int |-> 4) ** ((96)")
_CASES = {
    "ranked": _SPLIT,
    "changed_tail": _BAD,
    "unused_cell": _EXTRA,
    "kept_cell": _EXTRA.replace("** (stride 96 b)", "** (stride 96 b) ** (160 # Int |-> 4)"),
    # Matching the two head cells gives the first two cuts the same score.
    # Only the second cut places the middle element at 56 instead of 104.
    "tied_heads": _SPLIT.replace("(-7)", "(11)"),
    "later_arm": rf"({_BAD}) \/ ({_SPLIT})",
}
_FOLDS = (_HEADER + _STRIDE + "".join(
    f"Definition {name} := {body}.\n" for name, body in _CASES.items()
)).encode()


class RootWitnessTests(unittest.TestCase):
    def test_pure_projection_requires_a_closed_tuple_and_empty_footprints(self):
        pure = "forall (x : Z) (h : (x = 9)), TT && emp |-- “ (rel x) ” && emp"
        self.assertTrue(pure_projection(pure))
        for before, after in [
            ("rel x", "rel y"),
            ("x = 9", "x = y"),
            ("TT && emp", "r x"),
            ("” && emp", "” && r x"),
            ("|--", "||"),
        ]:
            with self.subTest(replacement=after):
                self.assertFalse(pure_projection(pure.replace(before, after)))

    def test_missing_scalar_uses_only_observed_cells_and_keeps_known_cuts(self):
        src = f"""Definition local :=
  ((36) # Int |-> -7) |--
  EX (k: Z) (xs: (@list Z)) (ys: (@list Z)),
    “ ({_WORD} = ((@app Z) (xs) (ys))) ”
    && “ (1 = ((@Zlength Z) (xs))) ”
    && “ (rel k ys) ” && ((36) # Int |-> -7).
"""
        self.assertEqual(
            proposals(src.encode(), ["local"])["local"][0][-1],
            [(-7, [5], [-7, 11])],
        )
        for altered in (
            src.replace("((36) # Int |-> -7)", "emp"),
            src.replace("(k: Z)", "(k: Z) (other: Z)"),
        ):
            self.assertFalse(proposals(altered.encode(), ["local"]))

    def test_repeated_variables_and_unknown_projection(self):
        src = f"""Definition impossible :=
  emp |-- EX (a: (@list Z)), “ ({_WORD} = ((@app Z) (a) (a))) ” && emp.
Definition no_content :=
  emp |-- EX (a: (@list Z)), “ (4 = ((@Zlength Z) (a))) ” && emp.
"""
        self.assertEqual(proposals(src.encode(), ["impossible", "no_content"]), {})

    def test_word_inversion_and_address_alias_scope(self):
        found = proposals(_SOURCE.encode(), ["local_cut", "via_alias"])
        self.assertEqual(
            found,
            {
                "local_cut": [("", 0, "", [([-7, 5], [], 11)])],
                "via_alias": [("", 4, "right", [([5, -7, 11],)])],
            },
        )

    def test_same_address_and_projection_filter_different_cuts(self):
        src = f"""Definition local :=
  ((36) # Int |-> -7) ** (rel 5 {_WORD}) |--
  EX (z: (@list Z)) (xs: (@list Z)) (k: Z) (ys: (@list Z)),
    “ (z = ((@app Z) (xs) (((@cons Z) (k) (ys))))) ”
    && “ (k = ((@Znth Z) (1) (z) (0))) ”
    && (rel 5 z) ** ((36) # Int |-> k).
"""
        self.assertEqual(
            proposals(src.encode(), ["local"])["local"][0][-1],
            [([5, -7, 11], [5], -7, [11])],
        )
        self.assertFalse(
            proposals(src.replace("rel 5 z", "rel 9 z").encode(), ["local"])
        )

    def test_ranked_split_precedes_search_without_losing_alternatives(self):
        proposals_by_root = proposals(_FOLDS, _CASES)
        self.assertEqual(proposals_by_root["ranked"][0][-1][0], ([5, -7], [11]))
        self.assertEqual(proposals_by_root["tied_heads"][0][-1][:2],
                         [([5], [11, 11]), ([5, 11], [11])])
        self.assertEqual([a[0] for a in proposals_by_root["later_arm"]], ["left", "right"])
        program = bound_post_program(list(_CASES), [], {}, {}, check_return=False, raw=_FOLDS)
        for name in _CASES:
            proof = program.split(f"Proof. unfold {name}. ", 1)[1].split(". Qed.", 1)[0]
            self.assertLess(proof.index("unshelve (local_check m mem)"),
                            proof.index("unshelve local_entailment"))

    def test_ranked_fold_checks_values_and_frame_and_allows_fallback(self):
        roots = list(_CASES)
        program = bound_post_program(
            roots, [], {}, {}, check_return=False, raw=_FOLDS, batch_seconds=21
        )
        # Emit a trace *inside* the first attempt. A later tactic proving the
        # same root would otherwise hide a failure to enter this branch.
        for step, marker in (("unshelve (local_check m mem)", "TESPEC_TRY_RANKED"),
                             ("unshelve local_entailment", "TESPEC_FALLBACK")):
            program = program.replace(step, f'idtac "{marker}"; {step}')
        log = self.compile_group(_FOLDS, _batch_program(program, roots))
        for name, trace in zip(roots, log.split("TESPEC_BATCH ")[:-1], strict=True):
            with self.subTest(root=name):
                self.assertIn("TESPEC_TRY_RANKED", trace)
                self.assertEqual("TESPEC_FALLBACK" in trace, name not in {"ranked", "kept_cell"})
        self.assertEqual(_batch_roots(log, roots),
                         ["ranked", "kept_cell", "tied_heads", "later_arm"])
        _verified_assumptions(log, len(roots))

    def compile_group(self, raw, program):
        compiler = shutil.which(os.environ.get("COQC", "coqc"))
        if not compiler or "version 8.20.1" not in subprocess.check_output(
            [compiler, "-v"], text=True
        ):
            self.skipTest("requires the QCP Coq 8.20.1 environment")
        manifest = {
            "files": {"goal": "LocalCuts.v"},
            "coq_dependencies": [],
            "generated_coq_dependencies": [],
            "runtime_dependencies": [],
            "qcip_root": str(bundled_qcip_root()),
        }
        return _compile_original(manifest, None, raw, program, time.monotonic() + 30)

    def test_kernel_checks_every_cell_despite_shared_witnesses(self):
        roots = ["local_cut", "broken_heap", "via_alias"]
        raw = _SOURCE.encode()
        program = _batch_program(
            bound_post_program(roots, [], {}, {}, check_return=False, raw=raw), roots
        )
        log = self.compile_group(raw, program)
        self.assertEqual(_batch_roots(log, roots), ["local_cut", "via_alias"])
        _verified_assumptions(log, len(roots))


if __name__ == "__main__":
    unittest.main()
