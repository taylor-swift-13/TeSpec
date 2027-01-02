"""A folded resource and every relational premise must use one witness."""
import os
import shutil
import subprocess
import time
import unittest
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from spectest import auto_decide as decide
from spectest.auto_bound_entry import bound_post_program
from spectest.auto_imported_facts import imported_tactics
from spectest.auto_original_arm import _compile_original
from spectest.core import bundled_qcip_root
from tests.test_pure_fibers import HEADER


LIBRARY = HEADER + r"""
From Coq Require Import Sorting.Permutation.
Definition reaches (x y : list Z) := Permutation x y.
Definition contains (x : list Z) (v : Z) := In v x.
Lemma move_element : forall a b v, reaches a b -> contains b v -> contains a v.
Proof. intros a b v H Hin. exact (Permutation_in v (Permutation_sym H) Hin). Qed.
Definition interval (x : list Z) (n : Z) := 0 <= n < Zlength x.
Definition bounded (x : list Z) := interval x (Zlength x - 1).
Definition storage (p : Z) (x : list Z) : Assertion := p # Int |-> (Zlength x).
Definition neighbour (x y : Z) := x = y + 1.
Global Opaque interval contains storage neighbour.
"""


class RelationJoins(unittest.TestCase):
    def test_previously_matched_root_gets_one_early_attempt_only(self):
        script = bound_post_program(
            ["start", "end_step"], [], {}, {}, refolds=["start"],
            check_return=False, batch_seconds=6,
        )
        first, second = script.split("Lemma checked_0 : start.")[1].split("Lemma checked_1 : end_step.")
        for proof in (first, second):
            self.assertEqual(proof.count("timeout 1 bound_post"), 1)
            self.assertIn("timeout 2 (first", proof)
        self.assertLess(first.index("bound_post"), first.index("symbolic_goal"))
        self.assertLess(second.index("symbolic_goal"), second.index("bound_post"))

    def test_original_entailments(self):
        compiler = shutil.which(os.environ.get("COQC", "coqc"))
        if not compiler or "version 8.20.1" not in subprocess.check_output([compiler, "-v"], text=True):
            self.skipTest("requires QCP Coq 8.20.1")
        # The latest edge a -> d cannot be used to transport the observation
        # at b. The endpoint of a -> b -> c is bound by the spatial tail.
        base = """forall (p v : Z) (a b c d : list Z),
          reaches a b -> reaches b c -> contains b v -> reaches a d ->
          Zlength c = 3 -> interval c 2 ->
          storage p c |-- EX (w : list Z),
          “ reaches a w ” && “ contains a v ” && “ bounded w ” && storage p w"""
        roots = {
            "chained": base,
            "disconnected": base.replace("reaches a b", "reaches d b").replace("reaches a d", "reaches a c"),
            "other_resource": base.replace("storage p w", "storage (p + 1) w"),
            "different_index": base.replace("interval c 2", "interval c 1"),
            "no_composition": """forall (a b c : Z), neighbour a b -> neighbour b c ->
              a # Int |-> c |-- EX (z : Z), “ neighbour a z ” && a # Int |-> z""",
        }
        raw = (HEADER + "Require Import Facts.\n" + "".join(
            f"Definition {name} := {body}.\n" for name, body in roots.items()
        )).encode()
        with TemporaryDirectory() as folder:
            path = Path(folder) / "Facts.v"
            path.write_text(LIBRARY)
            dep = dict(module="Facts", source=str(path), staged=str(path), sha256=sha256(path.read_bytes()).hexdigest())
            manifest = dict(files={"goal": "Checks.v"}, coq_dependencies=[dep],
                            generated_coq_dependencies=[], runtime_dependencies=[], qcip_root=str(bundled_qcip_root()))
            imported = imported_tactics(manifest, raw, {"path": "reaches(a,b)", "goal": "EX w contains(a,v)"})
            script = bound_post_program(list(roots), [], {}, {}, imported=imported, raw=raw, batch_seconds=12)
            self.assertIn("Facts.move_element", script)
            log = _compile_original(manifest, None, raw, decide._batch_program(script, list(roots)),
                                    time.monotonic() + 30)
            decide._verified_assumptions(log, len(roots))
            self.assertEqual(decide._batch_roots(log, list(roots)), ["chained"])
