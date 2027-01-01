"""No post-hoc cohort selection or dependence on successful ITP replays."""

import unittest

from tools.benchmark.effect_lifetimes import instrument
from tools.benchmark.effect_limits import selected
from tools.benchmark.effect_links import undefined
from tools.benchmark.effect_study import (
    join,
    measurements,
    native_layout_receipts,
    observed,
    restore_native_layouts,
    summary,
)


class EffectStudyTests(unittest.TestCase):
    def test_local_cleanup_matches_registration_and_lexical_scope(self):
        init = "(c_add_to_ghost_state((&idx), sizeof(unsigned long), get_cn_stack_depth()), 1)"
        edits = [{"kind": "for_initializer", "line": 3, "after": init}]
        code = f"#include <cn-executable/utils.h>\nfor (\nunsigned long idx = {init};\n"
        output, count = instrument(code, edits)
        self.assertEqual(count, 1)
        self.assertIn("unsigned long idx __attribute__((cleanup(", output)
        self.assertIn("c_remove_from_ghost_state(p, sizeof(*p))", output)
        self.assertIn(init, output)
        for corrupted in (code.replace("for (", "if ("), code.replace("idx =", "j =")):
            with self.assertRaises(ValueError):
                instrument(corrupted, edits)

    def test_link_audit_never_counts_callers_as_missing_symbols(self):
        log = """Undefined symbols for architecture arm64:
            "_declared", referenced from:
                _client in case.o
            "__with_prefix", referenced from:
                _client in case.o
        """
        self.assertEqual(undefined(log), {"declared", "_with_prefix"})
        self.assertEqual(
            undefined("client.o: undefined reference to 'external'"), {"external"}
        )
        self.assertEqual(undefined("unused function '_unused'"), set())

    def sample(self):
        case = {
            "id": "a",
            "same_entry": True,
            "replay": "CAPTURE",
            "inline": {"auto_status": "UNKNOWN", "itp_status": "PASS"},
            "modular": {"auto_status": "PASS"},
            "status": "PASS",
        }
        left = {
            "status": "UNKNOWN",
            "reason": "unverified_external_call",
            "instance": {"complete": False, "pending_effect_vcs": [1]},
        }
        right = {"status": "PASS", "reason": "valid"}
        return measurements(case, left, right)

    def test_counts_auto_once_per_input_and_time_once_per_job(self):
        raw = self.sample()
        self.assertEqual(raw["paired"], "UNKNOWN")
        a = {
            i: (
                {"task": "f", "main_sha256": "x"},
                dict(raw, job_seconds=2 if i == 1 else ""),
            )
            for i in (1, 2)
        }
        cohort = {
            key: {
                "main_sha256": "x",
                "unassisted_reason": "inline_symbolic_external_call",
            }
            for key in a
        }
        rows = list(join(a, a, cohort))
        self.assertEqual([r["external_cohort"] for r in rows], [1, 1])
        total = summary(rows)
        self.assertEqual(total["after"]["job_seconds"], 2)
        self.assertEqual(total["after"]["pending_inputs"], 2)
        self.assertEqual(total["before"]["paired"], {"UNKNOWN": 2})
        self.assertEqual(total["tasks"], 1)
        with self.assertRaises(ValueError):
            list(join(a, {1: a[1]}, cohort))
        with self.assertRaises(ValueError):
            list(join(a, {**a, 2: ({"task": "g"}, raw)}, cohort))

    def test_driver_pairing_preserves_models_and_separates_recaptures(self):
        facts = {
            "task": "t",
            "entry": "C",
            "main_sha256": "src",
            "entry_sha256": "o",
            "bind_sha256": "old",
            "environment_sha256": "e",
        }
        captured = dict(facts, entry_sha256="n", bind_sha256="new")
        cohort = {0: {"main_sha256": "src", "unassisted_reason": ""}}
        arm = {"complete": False}

        def pair(other, **opts):
            return list(join({0: (facts, arm)}, {0: (other, arm)}, cohort, **opts))

        with self.assertRaises(ValueError):
            pair(captured)
        (r,) = pair(captured, driver_pairing=True)
        self.assertEqual(
            (r["recaptured"], r["before_entry_sha256"], r["entry_sha256"]),
            (1, "o", "n"),
        )
        self.assertEqual(pair(facts, driver_pairing=True)[0]["recaptured"], 0)
        for key in ("main_sha256", "environment_sha256", "task"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                pair(dict(captured, **{key: "changed"}), driver_pairing=True)

    def test_missing_layout_can_be_filled_but_not_replaced(self):
        def compare(old, new, result):
            frozen = {
                "entry_sha256": "entry",
                "bind_sha256": "bind",
                "main_sha256": "main",
            }
            before = {
                0: (
                    dict(frozen, inline_layout_sha256=old),
                    {"complete": False, "inline": result},
                )
            }
            after = {0: (dict(frozen, inline_layout_sha256=new), {"complete": False})}
            cohort = {0: {"main_sha256": "main", "unassisted_reason": ""}}
            return next(join(before, after, cohort, driver_pairing=True))

        self.assertEqual(compare("", "v1", "UNKNOWN")["recaptured"], 0)
        for args in (
            ("v1", "v2", "UNKNOWN"),
            ("v1", "", "UNKNOWN"),
            ("", "v1", "PASS"),
        ):
            with self.subTest(args=args), self.assertRaises(ValueError):
                compare(*args)

    def test_native_pass_without_replay_needs_both_raw_layouts(self):
        key = ("suite", "task", "input")
        facts = {"inline_layout_sha256": "target", "modular_layout_sha256": ""}
        passed = {"inline": "PASS", "inline_reason": "qcp_full_auto_passed"}
        target = (key, "inline")
        prior = {target: ("target", "bound")}
        native = {target: ("target", "not_required")}

        def recover(before=prior, after=native, **changed):
            current = dict(facts, inline_layout_sha256="")
            receipts = native_layout_receipts(
                {key: (facts, {})}, {key: (current, {**passed, **changed})}, before, after
            )
            self.assertEqual(current, facts)
            self.assertEqual(len(receipts), 1)
            return receipts[0]

        receipt = recover()
        self.assertEqual(receipt["after_target_layout_sha256"], "target")
        # Two successive native passes both omit the replay digest.
        def restore(raw, previous=receipt):
            row = dict(facts, inline_layout_sha256="")
            restore_native_layouts({key: (row, passed)}, raw, [previous])
            self.assertEqual(row, facts)

        restore(native)
        for invalid in ({}, prior, {target: ("other", "not_required")}):
            with self.assertRaises(ValueError):
                restore(invalid)
        with self.assertRaises(ValueError):
            restore(native, dict(receipt, before_target_layout_sha256="other"))
        for changes in (
            {"before": {}},
            {"after": {}},
            {"before": {target: ("other", "bound")}},
            {"after": {target: ("other", "not_required")}},
            {"after": {target: ("target", "failed")}},
            {"inline": "UNKNOWN"},
            {"inline_reason": "auto_original_obligations_valid"},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                recover(**changes)

    def test_outcomes_include_return_and_frame_and_ignore_order(self):
        a, b = [{"address": v, "type": "int", "value": v} for v in (8, 16)]
        inst = {"complete": True, "return_value": 4, "final_memory": [a]}
        expected = observed({"instance": inst, "memory_search": {"caller_frame": [b]}})
        self.assertEqual(
            expected, observed({"instance": dict(inst, final_memory=[b, a])})
        )
        self.assertNotEqual(expected, observed({"instance": inst}))
        self.assertNotEqual(
            expected,
            observed({"instance": dict(inst, return_value=3, final_memory=[b, a])}),
        )

    def test_cutoffs_cover_either_version_and_either_arm(self):
        rows = []
        for n, key in enumerate(
            (
                "before_inline_reason",
                "after_modular_reason",
                "after_inline_reason",
                "before_modular_reason",
            )
        ):
            row = {"suite": "fe", "task": "t", "input": str(n), "entry": "C"}
            for run in ("before", "after"):
                for mode in ("inline", "modular"):
                    row[run + "_" + mode + "_reason"] = "residual_vc_requires_proof"
            rows.append(
                {**row, key: "loop_unroll_limit" if n % 2 else "call_depth_limit"}
            )
        entries = selected(
            [
                *rows,
                dict(row, input="no-cutoff"),
                dict(rows[0], input="fallback", entry="callback"),
            ]
        )
        self.assertEqual(set(entries), {("fe/t", str(i)) for i in range(4)})
