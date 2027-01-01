"""The second run measures repeatability and never overwrites a primary call."""
from copy import deepcopy
from unittest import TestCase

from tools.benchmark import paired_repeat as repeat


def result(status):
    return dict(inline=status, modular=status, paired=status, reason=status,
                inline_reason=status, modular_reason=status, same_entry=True,
                complete=1, outcome_sha256="0" * 64, inline_kernel_vcs=1, modular_kernel_vcs=2)


def pair(i, first, second, task="t"):
    return dict(suite="fe", task=task, input=i, primary=result(first), repeat=result(second))


class RepeatStudy(TestCase):
    def test_decisions_remain_separate_on_disagreements_and_invalid_inputs(self):
        rows = [pair("a", "PASS", "PASS", "done"), pair("b", "FAIL", "FAIL", "done"),
                pair("c", "PASS", "FAIL", "different"), pair("d", "UNKNOWN", "PASS"),
                pair("e", "FAIL", "UNKNOWN"), pair("f", "INVALID", "INVALID")]
        rows[-1]["repeat"].update(complete=0, outcome_sha256="")
        rows[2]["repeat"]["outcome_sha256"] = "1" * 64
        before = deepcopy(rows)
        summary = repeat.group(rows)
        self.assertEqual(summary["paired"]["agreement"], dict(
            same=2, conflict=1, repeat_only=1, primary_only=1, neither=1,
        ))
        self.assertEqual(summary["common_exits"], {"same": 4, "different": 1})
        self.assertEqual(summary["stable_tasks"], 1)
        for run in repeat.RUNS:
            self.assertEqual(summary[run]["fully_decided_tasks"], 2)
            self.assertEqual(summary[run]["decided"], 4)
            self.assertEqual(summary[run]["kernel_vcs"], 18)
        self.assertEqual(rows, before)

    def test_toggling_order_interchanges_losses_and_gains_without_splicing(self):
        rows = [pair("a", "UNKNOWN", "PASS"), pair("b", "PASS", "UNKNOWN"),
                pair("c", "UNKNOWN", "FAIL")]
        rows[0]["primary"]["inline"] = "PASS"
        summary = repeat.group(rows)
        self.assertEqual(summary["paired"]["agreement"], {"primary_only": 1, "repeat_only": 2})
        self.assertEqual(summary["inline"]["agreement"]["same"], 1)
        self.assertEqual(summary["primary"]["fully_decided_tasks"], 0)
        self.assertEqual(summary["repeat"]["fully_decided_tasks"], 0)
        for r in rows:
            r["primary"], r["repeat"] = r["repeat"], r["primary"]
        other = repeat.group(rows)
        self.assertEqual(summary["primary"], other["repeat"])
        self.assertEqual(other["paired"]["agreement"], {"primary_only": 2, "repeat_only": 1})

    def test_changed_entry_settings_or_workload_not_a_repeat(self):
        policies = {a: dict(execution_strategy=a, backend="auto", call_vc=True, invariant_vc=True,
                            assertion_vc=a == "modular") for a in repeat.ARMS}
        fixed = dict(binary_sha256="binary", jobs_sha256="settings", policies=policies)
        k = ("fe", "t", "i")
        facts = dict(suite="fe", task="t", input="i", entry="C", entry_sha256="heap",
                     inline_layout_sha256="abi", modular_layout_sha256="abi")
        left = fixed, {}, {k: (facts, result("PASS"))}, {}
        right = deepcopy(left)
        right[2][k][1].update(result("UNKNOWN"))
        row, = repeat.compare(left, right, {k})["inputs"]
        self.assertEqual((row["primary"]["paired"], row["repeat"]["paired"]), ("PASS", "UNKNOWN"))
        for field in ("binary_sha256", "jobs_sha256"):
            alt = deepcopy(right)
            alt[0][field] = "different"
            with self.assertRaises(ValueError):
                repeat.compare(left, alt, {k})
        right[2][k][0]["entry_sha256"] = "other"
        with self.assertRaises(ValueError):
            repeat.compare(left, right, {k})
        right[2].clear()
        with self.assertRaises(ValueError):
            repeat.compare(left, right, {k})

    def test_duplicate_archive_rejected_before_reading_public_data(self):
        evidence = {label: dict(manifest_sha256="same") for label in repeat.RUNS}
        with self.assertRaisesRegex(ValueError, "same archive"):
            repeat.audit(evidence, None, None)

    def test_first_stops_and_launches_are_fixed_before_replay(self):
        rows = [pair("a", "UNKNOWN", "PASS"), pair("b", "UNKNOWN", "UNKNOWN"),
                pair("c", "PASS", "UNKNOWN")]
        peer = []
        for r, cn in zip(rows, ("link_failed", "signal", "PASS"), strict=True):
            r.update(main_sha256=r["input"], entry_sha256="heap")
            peer.append(dict(task="t", id=r["input"], latest_paired=r["primary"]["paired"],
                             cn=cn, same_code="True", main_sha256=r["input"], entry_sha256="heap"))
        rows[0]["primary"].update(inline="PASS", modular_reason="proof")
        rows[1]["primary"].update(inline_reason="proof", modular_reason="proof")
        summary = repeat.breakdown(rows, peer)
        self.assertEqual(summary["first_open_by_stage"], {"proof": {"PASS": 1, "UNKNOWN": 1}})
        self.assertEqual(summary["matching_c"]["repeat"]["decided"], 1)
        launches = summary["matching_c_native_launched"]
        self.assertEqual((launches["calls"], launches["repeat"]["decided"]), (2, 0))
        with self.assertRaises(ValueError):
            repeat.breakdown(rows, peer[:1])
        later = deepcopy(rows)
        later[0]["primary"] = later[0]["repeat"]
        with self.assertRaises(ValueError):
            repeat.breakdown(later, peer)
        revised = repeat.breakdown(later, peer, published=rows)
        self.assertEqual(revised["first_open_by_stage"], {"proof": {"UNKNOWN": 1}})
        self.assertEqual(revised["matching_c"]["primary"]["decided"], 2)
        later[0]["entry_sha256"] = "other"
        with self.assertRaises(ValueError):
            repeat.breakdown(later, peer, published=rows)
        peer[0]["entry_sha256"] = "changed"
        with self.assertRaises(ValueError):
            repeat.breakdown(rows, peer)
