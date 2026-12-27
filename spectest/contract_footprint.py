"""Finite graph of the observable bytes of one exact assertion branch.

Separation makes its keys distinct. Every graph has a model in the heap
encoding, unique up to bytes that cannot be read. Consequently we can
substitute away the ownership, initialization and contents arrays.
"""

from typing import NamedTuple

import z3

from .errors import JobError
from .heap_encoding import (
    CONSTANTS,
    Expressions,
    Unsupported,
    boolean,
    byte_at,
    integer,
    memory_profile,
    type_info,
    typed_cell,
    visit_cells,
)

ABSENT = -2
UNINITIALIZED = -1
MAX_BYTES = 512


def snapshot_bytes(cells, bits):
    """A typed logical observation uses the same address domain as a model."""
    result = {}
    for atom in cells:
        ty = type_info(atom["type"], bits)
        size = ty.size
        p, v = atom["address"], atom["value"]
        if (
            type(p) is not int
            or p < 0
            or p % ty.alignment
            or p + size > 2**bits
            or (v is not None and (type(v) is not int or not ty.lower <= v <= ty.upper))
        ):
            raise JobError("invalid logical address or cell value")
        for i in range(size):
            if p + i in result:
                raise JobError("overlapping memory observation")
            result[p + i] = (
                UNINITIALIZED if v is None else (v >> (8 * (size - i - 1))) & 255
            )
    return result


class Footprint(NamedTuple):
    addresses: list
    values: list
    witnesses: list

    def observe(self, address):
        value = z3.IntVal(ABSENT)
        for a, v in zip(self.addresses, self.values, strict=True):
            value = z3.If(a == address, v, value)
        return value

    def renamed(self, copy):
        return Footprint(*(list(map(copy, xs)) for xs in self))

    def read(self, model):
        def number(x):
            return model.eval(x, model_completion=True).as_long()

        result = []
        for a, v in zip(self.addresses, self.values, strict=True):
            value = number(v)
            result.append([number(a), None if value == UNINITIALIZED else value])
        return sorted(result)

    def match(self, observed):
        # With separation, equal cardinality and inclusion imply equality.
        if len(self.addresses) != len(observed):
            return z3.BoolVal(False)
        # Two dense blocks of equal size can match only at equal bases.
        if len(observed) >= 8:
            first = min(observed)
            base = self.addresses[0]
            if max(observed) == first + len(observed) - 1 and all(
                z3.eq(a, z3.simplify(base + i)) for i, a in enumerate(self.addresses)
            ):
                return z3.And(
                    base == first,
                    *(v == observed[first + i] for i, v in enumerate(self.values)),
                )
        lookup = None
        terms = []
        for a, v in zip(self.addresses, self.values, strict=True):
            if z3.is_int_value(a):
                terms.append(v == observed.get(a.as_long(), ABSENT))
            else:
                if lookup is None:
                    lookup = z3.K(z3.IntSort(), z3.IntVal(ABSENT))
                    for k, value in observed.items():
                        lookup = z3.Store(lookup, k, value)
                terms.append(v == lookup[a])
        return z3.And(terms)


def compile_state(layout, branch, observation, allowed, tag, *, resolve=None):
    bits = memory_profile(layout)
    expr = Expressions()
    names = branch["exists"]
    bound = {n: z3.Int(tag + "::local::" + n) for n in names}
    if len(bound) != len(names) or any(
        not n.isidentifier() or n in CONSTANTS or n.startswith("__fsm_") for n in names
    ):
        raise Unsupported("invalid_existential_binders")
    conditions = [boolean(expr.parse(p, bound)) for p in branch["pure"]]
    heap = Footprint([], [], list(bound.values()))

    def parse(text):
        return integer(expr.parse(text, bound))

    # All cells are aligned to a common power-of-two unit. Comparing the
    # unit starts is equivalent to comparing every byte for separation.
    unit = 4

    def cell(address, typ, value):
        nonlocal unit
        p, t, v = typed_cell(
            address, typ, value, bits, parse, heap.addresses, MAX_BYTES, conditions
        )
        unit = min(unit, t.alignment)
        for offset in range(t.size):
            heap.addresses.append(z3.simplify(p + offset))
            if v is None:
                # Permission admits both initialized and uninitialized storage.
                byte = z3.Int(f"{tag}::byte::{len(heap.values)}")
                heap.witnesses.append(byte)
                conditions.extend([byte >= UNINITIALIZED, byte < 256])
            else:
                byte = z3.simplify(byte_at(v, t.size, offset))
            heap.values.append(byte)

    visit_cells(branch["spatial"], bits, parse, heap.addresses, MAX_BYTES, cell)
    unknown = expr.variables.keys() - allowed
    for symbol in sorted(unknown):
        value = resolve(symbol) if resolve is not None else None
        if value is None:
            raise Unsupported("unbound_symbol:" + ",".join(sorted(unknown)))
        conditions.append(expr.variables[symbol] == value)
    starts = heap.addresses[::unit]
    if len(starts) > 1:
        conditions.append(z3.Distinct(*starts))
    if observation is not None:
        conditions.append(z3.simplify(heap.match(observation), blast_select_store=True))
    return z3.simplify(z3.And(conditions)), heap
