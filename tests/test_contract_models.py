"""Independent equation retrieval and typed observation transfer."""

import tempfile
import unittest
from hashlib import sha256
from pathlib import Path

from spectest.contract_models import models

HEADER = """Require Import Coq.ZArith.ZArith.
Require Import Coq.Lists.List.
Import ListNotations.
Local Open Scope Z_scope.
"""


def argument(name, kind="basic"):
    return {"name": name, "symbol": name, "layout": {"kind": kind}, "type": "Z"}


def contract(args, result="int32", spatial=""):
    return {
        "args": args,
        "with": [],
        "return_type": result,
        "require": [{"exists": [], "text": f"PROP[]\nLOCAL[]\nSEP[{spatial}]\n"}],
    }


def vector(items, result="int32"):
    c = contract(
        [argument("count"), argument("p", "pointer")],
        result,
        "ShortArray.full (p, count, logical)",
    )
    c["with"].append({"name": "xs", "symbol": "logical"})
    cells = b"".join(x.to_bytes(2, "big", signed=True) for x in items)
    w = {
        "args": {"p": 64, "count": len(items)},
        "values": {"xs": items},
        "initial_bytes": [[64 + i, x] for i, x in enumerate(cells)],
    }
    return c, w


class MathematicalExpectations(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.lib = self.root / "SeparationLogic"
        self.lib.mkdir()

    def provide(self, text, file="Algebra.v"):
        path = self.lib / file
        path.write_text(HEADER + text)
        return path

    def check(self, name, c, w):
        # A C source path, Ensure and implementation observations are absent.
        return list(models({"function": name, "qcp": {"qcip_root": self.root}}, c, w))

    def test_renamed_parameters_and_transitive_closure(self):
        path = self.provide("""Definition inner (v: Z) := v * v.
Definition twice (s: Z) := inner s + inner s.
Definition margin (a b : Z) : Z := twice a - b.
""")
        c = contract([argument("x"), argument("y")])
        w = {"args": {"x": 3, "y": 4}, "initial_bytes": []}
        [r] = self.check("measureMargin", c, w)
        self.assertEqual(r["observed"], {"return": 14})
        self.assertEqual(r["basis"], "conditional")
        self.assertEqual(r["sha256"], sha256(path.read_bytes()).hexdigest())
        self.assertEqual(r["source"], "SeparationLogic/Algebra.v")
        self.assertEqual(r["line"], 7)
        self.assertEqual(r["dependencies"], ["inner", "margin", "twice"])
        self.assertEqual(
            r["dependency_graph"],
            {"margin": ["twice"], "twice": ["inner"], "inner": []},
        )
        c["ensure"] = [{"text": "unreadable"}]
        w["return_value"] = 42
        self.assertEqual(self.check("measureMargin", c, w), [r])
        self.assertEqual(self.check("different", c, w), [])
        path.write_text(HEADER + "Definition margin (a b : Z) : Z := a.")
        self.assertEqual(self.check("measureMargin", c, w), [])

    def test_recurrence_on_observed_inputs(self):
        self.provide("""Fixpoint list_balance (vs : list Z) : Z :=
          match vs with | [] => 1 | h :: t => h - list_balance t end.
        """)
        for items in ([], [5, -2], [3, 2, 1], list(range(100))):
            expected = 1
            for item in reversed(items):
                expected = item - expected
            [r] = self.check("range_balance", *vector(items))
            self.assertEqual(r["observed"], {"return": expected})

    def test_conditional_byte_projection(self):
        self.provide("""Fixpoint reflect (xs : list Z) : list Z :=
          match xs with
          | [] => []
          | h :: t => if Z_le_gt_dec h 0 then h :: reflect t
                      else (0 - h) :: reflect t
          end.
        """)
        [r] = self.check("reflect", *vector([3, -2], "void"))
        self.assertEqual(
            r["observed"], {"bytes": [[64, 255], [65, 253], [66, 255], [67, 254]]}
        )
        self.assertEqual(self.check("reflect", *vector([3, -2])), [])
        self.assertEqual(self.check("reflect", *vector([], "void")), [])

    def test_logical_vector_must_agree_with_the_entire_storage(self):
        self.provide("Definition cost (l : list Z) : Z := 9.")
        c, w = vector([1])
        self.assertEqual(len(self.check("cost", c, w)), 1)
        for bad in (
            [],
            [[64, 0], [65, 0]],
            [[64, 0], [65, 1], [66, 0]],
            [[64, 0], [65, 1], [65, 1]],
        ):
            self.assertEqual(self.check("cost", c, w | {"initial_bytes": bad}), [])
        self.assertEqual(self.check("cost", c, w | {"args": {"p": 64, "count": 4}}), [])
        c["args"].append(argument("extra"))
        self.assertEqual(
            self.check("cost", c, w | {"args": w["args"] | {"extra": 3}}), []
        )

    def test_proof_text_unknown_dependencies_and_external_names(self):
        decl = "Definition meter (x: Z) : Z := x + 1."
        self.provide(decl, "math_proof_manual.v")
        self.provide("(* " + decl + " *)", "Comment.v")
        self.provide("Lemma trivial : True. Proof. " + decl + " Abort.", "Local.v")
        self.provide(
            "Parameter external : Z -> Z. Definition meter (x: Z) : Z := if Z.leb x 3 then 0 else external x."
        )
        self.provide("Axiom Z_le_gt_dec : Z -> Z -> bool. " + decl, "Shadow.v")
        self.provide("Definition meter (x: Z) : Z := 9999999999.", "Overflow.v")
        self.assertEqual(
            self.check(
                "meter",
                contract([argument("x")]),
                {"args": {"x": 1}, "initial_bytes": []},
            ),
            [],
        )

    def test_duplicate_providers_do_not_multiply_votes(self):
        for n in range(3):
            self.provide("Definition cube (x: Z) : Z := x * x * x.", f"Lib{n}.v")
        [r] = self.check(
            "cube", contract([argument("x")]), {"args": {"x": -2}, "initial_bytes": []}
        )
        self.assertEqual(r["observed"], {"return": -8})
