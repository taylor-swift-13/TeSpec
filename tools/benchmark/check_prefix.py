"""Link archived paired safety stops to C mains and reprove the first request.

The archived executables are not run. Only an explicitly selected executor
is used for a fresh Require probe. The replay has no functional verdict.
"""

import argparse
import csv
import json
import re
import sys
import time
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

from pycparser import c_ast as c
from pycparser import c_parser

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from spectest import auto_safety as safety
from spectest import safety_access as access
from spectest import safety_entry
from spectest.auto_parent_model import parsed_functions
from spectest.core import specialize_entry_source
from spectest.safety_prefix import _type
from tools.benchmark import access_refutations as archive
from tools.benchmark import denial_evidence as denial
from tools.benchmark.effects_comparison import check, read, sha

ROOT = archive.ROOT
THEORY = Path(__file__).with_name("AccessPrefix.v")
BOOL = {False: "false", True: "true"}
TYPES = {"int": "false", "unsigned int": "true"}
ARITH = {"+": "Add", "-": "Sub", "*": "Mul"}


def expr(e, pointer=None):
    """Emit syntax only. Overflow, order, and the requested operation are checked by Rocq."""
    if isinstance(e, c.Constant):
        check(
            e.type in TYPES and re.fullmatch(r"(?:0|[1-9][0-9]{0,9})[uU]?", e.value),
            "non-word constant",
        )
        return f"(Lit {TYPES[e.type]} {int(e.value.rstrip('uU'))})"
    if isinstance(e, c.UnaryOp):
        if e.op == "-":
            return f"(Neg {expr(e.expr, pointer)})"
        check(
            e.op == "*" and isinstance(e.expr, c.ID) and e.expr.name == pointer,
            "unbound pointer",
        )
        return "Deref"
    check(
        isinstance(e, c.BinaryOp) and e.op in ARITH, "impure or unsupported expression"
    )
    return f"(Bin {ARITH[e.op]} {expr(e.left, pointer)} {expr(e.right, pointer)})"


def index(e):
    check(
        isinstance(e, c.Constant)
        and e.type == "int"
        and re.fullmatch(r"0|[1-9][0-9]?", e.value)
        and int(e.value) <= 16,
        "literal array index or bound",
    )
    return int(e.value)


def argument(driver, function, tag):
    check(len(driver) in (1, 2), "entry prefix length")
    call = driver[-1]
    check(
        isinstance(call, c.FuncCall)
        and isinstance(call.name, c.ID)
        and call.name.name == function
        and isinstance(call.args, c.ExprList),
        "direct target",
    )
    (arg,) = call.args.exprs
    if isinstance(arg, c.Cast):
        ty = arg.to_type.type
        check(
            len(driver) == 1
            and isinstance(ty, c.PtrDecl)
            and not ty.quals
            and isinstance(ty.type, c.TypeDecl)
            and not ty.type.quals
            and isinstance(ty.type.type, c.IdentifierType)
            and " ".join(ty.type.type.names) == tag
            and index(arg.expr) == 0,
            "null pointer type",
        )
        return "Null"
    decl, _ = driver
    check(
        isinstance(decl, c.Decl)
        and decl.name != function
        and not decl.storage
        and not decl.quals
        and not decl.align
        and not decl.bitsize
        and isinstance(arg, c.UnaryOp)
        and arg.op == "&",
        "plain object address",
    )
    obj = arg.expr
    if isinstance(decl.type, c.ArrayDecl):
        arr = decl.type
        check(
            not arr.dim_quals
            and not decl.init
            and isinstance(obj, c.ArrayRef)
            and isinstance(arr.type, c.TypeDecl)
            and not arr.type.quals
            and isinstance(arr.type.type, c.IdentifierType)
            and " ".join(arr.type.type.names) == tag,
            "array element type",
        )
        n, i, obj = index(arr.dim), index(obj.subscript), obj.name
    else:
        check(_type(decl) == tag, "scalar type")
        n, i = 1, 0
    check(isinstance(obj, c.ID) and obj.name == decl.name, "object identity")
    init = f"(Some {expr(decl.init)})" if decl.init is not None else "None"
    return f"(Object {n}%nat {i}%nat {init})"


def syntax(source, text, runtime, function):
    body = source.read_text()
    check(
        all(not any(x in t for x in ("\\", "??", "\x00", "'")) for t in (body, text))
        and '"' not in re.sub(r'(?m)^\s*#\s*include\s*"[.\w/-]+"[^\S\n]*$', "", body)
        and '"' not in text
        and "#" not in text
        and len(text) < 4096,
        "C lexical subset",
    )
    functions, _ = parsed_functions(
        {"generated_source": str(source), "vc": {"qcip_root": str(runtime)}}, body
    )
    fn = functions[function]
    proto, main = c_parser.CParser().parse(text).ext
    check(
        isinstance(proto, c.Decl)
        and isinstance(proto.type, c.FuncDecl)
        and proto.name == function
        and isinstance(main, c.FuncDef)
        and main.decl.name == "main"
        and not fn.param_decls
        and not main.param_decls,
        "driver declarations",
    )
    (void,) = main.decl.type.args.params
    check(
        isinstance(void, c.Typename)
        and isinstance(void.type, c.TypeDecl)
        and void.type.type.names == ["void"]
        and main.decl.type.type.type.names == ["int"]
        and isinstance(fn.decl.type.type, c.TypeDecl)
        and proto.type.type.type.names == fn.decl.type.type.type.names,
        "function signatures",
    )
    (ptr,) = fn.decl.type.args.params
    (declared,) = proto.type.args.params
    check(
        _type(ptr) == _type(declared) and _type(ptr).endswith(" *"), "pointer signature"
    )
    tag, name = _type(ptr)[:-2], ptr.name
    stmt = fn.body.block_items[0]
    names = {name: "ptr"}
    if isinstance(stmt, c.Return):
        first = f"(Ret {expr(stmt.expr, name)})"
    elif isinstance(stmt, c.Decl):
        check(
            stmt.init is not None and stmt.name != name and _type(stmt) in TYPES,
            "declaration with initializer",
        )
        names[stmt.name] = _type(stmt)
        first = f"(Init {TYPES[_type(stmt)]} {expr(stmt.init, name)})"
    else:
        check(
            isinstance(stmt, c.Assignment)
            and stmt.op == "="
            and expr(stmt.lvalue, name) == "Deref",
            "direct assignment",
        )
        first = f"(Put {expr(stmt.rvalue, name)})"
    *setup, end = main.body.block_items
    check(isinstance(end, c.Return) and index(end.expr) == 0, "driver return")
    return name, tag, names, argument(setup, function, tag), first


def image(xs):
    result = "nil"
    for obj in reversed(xs):
        x = obj["value"]
        v = "None" if x is None else f"(Some ({x}))"
        result = f"(cons ({obj['address']},{v}) {result})"
    return result


TACTICS = r"""
Import AccessPrefix.
Ltac support :=
  first [ apply empty_support
        | apply raw_support; vm_compute; reflexivity
        | apply byte_support; vm_compute; reflexivity
        | apply split_support; support ].
Ltac make_capture :=
  eexists;
  eapply combine; [shelve | eapply combine; [shelve | | ] | ];
  (split; [cbn [image at_word fst snd]; frame | vm_compute; repeat split; congruence]).
"""


def lemma(i, root, binders, item):
    name, tag, names, driver, stmt = item["syntax"]
    entry = json.loads(item["capture"])
    replay = item["receipt"]["replay"]
    slots, op = replay["slots"], replay["operation"]
    own, rest = replay["private"], replay["frame"]
    check(
        names == {n: slot["type"] for n, slot in slots.items()}
        and not replay["steps"]
        and all(slot["value"] is None for n, slot in slots.items() if n != name)
        and binders == [name]
        and type(entry["args"][name]) is int
        and entry["args"] == {name: slots[name]["value"]}
        and entry["args"][name] == op["address"]
        and tag == op["type"]
        and all(cell["type"] == tag for cell in own + rest)
        and denial.canonical(own + rest) == denial.canonical(entry["memory"]),
        "concrete argument, object type and live locals",
    )
    ptr = slots[name]
    ys = [s for n, s in slots.items() if n != name]
    why, _ = access.realization_claim(own, [ptr, *ys], rest, op)
    stack = access._footprint([ptr, *ys], {})
    p, b = op["address"], ptr["address"]
    base = entry["memory"][0]["address"] if entry["memory"] else 0
    sig = f"{TYPES[tag]} {base} {driver} {stmt} {p} {BOOL[op['op'] == 'read']} {why}"
    if why == "Foreign":
        v = next(c["value"] for c in rest if c["address"] == p)
        value = "None" if v is None else f"(Some ({v}))"
        evidence = f"exists {value}. split; [cbn; auto 18|congruence]."
    elif why == "Uninitialized":
        evidence = "split; [reflexivity|cbn; auto 18]."
    else:
        evidence = "split; [reflexivity|]. intros h [_ H]. exact H."
    return rf"""
Definition bound_{i} : model -> Prop.
Proof.
  let P := eval unfold {root} in {root} in actual_require P (cons {p} nil).
Defined.
Definition claim_{i} := certifies {sig} {image(own)} {image(rest)} bound_{i} {stack}.
Lemma checked_{i} : {root} /\ claim_{i}.
Proof.
  assert (proof : claim_{i}).
  {{ unfold claim_{i}. eapply certify with (b:={b}).
    - reflexivity.
    - reflexivity.
    - cbn [origin]. {evidence}
    - intros h H. split; [reflexivity|exact H].
    - first [apply lookup_head | apply lookup_only].
    - make_capture. Unshelve. all: support. }}
  split; [|exact proof].
  destruct proof as [_ [_ [_ [(o & l & a & f & w & b & O & _) _]]]].
  unfold {root}. exists {p}. intro D. exact (D o O).
Qed.
"""


def program(fn, raw, items):
    root, names = safety_entry._declaration(fn, raw)
    check(0 < len(items) <= 16, "batch size")
    lemmas = [lemma(i, root, names, item) for i, item in enumerate(items)]
    theory = (
        access.THEORY.read_text()
        + "\n"
        + access._SPLIT.read_text()
        + "\n"
        + THEORY.read_text()
    )
    tactics = safety.RULES + access.EXTRA + safety_entry.LIFT + TACTICS
    return theory + "\n" + safety._audited_program(tactics, lemmas, len(items))


def driver_texts(rows, entries, records):
    """Regenerate C drivers from translated CN inputs, with no coverage tree."""
    from tools.benchmark import effects_main as mains

    result = {}
    for (source, target), cases in mains.groups():
        for ident, (info, meta, body) in cases.items():
            key = "entry_" + ident
            if key not in entries:
                continue
            row = rows[key]
            check(
                records[key]["source"] == source
                and target == row["qcp_function"]
                and meta["body_sha256"] == row["body_sha256"]
                and key not in result,
                "target or harness mismatch",
            )
            defs = mains.records(mains.expand(source, tuple(info["include_dirs"])))
            cn = mains.expand(meta["cn_source"], tuple(meta["include_dirs"]))
            text = mains.driver(
                cn, target, meta["cn_function"], body, (ROOT / source).read_text(), defs
            )
            check(safety.digest(text) == row["main_sha256"], (key, "different driver"))
            result[key] = text
    check(result.keys() == entries.keys(), "incomplete C driver set")
    return result


def inputs(series, coverage, panel_root, evidence):
    panel = panel_root / series
    saved = read(evidence / f"{series}-access-entries.json")
    full = read(evidence / f"{series}-realized.json")["records"]
    binary = read(evidence / f"{series}-denials.json")["binary_sha256"]
    entries = saved["receipts"]
    times = {}
    if coverage is not None:
        with (panel / "legacy.csv").open() as stream:
            rows = list(csv.DictReader(stream))
        reports = denial.collect(coverage, rows, binary, inspect=archive.observe)
        shared = {k: v for k, v in reports.items() if v is not None}
        summary = read(coverage / "summary.json")
        times["panel_seconds"] = summary["seconds"]
        times["affected_tasks"] = []
        for task in summary["trials"]:
            relevant = [p for p in task["inputs"] if p["id"] in entries]
            if not relevant:
                continue
            times["affected_tasks"].append(
                {
                    "task": task["task"],
                    "seconds": task["seconds"],
                    "inputs": len(task["inputs"]),
                    "access": len(relevant),
                }
            )
    else:
        shared = {k: dict.fromkeys(saved["arms"], v) for k, v in entries.items()}
    check(
        denial.canonical(archive.audit(panel, evidence, shared))
        == denial.canonical(saved)
        and not saved["summary"]["uncovered"]
        and not saved["one_sided"],
        "unreconciled access population",
    )
    with (panel / "legacy.csv").open() as stream:
        rows = [
            r for r in csv.DictReader(stream) if "entry_" + r["qcp_input_id"] in entries
        ]
    index = {}
    for row in rows:
        key = "entry_" + row["qcp_input_id"]
        prior = index.setdefault(key, row)
        check(
            all(
                prior[k] == row[k]
                for k in (
                    "qcp_function",
                    "main_sha256",
                    "entry_sha256",
                    "body_sha256",
                    "latest_paired",
                )
            ),
            "alias mismatch",
        )
    drivers = driver_texts(index, entries, full)
    if coverage is not None:
        observed = set()
        for task in summary["trials"]:
            for point in task["inputs"]:
                key = point["id"]
                if key not in entries:
                    continue
                check(key not in observed, "repeated execution")
                observed.add(key)
                path = coverage / "runs" / task["task"] / "inputs" / key
                check(
                    path.resolve().is_relative_to(coverage.resolve())
                    and (path / "main.c").read_bytes() == drivers[key].encode()
                    and (path / "entry.json").read_bytes()
                    == full[key]["capture"].encode()
                    and point["source_sha256"] == sha(ROOT / full[key]["source"]),
                    (key, "different capture"),
                )
        check(observed == entries.keys(), "missing execution")
    return index, rows, entries, full, drivers, times, binary


def fresh_probe(executor, runtime, path, fn, record, receipt):
    args = json.loads(record["capture"])["args"]
    source, spec = specialize_entry_source(
        path.read_text(), fn, {}, argument_bindings=args
    )
    check(safety.digest(source) == receipt["source_sha256"], "different specialization")
    config = SimpleNamespace(
        binary=executor,
        include_dirs=[path.parent, runtime / "QCP_examples" / "QCP_demos_human"],
        timeout_seconds=15,
    )
    goal = safety_entry._probe(config, fn, source, spec, time.monotonic() + 20)
    check(goal == receipt["goal"], "different Require probe")


def run(
    series,
    runtime,
    executor=None,
    coverage=None,
    *,
    panel_root=ROOT / "benchmark" / "comparison",
    evidence=ROOT / "paper" / "evidence",
):
    """Return the complete independent audit or raise on an unsupported or inconsistent entry."""
    start = time.monotonic()
    index, rows, entries, full, texts, times, binary = inputs(
        series, coverage, panel_root, evidence
    )
    times["input_audit_seconds"] = time.monotonic() - start
    batches, certificates = [], {}
    executor_sha = sha(executor) if executor else None
    check(executor_sha is None or executor_sha == binary, "different archived executor")
    for key, rec in sorted(entries.items()):
        if rec["position"] != 0:
            continue
        keys, raw = rec["batch"], rec["goal"]
        fn = index[key]["qcp_function"]
        path = ROOT / full[key]["source"]
        t0 = time.monotonic()
        if executor:
            fresh_probe(executor, runtime, path, fn, full[key], rec)
        t1 = time.monotonic()
        items = []
        for k in keys:
            check(
                full[k]["source"] == full[key]["source"] and k not in certificates,
                "mixed execution batch",
            )
            item = dict(full[k], syntax=syntax(path, texts[k], runtime, fn))
            items.append(item)
        suffix = program(fn, raw, items)
        t2 = time.monotonic()
        result = safety_entry._check(runtime, raw, suffix, len(keys), t2 + 90)
        t3 = time.monotonic()
        check(
            all(
                result[k] == rec[k]
                for k in (
                    "assumptions",
                    "goal_sha256",
                    "compiler_sha256",
                    "prelude_sha256",
                )
            ),
            "changed assumptions, goal, or proof environment",
        )
        for k, item in zip(keys, items, strict=True):
            op = item["receipt"]["replay"]["operation"]
            certificates[k] = {
                "source_sha256": sha(path),
                "main_sha256": index[k]["main_sha256"],
                "capture_sha256": index[k]["entry_sha256"],
                "driver": item["syntax"][-2],
                "statement": item["syntax"][-1],
                "operation": op,
                "functional": index[k]["latest_paired"],
                "batch": len(batches),
                "proof_root": entries[k]["position"],
            }
        batches.append(
            dict(
                inputs=keys,
                probe_seconds=t1 - t0,
                translation_seconds=t2 - t1,
                proof_seconds=t3 - t2,
                **result,
            )
        )
    check(
        entries.keys() == certificates.keys()
        and (not executor or sha(executor) == executor_sha),
        "incomplete proof or executor change",
    )
    times["wall_seconds"] = time.monotonic() - start
    for stage in ("proof_seconds", "probe_seconds", "translation_seconds"):
        times[stage] = sum(b[stage] for b in batches)
    stats = {
        "inputs": len(entries),
        "rows": len(rows),
        "batches": len(batches),
        "distinct_calls": len(
            {
                (s["source_sha256"], s["main_sha256"], s["capture_sha256"])
                for s in certificates.values()
            }
        ),
        "causes": Counter(c["operation"]["kind"] for c in certificates.values()),
        "actions": Counter(c["operation"]["op"] for c in certificates.values()),
    }
    return {
        "schema": "tespec-prefix-check/v1",
        "series": series,
        "panel_sha256": sha(panel_root / series / "legacy.csv"),
        "entries_sha256": sha(evidence / f"{series}-access-entries.json"),
        "archived_executor_sha256": binary,
        "probe_executor_sha256": executor_sha,
        "prefix_sha256": sha(THEORY),
        "summary": stats,
        "timing": times,
        "batches": batches,
        "certificates": certificates,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--series", required=True)
    parser.add_argument("--runtime", type=Path, required=True)
    parser.add_argument("--executor", type=Path)
    parser.add_argument("--coverage", type=Path)
    parser.add_argument(
        "--panel-root", type=Path, default=ROOT / "benchmark" / "comparison"
    )
    parser.add_argument("--evidence", type=Path, default=ROOT / "paper" / "evidence")
    args = parser.parse_args()
    if not re.fullmatch(r"[a-z0-9_-]+", args.series):
        parser.error("invalid series")
    output = run(
        args.series,
        args.runtime.resolve(),
        args.executor.resolve() if args.executor else None,
        args.coverage,
        panel_root=args.panel_root,
        evidence=args.evidence,
    )
    print(json.dumps(output, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
