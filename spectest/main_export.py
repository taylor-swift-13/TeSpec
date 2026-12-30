"""Reconstruct an ordinary C main from one QCP call-entry observation.

The fragment can be appended to the source or supplied as a separate driver.
Only inputs participate in reconstruction. Replay still checks Require.
"""

import json
import math
import re
from pathlib import Path

from . import core
from .concrete_memory import Memory
from .record_values import copy_base, storage_type

PREAMBLE = """#ifndef TESPEC_CELL
#define TESPEC_CELL(address, lvalue, defined, type) ((void)0)
#endif
#ifndef TESPEC_REGION
#define TESPEC_REGION(address, pointer, size) ((void)0)
#endif

int main(void)
{
"""
# Widths on the archived sac target, independent of the compiler running main.
WIDTH = {
    "char": 1,
    "short": 2,
    "int": 4,
    "long long": 8,
    "float": 4,
    "double": 8,
    "long double": 16,
    "_BitInt(128)": 16,
    "__int128": 16,
}


class Unsupported(ValueError):
    """The observation does not identify a complete, typed C input."""


def spelling(text):
    return " ".join(text.replace("*", " * ").split())


def pointee(t):
    if not t.endswith("*"):
        return None
    base = t[:-1].strip()
    # Allocate writable storage behind a pointer to const data.
    return base if base.endswith("*") else base.removeprefix("const ")


def literal(v):
    if type(v) is int or (type(v) is float and math.isfinite(v)):
        return str(v)
    raise Unsupported("expected a finite C scalar")


def global_roots(source, goal, cells):
    """Decode archived scalar and aggregate slots using QCP's global symbol IDs."""
    symbols = set(re.findall(r'"(\w+)_spec_(\d+)"', goal))
    decls = re.findall(
        r"^(?:static\s+)?(int|struct\s+\w+|unsigned int)\s+([^\n;(){]+);",
        source,
        re.MULTILINE,
    )
    for prefix, body in decls:
        for decl in body.split(","):
            match = re.fullmatch(r"\s*(\**)(\w+)\s*(?:\[(\d+)\])?\s*", decl)
            if not match:
                continue
            ptr, name, n = match.groups()
            t = spelling(prefix + ptr)
            for symbol, serial in sorted(symbols):
                if symbol != name:
                    continue
                slot = int(serial) - 1
                aggregate = n or (not ptr and t.startswith("struct "))
                addr = (
                    0x50000000 + slot * 65536 if aggregate else 0x40000000 + slot * 16
                )
                if addr in cells:
                    yield addr, t, name, int(n) if n else None


class Driver:
    """Discover typed objects first, then wire up pointers, including cycles."""

    def __init__(self, source, layout, raw):
        self.source = re.sub(r"/\*.*?\*/|//[^\n]*", "", source, flags=re.DOTALL)
        self.cells = Memory._observed(raw)
        if len(self.cells) != len(raw):
            raise Unsupported("duplicate cell address")
        self.structs = {a["id"]: a for a in layout["aggregates"]}
        self.types = {a["kind"] + " " + a["name"]: a for a in self.structs.values()}
        self.ptr_size = layout["pointer_size"]
        self.names = {}
        self.writes = {}
        self.declarations = []
        self.regions = []
        self.pending = []
        self.assumptions = set()

    def ctype(self, desc):
        kind = desc["kind"]
        if kind == "pointer":
            return self.ctype(desc["target"]) + " *"
        if kind == "basic":
            try:
                return storage_type(desc)
            except ValueError as error:
                raise Unsupported(str(error)) from error
        if kind == "enum":
            return "int"
        if kind in ("struct", "union"):
            return kind + " " + self.structs[desc["id"]]["name"]
        raise Unsupported(f"unknown field type {kind}")

    def width(self, t):
        if pointee(t):
            return self.ptr_size
        if t in self.types:
            return self.types[t]["size"]
        base = t.removeprefix("unsigned ")
        if base not in WIDTH:
            raise Unsupported(f"unknown storage width for {t}")
        return WIDTH[base]

    def enum_tag(self, name, value):
        # A candidate arm may be suggested only for simple implicit enumerators.
        tag = re.search(r"enum\s+(\w+)\s+" + re.escape(name) + r"\s*;", self.source)
        if tag and type(value) is int:
            body = re.search(r"enum\s+" + tag[1] + r"\s*\{([^}]+)\}", self.source)
            if body and "=" not in body[1]:
                fields = [s.strip() for s in body[1].split(",") if s.strip()]
                if 0 <= value < len(fields):
                    return fields[value]

    def member(self, addr, expr, desc, size, tag):
        if desc["kind"] != "array":
            self.visit(addr, self.ctype(desc), expr, desc, tag)
            return
        count = desc["length"]
        if (
            type(count) is not int
            or not 0 < count <= 256
            or not 0 < size <= 4096
            or size % count
        ):
            raise Unsupported("unsupported array field extent")
        step = size // count
        for index in range(count):
            self.member(
                addr + index * step, f"{expr}[{index}]", desc["element"], step, tag
            )

    def visit(self, addr, t, expr, desc=None, tag=None):
        self.names[addr, t] = expr
        if t in self.types:
            obj = self.types[t] if desc is None else self.structs[desc["id"]]
            fields = obj["fields"]
            if obj["kind"] == "union":
                fields = [
                    f
                    for f in fields
                    if tag and (tag == f["name"] or tag.endswith("_" + f["name"]))
                ]
                if len(fields) != 1:
                    raise Unsupported("active union member unresolved")
                self.assumptions.add("union member inferred from enum spelling")
            for field in fields:
                off = addr + field["offset"]
                ft = field["type"]
                self.member(
                    off, expr + "." + field["name"], ft, field.get("size", 0), tag
                )
                if ft["kind"] == "enum" and off in self.cells:
                    tag = self.enum_tag(field["name"], self.cells[off][1])
            return
        if addr not in self.cells:
            return
        if addr in self.writes:
            raise Unsupported(f"overlapping objects at {addr}")
        ty, value = self.cells[addr]
        expected = "void*" if pointee(t) else t
        if t.endswith(("_BitInt(128)", "__int128")):
            expected = "U128" if t.startswith("unsigned ") else "I128"
        if ty != expected:
            raise Unsupported(f"expected {expected} at {addr}, got {ty}")
        self.writes[addr] = expr, t, value
        if pointee(t) and value:
            if value not in self.cells:
                raise Unsupported("pointer target missing from heap")
            self.pending.append((value, pointee(t)))

    def allocate(self, addr, t):
        if (addr, t) in self.names:
            return
        if addr in self.writes:
            raise Unsupported(f"inconsistent pointer alias at {addr}")
        name = f"test_obj_{len(self.declarations)}"
        n, size = 1, self.width(t)
        if size <= 0:
            raise Unsupported(f"incomplete type {t}")
        if addr not in self.cells:
            self.assumptions.add("no cells at nonnull argument")
            self.regions.append(f"TESPEC_REGION({addr}, &{name}[0], sizeof({name}));")
        else:
            # Adjacent typed slots form an array. The trace does not record
            # allocation boundaries, so this cannot justify freeing a slot.
            while (end := addr + n * size) in self.cells and end not in self.writes:
                if self.cells[end][0] != self.cells[addr][0]:
                    break
                n += 1
        self.declarations.append(f"{t} {name}[{n}];")
        for i in range(n):
            self.visit(addr + i * size, t, f"{name}[{i}]")

    def matrix(self, addr, t):
        match = re.fullmatch(r"([^\[]+)\[\]\[(\d+)\]", t)
        if not match:
            raise Unsupported(f"unknown array bounds {t}")
        base, cols = spelling(match[1]), int(match[2])
        step = self.width(base)
        if step <= 0:
            raise Unsupported(f"incomplete element type {base}")
        n = 0
        while addr + n * step in self.cells:
            n += 1
        if not n or not cols or n % cols:
            raise Unsupported("partial matrix row")
        name = f"test_obj_{len(self.declarations)}"
        self.declarations.append(f"{base} {name}[{n // cols}][{cols}];")
        for i in range(n):
            self.visit(addr + i * step, base, f"{name}[{i // cols}][{i % cols}]")
        return name

    def argument(self, p, value):
        t = spelling(re.sub(r"\b" + re.escape(p.name) + r"\b", "", p.declaration))
        if re.search(r"\(\s*\*", p.declaration) or re.search(
            r"\(\s*\*\s*" + re.escape(t) + r"\s*\)", self.source
        ):
            raise Unsupported("callback symbol absent")
        if "[" in t:
            return self.matrix(value, t)
        if pointee(t) or t in self.types:
            if value == 0 and pointee(t):
                return "0"
            if type(value) is not int or value <= 0:
                raise Unsupported("expected a concrete object address")
            root = value, pointee(t) or t
            self.pending.append(root)
            return root, bool(pointee(t))
        self.width(t)
        return literal(value)

    def emit(self, target, parameters, args, goal=""):
        for addr, t, name, count in global_roots(self.source, goal, self.cells):
            if count is None:
                self.visit(addr, t, name)
            else:
                step = self.width(t)
                if step <= 0 or count * step > 65536:
                    raise Unsupported(f"invalid global array extent for {name}")
                for i in range(count):
                    self.visit(addr + i * step, t, f"{name}[{i}]")
        roots = [self.argument(p, args[p.name]) for p in parameters]
        private = set()
        for index, root in enumerate(roots):
            if isinstance(root, str) or root[1]:
                continue
            addr, typ = root[0]
            if addr != copy_base(index):
                continue
            # Construct the actual argument. The interception wrapper records
            # its separate ABI copy, so emitting a marker here would record
            # two distinct objects at the same address.
            name = f"test_arg_{index}"
            self.declarations.append(f"{typ} {name};")
            before = set(self.writes)
            self.visit(addr, typ, name)
            private.update(self.writes.keys() - before)
        while self.pending:
            self.pending.sort(reverse=True)
            self.allocate(*self.pending.pop())
        if self.cells.keys() != self.writes.keys():
            raise Unsupported("unreachable heap cells")
        code = self.declarations.copy()
        marks = []
        for addr, (expr, t, v) in sorted(self.writes.items()):
            if v is not None:
                rhs = (
                    "&" + self.names[v, pointee(t)] if v and pointee(t) else literal(v)
                )
                code.append(f"{expr} = {rhs};")
            if addr in private:
                if v is None:
                    raise Unsupported("uninitialized by-value parameter")
                continue
            ty = json.dumps(self.cells[addr][0])
            marks.append(f"TESPEC_CELL({addr}, {expr}, {int(v is not None)}, {ty});")
        actuals = [
            a if isinstance(a, str) else ("&" if a[1] else "") + self.names[a[0]]
            for a in roots
        ]
        code.extend(self.regions + marks)
        code.append(target + "(" + ", ".join(actuals) + ");")
        code.append("return 0;")
        return PREAMBLE + "  " + "\n  ".join(code) + "\n}\n"


def driver_text(job, case, arguments, memory):
    """Render an entry without consulting postconditions, results or bind hints."""
    function = job["function"]
    if function == "main":
        raise Unsupported("a driver requires a separate target")
    source = core.read_source_text(Path(job["source"]))
    if job.get("spec_file"):
        source = core.attach_spec_to_source(
            source, core.read_source_text(Path(job["spec_file"])), function
        )
    spec = core._find_function_spec(
        source, function, case.get("spec") or job.get("spec")
    )
    parameters = core._c_parameters(spec)
    if not isinstance(arguments, dict) or set(arguments) != {
        p.name for p in parameters
    }:
        raise Unsupported("incomplete or unexpected call arguments")
    if not isinstance(memory, list):
        raise Unsupported("missing initial memory")
    layout = case["target_layout"]
    if layout["pointer_size"] != 4:
        raise Unsupported("C driver replay requires a 32-bit QCP target")
    driver = Driver(source, layout, memory)
    goal = ""
    if any(addr >= 0x40000000 for addr in driver.cells) and case.get("vc"):
        vc = case["vc"]
        path = Path(vc["files"]["goal"])
        if core._sha256(path) != vc["immutable_sha256"]["goal"]:
            raise ValueError("stale global symbol table")
        goal = path.read_text(encoding="utf-8")
    main = driver.emit(function, parameters, arguments, goal)
    return main, sorted(driver.assumptions)


def export_driver(directory: Path, job: dict, case: dict) -> dict:
    """Export a per-case driver without affecting the verdict if export fails."""
    try:
        name = core._safe_case_id(case.get("id"), 0)
        instance = case["instance"]
        if instance.get("complete") is False:
            raise Unsupported("incomplete execution")
        main, assumptions = driver_text(
            job, case, case["arguments"], instance["initial_memory"]
        )
        path = directory / name / "driver.c"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(main, encoding="utf-8")
        return {
            "status": "EXPORTED",
            "path": str(path),
            "sha256": core._sha256(path),
            "assumptions": assumptions,
        }
    except (
        OSError,
        ValueError,
        TypeError,
        AttributeError,
        LookupError,
        ArithmeticError,
        RuntimeError,
        re.error,
    ) as exc:
        reason = (
            f"missing driver input {exc}" if isinstance(exc, KeyError) else str(exc)
        )
        return {"status": "UNSUPPORTED", "reason": reason}
