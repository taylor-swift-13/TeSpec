"""Compare only observed launches, keeping safety and functional outcomes distinct."""
from unittest import TestCase

from tools.benchmark import safety_comparison as comparison


class LaunchedComparison(TestCase):
    def test_archived_launches_and_repeated_harnesses(self):
        data = comparison.compare("guarded", False)
        native, port = data["cn"], data["adapted"]
        self.assertEqual(native["raw"]["calls"], 282)
        self.assertEqual(data["both_launched"]["profiles"], {
            "PASS/PASS/PASS": 170, "FAIL/FAIL/FAIL": 86, "PASS/FAIL/PASS": 3,
            "CRASH/FAIL/FAIL": 17, "CRASH/PASS/PASS": 6,
        })
        self.assertEqual(native["raw"]["functional_decisions"], 259)
        self.assertEqual(port["raw"]["functional_agreement"], 1004)
        self.assertEqual(port["raw"]["other_cn_pass"],
                         {"uninitialized_read": 3, "arithmetic_vc": 4})
        self.assertEqual(port["distinct"]["other_cn_pass"],
                         {"uninitialized_read": 1, "arithmetic_vc": 4})
        self.assertEqual(port["distinct"]["calls"], 1031)

    def test_never_merge_different_contracts(self):
        pair = dict(pair_id="a", cn_function="f", qcp_function="f",
                    cn_sha256="a"*64, qcp_sha256="b"*64)
        trial = dict(original_harness_sha256="c"*64, compat_harness_sha256="d"*64,
                     compat_c_tokens_sha256="e"*64)
        row = dict(body_sha256="0"*64, main_sha256="1"*64, entry_sha256="2"*64)
        key = comparison.subject(row, trial, pair)
        self.assertNotEqual(key, comparison.subject(row, trial, dict(pair, cn_sha256="5"*64)))
        self.assertNotEqual(key, comparison.subject(dict(row, main_sha256="6"*64), trial, pair))
