"""A declaration object may be shared. Every proof must still check its own root."""

import json
import os
import re
import shutil
import subprocess
import unittest
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from spectest import coq_objects, goal_module
from spectest.auto_decide import _proof_units, prove_original_batch
from spectest.certificates import goal_interface
from spectest.core import _coq_dependency_code, bundled_qcip_root
from spectest.errors import JobError
from spectest.heap_encoding import Unsupported

SOURCE = b"""From Coq Require Import ZArith.
Local Open Scope Z_scope.
Definition aux := 2.
Definition first_goal := aux + 1 = 3.
Definition second_goal := aux = 7.
Module Type VC_Correct.
Axiom proof_of_first_goal : first_goal.
Axiom proof_of_second_goal : second_goal.
End VC_Correct.
"""

FLAT = b"""From SimpleC.Verification Require Import VCPrelude.
Import naive_C_Rules.
Local Open Scope sac.
Local Open Scope Z_scope.

(*----- Function call -----*)

Definition call_wit_1 := 0 = 0.

Definition call_wit_2 := 0 = 1.

Definition call_wit_3 := call_wit_1 -> call_wit_2.

Definition call_wit_4 := call_wit_3 -> call_wit_1.

Definition call_wit_5 := 1 = 1.

Module Type VC_Correct.

Axiom proof_of_call_wit_1 : call_wit_1.
Axiom proof_of_call_wit_2 : call_wit_2.
Axiom proof_of_call_wit_3 : call_wit_3.
Axiom proof_of_call_wit_4 : call_wit_4.
Axiom proof_of_call_wit_5 : call_wit_5.

End VC_Correct.
"""


class GoalModuleTests(unittest.TestCase):
    def test_interface_cache_does_not_share_mutations_or_stale_names(self):
        src = SOURCE.decode()
        names = goal_interface(src)
        names.clear()
        self.assertEqual(goal_interface(src)[0], ("proof_of_first_goal", "first_goal"))
        self.assertEqual(goal_interface(src.replace("first_goal", "other_goal"))[0],
                         ("proof_of_other_goal", "other_goal"))
        with self.assertRaises(JobError):
            goal_interface(src.replace("second_goal", "first_goal"))

    def test_recovery_reuses_only_declarations_and_gets_no_extra_time(self):
        records = [dict(layout={}, check_mode="exact", vc=dict(proof_roots=[name], kind=kind))
                   for name, kind in (("left", "return"), ("right", "safety"))]
        with patch("spectest.auto_decide.check_original_decision",
                   return_value={"proof_roots": ["left"]}) as kernel:
            proofs = prove_original_batch({}, records[:1], 2500, declarations=records)
            self.assertEqual([p["proof_roots"] for p in proofs], [["left"]])
            budget = kernel.call_args.kwargs["budget"]
            self.assertEqual(budget.roots, ("left", "right"))
            self.assertEqual((budget.groups, budget.consumers, budget.share(1)), (1, 2, 0))
            with self.assertRaisesRegex(Unsupported, "unbound_retry_roots"):
                prove_original_batch({}, records[:1], 2500, declarations=records[1:])
            kernel.assert_called_once()

    def test_syntax_lookup_is_private_and_byte_sensitive(self):
        from spectest.certificates import strip_comments

        source = b"(*\nDefinition masked := (* nested *) 4.\n*)\n" + SOURCE
        with patch.object(goal_module, "strip_comments", wraps=strip_comments) as scan:
            text = goal_module.goal_text(source)
            self.assertNotIn("masked", text)
            subset = goal_module.root_bodies(bytes(bytearray(source)), ["masked", "aux"])
            self.assertEqual(subset, {"aux": "2"})
            subset.clear()
            self.assertEqual(
                list(goal_module.root_bodies(source, ["first_goal", "aux"])),
                ["aux", "first_goal"],
            )
            self.assertEqual(scan.call_count, 1)
            updated = source.replace(b":= 2.", b":= 3.")
            self.assertEqual(goal_module.root_bodies(updated, ["aux"]), {"aux": "3"})
            with self.assertRaises(JobError):
                goal_module.goal_text(source + b"(*")

    def test_library_path_scan_never_authorizes_modified_source(self):
        from spectest.auto_original_arm import _fixed_load_paths, _library_paths

        source = 'Definition text := "Add LoadPath".'
        _fixed_load_paths(source)
        hits = _library_paths.cache_info().hits
        _fixed_load_paths(source)
        self.assertEqual(_library_paths.cache_info().hits, hits + 1)
        with self.assertRaisesRegex(Unsupported, "modified_checker_environment"):
            _fixed_load_paths(source + ' Add LoadPath "here".')

    def test_projection_of_closed_pure_applications(self):
        for atom in (
            b"(test (-3) 2 )",
            b"(relation ((@node Z) (9) (((@node Z) (6) ((@leaf Z))))) (-4))",
            b"(related ((@pair Z Z) (1) (2)) ((@empty Z)))",
        ):
            data = FLAT.replace(b"0 = 0", atom)
            kept = goal_module.project(data, ["call_wit_3"], [])
            self.assertEqual(kept.names, {"call_wit_1", "call_wit_2", "call_wit_3"})
            self.assertIn(atom, kept.data)
            self.assertNotIn(atom, goal_module.project(data, ["call_wit_5"], []).data)
        for atom in (
            b"(test)", b"(test )", b"(test ())", b"(test x)", b"(test (3)",
            b"(test 0)(nested 1)", b"(test (0)(1))", b"(test 1-2)", b"(Other.test 1)",
            b"(test ((@K _)))", b"(test (@Other.k Z))", b"(test (@call_wit_5 Z))",
            b"(call_wit_5 0)", b"(test (* hidden *) 1)", b"(ltac 0)",
            b"(test (@where Z))", b"(test 1). Check 0", b"(test 1) (* comment *)",
        ):
            self.assertIsNone(
                goal_module.project(FLAT.replace(b"0 = 0", atom), ["call_wit_5"], []),
                atom,
            )

    def test_shared_syntax_rechecks_roots_dependencies_and_source_bytes(self):
        data = FLAT.replace(b"0 = 0", b"(test 41)")
        clone = memoryview(data).tobytes()
        with (patch.object(goal_module, "_spine", wraps=goal_module._spine) as spine,
              patch.object(goal_module, "_ranges", wraps=goal_module._ranges) as ranges):
            first = goal_module.eligible(data, "First", ["call_wit_1"])
            second = goal_module.eligible(clone, "Second", ["call_wit_2"])
            self.assertEqual((first.name, second.name), ("First", "Second"))
            self.assertIsNone(goal_module.eligible(clone, "Second", ["other_wit_2"]))
            self.assertIsNone(goal_module.eligible(clone, goal_module.WRAPPER, first.roots))
            self.assertIn(b"(test 41)", goal_module.project(data, first.roots, []).data)
            self.assertNotIn(b"(test 41)", goal_module.project(clone, second.roots, []).data)
            self.assertIsNone(goal_module.project(clone, first.roots, [b"Ltac trap := idtac."]))
            self.assertIsNone(goal_module.project(clone, ["other_wit_2"], []))
            self.assertEqual((spine.call_count, ranges.call_count), (1, 1))
            changed = data.replace(b"41", b"42")
            self.assertIsNotNone(goal_module.eligible(changed, "First", first.roots))
            self.assertIn(b"(test 42)", goal_module.project(changed, first.roots, []).data)
            self.assertEqual((spine.call_count, ranges.call_count), (2, 2))

    def test_any_remaining_packet_has_identical_projected_text(self):
        from itertools import combinations

        roots = [f"call_wit_{n}" for n in range(1, 6)]

        def subsets(seq):
            for n in range(1, len(seq) + 1):
                yield from combinations(seq, n)

        def retained(raw, keep):
            sliced = goal_module.project(raw, keep, [])
            return sliced.data if sliced else raw

        for group in subsets(roots):
            first = retained(FLAT, group)
            for remaining in subsets(group):
                self.assertEqual(retained(first, remaining), retained(FLAT, remaining))

    def test_projection_preserves_definition_and_interface_bytes_in_order(self):
        result = goal_module.project(FLAT, ["call_wit_4"], [])
        self.assertEqual(result.names, {f"call_wit_{n}" for n in range(1, 5)})
        self.assertNotIn(b"call_wit_5", result.data)
        previous = 0
        selected = b""
        for lo, hi in result.evidence()["source_ranges"]:
            self.assertGreaterEqual(lo, previous)
            selected += FLAT[lo:hi]
            previous = hi
        self.assertEqual(result.data, selected)
        self.assertEqual(result.evidence()["source_sha256"], sha256(selected).hexdigest())
        self.assertIsNone(goal_module.project(FLAT, ["absent"], []))
        self.assertIsNone(goal_module.project(FLAT, ["call_wit_4", "call_wit_5"], []))
        lines = []
        for m in re.finditer(rb"\bcall_wit_\d+", selected):
            position = f"{m.start()}:{m.end()-1}"
            if selected.endswith(b"Definition ", 0, m.start()):
                lines.append(f"def {position} <> {m[0].decode()}")
            else:
                lines.append(f"R{position} Subject <> {m[0].decode()} def")
        glob = "\n".join(lines)
        result.audit("Subject", glob)
        for changed in ("", glob.replace("Subject", "Imported", 1),
                        glob.replace("call_wit_1 def", "call_wit_2 def", 1),
                        glob.replace("call_wit_1", "call_wit_2", 1)):
            with self.assertRaises(Unsupported):
                result.audit("Subject", changed)

    def test_projection_declines_ambiguous_or_effectful_declarations(self):
        for prefix in (
            b"call_wit_1 -> call_wit_2",  # self or forward dependency
            b"forall (call_wit_2 : Z), call_wit_2 = 0",
            b"Other.call_wit_2", b"ltac:(exact True)", b'"not. (* code *)"',
            b"True (* embedded (* comment *) *)", b"True. Local Open Scope nat_scope",
            b"True. Notation x := False", b'True where "x" := True',
            b"unknown", b"0 = ltac:(exact 1)", b"0 = 1 (* hidden *)",
        ):
            self.assertIsNone(goal_module.project(
                FLAT.replace(b"0 = 0", prefix), ["call_wit_5"], []
            ), prefix)
        for source in (
            b'Notation "x" := 0.', b'Ltac x := idtac.', b'Definition call_wit_3 := True.',
            b"Instance II : True := I.", b"Hint Resolve I.", b"(* unclosed", b"\xff",
        ):
            self.assertIsNone(goal_module.project(FLAT, ["call_wit_1"], [source]), source)
        for source in (
            FLAT.replace(b"call_wit_1.", b"call_wit_2."),
            FLAT.replace(b"call_wit_5", b"call_wit_4"),
            FLAT.replace(b"call_wit_5", b"proof_of_other_wit_5"),
            FLAT.replace(b"Import naive_C_Rules.", b"Import Other."),
            FLAT + b"Definition x := 0.",
        ):
            self.assertIsNone(goal_module.project(source, ["call_wit_1"], []), source)

    def test_only_generated_spines_are_eligible(self):
        def parse(data):
            return goal_module.eligible(data, "Example", ["first_goal"])

        self.assertIn("Local Open Scope Z_scope.", parse(SOURCE).header)
        for change in (
            b"Check nat.", b"Import M.", b"Local Open Scope nat_scope.",
            b"Definition aux := 7.", b'Definition v := 1 where "X" := 1.',
        ):
            self.assertIsNone(parse(SOURCE.replace(b"Module Type", change + b" Module Type")))
        self.assertIsNone(parse(SOURCE.replace(b" : first_goal.", b" : second_goal.")))
        self.assertIsNone(parse(SOURCE + b"Check nat."))
        self.assertIsNone(parse(SOURCE.replace(b"Definition first_goal", b"Definition other")))

    def test_interface_cannot_hide_a_definition_behind_an_assumption(self):
        source = """Definition r := Prop.
Definition proof_of_r := True.
Module Type VC_Correct.
Axiom proof_of_r : r.
Axiom proof_of_proof_of_r : proof_of_r.
End VC_Correct.
"""
        with self.assertRaisesRegex(JobError, "shadows"):
            goal_interface(source)

    def test_split_units_keep_the_group_deadline(self):
        budget = goal_module.GroupBudget(2)
        records = [{"vc": {"proof_roots": [f"root_{i}"]}} for i in range(258)]
        with patch("spectest.auto_decide.time.monotonic", return_value=1):
            units = _proof_units(records, [range(257), [257]], 20000, budget)
            _, _, first = next(units)
            self.assertEqual(first + budget.share(10), 26)
            _, _, split = next(units)
            self.assertEqual(split + budget.adjustment(), 26)
            _, _, last = next(units)
            self.assertEqual(last + budget.adjustment(), 16)

    def test_masking_does_not_confuse_strings_with_nested_comments(self):
        for text in ('"(*""*)"', '(* " (* *)\n . *)', '"é\n*)"', '(* x *)""(* y *)'):
            t = 'A.' + text + 'B.'
            self.assertEqual(_coq_dependency_code(t),
                             'A.' + ''.join('\n' if c == '\n' else ' ' for c in text) + 'B.')
        for t in ('(* unclosed', '(* (* *)', '"a""'):
            with self.assertRaises(JobError):
                _coq_dependency_code(t)

    def test_resolution_is_checked_at_each_use(self):
        mod = goal_module.eligible(SOURCE, "Example", ["first_goal"])
        text = b"Example.first_goal Example.first_goal"
        glob = "R0:17 Example <> first_goal def\nR19:36 Example <> first_goal def\n"
        mod.audit(text, glob)
        for changed in (glob.splitlines()[0], glob.replace(" Example ", " Other ", 1),
                        glob.replace("R19", "R18"), glob.replace("first_goal", "second_goal")):
            with self.assertRaises(Unsupported):
                mod.audit(text, changed)

    def test_single_group_can_slice_but_never_borrow_time(self):
        self.assertTrue(goal_module.worth_sharing(1024**2, 1))
        self.assertFalse(goal_module.worth_sharing(1024, 1))
        budget = goal_module.GroupBudget(1)
        self.assertEqual(budget.share(12), 0)
        self.assertEqual(budget.adjustment(), 0)

    def test_shared_load_cannot_increase_total_budget(self):
        for n in (1, 2, 7):
            budget = goal_module.GroupBudget(n)
            rebate = budget.share(12)
            self.assertAlmostEqual(20 + rebate + (n - 1) * (20 - budget.debit), 20 * n)
            self.assertEqual(budget.adjustment(), rebate)
            self.assertEqual(budget.share(12), 0)
            budget.index = 1
            self.assertEqual(budget.adjustment(), -budget.debit)
            self.assertEqual(budget.share(12), 0)

    def test_independent_proofs_and_changed_declarations(self):
        cc = shutil.which(os.environ.get("COQC", "coqc"))
        if not cc or "version 8.20.1" not in subprocess.check_output([cc, "-v"], text=True):
            self.skipTest("requires the QCP Coq 8.20.1 environment")

        with (TemporaryDirectory() as tmp, coq_objects.entry_dependency_cache(),
              patch.object(goal_module, "worth_sharing", return_value=True)):
            source = Path(tmp, "Subject.v")
            meta = Path(tmp, "manifest.json")
            literal = b"((@cons Z) (3) ((@nil Z)))"
            for data, solved in (
                (SOURCE, (0, 2)), (SOURCE.replace(b":= 2.", b":= 7."), (1,)),
                (FLAT, (0, 2)), (FLAT.replace(b"0 = 0", b"0 = 2"), ()),
                (FLAT.replace(b"0 = 0", b"(eq " + literal + b" " + literal + b")"), (0, 2)),
            ):
                flat = data.startswith(b"From SimpleC.")
                first, second = ("call_wit_1", "call_wit_2") if flat else ("first_goal", "second_goal")
                source.write_bytes(data)
                manifest = {
                    "manifest": str(meta), "target_layout": {},
                    "files": {"goal": str(source)}, "qcip_root": str(bundled_qcip_root()),
                    "immutable_sha256": {"goal": sha256(data).hexdigest()},
                    "coq_dependencies": [], "generated_coq_dependencies": [],
                    "runtime_dependencies": [],
                }
                meta.write_text(json.dumps(manifest))
                records = [
                    {"layout": {}, "check_mode": "exact", "vc": {"proof_roots": [root], "kind": k}}
                    for k, root in (("safety", first), ("safety", second), ("return", first))
                ]
                notes = [{}, {}, {}]
                results = prove_original_batch({"vc": manifest}, records, 20000, diagnostics=notes)
                self.assertEqual(tuple(i for i, r in enumerate(results) if r), solved, notes)
                for i in solved:
                    proof = results[i]
                    self.assertEqual(proof["proof_roots"], records[i]["vc"]["proof_roots"])
                    self.assertEqual(proof["assumptions"], [])
                    self.assertEqual(proof["compiler"]["declarations"]["reused"], i == 2)
                    self.assertIn("Subject.", proof["proof_program"])
                    self.assertEqual(proof["goal_sha256"], sha256(data).hexdigest())
                    projected = proof["compiler"]["declarations"].get("projection")
                    if flat:
                        self.assertEqual(projected, goal_module.project(data, [first, second], []).evidence())
                    else:
                        self.assertIsNone(projected)
