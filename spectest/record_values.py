"""Project C values using QCP layout identities, never guessed packing or names."""

import re

from .errors import JobError
from .layout import BASIC_BYTES, IDENTIFIER, validated_layout


def copy_base(index):
    """Transport address of an ABI copy, separate from ordinary external pages."""
    return 0x08000000 + index * 4096


def storage_type(desc):
    if desc["kind"] == "pointer":
        return "void*"
    if desc["kind"] == "basic":
        name = desc["name"]
        if name in ("int64", "uint64"):
            return "long long" if name == "int64" else "unsigned long long"
        if name in BASIC_BYTES and name not in ("bool", "int128", "uint128"):
            return name.replace("_", " ")
    raise ValueError("unsupported field storage")


def leaves(layout, record_id):
    """Flatten a complete record into disjoint typed slots, excluding padding."""
    records, _, _, _ = validated_layout(layout)
    slots = {}
    occupied = set()

    def visit(typ, path, offset, size, active):
        if len(active) > 32 or len(slots) >= 256:
            raise ValueError("record projection limit")
        if typ["kind"] == "struct":
            rid = typ["id"]
            record = records[rid]
            if (
                rid in active
                or record["kind"] != "struct"
                or not record["defined"]
                or not record["fields"]
                or record["size"] != size
            ):
                raise ValueError("invalid by-value subobject")
            for f in record["fields"]:
                if not f["computational"] or not IDENTIFIER.fullmatch(f["name"] or ""):
                    raise ValueError("unresolved field")
                name = f["name"] if not path else path + "." + f["name"]
                visit(f["type"], name, offset + f["offset"], f["size"], active | {rid})
        elif typ["kind"] == "array":
            n = typ["length"]
            if not 0 < n <= 256 or size % n:
                raise ValueError("invalid array size")
            for i in range(n):
                visit(
                    typ["element"],
                    f"{path}[{i}]",
                    offset + i * (size // n),
                    size // n,
                    active,
                )
        else:
            ctype = storage_type(typ)
            width = (
                layout["pointer_size"] if ctype == "void*" else BASIC_BYTES[typ["name"]]
            )
            region = range(offset, offset + width)
            if size != width or occupied.intersection(region):
                raise ValueError("inconsistent record storage")
            occupied.update(region)
            slots[offset] = (path, ctype)

    record = records[record_id]
    visit({"kind": "struct", "id": record_id}, "", 0, record["size"], set())
    return slots


def projections(layout, params, arguments, memory):
    """Only a store at the declared offset and type can suggest a binding."""
    # A named global field in the captured input has the same projection
    # semantics as a by-value field. Never let it shadow a C parameter.
    result = {
        path: (addr, memory.cells[addr][1])
        for addr, path in memory.lvalues.items()
        if path.split(".", 1)[0] not in params
        and addr in memory.cells and type(memory.cells[addr][1]) is int
    }
    if not layout or layout.get("architecture_bits") != memory.bits:
        return result
    for name, p in params.items():
        if p.pointer_like or type(arguments.get(name)) is not int:
            continue
        tag = re.search(r"\bstruct\s+(\w+)\b", p.declaration)
        if not tag:
            continue
        records = [
            r
            for r in layout["aggregates"]
            if r["kind"] == "struct" and r["name"] == tag[1]
        ]
        if len(records) != 1:
            continue
        try:
            fields = leaves(layout, records[0]["id"])
        except (KeyError, TypeError, ValueError):
            continue
        base = arguments[name]
        for offset, (path, ty) in fields.items():
            addr = base + offset
            if addr in memory.cells:
                actual, v = memory.cells[addr]
                if actual == ty and type(v) is int:
                    result[name + "." + path] = (addr, v)
    return result


def returned(layout, value, integer, scalar):
    """Validate all leaves. Do not expose the executor's fresh return address."""
    try:
        rid = value["layout_id"]
        if (
            set(value) != {"kind", "layout_id", "fields"}
            or value["kind"] != "struct"
            or type(rid) is not int
            or not isinstance(value["fields"], list)
        ):
            raise ValueError("bad record value")
        expected = leaves(layout, rid)
        record = next(r for r in layout["aggregates"] if r["id"] == rid)
        slots = {}
        for f in value["fields"]:
            if set(f) != {"offset", "type", "value"} or not isinstance(f["type"], str):
                raise ValueError("bad field")
            offset = integer(f["offset"])
            path, ty = expected.pop(offset)
            if (
                "void*" if f["type"] == "PTR" else f["type"].removeprefix("signed ")
            ) != ty:
                raise ValueError("wrong field type")
            slots[offset] = {
                "path": path,
                "offset": offset,
                "type": ty,
                "value": scalar(f["value"]),
            }
        if expected:
            raise ValueError("missing field")
        result = {
            "kind": "struct",
            "tag": record["name"],
            "fields": [slots[k] for k in sorted(slots)],
        }
        validate_result(result, layout["architecture_bits"])
        return result
    except (TypeError, ValueError, KeyError, StopIteration) as exc:
        raise JobError("invalid concrete record result") from exc


def validate_result(value, bits):
    """Check replay syntax and typed ranges before comparing to a fresh run."""
    from .concrete_memory import Memory

    if (
        set(value) != {"kind", "tag", "fields"}
        or value["kind"] != "struct"
        or (value["tag"] is not None and not isinstance(value["tag"], str))
        or not isinstance(value["fields"], list)
        or not 0 < len(value["fields"]) <= 256
    ):
        raise JobError("expected a concrete struct result")
    cells = []
    last = -1
    names = set()
    for f in value["fields"]:
        if (
            not isinstance(f, dict)
            or set(f) != {"offset", "path", "type", "value"}
            or not isinstance(f["path"], str)
            or not f["path"]
            or f["path"] in names
            or type(f["offset"]) is not int
            or f["offset"] <= last
            or not isinstance(f["type"], str)
            or type(f["value"])
            is not (str if f["type"] in {"float", "double"} else int)
        ):
            raise JobError("invalid struct result field")
        last = f["offset"]
        names.add(f["path"])
        # Use aligned storage for range checking only. No address enters the result.
        cells.append({"address": 16 + last, "type": f["type"], "value": f["value"]})
    Memory.from_binding(bits, cells)
