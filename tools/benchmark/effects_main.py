"""Replay reviewed CN call prefixes against the original paired QCP sources."""

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from functools import cache, partial
from hashlib import sha256
from pathlib import Path
from time import monotonic

from pycparser import c_ast as c
from pycparser import c_generator, c_parser

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from spectest import core
from spectest.driver_storage import _constant, _kind
from tools.benchmark import catalog, fulminate_replay, main_study, paired_auto
from tools.benchmark.formaleval_sources import _definitions
from tools.qcp_regression import sha

GEN = c_generator.CGenerator()
RECORD = re.compile(r"\bstruct\s+(\w+)\s*\{[^{}]*\}\s*;")


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


@cache
def parser():
    return c_parser.CParser()


def clean(text):
    return core._C_LEXICAL_TRIVIA.sub(lambda m: " " * len(m[0]), text)


def records(text):
    structs = {}
    for hit in RECORD.finditer(clean(text)):
        node = parser().parse(hit[0]).ext[0].type
        check(hit[1] not in structs, "duplicate record tag")
        structs[hit[1]] = node.decls
    return structs


def parameters(decls):
    proto = parser().parse(f"void f({decls});").ext[0].type
    return proto.args.params if decls.strip() not in ("", "void") else ()


def check_layout(cn, target, args, defs):
    """Require structural agreement, following recursive fields coinductively."""
    names = set()

    def compare(a, b):
        if isinstance(a, c.PtrDecl) and isinstance(b, c.PtrDecl):
            return compare(a.type, b.type)
        check(
            isinstance(a, c.TypeDecl) and isinstance(b, c.TypeDecl),
            "different pointer depth",
        )
        if isinstance(a.type, c.Struct) and isinstance(b.type, c.Struct):
            pair = (a.type.name, b.type.name)
            if pair not in names:
                names.add(pair)
                check(pair[0] in cn and pair[1] in defs, "missing record layout")
                fields(cn[pair[0]], defs[pair[1]])
        else:
            check(_kind(a) == _kind(b), "different scalar kinds")

    def fields(left, right):
        check(len(left) == len(right), "different parameter or field count")
        for x, y in zip(left, right, strict=True):
            check(not x.bitsize and not y.bitsize, "bit field")
            compare(x.type, y.type)

    fields(parameters(target), parameters(args))
    return names


def allocator(expr, elem, source):
    """Model fresh storage only for the CN allocation primitive or a Block contract."""
    if GEN.visit(expr) == f"cn_malloc(sizeof({elem}))":
        return True
    if not isinstance(expr, c.FuncCall) or expr.args or not isinstance(expr.name, c.ID):
        return False
    contract = (
        r"/\*@\s*spec\s+"
        + re.escape(expr.name.name)
        + r"\s*\(\s*\)\s*;\s*requires\s+true\s*;\s*ensures\s+take\s+\w+\s*=\s*Block\s*<\s*"
        + re.escape(elem)
        + r"\s*>\s*\(\s*return\s*\)\s*;\s*!\s*ptr_eq\s*\(\s*return\s*,\s*NULL\s*\)\s*;\s*@\*/"
    )
    return bool(re.search(contract, source))


def marked_setup(prefix, args, source, structs):
    """Expose aggregates and blocks in the reviewed setup subset.

    Each allocation becomes a fresh C object of the requested type whose
    address escapes only via the intercepted call. C evaluates links and loops.
    """
    items = parser().parse("void f(void){" + prefix + "}").ext[0].body.block_items or []
    emit, objects, initialized = [], [], set()
    for node in items:
        if isinstance(node, c.Decl):
            t, name = node.type, node.name
            if isinstance(node.init, c.FuncCall):
                check(isinstance(t, c.PtrDecl), "non-pointer allocation")
                elem = GEN.visit(t.type)
                check(allocator(node.init, elem, source), "unsupported setup call")
                slot = "__entry_" + name
                emit += [f"{elem} {slot};", f"{elem} *{name} = &{slot};"]
                objects.append((slot, t.type, name, False))
                continue
            if not isinstance(t, c.PtrDecl) and (
                isinstance(t, c.ArrayDecl)
                or isinstance(t.type, c.Struct)
                or re.search(r"&\s*" + re.escape(name) + r"\b", args + ";" + prefix)
            ):
                objects.append((name, t, None, node.init is not None))
        if isinstance(node, c.Assignment) and node.op == "=":
            initialized.add(GEN.visit(node.lvalue))
        emit.append(GEN.visit(node) + ";")

    for i, (obj, typ, alias, defined) in enumerate(objects, 1):
        extent = _constant(typ.dim) if isinstance(typ, c.ArrayDecl) else 1
        element = typ.type if isinstance(typ, c.ArrayDecl) else typ
        check(0 < extent <= 256, "unsupported array extent")
        emit.append(f'_Static_assert(sizeof({obj})<=4096, "entry block size");')
        for j in range(extent):
            item = f"{obj}[{j}]" if isinstance(typ, c.ArrayDecl) else obj
            if isinstance(element.type, c.Struct):
                fields = structs[element.type.name]
                cells = [
                    (
                        item + "." + f.name,
                        alias + "->" + f.name if alias else item + "." + f.name,
                        _kind(f.type),
                    )
                    for f in fields
                ]
            else:
                cells = [(item, "*" + alias if alias else item, _kind(element))]
            for path, ref, kind in cells:
                ready = defined or ref in initialized
                check(
                    ready or isinstance(typ, c.ArrayDecl),
                    "could not certify initialization for " + ref,
                )
                addr = f"{4096 * i} + ((unsigned)&{path} - (unsigned)&{obj})"
                emit.append(f'TESPEC_CELL({addr}, {path}, {int(ready)}, "{kind}");')
    return "\n".join(emit)


def driver(source, target, function, body, qcp, qdefs):
    """Keep the reviewed setup and actual argument expressions; omit the oracle."""
    # Preserve string and character literals in actuals.
    body = core._C_LEXICAL_TRIVIA.sub(
        lambda m: " " * len(m[0]) if m[0].startswith("/") else m[0], body
    )
    (hit,) = re.finditer(r"\b" + re.escape(function) + r"\s*\(", clean(body))
    args, _ = core._consume_balanced(body, hit.end() - 1, "(", ")")
    before = body[: hit.start()]
    start = max(before.rfind(";"), before.rfind("}")) + 1
    check(
        re.fullmatch(r"\s*(?:[\w *]+\s*=\s*)?", before[start:]), "indirect call context"
    )
    prefix = before[:start]
    (cn_args,) = re.findall(
        r"\b" + re.escape(function) + r"\s*\(([^()]*)\)\s*\{", clean(source)
    )
    signature = core._find_function_spec(qcp, target, None).parameters
    structs = records(source)
    tags = check_layout(structs, cn_args, signature, qdefs)
    prelude = []
    if tags or "struct " in prefix or re.search(r"\w+\s*\(", prefix):
        prelude = [m[0] for m in RECORD.finditer(clean(source))]
        prelude += [
            f"struct {tag};" for tag in sorted({b for _, b in tags} - structs.keys())
        ]
        prefix = marked_setup(prefix, args, source, structs)
    # Record tags can differ between translations. Cast the address after
    # comparing all recursive field types. Only the old lvalues are read.
    if any(x != y for x, y in tags):
        actuals = core._split_top_level(args, ",")
        for i, (x, y) in enumerate(
            zip(parameters(cn_args), parameters(signature), strict=True)
        ):
            if GEN.visit(x.type) != GEN.visit(y.type):
                check(isinstance(y.type, c.PtrDecl), "incompatible aggregate by value")
                actuals[i] = f"({GEN.visit(y.type)})({actuals[i]})"
        args = ", ".join(actuals)
    (head,) = (
        " ".join(t[0] for t in decl)
        for name, decl, *_ in _definitions(qcp)
        if name == target
    )
    prelude += [
        head + ";",
        "int main(void) {",
        prefix,
        f"{target}({args});",
        "return 0;",
        "}",
    ]
    return "\n".join(prelude) + "\n"


@cache
def expand(path, includes):
    path = ROOT / path
    return fulminate_replay._expand(
        path.read_text(), (path.parent, *(ROOT / p for p in includes)), {}
    )


def native_call(row):
    return row["stage"] == "execute" and row["direct_call"] and row["instrumented"]


def groups(native_inputs=None):
    """One trial per reviewed QCP key, regardless of how many CN rows share it."""
    selected = None
    if native_inputs:
        selected = {
            (r["pair_id"], r["case_id"], r["body_sha256"])
            for r in map(json.loads, native_inputs.read_text().splitlines())
            if native_call(r)
        }
    _, pairs, rows = catalog.check_catalog()
    tasks = {(g, k[0], k[1]): d for g, k, d in paired_auto.matrix() if k[2] == "inline"}
    pairs = {p["pair_id"]: p for p in pairs}
    grouped = defaultdict(dict)
    plans = {}
    for row, (meta, _) in zip(rows, fulminate_replay.inputs(), strict=True):
        if row["scope"] != "source_reviewed":
            continue
        if (
            selected is not None
            and (row["pair_id"], row["case_id"], meta["body_sha256"]) not in selected
        ):
            continue
        group = row["group"]
        if group not in plans:
            path = catalog.BENCH / "programs" / group / "evaluation-plan.json"
            plans[group] = catalog.load_current_plan(path)[0]
        pair = pairs[row["pair_id"]]
        _, _, p, _, n = row["plan_pointer"].split("/")
        body = plans[group]["pairings"][int(p)]["cases"][int(n)]["cn_body"]
        check(
            sha256(body.encode()).hexdigest() == meta["body_sha256"],
            "different call prefix",
        )
        target = row["qcp_function"]
        (func, info, _, _), bits, _ = tasks[group, pair["qcp_variant"], row["case_id"]]
        check((func, bits) == (target, 32), "different target or layout")
        src = pair["qcp_source"]
        # Keep the translated source; never substitute a case-specific fixture.
        info = dict(info, path=src, sha256=pair["qcp_sha256"])
        key = (src, target)
        uid = row["qcp_input_id"]
        point = (info, meta, body)
        existing = grouped[key].setdefault(uid, point)
        check(existing[2] == body and existing[0] == info, "conflicting repeated input")
    return sorted(grouped.items())


def prepare(task, *, out, runtime, memory_scope="owned"):
    (src, target), cases = task
    name = sha256(src.encode()).hexdigest()[:16] + "_" + target
    dest = out / "inputs" / name
    dest.mkdir(parents=True)
    info = next(iter(cases.values()))[0]
    detail = ((target, info, {"id": "entry"}, None), 32, None)
    paired_auto.routes.RUNTIME = runtime
    path, *_ = paired_auto.routes.make_test_job(((src, "", "inline"), detail), dest)
    job = json.loads(path.read_text())
    job.pop("binds")
    for key in ("call_vc", "assertion_vc", "binary"):
        job["qcp"].pop(key)
    job["qcp"]["execution"] = "both"
    # Earlier executors reject memory_scope. Today's "owned" is their default.
    if memory_scope == "caller":
        job["qcp"]["memory_scope"] = memory_scope
    qcp = (ROOT / src).read_text()
    defs = records(expand(src, tuple(info["include_dirs"])))
    points = {}
    for uid, (source, meta, body) in cases.items():
        check(source["sha256"] == info["sha256"], "mixed QCP targets")
        main = dest / (uid + ".c")
        cn = expand(meta["cn_source"], tuple(meta["include_dirs"]))
        main.write_text(driver(cn, target, meta["cn_function"], body, qcp, defs))
        point = {
            "id": "entry_" + uid,
            "source_sha256": sha(Path(job["source"])),
            "main": str(main),
            "main_sha256": sha(main),
            "body_sha256": meta["body_sha256"],
        }
        points[point["id"]] = (point, {"id": point["id"]})
    main_study.save(path, job)
    return name, (job, points)


def run(batch, *, out, binary):
    key, (job, points) = batch
    job["qcp"]["binary"] = str(binary)
    start = monotonic()
    trial = main_study.trial((key, (job, points)), out=out)
    seconds = monotonic() - start
    return dict(trial, seconds=seconds)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("out", type=Path)
    ap.add_argument("--binary", type=Path, required=True)
    ap.add_argument("--runtime", type=Path, required=True)
    ap.add_argument("--jobs", type=int, default=2)
    ap.add_argument(
        "--memory-scope",
        choices=("owned", "caller"),
        default="owned",
        help="Treat the recorded main as a complete caller heap or an exact callee footprint",
    )
    ap.add_argument(
        "--native-inputs",
        type=Path,
        help="Select instrumented calls that reached execution in original/results.jsonl",
    )
    args = ap.parse_args()
    out = args.out.resolve()
    binary, runtime = args.binary.resolve(), args.runtime.resolve()
    out.mkdir(parents=True)
    started = monotonic()
    digest = sha(binary)
    prepared = [
        prepare(group, out=out, runtime=runtime, memory_scope=args.memory_scope)
        for group in groups(args.native_inputs)
    ]
    print(
        len(prepared),
        "targets",
        sum(len(g[1][1]) for g in prepared),
        "inputs",
        flush=True,
    )
    results = []
    with ProcessPoolExecutor(args.jobs) as pool:
        for trial in pool.map(partial(run, out=out / "runs", binary=binary), prepared):
            results.append(trial)
            if len(results) % 20 == 0:
                print(
                    len(results),
                    "targets",
                    Counter(i["capture"] for r in results for i in r["inputs"]),
                    flush=True,
                )
    check(sha(binary) == digest, "executor changed")
    main_study.save(
        out / "summary.json",
        {
            "binary_sha256": digest,
            "native_inputs_sha256": sha(args.native_inputs)
            if args.native_inputs
            else None,
            "memory_scope": args.memory_scope,
            "workers": args.jobs,
            "seconds": monotonic() - started,
            "trials": results,
        },
    )


if __name__ == "__main__":
    main()
