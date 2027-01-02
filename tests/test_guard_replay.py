"""The controlled replay should need no new verdicts and no compiler in audit mode."""
import unittest
from unittest.mock import patch

from tools.benchmark import guard_replay as replay


class GuardReplayTests(unittest.TestCase):
    def test_control_only_omits_the_two_guard_calls(self):
        body = "forall xs, Zlength xs = j -> p |-- “ Znth i ((@app Z) xs ys) 0 <= j ” && “ True ”"
        imported = "Ltac compact_entail := idtac. Ltac guarded_safety := idtac."

        def builder():
            return (replay.ad.fair_search("fallback", ["root"], None, body=body, imported=imported),
                    replay.auto_segment_guards.segment_guards(True, closed=True))

        full = builder()
        old, before = replay.build("old", builder)
        new, after = replay.build("new", builder)
        self.assertEqual(full, builder())
        self.assertEqual(old, "timeout 1 (fallback)")
        self.assertEqual(new, "timeout 1 (first [solve [timeout 1 (guarded_safety)] | fallback])")
        self.assertEqual(after.replace(replay.CLOSED, ""), before)
        self.assertIn("solve [transition_seed]", before)
        self.assertEqual(replay.gates(body, imported, old, new)["gates"], ["proposal"])
        self.assertEqual(replay.gates(body, "", old, old)["missing"], ["proposal"])

    def test_package_path_never_counts_a_guard_declaration_as_use(self):
        imported = "Ltac guard_closed := idtac."
        package = "let k := constr:(tespec_package_1) in exact (proj1 k)"
        segment = "unshelve segment_assignment"
        self.assertEqual(replay.gates("", imported, package, package),
                         dict(gates=[], missing=[], packaged=True))
        self.assertEqual(replay.gates("", imported, segment, segment)["gates"], ["closed"])
        self.assertEqual(replay.gates("", "", segment, segment)["missing"], ["closed"])

    def example(self):
        key = ["suite", "task", "entry", "modular", "exact", "return"]
        roots = [dict(name=n, gates=["closed"] if n != "c" else [],
                      missing=[] if n != "c" else ["proposal"], packaged=False) for n in "abc"]
        queries = [dict(index=i, identity="1"*64, context=True, roots=part)
                   for i, part in enumerate((roots[:1], roots[1:]))]
        group = dict(key=key, queries=queries, layout=[], goal_sha256="2"*64, imports_sha256="3"*64,
                     manifest_sha256="4"*64, programs=dict(old="a"*64, new="b"*64))
        trials = []
        for i, (condition, names) in enumerate(zip(replay.ORDER, ["", "ab", "ab", "b"], strict=True)):
            receipt = dict(condition=condition, seconds=1, checked=list(names), assumptions=[], used_layout=[],
                           compiler_sha256="5"*64, program_sha256=group["programs"][condition])
            trials.append(dict(receipt, binding=replay.digest([group, i, receipt])))
        return dict(plan=dict(groups=[group]), receipts=[dict(key=key, trials=trials)])

    def test_complete_vcs_require_all_roots_in_each_order(self):
        data = self.example()
        result = replay.summary(data)
        self.assertEqual(result["no_context"], 1)
        self.assertEqual(result["per_root"]["strict_gain"], 1)
        self.assertEqual(result["whole_vc"]["forward"]["new"], 1)
        self.assertEqual(result["incompletely_offered_queries"], 1)
        trial = data["receipts"][0]["trials"][1]
        trial["used_layout"].append("Foreign.extra")
        with self.assertRaisesRegex(ValueError, "binding"):
            replay.summary(data)
        del trial["binding"]
        trial["binding"] = replay.digest([data["plan"]["groups"][0], 1, trial])
        with self.assertRaisesRegex(ValueError, "layout assumptions"):
            replay.summary(data)

    def test_public_inventory_rejects_lost_queries_and_rebound_roots(self):
        plan = self.example()["plan"]
        group, = plan["groups"]

        def reference():
            return None, {}, {(*group["key"][:4], i): dict(
                kind="return", roots=roots, before_identity="1"*64, original_goal_sha256="2"*64)
                for i, roots in enumerate(("a", "b c"))}

        with patch.object(replay, "reference", reference):
            replay.audit_plan(plan)
            group["queries"].pop()
            with self.assertRaisesRegex(ValueError, "missing proof-only"):
                replay.audit_plan(plan)
            group["queries"][0]["roots"][0]["name"] = "b"
            with self.assertRaisesRegex(ValueError, "archived query"):
                replay.audit_plan(plan)
