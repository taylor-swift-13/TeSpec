import unittest

from spectest.contract_probes import frontier, generate
from spectest.errors import JobError


class ObservationFamilies(unittest.TestCase):
    def setUp(self):
        self.contract = {
            "require": [{"text": "a4 <= 12"}],
            "ensure": [{"text": "ans == 9"}],
        }
        self.family = {
            "args": {"p": 64, "delta": 1},
            "length": {"name": "width", "range": [1, 400]},
            "vectors": {"data": {"range": [0, 5], "base": "p"}},
            "score": {"range": [3, 25], "sums": {"data": 1}, "args": {"delta": 1}},
            "predicate": "result == $score",
            "snapshot": True,
        }

    def test_thresholds_and_neighbors_use_no_postcondition(self):
        items = list(frontier(self.family, self.contract))
        self.assertEqual(
            [item["predicate"] for item in items],
            [f"result == {i}" for i in (11, 12, 13)],
        )
        for row, vec in zip(items, [[5, 5], [5, 5, 1], [5, 5, 2]], strict=True):
            bind = row["bind"]
            self.assertEqual(bind["values"]["data"], vec)
            self.assertEqual(bind["args"]["width"], len(vec))
            self.assertEqual(
                [cell["address"] for cell in bind["memory"]],
                list(range(64, 64 + 4 * len(vec), 4)),
            )
            self.assertEqual([cell["value"] for cell in bind["memory"]], vec)

    def test_join_vectors_and_limit(self):
        family = self.family
        family["vectors"]["discount"] = {"range": [0, 1], "base": "p"}
        family["score"]["sums"]["discount"] = -1
        family["limit"] = 2
        family.pop("snapshot")
        spec = {"id": "signed", "frontier": family}
        items = list(generate(spec, self.contract))
        self.assertEqual(
            [b["law"] for b in items],
            [{"entry": True}, {"all": "result == 11"}, {"some": "result == 11"}],
        )
        self.assertEqual(items[0]["values"], {"data": [5, 5], "discount": [0, 0]})
        family["limit"] = 1
        with self.assertRaisesRegex(JobError, "empty"):
            list(generate(spec, self.contract))

    def test_fixed_guard_used_for_each_polarity(self):
        e = {
            "bind": {"args": {"a": 0}},
            "when": "arg.b > 0",
            "predicate": "result == arg.b",
        }
        queries = list(generate({"id": "guard", "examples": [e]}, self.contract))
        self.assertEqual(len(queries), 3)
        self.assertEqual(len({b["id"] for b in queries}), 3)
        self.assertTrue(all(b["law"]["when"] == e["when"] for b in queries))
