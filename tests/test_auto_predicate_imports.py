"""Translation-unit ownership must survive renaming, relocation and cache hits."""

import json
import runpy
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from spectest import coq_objects, core
from spectest.errors import JobError
from spectest.predicate_imports import (
    audit_job,
    inspect_predicates,
    missing_leaves,
    qualify_job,
)


class PredicateImports(unittest.TestCase):
    def test_repeated_imports_and_paths_do_not_share_mutable_lists(self):
        source = "From Lib Require Import A B."
        core._coq_required_modules(source).clear()
        self.assertEqual(core._coq_required_modules(source), ["Lib.A", "Lib.B"])
        module = source + " (* " + "x" * 2048 + " *)"
        core._coq_required_modules(module).clear()
        before = core._module_imports.cache_info().hits
        self.assertEqual(core._coq_required_modules(module), ["Lib.A", "Lib.B"])
        self.assertEqual(core._module_imports.cache_info().hits, before + 1)
        self.assertEqual(core._coq_required_modules(module + " Require C."), ["Lib.A", "Lib.B", "C"])
        first = core._coq_load_path_args(self.runtime, self.base, self.source.parent)
        first.clear()
        second = core._coq_load_path_args(self.runtime, self.base)
        self.assertIn("SimpleC.EE", second)
        self.assertNotIn(str(self.source.parent), second)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.runtime = self.base / "runtime"
        self.source = self.base / "examples/app.c"
        self.source.parent.mkdir()
        self.env = SimpleNamespace(qcip_root=self.runtime, include_dirs=())
        self.decl = "/*@ Extern Coq (heap_view : (Z -> Z) -> Z -> Assertion) */"
        self.definition = "Definition heap_view f p := f p."
        self.spec = "Require heap_view(k,p) Ensure emp"

    def module(self, directory, body, name="Views"):
        path = self.runtime / "SeparationLogic/examples" / directory / (name + ".v")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body)
        return path

    def inspect(self, modules="Views"):
        source = f"/*@ Import Coq Require Import {modules} */\n" + self.decl
        return inspect_predicates(self.source, source, self.spec, self.env)

    def test_qualified_module_members_do_not_leak_into_the_outer_scope(self):
        self.module(
            "A",
            f"Module Outer. Section Contexts. Module Inner. "
            f"{self.definition} End Inner. End Contexts. End Outer.",
        )
        with patch(
            "spectest.predicate_imports._check_names",
            return_value="visibility_unverified",
        ) as fallback:
            self.assertFalse(self.inspect()["eligible"])
            fallback.assert_called_once()
            self.decl = self.decl.replace("heap_view", "Outer::Inner::heap_view")
            self.spec = self.spec.replace("heap_view", "Outer::Inner::heap_view")
            self.assertTrue(self.inspect()["eligible"])
            fallback.assert_called_once()

    def test_relative_name_is_scoped_and_never_chosen_by_search_order(self):
        self.module("East", self.definition)
        self.module("West", self.definition.replace("f p.", "p."))
        audit = self.inspect()
        self.assertFalse(audit["eligible"])
        self.assertEqual(audit["issues"][0]["reason"], "unresolved_module")
        self.assertFalse(audit["aliases"])
        self.assertTrue(self.inspect("SimpleC.EE.West.Views")["eligible"])
        self.assertFalse(self.inspect("SimpleC.EE.Missing.Views")["eligible"])
        # A local module belongs to the translation unit.
        self.source.with_name("Views.v").write_text(self.definition)
        self.assertEqual(self.inspect()["aliases"], {})
        self.assertTrue(self.inspect()["eligible"])

    def test_same_shape_with_different_field_strings_is_a_conflict(self):
        for folder in ["East", "West"]:
            self.module(folder, f'Definition heap_view := "{folder}".')
        self.assertFalse(self.inspect()["eligible"])

    def test_reexport_requires_agreement_of_the_whole_sibling_chain(self):
        for dist in ("A", "B"):
            self.module(dist, f"From SimpleC.EE.{dist} Require Export Model.")
            self.module(dist, self.definition, "Model")
        a = self.inspect()
        self.assertTrue(a["eligible"])
        self.assertEqual(len(a["modules"]["Views"]["compared"]), 4)
        self.module("B", "Definition heap_view f p := p.", "Model")
        self.assertFalse(self.inspect()["eligible"])

    def test_opaque_proofs_can_differ_but_statements_and_effects_cannot(self):
        for dist, proof in (
            ("X", "exact I."),
            ("Y", "(*nested (* . *)*) constructor."),
        ):
            self.module(
                dist, self.definition + f" Lemma ok : True. Proof. {proof} Qed."
            )
        self.assertTrue(self.inspect()["eligible"])
        for extra in (
            "Lemma ok : False. Proof. exact I. Qed.",
            "Lemma ok : True. Proof. constructor. Defined.",
            "Lemma ok : True. Proof. Admitted.",
            "Lemma ok : True. Proof. Set Implicit Arguments. exact I. Qed.",
        ):
            with self.subTest(extra=extra):
                self.module("Y", self.definition + " " + extra)
                self.assertFalse(self.inspect()["eligible"])

    def test_two_explicit_owners_and_no_owner_are_distinct(self):
        self.module("D", self.definition)
        self.module("D", self.definition, "Shapes")
        self.assertEqual(
            self.inspect("SimpleC.EE.D.Views SimpleC.EE.D.Shapes")["issues"][0][
                "reason"
            ],
            "ambiguous_predicate",
        )
        self.assertEqual(
            self.inspect("Unknown")["issues"][0]["reason"], "missing_module"
        )
        with patch(
            "spectest.predicate_imports._check_names",
            return_value="visibility_unverified",
        ):
            x = inspect_predicates(self.source, self.decl, self.spec, self.env)
            self.assertEqual(x["issues"][0]["reason"], "visibility_unverified")

    def test_toolchain_error_is_distinct_from_an_absent_symbol(self):
        for detail in (b"wrong compiler", "missing switch"):
            with (
                self.subTest(detail=detail),
                patch(
                    "spectest.auto_original_arm._compile_original",
                    side_effect=subprocess.CalledProcessError(
                        1, ["compiler"], stderr=detail
                    ),
                ),
            ):
                result = inspect_predicates(self.source, self.decl, self.spec, self.env)
                self.assertEqual(result["issues"][0]["reason"], "visibility_unverified")

    def test_omitted_constructor_is_unique_and_from_the_selected_provider(self):
        path = self.module(
            "Lib",
            "Inductive Shape : Type := "
            "| vacant : Shape | fork : Shape -> Z -> Shape -> Shape.",
        )
        header = self.source.with_name("view.h")
        header.write_text(
            "/*@ Import Coq Require Import Views */\n"
            "/*@ Extern (Shape :: *) */\n"
            "/*@ Extern (fork : Shape -> Z -> Shape -> Shape) */\n"
        )
        self.source.write_text(
            '#include "view.h"\nint f(void) /*@ Require emp Ensure emp */ {return 0;}'
        )
        job = self.base / "job.json"
        job.write_text(
            json.dumps(
                {
                    "source": "examples/app.c",
                    "function": "f",
                    "qcp": {"qcip_root": str(self.runtime), "binary": str(self.source)},
                }
            )
        )
        audit = audit_job(job)
        leaves = missing_leaves(job, audit)
        self.assertEqual(leaves, {"Shape": "vacant"})
        staged = qualify_job(job, self.base / "stage", audit, leaves=leaves)
        self.assertIn(
            "vacant : Shape", Path(json.loads(staged.read_text())["source"]).read_text()
        )
        self.assertNotIn("vacant", header.read_text())
        self.assertNotIn("vacant", self.source.read_text())
        path.write_text(
            path.read_text().replace("| vacant", "| other : Shape | vacant")
        )
        with self.assertRaisesRegex(JobError, "changed constructor provider"):
            missing_leaves(job, audit)
        self.assertEqual(missing_leaves(job, audit_job(job)), {})

    def test_selected_spec_and_staged_include_preserve_the_original(self):
        self.module("A", self.definition)
        alternate = self.module("B", self.definition)
        header = self.source.with_name("model.h")
        header.write_text(
            "/*@ Import Coq Require Import Views */\n"
            + self.decl
            + "\n//@ Extern (ghost : Prop)\n"
        )
        self.source.write_text(
            '#include "model.h"\nint f(int p)\n/*@ active Require emp Ensure heap_view(k,p) */\n/*@ other Require ghost Ensure emp */\n{ return p; }\n'
        )
        job = self.base / "job.json"
        job.write_text(
            json.dumps(
                {
                    "source": "examples/app.c",
                    "function": "f",
                    "spec": "active",
                    "qcp": {"qcip_root": str(self.runtime), "binary": str(self.source)},
                }
            )
        )
        audit = audit_job(job)
        self.assertTrue(audit["eligible"])
        self.assertEqual(list(audit["predicates"]), ["heap_view"])
        staged = qualify_job(job, self.base / "resolved", audit)
        self.assertIn(
            "SimpleC.EE.A.Views", next(staged.parent.rglob("model.h")).read_text()
        )
        self.assertNotIn("SimpleC.EE", header.read_text())
        alternate.write_text("Definition heap_view f p := p.")
        with self.assertRaisesRegex(JobError, "changed predicate alternative"):
            qualify_job(job, self.base / "later", audit)

    def test_corpus_quarantines_once_before_limit_and_uses_the_qualified_job(self):
        self.module("D", self.definition)
        self.source.write_text(
            "/*@ Import Coq Require Import Missing */\nint g(void) /*@ Require emp Ensure emp */ {return 0;}"
        )
        self.source.with_name("second.c").write_text(
            "/*@ Import Coq Require Import Views */\nint f(void) /*@ Require emp Ensure emp */ {return 0;}"
        )
        output = self.base / "results"
        observed = []

        def run(job, directory):
            data = json.loads(job.read_bytes())
            observed.append(Path(data["source"]).read_text())
            return {"results": [], "summary": {}}

        script = Path(__file__).resolve().parents[1] / "scripts/run-qcp-corpus.py"
        argv = [
            str(script),
            "--examples",
            str(self.source.parent),
            "--runtime",
            str(self.runtime),
            "--binary",
            str(self.source),
            "--output",
            str(output),
            "--limit",
            "1",
        ]
        with (
            patch("spectest.core.run_job", side_effect=run),
            patch.object(sys, "argv", argv),
            patch.object(sys, "path", list(sys.path)),
        ):
            main = runpy.run_path(str(script))["main"]
            self.assertEqual(main(), 0)
        report = json.loads((output / "report.json").read_bytes())
        self.assertEqual((report["specs_selected"], report["excluded_count"]), (1, 1))
        self.assertEqual(report["excluded"][0]["issues"][0]["reason"], "missing_module")
        self.assertEqual(len(observed), 2)
        for source in observed:
            self.assertIn("SimpleC.EE.D.Views", source)


class DependencyObjects(unittest.TestCase):
    def test_compiler_prelude_and_generated_bytes_partition_reuse(self):
        with (
            tempfile.TemporaryDirectory() as tmp,
            coq_objects.entry_dependency_cache(),
            patch.dict("os.environ", {}, clear=True),
        ):
            root = Path(tmp)
            tool = root / "compiler"
            prelude = root / "Verification/VCPrelude.vo"
            prelude.parent.mkdir()
            unit = root / "Part.v"
            for f in (tool, prelude, unit):
                f.write_bytes(b"original")
            obj = unit.with_suffix(".vo")
            obj.write_bytes(b"checked")

            def key():
                return coq_objects.dependency_key(
                    root,
                    prelude.read_bytes(),
                    {"path": str(tool), "sha256": tool.read_bytes()},
                    {"Part": unit.read_bytes()},
                    (),
                    (),
                )

            original = key()
            self.assertIsNotNone(original)
            coq_objects.remember(original, root, [Path("Part.vo")])
            obj.write_bytes(b"corrupt on disk")
            self.assertTrue(coq_objects.restore(original, root))
            self.assertEqual(obj.read_bytes(), b"checked")
            for f in (tool, prelude, unit):
                f.write_bytes(b"changed")
                self.assertFalse(coq_objects.restore(key(), root))
                f.write_bytes(b"original")

    def test_dependency_order_and_runtime_ownership(self):
        def key(modules, sources=()):
            return coq_objects.dependency_key(
                "root",
                "prelude",
                {"path": "coqc", "sha256": "compiler"},
                {"X": b"library"},
                sources,
                modules,
            )

        one = {"module": "A", "sha256": "first", "compiled_sha256": "obj"}
        two = {"module": "B", "sha256": "second", "compiled_sha256": None}
        self.assertEqual(key([one, two]), key([two, one]))
        self.assertNotEqual(key([one, two]), key([one, two], ("X",)))
        self.assertNotEqual(key([one]), key([dict(one, compiled_sha256="different")]))
