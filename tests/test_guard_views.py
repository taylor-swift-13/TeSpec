"""Check old-domain reuse, boundary writes and closed witnesses in Rocq."""
import os
import shutil
import subprocess
import time
import unittest
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from spectest import auto_decide as decide
from spectest.auto_guard_views import propose
from spectest.auto_imported_facts import imported_tactics
from spectest.auto_original_arm import _compile_original
from spectest.core import bundled_qcip_root
from tests.test_pure_fibers import HEADER

LAWS = HEADER + r"""
Definition member_at (xs : list Z) (i x : Z) :=
  x = 0 \/ exists k : Z, 0 <= k < i /\ x = Znth k xs 0.
Definition extreme (xs : list Z) (i x : Z) :=
  exists a : Z, (member_at xs i a /\ forall b, member_at xs i b -> b <= a) /\ a = x.
Definition least (xs : list Z) (i x : Z) :=
  exists a : Z, (member_at xs i a /\ forall b, member_at xs i b -> a <= b) /\ a = x.
Definition monotone (xs : list Z) (a b : Z) :=
  forall i j, a <= i /\ i < j /\ j < b -> Znth i xs 0 <= Znth j xs 0.
Inductive at_origin (p : Z) : Z -> Prop := origin : at_origin p 0.
Definition mark (xs : list Z) (i x : Z) :=
  i = Zlength xs /\ ((i = 0 /\ x = 5) \/ (0 < i /\ x = i)).
Lemma advance : forall (xs : list Z) i old x,
  mark xs i old -> x = i + 1 -> mark (xs ++ x :: nil) (i+1) x.
Proof.
  unfold mark. intros. rewrite Zlength_app, Zlength_cons, Zlength_nil. lia.
Qed.
"""
SAFETY = """forall (xs : list Z) (n j x : Z), Zlength xs = n ->
  (forall k, 0 <= k < n -> 1 <= Znth k xs 0 <= 9) -> 0 <= j < n ->
  emp |-- “ 1 <= Znth j ((@app Z) xs (x :: nil)) 0 ” &&
          “ Znth j ((@app Z) xs (x :: nil)) 0 <= 9 ”"""
INITIAL = r"""(emp |-- EX z : Z, “ False ” && emp) \/
  (forall (xs : list Z) (n : Z), Zlength xs = n ->
   (forall k, 0 <= k < n -> Znth k xs 0 <= 9) ->
   TT && emp |-- “ forall k, 0 <= k < Zlength xs -> Znth k xs 0 <= 9 ” &&
                 “ extreme xs 0 0 ” && emp)"""
UPDATE = """forall (xs : list Z) (n j old : Z), Zlength xs = n ->
  extreme xs j old -> 0 <= j < n -> 0 <= old -> old < Znth j xs 0 ->
  IntArray.seg 8 0 (n + 1) (replace_Znth n (Znth j xs 0) ((@app Z) xs (old :: nil)))
   |-- EX v : Z, “ extreme xs (j+1) v ” && IntArray.seg 8 0 (n + 1) (xs ++ v :: nil)"""
EXIT = r"""(emp |-- “ False ”) \/ (forall (xs : list Z) (n : Z),
  Zlength xs = n -> 2 <= n -> n <= 2 -> mark xs n (Znth 1 xs 0) ->
  IntArray.seg 8 0 n xs |-- EX ys : list Z, “ Znth 1 xs 0 = 2 ” && IntArray.full 8 2 ys)"""
SLICE = r"""forall (xs : list Z) (lo hi : Z), 0 <= lo -> hi <= Zlength xs ->
  monotone xs lo hi -> TT && emp |-- “ 0 <= lo ” &&
  “ forall i j, (lo+1 <= i /\ i < j) /\ j < hi -> Znth i xs 0 <= Znth j xs 0 ” && emp"""
ONE = r"""forall (xs : list Z) (p : Z), Zlength xs = 2 ->
  (forall k, 0 <= k < 2 -> (Znth k xs 0 <> 0 <-> at_origin p k)) ->
  TT && emp |-- “ 0 <= 2 ” &&
  “ forall k, 0 <= k < 1 -> (Znth k xs 0 <> 0 <-> at_origin (p+1) k) ” && emp"""
WRITEBACK = r"""forall (xs : list Z) (i : Z), TT && emp |--
  “ Zlength (replace_Znth i (Znth i xs 0) xs) = Zlength xs ” &&
  “ forall k, 0 <= k < Zlength xs ->
      Znth k (replace_Znth i (Znth i xs 0) xs) 0 = Znth k xs 0 ” && emp"""
REORDER = r"""forall (p q j n v : Z) (xs : list Z),
  Zlength xs = n -> 0 <= j < n -> 0 <= v -> (forall k, 0 <= k < n -> 0 <= Znth k xs 0) ->
  IntArray.seg p 0 n (replace_Znth j v xs) ** q # Int |-> j |--
    (EX ys : list Z, “ forall i, 0 <= i < n -> 0 <= Znth i ys 0 ” &&
       q # Int |-> j ** IntArray.seg p 0 n ys) || emp"""


class GuardViews(unittest.TestCase):
    def test_schedule_does_not_activate_without_the_required_rules(self):
        for goal in (SAFETY, UPDATE, EXIT):
            self.assertEqual(propose("fallback", goal, ""), "fallback")
        self.assertEqual(propose("fallback", UPDATE, "Ltac guarded_safety := idtac."), "fallback")

    def test_indexed_disjunction_tries_guard_before_heap_search(self):
        rules = "Ltac compact_entail := idtac. Ltac guarded_safety := idtac. Ltac guarded_exit := idtac."
        result = decide.fair_search("fallback", ["a", "b"], 4, body=REORDER, imported=rules,
                                    preferred="deep_search")
        self.assertLess(result.index("guarded_aligned"), result.index("deep_search"))
        self.assertLess(result.index("deep_search"), result.index("fallback"))
        self.assertEqual(result.count("deep_search"), 1)

    def test_guarded_cancellation_reuses_the_existing_search_once(self):
        rules = "Ltac compact_entail := idtac. Ltac guarded_safety := idtac."
        result = decide.fair_search("fallback", ["a", "b"], 4, body=SLICE, imported=rules)
        self.assertIn("guarded_initial", result)
        self.assertNotIn("compact_entail", result)
        self.assertIn("fallback", result)
        self.assertIn("compact_entail", decide.fair_search(
            "fallback", ["a", "b"], 4, body=SLICE, imported="Ltac compact_entail := idtac."))

    def test_boundary_and_old_domain_both_matter(self):
        compiler = shutil.which(os.environ.get("COQC", "coqc"))
        if not compiler or "version 8.20.1" not in subprocess.check_output([compiler, "-v"], text=True):
            self.skipTest("requires the QCP Coq 8.20.1 environment")
        roots = dict(
            bounded_read=SAFETY, escaped=SAFETY.replace("j < n", "j <= n"),
            restricted=SLICE, widened=SLICE.replace("lo+1", "lo-1"),
            singleton=ONE, wrong_endpoint=ONE.replace("at_origin (p+1) k", "at_origin (p+1) (k+1)"),
            same_write=WRITEBACK, changed_write=WRITEBACK.replace("(Znth i xs 0)", "42"),
            reordered=REORDER, wrong_value=REORDER.replace("0 <= v", "-1 <= v"),
            missing_slot=REORDER.replace("q # Int |-> j ** ", ""),
            initial=INITIAL, wrong_initial=INITIAL.replace("extreme xs 0 0", "extreme xs 0 1"),
            replace_at_end=UPDATE, stale_write=UPDATE.replace("replace_Znth n (Znth j xs 0)", "replace_Znth n old"),
            minimum=UPDATE.replace("extreme", "least").replace("0 <= old -> old <", "old <= 0 -> old >"),
            missing_old=UPDATE.replace("extreme xs j old ->", ""),
            forced_extent=EXIT, longer=EXIT.replace("full 8 2", "full 8 3"),
            max_inside="extreme (3 :: 7 :: 2 :: nil) 3 7",
            not_upper="extreme (3 :: 7 :: 2 :: nil) 3 3",
            unattained="extreme (3 :: 7 :: 2 :: nil) 3 9",
            chain="mark (1 :: 2 :: nil) 2 2", wrong_chain="mark (1 :: 2 :: nil) 2 3",
        )
        names = list(roots)
        raw = (HEADER + "Require Import Laws.\n" +
               "".join(f"Definition {n} := {b}.\n" for n, b in roots.items())).encode()
        with TemporaryDirectory() as temp:
            path = Path(temp) / "Laws.v"
            path.write_text(LAWS)
            dep = dict(module="Laws", source=str(path), staged=str(path), sha256=sha256(path.read_bytes()).hexdigest())
            manifest = dict(files={"goal": "Checks.v"}, coq_dependencies=[dep],
                            generated_coq_dependencies=[], runtime_dependencies=[], qcip_root=str(bundled_qcip_root()))
            imported = imported_tactics(manifest, raw, {"goal": "EX y mark(xs,n,y)"})
            self.assertIn("Laws.advance", imported)
            proofs = []
            for i, (name, body) in enumerate(roots.items()):
                search = propose("fail 0", body, imported) if "|--" in body else "guard_closed"
                proofs.append(f"Lemma checked_{i} : {name}.\nProof. unfold {name}. {search}. Qed.\n")
            program = decide._audited_program(decide._TACTICS + imported, proofs, len(names))
            log = _compile_original(manifest, None, raw, decide._batch_program(program, names), time.monotonic() + 30)
            decide._verified_assumptions(log, len(names))
            self.assertEqual(decide._batch_roots(log, names),
                             ["bounded_read", "restricted", "singleton", "same_write", "reordered", "initial",
                              "replace_at_end", "minimum", "forced_extent", "max_inside", "chain"])
