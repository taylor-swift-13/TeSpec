"""Execute an isolated C test prefix up to its target call, then resume in QCP."""

import itertools
import math
import re
import shutil
import struct
import subprocess
import tempfile
from pathlib import Path

from . import core
from .concrete_memory import _AGGREGATE_SLOTS, _STORAGE, Unrepresentable, required_array, scalar_type
from .driver_storage import instrument, record_marks, record_shapes
from .errors import JobError
from .record_values import copy_base

_HEADER = r"""
__attribute__((import_module("tespec"), import_name("slot")))
extern void __ts_slot(unsigned, unsigned, const void *, unsigned, unsigned,
                      const char *, const char *);
#define TESPEC_CELL(a,x,d,t) __ts_slot(0,a,&(x),sizeof(x),d,t,#x)
#define TESPEC_REGION(a,p,n) __ts_slot(1,a,p,n,0,"","")
"""


def _callbacks(driver, parameters):
    """Register code symbols explicitly. An index conveys no QCP call permission."""
    masked = core._C_LEXICAL_TRIVIA.sub(lambda m: " " * len(m[0]), driver)
    result = {}
    for line in masked.splitlines():
        if not re.match(r"^\s*#\s*pragma\s+tespec\s+callback\b", line):
            continue
        m = re.fullmatch(
            r"\s*#\s*pragma\s+tespec\s+callback\s+([a-zA-Z_]\w*)\s+([a-zA-Z_]\w*)\s*", line
        )
        if not m or m[1] in result or not any(p.name == m[1] for p in parameters):
            raise JobError("invalid or duplicate C main callback registration")
        result[m[1]] = m[2]
    return result


def _wrapper(function, parameters, shapes, callbacks=None, array=None):
    callbacks = callbacks or {}
    symbols = []
    declarations, actuals, records = [], [], []
    if array:
        # Take the object address at file scope. A main-local variable (or
        # a parameter) of the same name cannot authenticate an array marker.
        root, ty, count, width = array
        symbols.extend((
            f'_Static_assert(__builtin_types_compatible_p(__typeof__({root}),'
            f' {ty}[{count}]), "unexpected global array type");',
            f"static const void *const __ts_global = &{root};",
        ))
        records.append(f'__ts_slot(4,{width},__ts_global,{width*count},0,"{ty}","{root}");')
    for i, p in enumerate(parameters):
        decl, name = p.declaration, p.name
        arg = f"__ts_a{i}"
        aggregate = not p.pointer_like and re.search(r"\b(struct|union)\b", decl)
        if name in callbacks:
            # Resolve at file scope, outside the scope of the formal parameters.
            # A pointer variable or data object cannot stand in for a function.
            symbol = callbacks[name]
            code = f"__ts_code_{i}"
            symbols.extend((
                (f'_Static_assert(__builtin_types_compatible_p(__typeof__({symbol}),'
                 f' __typeof__(*{symbol})), "expected a function symbol");'),
                f"static __typeof__(&{symbol}) const {code} = &{symbol};",
            ))
            records.extend((
                (f'_Static_assert(__builtin_types_compatible_p(__typeof__({code}),'
                 f' __typeof__({name})), "incompatible callback type");'),
                f"if ({name} != {code}) __builtin_trap();",
            ))
            kind = "callback"
        elif aggregate:
            tag = re.search(r"\bstruct\s+(\w+)\b", decl)
            fields = shapes.get(tag[1]) if tag else None
            if not fields:
                raise JobError(f"unsupported C main record: {decl}")
            # The ABI copies a by-value argument. Taking &x elsewhere in main
            # must still point to the original object, even for f(x, &x).
            declarations.append(decl)
            actuals.append(arg)
            records.extend(record_marks(copy_base(i), name, fields, range(len(fields))))
            records.append(f"const void *__ts_copy{i} = &{name};")
            records.append(
                f'__ts_slot(2,{i},&__ts_copy{i},sizeof(void*),1,"void*","{name}");'
            )
            continue
        elif p.pointer_like:
            kind = "void*"
        elif re.search(r"\b(float|double)\b", decl):
            kind = "double" if "double" in decl else "float"
        else:
            try:
                kind = scalar_type(decl)
            except Unrepresentable as exc:
                raise JobError(f"unsupported C main parameter: {decl}") from exc
        declarations.append(decl)
        actuals.append(arg)
        records.append(f'__ts_slot(2,{i},&{name},sizeof({name}),1,"{kind}","{name}");')
    # The unevaluated continuation preserves the true C return type even
    # for aggregate initializers. __ts_entry cannot return to the caller.
    formal = ",".join(f"__ts_a{i}" for i in range(len(parameters)))
    return (
        "".join(symbol + "\n" for symbol in symbols)
        + "static _Noreturn void __ts_entry("
        + (",".join(declarations) or "void")
        + "){\n"
        + "\n".join(records)
        + '\n__ts_slot(3,0,0,0,0,"","");__builtin_trap();}\n'
        + f"#define {function}({formal}) (__ts_entry({','.join(actuals)}),{function}({formal}))\n"
    )


def _compile(code, dirs, directory):
    try:
        import ziglang

        zig = str(Path(ziglang.__file__).with_name("zig"))
    except ImportError:
        zig = shutil.which("zig")
        if not zig:
            raise JobError("C main capture requires pip install 'qcp-spectest[driver]'")
    out = directory / "driver.wasm"
    cmd = [
        zig,
        "cc",
        "-target",
        "wasm32-freestanding",
        "-std=gnu11",
        "-O1",
        "-fno-builtin",
        "-nostdlib",
        "-Wl,--no-entry",
        "-Wl,--export=main",
        "-Wl,--export-memory",
    ]
    src = directory / "driver.c"
    src.write_text(code, encoding="utf-8")
    try:
        result = subprocess.run(
            [*cmd, *("-I" + str(p) for p in dirs), str(src), "-o", str(out)],
            check=False,
            capture_output=True,
            text=True,
            timeout=30,
        )
    except (subprocess.TimeoutExpired, OSError) as exc:
        raise JobError(f"could not compile C main: {exc}") from exc
    if result.returncode:
        errors = [line for line in result.stderr.splitlines() if "error:" in line]
        raise JobError(
            "C main compilation failed: " + (errors or [result.stderr])[0][:500]
        )
    return out.read_bytes()


def _execute(wasm):
    try:
        import wasmtime as w
    except ImportError as exc:
        raise JobError(
            "C main capture requires pip install 'qcp-spectest[driver]'"
        ) from exc
    config = w.Config()
    config.consume_fuel = True
    engine = w.Engine(config)
    store = w.Store(engine)
    store.set_limits(memory_size=16 << 20)
    store.set_fuel(2_000_000)
    slots = []
    snapshot = None

    def record(caller, tag, key, address, size, defined, typ, expr):
        nonlocal snapshot
        if tag == 3:
            snapshot = bytes(caller["memory"].read(caller))
        elif len(slots) < 65536:
            slots.append((tag, key & 0xFFFFFFFF, address, size, defined, typ, expr))
        else:
            raise JobError("too many cells in C main")

    try:
        module = w.Module(engine, wasm)
        imports = module.imports
        if any((x.module, x.name) != ("tespec", "slot") for x in imports):
            raise JobError("unsupported C main import")
        callbacks = [w.Func(store, x.type, record, access_caller=True) for x in imports]
        instance = w.Instance(store, module, callbacks)
        main = instance.exports(store)["main"]
        main(store, *[0] * len(main.type(store).params))
    except (w.Trap, w.WasmtimeError) as exc:
        if snapshot is None:
            raise JobError(
                f"C main stopped before target call: {str(exc)[-220:]}"
            ) from exc
    if snapshot is None:
        raise JobError("C main did not reach the selected target")
    return slots, snapshot


def _decode(slots, snapshot, parameters, callbacks=None):
    callbacks = callbacks or {}

    def label(p):
        end = snapshot.find(b"\0", p, p + 512)
        if p <= 0 or end < p:
            raise JobError("invalid C main cell description")
        try:
            return snapshot[p:end].decode("ascii")
        except UnicodeError as exc:
            raise JobError("invalid C main cell label") from exc

    regions = []
    for tag, key, start, size, _, _, _ in slots:
        if start <= 0 or size <= 0 or start + size > len(snapshot):
            raise JobError("invalid C main object bounds")
        if tag in (0, 1):
            if key == 0 or key + size > 2**32:
                raise JobError("invalid C main object address")
            regions.append((start, start + size, key))
    regions.sort()
    # A rebasing must preserve disjointness in both address spaces.
    target = sorted((key, key + end - a) for a, end, key in regions)
    for ranges in (regions, target):
        if any(x[1] > y[0] for x, y in itertools.pairwise(ranges)):
            raise JobError("overlapping C main objects")

    def read(address, size, kind):
        raw = snapshot[address : address + size]
        if kind in ("float", "double"):
            number = struct.unpack("<f" if kind == "float" else "<d", raw)[0]
            if not math.isfinite(number):
                raise JobError("non-finite C main input")
            return number
        if kind == "callback":
            index = int.from_bytes(raw, "little")
            if not index or any(lo <= index < hi for lo, hi in target):
                raise JobError("C main callback collides with a data pointer or null")
            return index
        if kind == "void*":
            ptr = int.from_bytes(raw, "little")
            if not ptr:
                return 0
            for a, end, key in regions:
                if a <= ptr < end:
                    return key + ptr - a
            raise JobError("pointer outside the recorded C main objects")
        return int.from_bytes(raw, "little", signed=not kind.startswith("unsigned "))

    # Validate the original Wasm addresses before erasing relocation data.
    # Only full runs of slots can be used by project_global_arrays.
    for tag, width, base, length, _, typ, expr in slots:
        if tag != 4:
            continue
        if width not in (1, 2, 4, 8) or length > _AGGREGATE_SLOTS.step or length % width:
            raise JobError("malformed C main global array")
        kind = label(typ)
        mapped = {key: address for tag, key, address, size, defined, t, _ in slots
                  if tag == 0 and defined and size == width and label(t) == kind}
        offsets = range(0, length, width)
        roots = [k for k in mapped if k in _AGGREGATE_SLOTS
                 and all(k + i in mapped for i in offsets)]
        if len(roots) == 1 and any(mapped[roots[0] + i] != base + i for i in offsets):
            raise JobError(f"C main global array address mismatch for {label(expr)}")

    args, cells = {}, []
    for tag, key, address, size, defined, typ, expr in slots:
        if tag in (1, 4):
            continue
        kind, name = label(typ), label(expr)
        if (kind == "callback") != (tag == 2 and name in callbacks):
            raise JobError("inconsistent C main callback argument")
        width = 4 if kind in ("void*", "callback") else _STORAGE.get(kind.removeprefix("unsigned "))
        if tag not in (0, 2) or defined not in (0, 1) or size != width:
            raise JobError(f"invalid C main cell or incompatible width for {name}")
        value = read(address, size, kind) if defined else None
        if tag == 2:
            if key >= len(parameters) or name != parameters[key].name or name in args:
                raise JobError("C main argument mismatch")
            args[name] = value
        elif tag == 0:
            cell = {"address": key, "type": kind, "value": value}
            if re.fullmatch(r"[a-zA-Z_]\w*\.[a-zA-Z_]\w*", name) and key >= 0x40000000:
                cell["lvalue"] = name
            cells.append(cell)
    if len(args) != len(parameters):
        raise JobError("incomplete C main arguments")
    return {"args": args, "memory": sorted(cells, key=lambda c: c["address"])}


def capture(
    source,
    function,
    main,
    *,
    spec=None,
    include_dirs=(),
    architecture_bits=32,
    spec_file=None,
):
    if architecture_bits != 32:
        raise JobError("C main capture currently requires a 32-bit QCP target")
    source, main = Path(source).resolve(), Path(main).resolve()
    text = core.read_source_text(source)
    if spec_file:
        text = core.attach_spec_to_source(
            text, core.read_source_text(Path(spec_file)), function
        )
    candidate = core._find_function_spec(text, function, spec)
    parameters = core._c_parameters(candidate)
    driver = core.read_source_text(main)
    heads = list(core._function_definitions(driver, "main"))
    if len(heads) != 1 or function == "main":
        raise JobError("expected a single C main driving a separate target")
    head = heads[0]
    split = re.search(r"\bint\s*$", driver[: head.start()])
    if not split or not re.fullmatch(r"main\s*\(\s*(void\s*)?\)", head["head"]):
        raise JobError("expected int main(void)")
    masked = core._C_LEXICAL_TRIVIA.sub(lambda m: " " * len(m[0]), driver)
    _, end = core._consume_balanced(masked, head.start("body"), "{", "}")
    prefix, body = driver[: split.start()], driver[split.start() : end]
    callbacks = _callbacks(prefix, parameters)
    if main != source and not re.search(rf"\b{re.escape(function)}\s*\(", prefix):
        prefix = text + "\n" + prefix
    shapes = {}
    if re.search(r"\bstruct\b", body) or any(
        not p.pointer_like and re.search(r"\bstruct\b", p.declaration)
        for p in parameters
    ):
        shapes = record_shapes(prefix)
    if not re.search(
        r"\bTESPEC_(CELL|REGION)\s*\(", core._C_LEXICAL_TRIVIA.sub("", body)
    ):
        symbols = {i: callbacks[p.name] for i, p in enumerate(parameters) if p.name in callbacks}
        body = instrument(body, function, shapes=shapes, callbacks=symbols)
    # Keep later definitions intact and limit call interception to main.
    tail = driver[end:]
    if tail.strip():
        tail = f"\n#undef {function}\n" + tail
    array = None
    if "::full" in candidate.body and "TESPEC_CELL" in body:
        start, stop = core._require_span(candidate.body)
        array = required_array(text, candidate.body[start:stop], {p.name for p in parameters})
    code = (
        _HEADER + prefix + "\n" + _wrapper(function, parameters, shapes, callbacks, array) + body + tail
    )
    with tempfile.TemporaryDirectory(prefix="tespec-main-") as folder:
        wasm = _compile(code, [main.parent, source.parent, *include_dirs], Path(folder))
    return _decode(*_execute(wasm), parameters, callbacks)
