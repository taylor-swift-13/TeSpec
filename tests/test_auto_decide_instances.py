"""Check custom reflection instances and their transitive assumption identities."""

from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from spectest.coq_objects import entry_dependency_cache, runtime_prefix
from spectest.auto_decide import prove_original_decide
from spectest.auto_original_arm import _check_runtime_prelude
from spectest.heap_encoding import Unsupported


class DecideInstanceTests(unittest.TestCase):
    def decide(self, library, proposition, *, runtime_dependencies=(), qcip_root=None):
        compiler = shutil.which(os.environ.get("COQC", "coqc"))
        if not compiler or "version 8.20" not in subprocess.check_output(
            [compiler, "-v"], text=True
        ):
            self.skipTest("requires the compiled QCP Coq 8.20 environment")
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.dict(os.environ, COQC=compiler),
        ):
            work = Path(tmp)
            dep = work / "Domain.v"
            dep.write_text(
                "From Coq Require Import ZArith Classes.DecidableClass.\n" + library
            )
            goal = work / "Original.v"
            goal.write_text(
                "From Coq Require Import ZArith.\nFrom DomainLib Require Import Domain.\n"
                f"Definition target := {proposition}.\n"
                "Module Type VC_Correct. Axiom proof_of_target : target. End VC_Correct.\n"
            )
            manifest = {
                "files": {"goal": str(goal)},
                "immutable_sha256": {"goal": sha256(goal.read_bytes()).hexdigest()},
                "qcip_root": str(qcip_root or Path(__file__).resolve().parents[1] / "runtime/qcip"),
                "target_layout": {},
                "runtime_dependencies": list(runtime_dependencies),
                "generated_coq_dependencies": [],
                "coq_dependencies": [
                    {
                        "module": "DomainLib.Domain",
                        "staged": str(dep),
                        "sha256": sha256(dep.read_bytes()).hexdigest(),
                    }
                ],
                "manifest": str(work / "manifest.json"),
            }
            Path(manifest["manifest"]).write_text(json.dumps(manifest))
            record = {
                "check_mode": "exact",
                "layout": {},
                "vc": {"proof_roots": ["target"]},
            }
            return prove_original_decide({"vc": manifest}, record, 10000)

    def test_transparent_decider_for_an_opaque_user_predicate(self):
        library = """Definition ok (n : Z) := (n * n = 4)%Z.
#[global] Instance dec_ok n : Decidable (ok n) := Z.Decidable_eq_Z (n*n) 4.
Global Opaque ok.
"""
        result = self.decide(library, "ok 2%Z")
        self.assertIsNotNone(result)
        self.assertEqual(result["assumptions"], [])
        self.assertIsNone(self.decide(library, "ok 3%Z"))

    def test_instance_cannot_impersonate_an_allowed_qcp_assumption(self):
        library = """Axiom sizeof_enum_type : False.
#[global] Instance bogus : Decidable False :=
  {| Decidable_witness := true;
     Decidable_spec := conj (fun _ => sizeof_enum_type) (fun _ => eq_refl) |}.
"""
        self.assertIsNone(self.decide(library, "False"))

    def test_imported_existential_uses_witness_forced_by_the_original_equality(self):
        library = """Definition has_odd_value (x : Z) : Prop :=
  exists w : Z, w = x /\\ Z.odd w = true.
"""
        result = self.decide(library, "forall x : Z, x = 5%Z -> has_odd_value x")
        self.assertIsNotNone(result)
        self.assertEqual(result["assumptions"], [])
        self.assertIsNone(self.decide(library, "has_odd_value 4%Z"))

    def test_modified_prelude_object_is_rejected_even_with_original_source(self):
        qcip = Path(__file__).resolve().parents[1] / "runtime/qcip"
        relative = Path("SeparationLogic/Verification/VCPrelude.v")
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / relative
            copy.parent.mkdir(parents=True)
            shutil.copyfile(qcip / relative, copy)
            original = (qcip / relative).with_suffix(".vo")
            shutil.copyfile(original, copy.with_suffix(".vo"))
            _check_runtime_prelude(Path(tmp))
            with copy.with_suffix(".vo").open("ab") as obj:
                obj.write(b"different runtime")
            with self.assertRaises(Unsupported):
                _check_runtime_prelude(Path(tmp))

    def test_runtime_import_outside_prelude_needs_a_pinned_manifest_entry(self):
        library = "From AUXLib Require BinaryTree.\n"
        qcip = Path(__file__).resolve().parents[1] / "runtime/qcip"
        source = qcip / "SeparationLogic/auxlibs/BinaryTree.v"
        obj = source.with_suffix(".vo")
        dep = {
            "module": "AUXLib.BinaryTree",
            "source": str(source),
            "sha256": sha256(source.read_bytes()).hexdigest(),
            "compiled": str(obj),
            "compiled_sha256": sha256(obj.read_bytes()).hexdigest(),
        }
        self.assertIsNone(self.decide(library, "True"))
        result = self.decide(library, "True", runtime_dependencies=[dep])
        self.assertIsNotNone(result)
        self.assertEqual(
            result["compiler"]["qcp_prelude_object_sha256"],
            sha256(
                (qcip / "SeparationLogic/Verification/VCPrelude.vo").read_bytes()
            ).hexdigest(),
        )

    def test_runtime_cut_respects_local_dependencies(self):
        runtime = {"A", "B"}
        graph = {"A": set(), "B": {"A"}, "C": {"B"}, "D": {"C"}}
        self.assertTrue(runtime_prefix(graph, runtime))
        self.assertFalse(runtime_prefix(graph, set()))
        self.assertFalse(runtime_prefix(graph, set(graph)))
        self.assertFalse(runtime_prefix(graph | {"B": {"D"}}, runtime))
        self.assertFalse(runtime_prefix(graph | {"D": set()}, runtime))

    def test_source_only_runtime_is_compiled_privately_and_rechecked(self):
        runtime = Path(__file__).resolve().parents[1] / "runtime/qcip/SeparationLogic"
        with tempfile.TemporaryDirectory() as tmp:
            qcip = Path(tmp)
            base = qcip / "SeparationLogic"
            (base / "examples").mkdir(parents=True)
            for directory in runtime.iterdir():
                if directory.is_dir() and directory.name != "examples":
                    (base / directory.name).symlink_to(directory, target_is_directory=True)
            source = base / "examples/DomainSource.v"
            source.write_text("Definition answer : nat := 42.\n")
            name = "SimpleC.EE.DomainSource"
            dep = {
                "module": name, "source": str(source),
                "sha256": sha256(source.read_bytes()).hexdigest(),
                "compiled": None, "compiled_sha256": None,
            }

            def check(record, suffix=""):
                return self.decide(
                    "Require Import SimpleC.EE.DomainSource.\nDefinition n := answer.\n" + suffix,
                    "n = 42%nat", runtime_dependencies=[record], qcip_root=qcip,
                )

            with entry_dependency_cache():
                evidence = check(dep)
                self.assertFalse(evidence["compiler"]["runtime_prefix_hit"])
                second = check(dep, "Definition local2 := answer.\n")
                self.assertTrue(second["compiler"]["runtime_prefix_hit"])
                self.assertFalse(second["compiler"]["dependency_cache_hit"])
                # The same checked runtime may be used by a local source
                # whose proposition is false. Its goal must still be checked.
                self.assertIsNone(self.decide(
                    "Require Import SimpleC.EE.DomainSource.\nDefinition n := S answer.\n",
                    "n = 42%nat", runtime_dependencies=[dep], qcip_root=qcip,
                ))
            self.assertIsNotNone(evidence)
            self.assertEqual(evidence["compiler"]["compiled_runtime_sources"], {name: dep["sha256"]})
            self.assertFalse(source.with_suffix(".vo").exists())
            self.assertIsNone(check(dep | {"compiled_sha256": "0" * 64}))
            self.assertIsNone(check(dep | {"module": "SimpleC.EE.Wrong"}))
            self.assertIsNone(check(dep | {"sha256": "0" * 64}))
            source.with_suffix(".vo").write_bytes(b"not a pinned object")
            self.assertIsNone(check(dep))

    def test_concrete_induction_and_interval_cases_check_both_directions(self):
        library = r"""
Local Open Scope Z_scope.
Inductive Above (n : Z) : Prop := above : 1 < n -> Above n.
Inductive Span (lo hi : Z) : Prop := single : lo >= hi -> Span lo hi.
Definition segment (xs : list Z) (bound : Z) :=
  exists range : Z * Z,
    (let '(lo, hi) := range in lo = 0 /\ hi = Z.of_nat (List.length xs)) /\
    forall i : Z, 0 <= i < Z.of_nat (List.length xs) ->
      List.nth (Z.to_nat i) xs 0 <= bound.
Definition property (bound : Z) :=
  ~ Above 1 /\ Span 2 2 /\ List.Forall (fun v => 0 < v) (2 :: 7 :: nil)%list /\
  segment (2 :: 7 :: 1 :: nil)%list bound.
"""
        self.assertIsNotNone(self.decide(library, "property 7%Z"))
        self.assertIsNone(self.decide(library, "property 6%Z"))
        self.assertIsNone(self.decide(library, "~ Above 4%Z"))
        self.assertIsNone(self.decide(library, "forall i : Z, (0 <= i < 20 -> i < 8)%Z"))

    def test_permutation_consumes_each_occurrence_once(self):
        library = r"""
From Coq Require Import Sorting.Permutation.
Local Open Scope Z_scope.
Definition rearranged (x : Z) :=
  Permutation (2 :: 1 :: 2 :: nil)%list (1 :: 2 :: x :: nil)%list.
"""
        self.assertIsNotNone(self.decide(library, "rearranged 2%Z"))
        self.assertIsNone(self.decide(library, "rearranged 1%Z"))

    def test_recursive_runtime_load_paths_allow_a_source_only_sibling(self):
        runtime = Path(__file__).resolve().parents[1] / "runtime/qcip/SeparationLogic"
        with tempfile.TemporaryDirectory() as tmp:
            qcip = Path(tmp).resolve()
            base = qcip / "SeparationLogic"
            domain = base / "examples/Model"
            domain.mkdir(parents=True)
            for directory in runtime.iterdir():
                if directory.is_dir() and directory.name != "examples":
                    (base / directory.name).symlink_to(directory, target_is_directory=True)
            deps = []
            for name, code in [
                ("Derived", "Require Import ConstantsForModel. Definition answer := value."),
                ("ConstantsForModel", "Definition value := 23%nat."),
            ]:
                source = domain / (name + ".v")
                source.write_text(code)
                deps.append({
                    "module": "SimpleC.EE.Model." + name, "source": str(source),
                    "sha256": sha256(source.read_bytes()).hexdigest(),
                    "compiled": None, "compiled_sha256": None,
                })
            library = "Require Import SimpleC.EE.Model.Derived. Definition n := answer."
            evidence = self.decide(
                library, "n = 23%nat", runtime_dependencies=deps, qcip_root=qcip,
            )
            self.assertIsNotNone(evidence)
            self.assertEqual(
                evidence["compiler"]["compiled_runtime_sources"],
                {dep["module"]: dep["sha256"] for dep in deps},
            )
            self.assertFalse(list(domain.glob("*.vo")))
            self.assertIsNone(self.decide(
                library, "n = 23%nat", runtime_dependencies=deps[:1], qcip_root=qcip,
            ))
