"""Bounded C storage and read-back of logical inputs.

Only the original Require can admit a candidate. A physical replay is evidence
of execution, never a replacement contract or a proof of the user's Require.
"""

import ast
import math
import operator
import re
import struct
from dataclasses import dataclass, field

from .core import (
    JobError, _code_positions, _consume_balanced, _list_element_type, _split_top_level,
)

_WIDTH = {"char": 1, "short": 2, "int": 4, "long long": 8}
_FLOAT = {"float": ">f", "double": ">d"}
_STORAGE = {**_WIDTH, "float": 4, "double": 8, "I128": 16, "U128": 16, "long double": 16}
_C_TYPE = {"I128": "_BitInt(128)", "U128": "unsigned _BitInt(128)"}
_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul}

# The concrete sac target gives each aggregate one 64 KiB slot. QCP prints
# an address symbol whose serial is one greater than the C variable id.
_AGGREGATE_SLOTS = range(0x50000000, 0x50000000 + 0x8000 * 0x10000, 0x10000)


def aggregate_address(serial):
    slot = int(serial) - 1
    if 0 <= slot < len(_AGGREGATE_SLOTS):
        return _AGGREGATE_SLOTS[slot]


def global_declarations(source):
    """Simple file-scope objects shared by driver export and entry readback."""
    depth = 0
    for token in re.finditer(
        r"[{}]|^[ \t]*(?:static\s+)?((?:unsigned\s+)?(?:char|short|int|long long)|struct\s+\w+)"
        r"\s+([^\n;(){}]+);",
        _code_positions(source),
        re.MULTILINE,
    ):
        if token[0] in ("{", "}"):
            depth += 1 if token[0] == "{" else -1
        elif not depth:
            prefix, body = token.groups()
            for decl in body.split(","):
                m = re.fullmatch(r"\s*(\**)(\w+)\s*(?:\[\s*([1-9]\d{0,8})\s*\])?\s*", decl)
                if m:
                    ptr, name, n = m.groups()
                    yield " ".join([*prefix.split(), *ptr]), name, int(n) if n else None


def required_array(source, require, params):
    """The one unshadowed, constant extent integer root we can identify."""
    if "::full" not in require:
        return
    decls = list(global_declarations(source))
    roots = {}
    for op, parts in calls(require):
        if not op.endswith("::full") or len(parts) != 3 or parts[0] in params:
            continue
        root, size, _ = parts
        matches = [(t, n) for t, name, n in decls if name == root]
        if len(matches) == 1:
            (ty, count), = matches
            width = _WIDTH.get(ty.removeprefix("unsigned "))
            if width and count and str(count) == size and count * width <= _AGGREGATE_SLOTS.step:
                roots[root] = (root, ty, count, width)
    if len(roots) == 1:
        return next(iter(roots.values()))


class Unrepresentable(ValueError):
    pass


def _fp_cell(t, value):
    """Keep exact machine bits in the heap, including the sign of zero."""
    fmt = _FLOAT[t]
    prefix = f"fp{8 * _STORAGE[t]}:0x"
    try:
        if type(value) in (int, float):
            raw = struct.pack(fmt, value)
            if struct.unpack(fmt, raw)[0] != value:
                raise Unrepresentable("inexact floating cell")
        elif isinstance(value, str) and re.fullmatch(prefix + r"[0-9a-f]+", value):
            raw = bytes.fromhex(value[len(prefix):])
        else:
            raise Unrepresentable("expected a floating cell")
        if math.isfinite(struct.unpack(fmt, raw)[0]):
            return prefix + raw.hex()
    except (OverflowError, struct.error):
        pass
    except ValueError as exc:
        raise Unrepresentable(str(exc)) from exc
    raise Unrepresentable("invalid or non-finite floating cell")


def extent(text, values):
    def evaluate(node):
        if isinstance(node, ast.Name):
            v = values[node.id]
        elif isinstance(node, ast.Constant):
            v = node.value
        elif isinstance(node, ast.BinOp):
            v = _OPS[type(node.op)](evaluate(node.left), evaluate(node.right))
        else:
            raise Unrepresentable("nonintegral extent")
        if type(v) is not int or abs(v) > 2**32:
            raise Unrepresentable("unbounded extent")
        return v

    try:
        return evaluate(ast.parse(text.strip(), mode="eval").body)
    except (SyntaxError, KeyError, RecursionError) as exc:
        raise Unrepresentable("unknown array extent") from exc


def calls(text):
    for match in re.finditer(r"\b([a-zA-Z_]\w*(?:::\w+)*)\s*\(", text):
        try:
            body, _ = _consume_balanced(text, match.end() - 1, "(", ")")
        except JobError:
            continue
        yield match[1], [s.strip() for s in _split_top_level(body, ",")]


def scalar_type(decl):
    if "*" in decl:
        return "void*"
    words = re.findall(
        r"\b(?:unsigned|char|short|int|long|float|double|struct|union)\b", decl
    )
    if (
        words.count("long") == 1
        or not words
        or set(words) & {"struct", "union", "float", "double"}
    ):
        raise Unrepresentable("unsupported scalar")
    ty = (
        "long long"
        if words.count("long") == 2
        else next((k for k in ("char", "short", "int") if k in words), "int")
    )
    return ("unsigned " if "unsigned" in words else "") + ty


@dataclass
class Memory:
    bits: int
    cells: dict = field(default_factory=dict)
    bindings: dict = field(default_factory=dict)
    sources: dict = field(default_factory=dict)
    occupied: set = field(default_factory=set)
    skipped: list = field(default_factory=list)
    unbound: list = field(default_factory=list)
    blocks: dict = field(default_factory=dict)
    lvalues: dict = field(default_factory=dict)
    fixed: bool = False
    # Hints for an inner existential in Require. These do not enter With.
    local_witnesses: tuple = ()
    # Additional logical views are tried only after rejection of the first
    # proposal. Each view refers to the same captured C cells.
    alternate_views: list = field(default_factory=list)
    # Predicted aggregate roots must be authenticated by the same QCP run.
    global_arrays: dict = field(default_factory=dict)

    @classmethod
    def from_binding(cls, bits, cells):
        """An explicit heap is exact, including its negative space and aliases."""
        memory = cls(bits)
        types = set(_STORAGE) | {"unsigned " + t for t in _WIDTH} | {"void*"}
        for cell in cells:
            if (
                not isinstance(cell, dict)
                or cell.keys() - {"lvalue"} != {"address", "type", "value"}
                or not isinstance(cell["type"], str)
                or cell["type"] not in types
            ):
                raise JobError("expected memory cell with address, C type and value")
            try:
                memory.put(cell["address"], cell["type"], cell["value"])
                if "lvalue" in cell:
                    name = cell["lvalue"]
                    if (
                        not isinstance(name, str)
                        or not re.fullmatch(r"[A-Za-z_]\w*\.[A-Za-z_]\w*", name)
                        or name in memory.lvalues.values()
                    ):
                        raise JobError("expected a unique global struct field")
                    memory.lvalues[cell["address"]] = name
            except Unrepresentable as error:
                raise JobError(f"invalid memory binding: {error}") from error
        if len(memory.cells) != len(cells):
            raise JobError("duplicate memory binding")
        memory.fixed = True
        return memory

    def slot(self, address, ctype, default):
        """Allocate a proposed cell or project a typed slot from a fixed heap."""
        if not self.fixed:
            self.put(address, ctype, default)
        elif address not in self.cells or self.cells[address][0] != ctype:
            raise Unrepresentable("missing or mistyped input cell")
        else:
            self.blocks.setdefault(address, address)
        return self.cells[address][1]

    def put(self, address, ctype, value):
        pointer = ctype == "void*"
        width = self.bits // 8 if pointer else _STORAGE[ctype.removeprefix("unsigned ")]
        if value is not None and ctype in _FLOAT:
            value = _fp_cell(ctype, value)
        if value is not None and ctype in ("long double", "I128", "U128"):
            raise Unrepresentable("only uninitialized wide storage can be imported")
        unsigned = pointer or ctype.startswith("unsigned ")
        low = 0 if unsigned else -(1 << (8 * width - 1))
        if (
            type(address) is not int
            or address <= 0
            or address % min(width, self.bits // 8)
            or address + width > 2**self.bits
            or (
                value is not None
                and ctype not in _FLOAT
                and (
                    type(value) is not int
                    or not low <= value < low + (1 << (8 * width))
                )
            )
        ):
            raise Unrepresentable("invalid address or cell value")
        if self.cells.get(address) == (ctype, value):
            return
        slots = range(address, address + width)
        if self.occupied.intersection(slots) or len(self.cells) >= 256:
            raise Unrepresentable("overlapping cells or heap budget")
        self.cells[address] = ctype, value
        self.occupied.update(slots)

    def read(self, address, ctype=None):
        actual, value = self.cells[address]
        if ctype is not None and actual != ctype:
            raise Unrepresentable("mistyped input cell")
        if value is None:
            raise Unrepresentable("read from uninitialized cell")
        if actual in _FLOAT:
            return struct.unpack(_FLOAT[actual], bytes.fromhex(value.split("0x")[1]))[0]
        return value

    def bind(self, name, addresses, value):
        if name in self.bindings and self.bindings[name] != value:
            raise Unrepresentable("inconsistent views")
        self.bindings[name] = value
        self.sources[name] = list(
            dict.fromkeys([*self.sources.get(name, ()), *addresses])
        )

    def project_global_arrays(self, source, require, params, types, missing):
        """Propose a typed fixed array only when its captured footprint is unique."""
        if not self.fixed or not missing or self.bits != 32 or "::full" not in require:
            return
        bases = [a for a in self.cells if a in _AGGREGATE_SLOTS]
        if not bases:
            return
        array = required_array(source, require, params)
        if array is None:
            return
        name, ty, count, width = array
        for op, parts in calls(require):
            if not op.endswith("::full") or len(parts) != 3:
                continue
            root, size, seq = parts
            if (
                seq not in missing or root in params or root in types
                or _list_element_type(types.get(seq) or "") not in ("Z", "int", "nat", "A")
            ):
                continue
            if root != name or str(count) != size or count > len(self.cells):
                continue
            candidates = []
            for base in bases:
                addresses = range(base, base + count * width, width)
                if all(
                    a in self.cells and self.cells[a][0] == ty
                    and self.cells[a][1] is not None and a not in self.lvalues
                    for a in addresses
                ):
                    candidates.append(addresses)
            if len(candidates) == 1:
                addresses, = candidates
                self.bind(seq, addresses, [self.read(a, ty) for a in addresses])
                self.global_arrays[op, root, seq] = addresses

    def verified_global_arrays(self, vc, preconditions, actual):
        """Match the raw Require's address symbols and owned cells, never a caller frame."""
        from hashlib import sha256
        from pathlib import Path
        from .certificates import strip_comments

        if len(preconditions) != 1 or preconditions[0].get("status") != "SAT" or actual is None:
            return False
        path = vc["files"].get("goal")
        if not path:
            return False
        try:
            data = Path(path).read_bytes()
        except OSError:
            return False
        if sha256(data).hexdigest() != vc.get("immutable_sha256", {}).get("goal"):
            return False
        name = re.escape(preconditions[0]["goal"])
        bodies = re.findall(
            rf"^Definition\s+{name}\s*:=\s*(.*?)\.\s*$",
            strip_comments(data.decode()), re.MULTILINE | re.DOTALL,
        )
        if len(bodies) != 1:
            return False
        owned = self._observed(actual)
        for (op, root, seq), addresses in self.global_arrays.items():
            symbol = rf'&\s*\(\s*"{re.escape(root)}_spec_(\d+)"\s*\)'
            atom = (rf"(?<![\w.]){re.escape(op.replace('::', '.'))}\s+\(\s*{symbol}\s*\)"
                    rf"\s+{len(addresses)}\s+{re.escape(seq)}\b")
            serials = set(re.findall(symbol, bodies[0]))
            expected = _AGGREGATE_SLOTS.index(addresses.start) + 1
            if serials != {str(expected)} or not re.search(atom, bodies[0]):
                return False
            if any(owned.get(a) != self.cells[a] for a in addresses):
                return False
        return len(owned) == len(actual)

    def snapshot(self):
        return [
            {
                "address": a,
                "type": t,
                "value": v,
                **({"lvalue": self.lvalues[a]} if a in self.lvalues else {}),
            }
            for a, (t, v) in sorted(self.cells.items())
        ]

    def entry_cells(self):
        """Compact typed candidates for open integer witnesses in Require."""
        if not self.fixed:
            return ""
        rows = []
        for address, (ctype, value) in sorted(self.cells.items()):
            if type(value) is not int:
                continue  # uninitialized, wide and floating-point slots
            kind = "PTR"
            if ctype != "void*":
                base = ctype.removeprefix("unsigned ")
                kind = ("I" if base == ctype else "U") + str(8 * _WIDTH[base])
            rows.append(f"{address}:{kind}:{value}")
        return ",".join(rows)

    def field_addresses(self, layout, params, arguments):
        """Recover field paths for complete typed objects in a proven heap.

        Field-sensitive strategies need these paths even when all byte
        addresses are known. Follow only declared record pointers through
        actual cells. A second incompatible view invalidates the projection.
        No new storage, logical values or permissions are introduced.
        """
        from .layout import validated_layout

        records, names, fields, _ = validated_layout(layout)
        if self.bits != layout["architecture_bits"]:
            return {}
        tags = {
            record["name"]: rid
            for rid, record in records.items()
            if record["kind"] == "struct"
            and record["defined"]
            and len(names["alias"].get(record.get("name"), ())) == 1
        }
        admitted = {(rid, name) for rid, name, _, _ in fields}
        todo = []
        for p in params:
            tag = re.fullmatch(
                r"(?:const )?struct (\w+)\s*\*\s*(?:const )?\w+", p.declaration
            )
            if tag and tag[1] in tags:
                todo.append((arguments.get(p.name), tags[tag[1]]))
        result, visited = {}, {}
        while todo:
            base, rid = todo.pop()
            if type(base) is not int or base not in self.cells or rid not in records:
                continue
            if base in visited:
                if visited[base] != rid:
                    return {}
                continue
            visited[base] = rid
            record = records[rid]
            name = record.get("name")
            if tags.get(name) != rid or base % record["alignment"]:
                continue
            try:
                slots = _fields(record)
            except Unrepresentable:
                continue
            items = list(zip(record["fields"], slots, strict=True))
            if not items or any(
                (rid, f.get("name")) not in admitted
                or base + offset in self.lvalues
                or base + offset not in self.cells
                or self.cells[base + offset][0] != ty
                for f, (offset, ty) in items
            ):
                continue
            for f, (offset, ty) in items:
                address = base + offset
                if address in result:
                    return {}
                result[address] = f"field_addr({base},{name},{f['name']})"
                target = f["type"].get("target")
                if (
                    ty == "void*"
                    and isinstance(target, dict)
                    and target.get("kind") == "struct"
                    and type(target.get("id")) is int
                ):
                    todo.append((self.cells[address][1], target["id"]))
        return result

    def assertion(self, field_addresses=None):
        def address(a):
            if a in self.lvalues:
                return "&" + self.lvalues[a]
            return (field_addresses or {}).get(a, a)

        return (
            " * ".join(
                f"data_at({address(a)},{t},fp{8 * _STORAGE[t]}({self.read(a)}))"
                if v is not None and t in _FLOAT
                else f"data_at({address(a)},{t},{v})"
                if v is not None
                else f"undef_data_at({address(a)},{_C_TYPE.get(t, t)})"
                for a, (t, v) in sorted(self.cells.items())
            )
            or "emp"
        )

    @staticmethod
    def _observed(actual):
        return {
            c["address"]: (
                "void*" if c["type"] == "PTR" else c["type"].removeprefix("signed "),
                c["value"],
            )
            for c in actual
        }

    @classmethod
    def observed_cells(cls, raw):
        """Canonicalize executor spellings and order without dropping aliases."""
        seen = cls._observed(raw)
        if len(seen) != len(raw):
            raise JobError("duplicate address in the observed heap")
        return [{"address": a, "type": t, "value": v} for a, (t, v) in sorted(seen.items())]

    def matches(self, actual):
        return (
            actual is not None
            and len(actual) == len(self.cells)
            and self._observed(actual) == self.cells
        )

    def caller_frame(self, actual):
        """Compute the unique complement of a verified subheap of the caller."""
        if not self.fixed or actual is None:
            return None
        owned = self._observed(actual)
        if len(owned) != len(actual) or not owned.items() <= self.cells.items():
            return None
        # from_binding already checked alignment, ranges and byte disjointness.
        return [cell for cell in self.snapshot() if cell["address"] not in owned]

    def projected_footprint(self):
        """Suggest one subheap covering every projected slot and binding read."""
        if not self.fixed or self.lvalues or self.skipped or self.unbound:
            return None
        addresses = set(self.blocks).union(*self.sources.values())
        if not addresses or not addresses < self.cells.keys():
            return None
        projected = self.from_binding(
            self.bits, [c for c in self.snapshot() if c["address"] in addresses]
        )
        projected.local_witnesses = self.local_witnesses
        return projected

    def check_frame(self, instance):
        """Keep the caller's storage out of the VCs. Check the split at both ends."""
        frame = self.caller_frame(instance["initial_memory"])
        if not frame:
            raise JobError("observed entry differs from the fixed memory binding")
        # A local allocation could alias a framed slot even if freed before exit.
        # Do not extrapolate final separation to intermediate allocations.
        if any(c.get("created") for c in instance.get("external_calls", [])):
            raise JobError("external allocation with hidden caller storage")
        after = instance.get("final_memory")
        if after is not None:
            self.from_binding(self.bits, self.observed_cells(after) + frame)
        return frame

    def readback(self, actual, arguments):
        """Check the full graph up to renaming of internal allocations.

        C argument addresses stay fixed. Every edge and field offset has
        to agree and two distinct cells cannot map to the same address.
        """
        if self.fixed:
            return self.sources if self.matches(actual) else None
        if actual is None or len(actual) != len(self.cells):
            return None
        seen = self._observed(actual)
        if len(seen) != len(actual):
            return None
        fields = {}
        for address in self.cells:
            fields.setdefault(self.blocks.get(address, address), []).append(address)
        todo = [(p, p) for p in arguments if p in fields]
        mapping = {}
        while todo:
            old, new = todo.pop()
            if old in mapping:
                if mapping[old] != new:
                    return None
                continue
            for addr in fields[old]:
                dest = new + addr - old
                ty, v = self.cells[addr]
                if dest not in seen or seen[dest][0] != ty:
                    return None
                value = seen[dest][1]
                if ty == "void*" and v and v in fields:
                    if not value:
                        return None
                    todo.append((v, value))
                elif v != value:
                    return None
                mapping[addr] = dest
        if set(mapping.values()) != seen.keys() or len(mapping) != len(seen):
            return None
        return {
            k: [mapping[a] for a in addresses] for k, addresses in self.sources.items()
        }

    def receipt(self):
        return {
            "schema": "tespec-c-memory/v1",
            "cells": self.snapshot(),
            "read_addresses": self.sources,
            "bindings": self.bindings,
            "unsupported": self.skipped,
            "unbound_views": self.unbound,
        }


def _fields(desc):
    from .record_values import storage_type

    if not desc.get("defined") or desc.get("kind") != "struct":
        raise Unrepresentable("incomplete aggregate")
    result = []
    for item in desc["fields"]:
        typ = item["type"]
        try:
            ty = storage_type(typ)
        except ValueError as exc:
            raise Unrepresentable("unsupported aggregate field") from exc
        result.append((item["offset"], ty))
    return result


def _constructor(signatures, ty, arity, recursive=0):
    for constructor, params in signatures.producers.get(ty, ()):
        if (
            params.count(ty) == recursive
            and len(params) == arity + recursive
            and all(p in (ty, "Z", "int", "nat") for p in params)
        ):
            return constructor, params
    raise Unrepresentable("no matching algebraic constructor")


def _fold_tree(mem, root, desc, ty, signatures, parent=None):
    fields = _fields(desc)
    data = [off for off, t in fields if t != "void*"]
    links = [off for off, t in fields if t == "void*"]
    leaf, _ = _constructor(signatures, ty, 0)
    back = None
    try:
        node, params = _constructor(signatures, ty, len(data), len(links))
    except Unrepresentable:
        if parent is None or len(links) < 2:
            raise
        node, params = _constructor(signatures, ty, len(data), len(links) - 1)
        # A single extra link can point to the enclosing node. Verify it
        # on every visit, without following it as a recursive child.
        possible = [off for off in links if not root or mem.read(root + off) == parent]
        if not possible:
            raise Unrepresentable("missing back link")
        if root and len(possible) > 1 and any(mem.read(root + off) for off in links):
            raise Unrepresentable("ambiguous back link")
        back = possible[0]
        links.remove(back)
    seen = set()

    def fold(address, previous):
        if not address:
            return {"ctor": leaf, "args": []}
        if address in seen or len(seen) >= 32:
            raise Unrepresentable("cyclic or shared tree")
        seen.add(address)
        if back is not None and mem.read(address + back) != previous:
            raise Unrepresentable("inconsistent back link")
        payload = iter(mem.read(address + k) for k in data)
        children = iter(address + k for k in links)
        return {
            "ctor": node,
            "args": [
                fold(mem.read(next(children)), address) if t == ty else next(payload)
                for t in params
            ],
        }

    return fold(root, parent)


def _struct(
    mem,
    base,
    desc,
    count,
    linked,
    seed,
    *,
    uninitialized=False,
    initial=None,
    selected=None,
):
    fields = _fields(desc)
    if count < 0 or count > 64:
        raise Unrepresentable("aggregate length")
    for i in range(count):
        addr = base + i * desc["size"]
        j = link = 0
        for offset, ty in fields:
            if ty == "void*":
                value = 0
                if linked:
                    target = i + 1 if link == 0 else i - 1
                    if 0 <= target < count:
                        value = base + target * desc["size"]
                link += 1
            else:
                value = i + j + seed
                j += 1
            if selected is not None and offset not in selected:
                continue
            mem.slot(
                addr + offset,
                ty,
                None if uninitialized else (initial or {}).get(offset, value),
            )
            mem.blocks[addr + offset] = addr if linked else base


def _record_views(
    mem, base, desc, count, seq, kind, signatures, generated, *, stop=0, previous=None
):
    """Read [base, stop) without consuming a cell of the endpoint."""
    fields = _fields(desc)
    data = [k for k, t in fields if t != "void*"]
    links = [k for k, t in fields if t == "void*"]
    payload = []
    addresses = []
    current = base
    visited = set()
    while (current != stop if count is None else len(payload) < count):
        if not current or current in visited:
            raise Unrepresentable("short record sequence")
        visited.add(current)
        row = [current + k for k in data]
        values = [mem.read(current + k, t) for k, t in fields if t != "void*"]
        addresses.extend(row)
        if kind in ("Z", "int", "nat") and len(values) == 1:
            payload.append(values[0])
        else:
            ctor, _ = _constructor(signatures, kind, len(values))
            payload.append({"ctor": ctor, "args": values})
        if previous is not None:
            # A predecessor supplied by the caller determines the remaining
            # direction only when one outgoing edge is left at every step.
            edges = [mem.read(current + k, "void*") for k in links]
            if len(edges) != 2 or previous not in edges:
                raise Unrepresentable("nonlinear record relation")
            addresses.extend(current + k for k in links)
            edges.remove(previous)
            previous, current = current, edges[0]
        elif links:
            addresses.append(current + links[0])
            current = mem.read(current + links[0], "void*")
        else:
            current += desc["size"]
    if links and current != stop:
        raise Unrepresentable("record sequence misses its endpoint")
    prefix = re.fullmatch(r"cons\(\s*(\w+)\s*,\s*(\w+)\s*\)", seq)
    if prefix:
        if not payload:
            raise Unrepresentable("missing sequence head")
        width = len(data) + (len(links) if previous is not None else int(bool(links)))
        if prefix[1] in generated:
            mem.bind(prefix[1], addresses[:width], payload[0])
        seq, addresses, payload = prefix[2], addresses[width:], payload[1:]
    if seq in generated:
        mem.bind(seq, addresses, payload)


def _tagged_view(mem, base, desc, layout, seq, kind, signatures, generated):
    """Try a scalar alternative of an enum-tagged union, without overlaying arms.

    The tag ordinal and constructor order are proposals only. The predicate
    must establish their correspondence on the same observed cells.
    """
    if not base or not kind or len(desc["fields"]) != 2:
        return False
    tag, payload = desc["fields"]
    if (
        tag["type"]["kind"] != "enum"
        or tag["size"] != 4
        or payload["type"]["kind"] != "union"
        or not tag["computational"]
        or not payload["computational"]
    ):
        return False
    records = {r["id"]: r for r in layout["aggregates"]}
    union = records[payload["type"]["id"]]
    if not union["defined"] or union["kind"] != "union":
        return False
    for ordinal, arm in enumerate(union["fields"]):
        if not arm["computational"] or arm["offset"] != 0:
            continue
        typ = arm["type"]
        if typ["kind"] == "struct":
            record = records[typ["id"]]
            if not record["defined"]:
                continue
            fields = record["fields"]
        else:
            fields = [arm]
        if not fields or any(
            not f["computational"] or f["type"]["kind"] != "basic" for f in fields
        ):
            continue
        try:
            ctor, _ = _constructor(signatures, kind, len(fields))
            cells = [
                (base + payload["offset"] + f["offset"], scalar_type(f["type"]["name"]))
                for f in fields
            ]
        except Unrepresentable:
            continue
        discriminant = base + tag["offset"]
        if mem.slot(discriminant, "int", ordinal) != ordinal:
            continue
        for index, (addr, scalar) in enumerate(cells, 1):
            mem.slot(addr, scalar, index)
        addresses = [addr for addr, _ in cells]
        if seq in generated:
            mem.bind(
                seq,
                [discriminant, *addresses],
                {"ctor": ctor, "args": [mem.read(a) for a in addresses]},
            )
        return True
    return False


def _list_header(mem, base, desc, structs, seq, types, sizes, generated, shape):
    """Try a header with one or two endpoints into a homogeneous chain."""
    links = desc["fields"]
    if not base or len(links) not in (1, 2):
        return False
    targets = [f["type"].get("target", {}) for f in links]
    if (
        any(f["type"]["kind"] != "pointer" for f in links)
        or targets[0].get("kind") != "struct"
        or targets[0] != targets[-1]
    ):
        return False
    node = next(
        (d for d in structs.values() if d.get("id") == targets[0].get("id")), None
    )
    if not node or node is desc:
        return False
    fields = _fields(node)
    data = [k for k, ty in fields if ty != "void*"]
    edges = [k for k, ty in fields if ty == "void*"]
    if len(data) != 1 or len(edges) not in (1, 2):
        return False
    if any(
        f["type"].get("target") != targets[0]
        for f in node["fields"]
        if f["type"]["kind"] == "pointer"
    ):
        return False
    cons = re.fullmatch(r"cons\(\s*(\w+)\s*,\s*(\w+)\s*\)", seq)
    tail = cons[2] if cons else seq
    if tail not in generated or tail not in sizes or types[tail] != "list Z":
        return False
    if mem.fixed:
        head = mem.read(base + links[0]["offset"], "void*")
        # A second endpoint can denote the last element or the first
        # excluded address. Preserve both interpretations until Require.
        if len(links) == 2:
            try:
                stop = mem.read(base + links[1]["offset"], "void*")
                if stop:
                    view = Memory(mem.bits, cells=mem.cells, fixed=True)
                    _record_views(
                        view, head, node, None, seq, "Z", None, generated, stop=stop
                    )
                    mem.alternate_views.append((view.bindings, view.sources))
            except (Unrepresentable, KeyError):
                pass
        _record_views(mem, head, node, None, seq, "Z", None, generated)
        return True
    count = sizes[tail] + int(bool(cons))
    # The same C layout may hold two endpoints, two independent lists
    # (one empty), or an end marker. Only payload cells bind the sequence.
    paired = len(links) == 2 and len(edges) == 1
    allocated = count + int(paired and shape == "sentinel")
    head = base + 512 if allocated else 0
    last = head + (allocated - 1) * node["size"] if allocated else 0
    if paired and shape == "split":
        last = 0
    for endpoint, ptr in zip(links, (head, last)):
        mem.put(base + endpoint["offset"], "void*", ptr)
    _struct(mem, head, node, allocated, True, 1)
    addresses = [head + i * node["size"] + data[0] for i in range(count)]
    if cons:
        first = addresses.pop(0)
        if cons[1] in generated:
            mem.bind(cons[1], [first], mem.read(first))
    mem.bind(tail, addresses, [mem.read(a) for a in addresses])
    return True


def _project_sequence(memory, root, element, *, limit=None):
    """Read one finite list shape. A nested list consumes a pointer level.

    Stop at a non-contiguous run or a different type. Repeated references are
    copied as values; the footprint records the actual cells, including edges.
    This proposes a witness only. Require and exact entry equality still decide.
    """
    footprint = set()
    budget = 256

    def walk(base, item, count=None):
        nonlocal budget
        child = _list_element_type(item)
        if not child and item not in {"Z", "int", "nat", "A"}:
            raise Unrepresentable("abstract array element")
        if base not in memory.cells:
            raise Unrepresentable("no recorded sequence at that address")
        ty = memory.cells[base][0]
        if child and ty != "void*":
            raise Unrepresentable("nested sequence needs pointer storage")
        step = memory.bits // 8 if ty == "void*" else _WIDTH[ty.removeprefix("unsigned ")]
        result = []
        start = base
        while (base in memory.cells and memory.cells[base][0] == ty
               and (count is None or len(result) < count)):
            if not budget:
                raise Unrepresentable("sequence projection budget")
            budget -= 1
            footprint.add(base)
            memory.blocks.setdefault(base, start)
            value = memory.read(base)
            result.append(walk(value, child) if child else value)
            base += step
        if count is not None and len(result) != count:
            raise Unrepresentable("short sequence")
        return result

    data = walk(root, element, limit)
    return data, sorted(footprint)


def _flat_views(mem, require, types, signatures, sizes, generated):
    """Propose record lists from an already read scalar array in the same call."""
    for _, parts in calls(require):
        arrays = [
            name
            for name in parts
            if name in mem.sources
            and isinstance(mem.bindings[name], list)
            and len(mem.sources[name]) == len(mem.bindings[name])
            and all(type(x) is int for x in mem.bindings[name])
        ]
        if len(arrays) != 1:
            continue
        addresses = mem.sources[arrays[0]]
        for name in parts:
            if name not in generated or name not in sizes or name in mem.bindings:
                continue
            kind = _list_element_type(types[name])
            if not kind or kind in ("Z", "int", "nat", "A"):
                continue
            candidates = [
                (ctor, len(params))
                for ctor, params in signatures.producers.get(kind, ())
                if params
                and all(p in ("Z", "int", "nat") for p in params)
                and len(params) * sizes[name] == len(addresses)
            ]
            if len(candidates) != 1:
                continue
            ctor, width = candidates[0]
            mem.bind(
                name,
                addresses,
                [
                    {
                        "ctor": ctor,
                        "args": [mem.read(a) for a in addresses[i : i + width]],
                    }
                    for i in range(0, len(addresses), width)
                ],
            )


def plan(
    require,
    params,
    args,
    types,
    signatures,
    layout,
    scalars,
    sizes,
    element,
    generated,
    bits,
    *,
    compact=False,
    header_shape="endpoints",
    memory=None,
):
    """Fold typed views of either a proposed heap or an exact entry snapshot."""
    mem = memory if memory is not None else Memory(bits)
    structs = {s["name"]: s for s in (layout or {}).get("aggregates", [])}
    views = []
    values = {**args, **scalars}
    lvalues = {v: a for a, v in mem.lvalues.items()}
    scalar_slots = set()

    def scalar(name, address):
        scalar_slots.add(address)
        views.append(("scalar", name, address))
        if mem.fixed and name in generated and address in mem.cells:
            values[name] = mem.cells[address][1]

    # Direct field reads can be the only description of a root. Materialize
    # the object first, then read scalar aliases and recursive child views.
    for pointer, parameter in params.items():
        tag = re.search(r"\bstruct\s+(\w+)\b", parameter.declaration)
        if mem.fixed and tag and tag[1] in structs and type(values[pointer]) is int:
            link = "->" if parameter.pointer_like else "."
            for member in structs[tag[1]].get("fields", []):
                if member.get("name") and type(member.get("offset")) is int:
                    address = values[pointer] + member["offset"]
                    if address in mem.cells:
                        lvalues[pointer + link + member["name"]] = address
        if not parameter.pointer_like:
            continue
        root = re.escape(pointer)
        if mem.fixed:
            # Follow every intermediate pointer in a direct equality. Matching
            # just the last star in **p would propose an address as the value.
            load = rf"((?:\*\s*)+)\b{root}\b"
            for lhs, right, left, rhs in re.findall(
                rf"{load}\s*==\s*(\w+)\b|(\w+)\s*==\s*{load}", require
            ):
                name = left or right
                if name not in generated:
                    continue
                path = [values[pointer]]
                try:
                    for _ in range((lhs or rhs).count("*") - 1):
                        path.append(mem.read(path[-1], "void*"))
                    value = mem.read(path[-1])
                    mem.bind(name, path, value)
                    values[name] = value
                except (KeyError, Unrepresentable) as exc:
                    mem.unbound.append(str(exc))
        if not tag or tag[1] not in structs:
            continue
        desc = structs[tag[1]]
        indirect = parameter.declaration.count("*") == 2
        path = rf"\(\s*\*\s*{root}\s*\)" if indirect else rf"\b{root}"
        field = path + r"\s*->\s*(\w+)"
        aliases = (
            re.findall(rf"\*\s*\b{root}\s*==\s*(\w+)\b", require) if indirect else []
        )
        if not aliases and not re.search(field, require):
            continue
        try:
            base = args[pointer]
            if indirect:
                target = mem.slot(base, "void*", base + 512)
                for key in aliases:
                    scalar(key, base)
                base = target
            offsets = {item["name"]: item["offset"] for item in desc["fields"]}
            explicit = {
                offsets[name]: int(value)
                for name, value in re.findall(
                    field + r"\s*==\s*(-?\d+)\b(?=\s*(?:&&|$|\)))", require
                )
            }
            # A direct field permission need not own the entire struct.
            selected = {offsets[name] for name in re.findall(field, require)}
            _struct(
                mem,
                base,
                desc,
                1,
                False,
                1,
                initial=explicit,
                selected=selected or None,
            )
            for name, variable in re.findall(field + r"\s*==\s*(\w+)", require):
                scalar(variable, base + offsets[name])
            for _, terms in calls(require):
                if len(terms) < 2:
                    continue
                target = re.fullmatch(field, terms[0])
                kind = types.get(terms[-1])
                if target and kind and kind not in ("Z", "int", "nat"):
                    addr = base + offsets[target[1]]
                    views.append(("tree", mem.read(addr), desc, terms[-1], kind, None))
        except (Unrepresentable, KeyError, TypeError) as exc:
            mem.skipped.append(str(exc))
    predicates = calls(require)
    if mem.fixed:
        # A scalar in the heap can determine an extent even if the array
        # precedes the scalar in the separating conjunction.
        predicates = sorted(predicates, key=lambda p: p[0] not in ("store", "data_at"))
    for op, parts in predicates:
        if not parts:
            continue
        if mem.fixed and op in ("store", "data_at") and len(parts) in (2, 3):
            path = parts[0].replace(" ", "").lstrip("&(").rstrip(")")
            if path in lvalues:
                scalar(parts[-1], lvalues[path])
                continue
        # A predicate may take a higher-order parameter before its C root.
        roots = [name for name in parts if name in params and params[name].pointer_like]
        if (
            len(roots) == 1
            and parts[0] != roots[0]
            and not parts[0].startswith("*")
            # Retain an integer address alias in the first position. A
            # later pointer can instead be the endpoint or predecessor.
            and not (
                mem.fixed and parts[0] in types
                and signatures.get(op, ())[:1] == ("Z",)
            )
            and len(parts) > 2
        ):
            parts = parts[parts.index(roots[0]) :]
        pointer = parts[0].lstrip("* ").strip()
        if pointer not in params or not params[pointer].pointer_like:
            continue
        base = args[pointer]
        decl = params[pointer].declaration
        try:
            if parts[0].startswith("*"):
                if decl.count("*") < 2:
                    continue
                target = 0 if compact or parts[-1] == "nil" else base + 512
                base = mem.slot(base, "void*", target)
            tag = re.search(r"\bstruct\s+(\w+)\b", decl)
            seq = parts[-1]
            kind = types.get(seq)
            item = _list_element_type(kind) if kind else None
            array = op.endswith(
                ("::full", "::seg", "::full_shape", "::undef_full", "::undef_seg")
            )
            segment = op.endswith(("::seg", "::undef_seg"))
            uninitialized = op.endswith(("::undef_full", "::undef_seg"))
            if mem.fixed and not tag and decl.count("*") > 1 and not parts[0].startswith("*"):
                # One region can expose both raw addresses and their contents.
                # Use the logical element type to select the projection.
                for name in parts[1:]:
                    if name not in generated or name not in sizes:
                        continue
                    element_type = _list_element_type(types.get(name))
                    if not element_type:
                        continue
                    count = values.get(parts[1]) if parts[1] not in generated else None
                    data, footprint = _project_sequence(memory, base, element_type, limit=count)
                    mem.bind(name, footprint, data)
                if array and seq in mem.bindings:
                    continue
            if tag and tag[1] in structs:
                desc = structs[tag[1]]
                if not array and _tagged_view(
                    mem, base, desc, layout, seq, kind, signatures, generated
                ):
                    continue
                fields = _fields(desc)
                if not array and _list_header(
                    mem, base, desc, structs, seq, types, sizes, generated, header_shape
                ):
                    continue
                if mem.fixed and not array:
                    cons = re.fullmatch(r"cons\(\s*(\w+)\s*,\s*(\w+)\s*\)", seq)
                    if cons and types.get(cons[2]):
                        item = _list_element_type(types[cons[2]])
                linked = any(t == "void*" for _, t in fields)
                n = sizes.get(seq, 1) if item and (linked or array) else 1
                if array:
                    start = extent(parts[1], values) if segment else 0
                    n = extent(parts[2] if segment else parts[1], values) - start
                    base += start * desc["size"]
                    if (
                        not linked
                        and item in ("Z", "int", "nat")
                        and fields
                        and all(t == fields[0][1] for _, t in fields)
                        and sizes.get(seq) == n
                        and len(fields) > 1
                    ):
                        if n % len(fields):
                            raise Unrepresentable("incomplete flat record")
                        n //= len(fields)
                        views.append(
                            (
                                "array",
                                seq,
                                [
                                    base + i * desc["size"] + off
                                    for i in range(n)
                                    for off, _ in fields
                                ],
                            )
                        )
                        item = None
                if not base:
                    if array and n:
                        raise Unrepresentable("nonempty null array")
                    n = 0
                initial = {}
                parent = None
                if linked and not array and not item and kind and len(parts) == 3:
                    parent = values.get(parts[1], 0 if parts[1] == "0" else None)
                    links = [off for off, t in fields if t == "void*"]
                    recursive = len(links) - 1
                    if (
                        parent
                        and recursive > 0
                        and any(
                            params.count(kind) == recursive
                            and len(params) == len(fields) - 1
                            for _, params in signatures.producers.get(kind, ())
                        )
                    ):
                        # The full assertion checks the proposed link position.
                        initial[links[0]] = parent
                if mem.fixed and linked and not array:
                    # Follow the observed edges, independent of sampled lengths
                    # or the allocator's choice of contiguous node addresses.
                    n = None
                else:
                    _struct(
                        mem,
                        base,
                        desc,
                        n,
                        linked and bool(item),
                        1,
                        uninitialized=uninitialized,
                        initial=initial,
                    )
                if uninitialized:
                    continue
                if item:
                    # Another pointer argument can delimit this view when
                    # a separate scalar assertion already owns a field there.
                    # This proposes the split. Require still verifies it.
                    endpoints = {
                        args[name]
                        for name in roots[1:]
                        if n is None
                        and any(args[name] + offset in scalar_slots for offset, _ in fields)
                    }
                    stop = endpoints.pop() if len(endpoints) == 1 else 0
                    views.append(("records", base, desc, n, seq, item, stop))
                elif linked and kind and kind not in ("Z", "int", "nat"):
                    views.append(("tree", base, desc, seq, kind, parent))
                elif (
                    not linked
                    and kind
                    and kind not in ("Z", "int", "nat")
                    and len(parts) == 2
                ):
                    views.append(
                        ("record", seq, kind, [base + off for off, _ in fields])
                    )
                elif not linked and len(fields) == len(parts) - 1:
                    for name, (off, _) in zip(parts[1:], fields):
                        scalar(name, base + off)
            elif (
                not array
                and len(parts) == 2
                and item == "Z"
                and seq in sizes
                and re.fullmatch(
                    r"\s*(?:const\s+)?(?:unsigned\s+|signed\s+)?char\s*\*\s*\w+\s*",
                    decl,
                )
            ):
                # A char pointer and a logical sequence may describe a C
                # string. Its terminator belongs to storage, not the payload.
                width = sizes[seq]
                ty = scalar_type(decl.split("*")[0].replace("const", ""))
                if mem.fixed:
                    width = 0
                    while mem.read(base + width, ty) != 0:
                        width += 1
                else:
                    for offset in range(width):
                        code = (
                            (65 + offset % 26) if seq in generated else element(seq, offset)
                        )
                        mem.put(base + offset, ty, code)
                    mem.put(base + width, ty, 0)
                views.append(("array", seq, list(range(base, base + width))))
            elif array and len(parts) in (2, 3, 4):
                pointee = re.sub(r"\b(const|volatile)\b", "", decl.split("*")[0]).strip()
                fp = mem.fixed and pointee in _FLOAT
                item_types = (f"fp{_STORAGE[pointee] * 8}",) if fp else ("Z", "int", "nat", "A")
                if (
                    decl.count("*") > 1
                    or (item and item not in item_types)
                    or (len(parts) == 4 and not op.endswith("::seg"))
                ):
                    raise Unrepresentable("nested or abstract array")
                ty = pointee if fp else scalar_type(pointee)
                width = _STORAGE[ty.removeprefix("unsigned ")]
                start = extent(parts[1], values) if segment else 0
                stop = extent(parts[2] if segment else parts[1], values)
                if not 0 <= start <= stop or stop - start > 128:
                    raise Unrepresentable("array range")
                tail = re.fullmatch(
                    r"app\(\s*(\w+)\s*,\s*cons\(\s*0\s*,\s*nil\s*\)\s*\)", seq
                )
                if tail:
                    seq = tail[1]
                if (mem.fixed and not segment and not uninitialized and seq in generated
                        and set(re.findall(r"\b\w+\b", parts[1])).intersection(generated)):
                    # The SMT length is a preference. Observe the physical run
                    # before re-solving length equations with this list pinned.
                    data, footprint = _project_sequence(mem, base, item or _list_element_type(types.get(seq)))
                    if tail:
                        if not data or data[-1] != 0:
                            raise Unrepresentable("missing sequence terminator")
                        data = data[:-1]
                    mem.bind(seq, footprint, data)
                    continue
                addresses = []
                for i in range(stop - start):
                    addr = base + (start + i) * width
                    if uninitialized or mem.fixed:
                        value = None
                    elif tail and start + i + 1 == stop:
                        value = 0
                    else:
                        value = element(seq, i)
                    mem.slot(addr, ty, value)
                    mem.blocks[addr] = base
                    addresses.append(addr)
                if (
                    not uninitialized
                    and not op.endswith("_shape")
                    and (
                        not tail
                        or mem.fixed
                        or compact
                        or seq not in sizes
                        or sizes[seq] == len(addresses) - 1
                    )
                ):
                    views.append(("array", seq, addresses[:-1] if tail else addresses))
            elif (
                not tag
                and len(roots) >= 1
                and kind
                and kind not in ("Z", "int", "nat")
                and not item
            ):
                # An opaque record view over several scalar pointers.
                addresses = []
                for index, name in enumerate(roots):
                    cell = args[name]
                    ty = scalar_type(params[name].declaration.rsplit("*", 1)[0])
                    mem.slot(cell, ty, index + 1)
                    addresses.append(cell)
                views.append(("record", seq, kind, addresses))
            elif op == "undef_data_at" and len(parts) in (1, 2):
                ty = scalar_type(
                    parts[1] if len(parts) == 2 else decl.rsplit("*", 1)[0]
                )
                mem.slot(base, ty, None)
            elif op in ("store", "data_at") and len(parts) in (2, 3):
                ty = scalar_type(
                    parts[1] if len(parts) == 3 else decl.rsplit("*", 1)[0]
                )
                mem.slot(base, ty, None if mem.fixed else extent(seq, values))
                scalar(seq, base)
        except (Unrepresentable, KeyError, IndexError, TypeError) as exc:
            mem.skipped.append(str(exc))
    for view, *parts in views:
        try:
            if view == "scalar":
                name, addr = parts
                if name in generated:
                    mem.bind(name, [addr], mem.read(addr))
            elif view == "array":
                name, addresses = parts
                if name in generated and name in sizes:
                    mem.bind(name, addresses, [mem.read(a) for a in addresses])
            elif view == "record":
                name, kind, addresses = parts
                if name in generated:
                    ctor, _ = _constructor(signatures, kind, len(addresses))
                    mem.bind(
                        name,
                        addresses,
                        {"ctor": ctor, "args": [mem.read(a) for a in addresses]},
                    )
            elif view == "records":
                base, desc, n, seq, item, stop = parts
                if mem.fixed or seq in generated:
                    _record_views(
                        mem, base, desc, n, seq, item, signatures, generated, stop=stop
                    )
            elif view == "tree":
                base, desc, name, kind, parent = parts
                if name in generated:
                    mem.bind(
                        name,
                        sorted(mem.cells),
                        _fold_tree(mem, base, desc, kind, signatures, parent),
                    )
        except (Unrepresentable, KeyError, StopIteration) as exc:
            mem.unbound.append(str(exc))
    if mem.fixed and generated:
        from .concrete_equations import infer_sequences

        infer_sequences(mem, require, params, args, types, signatures, structs, generated)
    _flat_views(mem, require, types, signatures, sizes, generated)
    return mem
