"""Ghost values come only from a unique projection of requires and input data."""

import unittest

from tools.benchmark.formaleval_bind import project
from tools.benchmark.formaleval_ghost import add_ghosts, infer

DECL = "int query ( int * xs )"
SHAPE = (
    "take M = each(integer i; 0 <= i && i <= k) { RW<int>(array_shift<int>(xs, i)) };"
)


def solve(xs, pre, names="integer k", post="true"):
    plan = project({"qcp": {"signature": DECL}}, {"args": {"xs": xs}})
    return infer(
        f"/*@ requires cn_ghost {names}; {pre} ensures {post}; @*/", DECL, plan
    )


class GhostTests(unittest.TestCase):
    def test_literal_and_linear_offset(self):
        spec = "0<=k; " + SHAPE + " M[k]==13; 0<=j && j+1<k; M[j+1]==7;"
        result = solve([2, 4, 7, 13, 18], spec, names="integer k, integer j")
        self.assertEqual(result["ghosts"], {"k": 3, "j": 1})
        self.assertEqual(
            add_ghosts("query(buf);", result["ghosts"]), "query(buf /*@ 3, 1 @*/);"
        )

    def test_duplicated_sentinel_is_not_a_binding(self):
        pre = "0<=k; " + SHAPE + " M[k]==0;"
        for post in ("true", "k==2", "false"):
            self.assertEqual(
                solve([0, 5, 0], pre, post=post)["reason"], "nonunique_projection"
            )
        self.assertEqual(solve([10, 5, 1], pre)["reason"], "inconsistent_projection")

    def test_missing_lower_bound_leaves_off_domain_values_open(self):
        self.assertEqual(
            solve([4, 0], SHAPE + " M[k]==0;")["reason"], "nonunique_projection"
        )

    def test_refuse_disjunction_or_other_index(self):
        p = "0<=k; " + SHAPE
        for suffix in (" M[k]==7 || k==0;", " M[k+1]==7;", " M[k]==7 ? true : false;"):
            self.assertEqual(
                solve([3, 7], p + suffix)["reason"], "nonunique_projection"
            )

    def test_signed_and_map_ghosts_are_not_guessed(self):
        self.assertEqual(solve([2], "k==-1;")["reason"], "unsupported_literal")
        self.assertEqual(
            solve([2], "true;", names="map<integer,integer> m")["reason"],
            "non_integer_ghost",
        )

    def test_unmentioned_input_suffix(self):
        self.assertEqual(
            solve([3, 7, 4], "0<=k; " + SHAPE + " M[k]==7;")["ghosts"], {"k": 1}
        )


if __name__ == "__main__":
    unittest.main()
