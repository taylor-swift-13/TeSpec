"""Return observations are properties of the entire witness set."""

import hashlib
import os
import socket
import tempfile
import unittest
from pathlib import Path

from spectest.core import _extern_logic_signatures
from spectest.effect_queries import GroundQueries, channel, prepare


def observe(body, args="?", params="(r : Z)"):
    queries = GroundQueries({"R": f"Definition R {params} : Prop := {body}"})
    return queries.answer(f"N:R({args})")


def dependency(root, name, text, field):
    path = root / name
    data = text.encode()
    path.write_bytes(data)
    return {field: str(path), "sha256": hashlib.sha256(data).hexdigest()}


class NullObservations(unittest.TestCase):
    def test_projection_uses_all_results(self):
        for body, expected in (
            ("r = 0", b"0"),
            ("0 = r", b"0"),
            (r"r = -1 \/ 3 = r", b"1"),
            (r"r <> 0 /\ r <> 1", b"1"),
            (r"r <> 0 \/ r <> 1", b"?"),
            (r"(r = 0 \/ r = 2) /\ r <> 2", b"0"),
            (r"(r = 0 \/ r = 2) /\ r <> 0", b"1"),
            (r"~ (r <> 0)", b"0"),
            (r"r = 0 \/ r = 2", b"?"),
            (r"r = 1 /\ r = 2", b"?"),
            (r"r = 0 /\ r <> 0", b"?"),
            ("True", b"?"),
            ("False", b"?"),
        ):
            with self.subTest(body=body):
                self.assertEqual(observe(body), expected)

    def test_symbolic_endpoints_and_nested_quantifiers(self):
        body = (
            r"exists i : Z, n + 2 >= i > n /\ "
            r"(forall j, n < j <= i -> j = i) /\ r = i"
        )
        for n, expected in ((-1, b"0"), (0, b"1"), (-2, b"1")):
            self.assertEqual(observe(body, f"{n},?", "(n r : Z)"), expected)
        self.assertEqual(observe(r"exists i, 2 <= i < 2 /\ r = 1"), b"?")
        self.assertEqual(observe(r"(forall i, 1 <= i < 0 -> False) /\ r = 0"), b"0")
        self.assertEqual(observe(r"forall i, 0 <= i < 3 -> r <> i"), b"1")

    def test_opaque_unbounded_and_over_budget_queries_stay_open(self):
        for body in (
            "r < 0",
            "r = opaque 5",
            r"exists i, 0 <= i /\ r = 0",
            r"exists i, 0 <= i < 1 /\ r = 0 \/ r = 1",
            r"exists i, 0 <= i < 129 /\ r = 1",
            r"exists r, 0 <= r < 2 /\ r = 0",
            r"forall i, 0 <= i < r -> r = 0",
            r"exists i, 0 < i > 5 /\ r = 1",
        ):
            with self.subTest(body=body):
                self.assertEqual(observe(body), b"?")

    def test_wire_protocol_preserves_ground_queries(self):
        queries = GroundQueries({"D": "Definition D (x y : Z) : Prop := x = y"})
        with channel(queries) as fd, socket.socket(fileno=os.dup(fd)) as client:
            client.settimeout(2)
            for key, bit in (
                ("P:D(4,4)", b"1"),
                ("P:D(0,7)", b"0"),
                ("N:D(?,4)", b"1"),
                ("N:D(0,?)", b"0"),
                ("N:D(?,?)", b"?"),
                ("P:D(?,4)", b"?"),
                ("N:D(4,4)", b"?"),
                ("N:D([?],4)", b"?"),
                ("N:D(?,?,2)", b"?"),
                ("N:D(1,?)", b"1"),
            ):
                client.sendall(key.encode() + b"\n")
                self.assertEqual(client.recv(1), bit, key)

    def test_imported_bounds_and_preprocessed_contract(self):
        source = "/*@ Extern Coq (pick: list Z -> Z -> Z -> Prop) */"
        signatures = _extern_logic_signatures(source)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            runtime = dependency(
                root,
                "Width.v",
                "Definition width (xs : list Z) : Z := Zlength xs.",
                "source",
            )
            rel = dependency(
                root,
                "Relation.v",
                (
                    r"Definition pick (xs : list Z) (r a : Z) : Prop := "
                    r"(exists i, 0 <= i < width xs /\ Znth i xs 0 > 0 /\ a + i = r) \/ "
                    r"((forall j, 0 <= j < width xs -> Znth j xs 0 <= 0) /\ r = 0)."
                ),
                "staged",
            )
            manifest = {"coq_dependencies": [rel], "runtime_dependencies": [runtime]}
            queries = prepare(manifest, source, "caller", signatures)
            self.assertEqual(queries.answer("N:pick([0,4,1],?,3)"), b"1")
            self.assertEqual(queries.answer("N:pick([0,4,1],?,-1)"), b"?")
            self.assertEqual(queries.answer("N:pick([0,-1],?,5)"), b"0")
            self.assertEqual(queries.answer("N:pick([],?,5)"), b"0")
            Path(runtime["source"]).write_text("Definition width (xs : list Z) := 0.")
            fresh = prepare(manifest, source, "caller", signatures)
            self.assertEqual(fresh.answer("N:pick([1],?,5)"), b"?")
