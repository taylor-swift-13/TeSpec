"""The ablation changes only the import of an earlier package's closed fact."""
import unittest
from unittest.mock import patch

from tools.benchmark import package_replay as replay


class PackageReplayTests(unittest.TestCase):
    def test_separate_selection_from_unused_folding_script(self):
        def plan(script="unused", goal="goal", manifest="original"):
            return dict(groups=[dict(roots=["a"], program_sha256=script, goal_sha256=goal,
                                     manifest_sha256=manifest)])

        original = replay.cohort(plan())
        self.assertEqual(original, replay.cohort(plan(script="other")))
        self.assertNotEqual(original, replay.cohort(plan(goal="other")))
        self.assertNotEqual(original, replay.cohort(plan(manifest="other")))

    def setUp(self):
        names = ["start", "local", "step"]
        body = "x |-> 1 |-- EX ys, “ safeExec p c q ” && IntArray.full x 1 ys"
        definitions = (body, "safeExec p c q -> " + body, body)
        self.raw = "".join(f"Definition {n} := {b}.\n" for n, b in zip(names, definitions)).encode()
        self.case = dict(vc=dict(immutable_sha256={"goal": replay.folding.sha256(self.raw).hexdigest()}),
                         vc_results=[dict(kind="entailment", path="", goal=b) for b in definitions])
        group = dict(roots=[dict(index=i, name=n) for i, n in enumerate(names)])
        imports = "Ltac forward_chain := fail.\nLtac transition_steps k := fail.\n"
        with patch.object(replay, "imported_tactics", return_value=imports) as scope:
            self.names, self.programs = replay.scripts(group, self.case, self.raw, names)
            self.assertEqual(scope.call_args.args[2]["goal"], "\n".join(definitions))
            self.assertIsNone(replay.scripts(group, self.case, self.raw, names[:2]))

    def test_history_only_and_original_types(self):
        self.assertEqual(self.names, ["start", "step"])
        reuse, control = self.programs["reuse"], self.programs["control"]
        self.assertEqual(reuse.count(replay.IMPORT), 1)
        self.assertEqual(reuse.replace(replay.IMPORT, "idtac"), control)
        self.assertIn("solve [transition_seed]", control)
        self.assertEqual(control.count("is_ground V; is_ground G"), 2)
        for i, name in enumerate(self.names):
            self.assertIn(f"let t := type of checked_{i} in tryif constr_eq t {name}", control)
            self.assertIn(f"let k := constr:(tespec_package_{i}) in exact (proj1 k)", control)
        self.assertNotIn("unfold start", control.split("Definition checked_0 :=")[1])

    def test_outside_policy_remains_open_even_with_a_checked_tag(self):
        def compiler(*args, compiler_evidence):
            compiler_evidence["sha256"] = "a" * 64
            return ("TESPEC_BATCH 0 CHECKED\nTESPEC_BATCH 1 CHECKED\nTESPEC_DECIDE_ASSUMPTIONS\n"
                    "TESPEC_DECIDE_ROOT 0\nClosed under the global context\n"
                    "TESPEC_DECIDE_ROOT 1\nAxioms:\nextra : False\n"
                    + "".join(f"TESPEC_LOCATE {n}\nConstant {replay.ad._ASSUMPTIONS[n]}\n"
                              for n in sorted(replay.ad._ASSUMPTIONS)))

        with patch.object(replay.ad, "_compile_original", side_effect=compiler):
            result = replay.attempt(self.case, (self.raw, self.names, self.programs), "reuse")
        self.assertEqual([a["status"] for a in result["answers"]], ["checked", "outside_policy"])
