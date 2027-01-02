import unittest
from unittest.mock import patch

from tools.benchmark import interval_replay as iv


class IntervalReplayTests(unittest.TestCase):
    def setUp(self):
        self.call = ("suite", "task", "point")
        self.arms = [(*self.call, arm) for arm in ("inline", "modular")]
        self.keys = [(*arm, 1) for arm in self.arms]
        self.index = {self.keys[0]: dict(kind="return", roots="r"),
                      self.keys[1]: dict(kind="entailment", roots="a b")}
        self.repeat = dict(paired="UNKNOWN", inline="UNKNOWN", modular="UNKNOWN",
                           inline_reason="residual_vc_requires_proof",
                           modular_reason="residual_vc_requires_proof")
        source = dict(zip(("suite", "task", "input"), self.call))
        self.panel = dict(inputs=[dict(source, driver="main", repeat=self.repeat)])
        self.prior = dict(callbacks=[], pending=[
            dict(source, arm=k[3], cause=self.repeat[k[3] + "_reason"],
                 attempted=1, queries={row["kind"]: 1}) for k, row in self.index.items()
        ])

    def test_no_partial_inputs_or_queried_root_subsets(self):
        calls = iv.proof_only(self.panel, self.prior, self.index)
        self.assertEqual(calls, {self.call: set(self.keys)})
        hits = [dict(key=self.keys[0], roots=["r"])]
        self.assertFalse(iv.choose(calls, self.index, hits))
        hits.append(dict(key=self.keys[1], roots=["a"]))
        self.assertFalse(iv.choose(calls, self.index, hits))
        hits[-1]["roots"].append("b")
        self.assertEqual(iv.choose(calls, self.index, hits), calls)
        hits[-1]["roots"].reverse()
        with self.assertRaises(ValueError):
            iv.choose(calls, self.index, hits)

    def test_discard_mixed_calls_and_ignore_already_passed_arm(self):
        self.prior["pending"][1]["cause"] = self.repeat["modular_reason"] = "loop_unroll_limit"
        self.assertFalse(iv.proof_only(self.panel, self.prior, self.index))
        self.repeat["modular"] = "PASS"
        self.prior["pending"].pop()
        self.assertEqual(iv.proof_only(self.panel, self.prior, self.index), {self.call: {self.keys[0]}})
        self.prior["pending"][0]["queries"]["return"] += 1
        with self.assertRaises(ValueError):
            iv.proof_only(self.panel, self.prior, self.index)

    def test_entry_is_the_only_change(self):
        array = next(iter(iv.views.ARRAYS))
        bodies = dict(a=f"{array}.seg x (sublist i j l)", b="True")
        rules, names = iv.views.intervals(bodies)
        active = rules[rules.index(iv.ENTRY):].rstrip()

        def intercept(case, records, tactic, normalize):
            self.assertIsNone(iv.replay.ad.checkpoint_width(iv.replay.LIMIT))
            script, recognized = iv.views.intervals(bodies)
            self.assertEqual(recognized, names)
            self.assertEqual(script, rules.replace(active, tactic))
            return normalize(script + iv.OFFER, tactic)

        with patch.object(iv.replay, "run_group", intercept):
            self.assertEqual(iv.attempt({}, [], active), iv.attempt({}, [], iv.DISABLED))
        self.assertNotEqual(iv.shape(rules + iv.OFFER, active),
                            iv.shape("Import Changed.\n" + rules + iv.OFFER, active))
        with self.assertRaises(ValueError):
            iv.shape(rules, active)

    def test_preflight_freezes_order_and_deadline(self):
        array = next(iter(iv.views.ARRAYS))
        raw = f"Definition a := {array}.seg x (sublist i j l).\nDefinition b := True.\n".encode()
        names = ["a", "b"]
        rules, _ = iv.views.intervals(iv.replay.root_bodies(raw, names))
        group = dict(rows=[dict(roots=[n]) for n in names])

        def render(case, records, ms):
            self.assertEqual(ms, 20000)
            script = rules + ("\nDefinition checked_0 := ltac:(unfold a; timeout 6 (first [" +
                              iv.OFFER + "])).\nDefinition checked_1 := ltac:(unfold b; timeout 6 (t)).\n")
            with self.assertRaises(iv.replay.ad.Unsupported):
                iv.replay.ad._compile_original({}, None, raw, script, None)

        with patch.object(iv.replay.ad, "prove_original_batch", render):
            iv.preflight(group, {}, names)
            self.assertEqual(group["scripts"]["root_seconds"], 6)
            self.assertNotEqual(group["scripts"]["before"], group["scripts"]["after"])
            group["rows"].reverse()
            with self.assertRaises(ValueError):
                iv.preflight(group, {}, names)


    def test_assignment_control_leaves_guards_and_sibling_rules_unchanged(self):
        rule = iv.Assignment
        enabled, names = rule.offered(
            {"a": "emp |-- “ p ” && emp", "b": "True"}, iv.assignment.ASSIGNMENT
        )
        self.assertEqual(names, ["a"])
        original = iv.assignment.ASSIGNMENT

        def intercept(case, records, tactic, normalize):
            self.assertFalse(iv.replay.ad.goal_module.worth_sharing(2**21, 8))
            self.assertIsNone(iv.replay.ad.checkpoint_width(iv.replay.LIMIT))
            self.assertEqual(iv.assignment.ASSIGNMENT, original.replace(enabled, tactic))
            return normalize(iv.assignment.ASSIGNMENT + rule.offer, tactic)

        with patch.object(iv.replay, "run_group", intercept):
            self.assertEqual(iv.attempt({}, [], enabled, rule),
                             iv.attempt({}, [], rule.disabled, rule))
            with self.assertRaises(ValueError):
                iv.attempt({}, [], "fail", rule)
        self.assertEqual(iv.assignment.ASSIGNMENT, original)
        with self.assertRaises(ValueError):
            iv.shape(original, enabled, rule)

    def test_assignment_selection_requires_a_visible_transition(self):
        raw = "Definition local := emp |-- “ M 3 ” && emp.".encode()
        record = dict(check_mode="exact", vc=dict(proof_roots=["local"], kind="entailment"))
        with (patch.object(iv.replay.ad, "_use_post_views", return_value=True),
              patch("spectest.auto_imported_facts.imported_tactics") as rules):
            rules.return_value = "Ltac f := fail."
            self.assertFalse(iv.Assignment.trigger({"vc": {}}, raw, record))
            rules.return_value = "Ltac forward_chain := forward_search checked_side."
            self.assertEqual(iv.Assignment.trigger({"vc": {}}, raw, record), ["local"])

    def test_cold_and_warm_replay_the_same_scripts(self):
        evidence = iv.ROOT / "paper/evidence"
        cold = iv.read(evidence / "premises-search.json")
        warm = iv.read(evidence / "premises-warm.json")
        self.assertEqual(cold["plan"], warm["plan"])
        for data, rule in ((cold, iv.Premises), (warm, iv.WarmPremises)):
            self.assertEqual(iv.summary(data, rule), data["summary"])
        for a, b in zip(cold["trials"], warm["trials"], strict=True):
            for x, y in zip(a, b, strict=True):
                for field in ("program", "compiler", "manifest", "goal", "support"):
                    self.assertEqual(x[field], y[field])
        warm["trials"][0][0]["prime_s"] = 0
        with self.assertRaisesRegex(ValueError, "warm-up time"):
            iv.summary(warm, iv.WarmPremises)

    def test_premise_control_keeps_frame_and_other_tactics(self):
        rule = iv.Premises
        mixed = "emp |-- “ Zlength xs = i + 1 ” && emp"
        self.assertFalse(rule.accepts(mixed.replace("1", "10")))
        self.assertFalse(rule.accepts(mixed.replace("|--", "=")))
        active, names = rule.offered({"s": mixed, "q": "emp |-- emp"}, iv.assignment.PREMISES)
        self.assertEqual(names, ["s"])
        old = iv.assignment.ASSIGNMENT
        with rule.switch(rule.disabled):
            self.assertIn(rule.disabled, iv.assignment.PREMISES)
            self.assertEqual(old, iv.assignment.ASSIGNMENT)
        self.assertIn(active, iv.assignment.PREMISES)


if __name__ == "__main__":
    unittest.main()
