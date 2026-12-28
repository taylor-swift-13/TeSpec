"""Source-linked squares, finite support and compressed image witnesses."""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from spectest.contract_abstract_image import _constructor, _simulation, derive, refute
from spectest.contract_terms import Terms
from spectest.core import bundled_qcip_root
from tests.test_contract_library import layout
from tests.test_contract_synthesis import INT, arm


class ImageTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        profile = layout() | {"byte_order": "big", "memory_rules": "naive_C_Rules"}
        record = profile["aggregates"][0]
        numeral, link = record["fields"]
        fields = [
            dict(numeral if i < 2 else link, id=2 + i, name=key, offset=4 * i)
            for i, key in enumerate(("key", "value", "left", "right"))
        ]
        record.update(name="tree", size=16, fields=fields)
        self.rules = Terms(
            profile,
            ["SimpleC.EE.QCP_demos_LLM.bst_lib"],
            self.root / "fresh.c",
            SimpleNamespace(qcip_root=bundled_qcip_root(), include_dirs=[self.root]),
            {},
        )
        self.decl = {
            "args": [
                {"symbol": k, "type": "Z", "layout": INT} for k in ("coord", "label")
            ]
            + [
                {
                    "symbol": "where",
                    "type": "Z",
                    "layout": {"kind": "pointer", "target": link["type"]},
                }
            ],
            "with": [{"type": "mapping", "symbol": "ghost"}],
            "type_parameters": [],
            "return_type": "void",
            "result": None,
            "require": [
                arm("", "store(where,older,PTR); Bst.store_map(older,ghost)", older="Z")
            ],
        }

    def change(self, term="map_insert(coord,label,ghost)", test=""):
        arm1 = arm(
            test, "store(where,newer,PTR); Bst.store_map(newer," + term + ")", newer="Z"
        )
        return dict(self.decl, ensure=[arm1])

    def test_commuting_square_has_one_common_witness(self):
        d = self.change("map_delete(label,ghost)")
        receipt = derive(d, self.rules)
        self.assertTrue(receipt["uniform"])
        self.assertEqual(len(receipt["lemmas"]), 2)
        self.assertEqual(receipt, json.loads(json.dumps(receipt)))
        self.assertIsNone(refute(d, self.rules))
        self.assertIsNone(
            derive(self.change("map_delete(label,ghost)", "0 == 1"), self.rules)
        )
        self.assertIsNone(derive(self.change(), self.rules))

    def test_fresh_coordinate_requires_an_extra_block(self):
        data = refute(self.change(), self.rules)
        x = data["input"]
        self.assertEqual(x["count"], (2**32 - 8) // 16)
        self.assertEqual(x["args"]["coord"], x["count"])
        self.assertEqual(x["values"]["ghost"]["keys"], [0, x["count"]])
        self.assertEqual(data["image"]["support"]["local"], 1)
        self.assertLessEqual(x["initial_bytes"], x["capacity_bytes"])
        self.assertLess(x["capacity_bytes"], x["exit_bytes_at_least"])
        self.assertEqual(data, json.loads(json.dumps(data)))

    def test_exclusion_requires_a_valid_model_and_all_branches(self):
        c = self.change()
        c["ensure"].append(arm())
        self.assertIsNone(refute(c, self.rules))
        self.decl["require"][0] = arm(
            "coord == 0",
            "store(where,older,PTR); Bst.store_map(older,ghost)",
            older="Z",
        )
        self.assertIsNone(refute(self.change(), self.rules))
        self.assertIsNone(
            refute(self.change("map_insert(label,coord,ghost)", "0 == 1"), self.rules)
        )

    def test_inconsistent_transformers_do_not_compose(self):
        guard = "Valid #0 -> Valid (transform #1 #0)"
        image = "Valid #0 -> Rel #0 #1 -> Rel (transform #2 #0) (abstract #2 #1)"

        def check(lhs, rhs):
            return _simulation(
                {lhs: "left", rhs: "right"}, "Valid", "Rel", "abstract", 1
            )

        self.assertEqual(check(guard, image), ("transform", ["left", "right"]))
        for wrong in ["another", "transform #1", "transform "]:
            with self.assertRaises(ValueError):
                check(guard, image.replace("transform", wrong))
        with self.assertRaises(ValueError):
            check(guard, image + " -> More #0")

    def test_cover_needs_all_child_choices_and_labels(self):
        lib = SimpleNamespace(
            aliases={"index": "Z", "slot": "Z"},
            types={"T": {"Pack": ["T", "T", "T", "Z", "Z"]}},
        )
        shape = {
            "sort": "T",
            "constructor": "Pack",
            "links": {"0": "a", "1": "b", "2": "c"},
        }

        def validate(body):
            _constructor(
                {
                    "Seal": [
                        "Module Seal <: Carrier P",
                        "Definition Pack x a b c := Pack " + body,
                    ],
                    "P": ["Module P", "Definition t := (index * slot)%type"],
                },
                shape,
                "Seal",
                lib,
            )

        validate("b c a (snd x) (fst x)")
        for bad in ("b c a (fst x) (fst x)", "a b b (snd x) (fst x)"):
            with self.assertRaises(ValueError):
                validate(bad)
