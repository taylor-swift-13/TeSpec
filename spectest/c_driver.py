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
from .concrete_memory import _STORAGE, Unrepresentable, scalar_type
from .driver_storage import instrument, record_marks, record_shapes
from .errors import JobError

_HEADER = r"""
__attribute__((import_module("tespec"), import_name("slot")))
extern void __ts_slot(unsigned, unsigned, const void *, unsigned, unsigned,
                      const char *, const char *);
#define TESPEC_CELL(a,x,d,t) __ts_slot(0,a,&(x),sizeof(x),d,t,#x)
#define TESPEC_REGION(a,p,n) __ts_slot(1,a,p,n,0,"","")
"""


def _wrapper(function, parameters, shapes=None):
    declarations, actuals, records = [], [], []
    for i, p in enumerate(parameters):
        decl, name = p.declaration, p.name
        arg = f"__ts_a{i}"
        aggregate = not p.pointer_like and re.search(r"\b(struct|union)\b", decl)
        if aggregate and shapes is not None:
            tag = re.search(r"\bstruct\s+(\w+)\b", decl)
            fields = shapes.get(tag[1]) if tag else None
            if not fields:
                raise JobError(f"unsupported C main record: {decl}")
            # The ABI copies a by-value argument. Taking &x elsewhere in main
            # must still point to the original object, even for f(x, &x).
            declarations.append(decl)
            actuals.append(arg)
            records.extend(
                record_marks(0x10000000 + i * 4096, name, fields, range(len(fields)))
            )
            records.append(f"const void *__ts_copy{i} = &{name};")
            records.append(
                f'__ts_slot(2,{i},&__ts_copy{i},sizeof(void*),1,"void*","{name}");'
            )
            continue
        if aggregate:
            # QCP receives a by-value aggregate through its storage address.
            decl = re.sub(rf"\b{re.escape(name)}\b", "*" + name, decl)
            arg = f"&({arg})"
        if p.pointer_like or aggregate:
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
    formal = ",".join(f"__ts_a{i}" for i in range(len(parameters)))
    return (
        "static _Noreturn void __ts_entry("
        + (",".join(declarations) or "void")
        + "){\n"
        + "\n".join(records)
        + '\n__ts_slot(3,0,0,0,0,"","");__builtin_trap();}\n'
        + f"#define {function}({formal}) (__ts_entry({','.join(actuals)}),0)\n"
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


def _decode(slots, snapshot, parameters):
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
        if kind == "void*":
            ptr = int.from_bytes(raw, "little")
            if not ptr:
                return 0
            for a, end, key in regions:
                if a <= ptr < end:
                    return key + ptr - a
            raise JobError("pointer outside the recorded C main objects")
        return int.from_bytes(raw, "little", signed=not kind.startswith("unsigned "))

    args, cells = {}, []
    for tag, key, address, size, defined, typ, expr in slots:
        if tag == 1:
            continue
        kind, name = label(typ), label(expr)
        width = 4 if kind == "void*" else _STORAGE.get(kind.removeprefix("unsigned "))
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
    shapes = None
    if not re.search(
        r"\bTESPEC_(CELL|REGION)\s*\(", core._C_LEXICAL_TRIVIA.sub("", body)
    ):
        if re.search(r"\bstruct\b", body) or any(
            not p.pointer_like and "struct " in p.declaration for p in parameters
        ):
            shapes = record_shapes(
                prefix if re.search(r"\bstruct\s+\w+\s*\{", prefix) else text
            )
        body = instrument(body, function, shapes=shapes)
    if main != source and not re.search(rf"\b{re.escape(function)}\s*\(", prefix):
        prefix = text + "\n" + prefix
    # Keep later definitions intact and limit call interception to main.
    tail = driver[end:]
    if tail.strip():
        tail = f"\n#undef {function}\n" + tail
    code = (
        _HEADER + prefix + "\n" + _wrapper(function, parameters, shapes) + body + tail
    )
    with tempfile.TemporaryDirectory(prefix="tespec-main-") as folder:
        wasm = _compile(code, [main.parent, source.parent, *include_dirs], Path(folder))
    return _decode(*_execute(wasm), parameters)
