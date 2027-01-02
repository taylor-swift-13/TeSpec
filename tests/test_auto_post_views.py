"""Post witnesses must preserve both the replay and the original proof context."""

import hashlib
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from spectest.auto_bound_entry import bound_post_program
from spectest.auto_decide import _prefix_length, _verified_assumptions
from spectest.auto_job import _same_execution
from spectest.auto_post_views import checked_sizes, list_terms, scalar_runs, size_checks
from spectest.concrete_memory import plan
from spectest.core import _coq_load_path_args, bundled_qcip_root
from spectest.heap_encoding import Unsupported
from spectest.layout import generate_layout_source, target_layout_digest


def cell(address, value, type_name="signed int"):
    return {"type": type_name, "address": address, "value": value}


def variant_layout():
    def field(identity, name, offset, desc):
        return {
            "id": identity,
            "name": name,
            "offset": offset,
            "size": 4,
            "alignment": 4,
            "computational": True,
            "type": desc,
        }

    return {
        "schema": "sac-target-layout/v1",
        "architecture_bits": 32,
        "memory_rules": "naive_C_Rules",
        "pointer_size": 4,
        "aliases": [],
        "aggregates": [
            {
                "id": 1,
                "name": "Packet",
                "kind": "struct",
                "defined": True,
                "alignment": 4,
                "size": 8,
                "fields": [
                    field(3, "discriminant", 0, {"kind": "enum", "id": 42}),
                    field(4, "data", 4, {"kind": "union", "id": 2}),
                ],
            },
            {
                "id": 2,
                "name": "Payload",
                "kind": "union",
                "defined": True,
                "alignment": 4,
                "size": 4,
                "fields": [
                    field(5, "link", 0, {"kind": "pointer"}),
                    field(6, "code", 0, {"kind": "basic", "name": "int"}),
                ],
            },
        ],
    }


class MemoryViewTests(unittest.TestCase):
    def test_runs_respect_holes_pointers_and_uninitialized_storage(self):
        final = [
            cell(20, 5),
            cell(4, 2),
            cell(8, 1),
            cell(24, None),
            cell(28, 8),
            cell(32, 40, "PTR"),
            cell(36, 6),
        ]
        self.assertEqual(list(scalar_runs(final)), [[2, 1], [5], [8], [6]])
        hints = {"records": [{"ctor": "pair_of", "args": [555, 666]}]}
        terms = list_terms(final, hints)
        self.assertIn("((pair_of (2) (1)) :: nil)%list", terms)
        self.assertEqual(sum("pair_of" in term for term in terms), 1)
        self.assertNotIn("555", str(terms))
        hints["records"][0]["ctor"] = "pair_of). Abort. ("
        self.assertNotIn("Abort", str(list_terms(final, hints)))

    def test_unchanged_heap_needs_no_speculative_prefix(self):
        cells = [cell(4, 8), cell(8, 6)]
        instance = dict(complete=True, initial_memory=cells, final_memory=list(cells), return_value=1)
        raw = b"Definition result := emp |-- emp."
        length = _prefix_length(instance, raw, is_return=True)
        self.assertIsNone(length)
        self.assertEqual(list_terms(cells, {}, length), ["((8) :: (6) :: nil)%list"])
        self.assertEqual(instance["return_value"], 1)
        for state, goal, check_return in (
            (dict(instance, final_memory=[cell(4, 1), cell(8, 6)]), raw, True),
            (dict(instance, complete=False), raw, True),
            (dict(instance, pending_effect_vcs=[2]), raw, True),
            (dict(instance, initial_memory=None), raw, True),
            (instance, b"EX xs: list Z, P xs", True),
            (instance, b"naive_C_Rules.exp P", True),
            (instance, raw, False),
        ):
            with self.subTest(state=state, goal=goal, check_return=check_return):
                self.assertEqual(_prefix_length(state, goal, is_return=check_return), 1)

    def test_return_length_counts_elements_and_stays_within_a_run(self):
        chars = [cell(i, x, "char") for i, x in enumerate([65, 66, 0], 4)]
        chars.extend([cell(7, -1, "signed char"), cell(8, 7)])
        self.assertEqual(list(scalar_runs(chars)), [[65, 66, 0], [-1], [7]])
        terms = list_terms(chars, {}, returned=2)
        self.assertIn("((65) :: (66) :: nil)%list", terms)
        self.assertIn("((66) :: (65) :: nil)%list", terms)
        for wrong in (True, 0, 4, -1, None):
            self.assertEqual(list_terms(chars, {}, wrong), list_terms(chars, {}))
        cells = [cell(4 * n, n) for n in range(1, 7)]
        hints = {"prior": [{"ctor": "pair_of", "args": [0, 0]}]}
        terms = list_terms(cells, hints, returned=2)
        self.assertIn("((pair_of (3) (4)) :: (pair_of (1) (2)) :: nil)%list", terms)

    def test_record_names_are_opaque_to_program_generation(self):
        from spectest.auto_observed import observed_tactics

        hint = {"input": [{"ctor": "STORES", "args": [7]}]}
        tactics = observed_tactics([cell(4, 9)], hint, 1, "store_int")
        self.assertIn("finite_using (((STORES (9)) :: nil)%list", tactics)
        self.assertNotIn("(store_int (9))", tactics)

    def test_resolving_imports_cannot_change_an_execution(self):
        original = {
            "status": "UNKNOWN",
            "precondition_result": "SAT",
            "arguments": {"p": 4},
            "bindings": {"z": 6},
            "type_bindings": {},
            "spec": "bound",
            "target_layout": {},
            "instance": {
                "complete": True,
                "return_value": 7,
                "final_memory": [cell(4, 7)],
            },
        }
        self.assertTrue(_same_execution(original, dict(original)))
        for patch in (
            {"bindings": {}},
            {"precondition_result": "UNKNOWN"},
            {"instance": dict(original["instance"], return_value=8)},
            {"instance": dict(original["instance"], final_memory=[])},
        ):
            self.assertFalse(_same_execution(original, {**original, **patch}))

    def test_one_active_union_member_and_replay(self):
        args = (
            "owns(p, value)",
            {"p": SimpleNamespace(pointer_like=True, declaration="struct Packet *p")},
            {"p": 256},
            {"value": "Atom"},
            SimpleNamespace(producers={"Atom": [("atom_of", ("Z",))]}),
            variant_layout(),
            {},
            {},
            None,
        )
        h = plan(*args, {"value"}, 32)
        self.assertEqual(h.skipped, [])
        self.assertEqual(h.cells, {256: ("int", 1), 260: ("int", 1)})
        self.assertEqual(h.sources["value"], [256, 260])
        self.assertEqual(h.bindings["value"], {"ctor": "atom_of", "args": [1]})
        self.assertEqual(plan(*args, set(), 32).cells, h.cells)

    def test_char_sequence_excludes_only_terminator(self):
        args = (
            "owns(buf, chars)",
            {"buf": SimpleNamespace(pointer_like=True, declaration="const char *buf")},
            {"buf": 256},
            {"chars": "list Z"},
            None,
            None,
            {},
            {"chars": 2},
        )
        h = plan(*args, None, {"chars"}, 32)
        self.assertEqual(h.bindings, {"chars": [65, 66]})
        self.assertEqual(h.read(258), 0)
        fixed = plan(*args, lambda _, i: [77, 78][i], set(), 32)
        self.assertEqual(
            fixed.cells, {256: ("char", 77), 257: ("char", 78), 258: ("char", 0)}
        )
        self.assertEqual(fixed.bindings, {})

    def test_enum_field_width_must_be_consistent(self):
        layout = variant_layout()
        self.assertIn('"discriminant"', generate_layout_source(layout))
        fields = layout["aggregates"][0]["fields"]
        fields[1].update(type=fields[0]["type"], size=2)
        with self.assertRaisesRegex(ValueError, "enum width"):
            generate_layout_source(layout)


class LayoutPremiseTests(unittest.TestCase):
    def test_only_pinned_unique_matching_declarations(self):
        layout = variant_layout()
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "library.v"
            path.write_text(
                'Axiom width : sizeof_front_end_type (FET_alias "Packet") = 8.\n'
                'Axiom wrong : sizeof_front_end_type (FET_alias "Packet") = 4.\n'
                "Axiom unrelated : False.\n"
                '(* Axiom commented : sizeof_front_end_type (FET_alias "Packet") = 8. *)\n'
            )
            module = "TeSpecLayout_" + "f" * 24
            dep = {
                "module": module,
                "staged": str(path),
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            }
            attempt = {
                "target_layout_sha256": target_layout_digest(layout),
                "layout_premises": {"Packet": 8, "Payload": 4},
                "proof": {"certificate": "KERNEL_CHECKED"},
            }
            case = {
                "target_layout": layout,
                "vc": {"target_layout": layout, "coq_dependencies": [dep]},
                "entry_match": {"status": "MATCHED", "attempts": [attempt]},
            }
            sizes = checked_sizes(case)
            self.assertEqual(sizes, {"width": (module + ".width", "Packet", 8)})
            self.assertIn("type of " + module + ".width", size_checks(sizes))
            self.assertIn("constr_eq actual expected", size_checks(sizes))
            case["vc"]["coq_dependencies"].append(
                dict(dep, module="TeSpecLayout_" + "a" * 24)
            )
            self.assertEqual(checked_sizes(case), {})
            case["vc"]["coq_dependencies"].pop()
            attempt["layout_premises"]["Packet"] = 4
            self.assertEqual(checked_sizes(case), {})
            attempt["layout_premises"]["Packet"] = 8
            path.write_text("Axiom width : False.")
            with self.assertRaises(Unsupported):
                checked_sizes(case)

    def test_assumptions_remain_local_to_the_checked_identity(self):
        sizes = {"width": ("Module.width", "Packet", 8)}
        log = (
            "TESPEC_DECIDE_ASSUMPTIONS\nTESPEC_DECIDE_ROOT 0\nAxioms:\n"
            'width : sizeof_front_end_type (FET_alias "Packet") = 8\n'
            "TESPEC_LOCATE width\nConstant Module.width\n"
        )
        self.assertEqual(_verified_assumptions(log, 1, sizes=sizes), ["Module.width"])
        with self.assertRaises(Unsupported):
            _verified_assumptions(log, 1)
        with self.assertRaises(Unsupported):
            _verified_assumptions(
                log.replace("Module.width", "Other.width"), 1, sizes=sizes
            )
        with self.assertRaises(Unsupported):
            _verified_assumptions(
                log.replace("Axioms:", "Axioms:\nbad : False"), 1, sizes=sizes
            )


@unittest.skipUnless(
    os.environ.get("TESPEC_COQ_INTEGRATION"), "requires QCP Rocq runtime"
)
class PostProgramTests(unittest.TestCase):
    def compile_goal(self, text):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "Post.v"
            path.write_text(
                """From SimpleC.Verification Require Import VCPrelude.
Import naive_C_Rules.
Local Open Scope sac.
Local Open Scope Z_scope.
"""
                + text
            )
            args = _coq_load_path_args(bundled_qcip_root() / "SeparationLogic", root)
            return subprocess.run(
                [os.environ.get("COQC", "coqc"), "-q", *args, str(path)],
                cwd=root,
                timeout=20,
                capture_output=True,
                text=True,
                check=False,
            )

    def test_symbolic_outputs_need_a_relation_to_the_observed_heap(self):
        program = bound_post_program(["obligation"], [], {}, {}, check_return=False)
        original = """Definition obligation := forall (ys : list Z) (v : Z),
  Coq.Sorting.Permutation.Permutation nil ys ->
  128 # Int |-> v |-- “ ys = nil ” && (128 # Int |-> v).
"""
        valid = self.compile_goal(original + program)
        self.assertEqual(valid.returncode, 0, valid.stderr)
        _verified_assumptions(valid.stdout, 1)
        for changed in (
            original.replace("Permutation nil ys", "Permutation ys ys"),
            original.replace("|-> v).", "|-> (v + 1))."),
        ):
            invalid = self.compile_goal(changed + program)
            self.assertNotEqual(invalid.returncode, 0)

    def test_symbolic_payload_preserves_field_order_and_shared_witness(self):
        program = bound_post_program(["obligation"], [], {}, {}, check_return=False)
        original = """Inductive block := empty_block | row (a b c : Z).
Definition owns (p : Z) (r : block) : Assertion :=
  match r with
  | empty_block => emp
  | row a b c => p # Int |-> a ** (p+4) # Int |-> b ** (p+8) # Int |-> c
  end.
Definition relation (p x y z : Z) : Assertion :=
  EX r : block, “ r = row x y z ” && owns p r.
Definition obligation := forall (p x y z : Z),
  p # Int |-> x ** (p+4) # Int |-> y ** (p+8) # Int |-> z
  |-- relation p x y z.
"""
        valid = self.compile_goal(original + program)
        self.assertEqual(valid.returncode, 0, valid.stderr)
        _verified_assumptions(valid.stdout, 1)
        invalid = self.compile_goal(original.replace("p x y z.", "p x z y.") + program)
        self.assertNotEqual(invalid.returncode, 0)

    def test_quoted_recursive_predicate_preserves_guards_and_link_values(self):
        import z3

        from spectest.auto_finite_roots import _QUOTE, _ROOT, _root
        from tests.test_qcp_fragment import LAYOUT, check_linear

        source = """
Fixpoint chain (p:Z) (xs:list Z) : Assertion :=
 match xs with
 | nil => “ p = 0 ” && emp
 | cons x rest => EX q : Z, “ p <> 0 ” &&
       (p # Int |-> x ** (p+4) # Ptr |-> q ** chain q rest)
 end.
Definition closed (next:Z) := forall x:Z, x <= 7 -> 7 <= x ->
 (64 # Int |-> x ** 68 # Ptr |-> next) |-- chain 64 (7 :: nil).
"""
        goals = "".join(
            f'Goal closed {value}. Proof. unfold closed. idtac "START". '
            'tsp_root. idtac "END". Abort.\n'
            for value in (0, 4)
        )
        result = self.compile_goal(source + _QUOTE + _ROOT + goals)
        self.assertEqual(result.returncode, 0, result.stderr)
        traces = result.stdout.split("START\n")[1:]
        self.assertEqual(len(traces), 2)
        for trace, answer in zip(traces, (z3.unsat, z3.sat)):
            query = _root(trace.split("END\n")[0], LAYOUT)
            check_linear(query)
            solver = z3.Solver()
            solver.add(query)
            self.assertEqual(solver.check(), answer)

    def test_recursive_fold_and_unfold_follow_the_same_links(self):
        original = """Inductive chain := stop | link (v : Z) (tail : chain).
Fixpoint node (p : Z) (c : chain) : Assertion :=
  match c with
  | stop => “ p = 0 ” && emp
  | link v rest => EX q : Z, “ p <> 0 ” &&
     (p # Int |-> v ** (p+4) # Ptr |-> q ** node q rest)
  end.
Definition pack := 128 # Int |-> 7 ** 132 # Ptr |-> 0
  |-- EX c : chain, “ 128 <> 0 ” && (TT ** node 128 c).
Definition unpack := forall (p : Z) (c : chain), p <> 0 ->
  node p c |-- EX t : chain, EX n : Z, EX q : Z,
    “ c = link n t ” && (p # Int |-> n ** (p+4) # Ptr |-> q ** node q t).
"""
        program = bound_post_program(["pack", "unpack"], [], {}, {}, check_return=False)
        valid = self.compile_goal(original + program)
        self.assertEqual(valid.returncode, 0, valid.stderr)
        _verified_assumptions(valid.stdout, 2)
        for changed in (
            original.replace("132 # Ptr |-> 0", "132 # Ptr |-> 144"),
            original.replace("p <> 0 ->", "True ->"),
        ):
            self.assertNotEqual(self.compile_goal(changed + program).returncode, 0)

    def test_symbolic_prefix_requires_uniform_values_and_preserves_the_heap(self):
        from spectest.auto_decide import _TACTICS, _audited_program
        from spectest.auto_imported_facts import imported_tactics

        original = """Definition claim := forall (i : Z), 0 <= i -> i <= 4 ->
  64 # Int |-> i |-- “ sum (sublist 0 i (3 :: 3 :: 3 :: 3 :: nil)) = i * 3 ”
    && (64 # Int |-> i).
"""
        header = (
            b"From SimpleC.Verification Require Import VCPrelude.\n"
            b"Import naive_C_Rules.\nRequire Import LocalRules.\n"
        )
        imported = imported_tactics(
            {"coq_dependencies": [], "runtime_dependencies": []},
            header,
            {"goal": "sum(l)"},
        )
        program = _audited_program(
            _TACTICS + imported,
            ["Lemma checked_0 : claim. Proof. unfold claim. solve [induction_step]. Qed.\n"],
            1,
        )
        valid = self.compile_goal(original + program)
        self.assertEqual(valid.returncode, 0, valid.stderr)
        _verified_assumptions(valid.stdout, 1)
        for changed in (
            original.replace("3 :: 3", "3 :: 5", 1),
            original.replace("64 # Int |-> i).", "64 # Int |-> 4)."),
        ):
            self.assertNotEqual(self.compile_goal(changed + program).returncode, 0)

    def test_checked_type_cannot_be_replaced_by_another_equality(self):
        checks = size_checks({"width": ("Local.width", "Packet", 8)})
        header = """Module Local.
Axiom width : sizeof_front_end_type (FET_alias "Packet"%string) = 8.
End Local.
"""
        valid = self.compile_goal(header + checks)
        self.assertEqual(valid.returncode, 0, valid.stderr)
        for wrong in [
            header.replace("= 8", "= 9"),
            header.replace('"Packet"', '"Other"'),
        ]:
            invalid = self.compile_goal(wrong + checks)
            self.assertNotEqual(invalid.returncode, 0)

    def test_witness_cannot_hide_a_wrong_cell_or_missing_resource(self):
        final = [cell(132, -3), cell(128, 7)]
        bindings = {"prior": [{"ctor": "bundle", "args": [1, 2]}]}
        program = bound_post_program(["obligation"], final, bindings, {})
        original = """Definition bundle (x y : Z) := (x,y).
Definition obligation :=
  128 # Int |-> 7 ** 132 # Int |-> (-3)
  |-- EX (xs : list (Z * Z)),
      “ xs = (bundle 7 (-3) :: nil)%list ” &&
      (128 # Int |-> 7 ** 132 # Int |-> (-3)).
"""
        valid = self.compile_goal(original + program)
        self.assertEqual(valid.returncode, 0, valid.stderr)
        _verified_assumptions(valid.stdout, 1)
        for wrong in [
            original.replace("|-> 7", "|-> 6", 1),
            original.replace(" ** 132 # Int |-> (-3)", "", 1),
        ]:
            invalid = self.compile_goal(wrong + program)
            self.assertNotEqual(invalid.returncode, 0)

    def test_return_continuation_and_prefix_must_hold_on_the_same_heap(self):
        program = bound_post_program(
            ["obligation"],
            [cell(128, 9), cell(132, 3), cell(136, 5)],
            {},
            {},
            returned=2,
        )
        goal = r"""Definition resumes (n : Z) (k : Z -> unit -> Prop) :=
  exists s : unit, True /\ forall r t, r = n /\ s = t -> k r t.
Definition obligation :=
  128 # Int |-> 9 ** 132 # Int |-> 3 ** 136 # Int |-> 5
  |-- EX (xs : list Z),
      “ resumes 2 (fun r _ => r = Zlength xs /\ xs = (3 :: 9 :: nil)%list) ” &&
      (128 # Int |-> 9 ** 132 # Int |-> 3 ** 136 # Int |-> 5).
"""
        valid = self.compile_goal(goal + program)
        self.assertEqual(valid.returncode, 0, valid.stderr)
        _verified_assumptions(valid.stdout, 1)
        # Keep the very same (correct) hints while corrupting the original VC.
        for wrong in (
            goal.replace("resumes 2", "resumes 1"),
            goal.replace("3 :: 9", "3 :: 8"),
            goal.replace("|-> 5", "|-> 6", 1),
        ):
            invalid = self.compile_goal(wrong + program)
            self.assertNotEqual(invalid.returncode, 0)

    def test_feasible_witness_alone_does_not_prove_an_optimum(self):
        program = bound_post_program(["obligation"], [], {}, {}, returned=2)
        goal = r"""Definition optimal (n : Z) :=
  exists score : Z,
    ((exists xs : list Z,
      (List.Forall (fun i => 0 <= i < 2) xs /\
       (forall i j, 0 <= i /\ i < j /\ j < Zlength xs ->
        Znth i xs 0 < Znth j xs 0)) /\ Zlength xs = score) /\
     (forall xs : list Z,
       List.Forall (fun i => 0 <= i < 2) xs ->
       (forall i j, 0 <= i /\ i < j /\ j < Zlength xs ->
        Znth i xs 0 < Znth j xs 0) -> Zlength xs <= score)) /\ score = n.
Definition obligation := emp |-- “ optimal 2 ” && emp.
"""
        valid = self.compile_goal(goal + program)
        self.assertEqual(valid.returncode, 0, valid.stderr)
        _verified_assumptions(valid.stdout, 1)
        # The singleton is feasible, but the list [0,1] scores higher.
        invalid = self.compile_goal(goal.replace("optimal 2", "optimal 1") + program)
        self.assertNotEqual(invalid.returncode, 0)
