from pathlib import Path
import tempfile
import unittest

from spectest.core import (
    JobError,
    _stage_source_coq_dependencies,
    _runtime_coq_module,
    _write_vc_manifest,
)


class RuntimeDependencyOwnershipTests(unittest.TestCase):
    def fixture(self, root):
        runtime = root / "qcp"
        module = runtime / "SeparationLogic/examples/Domain/Shapes.v"
        module.parent.mkdir(parents=True)
        module.write_text("Definition shape := True.\n")
        source = root / "case/input.c"
        source.parent.mkdir()
        source.write_text("/*@ Import Coq Require Import SimpleC.EE.Domain.Shapes */")
        return runtime, module, source

    def test_runtime_import_is_pinned_without_copying_into_task_namespace(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            runtime, module, source = self.fixture(root)
            compiled = module.with_suffix(".vo")
            compiled.write_bytes(b"compiled fixture; not proof evidence")
            imports = []
            tasks = _stage_source_coq_dependencies(
                source, source, runtime, root / "vc", runtime_dependencies=imports
            )
            self.assertEqual(tasks, [])
            self.assertFalse((root / "vc/dependencies").exists())
            self.assertEqual(imports[0]["module"], "SimpleC.EE.Domain.Shapes")
            self.assertEqual(imports[0]["source"], str(module))
            self.assertEqual(imports[0]["compiled"], str(compiled))
            self.assertEqual(imports[0]["origin"], "pinned-runtime")

    def test_missing_compiled_runtime_module_is_explicit(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            runtime, _, source = self.fixture(root)
            imports = []
            _stage_source_coq_dependencies(
                source, source, runtime, root / "vc", runtime_dependencies=imports
            )
            self.assertIsNone(imports[0]["compiled"])
            self.assertIsNone(imports[0]["compiled_sha256"])

    def test_changed_local_copy_cannot_impersonate_runtime_module(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            runtime, _, source = self.fixture(root)
            (source.parent / "Shapes.v").write_text("Definition shape := False.\n")
            with self.assertRaisesRegex(JobError, "shadows pinned runtime"):
                _stage_source_coq_dependencies(source, source, runtime, root / "vc")

    def test_source_only_closure_stops_at_objects_and_deduplicates_imports(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            runtime, module, source = self.fixture(root)
            module.write_text("Require Import Terms. From AUXLib Require Import Bounds.")
            sibling = module.with_name("Terms.v")
            sibling.write_text("From AUXLib Require Export Bounds.")
            bounds = runtime / "SeparationLogic/auxlibs/Bounds.v"
            bounds.parent.mkdir()
            bounds.write_text("From AUXLib Require Import Other.")
            bounds.with_suffix(".vo").write_bytes(b"object")
            bounds.with_name("Other.v").write_text("Definition other := True.")
            imports = []
            tasks = _stage_source_coq_dependencies(
                source, source, runtime, root / "vc", runtime_dependencies=imports
            )
            self.assertEqual(tasks, [])
            self.assertEqual(
                [item["module"] for item in imports],
                ["AUXLib.Bounds", "SimpleC.EE.Domain.Terms", "SimpleC.EE.Domain.Shapes"],
            )
            (source.parent / "Terms.v").write_text("Definition conflicting := True.")
            with self.assertRaisesRegex(JobError, "shadows pinned runtime"):
                _stage_source_coq_dependencies(
                    source, source, runtime, root / "conflict", runtime_dependencies=[]
                )

    def test_example_lookup_requires_matching_subdirectory_and_identical_sources(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            runtime, module, source = self.fixture(root)
            source.write_text("/*@ Import Coq Require Import Rules */")
            for vendor in ("First", "Second"):
                library = module.parents[1] / vendor / "case/Rules.v"
                library.parent.mkdir(parents=True)
                library.write_text("Definition rule := True.")
            logical = "SimpleC.EE.case.Rules"
            self.assertIsNone(_runtime_coq_module("SimpleC.EE.elsewhere.Rules", runtime))
            self.assertEqual(_runtime_coq_module(logical, runtime).read_bytes(), library.read_bytes())
            staged, = _stage_source_coq_dependencies(source, source, runtime, root / "vc")
            self.assertEqual(Path(staged["staged"]).read_bytes(), library.read_bytes())
            library.write_text("Definition rule := False.")
            self.assertIsNone(_runtime_coq_module(logical, runtime))
            self.assertEqual(
                _stage_source_coq_dependencies(source, source, runtime, root / "other"), []
            )
            exact = module.parents[1] / "case/Rules.v"
            exact.parent.mkdir()
            exact.write_text("Definition exact_rule := True.")
            self.assertEqual(_runtime_coq_module(logical, runtime), exact)

    def test_task_library_recursively_importing_runtime_keeps_its_own_identity(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            runtime, _, source = self.fixture(root)
            source.write_text("/*@ Import Coq Require Import Task */")
            (source.parent / "Task.v").write_text(
                "Require Import SimpleC.EE.Domain.Shapes.\nDefinition task := shape."
            )
            imports = []
            tasks = _stage_source_coq_dependencies(
                source, source, runtime, root / "vc", runtime_dependencies=imports
            )
            self.assertEqual([item["module"] for item in tasks], ["Task"])
            self.assertEqual(
                [item["module"] for item in imports], ["SimpleC.EE.Domain.Shapes"]
            )

    def test_include_only_import_is_pinned_and_ambiguity_fails_closed(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            runtime, _, source = self.fixture(root)
            header_dir = root / "include"
            other_dir = root / "other"
            header_dir.mkdir()
            other_dir.mkdir()
            source.write_text("/*@ Import Coq Require Import Domain.Library */")
            module = header_dir / "Domain/Library.v"
            module.parent.mkdir()
            module.write_text("Definition shape := True.")
            opts = {"include_dirs": [header_dir, other_dir]}
            tasks = _stage_source_coq_dependencies(
                source, source, runtime, root / "vc", **opts
            )
            self.assertEqual([item["module"] for item in tasks], ["Domain.Library"])
            self.assertEqual(Path(tasks[0]["staged"]).read_bytes(), module.read_bytes())
            conflict = other_dir / "Domain/Library.v"
            conflict.parent.mkdir()
            conflict.write_text("Definition shape := False.")
            self.assertEqual(
                _stage_source_coq_dependencies(
                    source, source, runtime, root / "conflict", **opts
                ),
                [],
            )

    def test_generated_definition_is_pinned_in_auto_context(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            runtime, _, source = self.fixture(root)
            vc_dir = root / "vc"
            vc_dir.mkdir()
            generated = vc_dir / "input_def.v"
            generated.write_text("Record Sample : Type := MakeSample { field : Z }.")
            manifest = _write_vc_manifest(
                vc_dir, source, source, runtime, "f", "sample"
            )
            [dep] = manifest["generated_coq_dependencies"]
            self.assertEqual(dep["module"], "input_def")
            self.assertEqual(Path(dep["staged"]), generated)
            self.assertEqual(len(dep["sha256"]), 64)
            self.assertNotIn(
                "input_def", [dep["module"] for dep in manifest["coq_dependencies"]]
            )

    def test_logical_load_path_resolves_multiple_runtime_roots(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for folder, module in (
                ("auxlibs", "AUXLib.Tools"),
                ("stdlib", "SimpleC.StdLib.Tools"),
                ("examples/Domain", "SimpleC.EE.Domain.Tools"),
            ):
                source = root / "SeparationLogic" / folder / "Tools.v"
                source.parent.mkdir(parents=True, exist_ok=True)
                source.write_text("Definition tool := True.")
                self.assertEqual(_runtime_coq_module(module, root), source)


if __name__ == "__main__":
    unittest.main()
