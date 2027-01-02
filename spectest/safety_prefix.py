"""Independently recover the first denied operation of a read-only C prefix.

The native diagnostic is *not* an input to evaluation. Only after replay do
we compare the operation, live objects and footprint with QCP. This is a
checked translation boundary, not a formal semantics for C.
"""

import operator
import re
from hashlib import sha256
from pathlib import Path

from pycparser import c_ast as c

from .auto_definitions import require
from .auto_parent_model import parsed_functions
from .concrete_memory import Memory

_ARITH = {"+": operator.add, "-": operator.sub, "*": operator.mul}
_COMPARE = {
    "<": operator.lt,
    "<=": operator.le,
    ">": operator.gt,
    ">=": operator.ge,
    "==": operator.eq,
    "!=": operator.ne,
}
_NAMES = {
    ("int",): "int",
    ("signed",): "int",
    ("signed", "int"): "int",
    ("unsigned",): "unsigned int",
    ("unsigned", "int"): "unsigned int",
}
_TAG = {"int": "i32", "unsigned int": "u32", "ptr": "ptr"}


def _type(decl):
    require(
        isinstance(decl, c.Decl)
        and decl.name
        and not decl.storage
        and not decl.quals
        and not decl.align
        and not decl.bitsize,
        "unsupported declaration",
    )
    node = decl.type
    ptr = isinstance(node, c.PtrDecl)
    if ptr:
        require(not node.quals, "qualified pointer")
        node = node.type
    require(
        isinstance(node, c.TypeDecl)
        and not node.quals
        and isinstance(node.type, c.IdentifierType),
        "unsupported C type",
    )
    return _NAMES[tuple(node.type.names)] + (" *" if ptr else "")


def _fits(ty, v):
    lo = -(2**31) if ty == "int" else 0
    return type(v) is int and lo <= v < lo + 2**32


class _Stop(Exception):
    """An operand failed before its enclosing expression acquired a value."""


class _Prefix:
    def __init__(self, private, frame):
        self.owned = {obj["address"]: obj for obj in private}
        self.caller = {obj["address"]: obj for obj in frame}
        self.types = {}
        self.values = {}
        self.steps = []

    def declaration(self, decl, value=None):
        ty = _type(decl)
        name = decl.name
        require(
            name not in self.types and (value is None or _fits(ty, value)),
            "invalid local",
        )
        self.types[name], self.values[name] = ty, value

    def pointer(self, expr):
        require(
            isinstance(expr, c.ID) and self.types[expr.name].endswith(" *"),
            "indirect address",
        )
        ty, p = self.types[expr.name][:-2], self.values[expr.name]
        require(_fits("ptr", p) and p % 4 == 0, "bad pointer")
        return ty, p

    def access(self, op, ty, p):
        cell = self.owned.get(p)
        obj = cell or self.caller.get(p)
        require(obj is None or obj["type"] == ty, "reinterpreted access")
        if cell is None or (op == "read" and cell["value"] is None):
            kind = "Uninitialized" if cell else "Foreign" if obj else "Missing"
            raise _Stop(dict(op=op, address=p, type=ty, kind=kind))
        require(op == "read", "heap changed before stop")
        self.steps.append(["load", ty, p, cell["value"]])
        return ty, cell["value"]

    def expression(self, node):
        if isinstance(node, c.ID):
            ty, v = self.types[node.name], self.values[node.name]
            require(
                ty in ("int", "unsigned int") and _fits(ty, v), "unsupported local read"
            )
            return ty, v
        if isinstance(node, c.Constant):
            require(
                node.type == "int"
                and re.fullmatch(r"0|[1-9][0-9]{0,9}", node.value)
                and _fits("int", int(node.value)),
                "non-int literal",
            )
            return "int", int(node.value)
        if isinstance(node, c.UnaryOp) and node.op == "*":
            return self.access("read", *self.pointer(node.expr))
        if isinstance(node, c.UnaryOp) and node.op == "-":
            ty, x = self.expression(node.expr)
            require(ty == "int", "unsigned unary conversion")
            vs, result = [x], -x
        elif (
            isinstance(node, c.BinaryOp) and node.op in _ARITH.keys() | _COMPARE.keys()
        ):
            # Operand evaluation is unordered. Check both sides, even if one
            # failed. Only a unique fault alongside a total pure sibling is safe.
            values, failures = [], []
            for child in (node.left, node.right):
                try:
                    values.append(self.expression(child))
                except _Stop as exc:
                    failures.append(exc)
            if failures:
                require(len(failures) == 1, "ambiguous first operation")
                raise failures[0]
            (t, x), (u, y) = values
            require(t == u, "mixed conversion")
            if node.op in _COMPARE:
                return "int", int(_COMPARE[node.op](x, y))
            vs, result = [x, y], _ARITH[node.op](x, y)
            if t == "unsigned int":
                return t, result % 2**32
        else:
            raise ValueError("unsupported C expression")
        if not _fits("int", result):
            raise _Stop(dict(op=node.op, operands=vs, bits=32, signed=True))
        return "int", result

    def visit(self, stmt):
        if isinstance(stmt, c.Compound):
            before = set(self.types)
            for item in stmt.block_items or ():
                self.visit(item)
            for k in self.types.keys() - before:
                del self.types[k], self.values[k]
        elif isinstance(stmt, c.If):
            _, v = self.expression(stmt.cond)
            self.steps.append(["branch", bool(v)])
            branch = stmt.iftrue if v else stmt.iffalse
            if branch is not None:
                self.visit(branch)
        elif isinstance(stmt, c.Decl):
            self.declaration(stmt)
            if stmt.init is not None:
                self.assign(stmt.name, stmt.init)
        elif isinstance(stmt, c.Assignment) and stmt.op == "=":
            left = stmt.lvalue
            if isinstance(left, c.ID):
                self.assign(left.name, stmt.rvalue)
            else:
                require(
                    isinstance(left, c.UnaryOp) and left.op == "*", "unsupported lvalue"
                )
                ty, p = self.pointer(left.expr)
                require(p != 0, "null lvalue")
                right, _ = self.expression(stmt.rvalue)
                require(ty == right, "assignment conversion")
                self.access("write", ty, p)
        elif isinstance(stmt, c.Return):
            self.expression(stmt.expr)
            raise ValueError("returned before stop")
        elif not isinstance(stmt, c.EmptyStatement):
            raise ValueError("unsupported C statement")

    def assign(self, name, expr):
        ty, v = self.expression(expr)
        require(self.types[name] == ty, "local conversion")
        self.values[name] = v
        self.steps.append(["assign", name, v])

    def run(self, fn, arguments):
        require(not fn.param_decls and fn.decl.type.args, "unprototyped entry")
        for decl in fn.decl.type.args.params:
            require(
                isinstance(decl, c.Decl) and _fits(_type(decl), arguments[decl.name]),
                "argument out of bounds",
            )
            self.declaration(decl, arguments[decl.name])
        require(self.types.keys() == arguments.keys(), "unmatched arguments")
        try:
            self.visit(fn.body)
        except _Stop as fault:
            return fault.args[0]
        raise ValueError("no obstruction")

    def slots(self, excluded):
        available = (
            p
            for p in range(4, 2**32, 4)
            if p not in self.caller and p not in self.owned and p != excluded
        )
        return {
            n: dict(
                address=next(available),
                type="ptr" if ty.endswith("*") else ty,
                value=self.values[n],
            )
            for n, ty in self.types.items()
        }


def recover(case, function, native):
    """Bind a source, concrete arguments and the exact owned/caller split."""
    source = Path(case["generated_source"]).read_bytes()
    require(
        sha256(source).hexdigest() == case["generated_source_sha256"]
        and not any(x in source for x in (b"\\\n", b"\\\r", b"??", b"\0")),
        "unsafe source",
    )
    # Reject literals and line splicing before comment removal, so a string
    # cannot smuggle a comment delimiter across a statement boundary.
    text = source.decode()
    body = re.sub(r'(?m)^\s*#\s*include\s*"[.\w/-]+"[^\S\n]*$', "", text)
    require('"' not in body and "'" not in body, "unsupported C literal")
    fns, _ = parsed_functions(case, text)
    inst = native["instance"]
    search = case["memory_search"]
    raw = inst["initial_memory"]
    require(
        all(
            isinstance(obj["address"], str)
            and (obj["value"] is None or isinstance(obj["value"], str))
            for obj in raw
        ),
        "invalid raw memory",
    )
    initial = [
        dict(
            address=int(obj["address"]),
            type=obj["type"],
            value=None if obj["value"] is None else int(obj["value"]),
        )
        for obj in raw
    ]
    require(
        search["fixed"] is True
        and search["memory_scope"] == "caller"
        and initial == case["instance"]["initial_memory"],
        "uncaptured entry",
    )
    memory = Memory.from_binding(32, search["plan"]["cells"])
    frame = memory.caller_frame(initial)
    require(
        frame == search.get("caller_frame", [])
        and search["exact_memory_match"] is (not frame)
        and len(memory.cells) <= 16
        and not memory.lvalues,
        "frame mismatch",
    )
    private = Memory.observed_cells(initial)
    require(all(cell["type"] in _TAG for cell in memory.snapshot()), "non-word heap")
    prefix = _Prefix(private, frame)
    op = prefix.run(fns[function], case["arguments"])
    slots = prefix.slots(op.get("address"))
    require(len(slots) + len(memory.cells) <= 16, "witness budget")
    if "address" in op:
        req = inst["denied_access"]
        spans = sorted(
            (int(c["address"]), c["width"], c["initialized"]) for c in req["owned"]
        )
        reason = (
            "uninitialized_read"
            if op["kind"] == "Uninitialized"
            else f"missing_{op['op']}_permission"
        )
        require(
            req["fault"] == reason
            and req["address"] == str(op["address"])
            and req["width"] == 4
            and req["private_slots"] == len(slots)
            and spans == [(c["address"], 4, c["value"] is not None) for c in private],
            "different native access",
        )
    else:
        require(not frame and not inst.get("denied_access"), "arithmetic scope")
    return dict(
        private=private, slots=slots, frame=frame, operation=op, steps=prefix.steps
    )


def align_layout(replay, witness):
    """Tie each native symbol to its actual live object, ignoring enumeration order."""
    slots = replay["slots"]
    seen = set()
    for label, ty, value in witness["cells"]:
        if type(label) is int:
            continue  # footprint() already matched every such cell with initial_memory.
        name = label.rsplit("_spec_", 1)[0]
        obj = slots[name]
        require(
            name not in seen and (_TAG[obj["type"]], obj["value"]) == (ty, value),
            "changed local object",
        )
        obj["address"] = witness["layout"][label]
        seen.add(name)
    require(seen == slots.keys(), "live scope mismatch")
