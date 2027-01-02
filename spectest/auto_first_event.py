"""Check the first local failure of a captured, read-only C prefix.

The tree is compiled from syntax and entry values only. An independently
recovered diagnostic supplies the *conclusion* of the Rocq lemma. A QCP
entry and a local obstruction on the same split are separate premises.
"""

import re
import time
from pathlib import Path

from pycparser import c_ast as c

from . import auto_safety as safety
from . import safety_entry
from .auto_definitions import require
from .auto_parent_model import parsed_functions
from .safety_entry import _digest
from .safety_prefix import _fits, _type, align_layout

_OPERATORS = {
    "+": "Plus",
    "-": "Minus",
    "*": "Times",
    "==": "Eq",
    "!=": "Ne",
    "<": "Lt",
    "<=": "Le",
    ">": "Gt",
    ">=": "Ge",
}
_UNSIGNED = {"int": "false", "unsigned int": "true"}
_REJECT = safety._RECOVERABLE + (IndexError,)
_SCHEMA = "tespec-first-event/v1"


def _number(n):
    require(type(n) is int and n.bit_length() <= 32, "invalid word")
    return f"({n})"


def _heap(cells):
    result = "(@nil PrefixOrder.cell)"
    for obj in reversed(cells):
        n = obj["value"]
        v = "None" if n is None else f"(Some {_number(n)})"
        tag = _UNSIGNED[obj["type"]]
        result = f"(cons (Cell {_number(obj['address'])} {tag} {v}) {result})"
    return result


def _event(op):
    if "address" in op:
        code = op["kind"]
        require(code in ("Uninitialized", "Foreign", "Missing"), "unknown denial")
        load = {"read": "true", "write": "false"}[op["op"]]
        return f"Denied {code} {load} {_UNSIGNED[op['type']]} {_number(op['address'])}"
    if len(op["operands"]) == 1:
        require(op["op"] == "-", "unknown unary arithmetic")
        return f"Overflow Neg {_number(op['operands'][0])} 0"
    x, y = op["operands"]
    return f"Overflow {_OPERATORS[op['op']]} {_number(x)} {_number(y)}"


class _Translate:
    """Closed terms only. No C names or unparsed expressions enter the proof."""

    def __init__(self):
        self.nodes = 0

    def tick(self):
        self.nodes += 1
        require(self.nodes <= 256, "expanded prefix too large")

    def tree(self, fn, args):
        env = {}
        for decl in fn.decl.type.args.params:
            ty, v = _type(decl), args[decl.name]
            require(_fits(ty, v) and decl.name not in env, "invalid argument")
            env[decl.name] = (
                ty,
                v if ty.endswith("*") else f"(literal {_UNSIGNED[ty]} {_number(v)})",
            )
        require(env.keys() == args.keys(), "extra argument")
        return self.block([fn.body], env, lambda _: "refuse")

    @staticmethod
    def pointer(node, env):
        require(isinstance(node, c.ID), "computed pointer")
        ty, p = env[node.name]
        require(ty.endswith(" *") and _fits("ptr", p) and p % 4 == 0, "bad pointer")
        return ty[:-2], p

    def expr(self, node, env):
        self.tick()
        if isinstance(node, c.ID):
            ty, term = env[node.name]
            require(ty in _UNSIGNED and term is not None, "invalid local")
            return ty, term
        if isinstance(node, c.Constant):
            require(
                node.type == "int"
                and re.fullmatch(r"0|[1-9][0-9]{0,9}", node.value)
                and _fits("int", int(node.value)),
                "invalid constant",
            )
            return "int", f"(literal false {_number(int(node.value))})"
        if isinstance(node, c.UnaryOp) and node.op == "*":
            ty, p = self.pointer(node.expr, env)
            return ty, f"(access own caller true {_UNSIGNED[ty]} {_number(p)})"
        if isinstance(node, c.UnaryOp) and node.op == "-":
            ty, x = self.expr(node.expr, env)
            require(ty == "int", "unsigned unary")
            return ty, f"(Both {x} (literal false 0) (compute Neg))"
        if isinstance(node, c.BinaryOp):
            op = _OPERATORS[node.op]
            ty, x = self.expr(node.left, env)
            other, y = self.expr(node.right, env)
            if ty != other:
                ty = "unsigned int"
            result = ty if node.op in ("+", "-", "*") else "int"
            return result, f"(Both {x} {y} (compute {op}))"
        raise ValueError("unsupported expression")

    def block(self, stmts, env, next_block):
        if not stmts:
            return next_block(env)
        self.tick()
        stmt, *tail = stmts

        def resume(updated):
            return self.block(tail, updated, next_block)

        if isinstance(stmt, c.Compound):
            return self.block(
                stmt.block_items or [],
                env,
                lambda out: resume({k: out[k] for k in env}),
            )
        if isinstance(stmt, c.EmptyStatement):
            return resume(env)
        if isinstance(stmt, c.If):
            _, test = self.expr(stmt.cond, env)
            yes = self.block([stmt.iftrue], env, resume)
            no = (
                self.block([stmt.iffalse], env, resume) if stmt.iffalse else resume(env)
            )
            return f"(branch {test} {yes} {no})"
        if isinstance(stmt, c.Return):
            return self.expr(stmt.expr, env)[1] if stmt.expr else "refuse"
        if isinstance(stmt, c.Decl):
            name, ty, value = stmt.name, _type(stmt), stmt.init
            require(name not in env and ty in _UNSIGNED, "shadowing or pointer local")
            env = {**env, name: (ty, None)}
            if value is None:
                return resume(env)
        elif isinstance(stmt, c.Assignment) and stmt.op == "=":
            dest, value = stmt.lvalue, stmt.rvalue
            if isinstance(dest, c.UnaryOp) and dest.op == "*":
                ty, p = self.pointer(dest.expr, env)
                rhs, term = self.expr(value, env)
                require(p != 0 and ty == rhs, "invalid store")
                return (
                    f"(PrefixOrder.seq {term} (fun _ => "
                    f"access own caller false {_UNSIGNED[ty]} {_number(p)}))"
                )
            require(isinstance(dest, c.ID), "unsupported assignment")
            name = dest.name
            ty = env[name][0]
        else:
            raise ValueError("unsupported statement")
        rhs, term = self.expr(value, env)
        require(rhs == ty, "local conversion")
        var = f"w{self.nodes}"
        body = resume({**env, name: (ty, f"(Done (Value {var}))")})
        return f"(PrefixOrder.seq {term} (fun {var} => {body}))"


def item(report, case):
    """Bind the accepted entry proof, local proof and independently parsed term."""
    prior, diag = case["safety_realization"], case["safety_evidence"]
    fn = report["function"]
    replay = safety._recover(case, fn, report["source"])
    source = Path(case["generated_source"]).read_text()
    require(
        case["status"] == "CRASH"
        and prior["source_sha256"] == diag["source_sha256"] == safety.digest(source)
        and prior["diagnostic_sha256"] == diag["program_sha256"],
        "stale source",
    )
    if diag["kind"] == "safety_vc":
        align_layout(replay, diag["witness"])
        require(
            prior["assumptions"] == diag["assumptions"] == [safety.PARAMETER]
            and prior["entry"]
            and "operands" in replay["operation"],
            "no VC entry",
        )
        reason = "signed_overflow"
        parent = prior
    else:
        parent = case["safety_refutation"]
        require(
            diag["kind"] == "denied_access"
            and parent["schema"] == safety_entry.SCHEMA
            and parent["claim"] == "denied_local_access"
            and parent["input_sha256"] == _digest(safety_entry._item(case))
            and parent["source_sha256"] == prior["source_sha256"]
            and prior["assumptions"]
            == diag["assumptions"]
            == parent["assumptions"]
            == [],
            "no matching Require proof",
        )
        reason = "denied_local_access"
    require(prior["replay"] == replay, "stale split or operation")
    functions, _ = parsed_functions(case, source)
    tree = _Translate().tree(functions[fn], case["arguments"])
    entry = {
        "arguments": case["arguments"],
        "bindings": case["bindings"],
        "private": replay["private"],
        "frame": replay["frame"],
    }
    return {
        "id": case["id"],
        "source_sha256": prior["source_sha256"],
        "input_sha256": _digest(entry),
        "parent_sha256": _digest(parent),
        "compiler_sha256": prior["compiler_sha256"],
        "prelude_sha256": prior["prelude_sha256"],
        "claim": reason,
        "operation": replay["operation"],
        "tree": tree,
        "own": entry["private"],
        "frame": entry["frame"],
    }


def program(items):
    theory = Path(__file__).with_name("FirstEvent.v").read_text()
    header = theory + "\nModule TeSpecAutoDecide.\nImport PrefixOrder.\n"
    lemmas = [
        f"Lemma checked_{i} : let own := {_heap(it['own'])} in\n"
        f"  let caller := {_heap(it['frame'])} in\n"
        f"  must_stop {it['tree']} ({_event(it['operation'])}).\n"
        f"Proof. apply certify; [vm_compute; reflexivity | discriminate]. Qed.\n"
        for i, it in enumerate(items)
    ]
    return safety._audited_program(header, lemmas, len(items))


def verify(group, deadline):
    first = group[0][0]
    vc = {
        "files": {"goal": "Order.v"},
        "qcip_root": first["vc"]["qcip_root"],
        "target_layout": first["target_layout"],
        "coq_dependencies": [],
        "generated_coq_dependencies": [],
        "runtime_dependencies": [],
    }
    require(
        all(
            c["vc"]["qcip_root"] == vc["qcip_root"]
            and c["target_layout"] == vc["target_layout"]
            for c, _ in group
        ),
        "mixed proof environments",
    )
    return safety._verify(
        vc,
        safety.HEADER.encode(),
        program([it for _, it in group]),
        len(group),
        [],
        deadline,
    )


def receipt(it, result, batch, index):
    require(
        all(result[k] == it[k] for k in ("compiler_sha256", "prelude_sha256"))
        and result["assumptions"] == []
        and batch[index] == it["id"],
        "changed proof context",
    )
    return dict(
        schema=_SCHEMA,
        scope="captured_prefix",
        status="REFUTED",
        claim=it["claim"],
        operation=it["operation"],
        batch=batch,
        position=index,
        source_sha256=it["source_sha256"],
        input_sha256=it["input_sha256"],
        parent_sha256=it["parent_sha256"],
        **result,
    )


def paired(left, right, same):
    a, b = left.get("safety_check"), right.get("safety_check")
    fields = (
        "schema",
        "scope",
        "status",
        "claim",
        "operation",
        "source_sha256",
        "input_sha256",
    )
    if (
        same is True
        and left["status"] == right["status"] == "CRASH"
        and a
        and b
        and a["schema"] == _SCHEMA
        and a["status"] == "REFUTED"
        and all(a[k] == b[k] for k in fields)
    ):
        return {k: a[k] for k in fields}
    return {"status": "UNKNOWN"}


def _batch(group, deadline):
    if not group or time.monotonic() >= deadline:
        return
    try:
        result = verify(group, deadline)
        ids = [c["id"] for c, _ in group]
        for i, (case, it) in enumerate(group):
            case["safety_check"] = receipt(it, result, ids, i)
    except _REJECT:
        if len(group) > 1:
            mid = len(group) // 2
            _batch(group[:mid], deadline)
            _batch(group[mid:], deadline)


def audit(report, deadline):
    group = []
    for case in report["results"]:
        if "safety_realization" in case and time.monotonic() < deadline:
            try:
                group.append((case, item(report, case)))
            except _REJECT:
                continue
    for i in range(0, len(group), 16):
        _batch(group[i : i + 16], deadline)
