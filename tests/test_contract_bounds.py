"""Cross-check finite byte graphs against Auto's array semantics."""

import unittest

import z3

from spectest.contract_footprint import compile_state, snapshot_bytes
from spectest.heap_encoding import Unsupported, encode


def layout(bits):
    return {
        "architecture_bits": bits,
        "byte_order": "big",
        "memory_rules": f"naive_C_Rules{bits}",
    }


def cell(address, typ, value=None):
    return {"kind": "cell", "address": address, "type": typ, "value": value}


def branch(*atoms, pure=(), exists=()):
    return {"spatial": list(atoms), "pure": list(pure), "exists": list(exists)}


def reference(profile, item):
    return encode({"layout": profile, "mode": "exact", "pre": [item], "post": []})


def observation(arrays, snapshot):
    """A None cell in a snapshot asserts lack of initialization.

    In a spatial formula that cell would instead permit either status.
    """
    if snapshot is None:
        return z3.BoolVal(True)
    owned = z3.K(z3.IntSort(), False)
    facts = []
    for address, byte in snapshot.items():
        owned = z3.Store(owned, address, True)
        facts.append(arrays.initialized[address] == (byte != -1))
        if byte != -1:
            facts.append(arrays.memory[address] == byte)
    return z3.And(arrays.owned == owned, *facts)


def read(arrays, p):
    return z3.If(
        arrays.owned[p],
        z3.If(arrays.initialized[p], arrays.memory[p], -1),
        -2,
    )


def reconstruct(arrays, graph):
    """Extend a graph to a full array model, filling unreadable bytes with 0."""
    owned = z3.K(z3.IntSort(), False)
    initialized = z3.K(z3.IntSort(), False)
    memory = z3.K(z3.IntSort(), 0)
    for address, byte in zip(graph.addresses, graph.values, strict=True):
        owned = z3.Store(owned, address, True)
        initialized = z3.Store(initialized, address, byte >= 0)
        memory = z3.Store(memory, address, z3.If(byte >= 0, byte, 0))
    return [
        (arrays.owned, owned),
        (arrays.initialized, initialized),
        (arrays.memory, memory),
    ]


class FootprintDifferentialTests(unittest.TestCase):
    def solve(self, query, expected):
        solver = z3.Solver()
        solver.set(timeout=3000)
        solver.add(query)
        actual = solver.check()
        if actual != expected:
            detail = solver.model() if actual == z3.sat else solver.reason_unknown()
            self.fail(f"expected {expected}, got {actual}: {detail}")

    def compare(self, bits, item, expected, snapshot=None, *, symbolic=False):
        profile = layout(bits)
        arrays = reference(profile, item)
        full = z3.And(arrays.pre, observation(arrays, snapshot))
        finite, graph = compile_state(
            profile, item, snapshot, set(arrays.variables), "test"
        )
        self.solve(full, expected)
        self.solve(finite, expected)
        if not symbolic:
            return

        # Search both directions over all inputs, locals and probe addresses.
        # Named logical witnesses are shared. Each permission witness takes
        # the byte actually visible at its address in the array model.
        count = len(item["exists"])
        locals_ = [
            (arrays.witnesses["pre0::" + name], value)
            for name, value in zip(item["exists"], graph.witnesses[:count], strict=True)
        ]
        full = z3.substitute(full, *locals_)
        free_bytes = set(graph.witnesses[count:])
        project = [
            (v, read(arrays, a))
            for a, v in zip(graph.addresses, graph.values, strict=True)
            if v in free_bytes
        ]
        probe = z3.Int("arbitrary_probe")
        same_read = graph.observe(probe) == read(arrays, probe)
        self.solve(
            z3.And(full, z3.Not(z3.substitute(z3.And(finite, same_read), *project))),
            z3.unsat,
        )
        self.solve(
            z3.And(
                finite,
                z3.Not(
                    z3.substitute(z3.And(full, same_read), *reconstruct(arrays, graph))
                ),
            ),
            z3.unsat,
        )

    def test_symbolic_projection_and_reconstruction(self):
        cases = [
            branch(),
            branch(cell("p", "ptr", "v")),
            branch(
                cell("p", "i16", "x"),
                cell("q", "u8"),
                exists=["q", "x"],
                pure=["q > p", "x == v + 1"],
            ),
            branch(cell("p", "i64", -7), cell("q", "i32", 42)),
            branch(
                {
                    "kind": "array",
                    "type": "i16",
                    "address": "p",
                    "start": -1,
                    "length": 3,
                    "values": [None, "x", -1],
                }
            ),
        ]
        for bits in (32, 64):
            for item in cases:
                with self.subTest(bits=bits, item=item):
                    self.compare(bits, item, z3.sat, symbolic=True)

    def test_symbolic_exact_observation(self):
        item = branch(cell("p", "i16", "v"), cell("q", "u8"))
        for snapshot, expected in [
            ({4: 254, 5: 127, 6: -1}, z3.sat),
            ({4: 254, 5: 127, 6: 0}, z3.sat),
            ({4: -1, 5: -1, 6: -1}, z3.unsat),
            ({4: 1, 6: 2, 8: 3}, z3.unsat),
            ({4: 1, 5: 2}, z3.unsat),
            ({4: 1, 5: 2, 6: 3, 7: 4}, z3.unsat),
        ]:
            with self.subTest(snapshot=snapshot):
                self.compare(32, item, expected, snapshot, symbolic=True)

    def test_separation_alignment_and_ranges(self):
        for bits in (32, 64):
            limit = 2**bits
            for atoms, expected in [
                ([cell(4, "i128", -1), cell(20, "u32", 7)], z3.sat),
                ([cell(4, "i128"), cell(16, "i32")], z3.unsat),
                ([cell(4, "i64"), cell(10, "i16")], z3.unsat),
                ([cell(4, "i64"), cell(11, "bool")], z3.unsat),
                ([cell(4, "ptr")], z3.sat if bits == 32 else z3.unsat),
                ([cell(limit - bits // 8, "ptr", limit - 1)], z3.sat),
                ([cell(limit - 4, "i64")], z3.unsat),
                ([cell(0, "ptr", limit)], z3.unsat),
                ([cell(-1, "u8", 0)], z3.unsat),
                ([cell(2, "bool", 2)], z3.unsat),
                ([cell(2, "i16", 32768)], z3.unsat),
            ]:
                with self.subTest(bits=bits, atoms=atoms):
                    self.compare(bits, branch(*atoms), expected)

    def test_big_endian_observations_allow_regrouping(self):
        for bits in (32, 64):
            width = bits // 8
            pointer = 2**bits - 2
            snapshot = snapshot_bytes(
                [cell(4, "i16", -257), cell(8, "ptr", pointer)], bits
            )
            expected = {4: 0xFE, 5: 0xFF}
            expected.update(enumerate(pointer.to_bytes(width, "big"), 8))
            self.assertEqual(snapshot, expected)
            item = branch(
                *(cell(a, "u8", v) for a, v in reversed(list(expected.items())))
            )
            self.compare(bits, item, z3.sat, snapshot)
            self.compare(bits, item, z3.unsat, snapshot | {4: 0xFF})

    def test_permission_and_exact_empty_are_distinct(self):
        item = branch(cell(0, "i16"))
        for observed in (None, {0: -1, 1: -1}, {0: 0, 1: -1}, {0: 1, 1: 255}):
            self.compare(64, item, z3.sat, observed)
        self.compare(64, item, z3.unsat, {})
        self.compare(64, branch(), z3.sat, {})
        self.compare(64, branch(cell(0, "i16", 0)), z3.unsat, {0: -1, 1: -1})

    def test_unsupported_profiles_and_byte_limit_fail_closed(self):
        for profile, item, reason in [
            (
                layout(32) | {"byte_order": "little"},
                branch(),
                "unsupported_memory_profile",
            ),
            (
                layout(64) | {"memory_rules": "naive_C_Rules"},
                branch(),
                "unsupported_memory_profile",
            ),
            (
                layout(32),
                branch({"kind": "array", "address": 0, "type": "u16", "length": 257}),
                "byte_budget",
            ),
        ]:
            with self.subTest(profile=profile, item=item):
                with self.assertRaisesRegex(Unsupported, reason):
                    reference(profile, item)
                with self.assertRaisesRegex(Unsupported, reason):
                    compile_state(profile, item, None, set(), "state")
