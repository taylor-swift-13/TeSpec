"""Observed entry witnesses are proposals, never evidence for Require."""

import ast
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from spectest import auto_bound_entry, core
from spectest.concrete_memory import Memory
from spectest.concrete_search import search
from spectest.entry_witness import tables
from tests.test_execution_readback import cell


class ProjectedHeapTests(unittest.TestCase):
    def setUp(self):
        self.cells = [cell(4, 7), cell(8, None), cell(24, 56), cell(44, 73)]
        self.full = Memory.from_binding(32, self.cells)
        self.full.slot(8, "int", None)
        self.full.bind("n", [24], 56)
        bind = core.BindCase("test", {}, {"n": 56}, {}, None, self.cells)
        self.candidate = (bind, ["n"], self.full)
        self.case = {
            "target_layout": {},
            "vc": {},
            "generated_inputs": ["n"],
            "memory_search": {"memory_scope": "caller", "plan": self.full.receipt()},
        }

    def test_projection_includes_uninitialized_storage_and_all_binding_reads(self):
        self.assertEqual(self.full.projected_footprint().snapshot(), self.cells[1:3])
        self.assertEqual(self.full.snapshot(), self.cells)
        self.full.unbound.append("unknown view")
        self.assertIsNone(self.full.projected_footprint())

    def test_no_projection_for_owned_memory_or_failed_pure_guard(self):
        for scope, output in (("owned", b""), ("caller", b"TESPEC_OPEN_GUARD\n")):
            self.case["memory_search"]["memory_scope"] = scope
            failure = subprocess.CalledProcessError(1, "coqc", output=output)
            execute = Mock()
            with (
                self.subTest(scope=scope),
                patch.object(auto_bound_entry, "_eligible", return_value=True),
                patch.object(auto_bound_entry, "_check", side_effect=failure) as check,
            ):
                pending = (execute, Path("."), self.candidate, [])
                result = auto_bound_entry._admit(self.case, pending, 1000)
                self.assertEqual(result["entry_match"]["status"], "UNKNOWN")
                check.assert_called_once()
                execute.assert_not_called()

    def test_proved_projection_commits_even_if_the_run_fails(self):
        failure = subprocess.CalledProcessError(1, "coqc")
        execute = Mock(side_effect=core.JobError("failed run"))
        with (
            patch.object(auto_bound_entry, "_eligible", return_value=True),
            patch.object(
                auto_bound_entry, "_check", side_effect=[failure, {"proof": {}}]
            ) as check,
        ):
            pending = (execute, Path("."), self.candidate, [self.candidate])
            result = auto_bound_entry._admit(self.case, pending, 1000)
        self.assertEqual(result["entry_match"]["status"], "UNKNOWN")
        self.assertEqual(check.call_count, 2)
        execute.assert_called_once()
        owned = execute.call_args.kwargs["replay_owned"]
        self.assertIs(check.call_args.args[1], owned)
        self.assertEqual(owned.snapshot(), self.cells[1:3])


class EntryWitnessTests(unittest.TestCase):
    def infer(self, *, values=None, guard="", relation=None):
        # The two observations share one output, but not an index. Each
        # relation considered alone has three possible rows.
        source = (
            """/*@ Import Coq Require Import Observed */
        /*@ Extern Coq (project : list Z -> Z -> Z -> Z -> Prop) */
        int f(int *p, int *q)
        /*@ With (xs ys : list Z) (i j x y common : Z)
            Require project(xs,i,x,common) && project(ys,j,y,common) &&
              """
            + guard
            + """ IntArray::full(p,3,xs) * IntArray::full(q,3,ys)
            Ensure emp */
        { return 0; }"""
        )
        cells = [
            cell(root + 4 * i, x)
            for root, seq in ((64, [2, 5, 4]), (96, [5, 7, 3]))
            for i, x in enumerate(seq)
        ]
        case = core.BindCase("one", {"p": 64, "q": 96}, values or {}, {}, None, cells)
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "Observed.v").write_text(
                relation
                or r"""
                Definition project (s : list Z) (k u v : Z) : Prop :=
                  v = u + 3 /\ u = Znth k s 0 /\ 0 <= k < Zlength s.
            """
            )
            alternatives = []
            bound, generated, memory = search(
                source,
                source,
                core._extern_logic_signatures(source),
                root / "f.c",
                "f",
                case,
                core._parse_qcp_config({}, root, root),
                root,
                {},
                alternatives=alternatives,
            )
        self.assertEqual(memory.snapshot(), cells)
        for candidate, _, view in alternatives:
            self.assertEqual(candidate.arguments, case.arguments)
            self.assertEqual(view.snapshot(), cells)
        return bound.values, generated, alternatives

    def test_join_on_shared_result_with_out_of_order_equations(self):
        values, _, alternatives = self.infer()
        self.assertEqual(
            values,
            {
                "xs": [2, 5, 4],
                "ys": [5, 7, 3],
                "i": 1,
                "j": 0,
                "x": 5,
                "y": 5,
                "common": 8,
            },
        )
        self.assertTrue(alternatives)
        self.assertNotEqual(alternatives[0][0].values, values)

    def test_pinned_values_and_pure_constraints_are_never_overridden(self):
        values, generated, _ = self.infer(values={"common": 51})
        self.assertEqual(values["common"], 51)
        self.assertNotIn("common", generated)
        values, _, _ = self.infer(guard="common == 18 &&")
        self.assertEqual(values["common"], 18)

    def test_opaque_relation_leaves_the_ordinary_candidate(self):
        _, _, alternatives = self.infer(
            relation="Parameter project : list Z -> Z -> Z -> Z -> Prop."
        )
        self.assertFalse(alternatives)

    def test_index_guard_and_recursive_measure_on_a_slice(self):
        commands = [
            (
                "Fixpoint total (s : list Z) : Z := match s with "
                "| [] => 0 | x :: rest => x + total rest end"
            ),
            (
                r"Definition prefix (s : list Z) (i x : Z) : Prop := "
                r"x = total (sublist 0 i s) /\ "
                r"(i < Zlength s -> Znth i s 0 = 0) /\ "
                r"(forall k, 0 <= k < i -> Znth k s 0 <> 0)"
            ),
        ]
        observed = {"xs": [37, -6, 0, 11]}
        rows = tables(
            [({"total", "prefix"}, commands)],
            [("prefix", ("xs", "a", "b"))],
            observed,
            {"a", "b"},
            64,
        )
        self.assertEqual(list(rows), [[{"a": 2, "b": 31}]])

    def test_inverse_observations_retain_choices_and_fixed_coordinates(self):
        def lookup(expr, **fixed):
            test = ast.parse(expr, mode="eval").body
            result = list(
                tables(
                    (),
                    (),
                    {"xs": [[-5, 3], [], [3, -5, 3]]} | fixed,
                    {"i", "j"} - fixed.keys(),
                    64,
                    lookups=[test],
                )
            )
            return sorted((r.get("i"), r.get("j")) for rows in result for r in rows)

        self.assertEqual(lookup("xs[i][j] == 3"), [(0, 1), (2, 0), (2, 2)])
        self.assertEqual(lookup("-5 == Znth(j, xs[i], 0)"), [(0, 0), (2, 1)])
        self.assertEqual(lookup("xs[i][i] == 3"), [(2, None)])
        self.assertEqual(lookup("Zlength(xs[i]) == 0"), [(1, None)])
        self.assertEqual(lookup("xs[i][j] == 3", i=0), [(None, 1)])
        self.assertEqual(lookup("xs[i][j] == 3", i=1), [])
        self.assertEqual(lookup("xs[i][j] == 11"), [])
        self.assertEqual(lookup("xs[i][j] == x"), [])

    def test_no_cartesian_scan_of_independent_unknowns(self):
        cmd = "Definition large (s : list Z) (i j : Z) : Prop := i < j"
        rows = tables(
            [({"large"}, [cmd])],
            [("large", ("xs", "u", "v"))],
            {"xs": list(range(64))},
            {"u", "v"},
            64,
        )
        self.assertEqual(list(rows), [])
