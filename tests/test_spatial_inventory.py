"""Only explicit QCP proof roots can bind Auto results to an execution."""
from copy import deepcopy
import unittest

from spectest.itp_schedule import bind_proof_roots
from tests import test_auto_backend as fixtures
from tests.test_auto_backend import annotation_sample, sample, PRE


class RootInventoryTests(unittest.TestCase):
    apply = fixtures.AutoBackendTests.apply

    def test_sharing_and_automatic_roots(self):
        names = ["inspect_entail_wit_1", "inspect_entail_wit_2"]
        roots = ["proof_of_" + name for name in names]
        records = [{"kind": "entailment", "proof_roots": names}]
        original = deepcopy(records)
        binding = {"all_interface_roots": roots, "interface_roots": [roots[1]]}
        self.assertEqual(bind_proof_roots("inspect", records, binding), {roots[1]: 0})
        self.assertEqual(records, original)

    def test_duplicate_foreign_malformed_and_wrong_family_are_rejected(self):
        name = "inspect_entail_wit_1"
        binding = dict.fromkeys(("all_interface_roots", "interface_roots"), ["proof_of_" + name])
        for bad in (None, {}, 1, name, [name, name], [0], ["other_entail_wit_1"],
                    ["inspect_entail_wit_2"], ["inspect_entail_wit_0"], ["inspect_safety_wit_1"]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                bind_proof_roots("inspect", [{"kind": "entailment", "proof_roots": bad}], binding)

    def test_witness_counts_and_lines_never_replace_a_missing_parent(self):
        for key in ("WitnessList", "verification_conditions", "manual_obligations"):
            with self.subTest(key=key):
                case, raw = annotation_sample()
                for side in (case, raw["spec_test"]):
                    side["vc_results"][0].pop("proof_roots")
                raw[key] = [{"functionName": "inspect", "line": 11, "manual": 1}]
                result, _ = self.apply(case, raw)
                self.assertEqual(result["status"], "UNKNOWN")
                self.assertTrue(result["auto_route"]["itp_required"])

    def test_unrepresented_safety_parent_prevents_writeback(self):
        case, raw = annotation_sample()
        case["residual_vcs"].append("proof_of_inspect_safety_wit_1")
        result, _ = self.apply(case, raw)
        self.assertFalse(result["auto_route"]["parent_coverage"])
        self.assertEqual(result["status"], "UNKNOWN")
        self.assertTrue(result["auto_route"]["itp_required"])

    def test_entry_exit_only_allows_real_inline_calls(self):
        for kind, count, expected in (("inline-call", 3, "PASS"), ("inline-call", 0, "UNKNOWN"),
                                      ("contract-check", 3, "UNKNOWN"), ("contract-use", 1, "UNKNOWN")):
            with self.subTest(kind=kind, count=count):
                case, raw = sample(PRE)
                for side in (case, raw["spec_test"]):
                    side["abstraction_events"] = [{"kind": kind, "function": "helper", "count": count}]
                result, _ = self.apply(case, raw)
                self.assertEqual(result["status"], expected)
