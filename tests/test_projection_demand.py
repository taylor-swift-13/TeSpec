import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.benchmark import projection_demand as demand


class ProjectionDemandTests(unittest.TestCase):
    def setUp(self):
        self.layout = dict(memory_rules="naive_C_Rules", architecture_bits=32, byte_order="little",
                           field_address_semantics="base-plus-byte-offset/v1")
        self.raw = "(* frozen μ *)".encode()
        self.case = {"vc": {}}
        self.key = ("fixed", "suite", "task", "call", "inline")
        self.expected = {self.key: ("source", "PASS", "checked")}
        for target, kwargs in (("frozen_goal", {"return_value": self.raw}),
                               ("_compile_original", {"side_effect": AssertionError("compiler reached")}),
                               ("solve_heap", {"side_effect": AssertionError("solver reached")})):
            stub = patch.object(demand.projection, target, **kwargs)
            stub.start()
            self.addCleanup(stub.stop)

    def record(self, fact="", atoms="shape(x)", goal="shape(2)"):
        return demand.path_record(self.layout, dict(kind="return", status="UNKNOWN", proof_roots=["root"],
                                  path=f"PROP[{fact}] LOCAL[] SEP[{atoms}]", goal=f"PROP[] LOCAL[] SEP[{goal}]"))

    def test_context_and_negative_control(self):
        self.assertIsNone(demand.replay(self.case, self.record(atoms="", goal="")))
        ok = demand.replay(self.case, self.record("x == 2"))
        self.assertEqual(ok["goal_bytes"], len(self.raw))
        self.assertEqual(ok["blocked"], "")
        blocked = demand.replay(self.case, self.record("opaque(x) == 1"))
        self.assertEqual((blocked["blocked"], blocked["without_prop"]), ("unsupported_finite_function", ""))
        other = demand.replay(self.case, self.record(atoms="shape(x); store(address(x), signed int, 1)"))
        self.assertTrue(other["without_prop"])
        with patch.object(demand.projection, "frozen_goal", side_effect=demand.projection.Unsupported("tampered")):
            with self.assertRaisesRegex(ValueError, "tampered"):
                demand.replay(self.case, self.record())

    def test_unsupported_route_only(self):
        self.assertFalse(demand.requested(dict(status="UNKNOWN", supported=True)))
        self.assertTrue(demand.requested(dict(status="UNKNOWN", supported=False)))
        for reason in ("result_projection", "solver_unknown:timeout", "counterexample_query_sat"):
            self.assertFalse(demand.requested(dict(prior_reason=reason, certificate="KERNEL_CHECKED")))
        self.assertTrue(demand.requested(dict(prior_reason="opaque_definition:f", certificate="KERNEL_CHECKED")))

    def test_historical_success_must_remain_eligible_and_identical(self):
        receipt = dict(goal_sha256=demand.sha256(self.raw).hexdigest(), program="old script")
        decision = dict(input=self.record("opaque(x) == 1"), status="VALID", prior_reason="opaque_definition:f",
                        decision_backend="rocq-reduction-and-heap", projection=receipt)
        with self.assertRaisesRegex(ValueError, "successful projection"):
            demand.request(self.case, decision)
        decision["input"] = self.record()
        with self.assertRaisesRegex(ValueError, "successful projection"):
            demand.request(self.case, decision)
        row = dict(goal_sha256=receipt["goal_sha256"], blocked="",
                   program_sha256=demand.sha256(receipt["program"].encode()).hexdigest())
        with patch.object(demand, "replay", return_value=row):
            self.assertTrue(demand.request(self.case, decision)["success"])
            receipt["goal_sha256"] = "0" * 64
            with self.assertRaisesRegex(ValueError, "successful projection"):
                demand.request(self.case, decision)

    def test_receipt_binding_and_repeated_goal_accounting(self):
        with tempfile.TemporaryDirectory() as tmp:
            route = dict(attempted=2, results=[], proof_root_vc_indices={})
            self.case.update(target_layout=self.layout, status="PASS", reason="checked", auto_route=route, vc_results=[])
            for i, fact in enumerate(("opaque(x) == 1", "x == 2")):
                record = self.record(fact)
                record["vc"]["proof_roots"] = [f"root{i}"]
                route["proof_root_vc_indices"][f"proof_of_root{i}"] = i
                decision = dict(status="VALID", reason="original_decide_kernel_checked", certificate="KERNEL_CHECKED",
                                vc_index=i)
                path = Path(tmp) / f"query-{i}.json"
                path.write_text(json.dumps(dict(decision, input=record, prior_reason="nonfinite_list")))
                item = dict(decision, artifact=str(path), sha256=demand.sha(path))
                route["results"].append(item)
                self.case["vc_results"].append(dict(record["vc"], status="VALID", original_status="UNKNOWN",
                                                    auto_decision=item))
            panel = {"fixed": {"binary_sha256": "binary"}}
            prov = dict(binary_sha256="binary", runtime_source_sha256="source")
            with patch.object(demand, "attempts", return_value=[(self.key, prov, self.case)]):
                data = demand.extract(None, panel, {}, self.expected)
                path.write_text("{}")
                with self.assertRaises(ValueError):
                    demand.extract(None, panel, {}, self.expected)
            total = demand.summarize(data, self.expected)["cumulative"]
            self.assertEqual(total["before"]["calls"], 1)
            self.assertEqual(total["before"]["invocations"], 2)
            self.assertEqual(total["before"]["goal_bytes"], 2 * len(self.raw))
            self.assertEqual(total["after"]["invocations"], 1)
            self.assertEqual(total["restored_without_prop"], 1)
            data["rows"].append(data["rows"][0])
            with self.assertRaisesRegex(ValueError, "duplicate"):
                demand.summarize(data, self.expected)


if __name__ == "__main__":
    unittest.main()
