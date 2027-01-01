"""Full executor regressions for Require -> one execution -> Ensure."""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from spectest.core import JobError, bundled_qcp_binary, run_job
from spectest.preflight import export_program_preflight

ROOT = Path(__file__).resolve().parents[1]
BINARY = Path(os.environ.get("TESPEC_TEST_EXECUTOR", bundled_qcp_binary()))
PICK = """int pick(int x)
/*@ Require (x == 0 && emp) || (x == 1 && emp)
    Ensure __return == x && emp */
{ return x; }
"""
BUMP = """int bump(int *p)
/*@ inc With (v: Z)
    Require 7 <= v && v <= 9 && data_at(p, int, v)
    Ensure __return == v + 1 && data_at(p@pre, int, v + 1) */
/*@ heap With (v: Z)
    Require 7 <= v && v <= 9 && data_at(p, int, v)
    Ensure __return == v + 1 && data_at(p@pre, int, v) */
/*@ result With (v: Z)
    Require 7 <= v && v <= 9 && data_at(p, int, v)
    Ensure __return == v && data_at(p@pre, int, v + 1) */
{ *p = *p + 1; return *p; }
"""


@unittest.skipUnless(importlib.util.find_spec("z3"), "requires z3-solver")
class ConcreteInstanceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.source = self.base / "program.c"
        self.job = self.base / "job.json"
        self.out = self.base / "out"

    def execute(self, program, function, *, config=None, **extra):
        self.source.write_text(program)
        job = {
            "source": str(self.source),
            "function": function,
            "qcp": {"execution": "inline", "binary": str(BINARY), **(config or {})},
        }
        self.job.write_text(json.dumps({**job, **extra}))
        return run_job(self.job, self.out)["results"]

    def test_nonclosed_rocq_values_cannot_admit_a_test(self):
        source = """int select_key(int key)
        /*@ With (h : Z -> Z) Require emp Ensure __return == key && emp */
        { return key; }"""
        binds = [
            {
                "id": name,
                "args": {"key": 8},
                "values": {"h": {"type": "Z -> Z", "rocq": expr}},
            }
            for name, expr in (
                ("captured", "(fun n : Z => key)"),
                ("wrong_type", "True"),
            )
        ]
        cases = self.execute(source, "select_key", binds=binds)
        for case in cases:
            self.assertEqual(case["status"], "UNKNOWN", case.get("reason"))
            self.assertEqual(case["reason"], "unchecked_logic_input")
            self.assertFalse(case["instance"]["complete"])

    def test_struct_address_and_observed_fields(self):
        source = """struct Pair { int a; int b; };
        int take(struct Pair item)
        /*@ With u v
            Require store(&item.a,u) * store(&item.b,v)
            Ensure __return == v && emp */
        { return item.b; }"""
        cells = [
            {"address": 64, "type": "int", "value": 3},
            {"address": 68, "type": "int", "value": -8},
        ]
        bind = {"args": {"item": 64}, "values": {"u": 3, "v": -8}, "memory": cells}
        (case,) = self.execute(source, "take", binds=[bind])
        self.assertEqual(case["status"], "PASS", case.get("reason"))
        self.assertEqual(case["instance"]["return_value"], -8)
        self.assertEqual(case["instance"]["final_memory"], [])
        self.assertTrue(case["memory_search"]["exact_memory_match"])

    def test_external_bodies_cannot_change_the_target_ensure(self):
        source = """int f(int x) /*@ Require emp Ensure emp */;
        int g(int y) /*@ Require emp Ensure __return == y && emp */
        { return f(y); }"""
        binds = [
            {"id": "identity", "args": {"y": 4}, "externals": {"f": "return x;"}},
            {"id": "increment", "args": {"y": 4}, "externals": {"f": "return x + 1;"}},
        ]
        cases = self.execute(source, "g", binds=binds)
        self.assertEqual([r["status"] for r in cases], ["PASS", "FAIL"])
        self.assertEqual([r["instance"]["return_value"] for r in cases], [4, 5])
        for case, bind in zip(cases, binds, strict=True):
            self.assertEqual(case["externals"], bind["externals"])
            self.assertEqual(case["generated_inputs"], [])
            self.assertIn(
                "Ensure __return == y", Path(case["generated_source"]).read_text()
            )

    def test_fixed_pointer_does_not_establish_an_abstract_contract(self):
        source = """/*@ Extern (callback : Z -> FpSpec) */
        void invoke(void (*task)())
        /*@ Require callback(task) Ensure emp */ { }"""
        for mode in ("inline", "modular"):
            (case,) = self.execute(
                source,
                "invoke",
                config={"execution": mode},
                binds=[{"args": {"task": 8192}}],
            )
            self.assertEqual(case["reason"], "unresolved_function_pointer_spec")
            self.assertEqual(case["precondition_result"], "UNKNOWN")
            self.assertEqual(case["instance"]["entry_branch"], 0)
            self.assertFalse(case["instance"]["complete"])

    def test_wide_cells_follow_target_sizes_and_preserve_rounding(self):
        source = """void put(__int128 *a, long double *b)
        /*@ With y
            Require undef_data_at(a, _BitInt(128)) * undef_data_at(b, long double)
            Ensure data_at(a, _BitInt(128), 9) * data_at(b, long double, y) */
        { *a = (__int128)9; *b = 1.25L; }"""
        (case,) = self.execute(
            source,
            "put",
            binds=[{"args": {"a": 128, "b": 144}, "values": {"y": {"qcp": "1.25L"}}}],
        )
        self.assertEqual(case["status"], "PASS")
        self.assertEqual(
            {c["address"]: c["value"] for c in case["instance"]["final_memory"]},
            {128: 9, 144: "fp128:round(1.25)"},
        )

    def test_diagnostic_execution_is_not_an_admission(self):
        (result,) = self.execute(
            """struct branch { int n; struct branch *a; struct branch *b; };
        /*@ Extern (Shape :: *) */
        /*@ Extern (zero : Shape) (fork : Shape -> Z -> Shape -> Shape)
            (image : Z -> Shape -> Assertion) */
        int payload(struct branch *root)
        /*@ With (t : Shape) Require root != 0 && image(root,t)
            Ensure __return == 42 && image(root,t) */
        { return root->n; }""",
            "payload",
            binds=[{}],
        )
        probe = result["memory_search"]["physical_replay"]
        self.assertEqual(probe["original_require"], "NOT_ESTABLISHED")
        self.assertEqual(probe["instance"]["return_value"], 1)
        self.assertFalse(result["instance"]["complete"])
        self.assertEqual(result["status"], "UNKNOWN")

    def test_one_entry_and_no_disjunct_can_escape_input(self):
        cases = [{"args": {"x": n}} for n in (0, 1, 2)]
        a, b, c = self.execute(PICK, "pick", binds=cases)
        self.assertEqual(
            [a["status"], b["status"], c["status"]], ["PASS", "PASS", "INVALID"]
        )
        self.assertEqual(
            [a["instance"]["return_value"], b["instance"]["return_value"]], [0, 1]
        )
        self.assertEqual(c["instance"]["entry_branch"], 0)
        self.assertEqual(c["instance"]["return_count"], 0)
        self.assertFalse(c["execution_completed"])

    def test_require_retries_only_an_inconclusive_optimizer(self):
        import z3

        check = z3.Optimize.check
        attempts = []

        def interrupted(opt):
            attempts.append(opt)
            return z3.unknown if len(attempts) == 1 else check(opt)

        with patch.object(z3.Optimize, "check", interrupted):
            (case,) = self.execute(PICK, "pick")
        self.assertEqual(case["status"], "PASS")
        self.assertEqual(len(attempts), 2)
        self.assertIs(attempts[0], attempts[1])

        for status, count in ((z3.unknown, 2), (z3.unsat, 1)):
            with patch.object(z3.Optimize, "check", return_value=status) as solve:
                (case,) = self.execute(PICK, "pick")
            self.assertEqual(solve.call_count, count)
            self.assertEqual(case["status"], "UNKNOWN")
            self.assertFalse(case["execution_completed"])

    def test_actual_post_state_is_independent_of_selected_ensure(self):
        cases = [
            {"spec": label, "values": {"v": 7}} for label in ["inc", "heap", "result"]
        ]
        good, heap, result = self.execute(BUMP, "bump", binds=cases)
        self.assertEqual(
            [a["status"] for a in (good, heap, result)], ["PASS", "FAIL", "FAIL"]
        )
        for row in (good, heap, result):
            self.assertEqual(row["generated_inputs"], ["p"])
            self.assertEqual(row["instance"], good["instance"])
            self.assertEqual(row["phases"]["postcondition"], row["status"])
        inst = good["instance"]
        self.assertTrue(inst["complete"])
        self.assertEqual(inst["return_value"], 8)
        self.assertEqual(inst["initial_memory"][0]["value"], 7)
        self.assertEqual(inst["final_memory"][0]["value"], 8)
        self.assertEqual(inst["initial_memory"][0]["address"], good["arguments"]["p"])

    def test_replay_and_preflight_keep_the_same_specialization(self):
        [a] = self.execute(BUMP, "bump", spec="inc", binds=[{"args": {"p": 8192}}])
        self.assertEqual(a["status"], "PASS")
        self.assertIn(a["bindings"]["v"], range(7, 10))
        self.assertEqual(a["arguments"]["p"], 8192)
        pre = export_program_preflight(self.job, self.base / "pre")
        self.assertEqual(pre["input"]["sha256"], a["generated_source_sha256"])
        report = json.loads((self.out / "report.json").read_text())
        self.assertEqual(report["summary"]["concrete_executions"], 1)
        binds = json.loads(Path(report["resolved_binds"]).read_text())
        [b] = self.execute(BUMP, "bump", binds=binds)
        self.assertEqual(b["instance"], a["instance"])
        self.assertEqual(b["generated_inputs"], [])

    def test_fixed_preflight_uses_the_observed_field_at_its_real_offset(self):
        from spectest.concrete_search import _trial

        source = """struct slot { int pad; int data; };
            int load(struct slot *p)
            /*@ With n Require p->data == n Ensure __return == n && p->data == n */
            { return p->data; }"""
        case, = self.execute(
            source, "load",
            binds=[{
                "args": {"p": 4096},
                "memory": [{"address": 4100, "type": "int", "value": 97}],
            }],
        )
        self.assertEqual(case["status"], "PASS")
        self.assertEqual(case["bindings"], {"n": 97})
        with patch("spectest.concrete_search._trial", wraps=_trial) as trial:
            receipt = export_program_preflight(self.job, self.base / "pre")
        self.assertTrue(all(c.kwargs.get("layout") for c in trial.call_args_list))
        self.assertEqual(receipt["bindings"], case["bindings"])
        self.assertEqual(receipt["input"]["sha256"], case["generated_source_sha256"])
        self.assertEqual(receipt["execution"], "NOT_RUN")
        self.assertEqual(receipt["precondition"], "NOT_CHECKED")

    def test_one_local_existential_is_used_by_the_body(self):
        [row] = self.execute(
            """int read_one(int *p)
        /*@ Require exists (v: Z), v == 37 && data_at(p, int, v)
            Ensure __return == 37 && data_at(p@pre, int, 37) */
        {return *p;}""",
            "read_one",
        )
        self.assertEqual(row["status"], "PASS")
        self.assertEqual(row["instance"]["initial_memory"][0]["value"], 37)
        self.assertEqual(row["instance"]["return_count"], 1)
        self.assertEqual(row["instance"]["return_value"], 37)

    def test_infeasible_generated_input_is_not_an_ensure_failure(self):
        [row] = self.execute(
            "int f(int x) /*@ Require x > 2 && x < 1 Ensure emp */ {return x;}", "f"
        )
        self.assertEqual(row["status"], "UNKNOWN")
        self.assertEqual(row["phases"]["execution"], "NOT_RUN")

    def test_existential_uses_strict_bounds_relative_to_input(self):
        [row] = self.execute(
            """int read_one(int *p, int x)
        /*@ Require exists (v: Z), x < v && v < x + 2 && data_at(p, int, v)
            Ensure __return == x + 1 && data_at(p@pre, int, x + 1) */
        {return *p;}""",
            "read_one",
            binds=[{"args": {"x": 319}}],
        )
        self.assertEqual(row["status"], "PASS")
        self.assertEqual(row["instance"]["return_value"], 320)

    def test_disjoint_cells_cannot_alias(self):
        program = """int f(int *p,int *q)
        /*@ Require data_at(p,int,3) * data_at(q,int,4)
            Ensure __return == 3 && data_at(p,int,3) * data_at(q,int,4) */
        { return *p; }"""
        disjoint, alias = self.execute(
            program, "f", binds=[{}, {"args": {"p": 4096, "q": 4096}}]
        )
        self.assertEqual(disjoint["status"], "PASS")
        self.assertEqual(alias["status"], "INVALID")
        self.assertEqual(alias["instance"]["return_count"], 0)

    def test_c_parameter_named_from_and_float_bits(self):
        [row] = self.execute(
            """float f(float from)
        /*@ Require emp Ensure __return == from */ {return from;}""",
            "f",
        )
        self.assertEqual(row["status"], "PASS")
        self.assertEqual(row["instance"]["return_value"], "fp32:0x3f800000")

    def test_constant_return_is_a_model_of_the_declaration(self):
        [row] = self.execute(
            """int get(void) /*@ Require emp Ensure __return == 1 */;
            int f(void) /*@ Require emp Ensure __return == 1 */ { return get(); }""",
            "f",
        )
        self.assertEqual(row["status"], "PASS", row["reason"])
        self.assertEqual(row["result_scope"], "inline-with-concrete-models")
        self.assertEqual(row["instance"]["return_value"], 1)
        self.assertEqual(row["instance"]["external_calls"][0]["result"], "1")

    def test_external_can_forget_but_not_recover_a_cell_value(self):
        template = """
        void drop(int *p) /*@ Require DEMAND Ensure emp */;
        int f(int *p) /*@ Require SUPPLY * data_at(p+1,int,19)
                        Ensure __return == 19 && data_at(p+1,int,19) */
        { drop(p); return p[1]; }
        """
        defined = "data_at(p,int,7)"
        permission = "undef_data_at(p,int)"
        for supply, demand, ok in (
            (defined, permission, True),
            (permission, defined, False),
            (defined, "undef_data_at(p,unsigned int)", False),
            (defined, "undef_data_at(p,int) * undef_data_at(p,int)", False),
        ):
            with self.subTest(supply=supply, demand=demand):
                source = template.replace("SUPPLY", supply).replace("DEMAND", demand)
                [row] = self.execute(
                    source,
                    "f",
                    config={"call_vc": True},
                    binds=[{"args": {"p": 4096}}],
                )
                obs = row["instance"]
                self.assertEqual(bool(obs.get("external_calls")), ok)
                if ok:
                    self.assertEqual(row["status"], "PASS", row["reason"])
                    self.assertEqual(obs["return_value"], 19)
                    self.assertEqual(obs["external_calls"][0]["consumed"], 1)

    def test_external_borrow_and_release_use_the_same_realized_cells(self):
        source = """
        #include "verification_stdlib.h"
        #include "verification_list.h"
        #include "int_array_def.h"
        int observe(int *p, int n)
        /*@ With xs
            Require 0 < n && n == Zlength(xs) && IntArray::full(p, n, xs)
            Ensure __return == Znth(n - 1, xs, 0) && IntArray::full(p, n, xs) */;
        void drop(int *p)
        /*@ Require exists xs, IntArray::full(p, 2, xs) Ensure emp */;
        int f(int *p)
        /*@ Require data_at(p, int, 4) * data_at(p+1, int, 7)
            Ensure __return == 7 && emp */
        { int x = observe(p,2); drop(p); return x; }
        """
        [row] = self.execute(
            source,
            "f",
            config={"call_vc": True, "include_dirs": ["QCP_examples/QCP_demos_human"]},
            binds=[{"args": {"p": 4096}}],
        )
        obs = row["instance"]
        self.assertTrue(obs["complete"], row["reason"])
        self.assertEqual(obs["return_value"], 7)
        self.assertEqual(obs["final_memory"], [])
        self.assertEqual(
            [
                (e["consumed"], e["returned"], e["created"])
                for e in obs["external_calls"]
            ],
            [(2, 2, 0), (2, 0, 0)],
        )

    def test_external_array_initialization_and_freshness(self):
        source = """
        #include "verification_stdlib.h"
        #include "verification_list.h"
        #include "int_array_def.h"
        int *reserve(int n) /*@ Require n > 0 && emp
           Ensure __return != 0 && IntArray::undef_full(__return,n) */;
        void init(int *p) /*@ Require IntArray::undef_full(p,2)
           Ensure IntArray::full(p,2,cons(11,cons(5,nil))) */;
        int *f(int *q) /*@ Require data_at(q,int,6)
           Ensure data_at(q,int,6) * IntArray::full(__return,2,cons(11,cons(5,nil))) */
        { int *p = reserve(2); init(p); return p; }
        """
        [row] = self.execute(
            source,
            "f",
            config={"call_vc": True, "include_dirs": ["QCP_examples/QCP_demos_human"]},
            binds=[{"args": {"q": 268435456}}],
        )
        obs = row["instance"]
        self.assertTrue(obs["complete"], row["reason"])
        address = obs["return_value"]
        self.assertNotEqual(address, 268435456)
        self.assertEqual(
            {c["address"]: c["value"] for c in obs["final_memory"]},
            {268435456: 6, address: 11, address + 4: 5},
        )
        self.assertEqual(
            [
                (e["consumed"], e["returned"], e["created"])
                for e in obs["external_calls"]
            ],
            [(0, 0, 2), (2, 2, 0)],
        )

    def test_modular_uses_same_concrete_entry_without_inventing_an_exit(self):
        [inline] = self.execute(BUMP, "bump", spec="inc")
        [modular] = self.execute(
            BUMP, "bump", spec="inc", config={"execution": "modular"}
        )
        self.assertTrue(inline["instance"]["complete"])
        self.assertEqual(modular["status"], "PASS")
        for key in ("arguments", "bindings", "spec", "type_bindings"):
            self.assertEqual(inline[key], modular[key])
        obs = modular["instance"]
        self.assertTrue(obs["entry_only"] and obs["entry_confirmed"])
        self.assertEqual(inline["instance"]["initial_memory"], obs["initial_memory"])
        self.assertFalse(obs["complete"])
        self.assertEqual(obs["return_count"], 0)
        self.assertIsNone(obs["return_value"])
        self.assertIsNone(obs["final_memory"])
        self.assertEqual(modular["result_scope"], "contract-and-invariant-symbolic")

    def test_external_allocation_inside_a_live_split_object(self):
        # The C frontend can leave an empty terminal segment when it
        # writes the last element. It cannot use it to cover any cell.
        source = """
        int *reserve(void)
        /*@ Require emp Ensure __return != 0 && undef_data_at(__return) */;
        int *write_back(void)
        /*@ Require emp Ensure __return != 0 && data_at(__return, int, 17) */
        {
            int a[8];
            int *p = reserve();
            for (int i = 0; i < 8; ++i) a[i] = i + 10;
            *p = a[7];
            return p;
        }
        """
        [row] = self.execute(source, "write_back", config={"call_vc": True},
                             binds=[{"args": {}, "memory": []}])
        self.assertEqual(row["status"], "PASS", row.get("reason"))
        instance = row["instance"]
        self.assertTrue(instance["complete"])
        self.assertEqual(len(instance["final_memory"]), 1)
        cell, = instance["final_memory"]
        self.assertEqual(cell["address"], instance["return_value"])
        self.assertEqual(cell["value"], 17)
        self.assertEqual(instance["external_calls"][0]["created"], 1)

    def test_recursive_allocation_preserves_hidden_stack_slots(self):
        source = """
        int *reserve(void) /*@ Require emp Ensure data_at(__return,int,5) */;
        void discard(int *p) /*@ Require data_at(p,int,5) Ensure emp */;
        int down(int n, int *q)
        /*@ Require 0 <= n && n <= 4 && data_at(q,int,9)
            Ensure __return == n + 9 && data_at(q,int,9) */
        {
            int saved = n;
            int *p = reserve();
            int sum;
            if (n == 0) sum = *q;
            else sum = down(n - 1, q) + 1;
            if (saved != n || *p != 5) sum = 0;
            discard(p);
            return sum;
        }
        """
        # Occupy the first candidate page. All four reservations coexist at
        # the deepest call, alongside hidden local and parameter bindings.
        q = 0x10000000
        [row] = self.execute(
            source,
            "down",
            config={"call_vc": True},
            binds=[{"args": {"n": 3, "q": q}}],
        )
        self.assertEqual(row["status"], "PASS", row["reason"])
        obs = row["instance"]
        self.assertEqual(obs["return_value"], 12)
        self.assertEqual(obs["initial_memory"], obs["final_memory"])
        events = obs["external_calls"]
        self.assertEqual([e["created"] for e in events], [1] * 4 + [0] * 4)
        addresses = {int(e["result"]) for e in events[:4]}
        self.assertEqual(len(addresses), 4)
        self.assertNotIn(q, addresses)

    def test_recover_constructor_guard_from_selected_pointer(self):
        # No explicit non-null fact in make's declaration. The next call
        # needs the guard to infer its abstract input from the returned cells.
        source = """
        #include "verification_stdlib.h"
        #include "sll_def.h"
        struct list *make(void)
        /*@ Require emp Ensure data_at(&__return->data,int,9) *
                               data_at(&__return->next,struct list *,0) */;
        int read_head(struct list *p)
        /*@ With (l: list Z) Require sll(p,l) Ensure sll(p,l) */
        { return p->data; }
        int f(void)
        /*@ Require emp Ensure exists x, __return == 9 &&
            data_at(field_addr(x,list,data),int,9) *
            data_at(field_addr(x,list,next),struct list *,0) */
        { struct list *x = make(); return read_head(x); }
        """
        [row] = self.execute(
            source,
            "f",
            config={"call_vc": True, "include_dirs": ["QCP_examples/QCP_demos_human"]},
            binds=[{"args": {}}],
        )
        self.assertEqual(row["status"], "PASS", row["reason"])
        [event] = row["instance"]["external_calls"]
        self.assertEqual(event["created"], 2)
        self.assertEqual(row["instance"]["return_value"], 9)

    def test_external_allocate_write_release_preserves_frame(self):
        program = """
        int *reserve(void) /*@ Require emp
            Ensure exists v, 3 <= v && v < 6 && data_at(__return, int, v) */;
        void set(int *p) /*@ Require exists v, data_at(p, int, v)
            Ensure data_at(p, int, 7) */;
        void discard(int *p) /*@ Require exists v, data_at(p, int, v) Ensure emp */;
        int use(int *q) /*@ Require data_at(q, int, 9)
            Ensure __return == 7 && data_at(q, int, 9) */
        { int *p = reserve(); set(p); int n = *p; discard(p); return n; }
        """
        [case] = self.execute(program, "use")
        self.assertEqual(case["status"], "PASS", case["reason"])
        self.assertEqual(case["result_scope"], "inline-with-concrete-models")
        obs = case["instance"]
        self.assertTrue(obs["complete"])
        self.assertEqual(obs["return_value"], 7)
        self.assertEqual(obs["initial_memory"], obs["final_memory"])
        self.assertEqual(
            [e["function"] for e in obs["external_calls"]],
            ["reserve", "set", "discard"],
        )
        from spectest.instance import check_observation

        raw = json.loads(Path(case["stdout"]).read_bytes())
        event = raw["spec_test"]["instance"]["external_calls"][0]
        event["returned"] = 1
        with self.assertRaisesRegex(JobError, "resource counts"):
            check_observation(case, json.dumps(raw), case["generated_inputs"])
        event["returned"] = 0
        raw["spec_test"]["instance"]["external_calls"].pop()
        with self.assertRaisesRegex(JobError, "external call"):
            check_observation(case, json.dumps(raw), case["generated_inputs"])

    def test_external_scalar_and_partial_stack_array(self):
        [case] = self.execute(
            """int adjust(int n) /*@ Require n >= 0 && emp
                Ensure __return == n + 2 && emp */;
            int example(void) /*@ Require emp Ensure __return == 5 && emp */
            { int scratch[80]; scratch[0] = 3; scratch[1] = adjust(scratch[0]);
              return scratch[1]; }""",
            "example",
        )
        self.assertEqual(case["status"], "PASS", case["reason"])
        self.assertEqual(case["instance"]["return_value"], 5)
        self.assertEqual(case["instance"]["final_memory"], [])
        self.assertEqual(case["instance"]["external_calls"][0]["result"], "5")

    def test_external_cannot_consume_an_unmatched_cell(self):
        [case] = self.execute(
            """void consume(int *arg)
                 /*@ Require data_at(arg, int, 17) Ensure emp */;
               void use(int *p)
                 /*@ Require data_at(p, int, 9) Ensure emp */
               { consume(p); }""",
            "use",
        )
        self.assertNotEqual(case["status"], "PASS")
        self.assertFalse(case.get("instance", {}).get("external_calls"))

    def test_unproved_effect_is_not_an_exit_or_a_counterexample(self):
        program = """
        /*@ Extern Coq (allowed : Z -> Prop) */
        void put(int *p)
        /*@ Require data_at(p,int,4)
            Ensure allowed(8) && data_at(p,int,8) */;
        int f(int *p)
        /*@ Require data_at(p,int,4) Ensure __return == WANT && data_at(p,int,8) */
        { put(p); return *p; }
        """
        for want in (8, 9):
            with self.subTest(want=want):
                [row] = self.execute(
                    program.replace("WANT", str(want)),
                    "f",
                    config={"call_vc": True},
                    binds=[{"args": {"p": 4096}}],
                )
                self.assertEqual(row["status"], "UNKNOWN", row["reason"])
                obs = row["instance"]
                self.assertFalse(obs["complete"])
                [effect] = obs["external_calls"]
                self.assertEqual(effect["validation"], "post")
                vc = row["vc_results"][effect["guard_vc"]]
                self.assertEqual(vc["kind"], "partial_solve")
                self.assertNotIn("allowed", vc["path"])
                self.assertIn("allowed", vc["goal"])
                self.assertNotIn(
                    "allowed",
                    next(v for v in row["vc_results"] if v["kind"] == "return")["path"],
                )
                if want == 9:
                    self.assertEqual(row["auto_route"]["status"], "UNKNOWN")
                    self.assertTrue(row["auto_route"]["decision_goals"])
                    self.assertTrue(
                        all(
                            "partial_solve" in root
                            for root in row["auto_route"]["decision_goals"]
                        )
                    )

    def test_refuted_return_is_replayed_only_after_proving_the_call(self):
        from spectest.routes import _validate_itp_result
        from spectest.run_certificates import (
            check_run_certificates,
            prepare_run_certificates,
        )

        compiler = shutil.which(os.environ.get("COQC", "coqc"))
        if not compiler or "version 8.20" not in subprocess.check_output(
            [compiler, "-v"], text=True
        ):
            self.skipTest("requires the QCP Coq 8.20 environment")
        program = """
        void put(int *p)
        /*@ Require data_at(p,int,4)
            Ensure (forall x, x*x >= 0) && data_at(p,int,8) */;
        int f(int *p)
        /*@ Require data_at(p,int,4) Ensure __return == 9 && data_at(p,int,8) */
        { put(p); return *p; }
        """
        with patch.dict(os.environ, COQC=compiler):
            [case] = self.execute(
                program,
                "f",
                config={"call_vc": True, "qcip_root": str(ROOT / "runtime/qcip")},
                binds=[{"args": {"p": 4096}}],
            )
        report = self.out / "native/report.json"
        raw = json.loads(report.read_text())
        [native] = raw["results"]
        self.assertEqual(native["status"], "UNKNOWN")
        self.assertFalse(native["instance"]["complete"])
        [guard] = native["instance"]["pending_effect_vcs"]
        self.assertEqual(native["vc_results"][guard]["status"], "UNKNOWN")
        self.assertEqual(case["vc_results"][guard]["status"], "VALID")
        failure = case["auto_route"]["replayed_return_vc"]
        self.assertEqual(native["vc_results"][failure]["kind"], "return")
        self.assertEqual(native["vc_results"][failure]["status"], "INVALID")
        self.assertEqual(case["status"], "FAIL")
        self.assertTrue(case["instance"]["complete"])
        self.assertEqual(case["instance"]["return_value"], 8)
        self.assertFalse(case["auto_route"]["itp_required"])
        # ITP on the original execution should only need to establish feasibility.
        request = prepare_run_certificates(
            report, self.base / "itp", decision_only=True
        )
        [entry] = json.loads(Path(request["manifest"]).read_text())["certificates"]
        self.assertEqual(set(entry["decision_parent_owners"].values()), {guard})

        # A positive guard certificate confirms the failed return. Only
        # replace the expensive kernel replay here, after checking the roots.
        receipt = {
            "status": "PASS",
            "duration_seconds": 0,
            "polarity": "positive",
            "proof_status": "VALID",
            "manifest_sha256": entry["manifest_sha256"],
            "original_goal_sha256": native["vc"]["immutable_sha256"]["goal"],
        }
        with patch("spectest.run_certificates.check_certificate", return_value=receipt):
            checked = check_run_certificates(
                Path(request["manifest"]), request["manifest_sha256"]
            )
        [result] = checked["results"]
        self.assertEqual(result["status"], "FAIL")
        self.assertFalse(result["satisfied"])
        self.assertTrue(result["instance"]["complete"])
        key = native["id"]
        checked["proof_completion"]["agent"] = {
            "attempts": [{"case_id": key, "check": receipt}]
        }
        Path(checked["report"]).write_text(json.dumps(checked))
        stats = {"report": checked["report"], "model_calls": 0}
        verdicts = {key: result["status"]}
        _validate_itp_result(raw, {key: native}, stats, verdicts, False)

        # Replay the observed value and heap again once ITP has established the trace.
        job = json.loads(self.job.read_text())
        job["qcp"] = {"execution": "both", "binary": str(BINARY)}
        job["binds"] = [
            {
                "id": key,
                "args": {"p": 4096},
                "memory": [{"address": 4096, "type": "int", "value": 4}],
                "outcome": {
                    "return": 8,
                    "memory": [{"address": 4096, "type": "int", "value": 8}],
                },
            }
        ]
        self.job.write_text(json.dumps(job))
        raw["report"] = str(report)
        with (
            patch("spectest.execution_pair._check_pair", return_value=(raw, None)),
            patch(
                "spectest.execution_pair.run_residual_itp",
                return_value=(stats, verdicts),
            ),
        ):
            paired = run_job(self.job, self.base / "paired")
        self.assertEqual(paired["results"][0]["status"], "FAIL")
        self.assertEqual(paired["summary"]["replays"], {"MATCHED": 1})

    def test_guard_indices_are_injective_and_bound_to_their_vc_family(self):
        from spectest.instance import _effect_guards

        vcs = [
            {"kind": "return", "status": "VALID"},
            {"kind": "partial_solve", "status": "UNKNOWN"},
        ]
        event = {
            "consumed": 2,
            "returned": 2,
            "created": 0,
            "validation": "borrow",
            "guard_vc": 1,
        }
        self.assertEqual(_effect_guards([event], vcs), [1])
        for calls in (
            [event, event],
            [dict(event, guard_vc=0)],
            [dict(event, guard_vc=False)],
            [dict(event, validation="local")],
            [dict(event, returned=1)],
            [dict(event, created=1)],
        ):
            with self.assertRaises(JobError):
                _effect_guards(calls, vcs)

    def test_independent_effect_guards_require_all_evidence(self):
        from spectest.instance import _effect_guards

        vcs = [
            {"kind": "partial_solve", "status": "UNKNOWN"},
            {"kind": "partial_solve", "status": "UNKNOWN"},
        ]
        event = {
            "consumed": 1, "returned": 1, "created": 0,
            "validation": "borrow+post", "guard_vc": 0, "post_guard_vc": 1,
        }
        self.assertEqual(_effect_guards([event], vcs), [0, 1])
        for i in (0, 1):
            vcs[i]["status"] = "VALID"
            self.assertEqual(_effect_guards([event], vcs), [1 - i])
            vcs[i]["status"] = "UNKNOWN"
        for broken in (
            dict(event, post_guard_vc=0),
            dict(event, validation="borrow"),
            dict(event, validation="local"),
            {k: v for k, v in event.items() if k != "post_guard_vc"},
        ):
            with self.assertRaises(JobError):
                _effect_guards([broken], vcs)

    def test_repeated_effect_guards_keep_their_own_original_goals(self):
        program = """
        /*@ Extern Coq (prop_guard : Z -> Prop) */
        void step(int *p)
        /*@ Require data_at(p,int,1)
            Ensure prop_guard(1) && data_at(p,int,1) */;
        int f(int *p)
        /*@ Require data_at(p,int,1) Ensure __return == 1 && data_at(p,int,1) */
        { for (int k = 0; k < 2; ++k) step(p); return *p; }
        """
        [row] = self.execute(program, "f", config={"call_vc": True},
                             binds=[{"args": {"p": 4096}}])
        self.assertEqual(row["status"], "UNKNOWN", row["reason"])
        obs = row["instance"]
        self.assertFalse(obs["complete"])
        guards = [e["guard_vc"] for e in obs["external_calls"]]
        self.assertEqual(len(guards), 2)
        self.assertNotEqual(*guards)
        left, right = (row["vc_results"][i] for i in guards)
        self.assertEqual(left["goal"], right["goal"])
        self.assertTrue(left["proof_roots"] and right["proof_roots"])
        self.assertTrue(set(left["proof_roots"]).isdisjoint(right["proof_roots"]))

    def test_deferred_entry_never_justifies_deferred_exit(self):
        source = """
        /*@ Extern Coq (enabled : Z -> Prop) (related : Z -> Prop) */
        int change(int *p)
        /*@ Require enabled(4) && data_at(p,int,4)
            Ensure __return == 2 && related(2) && data_at(p,int,2) */;
        int f(int *p)
        /*@ Require data_at(p,int,4) Ensure __return == 2 && data_at(p,int,2) */
        { return change(p); }
        """
        [row] = self.execute(source, "f", config={"call_vc": True},
                             binds=[{"args": {"p": 4096}}])
        self.assertEqual(row["status"], "UNKNOWN", row["reason"])
        obs = row["instance"]
        self.assertFalse(obs["complete"])
        [event] = obs["external_calls"]
        self.assertEqual(event["validation"], "require+post")
        entry, exit_ = event["guard_vc"], event["post_guard_vc"]
        self.assertNotEqual(entry, exit_)
        self.assertIn("enabled", row["vc_results"][entry]["goal"])
        self.assertIn("related", row["vc_results"][exit_]["goal"])
        self.assertNotIn("enabled", row["vc_results"][exit_]["path"])

    def test_external_interval_cell_and_disjunction(self):
        for post, accepted in (
            ("__return >= x", {1}),
            ("x < __return && 3 > __return", {2}),
            ("__return >= x && __return <= 2 && __return != 1", {2}),
            ("(__return == 4 && 0 == x && emp) || (__return == 5 && emp)", {5}),
        ):
            with self.subTest(post=post):
                [row] = self.execute(
                    f"int choose(int x) /*@ Require x == 1 Ensure {post} */;"
                    "int f(void) /*@ Require emp Ensure 0 <= __return && emp */"
                    "{ return choose(1); }", "f",
                )
                self.assertEqual(row["status"], "PASS", row["reason"])
                self.assertIn(row["instance"]["return_value"], accepted)

    def test_pointer_representatives_cannot_invent_storage(self):
        [row] = self.execute(
            "int *select(void) /*@ Require emp Ensure __return != 0 && emp */;"
            "int f(void) /*@ Require emp Ensure __return == 1 && emp */"
            "{ return select() != 0; }", "f",
        )
        self.assertFalse(row.get("instance", {}).get("complete"))
        [row] = self.execute(
            "int *select(int *p) /*@ Require data_at(p,int,3) Ensure __return != 0 && emp */;"
            "int f(int *p) /*@ Require data_at(p,int,3) Ensure __return == 3 && emp */"
            "{ return *select(p); }", "f", binds=[{"args": {"p": 4096}}],
        )
        self.assertNotEqual(row["status"], "PASS")
        [event] = row["instance"]["external_calls"]
        self.assertEqual((event["returned"], event["created"]), (0, 0))

    def test_external_cannot_choose_caller_or_unsupported_return(self):
        for contract in (
            "Require x == 5 && emp Ensure __return == x + 2 && emp",
            "Require emp Ensure __return > x && __return < x + 1 && emp",
            "Require emp Ensure __return == x + 2147483647 && emp",
        ):
            with self.subTest(contract=contract):
                [case] = self.execute(
                    f"int read_value(int x) /*@ {contract} */;"
                    "int use(void) /*@ Require emp Ensure __return == 3 && emp */"
                    "{ return read_value(1); }",
                    "use",
                )
                self.assertNotEqual(case["status"], "PASS")
                self.assertFalse(case.get("instance", {}).get("complete"))

    def test_modular_unreachable_entry_does_not_admit_execution(self):
        [case] = self.execute(
            PICK, "pick", config={"execution": "modular"}, binds=[{"args": {"x": 2}}]
        )
        self.assertEqual(case["status"], "INVALID")
        self.assertFalse(case["instance"].get("entry_confirmed"))
        self.assertFalse(case["instance"]["complete"])

    def test_array_initialization_and_in_place_update(self):
        program = ROOT / "cases/cav_more/source/array_reverse_in_place.c"
        [row] = self.execute(
            program.read_text(),
            "array_reverse_in_place",
            config={"include_dirs": ["QCP_examples/QCP_demos_human"]},
        )
        self.assertEqual(row["status"], "PASS")

        def data(key):
            return [
                c["value"]
                for c in sorted(row["instance"][key], key=lambda c: c["address"])
            ]

        self.assertEqual(data("initial_memory"), [1, 2, 3])
        self.assertEqual(data("final_memory"), [3, 2, 1])
        self.assertIsNone(row["instance"]["return_value"])

    def test_early_loop_return_has_no_second_condition_state(self):
        [row] = self.execute(
            """int f(int n)
        /*@ Require n == 3 Ensure __return == 1 */
        { for(int i=0;i<n;++i) { if(i==1) return i; if(i>2) return 4; }
          return 0; }""",
            "f",
        )
        self.assertEqual(row["status"], "PASS")
        self.assertEqual(row["instance"]["return_value"], 1)

    def test_recursive_let_uses_a_single_disjoint_heap(self):
        program = """/*@ Let stripe(p,n) = (n == 0 && emp) ||
           (n > 0 && data_at(p,int,n) * stripe(p+4,n-1)) */
        int change(int *p, int *flag)
        /*@ Require stripe(p,3) * data_at(flag,int,9)
            Ensure __return == 3 && data_at(p,int,4) * stripe(p+1,2) *
                   data_at(flag,int,9) */
        { int x = *p; *p = x+1; return x; }"""
        ok, overlap = self.execute(
            program, "change", binds=[{}, {"args": {"p": 4096, "flag": 4100}}]
        )
        self.assertEqual(ok["status"], "PASS")
        obs = ok["instance"]
        self.assertEqual(obs["predicate_unfolds"], 4)
        self.assertEqual(obs["return_value"], 3)
        self.assertEqual(
            {c["address"]: c["value"] for c in obs["final_memory"]},
            {4096: 4, 4100: 2, 4104: 1, 8192: 9},
        )
        self.assertFalse(overlap["instance"]["complete"])
        self.assertEqual(overlap["instance"]["return_count"], 0)

    def test_recursive_existential_and_false_return_disjunction(self):
        program = """/*@ Let chain(p) = (p == 0 && emp) ||
            (p != 0 && exists q, data_at(p,int*,q) * chain(q)) */
        int test(int **p)
        /*@ Require p != 0 && chain(p)
            Ensure __return == 0 && chain(p) */
        {return *p == 0;}"""
        [row] = self.execute(program, "test")
        self.assertEqual(row["status"], "FAIL")
        self.assertEqual(row["instance"]["return_value"], 1)
        self.assertTrue(row["instance"]["complete"])

    def test_recursive_binary_tree_allocates_disjoint_siblings(self):
        [row] = self.execute(
            """struct node { int value; struct node *lo; struct node *hi; };
            /*@ Let forest(p,n) = (n == 0 && p == 0 && emp) ||
                (n > 0 && p != 0 && exists l r,
                  data_at(field_addr(p,node,value),int,n) *
                  data_at(field_addr(p,node,lo),struct node*,l) *
                  data_at(field_addr(p,node,hi),struct node*,r) *
                  forest(l,n-1) * forest(r,n-1)) */
            int read_children(struct node *p)
            /*@ Require forest(p,2) Ensure __return == 2 && forest(p,2) */
            {return p->lo->value + p->hi->value;}""",
            "read_children",
        )
        self.assertEqual(row["status"], "PASS")
        root = row["arguments"]["p"]
        cells = {c["address"]: c["value"] for c in row["instance"]["initial_memory"]}
        self.assertEqual(len(cells), 9)
        self.assertEqual(len({root, cells[root + 4], cells[root + 8]}), 3)
        self.assertEqual(row["instance"]["return_value"], 2)

    def test_unproductive_recursive_definition_stops(self):
        [row] = self.execute(
            """/*@ Let again(p) = (p == 0 && emp) || (p != 0 && again(p)) */
            int f(int *p) /*@ Require p != 0 && again(p) Ensure emp */
            {return 1;}""",
            "f",
        )
        self.assertEqual(row["reason"], "predicate_unfold_limit")
        self.assertEqual(row["instance"]["return_count"], 0)

    def test_shape_generates_initialized_cells_and_checks_the_value(self):
        program = """int probe(int *buf)
        /*@ Require IntArray::full_shape(buf,3)
            Ensure __return == 2 && IntArray::full_shape(buf,3) */
        {return buf[1];}"""
        [ok] = self.execute(program, "probe")
        [bad] = self.execute(program.replace("== 2", "== 7"), "probe")
        self.assertEqual([ok["status"], bad["status"]], ["PASS", "FAIL"])
        self.assertEqual(ok["instance"], bad["instance"])
        self.assertEqual(ok["instance"]["return_value"], 2)

    def test_nested_list_and_rank_are_checked_even_with_generic_length(self):
        program = """/*@ Extern (Zlength: {A} -> list A -> Z)
          (IntArray2::full: Z -> Z -> Z -> list (list Z) -> Assertion) */
        int read_at(int a[][3])
        /*@ With matrix Require Zlength(matrix) == 2 &&
              IntArray2::full(a,2,3,matrix)
            Ensure __return == 1 && IntArray2::full(a,2,3,matrix) */
        {return a[1][1];}"""
        ok, ragged = self.execute(
            program,
            "read_at",
            binds=[{}, {"values": {"matrix": [[0, 1, 0], [0, 1]]}}],
        )
        self.assertEqual(ok["bindings"]["matrix"], [[0, 1, 0], [0, 1, 0]])
        self.assertEqual(ok["status"], "PASS")
        self.assertEqual(len(ok["instance"]["final_memory"]), 6)
        self.assertFalse(ragged["instance"]["complete"])
        self.assertEqual(ragged["instance"]["entry_branch"], 0)

    def test_global_slot_and_local_shadow_are_independent(self):
        [row] = self.execute(
            """int balance;
            int tick(int *p)
            /*@ With v Require 0 < balance && balance < 100 && data_at(p,int,v)
                Ensure balance == balance@pre + 1 && __return == v + 1 &&
                       data_at(p,int,v) */
            { int v = *p + 1; balance += 1; return v; }""",
            "tick",
        )
        self.assertEqual(row["status"], "PASS")
        self.assertEqual(row["instance"]["return_value"], row["bindings"]["v"] + 1)
        before, after = [
            {c["address"]: c["value"] for c in row["instance"][k]}
            for k in ("initial_memory", "final_memory")
        ]
        self.assertEqual(sorted(after[a] - b for a, b in before.items()), [0, 1])

    def test_closed_ordered_fp_require_and_integer_conversion(self):
        [row] = self.execute(
            """float plus(float x, float y)
            /*@ Require fp32_isFinite(x) && x > y
                Ensure __return == fp32_add(x,fp32(1.0)) */
            {return x + 1;}""",
            "plus",
        )
        self.assertGreater(row["arguments"]["x"], row["arguments"]["y"])
        self.assertEqual(row["status"], "PASS")

    def test_empty_constructor_requires_proved_guards_and_body(self):
        (self.base / "edge.h").write_text("/*@ Extern (edge : Z -> Z -> Assertion) */")
        program = """#include "edge.h"
        /*@ include strategies "edge.strategies" */
        int f(int x, int y)
        /*@ Require edge(x,y) Ensure __return == 6 && emp */
        { return 6; }"""
        rules = """#include "edge.h"
        id : 74
        priority : core(2)
        right : edge(?x, ?y) at 0
        check : infer(x == 5);
        action : right_erase(0); right_add(y == 9);
        """
        path = self.base / "edge.strategies"
        path.write_text(rules)
        binds = [
            {"id": name, "args": {"x": x, "y": y}}
            for name, x, y in (("ok", 5, 9), ("guard", 4, 9), ("body", 5, 8))
        ]
        good, guard, body = self.execute(program, "f", binds=binds)
        self.assertEqual(good["status"], "PASS", good["reason"])
        self.assertEqual(good["instance"]["predicate_unfolds"], 1)
        # Absence is a search heuristic, never a proof of the guard.
        path.write_text(rules.replace("infer(x == 5)", "absense(x == 4)"))
        [unchecked] = self.execute(program, "f", binds=binds[:1])
        for row in (guard, body, unchecked):
            self.assertNotEqual(row["precondition_result"], "SAT")
            self.assertFalse(row["instance"]["complete"])

    def test_only_goal_rules_can_construct_an_external_predicate(self):
        header = """/*@ Extern (ribbon : Z -> list Z -> Assertion) */"""
        (self.base / "ribbon.h").write_text(header)
        program = """#include "ribbon.h"
        /*@ include strategies "ribbon.strategies" */
        int inspect(int *p)
        /*@ With xs Require ribbon(p,xs)
            Ensure __return == 1 && ribbon(p,xs) */
        {return *p;}"""
        rules = """#include "ribbon.h"
        id : 21
        priority : core(2)
        right : ribbon(?p, nil{Z}) at 0
        action : right_erase(0);
        id : 22
        priority : core(3)
        right : ribbon(?p, cons{Z}(?v, ?rest)) at 0
        action : right_erase(0);
                 right_add(data_at(p, I32, v));
                 right_add(ribbon(p + 4, rest));
        """
        path = self.base / "ribbon.strategies"
        path.write_text(rules)
        [ok] = self.execute(program, "inspect")
        self.assertEqual(ok["status"], "PASS")
        self.assertEqual(ok["instance"]["predicate_unfolds"], 4)
        path.write_text(rules.replace("right", "left"))
        [unsupported] = self.execute(program, "inspect")
        self.assertEqual(unsupported["status"], "UNKNOWN")
        self.assertFalse(unsupported["instance"]["complete"])

    def test_typed_recursive_proposals_do_not_admit_opaque_predicates(self):
        [row] = self.execute(
            """/*@ Extern (shape :: *) */
            /*@ Extern (leaf : shape)
                  (fork : shape -> Z -> shape -> shape)
                  (describes : Z -> shape -> Assertion) */
            int f(int *p) /*@ With t Require describes(p,t) Ensure emp */
            {return *p;}""",
            "f",
        )
        tree = row["bindings"]["t"]
        self.assertEqual(tree["ctor"], "fork")
        self.assertEqual([x["ctor"] for x in tree["args"][::2]], ["leaf", "leaf"])
        self.assertEqual(row["status"], "UNKNOWN")
        self.assertEqual(row["instance"]["entry_branch"], 0)

    def test_pointer_rows_own_separate_blocks(self):
        [row] = self.execute(
            """/*@ Extern (IntPtrArray2::full : Z -> Z -> list (list Z) -> Assertion) */
            int at(int **a)
            /*@ With m Require IntPtrArray2::full(a,2,m)
                Ensure __return == 9 && IntPtrArray2::full(a,2,m) */
            {return a[1][1];}""",
            "at",
            binds=[{"values": {"m": [[7], [8, 9]]}}],
        )
        self.assertEqual(row["status"], "PASS")
        cells = {c["address"]: c["value"] for c in row["instance"]["initial_memory"]}
        table = row["arguments"]["a"]
        self.assertEqual(len(cells), 5)
        self.assertEqual(cells[cells[table]], 7)
        self.assertEqual(cells[cells[table + 4] + 4], 9)

    def test_cli_without_binds_selects_named_contract(self):
        self.source.write_text(BUMP)
        p = subprocess.run(
            [
                sys.executable,
                "-m",
                "spectest",
                "run",
                str(self.source),
                "--function",
                "bump",
                "--spec",
                "inc",
                "--qcp-binary",
                str(BINARY),
                "--output-dir",
                str(self.out),
            ],
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertEqual(p.returncode, 0, p.stderr)
        row = json.loads((self.out / "report.json").read_text())["results"][0]
        self.assertTrue(row["instance"]["complete"])
        self.assertEqual(row["spec"], "inc")
