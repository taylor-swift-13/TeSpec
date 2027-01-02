"""Demand-driven reduction in the frozen Rocq environment of a native VC.

The kernel loads imports and elaborates terms. A closed set of typed operators
crosses the boundary back to the heap checker. No proof script or user notation
is interpreted as a Python definition and no auxiliary lemma is assumed.
"""

from __future__ import annotations

import ast
import hashlib
import json
import re
import subprocess
import time
from pathlib import Path

from . import qcp_import as qcp
from .auto_definitions import ID, Branch, frozen_bytes, product, require, write_branch
from .auto_original_arm import _compile_original
from .auto_vc import solve_heap
from .heap_encoding import Unsupported
from .layout import generate_layout_source

_CELL = {
    "ptr": "PTR",
    "int": "signed int",
    "uint": "unsigned int",
    "char": "signed char",
    "uchar": "unsigned char",
    "short": "signed short",
    "ushort": "unsigned short",
    "int64": "signed I64",
    "uint64": "unsigned I64",
}
_STORES = "".join(
    f' | naive_C_Rules.store_{tag} ?a ?v => idtac "{tag}";tsp_z a;tsp_z v\n'
    f' | naive_C_Rules.undef_store_{tag} ?a => idtac "undef {tag}";tsp_z a\n'
    for tag in _CELL
)

# Reduce the head only. Never normalize the connectives or the memory model
# to Coq functions. Emit a prefix tree, not a pretty-printed user formula.
_QUOTE = (
    r"""
Set Printing Width 1000.
Ltac tsp_z x :=
 lazymatch x with
 | Z.add ?l ?r => idtac "add";tsp_z l;tsp_z r
 | Z.sub ?l ?r => idtac "sub";tsp_z l;tsp_z r
 | Z.mul ?l ?r => idtac "mul";tsp_z l;tsp_z r
 | Z.modulo ?l ?r => idtac "mod";tsp_z l;tsp_z r
 | Z.abs ?z => idtac "abs";tsp_z z
 | CNotation.eval_addr_expr (CNotation.RE_addr_of (CNotation.LE_var ?s)) =>
    let key := eval vm_compute in s in is_ground key; idtac "addr" key
 | _ => tryif is_var x then idtac "var" x else
    let T := type of x in unify T Z;
    let v := eval vm_compute in x in
    lazymatch v with
    | Z0 => idtac "lit" v
    | Zpos _ => is_ground v; idtac "lit" v
    | Zneg _ => is_ground v; idtac "lit" v
    | _ =>
      (* Both assumptions are retained as guards. Only the index varies
         during specialization, so other operands may stay symbolic. *)
      first [
       match goal with
       | H : Z.le ?l ?i, K : Z.le ?i ?r |- _ =>
         is_var i; lazymatch x with context[i] => idtac end;
         let lo := eval vm_compute in l in
         let hi := eval vm_compute in r in
         let ok := eval vm_compute in (andb (Z.leb lo hi) (Z.ltb (hi - lo) 128)) in
         constr_eq ok true;
         let t := eval pattern i in x in
         lazymatch t with ?f _ =>
          let rec cases a b :=
           tryif constr_eq a b then
             let term := eval cbv beta in (f a) in tsp_z term
           else
             let mid := eval vm_compute in (Z.div (a + b) 2) in
             let next := eval vm_compute in (Z.succ mid) in
             idtac "select"; tsp_z i; tsp_z mid; cases a mid; cases next b
          in cases lo hi
         end
       end
       | fail 0 "unsupported scalar" x ]
    end
 end.
Ltac tsp_head t :=
 lazymatch t with ?f ?x => tsp_head f | _ => t end.
Ltac tsp_different a b :=
 (* Elimination on two proof constructors need not discriminate them. *)
 let t := type of a in let k := type of t in
 tryif constr_eq k Prop then fail else
 let h := tsp_head a in let k := tsp_head b in
 is_constructor h; is_constructor k; tryif constr_eq h k then fail else idtac.
Ltac tsp_p x :=
 lazymatch x with
 | Z.ge ?a ?b => idtac "le"; tsp_z b; tsp_z a
 | Z.gt ?a ?b => idtac "lt"; tsp_z b; tsp_z a
 | True => idtac "eq"; idtac "lit 0"; idtac "lit 0"
 | False => idtac "neq"; idtac "lit 0"; idtac "lit 0"
 | and ?a ?b => idtac "both";tsp_p a;tsp_p b
 | @eq ?T ?a ?b =>
    tryif constr_eq a b then tsp_p True else
    tryif tsp_different a b then tsp_p False else
    tryif unify T Z then (idtac "eq";tsp_z a;tsp_z b) else
    let l := eval vm_compute in a in let r := eval vm_compute in b in
    tryif constr_eq l r then tsp_p True else
    tryif tsp_different l r then tsp_p False else fail 0 "unsupported proposition" x
 | ~ @eq ?T ?a ?b => unify T Z; idtac "neq";tsp_z a;tsp_z b
 | Z.le ?a ?b => idtac "le";tsp_z a;tsp_z b
 | Z.lt ?a ?b => idtac "lt";tsp_z a;tsp_z b
 | forall i : Z, ?l <= i < ?r -> @?body i =>
    let lo := eval vm_compute in l in
    let hi := eval vm_compute in r in
    let ok := eval vm_compute in (Z.leb (hi - lo) 128) in
    tryif constr_eq ok true then
     let rec interval a b :=
       let more := eval vm_compute in (Z.ltb a b) in
       lazymatch more with
       | false => tsp_p True
       | true =>
          let middle := eval vm_compute in (Z.div (a + b) 2) in
          tryif constr_eq a middle then
            let p := eval cbv beta in (body a) in tsp_p p
          else (idtac "both";interval a middle;interval middle b)
       end in interval lo hi
    else fail 0 "unsupported proposition" x
 | _ => tryif (let p := eval red in x in constr_eq p x)
    then fail 0 "unsupported proposition" x
    else first [let p := eval red in x in tsp_p p | fail 0 "unsupported proposition" x]
 end.
Ltac tsp_go x :=
 lazymatch x with
 | naive_C_Rules.sepcon ?a ?b => idtac "sep";tsp_go a;tsp_go b
 | naive_C_Rules.andp ?a ?b => idtac "andp";tsp_go a;tsp_go b
 | naive_C_Rules.orp ?a ?b => idtac "orp";tsp_go a;tsp_go b
 | naive_C_Rules.coq_prop ?p => idtac "prop"; tsp_p p
 | naive_C_Rules.truep => idtac "prop"; tsp_p True
 | naive_C_Rules.emp => idtac "emp"
"""
    + _STORES
    + r"""
 | @naive_C_Rules.exp ?T ?f => unify T Z; let w:=fresh "tespecE" in evar(w:Z); let y:= eval cbv beta iota zeta in (f w) in idtac "ex" w;tsp_go y
 | _ => let hd:= eval red in x in tryif constr_eq hd x then fail 0 "unsupported spatial" x else tsp_go hd
 end.
"""
)

_PREFIX = "tespec_projection_"
_ARITH = {"add": "+", "sub": "-", "mul": "*", "mod": "%"}
_TEST = {"eq": "==", "neq": "!=", "le": "<=", "lt": "<"}
_LIST = r"\b(nil|cons|app)\{Z\}"


def _decode_branches(lines, variables, serial, *, allow_pure=False, addresses=None):
    """Recover the binder scopes and check all connective and operand sorts."""
    tokens = iter(lines)
    scope = dict(variables)

    def read(sort):
        token = next(tokens)
        op, _, arg = token.partition(" ")
        if sort == "Z":
            if op == "lit" and re.fullmatch(r"\d+|\(-\d+\)", arg):
                return arg
            if op == "var" and arg in scope:
                return scope[arg]
            if (
                op == "addr"
                and addresses is not None
                and re.fullmatch(r'"[A-Za-z_]\w*"', arg, re.ASCII)
            ):
                name = "tespec_addr_" + arg[1:-1]
                addresses.add(name)
                return name
            if token == "abs":
                value = read("Z")
                require(len(value) <= 4096, "projection_expression_budget")
                return f"({value} if {value} >= 0 else -({value}))"
            if token == "select":
                index, upper = read("Z"), read("Z")
                return f"({read('Z')} if {index} <= {upper} else {read('Z')})"
            if token in _ARITH:
                return f"({read('Z')} {_ARITH[token]} {read('Z')})"
        if sort == "Prop":
            if token == "both":
                return f"({read('Prop')}) && ({read('Prop')})"
            if token in _TEST:
                a, b = read("Z"), read("Z")
                # A logical lvalue has no numerical allocation recorded in
                # the frozen term. Comparing it with a supplied machine
                # address needs a checked correspondence with the allocator.
                if token in ("eq", "neq") and addresses:
                    for left, right in ((a, b), (b, a)):
                        if (
                            left in addresses
                            and right not in addresses
                            and right != "0"
                        ):
                            raise Unsupported("unbound_address_identity:" + left)
                return f"{a} {_TEST[token]} {b}"
        if sort == "heap":
            if token in ("andp", "sep"):
                return product(
                    read(sort), read(sort), "&&" if token == "andp" else "**"
                )
            if token == "orp":
                branches = read(sort) + read(sort)
                require(len(branches) <= 64, "definition_alternative_budget")
                return branches
            if token == "prop":
                return [Branch([read("Prop")], [], [], False)]
            if token == "emp":
                return [Branch([], [], [], True)]
            if token in _CELL:
                a, v = read("Z"), read("Z")
                return [Branch([], [f"store({a}, {v}, {_CELL[token]})"], [], True)]
            if op == "undef" and arg in _CELL:
                cell = f"has_permission({read('Z')}, {_CELL[arg]})"
                return [Branch([], [cell], [], True)]
            if op == "ex" and re.fullmatch(r"tespecE\d*", arg) and arg not in scope:
                scope[arg] = _PREFIX + str(next(serial))
                body = read(sort)
                witness = scope.pop(arg)
                for branch in body:
                    branch.exists.append(witness)
                return body
        raise Unsupported("unrecognized_projection_token")

    try:
        branches = read("heap")
    except StopIteration as error:
        raise Unsupported("incomplete_projection") from error
    require(
        (all(b.exact for b in branches) or allow_pure) and next(tokens, None) is None,
        "invalid_projected_assertion",
    )
    return branches


def _decode(lines, variables, serial):
    branches = _decode_branches(lines, variables, serial)
    require(len(branches) == 1, "ambiguous_spatial_projection")
    return branches[0]


def _constructors(value):
    if isinstance(value, dict) and "ctor" in value:
        yield value["ctor"]
        value = value.get("args", [])
    if isinstance(value, (tuple, list)):
        for item in value:
            yield from _constructors(item)


def _expression(text):
    require(re.fullmatch(r"[a-zA-Z0-9_\s(),+*{}-]+", text), "projection_expression")
    return ast.parse(re.sub(_LIST, r"\1", text.strip()), mode="eval").body


def _arguments(text, constructors):
    """Elaborate finite applications. Variables stay symbolic, even at entry."""
    variables = {}

    def render(node):
        if isinstance(node, ast.Constant) and type(node.value) is int:
            return str(node.value)
        if isinstance(node, ast.Name) and re.fullmatch(ID, node.id):
            if node.id == "nil":
                return "(@nil Z)"
            if node.id in constructors:
                return node.id
            return variables.setdefault(node.id, "tespecA" + str(len(variables)))
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            return "(- " + render(node.operand) + ")"
        if isinstance(node, ast.BinOp) and isinstance(
            node.op, (ast.Add, ast.Sub, ast.Mult)
        ):
            op = {ast.Add: "+", ast.Sub: "-", ast.Mult: "*"}[type(node.op)]
            return f"({render(node.left)} {op} {render(node.right)})"
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and not node.keywords
        ):
            head = node.func.id
            require(
                head in constructors or head in {"cons", "app"},
                "projection_nonconstructor",
            )
            op = "@" + head + " Z" if head in ("cons", "app") else head
            return "(" + op + " " + " ".join(map(render, node.args)) + ")"
        raise Unsupported("projection_nonconstructor")

    name, args = qcp.call(text)
    require(re.fullmatch(ID, name) and args, "projection_qualified_head")
    exp = "(" + name + " " + " ".join(render(_expression(s)) for s in args) + ")"
    return exp, {v: k for k, v in variables.items()}


def _instance(part, constructors):
    """Propose *closed* witnesses for post binders. Drop only reflexive facts.

    A matching application need not be injective. Its arguments only propose
    witnesses for existential variables on the right of an entailment.
    """
    bound = qcp.existential_names(part)
    names = set(bound)
    require(
        len(names) == len(bound) and all(re.fullmatch(ID, n) for n in bound),
        "ambiguous_projection_binder",
    )
    require(
        not names & (constructors | {"cons", "nil", "app", "Z"}), "projection_shadowing"
    )
    facts = qcp.split_top(part["pure"], ";")
    atoms = qcp.split_top(part["spatial"], ";")
    if not names:
        return facts, atoms, names, {}
    require(
        not re.search(r"\b(?:forall|exists)\b", part[0]), "nested_projection_binder"
    )

    def rewrite(s, env):
        return re.sub(r"\b" + ID + r"\b", lambda m: env.get(m[0], m[0]), s)

    def unify(a, b, env):
        if b in names:
            require(b not in env or env[b] == a, "conflicting_projection_witness")
            env[b] = a
            return
        if a == b:
            return
        if b.startswith("app{Z}("):
            xs = qcp.list_values(a)
            left, right = qcp.split_top(b[b.index("(") + 1 : -1])
            require(
                left in names
                and re.fullmatch(
                    r"(?:cons\{Z\}\(\s*(?:[A-Za-z_]\w*|-?\d+)\s*,\s*)*nil\{Z\}\)*",
                    right,
                ),
                "projection_suffix",
            )
            length = len(qcp.list_values(right))
            require(length <= len(xs), "short_list_projection")

            def literal(vs):
                return (
                    "".join("cons{Z}(" + v + ", " for v in vs)
                    + "nil{Z}"
                    + ")" * len(vs)
                )

            unify(literal(xs[: len(xs) - length]), left, env)
            unify(literal(xs[len(xs) - length :]), right, env)
            return
        f, x = qcp.call(re.sub(_LIST, r"\1", a, count=1))
        g, y = qcp.call(re.sub(_LIST, r"\1", b, count=1))
        require(
            f == g and f in constructors | {"cons"} and len(x) == len(y),
            "projection_match",
        )
        for v, w in zip(x, y):
            unify(v, w, env)

    def closed(t):
        if isinstance(t, ast.Constant):
            return type(t.value) is int
        if isinstance(t, ast.UnaryOp) and isinstance(t.op, ast.USub):
            return isinstance(t.operand, ast.Constant) and closed(t.operand)
        if isinstance(t, ast.Name):
            return t.id in constructors or t.id == "nil"
        return (
            isinstance(t, ast.Call)
            and isinstance(t.func, ast.Name)
            and t.func.id in constructors | {"cons"}
            and not t.keywords
            and all(closed(x) for x in t.args)
        )

    env = {}
    pending = []
    for fact in facts:
        pair = fact.split("==")
        changed = False
        if len(pair) == 2 and re.fullmatch(r"[\w{},()\s=-]+", fact):
            for a, b in (pair, pair[::-1]):
                a, b = a.strip(), b.strip()
                if not set(re.findall(ID, a)) <= constructors | {"Z", "nil", "cons"}:
                    continue
                if (
                    not re.fullmatch(r"[\w{},()\s-]+", a)
                    or not set(re.findall(ID, b)) & names
                ):
                    continue
                if not any(k in a for k in ("nil{Z}", *constructors)):
                    continue
                if not closed(_expression(a)):
                    continue
                trial = env.copy()
                try:
                    unify(a, b, trial)
                except Unsupported:
                    continue
                env = trial
                changed = True
                break
        if not changed:
            pending.append(fact)
    return (
        [rewrite(s, env) for s in pending],
        [rewrite(s, env) for s in atoms],
        names - env.keys(),
        env,
    )


def _plan(record, case):
    vc = record["vc"]
    text = vc["path"] + "\n" + vc["goal"]
    require(_PREFIX not in text and len(text) < 65536, "projection_names")
    require(
        record["layout"]["memory_rules"] == "naive_C_Rules", "projection_memory_model"
    )
    pre, post = [qcp.assertion_parts(vc[side]) for side in ("path", "goal")]
    require(
        len(pre) == len(post) == 1 and not qcp.existential_names(pre[0]),
        "projection_scope",
    )
    qcp.checked_local_symbols(pre, post, text, record["local_semantics"])
    constructors = set(_constructors(list(case.get("bindings", {}).values())))
    require(all(re.fullmatch(ID, n) for n in constructors), "projection_constructor")
    calls = []
    plans = []
    for side, m in (("path", pre[0]), ("goal", post[0])):
        facts, atoms, names, witnesses = _instance(m, constructors)
        branch = Branch(facts, [], sorted(names), True)
        indices = []
        for term in atoms:
            if term == "naive_C_Rules.truep" or re.match(
                r"^(?:store|has_permission)\s*\(", term
            ):
                branch.cells.append(term)
            else:
                indices.append(len(calls))
                calls.append(_arguments(term, constructors))
        plans.append((side, branch, indices, m["local"], witnesses))
    require(0 < len(calls) <= 48, "projection_size")
    return plans, calls


def frozen_goal(case, layout):
    vc = case["vc"]
    manifest = json.loads(Path(vc["manifest"]).read_bytes())
    require(
        all(
            manifest.get(k) == vc.get(k)
            for k in (
                "files",
                "immutable_sha256",
                "target_layout",
                "qcip_root",
                "coq_dependencies",
                "generated_coq_dependencies",
                "runtime_dependencies",
                "opaque_imports",
            )
        )
        and layout == vc["target_layout"],
        "projection_manifest",
    )
    for dep in vc["coq_dependencies"]:
        if dep["module"] == "GeneratedLayout":
            require(
                frozen_bytes(dep["staged"], dep["sha256"]).decode()
                == generate_layout_source(layout),
                "different_generated_layout",
            )
        if dep["module"] == "LayoutAddress":
            require(
                frozen_bytes(dep["staged"], dep["sha256"])
                == (
                    Path(__file__).resolve().parents[1]
                    / "runtime/tespec/LayoutAddress.v"
                ).read_bytes(),
                "different_layout_semantics",
            )
    return frozen_bytes(vc["files"]["goal"], vc["immutable_sha256"]["goal"])


def _check_context(record, plans):
    # Quotation can replace a spatial predicate by cells and side conditions.
    # It cannot give a meaning to an opaque function in a remaining PROP.
    # Test the receiving importer's syntax *after* witness substitution, before
    # asking Rocq to elaborate the whole module. Never solve the partial VC.
    skeleton = record["vc"].copy()
    for side, branch, _, local, _ in plans:
        skeleton[side] = write_branch(branch, local)
    qcp.import_record(record | {"vc": skeleton}, check_mode=record.get("check_mode"),
                      local_semantics=record.get("local_semantics"))


def _project(case, record, seconds):
    plans, calls = _plan(record, case)
    _check_context(record, plans)
    vc = case["vc"]
    raw = frozen_goal(case, record["layout"])
    # An imported constant cannot silently become an unconstrained integer.
    # Keep the native free names fresh in the active module. Local environment
    # labels are not Gallina expressions, only their storage terms are.
    names = set()
    for _, branch, _, local, _ in plans:
        text = " ".join([*branch.pure, *branch.cells, re.sub(r"Temp\s+\w+", "", local)])
        names.update(re.findall(r"\b" + ID + r"\b", text))
    for _, variables in calls:
        names.update(variables.values())
    names -= {
        "signed",
        "unsigned",
        "int",
        "PTR",
        "char",
        "short",
        "I8",
        "I64",
        "store",
        "has_permission",
        "naive_C_Rules",
        "truep",
        "INT_MAX",
        "INT_MIN",
        "UINT_MAX",
    }
    require(len(names) < 256 and "_" not in names, "projection_scope_size")
    program = "\n" + "".join(f"Fail Check {name}.\n" for name in sorted(names)) + _QUOTE
    for j, (expression, variables) in enumerate(calls):
        binders = "forall " + " ".join(variables) + " : Z, " if variables else ""
        program += f"""\nGoal {binders}True.
  intros. idtac "TESPEC_START_{j}". tsp_go {expression}. idtac "TESPEC_END_{j}".
  exact I. Unshelve. all: exact 0%Z.
Qed.
"""
    compiler = {}
    log = _compile_original(
        vc,
        case.get("auto_guard_recheck"),
        raw,
        program,
        time.monotonic() + seconds,
        compiler_evidence=compiler,
    )
    serial = iter(range(2048))
    terms = []
    for j, (_, variables) in enumerate(calls):
        hits = re.findall(rf"(?ms)^TESPEC_START_{j}\n(.*?)^TESPEC_END_{j}$", log)
        require(len(hits) == 1 and len(hits[0]) < 65536, "ambiguous_projection")
        terms.append(_decode(hits[0].splitlines(), variables, serial))
    copied = record["vc"].copy()
    for side, branch, indices, local, witnesses in plans:
        for index in indices:
            branch = product([branch], [terms[index]], "**")[0]
        copied[side] = write_branch(branch, local)
    return record | {"vc": copied}, {
        "program": program,
        "compiler": compiler,
        "goal_sha256": hashlib.sha256(raw).hexdigest(),
        "witnesses": witnesses,
        "applied": [expr for expr, _ in calls],
        "output_sha256": hashlib.sha256(log.encode()).hexdigest(),
    }


def project_decision(case, record, timeout_ms, rocq_timeout_ms):
    try:
        projected, evidence = _project(case, record, rocq_timeout_ms / 1000)
        result = solve_heap(projected, timeout_ms, prefer_witnesses=True)
        if result["status"] == "VALID":
            return result | {
                "projection": evidence,
                "decision_backend": "rocq-reduction-and-heap",
            }
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        SyntaxError,
        RecursionError,
        subprocess.SubprocessError,
    ):
        pass
    return None
