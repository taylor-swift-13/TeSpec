"""Count demand in a single consequent, binding names within their disjunct."""
import unittest
from spectest.heap_encoding import Unsupported
from tools.benchmark.proof_demand import spatial_demand


class ProofDemandTests(unittest.TestCase):
    def test_local_and_pure_mentions_do_not_count(self):
        self.assertFalse(spatial_demand("EX p\nPROP[p == 0] LOCAL[Temp x p] SEP[R(p2)]"))
        self.assertTrue(spatial_demand("EX a b\nPROP[] LOCAL[] SEP[R(x, f(b))]"))

    def test_occurrence_cannot_use_a_different_alternatives_binder(self):
        goal = "EX p\nPROP[] LOCAL[] SEP[]\nPROP[] LOCAL[] SEP[S(p)]"
        self.assertFalse(spatial_demand(goal))
        self.assertTrue(spatial_demand(goal + "\nEX q\nPROP[] LOCAL[] SEP[R(q)]"))

    def test_unparsed_fragment_cannot_be_counted(self):
        with self.assertRaises(Unsupported):
            spatial_demand("EX p\nPROP[] LOCAL[] SEP[R(p)] unexpected")
