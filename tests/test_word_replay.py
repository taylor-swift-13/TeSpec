import unittest
from unittest.mock import patch

from tools.benchmark import word_replay as w


class WordReplayTests(unittest.TestCase):
    def test_baseline_is_data(self):
        self.assertEqual(w.literal('raise Exception()\nTACTICS = "old"'), "old")
        for source in ('TACTICS = str(1)', 'TACTICS = 3', 'TACTICS = "a"\nTACTICS = "b"'):
            with self.assertRaises(ValueError):
                w.literal(source)

    def test_trigger_requires_both_observation_and_eligible_root(self):
        raw = b"Definition a := X |-- EX z, Permutation Zlength @cons.\nDefinition b := True.\n"
        record = dict(check_mode="exact", vc=dict(proof_roots=["a", "b"], kind="return"))
        case = dict(target_layout=dict(memory_rules="naive_C_Rules"))
        self.assertEqual(w.triggered(case, raw, record), [])
        case["instance"] = dict(entry_confirmed=True)
        self.assertEqual(w.triggered(case, raw, record), ["a"])
        self.assertEqual(w.triggered(case, raw.replace(b"Permutation", b"foo"), record), [])
        record["check_mode"] = "other"
        self.assertEqual(w.triggered(case, raw, record), [])

    def test_mask_only_tactic_text(self):
        a = "prefix OLD timeout 3 finite_words"
        self.assertEqual(w.shape(a, "OLD"), w.shape(a.replace("OLD", "NEW"), "NEW"))
        self.assertNotEqual(w.shape(a, "OLD"), w.shape("x" + a, "OLD"))
        with self.assertRaises(ValueError):
            w.shape(a + " OLD", "OLD")


class AuditTests(unittest.TestCase):
    def setUp(self):
        h = w.checksum
        key = ["suite", "task", "input", "inline"]
        source = dict(suite=key[0], task=key[1], input=key[2])
        self.panel = dict(repeat={}, inputs=[dict(source, main_sha256=h("c"),
                                                   entry_sha256=h("e"), bind_sha256=h("b"))])
        self.credits = dict(previous_open=[dict(source, arm=key[3], kind="return", index=1,
            roots="r", original_goal_sha256=h("g"), before_identity=h("i"))])
        rows = [dict(index=1, identity=h("i"), roots=["r"], triggers=["r"], open=True),
                dict(index=2, identity=h("j"), roots=["s"], triggers=[], open=False)]
        self.group = dict(key=key, group=["exact", "return"], rows=rows, goal=h("g"),
                          manifest=h("m"), main=h("c"), entry=h("e"), bind=h("b"))
        inventory = w.digest([((*key, 1), "return", ["r"], h("g"), h("i"))])
        self.plan = dict(archive={}, limit_ms=w.LIMIT, inventory=inventory, groups=[self.group],
                         counts=dict(raw_unknown=3, submitted=1, unsubmitted=2))
        self.trials = []
        for t in w.ORDER:
            answers = [dict(roots=[r], proof=h(t), compiler=h("cc"), assumptions=[]) for r in "rs"]
            if t == "before":
                answers[0] = dict(open="batch_open_root")
            self.trials.append(dict(program=h(t), goal=h("g"), manifest=h("m"), support={},
                common=h("p"), compiler=h("cc"), answers=answers, seconds=0.1,
                tactic=w.BEFORE if t == "before" else h(w.word.TACTICS)))

    def audit(self):
        with patch.object(w, "read", return_value=self.panel):
            return w.summary(dict(schema=w.SCHEMA, plan=self.plan, trials=[self.trials]), self.credits)

    def test_siblings_do_not_inflate_target_count(self):
        counts = self.audit()
        self.assertEqual((counts["targets"], counts["other"]), (1, 1))
        self.assertEqual([r["verified"] for r in counts["runs"]], [0, 1, 1, 0])
        self.assertEqual([r["other_verified"] for r in counts["runs"]], [1] * 4)

    def test_changed_inputs_or_receipts(self):
        for row, field in [(self.plan, "limit_ms"), (self.group, "entry"),
                           (self.credits["previous_open"][0], "before_identity"),
                           (self.trials[1]["answers"][0], "roots"),
                           *((self.trials[1], k) for k in ("support", "common", "compiler", "goal"))]:
            with self.subTest(field=field), patch.dict(row, {field: "changed"}):
                with self.assertRaises(ValueError):
                    self.audit()
        self.trials.pop()
        with self.assertRaises(ValueError):
            self.audit()
