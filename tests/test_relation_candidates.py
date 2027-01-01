"""Synthetic tests for the pure projection adapter and positional join."""

import itertools
import json
import unittest
from hashlib import sha256

from spectest.relation_candidates import (
    Unsupported,
    candidates,
    joined_columns,
    plans,
    render,
)
from tools.benchmark import closed_projection as audit

_SOURCE = r"""
/*@ Extern Coq (pairs : list Z -> list (list Z) -> list Z -> list (list Z) -> Prop)
               (count : list (list Z) -> Z)
               (ordered_by : list (list Z) -> Prop)
               (tracks : list (list Z) -> list (list Z) -> Prop)
               (region : Z -> list Z -> Assertion)
*/
void transform(int n, int p)
/*@ With tags data keys vals
    Require guard == 5 &&
      count(vals) == n && pairs(tags, data, keys, vals) &&
      region(p, keys)
    Ensure exists after output,
      ordered_by(output) && tracks(vals,output) &&
      pairs(tags, data, after, output) && region(p, after)
*/;
"""


def error(xs):
    spine = "nil{Z}"
    for k in reversed(xs):
        spine = f"cons{{Z}}({k}, {spine})"
    return {
        "Main Error Message": "fatal error: Cannot execute function transform for spec default",
        "additional_info": [
            (
                f"Function call argument bindings:\n  argument 1: n <- {len(xs)}\n"
                "  argument 2: p <- symbolic_base\n"
            ),
            (
                "Callee precondition after substituting actual arguments:\n"
                f"EX tags data vals \nPROP[ pairs(tags, data, {spine}, vals) ]\nLOCAL[]\nSEP[]\n"
            ),
        ],
    }


def proposed(tags, data, xs):
    return list(candidates(_SOURCE, {"tags": tags, "data": data}, error(xs)))


class CandidateTests(unittest.TestCase):
    def test_filter_nonconsecutive_and_reorder_whole_indices(self):
        out = proposed([70, 4, 51], [[8], [7], [9, 9]], [51, 70])
        self.assertEqual(
            [r["exists"] for r in out],
            [
                {"after": (51, 70), "output": ((9, 9), (8,))},
                {"after": (70, 51), "output": ((8,), (9, 9))},
            ],
        )
        self.assertEqual(
            [s.split()[0] for s in out[0]["post"]], ["(ordered_by", "(tracks", "(pairs"]
        )
        self.assertEqual(
            out[0]["unprojected"]["require"], ["guard == 5", "region(p, keys)"]
        )
        self.assertIn("(2)%Z", out[0]["pre"][0])

    def test_duplicate_key_proposes_every_payload_at_the_same_position(self):
        out = proposed([11, 42, 11], [[8], [7], [6]], [11])
        self.assertEqual([r["with"]["vals"] for r in out], [((8,),), ((6,),)])

    def test_preserve_multiplicity_without_duplicate_candidates(self):
        out = proposed([3, 4], [[9], [9]], [3, 4, 3])
        self.assertEqual(len(out), 3)
        for row in out:
            self.assertCountEqual(row["exists"]["after"], [3, 4, 3])
            self.assertEqual(row["exists"]["output"], ((9,), (9,), (9,)))

    def test_no_candidate_from_nonmatching_or_misaligned_columns(self):
        self.assertEqual(proposed([1, 2], [[0]], [1]), [])
        self.assertEqual(proposed([1, 2], [[0], [1]], [3]), [])
        self.assertEqual(
            list(
                joined_columns(
                    [("first", (20, 30)), ("second", (7, 8))],
                    ["first", "second"],
                    {0: (20,), 1: (8,)},
                )
            ),
            [],
        )

    def test_empty_selection_retains_types(self):
        out = proposed([], [], [])
        self.assertEqual(len(out), 1)
        self.assertIn("(@nil (list Z))", out[0]["post"][-1])
        self.assertEqual(out[0]["order"], ())

    def test_core_ignores_identifier_and_element_names(self):
        refs = [(10, ("aa", "bb", "cc")), (20, (17, 13, 11))]
        got = list(joined_columns(refs, [20, 10], {1: ("cc", "aa")}))
        self.assertEqual(got[0][0], ((11, 17), ("cc", "aa")))
        self.assertEqual(got[1][1], ((17, 11), ("aa", "cc")))

    def test_budget_succeeds_without_factorial_duplicate_walk(self):
        common = [("a", (5,)), ("b", (7,))]
        out = list(joined_columns(common, ["a", "b"], {0: (5,) * 32}, max_attempts=40))
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0][2], tuple(range(32)))
        self.assertEqual(list(joined_columns(common, ["a", "b"], {0: (5,) * 33})), [])

    def test_result_cap_and_failed_search_are_independent(self):
        refs = [(1, tuple(range(7))), (2, tuple(range(7)))]
        run = lambda **kw: list(
            joined_columns(refs, [1, 2], {0: tuple(range(7))}, **kw)
        )
        self.assertEqual(len(run(max_candidates=3)), 3)
        self.assertEqual(run(max_attempts=5), [])
        self.assertEqual(run(max_candidates=0), [])
        # Many conflicting source assignments can fail before the first yield.
        refs = [(1, (x,)) for x in range(10)]
        self.assertEqual(
            list(joined_columns(refs, [1, 1], {0: (9,)}, max_attempts=16)), []
        )

    def test_renamed_anchors_and_same_name_preference(self):
        renamed = {"external_values": [[5], [7]], "external_coordinates": [40, 45]}
        expected = proposed([40, 45], [[5], [7]], [45])
        self.assertEqual(list(candidates(_SOURCE, renamed, error([45]))), expected)
        two = renamed | {"data": [[8], [11]]}
        proposals = list(candidates(_SOURCE, two, error([45])))
        self.assertEqual([r["with"]["vals"] for r in proposals], [((11,),), ((7,),)])

    def test_noninjective_assignments_cannot_supply_missing_or_aliased_slots(self):
        self.assertEqual(
            list(joined_columns([(1, (9,)), (2, (8,))], [1, 1], {0: (9,)})), []
        )
        self.assertEqual(list(joined_columns([(1, (9,))], [1], {1: (9,)})), [])
        self.assertEqual(list(joined_columns([(1, (9,))], [1], {})), [])
        bad = _SOURCE.replace(
            "pairs(tags, data, after, output)", "pairs(tags, data, after, after)"
        )
        self.assertEqual(
            list(candidates(bad, {"tags": [9], "data": [[7]]}, error([9]))), []
        )

    def test_shadowed_binders_rejected(self):
        bad = _SOURCE.replace("exists after output", "exists tags after output")
        with self.assertRaises(Unsupported):
            list(candidates(bad, {"tags": [9], "data": [[7]]}, error([9])))

    def test_qualified_name_is_not_evidence_of_spatial_type(self):
        extra = _SOURCE.replace("tracks(vals,output)", "Other::view(output)")
        bindings = {"tags": [9], "data": [[7]]}
        with self.assertRaises(Unsupported):
            list(candidates(extra, bindings, error([9])))
        typed = "/*@ Extern Coq (Other::view: list (list Z) -> Assertion) */\n" + extra
        (row,) = candidates(typed, bindings, error([9]))
        self.assertIn("Other::view(output)", row["unprojected"]["ensure"])

    def test_projection_render_replays_exact_values_and_changes_on_a_bad_witness(self):
        c = proposed([11, 33], [[1], [3]], [33])[0]
        eq = render(_SOURCE, error([33]), c["with"], c["exists"])
        self.assertEqual(eq, {"pre": c["pre"], "post": c["post"]})
        altered = render(
            _SOURCE, error([33]), c["with"], c["exists"] | {"output": [[1]]}
        )
        self.assertEqual(eq["pre"], altered["pre"])
        self.assertNotEqual(eq["post"], altered["post"])

    def test_permutations_preserve_all_projected_columns(self):
        rows = proposed([2, 3, 8], [[4], [5], [6]], [3, 2, 8])
        self.assertEqual(
            {r["order"] for r in rows}, set(itertools.permutations(range(3)))
        )
        for row in rows:
            after = row["exists"]
            self.assertEqual(
                sorted(zip(after["after"], after["output"])),
                [(2, (4,)), (3, (5,)), (8, (6,))],
            )


class ProjectionReceipts(unittest.TestCase):
    def setUp(self):
        # The public reason can differ from the original executor fault.
        self.inputs = {
            ("s", "f", "x"): {
                "entry": "C",
                "after_inline": "UNKNOWN",
                "after_modular": "UNKNOWN",
                "after_inline_fault": "unresolved_call_permission",
                "after_modular_fault": "unresolved_read_permission",
                "main_sha256": "m",
                "entry_sha256": "e",
                "source_sha256": "s",
            }
        }
        self.report = {
            "schema": "tespec-column-projection/v1",
            "jobs": 1,
            "fallback_jobs": 0,
            "status": {"NO_PROPOSAL": 1},
            "calls": [
                {
                    "task": "s/f",
                    "id": "x",
                    "arm": "inline",
                    "result": "UNKNOWN",
                    "main_sha256": "m",
                    "entry_sha256": "e",
                    "source_sha256": "s",
                    "binary_sha256": "b",
                    "status": "NO_PROPOSAL",
                }
            ],
        }

    def check_report(self):
        data = json.loads(json.dumps(self.report, sort_keys=True))
        return audit.verify_projection(data, self.inputs, "b")

    def test_inventory_is_independent_of_summary_and_unknown_count(self):
        self.assertEqual(self.check_report()["attempted_arms"], 1)
        self.report["calls"][0]["arm"] = "modular"
        with self.assertRaises(Unsupported):
            self.check_report()
        self.report.update(calls=[], status={})
        with self.assertRaises(Unsupported):
            self.check_report()

    def test_rederive_all_candidate_and_refutation_scripts(self):
        def hashed(s):
            return sha256(s.encode()).hexdigest()

        args = {"tags": [2, 5], "data": [[1], [8]]}
        err = error([5, 2])
        (plan,) = plans(_SOURCE, err)
        rows = list(candidates(_SOURCE, args, err))
        probes = dict(audit.refutations(plan, rows[1]))
        row = self.report["calls"][0]
        row.update(
            status="CLOSED_PROJECTION",
            projection=plan.snapshot(),
            bindings=list(args.items()),
            attempt_space=2,
            selected=1,
            candidate=rows[1],
            context_sha256="a" * 64,
            conjunction_sha256=hashed(
                audit.program(audit.claim(rows[1]), "closed_pairs")
            ),
            selection_sha256=hashed(
                audit.program(audit.alternatives(rows), "select_closed")
            ),
            controls={
                "status": "REFUTED",
                "mutations": list(probes),
                "script_sha256": hashed(audit.control_script(probes)),
            },
        )
        self.report["status"] = {row["status"]: 1}
        self.assertEqual(self.check_report()["refuted_variants"], len(probes))
        row["controls"]["mutations"].append("extra")
        with self.assertRaises(Unsupported):
            self.check_report()
        row["controls"]["mutations"].pop()
        row["candidate"]["exists"]["after"] = (99, 99)
        with self.assertRaises(Unsupported):
            self.check_report()


class ColumnBindings(unittest.TestCase):
    def setUp(self):
        from types import SimpleNamespace

        self.source = (
            _SOURCE.replace("With tags", "With (anchor : Z) tags")
            .replace("region(p, keys)", "domain(anchor, tags) * region(p, keys)")
            .replace("region(p, after)", "domain(anchor, tags) * region(p, after)")
        )
        self.source += """
/*@ Extern Coq (domain : Z -> list Z -> Assertion) */
int client(int base, int other)
/*@ With src vals
    Require domain(base, src)
    Ensure domain(base, src) */
{ return 0; }
"""
        self.case = SimpleNamespace(
            arguments={"base": 1234},
            spec=None,
            values={"src": [10, 20], "vals": [[9], [3, -1]]},
        )

    def test_modular_binds_only_incoming_slots_without_an_exit_permutation(self):
        from unittest.mock import patch

        from spectest.effect_columns import hints

        with patch("spectest.relation_candidates._orders", side_effect=AssertionError):
            columns = hints(
                None, self.source, "client", self.case, error([20, 10]), 0, inline=False
            )
        self.assertEqual(
            columns,
            {
                "I:anchor": "1234",
                "I:tags": "[10,20]",
                "I:data": "[[9],[3,-1]]",
                "I:keys": "[20,10]",
                "I:vals": "[[3,-1],[9]]",
            },
        )

    def test_inline_keeps_input_and_output_scopes_distinct(self):
        from spectest.effect_columns import hints

        columns = hints(
            None, self.source, "client", self.case, error([20]), 0, inline=True
        )
        self.assertEqual(columns["O:output"], "[[3,-1]]")
        self.assertEqual(columns["O:after"], "[20]")
        self.assertEqual(columns["I:anchor"], "1234")

    def test_disagreeing_resources_do_not_select_the_first_anchor(self):
        from spectest.effect_columns import hints

        self.case.arguments["other"] = 5678
        source = self.source.replace(
            "Require domain(base, src)",
            "Require domain(base, src) * domain(other, src)",
        )
        with self.assertRaisesRegex(Unsupported, "ambiguous_anchor"):
            hints(None, source, "client", self.case, error([20]), 0, inline=False)
