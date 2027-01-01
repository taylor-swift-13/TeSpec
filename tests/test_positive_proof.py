"""Pair synchronization around the solver-free phase of residual checking."""

import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import patch

from spectest.auto_route import _positive_proof, _solver_lock
from spectest.resource_relation import Residuals


def pending():
    queue = Residuals({}, 20_000)
    queue.defer({"vc": {"proof_roots": ["p"]}}, {"status": "UNKNOWN"})
    return queue


class PositiveProofTests(unittest.TestCase):
    def test_only_positive_batches_run_concurrently(self):
        proofs = Barrier(2, timeout=4)
        refutations = []

        def prove(*args):
            proofs.wait()
            return [None]

        def refute(*args, **kwargs):
            self.assertTrue(_solver_lock.locked())
            refutations.append(1)

        def arm():
            with _solver_lock:
                pending().discharge(proving=_positive_proof)

        with (
            patch("spectest.resource_relation._prove_with_slack", prove),
            patch("spectest.auto_decide_negative.refute_original_decide", refute),
            ThreadPoolExecutor(max_workers=2) as pool,
        ):
            runs = [pool.submit(arm) for _ in range(2)]
            for run in runs:
                run.result(timeout=6)
        self.assertEqual(len(refutations), 2)
        self.assertFalse(_solver_lock.locked())

    def test_exception_reacquires_lock(self):
        with (
            patch("spectest.resource_relation._prove_with_slack", side_effect=OSError),
            _solver_lock,
        ):
            with self.assertRaises(OSError):
                pending().discharge(proving=_positive_proof)
            self.assertTrue(_solver_lock.locked())

    def test_two_arms_can_wait_on_the_same_compilation(self):
        from time import monotonic

        from spectest.paired_entry import Admissions, Original, current

        pair = Admissions()
        ready = Barrier(2, timeout=5)
        key = Original(("root",), ())
        builds = []
        observations = []

        def prove(*args):
            ready.wait()
            group, name = current(key)

            def compile_once():
                builds.append(name)
                return "checked"

            observed = group.prove(name, key, monotonic() + 5, compile_once)
            observations.append(observed)
            return [None]

        def arm(name):
            with _solver_lock, pair.arm(name):
                pending().discharge(proving=_positive_proof)

        with (
            patch("spectest.resource_relation._prove_with_slack", prove),
            patch("spectest.auto_decide_negative.refute_original_decide", return_value=None),
            ThreadPoolExecutor(max_workers=2) as pool,
        ):
            runs = [pool.submit(arm, name) for name in ("inline", "modular")]
            for run in runs:
                run.result(timeout=7)
        self.assertEqual(len(builds), 1)
        self.assertEqual(observations, [("checked", builds[0])] * 2)
        self.assertFalse(_solver_lock.locked())
