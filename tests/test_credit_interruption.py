"""Small synthetic receipts for the interruption experiment. No C or Rocq run."""
from copy import deepcopy
from hashlib import sha256
from unittest import TestCase
from unittest.mock import patch

from spectest import auto_decide
from spectest.proof_credits import ProofCredits
from tools.benchmark import credit_interruption as ci


def point(name, first, mode):
    interrupted = first and mode != "baseline"
    paid = interrupted and mode == "on"
    ok = not interrupted or paid
    tag = ci.digest(name)
    decision = dict(index=0, kind="return", roots=["root"], goal=tag, identity=tag,
                    query=tag, manifest=tag, certificate="KERNEL_CHECKED" if ok else "NOT_CHECKED",
                    proof=tag if ok else None, status="PASS" if ok else "UNKNOWN",
                    stop="timeout" if interrupted else None, retry=ci.LIMIT if paid else 0)
    return dict(id=name, paired=decision["status"], arms={a: decision.copy() for a in ci.ARMS},
                **{k: tag for k in ci.INPUT})


def sample(mode):
    points = [point("a", True, mode), point("b", False, mode)]
    trace, events = [], []
    credits = 0
    for p in points:
        credits += 19000
        events.append(dict(id=p["id"], phase="entry", groups=1, saved_ms=19000,
                           cost_ms=1000, balance_ms=credits))
    for i, p in enumerate(points):
        saved = 19000 if i else 0
        credits += saved
        events.append(dict(id=p["id"], phase="positive", groups=1, saved_ms=saved,
                           cost_ms=1000 if i else 2, balance_ms=credits))
        trace.append(dict(id=p["id"], requested=ci.LIMIT, limit=ci.LIMIT if i else ci.CUT,
                          query=ci.digest(p["id"])))
    if mode == "on":
        credits -= 1000
        events.append(dict(id="a", phase="retry", groups=1, per_group_ms=ci.LIMIT,
                           cost_ms=1000, balance_ms=credits))
        trace.append(dict(id="a", requested=ci.LIMIT, limit=ci.LIMIT, query=ci.digest("a")))
    account = dict(limit_ms=ci.LIMIT, events=events, balance_ms=credits)
    return dict(points=points, accounts={a: deepcopy(account) for a in ci.ARMS},
                trace={a: deepcopy(trace) for a in ci.ARMS}, costs=dict(cpu=5.0, wall=4.0))


def fixture():
    baseline = [point("a", True, "baseline"), point("b", False, "baseline")]
    values = dict(paired="PASS", inline_kernel_vcs=1, modular_kernel_vcs=1)
    panel = dict(inputs=[dict(suite="fe", task=str(t), input=p["id"], external=True,
                              driver="main", primary=values.copy(), repeat=values.copy(),
                              **{k: p[k] for k in ci.INPUT}) for t in range(29) for p in baseline])
    jobs = ci.selection(panel)
    return panel, dict(schema=ci.SCHEMA, source="primary", reference=ci.digest(panel),
                       before={k: deepcopy(baseline) for k in jobs},
                       runs=[dict(**s, **sample(s["mode"])) for s in ci.schedule(jobs)])


class InterruptionTests(TestCase):
    def test_whole_jobs_selected_by_frozen_task_hash(self):
        panel, _ = fixture()
        expected = sorted(map(str, range(29)), key=lambda s: sha256(s.encode()).digest())[:3]
        self.assertEqual(list(ci.selection(panel)), expected)
        for edit in (dict(external=False), dict(repeat={"paired": "UNKNOWN"}),
                     dict(primary=dict(paired="PASS", inline_kernel_vcs=1, modular_kernel_vcs=2))):
            rows = deepcopy(panel["inputs"])
            rows[0].update(edit)
            self.assertNotIn(rows[0]["task"], ci.eligible(rows))
        self.assertFalse(ci.eligible(panel["inputs"][:1]))
        with self.assertRaises(ValueError):
            ci.eligible(panel["inputs"] * 2)

    def test_intervention_changes_only_first_limit_per_arm(self):
        # Even a first proof that returns before its deadline is never overwritten.
        proofs = [object()]
        original = ProofCredits.reserve
        with patch.object(auto_decide, "prove_original_batch", return_value=proofs) as solve:
            with ci.intervene("off") as trace:
                for name in ("a", "b"):
                    for arm in reversed(ci.ARMS):
                        result = auto_decide.prove_original_batch(
                            dict(id=name, execution_strategy=arm), [dict(k=name)], ci.LIMIT)
                        self.assertIs(result, proofs)
                account = ProofCredits(ci.LIMIT)
                account.balance_ms = ci.LIMIT
                with account.reserve("a", 1) as limit:
                    self.assertEqual(limit, 0)
                self.assertEqual(account.balance_ms, ci.LIMIT)
            self.assertEqual([c.args[2] for c in solve.call_args_list], [1, 1, 20000, 20000])
            self.assertEqual(trace["inline"], trace["modular"])
        self.assertIs(ProofCredits.reserve, original)

    def test_all_siblings_and_paid_costs_in_both_orders(self):
        panel, data = fixture()
        totals = ci.summarize(data, panel)
        for mode in ("off", "on"):
            self.assertEqual(totals[mode]["jobs"], 6)
            self.assertEqual(totals[mode]["calls"], 12)
            self.assertEqual(totals[mode]["siblings_pass"], 6)
            self.assertEqual(totals[mode]["wall"], 24.0)
            self.assertEqual(totals[mode]["cpu"], 30.0)
        self.assertEqual(totals["off"]["target_pass"], 0)
        self.assertEqual(totals["on"]["target_pass"], 6)
        self.assertEqual(totals["on"]["retries"], 12)

    def test_reject_changed_observation_or_missing_proof(self):
        panel, data = fixture()
        for field in ci.INPUT:
            changed = deepcopy(data)
            changed["runs"][1]["points"][0][field] = "0" * 64
            with self.assertRaises(ValueError):
                ci.summarize(changed, panel)
        for edit in (dict(roots=["other"]), dict(index=1), dict(identity="a" * 64),
                     dict(certificate="NOT_CHECKED"), dict(stop=None), dict(retry=0),
                     dict(manifest=""), dict(proof=None)):
            changed = deepcopy(data)
            changed["runs"][1]["points"][0]["arms"]["modular"].update(edit)
            with self.assertRaises(ValueError, msg=str(edit)):
                ci.summarize(changed, panel)

    def test_reject_counterbalance_and_ledger_errors(self):
        panel, data = fixture()
        for change in (
            lambda r: r[0].update(mode="on"),
            lambda r: r.pop(),
            lambda r: r[2]["points"].pop(),
            lambda r: r[0]["trace"]["inline"][0].update(limit=20000),
            lambda r: r[1]["trace"]["inline"][-1].update(query=ci.digest("b")),
            lambda r: r[1]["accounts"]["modular"]["events"][-1].update(per_group_ms=25000),
            lambda r: r[1]["accounts"]["inline"]["events"][2].update(saved_ms=19999),
            lambda r: r[1]["accounts"]["inline"].update(balance_ms=-1),
            lambda r: r[0]["costs"].update(cpu=float("nan")),
        ):
            trial = deepcopy(data)
            change(trial["runs"])
            with self.assertRaises(ValueError):
                ci.summarize(trial, panel)
