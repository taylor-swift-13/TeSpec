import unittest
from copy import deepcopy
from unittest.mock import patch

from tools.benchmark import packet_replay as replay


def subject(name="call"):
    goals = [dict(kind="partial_solve", roots=f"root_{i} side_{i}", index=i)
             for i in range(3)]
    prefix = [dict(id="donor", phase="positive", groups=3, balance_ms=45000, cost_ms=15003,
                   saved_ms=45000)] + [
        dict(id=uid, phase="positive", groups=1, balance_ms=45000, cost_ms=20001, saved_ms=0)
        for uid in ("a", "b")]
    return dict(key=["fe", "sample", name, "inline"], goals=goals,
                balance_ms=45000, limit_ms=20001, prefix=prefix)


class PacketReplay(unittest.TestCase):
    def test_rewind_restores_a_checked_sibling_and_drops_old_spending(self):
        item = subject("b")
        item["goals"] = [dict(index=2, goal="G", kind="return", roots="last")]
        ledger = dict(events=item["prefix"] + [
            dict(id="a", phase="retry", balance_ms=35000),
            dict(id="b", phase="retry", balance_ms=15000, per_group_ms=20001, groups=1)])
        query = replay.path_record({}, dict(kind="return", proof_roots=["first"], status="UNKNOWN"))
        receipt = dict(index=1, query=query, first="timeout", batch=["first", "last"],
                       decision="a" * 64, program="b" * 64, budget_ms=20001)
        ctx = dict(manifest="M", recovered=[receipt])
        anchors = {2: dict(manifest_sha256="M", context_sha256="C", goal_sha256="G",
                           roots=[dict(name="last")])}
        for change in [dict(index=2), dict(budget_ms=10000), dict(batch=["first", "other"])]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                replay.rewind(deepcopy(item), dict(ctx, recovered=[dict(receipt, **change)]), anchors, ledger)
        replay.rewind(item, ctx, anchors, ledger)
        self.assertEqual([g["index"] for g in item["goals"]], [1, 2])
        self.assertEqual(item["goals"][0]["identity"], replay.digest(["C", query]))
        self.assertEqual(item["price"], [1, 2])
        self.assertEqual(item["balance_ms"], 45000)
        self.assertTrue(all(e["phase"] == "positive" for e in item["prefix"]))

    def test_each_kind_keeps_its_own_deadline(self):
        item = subject()
        item["goals"].append(dict(kind="return", roots="exit", index=4))
        whole = replay.partition(item, "whole", 100000)
        split = replay.partition(item, "split", 100000)
        self.assertEqual([p["positions"] for p in whole], [[0, 1, 2], [3]])
        self.assertEqual([p["positions"] for p in split], [[0], [1, 2], [3]])
        self.assertEqual([p["ms"] for p in split], [10001, 10000, 20001])

    def test_all_treatments_use_same_full_scope_and_current_final_tactics(self):
        item = subject()
        queue = replay.Residuals(dict(id="call"), item["limit_ms"])
        prior = dict(status="UNKNOWN", original_decision=dict(proof=dict(reason="timeout")))
        for g in item["goals"]:
            vc = dict(kind=g["kind"], proof_roots=g["roots"].split())
            queue.defer(replay.path_record(None, vc), deepcopy(prior))
        queue.defer(replay.path_record(None, dict(kind="return", proof_roots=["done"])),
                    dict(status="VALID"))
        scope = [r for r, _ in queue.pending]
        starts = []

        def fail(case, records, limit, *, declarations, diagnostics):
            self.assertTrue(replay.ad._last_attempt.get())
            self.assertEqual(declarations, scope)
            starts.extend(records)
            for d in diagnostics:
                d["reason"] = "timeout"
            return [None] * len(records)

        with patch.object(replay.ad, "prove_original_batch", fail):
            for mode in ("whole", "split", "funded"):
                starts.clear()
                plan = replay.partition(item, mode, item["balance_ms"])
                result = replay.attempt((queue, {}), mode, plan, item["balance_ms"])
                self.assertEqual(starts, scope[:-1])
                self.assertEqual(result["receipts"], [{"stop": "timeout"}] * 3)

    def test_funding_and_receipts_are_not_pooled(self):
        subjects = [subject("a"), subject("b")]
        ctx = dict.fromkeys(("executor", "prelude", "manifest", "scope", "dependencies"), "0" * 64)
        inputs = subjects, [dict(ctx, key=s["key"], recovered=[]) for s in subjects], dict(once=False, funded=True)
        with patch.object(replay.multiprocessing, "get_context") as spawn:
            pool = spawn.return_value.Pool.return_value.__enter__.return_value

            def simulate(fn, params):
                return dict(elapsed_ms=10000, charged_ms=10000 if params[1] == "funded" else 0,
                            receipts=[dict(stop="timeout") for _ in range(3)])

            pool.apply.side_effect = simulate
            rows, totals = replay.trials(*inputs, jobs=[None, None])
        self.assertEqual(spawn.call_count, 12)
        self.assertEqual([len(r["packets"]) for r in rows if r["mode"] == "funded"], [2, 1, 2, 1])
        self.assertEqual(replay.trials(*inputs, archived=rows)[1], totals)
        with self.assertRaisesRegex(ValueError, "duplicate"):
            replay.trials([subjects[0]] * 2, *inputs[1:], archived=rows)
        for bad in [rows[1:], rows + [rows[0]], rows[::-1]]:
            with self.assertRaises(ValueError):
                replay.trials(*inputs, archived=bad)
        rows[0]["receipts"][0] = dict(program="0" * 64, compiler="0" * 64, audit="0" * 64)
        with self.assertRaisesRegex(ValueError, "trial binding"):
            replay.trials(*inputs, archived=rows)
        stamp = {k: rows[0][k] for k in ("order", "arm", "mode", "packets")}
        value = {k: rows[0][k] for k in ("elapsed_ms", "charged_ms", "receipts")}
        rows[0]["binding"] = replay.digest([subjects[0], inputs[1][0], stamp, value])
        with self.assertRaisesRegex(ValueError, "unbound result"):
            replay.trials(*inputs, archived=rows)
