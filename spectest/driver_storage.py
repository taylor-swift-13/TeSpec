"""Mark live storage immediately before a direct test call in a C main.

Track definite initialization in a single straight-line scope. Actual values,
pointer edges and arithmetic are left to C. Unsupported writes or lifetimes
require explicit storage annotations.
"""

import re
from dataclasses import dataclass, field

from pycparser import c_ast as c
from pycparser import c_parser, plyparser

from .concrete_memory import _STORAGE
from .core import _C_LEXICAL_TRIVIA, _consume_balanced
from .errors import JobError

_WIDTH = {**_STORAGE, "void*": 4}
_LIMIT = 256


def _require(condition, reason):
    if not condition:
        raise JobError("main storage: " + reason)


def _constant(node):
    _require(
        isinstance(node, c.Constant)
        and re.fullmatch(r"(?:0|[1-9]\d{0,8})[uUlL]*", node.value),
        "expected a constant array extent or index",
    )
    return int(node.value.rstrip("uUlL"))


def _kind(t):
    if isinstance(t, c.PtrDecl):
        _require(not set(t.quals) - {"const"}, "unsupported pointer qualifiers")
        return "void*"
    _require(
        isinstance(t, c.TypeDecl) and isinstance(t.type, c.IdentifierType),
        "expected scalar or pointer elements",
    )
    words = t.type.names
    kind = " ".join(w for w in words if w not in {"signed", "unsigned", "int"}) or "int"
    _require(kind in _WIDTH and kind != "long double", "unsupported C type " + kind)
    return ("unsigned " if "unsigned" in words else "") + kind


@dataclass
class _Local:
    kind: str
    array: bool
    size: int
    defined: set = field(default_factory=set)
    taken: bool = False
    fields: dict = field(default_factory=dict)


def record_shapes(text):
    """Discover member paths only. The C compiler supplies all offsets and widths."""
    text = _C_LEXICAL_TRIVIA.sub(lambda m: " " * len(m[0]), text)
    records = {}
    for match in re.finditer(r"\bstruct\s+(\w+)\s*\{", text):
        tag = match[1]
        _, end = _consume_balanced(text, match.end() - 1, "{", "}")
        try:
            record = (
                c_parser.CParser().parse(text[match.start() : end] + ";").ext[0].type
            )
        except (plyparser.ParseError, RecursionError):
            record = None
        records[tag] = record if tag not in records else None
    shapes = {}

    def visit(t, name, fields):
        if isinstance(t, c.ArrayDecl):
            length = _constant(t.dim)
            _require(0 < length <= _LIMIT, "invalid array field")
            for i in range(length):
                visit(t.type, f"{name}[{i}]", fields)
        elif isinstance(t, c.TypeDecl) and isinstance(t.type, c.Struct):
            _require(
                t.type.name in shapes and t.type.decls is None,
                "unresolved record member",
            )
            for suffix, kind in shapes[t.type.name].items():
                fields[name + "." + suffix] = kind
        else:
            fields[name] = _kind(t)
        _require(len(fields) <= _LIMIT, "record outside the concrete heap budget")

    for tag, record in records.items():
        if record is None or not record.decls:
            continue
        fields = {}
        try:
            for member in record.decls:
                _require(member.name and not member.bitsize, "unsupported field")
                visit(member.type, member.name, fields)
        except (JobError, RecursionError):
            continue
        shapes[tag] = fields
    return shapes


def record_marks(base, name, fields, defined):
    marks = [f'_Static_assert(sizeof({name})<=4096, "record extent");']
    for i, (path, kind) in enumerate(fields.items()):
        target = name + "." + path
        offset = f"((unsigned)&{target} - (unsigned)&{name})"
        marks.append(
            f'TESPEC_CELL({base} + {offset}, {target}, {int(i in defined)}, "{kind}");'
        )
    return marks


def _declare(node, shapes):
    t = node.type
    _require(
        not node.storage and not set(node.quals) - {"const"},
        "expected ordinary automatic storage",
    )
    if isinstance(t, c.TypeDecl) and isinstance(t.type, c.Struct):
        fields = shapes.get(t.type.name)
        _require(fields and t.type.decls is None, "unknown record layout")
        return _Local("struct", False, len(fields), fields=fields)
    if not isinstance(t, c.ArrayDecl):
        return _Local(_kind(t), False, 1)
    kind = _kind(t.type)
    if t.dim is not None:
        count = _constant(t.dim)
    elif isinstance(node.init, c.InitList):
        count = len(node.init.exprs)
    else:
        _require(
            isinstance(node.init, c.Constant)
            and node.init.type == "string"
            and re.fullmatch(r'"[\x20-\x7e]*"', node.init.value)
            and "\\" not in node.init.value,
            "unknown array extent",
        )
        count = len(node.init.value) - 1  # Include the terminating NUL.
    _require(0 < count <= _LIMIT, "array outside the concrete heap budget")
    return _Local(kind, True, count)


def _marks(locals_):
    base = 4096
    result = []
    for name, obj in locals_.items():
        if not (obj.array or obj.taken):
            continue
        if obj.fields:
            _require(len(result) + obj.size <= _LIMIT, "concrete heap budget exceeded")
            result.extend(record_marks(base, name, obj.fields, obj.defined))
            base += 4096
            continue
        width = _WIDTH[obj.kind.removeprefix("unsigned ")]
        _require(len(result) + obj.size <= _LIMIT, "concrete heap budget exceeded")
        for i in range(obj.size):
            target = f"{name}[{i}]" if obj.array else name
            result.append(
                f'TESPEC_CELL({base + i * width}, {target}, {int(i in obj.defined)}, "{obj.kind}");'
            )
        base += (obj.size * width // 4096 + 1) * 4096
    return result


def _prefix(body, function, shapes, callbacks=None):
    # sizeof is unevaluated only once variably modified types are excluded.
    stack = [body]
    targets = []
    while stack:
        node = stack.pop()
        if isinstance(node, c.ArrayDecl) and node.dim is not None:
            _constant(node.dim)
        if (
            isinstance(node, c.FuncCall)
            and isinstance(node.name, c.ID)
            and node.name.name == function
        ):
            targets.append(node)
        stack.extend(node)
    _require(len(targets) == 1, "expected exactly one direct call to " + function)
    objects = {}

    def place(node):
        path = ""
        root = node
        while isinstance(root, (c.StructRef, c.ArrayRef)):
            if isinstance(root, c.StructRef):
                _require(root.type == ".", "indirect field read")
                path = "." + root.field.name + path
            else:
                path = f"[{_constant(root.subscript)}]" + path
            root = root.name
        if (
            isinstance(root, c.ID)
            and root.name in objects
            and objects[root.name].fields
        ):
            obj = objects[root.name]
            if not path:
                return obj, None
            _require(
                path.startswith(".") and path[1:] in obj.fields, "unknown record field"
            )
            return obj, list(obj.fields).index(path[1:])
        array = isinstance(node, c.ArrayRef)
        name = node.name if array else node
        _require(
            isinstance(name, c.ID) and name.name in objects, "expected a local lvalue"
        )
        obj = objects[name.name]
        index = _constant(node.subscript) if array else 0
        _require(
            array == obj.array and index < obj.size, "indirect or out-of-range access"
        )
        return obj, index

    def read(node):
        """Validate a pure expression and report whether it yields a pointer."""
        if isinstance(node, c.ID) and node.name in objects and objects[node.name].array:
            return True  # Array-to-pointer conversion reads no element.
        if isinstance(node, (c.ID, c.ArrayRef, c.StructRef)):
            obj, index = place(node)
            if index is None:
                _require(len(obj.defined) == obj.size, "uninitialized record field")
                return False
            _require(index in obj.defined, "read of uninitialized storage")
            if obj.fields:
                return list(obj.fields.values())[index] == "void*"
            return obj.kind == "void*"
        elif isinstance(node, c.UnaryOp):
            if node.op == "&":
                obj, _ = place(node.expr)
                obj.taken = True
                return True
            elif node.op != "sizeof":
                _require(
                    node.op in {"+", "-", "!", "~"}, "indirect read or side effect"
                )
                read(node.expr)
        elif isinstance(node, c.Cast):
            pointer = isinstance(node.to_type.type, c.PtrDecl)
            # Only typed pointers are relocated from Wasm to QCP addresses.
            _require(
                not read(node.expr) or pointer, "cannot rebase pointer-to-number cast"
            )
            return pointer
        elif isinstance(node, c.BinaryOp):
            left, right = read(node.left), read(node.right)
            return node.op in {"+", "-"} and left != right
        elif isinstance(node, c.TernaryOp):
            read(node.cond)
            yes, no = read(node.iftrue), read(node.iffalse)
            return yes or no
        elif isinstance(node, (c.InitList, c.ExprList)):
            pointer = False
            for _, child in node.children():
                pointer = read(child)
            return pointer
        else:
            _require(
                isinstance(node, c.Constant) and node.type != "string",
                "expected a pure expression over local storage",
            )
        return False

    for stmt in body.block_items or []:
        call = stmt
        if isinstance(stmt, c.Return):
            call = stmt.expr
        elif isinstance(stmt, c.Decl):
            _require(stmt.name != function, "local declaration shadows the target")
            call = stmt.init
        elif isinstance(stmt, c.Assignment) and isinstance(stmt.lvalue, c.ID):
            call = stmt.rvalue
        if call is targets[0]:
            for i, arg in enumerate(call.args.exprs if call.args else ()):
                if callbacks and i in callbacks:
                    if isinstance(arg, c.UnaryOp) and arg.op == "&":
                        arg = arg.expr
                    _require(
                        isinstance(arg, c.ID)
                        and arg.name == callbacks[i]
                        and arg.name not in objects,
                        "expected registered function symbol",
                    )
                else:
                    read(arg)
            return call.coord, _marks(objects)
        if isinstance(stmt, c.Decl):
            _require(
                stmt.name and stmt.name not in objects, "duplicate or unnamed local"
            )
            obj = objects[stmt.name] = _declare(stmt, shapes)
            if stmt.init is not None:
                if not (
                    obj.array
                    and isinstance(stmt.init, c.Constant)
                    and stmt.init.type == "string"
                ):
                    read(stmt.init)
                obj.defined.update(range(obj.size))  # C zero-fills omitted elements.
        elif isinstance(stmt, c.Assignment):
            obj, index = place(stmt.lvalue)
            if stmt.op != "=":
                read(stmt.lvalue)
            read(stmt.rvalue)
            if index is None:
                obj.defined.update(range(obj.size))
            else:
                obj.defined.add(index)
        elif isinstance(stmt, c.UnaryOp) and stmt.op in {"++", "--", "p++", "p--"}:
            place(stmt.expr)
            read(stmt.expr)
        elif not isinstance(stmt, c.EmptyStatement):
            raise JobError(
                "main storage: expected straight-line declarations and assignments"
            )
    raise JobError("main storage: missing direct call to " + function)


def instrument(main: str, function: str, *, shapes=None, callbacks=None) -> str:
    """Add TESPEC_CELL calls without evaluating or rewriting C expressions."""
    mask = _C_LEXICAL_TRIVIA.sub(lambda m: " " * len(m[0]), main)
    _require(
        "#" not in mask and not re.search(r"\\\r?\n", main), "unsupported preprocessing"
    )
    text = _C_LEXICAL_TRIVIA.sub(
        lambda m: re.sub(r"[^\n]", " ", m[0]) if m[0].startswith("/") else m[0], main
    )
    try:
        tree = c_parser.CParser().parse(text)
        _require(
            len(tree.ext) == 1
            and isinstance(tree.ext[0], c.FuncDef)
            and tree.ext[0].decl.name == "main",
            "expected one plain main function",
        )
        coord, marks = _prefix(tree.ext[0].body, function, shapes or {}, callbacks)
    except (plyparser.ParseError, RecursionError) as error:
        raise JobError("main storage: unsupported C syntax") from error
    if not marks:
        return main
    # Only declarations and assignments precede this call. Insert after the
    # last statement, ignoring delimiters inside literals and comments.
    offset = (
        sum(len(s) + 1 for s in text.split("\n")[: coord.line - 1]) + coord.column - 1
    )
    start = max(mask.index("{"), mask.rfind(";", 0, offset)) + 1
    _require("," not in mask[start:offset], "call must be a separate statement")
    return main[:start] + "\n    " + "\n    ".join(marks) + "\n    " + main[start:]
