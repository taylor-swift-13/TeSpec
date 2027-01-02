"""Eligibility, paired tactics and whole-VC accounting without invoking Rocq."""
import unittest

from tools.benchmark import fiber_replay as replay


class FiberReplayTests(unittest.TestCase):
    def test_overlap_uses_one_timeout_and_audits_each_root(self):
        body = r"EX y, Znth i xs y \/ forall x, TT && emp |-- “x = x” && “x >= 0” && emp"
        self.assertEqual(replay.gates(body, ""), ["pure"])
        gates = replay.gates(body, "Ltac aligned_guards discharge := idtac.")
        self.assertEqual(gates, ["pure", "aligned"])
        roots = [dict(name="p", gates=gates, imports_sha256="x"),
                 dict(name="q", gates=["aligned"], imports_sha256="y")]
        for condition, pure, aligned in (("new", "compact_entail", "aligned_guards fiber_fact"),
                                         ("old", "unshelve pure_tail", "close_aligned")):
            script = replay.program(roots, {"x": "(* X *)", "y": "(* Y *)"}, condition)
            program = replay.ad._batch_program(script, ["p", "q"])
            self.assertEqual(program.count("timeout 1 (first ["), 2)
            self.assertIn(f"first [solve [{pure}] | solve [unshelve {aligned}]]", program)
            self.assertEqual(program.count("Print Assumptions checked_"), 2)
            self.assertLess(program.index("End Scope0."), program.index("(* Y *)"))

    def example(self):
        def query(index, names, context=True):
            return dict(index=index, context=context, roots=[dict(name=n, gates=["pure"]) for n in names])

        group = dict(key=["test"], queries=[query(0, "ab"), query(1, "c"), query(2, "d", False)],
                     programs={"old": "a" * 64, "new": "b" * 64})
        trials = []
        for i, names in enumerate(["", "ac", "bc", "a"]):
            condition = replay.ORDER[i]
            run = dict(condition=condition, checked=list(names), assumptions=[], seconds=1,
                       compiler_sha256="c" * 64, program_sha256=group["programs"][condition])
            trials.append(dict(run, binding=replay.digest([group, i, run])))
        return dict(plan=dict(groups=[group]), receipts=[dict(key=group["key"], trials=trials)])

    def test_no_mixing_orders_and_no_context_stays_in_denominator(self):
        result = replay.summary(self.example())
        self.assertEqual((result["selected_roots"], result["attempted_roots"], result["no_context"]),
                         (4, 3, 1))
        self.assertEqual(result["per_root"]["changed"], dict(old=1, new=2))
        self.assertEqual(result["missing_context"], [["test", 2, "d"]])
        self.assertEqual(result["whole_vc"]["forward"]["new"], 1)
        self.assertEqual(result["whole_vc"]["strict_gain"], 1)
        self.assertEqual(result["whole_vc"]["changed"], dict(old=0, new=0))

    def test_misbound_trial_and_undeclared_assumption_rejected(self):
        data = self.example()
        run = data["receipts"][0]["trials"][1]
        run["assumptions"] = ["Untrusted.fact"]
        with self.assertRaisesRegex(ValueError, "binding"):
            replay.summary(data)
        del run["binding"]
        run["binding"] = replay.digest([data["plan"]["groups"][0], 1, run])
        with self.assertRaisesRegex(ValueError, "assumptions"):
            replay.summary(data)


if __name__ == "__main__":
    unittest.main()
