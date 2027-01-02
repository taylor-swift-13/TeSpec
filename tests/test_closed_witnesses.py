"""Missing logical values on an observed call are proposals, never premises."""

import json
import os
import tempfile
import unittest
from pathlib import Path

from spectest import core, instance


def propose(spec, *, declarations="", values=None, types=None, memory=()):
    text = f"{declarations}\nvoid test(int n) /*@ {spec} */ {{}}"
    case = core.BindCase("one", {"n": 0}, values or {}, types or {}, None,
                         None if memory is None else list(memory))
    return instance.propose(text, core._extern_logic_signatures(text), "test", case, 32)


REL = "/*@ Extern (use : {T} -> (Z -> T -> Assertion) -> Z -> list T -> Assertion) */"


class ClosedWitnesses(unittest.TestCase):
    def test_instantiate_extern_from_a_sibling_under_different_binders(self):
        spec = "With {Item} f (xs : list Item) Require use(f, n, xs) Ensure emp"
        case, generated = propose(spec, declarations=REL)
        self.assertEqual(generated, ["Item", "f", "xs"])
        self.assertEqual(case.types, {"Item": "Z"})
        self.assertEqual(case.values, {
            "f": {"type": "Z -> Z -> Assertion", "rocq": "(fun _ : Z => fun _ : Z => emp)"},
            "xs": [],
        })
        self.assertEqual(case.memory, [])
        # Explicit type instantiation determines the second domain.
        case, _ = propose(spec, declarations=REL, types={"Item": "bool"})
        self.assertEqual(case.values["f"]["type"], "Z -> bool -> Assertion")

    def test_unbound_conflicting_and_shadowed_parameters(self):
        for spec in (
            "With {T} f Require use(f, n, nil) Ensure emp",
            "With f (xs : list Z) (ys : list bool) Require use(f, n, xs) * use(f, n, ys) Ensure emp",
            "With f (xs : list Z) Require exists xs, use(f, n, xs) Ensure emp",
            "With f (xs : option Z) Require use(f, n, xs) Ensure emp",
        ):
            with self.subTest(spec=spec), self.assertRaises(instance.NoInstance):
                propose(spec, declarations=REL)

    def test_explicit_values_are_preserved_and_unsampled_functions_are_out_of_scope(self):
        spec = "With (f : Z -> Z) Require emp Ensure emp"
        case, generated = propose(spec)
        self.assertEqual(generated, ["f"])
        self.assertEqual(case.values["f"]["rocq"], "(fun _ : Z => 0)")
        explicit = {"f": {"type": "Z -> Z", "rocq": "(fun x : Z => x)"}}
        case, generated = propose(spec, values=explicit)
        self.assertEqual((case.values, generated), (explicit, []))
        with self.assertRaises(instance.NoInstance):
            propose(spec, memory=None)

    def test_output_slots_must_have_consistent_types_and_scope(self):
        prefix = "With w Require emp Ensure "
        for post in ("data_at(n, long double, w) * data_at(n, double, w)",
                     "data_at(n, int, w) && w == n", "exists w, data_at(n, float, w)",
                     "data_at(n, opaque, w)", "data_at(n, double, project(w))"):
            with self.subTest(post=post), self.assertRaises(instance.NoInstance):
                propose(prefix + post)
        for kind, fp in (("long double", "fp128"), ("double", "fp64"), ("float", "fp32")):
            case, generated = propose(prefix + f"data_at(n, {kind}, w)")
            self.assertEqual(generated, ["w"])
            self.assertEqual(case.values["w"], {"type": fp, "qcp": f"{fp}(0.0)"})
        case, generated = propose(prefix + "data_at(n, int, w)", values={"w": 15})
        self.assertEqual((case.values, generated), ({"w": 15}, []))

    @unittest.skipUnless(os.environ.get("SAC_SYMEXEC"), "requires QCP")
    def test_both_arms_check_the_original_post_against_the_actual_store(self):
        for kind, expr, verdict in (("long double", "0.0L", "PASS"), ("int", "1", "FAIL")):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as tmp:
                folder = Path(tmp)
                source = folder / "fill.c"
                source.write_text(
                    f"void fill({kind} *p) /*@ With w Require undef_data_at(p, {kind}) "
                    f"Ensure data_at(p, {kind}, w) */ {{ *p = {expr}; }}\n")
                path = folder / "job.json"
                path.write_text(json.dumps({
                    "source": str(source), "function": "fill",
                    "qcp": {"execution": "both", "binary": os.environ["SAC_SYMEXEC"]},
                    "binds": [{"args": {"p": 4096},
                               "memory": [{"address": 4096, "type": kind, "value": None}]}],
                }))
                report = core.run_job(path, folder / "out")
                for mode in ("inline", "modular"):
                    case, = json.loads(Path(report["branches"][mode]["report"]).read_bytes())["results"]
                    self.assertEqual(case["generated_inputs"], ["w"])
                    self.assertEqual(case["precondition_result"], "SAT")
                    self.assertEqual(case["status"], verdict)
