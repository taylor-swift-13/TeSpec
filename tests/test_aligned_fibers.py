"""Aligned branches must use one heap substitution and one proof budget."""
import os
import shutil
import subprocess
import time
import unittest
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from spectest import auto_decide as decide
from spectest.auto_bound_entry import bound_post_program
from spectest.auto_imported_facts import imported_tactics
from spectest.auto_original_arm import _compile_original
from spectest.core import bundled_qcip_root
from tests.test_pure_fibers import HEADER, LIBRARY, STEP


def frozen_case(path, bodies):
    raw = "".join(f"Definition {name} := {body}.\n" for name, body in bodies.items()).encode()
    path.write_bytes(raw)
    return {"vc": {"files": {"goal": str(path)}, "immutable_sha256": {"goal": sha256(raw).hexdigest()}}}


def records(*parts):
    return [dict(layout={}, check_mode="exact", vc=dict(kind="entailment", proof_roots=part))
            for part in parts]


class AlignedFibers(unittest.TestCase):
    def test_fair_search_only_schedules_available_rules_inside_the_root_deadline(self):
        body = "p # Int |-> Znth i xs 0 |-- EX x : Z, p # Int |-> x"
        pure = "Ltac compact_entail := idtac."
        aligned = "Ltac aligned_guards discharge := idtac."
        both = pure + "\n" + aligned

        def schedule(text, rules):
            return decide.fair_search("fallback", ["a", "b"], 9, body=text, imported=rules)

        for text, rules in ((body, pure), (body, aligned), (body.replace("Znth i xs 0", "v"), both),
                            (body.replace("EX x : Z, ", ""), both)):
            self.assertEqual(schedule(text, rules), "timeout 3 (fallback)")
        search = schedule(body, both)
        self.assertTrue(search.startswith("timeout 3 (first ["))
        self.assertLess(search.index("aligned_guards fiber_fact"), search.index("fallback"))
        self.assertNotIn("close_aligned", search)
        joined = schedule(body, both + "\nLtac close_aligned := idtac.")
        self.assertEqual(joined, search.replace(
            "unshelve aligned_guards fiber_fact",
            "first [solve [unshelve aligned_guards fiber_fact] | unshelve close_aligned]",
        ))

    def test_shared_readback_and_disjunct_backtracking(self):
        compiler = shutil.which(os.environ.get("COQC", "coqc"))
        if not compiler or "version 8.20.1" not in subprocess.check_output([compiler, "-v"], text=True):
            self.skipTest("requires the QCP Coq 8.20.1 environment")
        source = """(forall (p n x cap : Z) (xs : list Z),
          Zlength xs = n -> Znth (n - 0) (xs ++ x :: nil) 0 <= cap ->
          p # Int |-> (Znth (n - 0) (xs ++ x :: nil) 0) |-- """
        tail = r") \/ (TT && emp |-- “ False ” && emp)"
        good = "(EX q : Z, EX y : Z, “ q = p ” && “ y = x ” && “ y <= cap ” && q # Int |-> y)"
        bad_value = good.replace("y = x", "y = x + 1")
        bad_address = good.replace("q = p", "q = p + 4")
        bodies = {
            "snoc": source + good + tail,
            "third": source + f"{bad_value} || ({bad_address} || {good})" + tail,
            "no_mixing": source + f"{bad_address} || {bad_value}" + tail,
            "unjustified_bound": source.replace("<= cap", "<= cap + 1") + good + tail,
            "wrong_index": source.replace("n - 0", "n + 1") + good + tail,
        }
        roots = list(bodies)
        raw = (HEADER + "Require Import Facts.\n" +
               "".join(f"Definition {r} := {body}.\n" for r, body in bodies.items())).encode()
        with TemporaryDirectory() as temp:
            path = Path(temp) / "Facts.v"
            path.write_text(LIBRARY)
            dep = dict(module="Facts", source=str(path), staged=str(path), sha256=sha256(path.read_bytes()).hexdigest())
            manifest = dict(files={"goal": "Checks.v"}, coq_dependencies=[dep],
                            generated_coq_dependencies=[], runtime_dependencies=[], qcip_root=str(bundled_qcip_root()))
            imported = imported_tactics(manifest, raw, {"path": "limits(n,i)", "goal": "EX y recorded(n,y)"})
            # Exercise both builders, but compile only one batch. Disable the
            # fallback to ensure the aligned search proves the positive roots.
            with patch.object(decide, "proof_search", return_value="fail 0"):
                program = decide._proof_program(roots, structural=True, imported=imported, raw=raw, batch_seconds=12)
                bound = bound_post_program(roots, [], {}, {}, raw=raw, imported=imported, batch_seconds=12)
            for script in (program, bound):
                self.assertEqual(script.count("unshelve aligned_guards fiber_fact"), len(roots))
            log = _compile_original(manifest, None, raw, decide._batch_program(program, roots),
                                    time.monotonic() + 30)
            decide._verified_assumptions(log, len(roots))
            self.assertEqual(decide._batch_roots(log, roots), ["snoc", "third"])

    def test_only_complete_cancelled_vcs_move_without_renewing_the_budget(self):
        rows = records(["a"], ["b", "c"], ["d", "e"], ["e"])
        indices = list(range(len(rows)))
        bodies = dict(a="emp |-- emp", b=STEP, c=STEP, d="emp |-- emp", e=STEP)
        notes = [{} for _ in rows]
        with TemporaryDirectory() as temp:
            path = Path(temp) / "Bundle.v"
            case = frozen_case(path, bodies)
            self.assertEqual(decide._checkpoint_plan(case, rows, indices, 2), ([1, 3, 0, 2], 2))
            with patch.object(decide.time, "monotonic", side_effect=[1, 1.1, 1.9, 3.6]), patch.object(
                decide, "check_original_decision",
                side_effect=[{"proof_roots": ["b", "c"]}, {"proof_roots": ["e"]}],
            ) as check:
                results = decide.prove_original_batch(case, rows, 2500, diagnostics=notes)
            first, second = check.call_args_list
            self.assertEqual([c.args[1]["vc"]["proof_roots"] for c in (first, second)], [["b", "c"], ["e", "a"]])
            self.assertEqual([first.args[2], second.args[2]], [3.5, 3.5])
            self.assertIs(first.kwargs["budget"], second.kwargs["budget"])
            self.assertEqual(first.kwargs["budget"].roots, tuple(bodies))
            self.assertEqual([r and r["proof_roots"] for r in results], [None, ["b", "c"], None, ["e"]])
            self.assertEqual([n.get("reason") for n in notes],
                             ["batch_open_root", None, "group_budget_exhausted_before_start", None])
            path.write_bytes(path.read_bytes() + b"\n")
            self.assertEqual(decide._checkpoint_plan(case, rows, indices, 2), (indices, 2))

    def test_compact_observed_family_stays_together(self):
        bodies = {f"r{i}": f"emp |-- EX x : Z, “ x = {i} ” && emp" for i in range(3)}
        rows = records(*([name] for name in bodies))
        indices = list(range(len(rows)))
        with TemporaryDirectory() as temp:
            case = frozen_case(Path(temp) / "Bundle.v", bodies)
            self.assertEqual(decide._checkpoint_plan(case, rows, indices, 2), (indices, 2))
            case.update(instance={"entry_confirmed": True}, entry_match={"status": "MATCHED"})
            self.assertEqual(decide._checkpoint_plan(case, rows, indices, 2), (indices, decide._ROOT_LIMIT))

    def test_large_mixed_group_prefers_direct_readback_and_charges_the_same_deadline(self):
        # The declaration module is large enough to reuse across objects.
        # One cheap conjunct cannot promote the whole two-root VC.
        bodies = dict(a=STEP, b="emp |-- emp", c=STEP,
                      d="p # Int |-> 0 |-- EX v, A.seg p 0 1 v")
        rows = records(["a", "b"], ["c"], ["d"])
        with TemporaryDirectory() as temp:
            case = frozen_case(Path(temp) / "Mixed.v", bodies)
            with patch.object(decide.goal_module, "worth_sharing", return_value=True):
                self.assertEqual(decide._checkpoint_plan(case, rows, range(3), 4), ([2, 1, 0], 2))
                budget = decide.goal_module.GroupBudget(1)
                batches = decide._proof_units(rows, [range(3)], 5000, budget, checkpoint=4, case=case)
                first = next(batches)
                self.assertEqual(first[:2], ([2, 1], ["d", "c"]))
                self.assertEqual((budget.pending, budget.consumers, budget.groups), (4, 2, 1))
                self.assertEqual(budget.share(1.5), 0)
                second = next(batches)
                self.assertEqual(second, ([0], ["a", "b"], first[2]))
                self.assertEqual(budget.pending, 2)
                self.assertEqual(list(batches), [])
                self.assertEqual(budget.pending, 0)
