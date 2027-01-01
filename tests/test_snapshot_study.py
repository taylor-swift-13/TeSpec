import unittest

from tools.benchmark import snapshot_study as s


class SnapshotStudy(unittest.TestCase):
    def setUp(self):
        self.old = dict(proposals_sha256="c" * 64, binary_sha256="a" * 64, sac_revision="1" * 40, smt_revision="2" * 40)
        self.new = dict(self.old, proposals_sha256="d" * 64, binary_sha256="b" * 64, sac_revision="3" * 40)

    def pair(self, **changes):
        return s.check_pair([self.old, dict(self.new, **changes)], self.old["binary_sha256"])

    def test_two_clean_distinct_builds_one_solver(self):
        self.assertEqual(self.pair(), ("a" * 64, "b" * 64))
        for change in (dict(binary_sha256="a" * 64), dict(sac_revision="1" * 40),
                       dict(smt_revision="4" * 40), dict(extra="file"), dict(sac_revision="1")):
            with self.assertRaises(ValueError):
                self.pair(**change)

    def test_different_binary_requires_exact_pair_and_matching_controls(self):
        def sample(b, runtime):
            policy = {m: dict(backend="auto", execution_strategy=m, call_vc=True,
                              invariant_vc=True, assertion_vc=m == "modular") for m in s.pair.ARMS}
            return dict(policies=policy, binary_sha256=b, runtime_sha256=runtime), {}, {}, {}

        a, b = self.pair()
        params = sample(a, "runtime"), sample(b, "runtime"), set()
        with self.assertRaises(ValueError):
            s.pair.compare(*params)
        with self.assertRaises(ValueError):
            s.pair.compare(*params, executor_pair=(b, a))
        with self.assertRaises(ValueError):
            s.pair.compare(params[0], sample(b, "other"), set(), executor_pair=(a, b))
        self.assertEqual(s.pair.compare(*params, executor_pair=(a, b))["fixed"], params[1][0])
