"""Test the actual modular VC, including the branch that follows a field read."""
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from spectest.auto_root_witnesses import root_bodies


BINARY = Path(os.getenv("TESPEC_TEST_EXECUTOR") or os.getenv("SAC_SYMEXEC")
              or Path(__file__).resolve().parents[1] / "bin/tespec-symexec").resolve()
CELLS = "4096:I32:2,4100:I32:7"
SOURCE = """/*@ Extern Coq (ok : Z -> Prop) */
struct record { int left; int right; };
int target(struct record *p)
  /*@ Require p == 4096 && data_at(4100,int,7) * data_at(4096,int,2)
      Ensure __return == 4 && data_at(4100,int,7) * data_at(4096,int,2) */
{
  /*@ Assert p == p@pre && ok(p->right) && data_at(4096,int,2) */
  if (p->right != 7) return 9;
  return 4;
}
"""


class BoundaryCellWitnessTests(unittest.TestCase):
    def check(self, source, cells=CELLS, *, roots="entailment", mode="modular"):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "input.c").write_text(source)
            reply = subprocess.run([
                str(BINARY), "--arch=32", "--input-file=input.c", "--full-auto",
                "--Json-output", "--emit-residual-vc", "--no-strategy-gen",
                "--coq-output-dir", "vc", "--no-logic-path", "--disable-solver-info",
                "--no-exec-info", "--function", "target", "--concrete-bindings",
                "--execution-strategy", mode, "--call-vc", "--invariant-vc",
                *(["--assertion-vc", "--concrete-entry"] if mode == "modular"
                  else ["--concrete-instance"]), "--entry-cells", cells,
            ], cwd=tmp, capture_output=True, timeout=12, check=True)
            case = json.loads(reply.stdout)["spec_test"]
            self.assertEqual(case["precondition_result"], "SAT")
            self.assertTrue(case["completed"])
            exits = [v for v in case["vc_results"] if v["kind"] == "return"]
            names = [n for v in case["vc_results"] if v["kind"] == roots for n in v["proof_roots"]]
            self.assertTrue(names)
            goals = root_bodies(Path(tmp, "vc", "input_goal.v").read_bytes(), names)
            self.assertEqual(set(names), goals.keys())
            return case, "\n".join(goals.values()), exits

    def test_heap_cell_is_not_a_local_when_its_value_equals_its_address(self):
        for mode in ("inline", "modular"):
            for value in (4096, 4097):
                with self.subTest(mode=mode, value=value):
                    cell = f"data_at(4096,int,{value})"
                    source = ("int target(void) /*@ Require " + cell +
                              " Ensure __return == 1 && emp */ { return 1; }")
                    case, goal, _ = self.check(source, f"4096:I32:{value}",
                                               roots="return", mode=mode)
                    self.assertNotEqual(case["overall"], "PASS")
                    self.assertIn(f"(4096) # Int  |-> {value}", goal.partition("|--")[0])

    def test_frozen_inputs_after_a_complete_cut(self):
        source = """/*@ Extern Coq (observed : Z -> Z -> Z -> Prop) */
/*@ Extern Coq (part : Z -> Z -> Assertion) */
int target(int k)
 /*@ With (g : Z)
     Require k == 17 && g == 23 && data_at(4096,int,5)
     Ensure observed(k, g, __return) && part(4096,1) * part(4096,2) */
{
 /*@ Assert exists t, observed(t,k,g) && t == k && k == k@pre &&
                     t == g - 6 && part(4096,1) * part(4096,2) */
 return 7;
}
"""
        case, goal, exits = self.check(source, "4096:I32:5", roots="return")
        self.assertEqual(case["overall"], "UNKNOWN")
        self.assertIn("observed 17 23 7 ", goal)
        self.assertIn("observed t 17 23 ", goal)
        self.assertNotIn("observed k g 7 ", goal)
        self.assertTrue(all("observed(17, 23, 7)" in e["goal"] for e in exits))
        # An output binder can use the same spelling as an input.
        shadowed = source.replace("Ensure observed", "Ensure exists g, g == 9 && observed")
        _, goal, _ = self.check(shadowed, "4096:I32:5", roots="return")
        self.assertRegex(goal, r"EX \(g(?:_\d+)?: Z\)")
        self.assertRegex(goal, r"observed 17 g(?:_\d+)? 7 ")

    def test_opaque_guard_and_neighbor_survive_concrete_projection(self):
        for text in (SOURCE, SOURCE.replace("int right;", "struct { int right; } inner;")
                     .replace("p->right", "p->inner.right")):
            case, body, exits = self.check(text)
            self.assertEqual(case["overall"], "UNKNOWN")
            self.assertIn("(ok 7 ", body)
            self.assertNotIn("EX (", body)
            self.assertEqual([v["status"] for v in exits], ["VALID"])
            self.assertIn("store(4096, 2,", exits[0]["path"])

    def test_intervening_write_and_false_guard(self):
        text = SOURCE.replace("  /*@ Assert", "  *((int*)4100) = 3;\n  /*@ Assert")
        text = text.replace("!= 7", "!= 3").replace("4 && data_at(4100,int,7)", "4 && data_at(4100,int,3)")
        _, body, exits = self.check(text)
        self.assertIn("(ok 3 ", body)
        self.assertEqual([v["status"] for v in exits], ["VALID"])
        case, body, _ = self.check(SOURCE.replace("ok(p->right)", "ok(p->right) && p->right == 8"))
        self.assertEqual(case["overall"], "FAIL")
        self.assertIn("(7 = 8)", body)

    def test_symbolic_successors_do_not_reuse_the_entry_value(self):
        for text in (
            "void change(int *q) /*@ Require data_at(q,int,7) Ensure exists n, data_at(q,int,n) */;\n"
            + SOURCE.replace("  /*@ Assert", "  change((int*)4100);\n  /*@ Assert"),
            SOURCE.replace("  /*@ Assert", "  /*@ Assert exists (n:Z), p == p@pre && "
                           "p->right == n && data_at(4096,int,2) */\n  /*@ Assert"),
            SOURCE.replace("/*@ Assert", "/*@ Inv Assert").replace("  if (", "  while (0) {}\n  if ("),
        ):
            case, body, exits = self.check(text)
            self.assertEqual(case["overall"], "UNKNOWN")
            self.assertIn("EX (p_right: Z)", body)
            self.assertEqual(len(exits), 2)

    def test_ambiguous_or_ill_typed_slots_are_not_read(self):
        # A full abstract assertion leaves an exact spatial VC even when
        # structural frame matching cannot consume the proposed cells.
        text = ("/*@ Extern Coq (block : Z -> Assertion) */\n" +
                SOURCE.replace("ok(p->right) &&", "ok(p->right) && block(4096) *"))
        for variant, cells in (
            (text.replace("int right", "unsigned right"), CELLS),
            (text.replace("ok : Z", "ok : fp32").replace("int right", "float right")
             .replace("!= 7", "!= 7.0f"), CELLS),
            (text.replace("block(4096)", "block(4096) * data_at(4102,short,0)"), CELLS),
            (text.replace("block(4096)", "block(4096) * data_at(4100,int,6)"), CELLS),
            (text.replace("4096", "4294967288").replace("4100", "4294967292")
             .replace("int right;", "int right; int end;"), "4294967288:I32:2,4294967292:I32:7"),
        ):
            _, body, _ = self.check(variant, cells)
            self.assertIn("EX (p_right:", body)
            self.assertIn("(ok p_right ", body)


class ObservedFoldTests(unittest.TestCase):
    def test_injection_can_be_absent(self):
        import shutil
        import time
        from spectest import auto_decide as ad
        from spectest.core import bundled_qcip_root
        from tests.test_pure_fibers import HEADER

        compiler = shutil.which(os.environ.get("COQC", "coqc"))
        if not compiler or "version 8.20.1" not in subprocess.check_output([compiler, "-v"], text=True):
            self.skipTest("requires QCP's Rocq runtime")
        raw = (HEADER + """
Inductive pair_snapshot := Snapshot (x y:Z).
Definition same := forall n:Z, (n # Int |-> 4) |-- (n # Int |-> 4).
Definition deep := forall n m:Z, Snapshot 1 2 = Snapshot n m ->
    (n # Int |-> m) |-- (1 # Int |-> 2).
""").encode()
        manifest = dict(files={"goal": "Example.v"}, coq_dependencies=[], generated_coq_dependencies=[],
                        runtime_dependencies=[], qcip_root=str(bundled_qcip_root()))
        lemmas = [f"Lemma checked_{i} : {r}. Proof. unfold {r}. structural_entailment. Qed.\n"
                  for i, r in enumerate(("same", "deep"))]
        script = ad._audited_program(ad._TACTICS, lemmas, len(lemmas))
        log = ad._compile_original(manifest, None, raw, script, time.monotonic() + 25)
        ad._verified_assumptions(log, len(lemmas))

    def test_reordering_does_not_authorize_changed_contents(self):
        import shutil
        import time
        from spectest import auto_decide
        from spectest.auto_bound_entry import bound_post_program
        from spectest.core import bundled_qcip_root
        from tests.test_pure_fibers import HEADER

        compiler = shutil.which(os.environ.get("COQC", "coqc"))
        if not compiler or "version 8.20.1" not in subprocess.check_output([compiler, "-v"], text=True):
            self.skipTest("requires QCP's Rocq runtime")
        definitions = """
Inductive observation := Tagged (v:Z).
Definition block (p:Z) (s:observation) : Assertion :=
 match s with Tagged v => (p # Int |-> 7) ** ((p+4) # Int |-> v) end.
"""
        fold = """((104) # Int |-> 23) ** ((120) # Int |-> 2) ** ((100) # Int |-> 7)
            |-- block 100 (Tagged 23) ** ((120) # Int |-> 2)"""
        project = """forall (n:Z) (E:Tagged 23 = Tagged n),
            ((100) # Int |-> 7) ** ((104) # Int |-> n)
            |-- “ n = 23 ” && block 100 (Tagged 23)"""
        roots = dict(pack=fold, stale=fold.replace("Tagged 23", "Tagged 12"),
                     read=project, wrong=project.replace("n = 23", "n = 12"))
        raw = (HEADER + definitions + "".join(
            f"Definition {name} := {body}.\n" for name, body in roots.items())).encode()
        manifest = dict(files={"goal": "Example.v"}, coq_dependencies=[], generated_coq_dependencies=[],
                        runtime_dependencies=[], qcip_root=str(bundled_qcip_root()))
        script = bound_post_program(list(roots), [], {}, {}, check_return=False, raw=raw, batch_seconds=16)
        self.assertIn("permute_observed ::= exit_permute", script)
        known = bound_post_program(["pack"], [], {}, {}, check_return=False, raw=raw, refolds=["pack"])
        self.assertNotIn("permute_observed ::= exit_permute", known)
        self.assertIn("first [solve [timeout 4 bound_post]", known)
        log = auto_decide._compile_original(manifest, None, raw,
            auto_decide._batch_program(script, list(roots)), time.monotonic() + 35)
        auto_decide._verified_assumptions(log, len(roots))
        self.assertEqual(auto_decide._batch_roots(log, list(roots)), ["pack", "read"])
